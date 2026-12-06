"""検査スクリプトで共有する Markdown の読み取り処理。

記事を「本文の段落」「見出し」「その他のブロック」に分け、行番号を付けて返す。
コードブロック、表、画像、リンクだけの行、HTML、引用、箇条書きは段落として数えない。
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

BlockKind = Literal["para", "heading", "code", "list", "table", "image", "link", "quote", "html", "other"]


@dataclass
class Block:
    kind: BlockKind
    line: int  # 1 始まりの行番号（記事ファイル全体での位置）
    text: str
    level: int = 0  # 見出しのレベル
    lang: str = ""  # コードブロックの言語タグ


@dataclass
class Article:
    path: str
    front_matter: dict[str, str]
    front_matter_raw: str
    body_start: int  # 本文が始まる行番号
    blocks: list[Block] = field(default_factory=list)

    @property
    def paras(self) -> list[Block]:
        return [b for b in self.blocks if b.kind == "para"]

    @property
    def headings(self) -> list[Block]:
        return [b for b in self.blocks if b.kind == "heading"]

    def prose(self) -> str:
        """段落と見出しを、記号を外したプレーンテキストでつないで返す。"""
        return "\n".join(plain(b.text) for b in self.blocks if b.kind in ("para", "heading", "list", "quote"))


LINK_ONLY = re.compile(r"^(<https?://\S+>|https?://\S+|\[[^\]]*\]\([^)]*\))$")


def plain(text: str) -> str:
    """Markdown の記法を外し、数えるための素の文にする。"""
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"<https?://[^>]+>", "", t)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"`[^`]*`", "X", t)
    t = t.replace("**", "").replace("~~", "")
    t = re.sub(r"^#+\s*", "", t)
    return t.strip()


def load(path: str) -> Article:
    raw = Path(path).read_text(encoding="utf-8")
    lines = raw.split("\n")
    fm: dict[str, str] = {}
    fm_raw = ""
    start = 0
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                fm_raw = "\n".join(lines[1:i])
                start = i + 1
                break
        for l in fm_raw.split("\n"):
            m = re.match(r"^([A-Za-z_]+):\s*(.*)$", l)
            if m:
                fm[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    art = Article(path=path, front_matter=fm, front_matter_raw=fm_raw, body_start=start + 1)

    i = start
    cur: list[str] = []
    cur_line = 0

    def flush() -> None:
        nonlocal cur
        if cur:
            art.blocks.append(Block("para", cur_line, "".join(s.strip() for s in cur)))
            cur = []

    while i < len(lines):
        line = lines[i]
        s = line.strip()
        ln = i + 1
        if s.startswith("```") or s.startswith("~~~"):
            flush()
            fence = s[:3]
            lang = s[3:].strip()
            body: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(fence):
                body.append(lines[i])
                i += 1
            art.blocks.append(Block("code", ln, "\n".join(body), lang=lang))
            i += 1
            continue
        if not s:
            flush()
        elif s.startswith("#"):
            flush()
            m = re.match(r"^(#+)\s*(.*)$", s)
            assert m
            art.blocks.append(Block("heading", ln, m.group(2).strip(), level=len(m.group(1))))
        elif s.startswith("|"):
            flush()
            art.blocks.append(Block("table", ln, s))
        elif s.startswith("!["):
            flush()
            art.blocks.append(Block("image", ln, s))
        elif LINK_ONLY.match(s):
            flush()
            art.blocks.append(Block("link", ln, s))
        elif s.startswith(">"):
            flush()
            art.blocks.append(Block("quote", ln, s.lstrip("> ")))
        elif s.startswith("<") and not s.startswith("<http"):
            flush()
            art.blocks.append(Block("html", ln, s))
        elif re.match(r"^([-*+]|\d+[.)])\s", s):
            flush()
            art.blocks.append(Block("list", ln, re.sub(r"^([-*+]|\d+[.)])\s+", "", s)))
        elif line.startswith("  ") and art.blocks and art.blocks[-1].kind == "list" and not cur:
            art.blocks.append(Block("list", ln, s))
        else:
            if not cur:
                cur_line = ln
            cur.append(s)
        i += 1
    flush()
    return art


SENT_SPLIT = re.compile(r"(?<=[。！？!?])(?![。！？!?」）)])")


def sentences(text: str) -> list[str]:
    """文に分ける。かぎかっこの中の句点では分けない。"""
    out: list[str] = []
    buf = ""
    depth = 0
    for ch in text:
        buf += ch
        if ch in "「『（(":
            depth += 1
        elif ch in "」』）)":
            depth = max(0, depth - 1)
        elif ch in "。！？!?" and depth == 0:
            out.append(buf)
            buf = ""
    if buf.strip():
        out.append(buf)
    # 「！！！」のような連続記号を前の文へ寄せる
    merged: list[str] = []
    for s in out:
        if merged and re.fullmatch(r"[。！？!?…\.]+", s.strip()):
            merged[-1] += s
        else:
            merged.append(s)
    return [s.strip() for s in merged if s.strip()]


def parse_args(argv: list[str], defaults: dict[str, float]) -> tuple[dict[str, float], list[str], set[str]]:
    """`--name 値` 形式の数値オプションと、`--flag` 形式のフラグと、ファイルを分ける。"""
    opts = dict(defaults)
    flags: set[str] = set()
    files: list[str] = []
    it = iter(argv)
    for a in it:
        if a.startswith("--") and a in opts:
            opts[a] = float(next(it))
        elif a.startswith("--"):
            flags.add(a)
        else:
            files.append(a)
    return opts, files, flags


def report(path: str, hits: list[tuple[int, str]], label: str) -> int:
    """当たりを `ファイル:行: 内容` の形で出し、件数を返す。"""
    for ln, msg in sorted(hits):
        print(f"{path}:{ln}: {msg}")
    if not hits:
        print(f"{path}: {label} OK")
    return len(hits)


def usage(doc: str | None) -> None:
    print(doc or "")
    sys.exit(2)

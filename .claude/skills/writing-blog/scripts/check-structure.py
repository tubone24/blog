#!/usr/bin/env python3
"""記事の形を測る。Front Matter、見出し、図、コードブロック、リンクの決まりを見る。

  python3 check-structure.py src/content/blog/YYYY-MM-DD-slug.md [--repo リポジトリのルート]

当たりがあれば終了コード 1 を返す。[警告] と [確認] は終了コードに数えない。
[確認] は、筆者に用意してもらう物（画像の差し込み位置など）の一覧です。

見るもの
  Front Matter : 必須項目、slug の形式、date とファイル名と slug の日付の一致、templateKey、useAi
  見出し       : h1 を使わない、目次（Table of Contents と toc ブロック）がある、
                 同じ形の見出しが3本続かない、見出しに句読点で締めた予告文が無い
  図           : Mermaid を使わない（図は PNG にする）、画像の alt がある、ローカル画像が実在する
  コード       : 言語タグがある、40 行を超えるコードは抜粋にする
  リンクと記法 : 文中のバッククオートの前後に半角スペース、次の節の予告をしない
  素案の扱い   : 「（ここに〜を挿入）」の一覧を出す
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _md import load, plain  # noqa: E402

# useAi は筆者が「付けなくていい」と言った記事では外すので、必須にしない
REQUIRED = ["slug", "title", "date", "tags", "headerImage", "templateKey"]
VERB_END = re.compile(r"(する|した|できる|なる|れる|せる|[うくぐすつぬぶむる])$")
CALL_END = re.compile(r"(ましょう|しよう|よう|ください)$")
PREVIEW = re.compile(r"(次の章|次章|次の節|次節|後述|後ほど説明|以降の節)(では|で|から|します)")


def heading_kind(text: str) -> str | None:
    t = re.sub(r"[。！!]+$", "", plain(text))
    if t.endswith(("？", "?")) or len(t) < 4:
        return None
    if CALL_END.search(t):
        return "呼びかけ"
    if VERB_END.search(t):
        return "動詞止め"
    if re.search(r"[一-龥ァ-ヶA-Za-z]$", t):
        return "体言止め"
    return None


def find_repo(path: str) -> Path:
    p = Path(path).resolve()
    for parent in p.parents:
        if (parent / "package.json").exists() and (parent / "static").exists():
            return parent
    return Path.cwd()


def check(path: str, repo: Path) -> list[tuple[int, str]]:
    art = load(path)
    fm = art.front_matter
    hits: list[tuple[int, str]] = []

    # Front Matter
    for k in REQUIRED:
        if k not in fm:
            hits.append((1, f"Front Matter に {k} が無い"))
    slug = fm.get("slug", "")
    m = re.match(r"^/?(\d{4})/(\d{2})/(\d{2})/([a-z0-9][a-z0-9-]*)$", slug)
    if slug and not m:
        hits.append((1, f"slug「{slug}」が YYYY/MM/DD/英小文字-ハイフン の形でない"))
    date = fm.get("date", "")[:10]
    fname = Path(path).name
    if date and "src/content/blog" in str(Path(path).resolve()) and not fname.startswith(date):
        hits.append((1, f"ファイル名の日付と date（{date}）が違う"))
    if m and date and f"{m.group(1)}-{m.group(2)}-{m.group(3)}" != date:
        hits.append((1, f"slug の日付と date（{date}）が違う"))
    if fm.get("templateKey") and fm["templateKey"] != "blog-post":
        hits.append((1, "templateKey は blog-post"))
    if fm.get("useAi") and fm["useAi"] != "true":
        hits.append((1, "[警告] AI と書いた記事は useAi: true"))

    # 目次
    first = art.blocks[:4]
    if not any(b.kind == "heading" and "Table of Contents" in b.text for b in first) or not any(
        b.kind == "code" and b.lang == "toc" for b in art.blocks[:6]
    ):
        hits.append((art.body_start, "冒頭に「## Table of Contents」と ```toc``` ブロックを置く"))

    # 見出し
    hs = art.headings
    for h in hs:
        if h.level == 1:
            hits.append((h.line, "h1 を使わない（タイトルが h1 になる）。h2〜h5 にする"))
        if re.search(r"[。、]$", plain(h.text)):
            hits.append((h.line, f"[警告] 見出しが句読点で終わる「{h.text}」→ 短い名詞句か問いにする"))
    run: list = []
    prev = None
    for h in [h for h in hs if h.level == 2 and "Table of Contents" not in h.text]:
        k = heading_kind(h.text)
        if k and k == prev:
            run.append(h)
            if len(run) == 3:
                hits.append((run[0].line, f"[警告] {k}の見出しが3本続く → 問いや独り言を混ぜる"))
        else:
            run = [h]
        prev = k

    # 図・画像
    for b in art.blocks:
        if b.kind == "code" and b.lang.startswith("mermaid"):
            hits.append((b.line, "Mermaid は使わない → references/figures.md の手順で PNG にする"))
        if b.kind == "code" and not b.lang:
            hits.append((b.line, "[警告] コードブロックに言語タグが無い（出力例なら text）"))
        if b.kind == "code" and b.lang not in ("toc", "text") and b.text.count("\n") + 1 > 40:
            hits.append((b.line, f"[警告] コードが {b.text.count(chr(10)) + 1} 行 → 要所だけ抜粋し（中略）にする"))
        if b.kind == "image":
            mm = re.match(r"!\[([^\]]*)\]\(([^)\s]+)", b.text)
            if mm and not mm.group(1).strip():
                hits.append((b.line, "画像の alt が空 → 何が写っているかを書く"))
            if mm and mm.group(2).startswith("/images/"):
                if not (repo / "static" / mm.group(2).lstrip("/")).exists():
                    hits.append((b.line, f"画像ファイルが無い: static{mm.group(2)}"))

    # 本文の記法
    for b in art.blocks:
        if b.kind not in ("para", "list"):
            continue
        t = b.text
        for mm in re.finditer(r"`[^`]+`", t):
            before = t[mm.start() - 1] if mm.start() > 0 else " "
            after = t[mm.end()] if mm.end() < len(t) else " "
            ok_before = before.isspace() or before in "(（「『[*/、。・"
            ok_after = after.isspace() or after in ")）」』。、！？!?,.:：]*/・"
            if not (ok_before and ok_after):
                hits.append((b.line, f"バッククオートの前後に半角スペース「{t[max(0, mm.start() - 3):mm.end() + 3]}」"))
        if PREVIEW.search(plain(b.text)):
            hits.append((b.line, "[警告] 次の節の予告 → 消す"))
        for mm in re.finditer(r"[（(]ここに[^）)]*[）)]", b.text):
            hits.append((b.line, f"[確認] 筆者が用意する物: {mm.group(0)}"))
    return hits


def main(argv: list[str]) -> int:
    files = [a for a in argv if not a.startswith("--")]
    repo_arg = argv[argv.index("--repo") + 1] if "--repo" in argv else None
    files = [f for f in files if f != repo_arg]
    if not files:
        print(__doc__)
        return 2
    errors = 0
    for f in files:
        repo = Path(repo_arg) if repo_arg else find_repo(f)
        hits = check(f, repo)
        for ln, msg in sorted(hits):
            print(f"{f}:{ln}: {msg}")
        if not hits:
            print(f"{f}: 記事の形 OK")
        errors += sum(1 for _, msg in hits if not msg.startswith(("[警告]", "[確認]")))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

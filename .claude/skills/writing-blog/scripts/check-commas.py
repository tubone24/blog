#!/usr/bin/env python3
"""読点の打ち方を測る。

  python3 check-commas.py article.md [--per-sentence 0.95] [--max-in-sentence 3]

当たりを行番号つきで出し、1件でもあれば終了コード 1 を返す。[警告] は終了コードに数えない。

見るもの
  打ちすぎ : 1文に読点が --max-in-sentence 個以上ある（1つ少ないものは［警告］）
  平均     : 記事全体で、1文あたりの読点が --per-sentence を超える
             （2,000字以上の記事の中央値は、手書き 0.69、2026 年の記事 1.10）
  タメ     : 22字未満の見出しに読点がある（「本を登録して、あとは待つだけ」）。問いかけの見出しは除く
読点を消すこと自体は目的にしない。長い文は2つに割り、要らない修飾は消す。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _md import load, parse_args, plain, report, sentences  # noqa: E402


def check(path: str, per_sentence: float, max_in: int) -> list[tuple[int, str]]:
    art = load(path)
    hits: list[tuple[int, str]] = []
    n_sent = 0
    n_comma = 0
    for b in art.blocks:
        if b.kind == "heading":
            t = plain(b.text)
            if "、" in t and len(t) < 22 and not t.endswith(("？", "?")):
                hits.append((b.line, f"見出しの読点（タメ）「{t}」→ 読点を外し、節の中身が分かる見出しにする"))
            continue
        if b.kind != "para":
            continue
        for s in sentences(plain(b.text)):
            c = s.count("、")
            n_sent += 1
            n_comma += c
            if c >= max_in:
                hits.append((b.line, f"1文に読点が{c}個「{s[:40]}…」→ 2文に割る"))
            elif c == max_in - 1:
                hits.append((b.line, f"[警告] 1文に読点が{c}個「{s[:40]}…」→ 割れるなら2文に"))
    if n_sent:
        avg = n_comma / n_sent
        if avg > per_sentence:
            hits.append((art.body_start, f"1文あたりの読点が {avg:.2f}（基準 {per_sentence}）→ 説明を短い文に割る"))
    return hits


def main(argv: list[str]) -> int:
    opts, files, _ = parse_args(argv, {"--per-sentence": 0.95, "--max-in-sentence": 4})
    if not files:
        print(__doc__)
        return 2
    errors = 0
    for f in files:
        hits = check(f, opts["--per-sentence"], int(opts["--max-in-sentence"]))
        report(f, hits, "読点")
        errors += sum(1 for _, m in hits if not m.startswith("[警告]"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

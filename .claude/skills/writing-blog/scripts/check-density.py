#!/usr/bin/env python3
"""記事の文字の量を、多すぎと少なすぎの両側から測る。

  python3 check-density.py article.md [--para 130] [--sentence 120] [--para-avg 60] [--run 6] [--section-min 80]

当たりを出し、1件でもあれば終了コード 1 を返す。[警告] は終了コードに数えない。
超えたら、段落を割る前に情報を削る。

見るもの（基準は手書きの記事 99 本から決めた）
  段落     : --para 字を超える段落（手書きの段落は中央値 47 字、95% が 127 字以下）
  文       : --sentence 字を超える文
  平均     : 段落の平均が --para-avg 字を超える（手書きは平均 50 字前後、AI と書いた記事は 69 字前後）
  かたまり : 見出し・画像・コード・表・箇条書きを挟まずに段落が --run 個以上続く
  薄い節   : 画像もコードも表も無い h2・h3 の本文が --section-min 字に満たない［警告］
             （目次・結論・まとめ・子見出しを持つ節は除く）
見出し・画像・リンク・箇条書き・表・コードは数えない。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _md import load, parse_args, plain, report, sentences  # noqa: E402

SKIP_SECTIONS = ("Table of Contents", "結論", "まとめ", "最後に", "参考", "追記", "おまけ")


def check(path: str, o: dict[str, float]) -> list[tuple[int, str]]:
    art = load(path)
    hits: list[tuple[int, str]] = []
    lengths: list[int] = []
    run = 0
    run_start = 0
    for b in art.blocks:
        if b.kind == "para":
            t = plain(b.text)
            lengths.append(len(t))
            if len(t) > o["--para"]:
                hits.append((b.line, f"段落が {len(t)} 字（基準 {int(o['--para'])}）→ 情報を削ってから割る"))
            for s in sentences(t):
                if len(s) > o["--sentence"]:
                    hits.append((b.line, f"文が {len(s)} 字「{s[:30]}…」→ 2文に割る"))
            if run == 0:
                run_start = b.line
            run += 1
            if run == int(o["--run"]):
                hits.append((run_start, f"段落が {run} 個続く → 画像・コード・表を挟むか、文を削る"))
        elif b.kind in ("heading", "image", "code", "table", "list", "link", "html", "quote"):
            run = 0
    if lengths:
        avg = sum(lengths) / len(lengths)
        if avg > o["--para-avg"]:
            hits.append((art.body_start, f"段落の平均が {avg:.0f} 字（基準 {int(o['--para-avg'])}）→ 1段落1主張にして短くする"))

    # 薄い節
    hs = [i for i, b in enumerate(art.blocks) if b.kind == "heading" and b.level in (2, 3)]
    for n, i in enumerate(hs):
        h = art.blocks[i]
        if any(k in h.text for k in SKIP_SECTIONS):
            continue
        end = len(art.blocks)
        for j in range(i + 1, len(art.blocks)):
            b = art.blocks[j]
            if b.kind == "heading" and b.level <= h.level:
                end = j
                break
        body = art.blocks[i + 1 : end]
        if any(b.kind == "heading" for b in body):
            continue
        if any(b.kind in ("image", "code", "table") for b in body):
            continue
        chars = sum(len(plain(b.text)) for b in body if b.kind in ("para", "list"))
        if chars < o["--section-min"]:
            hits.append((h.line, f"[警告] 薄い節「{h.text}」は {chars} 字 → 前後の節とまとめるか、筆者に材料を聞く"))
    return hits


def main(argv: list[str]) -> int:
    opts, files, _ = parse_args(
        argv, {"--para": 130, "--sentence": 120, "--para-avg": 60, "--run": 6, "--section-min": 80}
    )
    if not files:
        print(__doc__)
        return 2
    errors = 0
    for f in files:
        hits = check(f, opts)
        report(f, hits, "分量")
        errors += sum(1 for _, m in hits if not m.startswith("[警告]"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

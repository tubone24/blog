#!/usr/bin/env python3
"""筆者らしい砕け具合を測る。AI の初稿は硬くなるので、その不足を数字で出す。

  python3 check-voice.py article.md            # 基準と比べて当たりを出す
  python3 check-voice.py --report a.md b.md    # 1万字あたりの数字を表で出す（基準を作り直すとき用）

当たりがあれば終了コード 1 を返す。[警告] は終了コードに数えない。

基準は、useAi の付いていない 2019〜2025 年の記事 99 本と、2026 年の記事 15 本を比べて決めた。
数字はすべて本文 1 万字あたり（コード・URL・画像を除く）。

  項目（2,000字以上の記事の中央値）  手書き   2026年   基準
  ！                                   10.7      1.1     5 以上
  ？                                    6.8      1.4     3 以上
  口語のくだけた語（下の CASUAL）      60.2     38.4    45 以上
  AI が人間らしさの演出に使う語（正直・自分・わけです・めちゃくちゃ）は回数に上限あり

短い記事（2,000 字未満）は数字がぶれるので、下限は警告にとどめる。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _md import Article, load, plain, sentences  # noqa: E402

# 手書きの記事に多く、AI の初稿に少ない口語
CASUAL = [
    "ですね", "ますね", "ちょっと", "とりあえず", "結構", "なんか", "めっちゃ", "マジで", "まじで", "ガチ",
    "すごい", "かんたん", "サクッと", "さくっと", "いい感じ", "ましょう", "しまいました", "ちゃいました",
    "なんと", "ちなみに", "さて", "ということで", "というわけで", "気がします", "してます", "してました",
    "なってます", "ないです", "かな", "よね", "...", "…", "・・", "すみません", "悲しい", "つらい",
    "めんどくさ", "ありがたい", "嬉しい", "うれしい", "楽ちん", "便利",
]
# AI が「人間らしさ」を演出するときに使いすぎる語（2026 年の記事で 2〜3 倍）
INFLATED = {"正直": 2, "自分": 4, "わけです": 2, "めちゃくちゃ": 2, "ガッツリ": 1, "爆速": 1}


def metrics(art: Article) -> dict[str, float]:
    text = art.prose()
    n = max(len(text), 1)
    paras = [plain(b.text) for b in art.paras]
    sents = [s for p in paras for s in sentences(p)]
    commas = sum(s.count("、") for s in sents)
    bold = sum(len(re.findall(r"\*\*[^*]+\*\*", b.text)) for b in art.blocks if b.kind in ("para", "list"))
    return {
        "chars": n,
        "bang": len(re.findall(r"[！!]", text)) / n * 10000,
        "question": len(re.findall(r"[？?]", text)) / n * 10000,
        "casual": sum(text.count(w) for w in CASUAL) / n * 10000,
        "ellipsis": len(re.findall(r"\.\.\.|…|・・", text)) / n * 10000,
        "bold": bold / n * 10000,
        "comma_per_sentence": commas / max(len(sents), 1),
        "desu_ne": text.count("ですね") / n * 10000,
        "omou": text.count("思います") / n * 10000,
    }


FLOORS = {"bang": 5.0, "question": 3.0, "casual": 45.0}
FLOOR_HINT = {
    "bang": "感嘆を足す。うまくいった所、驚いた所、ツッコミの所に「！」「!!!」",
    "question": "読者への問いかけや、読者の声の先回りを足す（「え？でもお高いんじゃない？」）",
    "casual": "references/voice.md の砕けた表現から、場面に合うものを足す",
}


def check(path: str) -> list[tuple[int, str]]:
    art = load(path)
    m = metrics(art)
    hits: list[tuple[int, str]] = []
    short = m["chars"] < 2000
    for k, floor in FLOORS.items():
        if m[k] < floor:
            tag = "[警告] " if short else ""
            hits.append((art.body_start, f"{tag}硬すぎ: {k} が 1万字あたり {m[k]:.1f}（基準 {floor} 以上）→ {FLOOR_HINT[k]}"))
    text = art.prose()
    for w, cap in INFLATED.items():
        c = text.count(w)
        if c > cap:
            line = next((b.line for b in art.blocks if w in b.text), art.body_start)
            hits.append((line, f"演出の語「{w}」が {c} 回（上限 {cap}）→ 本当に要る所だけ残す"))
    # 最後の見出しと締め
    hs = [b for b in art.headings if b.level == 2]
    if hs and hs[-1].text.strip() == "最後に":
        hits.append((hs[-1].line, "[警告] 締めの見出しが「最後に」→ 筆者の定番は「結論」"))
    tail = [plain(b.text) for b in art.paras[-2:]]
    if tail and re.search(r"ありがとうございました。?$", tail[-1]):
        hits.append((art.paras[-1].line, "締めが「ありがとうございました」→ 素朴な感想かぼやきで終える"))
    for b in art.paras:
        if re.search(r"(も|を)(ぜひ|あわせて)(ご覧|お読み|参照)|もあわせてご覧", b.text):
            hits.append((b.line, "自分の記事への誘導「ぜひご覧ください」→ 消す（宣伝になる）"))
    return hits


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    if argv[0] == "--report":
        keys = ["chars", "bang", "question", "casual", "ellipsis", "bold", "comma_per_sentence", "desu_ne", "omou"]
        print("file\t" + "\t".join(keys))
        for f in argv[1:]:
            m = metrics(load(f))
            print(Path(f).name[:40] + "\t" + "\t".join(f"{m[k]:.2f}" for k in keys))
        return 0
    errors = 0
    for f in argv:
        hits = check(f)
        for ln, msg in sorted(hits):
            print(f"{f}:{ln}: {msg}")
        if not hits:
            print(f"{f}: 語り口 OK")
        errors += sum(1 for _, msg in hits if not msg.startswith("[警告]"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

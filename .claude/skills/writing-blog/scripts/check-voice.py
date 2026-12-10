#!/usr/bin/env python3
"""筆者らしい砕け具合を測る。AI の初稿は硬くなるので、その不足を数字で出す。

  python3 check-voice.py article.md            # 基準と比べて当たりを出す
  python3 check-voice.py --report a.md b.md    # 1万字あたりの数字を表で出す（基準を作り直すとき用）

当たりがあれば終了コード 1 を返す。[警告] は終了コードに数えない。

基準は、useAi の付いていない 2019〜2025 年の記事 99 本と、2026 年の記事 15 本を比べて決めた。
数字はすべて本文 1 万字あたり（コード・URL・画像を除く）。

  項目（2,000字以上の記事の中央値）  手書き   2026年   基準
  ！                                   10.7      1.1     10 以上
  ？                                    6.8      1.4     5 以上
  口語のくだけた語（下の CASUAL）      60.2     38.4    80 以上
  です・ます以外で終わる文の割合        30%       -      40% 以上

2026-12 に筆者から「もっともっとくだけた感じに」と言われ、下限を手書きの中央値以上に
引き上げた（「！」「？」は中央値、砕けた文末は手書きの上位 1/4 にあたる 42% 近く）。
  AI が人間らしさの演出に使う語（正直・自分・わけです・めちゃくちゃ）は回数に上限あり

検査を通すための直しすぎ（反対側への振り切り）も測る。2026-12 に、全検査を通ったのに
「まだ硬い」と言われた記事を手書き 46 本・2026 年 9 本と比べて足した。

  項目                                 手書き   2026年   直しすぎ記事  基準
  文頭の接続詞（でも・ただ・ところが…）  3%       7%      17%           8% 以下
  「私」                                 3.5     10.0      28            10 以下
  「んです」「ですよね」                 2.6      9.0      11            8 以下（警告）
  1文の平均の長さ                         43字     48字     30字          33字以上（警告）

「自分」の上限に当たって「私」へ置き換える、読点の検査に当たって文を細かく刻み
「でも、」でつなぎ直す、が直しすぎの典型。語の置き換えではなく文ごと書き直す。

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
    # 2026-12 追加: もっと砕けた口語
    "じゃん", "ぶっちゃけ", "やばい", "ヤバい", "ヤバ", "だよね", "なんだよ", "ちゃう", "ちゃった", "ちゃって",
    "っていう", "みたいな", "なんて", "けっこう", "ほんと", "マジ", "ドバっ", "ガラッ", "スーッ", "グッと",
    "〜", "（笑）", "まあ", "いやー", "うーん", "しんどい", "モヤ",
]
# です・ます・でした・ました・ません で終わる文。これ以外の文末（「〜じゃん」「〜かな」「〜！」）を増やす
BARE_END = re.compile(r"(です|ます|でした|ました|ません)。?$")
# AI が「人間らしさ」を演出するときに使いすぎる語（2026 年の記事で 2〜3 倍）
INFLATED = {"正直": 2, "自分": 4, "わけです": 2, "めちゃくちゃ": 2, "ガッツリ": 1, "爆速": 1}
# 文頭の接続詞。短い文を「でも、」「ただ、」でつなぐ逆接の連打は AI の初稿と直しすぎに多い
SENT_CONJ = re.compile(r"(でも|ただ|ところが|一方で|なので|さらに|しかし|とはいえ|もちろん|そのうち|そもそも)")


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
        "watashi": text.count("私") / n * 10000,
        # 「こんなもんです」「〇〇さんです」は数えない
        "ndesu": len(re.findall(r"(?<![もさ])んです|ですよね", text)) / n * 10000,
        "sent_conj": sum(bool(SENT_CONJ.match(s.strip())) for s in sents) / max(len(sents), 1),
        "sent_len": sum(len(s.strip()) for s in sents) / max(len(sents), 1),
        "casual_end": 1 - sum(bool(BARE_END.search(s.strip())) for s in sents) / max(len(sents), 1),
    }


FLOORS = {"bang": 10.0, "question": 5.0, "casual": 80.0, "casual_end": 0.40}
FLOOR_HINT = {
    "casual_end": "です・ます以外の文末を混ぜる。ツッコミと独り言は常体で（「〜じゃん」「〜かな」「〜なんだよね」「は？」）",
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
            if k == "casual_end":
                hits.append((art.body_start, f"{tag}硬すぎ: です・ます以外で終わる文が {m[k]:.0%}（基準 {floor:.0%} 以上）→ {FLOOR_HINT[k]}"))
            else:
                hits.append((art.body_start, f"{tag}硬すぎ: {k} が 1万字あたり {m[k]:.1f}（基準 {floor} 以上）→ {FLOOR_HINT[k]}"))
    text = art.prose()
    for w, cap in INFLATED.items():
        c = text.count(w)
        if c > cap:
            line = next((b.line for b in art.blocks if w in b.text), art.body_start)
            hits.append((line, f"演出の語「{w}」が {c} 回（上限 {cap}）→ 本当に要る所だけ残す。別の語（自分→私）へ置き換えない"))
    # 直しすぎの検査
    if not short:
        if m["sent_conj"] > 0.08:
            hits.append((art.body_start, f"文頭の接続詞が {m['sent_conj']:.0%}（基準 8% 以下、手書き 3%）→ 「でも、」「ただ、」で文をつながない。2文を1文にまとめるか、接続詞を消しても通じるなら消す"))
        if m["watashi"] > 10:
            hits.append((art.body_start, f"「私」が 1万字あたり {m['watashi']:.1f}（基準 10 以下、手書き 3.5）→ 主語は日本語では省ける。省いて通じる所は消す"))
        if m["ndesu"] > 8:
            hits.append((art.body_start, f"[警告] 「んです」「ですよね」が 1万字あたり {m['ndesu']:.1f}（基準 8 以下）→ 説明口調の念押し。言い切るか「〜ですね」「〜かな」へ"))
        if m["sent_len"] < 33:
            hits.append((art.body_start, f"[警告] 1文の平均が {m['sent_len']:.0f} 字（基準 33 字以上、手書き 43 字）→ 文を刻みすぎ。「〜ので、〜けど、」で話すようにつなぐ"))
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
        keys = ["chars", "bang", "question", "casual", "ellipsis", "bold", "comma_per_sentence", "desu_ne", "omou",
                "watashi", "ndesu", "sent_conj", "sent_len", "casual_end"]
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

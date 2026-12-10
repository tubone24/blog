#!/usr/bin/env python3
"""AI が書いた文に出やすい語と形を探す。

  python3 check-phrases.py article.md [--allow 語,語] [--strict]

当たりを行番号つきで出し、1件でもあれば終了コード 1 を返す。
当たった文は語だけを差し替えず、その文で言いたいことを決めてから書き直す。
記事の主題として必要な語は --allow で外す（例: --allow 土台,道具）。
コードブロック・URL・画像の行は見ない。front matter も見ない。

出どころ
  - このブログの手書き記事（〜2025）と 2026 年の記事の比較
  - minorun365/minorun-blog-skill の ai-smell.md と check-phrases.py
  - textlint-ja/textlint-rule-preset-ai-writing のルール分類
  - Wikipedia: Signs of AI writing（段落末の要約、重要性の強調、接続詞の多用など）
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _md import Block, load, parse_args, plain, report  # noqa: E402

Rule = tuple[str, str, str]  # (正規表現, 何が問題か, どう直すか)

WORDS: list[Rule] = [
    # 効く・比喩の動詞
    (r"効[くきいけ]|効か", "「効く」", "何がどう変わるかを書く。勧めるなら「おすすめです」"),
    (r"届かない|地続き|一撃で|仕込[みむ]|拾ってくれ|刺さ[らりるっ]|殴ってくる|降りていけ", "比喩の動詞", "何が起きたかを普通の動詞で言う"),
    (r"—|──|―", "ダッシュ", "後ろが理由か補足かを決め、その言葉でつなぐ"),
    # ハイプ
    (r"革命的|ゲームチェンジャー|世界初|最先端|究極の", "絶対性のハイプ", "実際の数字か「便利です」に"),
    (r"ゲームチェンジ|ゲーム(の|が)(ルール|変わ)|ルールが(変わ|書き換わ)|潮目が変わ|景色が(変わ|一変)", "決まり文句の比喩（変化を大げさに言う）", "何がどう変わったかを普通に書く（「開発のやり方がまるっと変わってた」）"),
    (r"魔法のよう|可能性を(解き放|広げ)|画期的|革新的|民主化|夢のよう|潜在能力", "感覚のハイプ", "何ができるようになったかを書く"),
    (r"業界標準|専門家が推奨|未来を形作|避けられない|再定義|フロンティア|根本的な変革", "権威と予言のハイプ", "消すか出どころを書く"),
    (r"驚くほど|一気に|劇的に|目に見えて|大幅に|圧倒的に", "効果を盛る副詞", "「かなり」か数字に"),
    # 見立て・抽象名詞
    (r"道具|土台|武器|相棒|近道", "見立ての名詞", "アプリ・スクリプト・ライブラリと種類で呼ぶ"),
    (r"学び|気づき", "動詞を名詞にした語", "「分かったこと」「気づいたこと」"),
    (r"命題|見立て|変遷|固定観念|認知負荷|姿勢が大事|捉え方", "論文調の抽象語", "素案の筆者の言い方に戻す（「やりたいこと」「歴史」「思い込み」）"),
    (r"静かに|黙って|ひっそり", "擬人化の副詞（直訳調）", "何が起きないのかを書く"),
    (r"した瞬間", "直訳調の「〜した瞬間」", "「〜したら」「〜したとき」"),
    (r"定石|セオリー|腑に落ち|泣きどころ|方向感|下ごしらえ", "格式張った語", "定番・納得する・弱点・準備"),
    (r"の正体|こそが|本丸|王道|生命線", "決め台詞の語彙", "行動・具体例・数字で言う"),
    (r"逃げずに|正面から向き合", "美談にする比喩", "「きちんと〜している」"),
    # 定型
    (r"することができ", "「〜することができます」", "「〜できます」"),
    (r"を活用(する|し|して)", "「活用する」", "「使う」"),
    (r"について(ご紹介|解説|説明)(します|していきます)", "定型の書き出し", "前置きを取り、本題から入る"),
    (r"と言っても過言では", "「過言ではない」", "言い切れる事実だけを書く"),
    (r"(することが|のが)(重要|大切|不可欠)です|注目すべき(は|点)|特筆すべき", "重要性の押し付け", "なぜ大事なのかを、筆者の体験で書く"),
    (r"と言えるでしょう|と言えます(ね)?。|ではないでしょうか。", "評論家調の締め", "感想として「〜と思います」「〜ですね」"),
    (r"以下の(通り|とおり|ような)", "「以下の通り」", "地の文で言うか、何の一覧かを言う"),
    (r"させてくれ|してくれる(んです|のです)", "主語ずらしの持ち上げ", "主語を人に戻す"),
    (r"わけです.*わけです", "「わけです」の連続", "1文で1回まで"),
    (r"いかがでしたか", "まとめサイト調", "自分の感想で締める"),
    # 段落末のまとめ・念押し
    (r"^(このように|以上のように|つまり|要するに|まとめると)、", "まとめの書き出し", "前の段落で言えていれば消す"),
    (r"(嬉しい|うれしい)ところです|もう増えません|だけで済みます|形になります。$", "段落末の念押し", "前の文へ溶かすか消す"),
    # 音声入力の残りかす
    (r"えーと|えっと|あのー|そのー|うーんと|なんていうか|なんだろう、", "話し言葉のつなぎ（音声入力の残り）", "消す"),
    (r"(?:^|。)(?:いや、?|あ、)?(?:じゃなくて|違う違う|間違えた|今のなし)|訂正(して|します)|書き直して", "音声入力の訂正指示の残り", "訂正後の内容だけを残す"),
    (r"(って|と)書いて(おいて|おいてください|ください|ほしい)|って書いといて|入れといて|にしといて|ここは(リンク|図)(を|に)", "AI への指示の残り", "指示を反映した文にする"),
]

HEADING_RULES: list[Rule] = [
    (r"[:：]", "見出しのコロン", "コロンを外し、名詞句か問いにする"),
    (r"\*\*", "見出しの太字", "太字を外す"),
    (r"[\U0001F300-\U0001FAFF☀-➿]", "見出しの絵文字", "絵文字を外す"),
    (r"、.{1,8}だけ$|が変わる$|の正体$", "売り文句の見出し", "節の中身が分かる言葉にする"),
]

# 手書きの記事にもときどき出るので、終了コードには数えず警告だけにする
WARN = {"「活用する」", "「〜することができます」", "「以下の通り」", "まとめの書き出し", "効果を盛る副詞", "重要性の押し付け", "見出しのコロン", "論文調の抽象語"}

BANNED_EMOJI = "ℹ️🔍✅❌⚠️💡📝📋📌🔗🎯🚀⭐✨💯🔥📊"
PARA_CONJ = re.compile(r"^(さらに|加えて|また|一方で|そして|しかし|その結果|このため|そのため|なお)、")


def check(path: str, allow: set[str]) -> list[tuple[int, str]]:
    art = load(path)
    hits: list[tuple[int, str]] = []

    def scan(b: Block, rules: list[Rule], text: str) -> None:
        for pat, what, fix in rules:
            for m in re.finditer(pat, text, re.M):
                if m.group(0) in allow:
                    continue
                tag = "[警告] " if what in WARN else ""
                hits.append((b.line, f"{tag}{what}「{m.group(0)}」→ {fix}"))

    for b in art.blocks:
        if b.kind in ("code", "image", "link", "html", "table"):
            continue
        text = plain(b.text)
        if b.kind == "heading":
            scan(b, HEADING_RULES, b.text)
        scan(b, WORDS, text)
        for e in BANNED_EMOJI:
            if e in b.text:
                hits.append((b.line, f"使わない絵文字「{e}」→ 外す"))
        if b.kind == "list" and re.match(r"^\*\*[^*]+\*\*\s*[:：]", b.text):
            hits.append((b.line, "箇条書きの太字ラベル＋コロン → 箇条書きごと地の文へ戻す"))
        if b.kind == "list" and re.match(r"^[\U0001F300-\U0001FAFF☀-➿]", b.text):
            hits.append((b.line, "箇条書き行頭の絵文字 → 外す"))
        if b.kind == "para" and re.search(r"[1-9１-９一二三]つ目(は|に|が)", text):
            hits.append((b.line, "「1つ目は〜」の数え上げ → 自然な流れの文章で説明する"))
        if b.kind == "para" and re.search(r"(?:^|。)[^。]{2,20}。そんな", text):
            hits.append((b.line, "体言止め＋「そんな」の導入 → きっかけから入り直す"))
        if b.kind == "para" and re.search(r"\*\*[^*]+\*\*から\*\*[^*]+\*\*へ。", b.text):
            hits.append((b.line, "「XからYへ。」の対比 → 普通の感想にする"))
        if b.kind == "para" and re.search(r"[ぁ-ん][:：]$", text):
            hits.append((b.line, "述語のあとのコロン → 「次のように〜します。」"))

    # 段落頭の接続詞が多すぎないか（Wikipedia: moreover/furthermore の多用）
    paras = art.paras
    conj = [p for p in paras if PARA_CONJ.match(plain(p.text))]
    if len(paras) >= 8 and len(conj) / len(paras) > 0.2:
        hits.append((conj[0].line, f"段落頭の接続詞が {len(conj)}/{len(paras)} 段落 → 流れでつながる所は削る"))

    # 1文に3つ以上を「、」で並べ「そして」で締める三点セット
    for p in paras:
        for m in re.finditer(r"[^、。]{2,12}、[^、。]{2,12}、(そして)?[^、。]{2,12}(の3つ|の三つ|という3)", plain(p.text)):
            hits.append((p.line, f"三点セットの列挙「{m.group(0)}」→ 本当に3つ要るかを決める"))
    return hits


def main(argv: list[str]) -> int:
    _, files, flags = parse_args(argv, {})
    allow: set[str] = set()
    if "--allow" in argv:
        allow = set(argv[argv.index("--allow") + 1].split(","))
        files = [f for f in files if f != argv[argv.index("--allow") + 1]]
    if not files:
        print(__doc__)
        return 2
    errors = 0
    for f in files:
        hits = check(f, allow)
        report(f, hits, "AI っぽい語と形")
        errors += sum(1 for _, m in hits if not m.startswith("[警告]"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

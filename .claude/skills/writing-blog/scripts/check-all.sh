#!/usr/bin/env bash
# 記事の検査をまとめて流す。AI の確率に左右されない、決まった基準で測るためのもの。
#
#   bash .claude/skills/writing-blog/scripts/check-all.sh src/content/blog/YYYY-MM-DD-slug.md
#
# 1本でも当たりがあれば終了コード 1。[警告] と [確認] は止めないが、1件ずつ直すかを決める。
set -uo pipefail

if [ $# -lt 1 ]; then
  echo "使い方: bash check-all.sh <記事.md> [記事.md ...]" >&2
  exit 2
fi

dir="$(cd "$(dirname "$0")" && pwd)"
status=0
for script in check-structure.py check-phrases.py check-voice.py check-commas.py check-density.py; do
  echo "== ${script}"
  python3 "${dir}/${script}" "$@" || status=1
done

echo "== textlint"
repo="$(cd "${dir}/../../../.." && pwd)"
(cd "${repo}" && npx textlint "$@") || status=1

if [ "${status}" -eq 0 ]; then
  echo "すべて OK。最後に段落を1つずつ声に出して読み直す。"
else
  echo "当たりあり。語だけを差し替えず、その文で言いたいことを決めてから書き直す。"
fi
exit "${status}"

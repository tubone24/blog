// 記事の図を HTML で組み、余白と文字の大きさを測ってから PNG に撮る。
//
//   node .claude/skills/writing-blog/scripts/figures.mjs check <figures.html>
//   node .claude/skills/writing-blog/scripts/figures.mjs shot  <figures.html> <出力フォルダ>
//
// check: 当たりがあれば終了コード 1。見るものは次のとおり。
//   - 箱（.box）の中の文字と縁の余白が 28px 以上か（幅 1000px の図での基準）
//   - 箱の中の文字が箱からはみ出していないか
//   - 図をスマホの幅（360px）まで縮めたとき、文字が 11px 以上で読めるか
//   - 文字どうしが重なっていないか
// shot: class="figure" と id を持つ要素を、1つずつ <出力フォルダ>/<id>.png に 2 倍の解像度で撮る。
//
// リポジトリの devDependencies にある playwright を使う。ブラウザが無いときは
// `npx playwright install chromium` を流すか、CHROME_PATH に Chrome の場所を入れる。
import { chromium } from "playwright";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const PAD_MIN = 28;
const PHONE_WIDTH = 360;
const PHONE_FONT_MIN = 11;

/** @typedef {{ figure: string, msg: string }} Hit */

/**
 * @param {string} file
 * @returns {Promise<{ browser: import("playwright").Browser, page: import("playwright").Page }>}
 */
async function open(file) {
  const browser = await chromium.launch(
    process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {},
  );
  const page = await browser.newPage({ viewport: { width: 1200, height: 900 }, deviceScaleFactor: 2 });
  await page.goto(pathToFileURL(resolve(file)).href);
  await page.evaluate(() => document.fonts.ready);
  return { browser, page };
}

/** @param {string} file */
async function check(file) {
  const { browser, page } = await open(file);
  /** @type {Hit[]} */
  const hits = await page.evaluate(
    ({ PAD_MIN, PHONE_WIDTH, PHONE_FONT_MIN }) => {
      /** @type {{ figure: string, msg: string }[]} */
      const out = [];
      const figures = [...document.querySelectorAll(".figure[id]")];
      if (figures.length === 0) out.push({ figure: "-", msg: 'class="figure" と id を持つ要素が無い' });
      for (const fig of figures) {
        const id = fig.id;
        const fr = fig.getBoundingClientRect();
        const scale = PHONE_WIDTH / fr.width;
        /** @param {Element} el */
        const textRect = (el) => {
          const r = document.createRange();
          r.selectNodeContents(el);
          return r.getBoundingClientRect();
        };
        for (const box of fig.querySelectorAll(".box")) {
          const b = box.getBoundingClientRect();
          const t = textRect(box);
          const label = (box.textContent || "").trim().slice(0, 16);
          const pads = { 上: t.top - b.top, 下: b.bottom - t.bottom, 左: t.left - b.left, 右: b.right - t.right };
          for (const [side, v] of Object.entries(pads)) {
            if (v < 0) out.push({ figure: id, msg: `箱「${label}」の文字が${side}にはみ出している` });
            else if (v < PAD_MIN) out.push({ figure: id, msg: `箱「${label}」の${side}の余白が ${v.toFixed(0)}px（基準 ${PAD_MIN}px）→ 文字を減らす` });
          }
        }
        const texts = [...fig.querySelectorAll("*")].filter(
          (el) => [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()),
        );
        for (const el of texts) {
          const size = parseFloat(getComputedStyle(el).fontSize);
          if (size * scale < PHONE_FONT_MIN) {
            out.push({
              figure: id,
              msg: `文字「${(el.textContent || "").trim().slice(0, 12)}」はスマホで ${(size * scale).toFixed(1)}px（基準 ${PHONE_FONT_MIN}px）→ 図の幅を詰めるか文字を大きく`,
            });
          }
        }
        const rects = texts.map((el) => ({ el, r: textRect(el) }));
        for (let i = 0; i < rects.length; i++) {
          for (let j = i + 1; j < rects.length; j++) {
            const a = rects[i];
            const c = rects[j];
            if (a.el.contains(c.el) || c.el.contains(a.el)) continue;
            const ox = Math.min(a.r.right, c.r.right) - Math.max(a.r.left, c.r.left);
            const oy = Math.min(a.r.bottom, c.r.bottom) - Math.max(a.r.top, c.r.top);
            if (ox > 2 && oy > 2) {
              out.push({ figure: id, msg: `文字「${a.el.textContent.trim().slice(0, 8)}」と「${c.el.textContent.trim().slice(0, 8)}」が重なっている` });
            }
          }
        }
      }
      return out;
    },
    { PAD_MIN, PHONE_WIDTH, PHONE_FONT_MIN },
  );
  await browser.close();
  for (const h of hits) console.log(`${file}#${h.figure}: ${h.msg}`);
  if (hits.length === 0) console.log(`${file}: 図 OK`);
  return hits.length ? 1 : 0;
}

/**
 * @param {string} file
 * @param {string} outDir
 */
async function shot(file, outDir) {
  mkdirSync(outDir, { recursive: true });
  const { browser, page } = await open(file);
  for (const el of await page.$$(".figure[id]")) {
    const id = await el.evaluate((e) => e.id);
    const path = `${outDir}/${id}.png`;
    await el.screenshot({ path });
    console.log(path);
  }
  await browser.close();
  return 0;
}

const [cmd, file, outDir] = process.argv.slice(2);
if (cmd === "check" && file) process.exit(await check(file));
else if (cmd === "shot" && file && outDir) process.exit(await shot(file, outDir));
else {
  console.error("使い方: node figures.mjs check <figures.html> | shot <figures.html> <出力フォルダ>");
  process.exit(2);
}

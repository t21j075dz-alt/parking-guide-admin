"use strict";
/* 表示名とは別に保持する日本語音声辞書。名称変更時は同じIDの読みも更新する。
 * 難読地名の確認先と更新方法はREADME「日本語の読み上げ」に記載。
 * 管理区画には spaceNumberReading / nameReading を任意で追加できる。 */
window.PARKING_SPEECH_READINGS = Object.freeze({
  "target_021": "まるなか なかいちょうてん",
  "target_022": "らむーたうん おかやまちゅうおう",
  "target_023": "とらいある おかやまとよはまてん",
  "target_024": "まるなか よしだてん",
  "target_025": "まるなか そうじゃてん",
  "target_026": "まるなか おおもとてん",
  "target_027": "まるなか おまちてん",
  "target_028": "どらっぐすとあこすもす つだかてん",
  "target_029": "がすと おかやましもなかのてん",
  "target_030": "みちのえき くめのさと",
  "home-test-001": "じっけんようちゅうしゃじょう。じたくちゅうしゃじょう、りあるたいむよう",
  "home-video-demo-001": "じっけんようちゅうしゃじょう。じたくちゅうしゃじょう、ろくがよう",
  "home-voice-test-001": "じっけんようちゅうしゃじょう。おんせいてすとよう",
  "nikko-test-001": "みちのえき にっこう ろくがじっけん",
  "ous-main-gate-experiment": "じっけんようちゅうしゃじょう、おかやまりかだいがくせいもん",
});
const JAPANESE_DIGITS = ["ぜろ", "いち", "に", "さん", "よん", "ご", "ろく", "なな", "はち", "きゅう"];
function japaneseNumber(value) {
  const digits = String(value).normalize("NFKC");
  const n = Number(digits);
  if (!/^\d+$/.test(digits)) return digits;
  if (!Number.isSafeInteger(n) || n > 9999) return [...digits].map(d => JAPANESE_DIGITS[Number(d)]).join("、");
  if (n === 0) return JAPANESE_DIGITS[0];
  const thousands = Math.floor(n / 1000), hundreds = Math.floor(n % 1000 / 100), tens = Math.floor(n % 100 / 10), ones = n % 10;
  return (thousands ? ({1:"せん",3:"さんぜん",8:"はっせん"}[thousands] || JAPANESE_DIGITS[thousands]+"せん") : "")
    + (hundreds ? ({1:"ひゃく",3:"さんびゃく",6:"ろっぴゃく",8:"はっぴゃく"}[hundreds] || JAPANESE_DIGITS[hundreds]+"ひゃく") : "")
    + (tens ? (tens === 1 ? "" : JAPANESE_DIGITS[tens])+"じゅう" : "") + (ones ? JAPANESE_DIGITS[ones] : "");
}
function japaneseSpaceReading(value) {
  const letters = ["えー","びー","しー","でぃー","いー","えふ","じー","えいち","あい","じぇー","けー","える","えむ","えぬ","おー","ぴー","きゅー","あーる","えす","てぃー","ゆー","ぶい","だぶりゅー","えっくす","わい","ぜっと"];
  return String(value).normalize("NFKC").replace(/[A-Za-z]/g, c => letters[c.toUpperCase().charCodeAt(0)-65]+"、")
    .replace(/\d+/g, japaneseNumber).replace(/[-‐–—]/g,"、").replace(/、+/g,"、").replace(/列/g,"れつ").replace(/区画/g,"くかく").replace(/、$/g,"");
}
function normalizeJapaneseSpeech(message) {
  const replacements = {"空き区画":"あきくかく","空き情報":"あきじょうほう","駐車区画":"ちゅうしゃくかく","駐車枠":"ちゅうしゃわく","駐車場":"ちゅうしゃじょう","区画":"くかく","列":"れつ","混雑":"こんざつ","満車":"まんしゃ","公道":"こうどう","順番待ち":"じゅんばんまち","通過":"つうか","停車":"ていしゃ","周囲":"しゅうい","現地":"げんち","普通車":"ふつうしゃ","入口":"いりぐち","再探索":"さいたんさく"};
  let text = String(message);
  const catalog = typeof FACILITY_CATALOG === "undefined" ? [] : FACILITY_CATALOG;
  for (const f of [...catalog].sort((a,b) => b.name.length-a.name.length)) {
    const reading = window.PARKING_SPEECH_READINGS[f.id];
    if (reading) for (const name of [f.displayName,f.name].filter(Boolean)) text = text.split(name).join(reading);
  }
  for (const [word,reading] of Object.entries(replacements)) text = text.split(word).join(reading);
  return text.replace(/([0-9０-９]+)番/g, (_,n) => japaneseNumber(n)+"ばん");
}

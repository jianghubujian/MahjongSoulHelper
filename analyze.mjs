// 牌效分析器：给定 14 张手牌（或 13 张 / 副露后 7、10 张），计算每种切牌的向听数、进张、听牌
// 用法: node analyze.mjs '<json>'   或从 stdin 读 JSON

import { calculateMinimumShanten } from "./third_party/killer_mortal_gui/shanten.js";
import { calculateUkeire } from "./third_party/killer_mortal_gui/efficiency.js";
import { readFileSync } from "node:fs";

export const LABELS = [
  "1m","2m","3m","4m","5m","6m","7m","8m","9m",
  "1p","2p","3p","4p","5p","6p","7p","8p","9p",
  "1s","2s","3s","4s","5s","6s","7s","8s","9s",
  "E","S","W","N","P","F","C"
];

function slot(i) {
  if (i < 9) return i + 1;
  if (i < 18) return i + 2;
  if (i < 27) return i + 3;
  return i + 4;
}

export function to38(counts34) {
  const a = new Array(38).fill(0);
  for (let i = 0; i < 34; i++) a[slot(i)] = counts34[i] | 0;
  return a;
}

export function slotOf(i) { return slot(i); }

function tile38To34(t) {
  if (t >= 1 && t <= 9) return t - 1;
  if (t >= 11 && t <= 19) return t - 2;
  if (t >= 21 && t <= 29) return t - 3;
  if (t >= 31 && t <= 37) return t - 4;
  return -1;
}

export function analyze(input) {
  const hand = input.hand.map(x => x | 0);
  const visible = (input.visible || new Array(34).fill(0)).map(x => x | 0);
  const melds = input.melds | 0;
  const total = hand.reduce((a, b) => a + b, 0);

  // 用东刻子占位补足到 13 张，让向听计算把副露算进去
  const base = to38(hand);
  let padded = total;
  let guard = 0;
  while (padded + melds * 3 < 13 && guard++ < 5) {
    base[slot(27)] += 3;
    padded += 3;
  }

  const remaining38 = new Array(38).fill(4);
  remaining38[0] = remaining38[10] = remaining38[20] = remaining38[30] = 0;
  for (let i = 0; i < 34; i++) {
    remaining38[slot(i)] -= hand[i] + visible[i];
    if (remaining38[slot(i)] < 0) remaining38[slot(i)] = 0;
  }

  const shantenFn = calculateMinimumShanten;

  // 13 张模式：直接给出向听与进张
  if (total % 3 === 1) {
    const sh = shantenFn(base);
    const uk = calculateUkeire(base, remaining38, shantenFn, sh);
    const tiles = uk.tiles.map(tile38To34).filter(t => t >= 0);
    return {
      mode: "13",
      total,
      shanten: sh,
      ukeire: uk.value,
      ukeire_tiles: tiles,
      ukeire_labels: tiles.map(t => LABELS[t]),
      is_tenpai: sh === 0,
      waits_labels: sh === 0 ? tiles.map(t => LABELS[t]) : [],
    };
  }

  // 14 张模式：对每张可切牌计算
  if (total % 3 === 2) {
    const options = [];
    for (let i = 0; i < 34; i++) {
      if (hand[i] <= 0) continue;
      const h38 = base.slice();
      h38[slot(i)]--;
      const sh = shantenFn(h38);
      const uk = calculateUkeire(h38, remaining38, shantenFn, sh);
      const tiles = uk.tiles.map(tile38To34).filter(t => t >= 0);
      options.push({
        discard: i,
        label: LABELS[i],
        shanten: sh,
        ukeire: uk.value,
        ukeire_tiles: tiles,
        ukeire_labels: tiles.map(t => LABELS[t]),
        is_tenpai: sh === 0,
        waits: sh === 0 ? tiles : [],
        waits_labels: sh === 0 ? tiles.map(t => LABELS[t]) : [],
      });
    }
    options.sort((a, b) => {
      if (a.shanten !== b.shanten) return a.shanten - b.shanten;
      return b.ukeire - a.ukeire;
    });
    const bestSh = options[0].shanten, bestUk = options[0].ukeire;
    const worstSh = options[options.length - 1].shanten, worstUk = options[options.length - 1].ukeire;
    for (const o of options) {
      o.is_best = o.shanten === bestSh && o.ukeire === bestUk;
      o.is_worst = o.shanten === worstSh && o.ukeire === worstUk;
    }
    if (options.length > 1 && bestSh === worstSh && bestUk === worstUk) {
      // 所有切牌等价
      for (const o of options) { o.is_worst = false; }
    }
    return {
      mode: "14",
      total,
      shanten_before: options[0].shanten,
      options,
    };
  }

  throw new Error("手牌张数不对：" + total);
}

// CLI
const isMain = process.argv[1] && process.argv[1].replace(/\\/g, "/").endsWith("analyze.mjs");
if (isMain) {
  let raw = process.argv[2];
  if (!raw) raw = readFileSync(0, "utf8");
  try {
    console.log(JSON.stringify(analyze(JSON.parse(raw))));
  } catch (e) {
    console.log(JSON.stringify({ error: String(e && e.message || e) }));
    process.exit(2);
  }
}


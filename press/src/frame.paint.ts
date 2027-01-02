import { createCanvas, Path2D, type Canvas, type Image, type ImageData, type SKRSContext2D } from "@napi-rs/canvas";
import { phaseName, type Catalogue, type Firmament } from "./firmament.ts";
import { planetName, planetStroke } from "./planets.ts";

/** Paints the frame of a night. The art takes 3000 by 4000 units; the sheet has the same width and may go on above and below it. */
type Ctx = SKRSContext2D;
export const SHEET = { w: 3000, h: 4000 };
/** Where the sheet begins and ends, counted from the top of the art. */
export interface Reach { top: number; bottom: number }
export interface Words { title: string; names: string; when: string; where: string; coordinates: string; /** Local hour, from 0 to 24, or null when nobody knows it. */ hour: number | null }
export interface Palette {
  ground: [string, string, string]; glow: [string, string]; /** Engraved lines over the ground. */ line: string; /** Title, from top to bottom. */ title: [string, string, string]; text: string; paper: boolean;
  /** Flat colours of the simple models. */
  flat: { ground: string; ink: string; accent: string };
}
export const PALETTES: Record<string, Palette> = {
  ruby: { ground: ["#7d1a30", "#4a0c1b", "#1f050c"], glow: ["#b9683a", "#8f1f3c"], line: "#d2ad70", title: ["#f0dfb8", "#cda662", "#8f6530"], text: "#f3e3c8", paper: false, flat: { ground: "#5c0f20", ink: "#f8ecd9", accent: "#d0a768" } },
  wine: { ground: ["#4f1122", "#26070f", "#0f0306"], glow: ["#a85f33", "#7d1c38"], line: "#cfa96c", title: ["#f0dfb8", "#cda662", "#8f6530"], text: "#f2e0c4", paper: false, flat: { ground: "#340b17", ink: "#f8ecd9", accent: "#cba468" } },
  letter: { ground: ["#fffaf000", "#c9a46a33", "#7a4a1a80"], glow: ["#ffe2a0", "#d98a4a"], line: "#6e4212", title: ["#9a1c32", "#7c1226", "#4f0a18"], text: "#3b1a16", paper: true, flat: { ground: "#f7f1e2", ink: "#2c1d18", accent: "#94642a" } },
  black: { ground: ["#2a2321", "#130f0e", "#070504"], glow: ["#8f5c30", "#4a332c"], line: "#c6a26a", title: ["#f0dfb8", "#cda662", "#8f6530"], text: "#efe1c8", paper: false, flat: { ground: "#100d0c", ink: "#f8f1e4", accent: "#c9a468" } },
};
export type Model = "watch" | "line" | "atlas";
export const C = { x: 1500, y: 1700 }, R = 985;
export const DIAL = { rim: R + 26, mark: R + 120, hours: R + 262, edge: R + 306 };
/** Each family goes on in its extended letters, and the hand in the text face, so no name loses a letter. */
export const CAPS = '"Cinzel", "Cinzel Extended"', TEXT = '"Cormorant Garamond", "Cormorant Garamond Extended"';
const TITLE = `"Cinzel Decorative", ${CAPS}`, HAND = `"Petit Formal Script", "Petit Formal Script Extended", ${TEXT}`;
/** Old gold: worn, with little shine. */
const GOLD = ["#4f3513", "#cdb079", "#8d672f", "#ddc896", "#6b4a1d", "#b9965a", "#452d0f", "#c3a36b"];
const ROMAN = ["XXIV", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX", "XXI", "XXII", "XXIII"];
const WINDS = ["NORTE", "LESTE", "SUL", "OESTE"];
const rad = (deg: number) => (deg * Math.PI) / 180;

function dice(seed: number) {
  return () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;
}
function sheet(w: number, h: number) {
  return createCanvas(w, h).getContext("2d");
}
/** Runs a drawing with the origin at a point of a circle; 0 is the top and angles follow the clock. */
export function at(c: Ctx, deg: number, r: number, draw: () => void, x = C.x, y = C.y) {
  c.save();
  c.translate(x, y);
  c.rotate(rad(deg));
  c.translate(0, -r);
  draw();
  c.restore();
}
export function circle(c: Ctx, r: number, x = C.x, y = C.y) {
  c.beginPath();
  c.arc(x, y, r, 0, 7);
}
export function band(c: Ctx, inner: number, outer: number, fill: string | ReturnType<typeof metal>) {
  c.beginPath();
  c.arc(C.x, C.y, outer, 0, Math.PI * 2);
  c.closePath();
  c.moveTo(C.x + inner, C.y);
  c.arc(C.x, C.y, inner, 0, Math.PI * 2, true);
  c.fillStyle = fill;
  c.fill();
}
export function metal(c: Ctx, turn = 0.6, x = C.x, y = C.y) {
  const g = c.createConicGradient(turn, x, y), n = GOLD.length * 2;
  for (let i = 0; i <= n; i++) g.addColorStop(i / n, GOLD[i % GOLD.length]);
  return g;
}
export function spark(c: Ctx, x: number, y: number, long: number, short = long * 0.62, waist = 0.07) {
  c.beginPath();
  for (let i = 0; i < 8; i++) {
    const a = (i * Math.PI) / 4, k = i % 2 ? long * waist : i % 4 ? short : long;
    c.lineTo(x + Math.sin(a) * k, y - Math.cos(a) * k);
  }
  c.closePath();
  c.fill();
}
export function halo(c: Ctx, x: number, y: number, r: number, color: string, strength: number) {
  const g = c.createRadialGradient(x, y, 0, x, y, r);
  c.save();
  c.globalAlpha *= strength;
  for (const [stop, alpha] of [[0, "ff"], [0.12, "b0"], [0.35, "42"], [0.65, "12"], [1, "00"]] as const) g.addColorStop(stop, color + alpha);
  c.fillStyle = g;
  c.fillRect(x - r, y - r, r * 2, r * 2);
  c.restore();
}
function gear(c: Ctx, x: number, y: number, r: number, teeth: number) {
  c.beginPath();
  for (let i = 0; i < teeth * 4; i++) {
    const a = ((i + 0.5) / (teeth * 4)) * Math.PI * 2, k = i % 4 < 2 ? r : r * 0.9;
    c.lineTo(x + Math.cos(a) * k, y + Math.sin(a) * k);
  }
  c.closePath();
  c.stroke();
  for (const k of [0.8, 0.74, 0.3, 0.12]) {
    circle(c, r * k, x, y);
    c.stroke();
  }
  for (let i = 0; i < 8; i++) at(c, i * 45 + 10, 0, () => {
    c.beginPath();
    c.moveTo(-r * 0.035, -r * 0.3);
    c.quadraticCurveTo(-r * 0.015, -r * 0.55, -r * 0.05, -r * 0.74);
    c.moveTo(r * 0.035, -r * 0.3);
    c.quadraticCurveTo(r * 0.015, -r * 0.55, r * 0.05, -r * 0.74);
    c.stroke();
  }, x, y);
}
/** Letters along a circle. Those of the lower half turn around so they can be read. */
export function curved(c: Ctx, text: string, deg: number, r: number, gap: number) {
  const under = Math.cos(rad(deg)) < -0.01, side = under ? -1 : 1, widths = [...text].map((l) => c.measureText(l).width + gap);
  let along = -widths.reduce((a, b) => a + b, 0) / 2;
  [...text].forEach((letter, i) => {
    at(c, deg + (side * (along + widths[i] / 2) * 180) / Math.PI / r, r, () => {
      if (under) c.rotate(Math.PI);
      c.fillText(letter, 0, 0);
    });
    along += widths[i];
  });
}
function spaced(c: Ctx, text: string, x: number, y: number, gap: number) {
  const widths = [...text].map((l) => c.measureText(l).width + gap);
  let left = x - (widths.reduce((a, b) => a + b, 0) - gap) / 2;
  c.save();
  c.textAlign = "left";
  [...text].forEach((letter, i) => {
    c.fillText(letter, left, y);
    left += widths[i];
  });
  c.restore();
}
/** Chooses the largest size at which the words fit. */
function fit(c: Ctx, text: string, font: (size: number) => string, size: number, width: number) {
  c.font = font(size);
  const wide = c.measureText(text).width;
  if (wide > width) c.font = font((size * width) / wide);
}

export function ground(c: Ctx, p: Palette, paper: Image, { top, bottom }: Reach) {
  if (p.paper) c.drawImage(paper, 0, top, SHEET.w, bottom - top);
  const g = c.createRadialGradient(C.x, C.y - 200, 300, C.x, C.y + 200, 2700);
  p.ground.forEach((color, i) => g.addColorStop(i / 2, color));
  c.fillStyle = g;
  c.fillRect(0, top, SHEET.w, bottom - top);
  c.save();
  if (!p.paper) c.globalCompositeOperation = "lighter";
  halo(c, 1500, 3000, 1700, p.glow[0], p.paper ? 0.5 : 0.34);
  halo(c, 250, 700, 1500, p.glow[1], 0.3);
  halo(c, 2850, 2300, 1500, p.glow[1], 0.24);
  c.restore();
  // Grain, so large areas do not look like plastic.
  const grain = sheet(256, 256), roll = dice(7), dots = grain.createImageData(256, 256);
  for (let i = 0; i < dots.data.length; i += 4) {
    dots.data[i] = dots.data[i + 1] = dots.data[i + 2] = roll() > 0.5 ? 255 : 0;
    dots.data[i + 3] = roll() * 15;
  }
  grain.putImageData(dots, 0, 0);
  c.fillStyle = c.createPattern(grain.canvas, "repeat")!;
  c.fillRect(0, top, SHEET.w, bottom - top);
}
/** Faint engravings behind the watch and the double line around everything. */
export function engraving(c: Ctx, p: Palette, { top, bottom }: Reach) {
  c.save();
  c.strokeStyle = c.fillStyle = p.line;
  c.lineWidth = 3;
  c.globalAlpha = p.paper ? 0.3 : 0.2;
  for (const r of [DIAL.edge + 90, DIAL.edge + 104, DIAL.edge + 330, DIAL.edge + 560]) {
    circle(c, r);
    c.stroke();
  }
  for (let i = 0; i < 144; i++) at(c, i * 2.5, DIAL.edge + 104, () => c.fillRect(-1.5, i % 6 ? -26 : -70, 3, i % 6 ? 26 : 70));
  for (let i = 0; i < 48; i++) at(c, i * 7.5 + 3.75, DIAL.edge + 330, () => {
    c.beginPath();
    c.moveTo(-9, 0);
    c.lineTo(0, i % 2 ? -1500 : -210);
    c.lineTo(9, 0);
    c.globalAlpha = i % 2 ? 0.045 : p.paper ? 0.24 : 0.15;
    c.fill();
  });
  c.globalAlpha = p.paper ? 0.42 : 0.3;
  gear(c, 190, bottom - 170, 560, 30);
  gear(c, 2810, bottom - 170, 560, 30);
  gear(c, 770, bottom - 40, 250, 18);
  gear(c, 2230, bottom - 40, 250, 18);
  c.restore();

  c.save();
  c.strokeStyle = c.fillStyle = metal(c, 0.3, 1500, 2000);
  const frame = (m: number, cut: number, width: number) => {
    const [l, t, r, b] = [m, top + m, SHEET.w - m, bottom - m];
    c.lineWidth = width;
    c.beginPath();
    c.moveTo(l + cut, t);
    c.lineTo(r - cut, t);
    c.arc(r, t, cut, Math.PI, Math.PI / 2, true);
    c.lineTo(r, b - cut);
    c.arc(r, b, cut, -Math.PI / 2, Math.PI, true);
    c.lineTo(l + cut, b);
    c.arc(l, b, cut, 0, -Math.PI / 2, true);
    c.lineTo(l, t + cut);
    c.arc(l, t, cut, Math.PI / 2, 0, true);
    if (p.paper) {
      c.save();
      c.lineWidth = width + 5;
      c.strokeStyle = "#5b360c";
      c.stroke();
      c.restore();
    }
    c.stroke();
  };
  frame(84, 150, 11);
  frame(116, 176, 3.5);
  for (const [x, y] of [[84, top + 84], [SHEET.w - 84, top + 84], [84, bottom - 84], [SHEET.w - 84, bottom - 84]]) {
    spark(c, x + Math.sign(1500 - x) * 52, y + Math.sign(2000 - y) * 52, 92, 92);
    c.lineWidth = 4;
    circle(c, 34, x + Math.sign(1500 - x) * 52, y + Math.sign(2000 - y) * 52);
    c.stroke();
  }
  for (const x of [84, SHEET.w - 84]) for (const y of [C.y]) spark(c, x, y, 120, 30);
  c.restore();
}
export function chain(c: Ctx) {
  const links = (from: [number, number], low: [number, number], to: [number, number]) => {
    const spot = (t: number) => [0, 1].map((i) => (1 - t) ** 2 * from[i] + 2 * t * (1 - t) * low[i] + t * t * to[i]);
    let [x, y] = from, n = 0;
    for (let t = 0; t <= 1; t += 0.001) {
      const [nx, ny] = spot(t), far = Math.hypot(nx - x, ny - y);
      if (far < 27) continue;
      c.save();
      c.translate((x + nx) / 2, (y + ny) / 2);
      c.rotate(Math.atan2(ny - y, nx - x));
      c.beginPath();
      c.ellipse(0, 0, 21, n % 2 ? 4 : 12, 0, 0, 7);
      c.lineWidth = 7;
      c.strokeStyle = "#5b360c";
      c.stroke();
      c.lineWidth = 4;
      c.strokeStyle = n % 2 ? "#d8c08a" : "#a98046";
      c.stroke();
      c.restore();
      [x, y] = [nx, ny];
      n++;
    }
  };
  const top = C.y - DIAL.edge - 128;
  c.fillStyle = "#bd9a5f";
  for (const x of [124, SHEET.w - 124]) spark(c, x, 560, 62, 62, 0.16);
  links([136, 560], [820, 640], [1500 - 62, top - 20]);
  links([SHEET.w - 136, 560], [2180, 640], [1500 + 62, top - 20]);
}
/** The body of the watch: shadow, crown, serrated edge and the gold around the dial. */
export function crown(c: Ctx) {
  c.save();
  c.shadowColor = "#000000d0";
  c.shadowBlur = (150 * c.canvas.width) / SHEET.w;
  c.shadowOffsetY = (70 * c.canvas.width) / SHEET.w;
  circle(c, DIAL.edge);
  c.fillStyle = "#0c0406";
  c.fill();
  c.restore();
  // Crown and loop.
  const top = C.y - DIAL.edge;
  for (const [width, color] of [[40, "#4a2c0a"], [28, metal(c, 0, 1500, top - 128)]] as const) {
    c.lineWidth = width;
    c.strokeStyle = color;
    circle(c, 74, 1500, top - 128);
    c.stroke();
  }
  const neck = c.createLinearGradient(1430, 0, 1570, 0);
  ["#4a2d0d", "#cfb37c", "#8b632b", "#dcc896", "#4a2d0d"].forEach((color, i) => neck.addColorStop(i / 4, color));
  c.fillStyle = neck;
  c.beginPath();
  c.roundRect(1434, top - 62, 132, 44, 14);
  c.roundRect(1452, top - 24, 96, 40, 6);
  c.fill();
  c.fillStyle = "#4a2c0a80";
  for (let x = 1446; x < 1560; x += 14) c.fillRect(x, top - 58, 4, 36);

  // Serrated edge and its gold rim.
  for (let i = 0; i < 240; i++) at(c, i * 1.5, DIAL.edge, () => {
    c.fillStyle = i % 2 ? "#bf9c61" : "#6a4719";
    c.fillRect(-9, -9, 15, 20);
  });
  band(c, DIAL.hours, DIAL.edge, metal(c));
  band(c, DIAL.hours + 15, DIAL.hours + 24, "#3d240855");
}
function watchCase(c: Ctx, hour: number | null) {
  crown(c);
  const steel = c.createConicGradient(0.5, C.x, C.y), tones = ["#1c070d", "#5b2130", "#250a12", "#431622", "#170509", "#6d2c3b", "#210910", "#3b121d"];
  [...tones, tones[0]].forEach((tone, i) => steel.addColorStop(i / tones.length, tone));
  band(c, DIAL.mark, DIAL.hours, steel);
  const roll = dice(11);
  for (let i = 0; i < 2200; i++) at(c, roll() * 360, DIAL.mark, () => {
    c.fillStyle = i % 2 ? `rgba(240,208,176,${roll() * 0.14})` : `rgba(10,0,3,${roll() * 0.34})`;
    c.fillRect(0, -(DIAL.hours - DIAL.mark), 2.5, DIAL.hours - DIAL.mark);
  });
  band(c, R, DIAL.mark, "#16060b");
  band(c, DIAL.mark - 7, DIAL.mark + 9, metal(c, 2));
  band(c, DIAL.hours - 20, DIAL.hours - 15, "#bf9c6199");
  const middle = (DIAL.mark + DIAL.hours) / 2 - 2;
  c.textAlign = "center";
  c.textBaseline = "middle";
  ROMAN.forEach((numeral, i) => at(c, i * 15, middle, () => {
    const great = i % 6 === 0;
    if (i > 6 && i < 18) c.rotate(Math.PI);
    c.font = `700 ${great ? 74 : 56}px ${CAPS}`;
    c.fillStyle = "#1a0f04";
    c.fillText(numeral, 3, 6);
    c.fillStyle = great ? "#fff0c6" : "#eac987";
    c.fillText(numeral, 0, 2);
  }));
  for (let i = 0; i < 96; i++) if (i % 4) at(c, i * 3.75, DIAL.mark + 18, () => {
    c.fillStyle = "#bf9c61";
    c.fillRect(-2, -(i % 2 ? 10 : 22), 4, i % 2 ? 10 : 22);
  });
  for (let i = 0; i < 24; i++) at(c, i * 15 + 7.5, middle, () => spark(c, 0, 0, 24, 15, 0.2));
  // Compass: the east lies on the left, as for who looks up.
  for (let i = 0; i < 360; i += 2) at(c, i, R + 30, () => {
    const great = i % 10 === 0;
    c.fillStyle = great ? "#ffe3a4" : "#a98342";
    c.fillRect(-1.6, great ? -24 : -13, great ? 4 : 3, great ? 24 : 13);
  });
  c.fillStyle = "#ffe7b4";
  c.font = `700 42px ${CAPS}`;
  WINDS.forEach((wind, i) => curved(c, wind, -i * 90, R + 82, 12));
  c.fillStyle = "#c79d55";
  for (let i = 0; i < 4; i++) for (const side of [-1, 1]) at(c, i * 90 + side * 10.5, R + 82, () => spark(c, 0, 0, 20, 20, 0.16));
  if (hour !== null) at(c, hour * 15, middle, () => {
    c.save();
    c.globalCompositeOperation = "lighter";
    halo(c, 0, 0, 230, "#c98646", 0.9);
    c.restore();
    c.fillStyle = "#2c1804";
    spark(c, 0, 4, 236, 104, 0.125);
    const gold = c.createLinearGradient(-60, 0, 60, 0);
    for (const [stop, color] of [[0, "#a8702c"], [0.49, "#e8d7ac"], [0.51, "#ab7f42"], [1, "#8a5818"]] as const) gold.addColorStop(stop, color);
    c.fillStyle = gold;
    spark(c, 0, 4, 222, 92, 0.11);
    c.fillStyle = metal(c, 0, 0, 0);
    circle(c, 27, 0, 4);
    c.fill();
    c.fillStyle = "#7c1226";
    circle(c, 18, 0, 4);
    c.fill();
    c.fillStyle = "#d98a7c";
    circle(c, 5, -6, -3);
    c.fill();
  });
}

function heaven(c: Ctx, sky: Firmament, milky: ImageData) {
  const deep = c.createRadialGradient(C.x, C.y - 160, 60, C.x, C.y, R);
  for (const [stop, color] of [[0, "#0e0307"], [0.45, "#1c060d"], [0.76, "#34101b"], [0.91, "#521a26"], [1, "#74392f"]] as const) deep.addColorStop(stop, color);
  c.fillStyle = deep;
  c.fillRect(C.x - R, C.y - R, R * 2, R * 2);
  milkyWay(c, sky, milky);
}
/** The Milky Way, seen from this place at this moment; in one flat colour when a tone is given. */
function milkyWay(c: Ctx, sky: Firmament, milky: ImageData, tone?: string) {
  const n = 420, soft = sheet(n, n), dust = soft.createImageData(n, n), { width, height } = milky;
  const light = (ra: number, dec: number) => {
    const x = (ra / 360) * width - 0.5, y = Math.min(height - 1.01, Math.max(0, ((90 - dec) / 180) * height - 0.5)), x0 = Math.floor(x), y0 = Math.floor(y), fx = x - x0, fy = y - y0;
    const v = (i: number, j: number) => milky.data[(((i + width) % width) + j * width) * 4];
    return ((v(x0, y0) * (1 - fx) + v(x0 + 1, y0) * fx) * (1 - fy) + (v(x0, y0 + 1) * (1 - fx) + v(x0 + 1, y0 + 1) * fx) * fy) / 255;
  };
  for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
    const x = (i / (n - 1)) * 2 - 1, y = (j / (n - 1)) * 2 - 1;
    if (x * x + y * y > 1.01) continue;
    const [ra, dec] = sky.seen(x, y), glow = light(ra, dec), k = (j * n + i) * 4;
    // Veins that follow the sky, not the paper.
    const a = ra / 57.3, b = dec / 57.3, px = Math.cos(b) * Math.cos(a) * 9, py = Math.cos(b) * Math.sin(a) * 9, pz = Math.sin(b) * 9;
    const vein = 0.72 + 0.16 * Math.sin(px * 2.1 + Math.sin(py * 3.3)) + 0.13 * Math.sin(py * 4.7 + pz * 3.1) + 0.11 * Math.sin(pz * 8.3 + px * 6.1 + Math.sin(py * 7));
    const v = glow * vein, hot = glow * glow;
    dust.data[k] = 150 + 92 * hot;
    dust.data[k + 1] = 84 + 96 * hot;
    dust.data[k + 2] = 84 + 58 * hot;
    dust.data[k + 3] = Math.min(255, 255 * v * 0.98);
  }
  soft.putImageData(dust, 0, 0);
  if (tone) {
    soft.globalCompositeOperation = "source-in";
    soft.fillStyle = tone;
    soft.fillRect(0, 0, n, n);
  }
  c.save();
  if (tone) c.globalAlpha = 0.17;
  else c.globalCompositeOperation = "lighter";
  c.imageSmoothingQuality = "high";
  c.drawImage(soft.canvas, C.x - R, C.y - R, R * 2, R * 2);
  c.restore();
}
const tint = (bv: number) => (bv < 0 ? "#fffdf8" : bv < 0.3 ? "#fffaf0" : bv < 0.6 ? "#fff8ea" : bv < 1 ? "#ffe7bd" : bv < 1.45 ? "#ffcf93" : "#ffb07a");

/** Traces the lines of each constellation and lets who calls ink them. */
function figures(c: Ctx, sky: Firmament, book: Catalogue, ink: (rank: number) => void) {
  for (const { lines, rank } of book.figures) for (const line of lines) {
    const spots = line.map(([ra, dec]) => sky.spot(ra, dec));
    c.beginPath();
    spots.forEach((s, i) => {
      if (!i) return;
      const before = spots[i - 1];
      if (s.up < -0.1 && before.up < -0.1) return;
      // Each line stops a little before its stars.
      const [x0, y0, x1, y1] = [C.x + before.x * R, C.y + before.y * R, C.x + s.x * R, C.y + s.y * R], long = Math.hypot(x1 - x0, y1 - y0), gap = Math.min(0.3, 17 / long);
      c.moveTo(x0 + (x1 - x0) * gap, y0 + (y1 - y0) * gap);
      c.lineTo(x1 - (x1 - x0) * gap, y1 - (y1 - y0) * gap);
    });
    ink(rank);
  }
}
function stars(c: Ctx, sky: Firmament, book: Catalogue) {
  const X = (x: number) => C.x + x * R, Y = (y: number) => C.y + y * R;
  c.save();
  // Heights of 30 and 60 degrees.
  c.strokeStyle = "#e9c98a";
  c.lineWidth = 2;
  c.setLineDash([3, 15]);
  c.globalAlpha = 0.4;
  for (const height of [30, 60]) {
    circle(c, R * Math.tan(rad((90 - height) / 2)));
    c.stroke();
  }
  c.setLineDash([]);
  c.restore();

  c.save();
  c.lineCap = c.lineJoin = "round";
  figures(c, sky, book, (rank) => {
    c.strokeStyle = "#dcbd84";
    c.globalAlpha = rank < 3 ? 0.13 : 0.06;
    c.lineWidth = 12;
    c.stroke();
    c.globalAlpha = rank < 3 ? 0.82 : 0.4;
    c.lineWidth = rank < 3 ? 3.6 : 2.6;
    c.stroke();
  });
  c.restore();

  c.save();
  c.globalCompositeOperation = "lighter";
  for (let i = book.stars.length - 4; i >= 0; i -= 4) {
    const s = sky.spot(book.stars[i] / 100, book.stars[i + 1] / 100);
    if (s.up < 0) continue;
    const mag = book.stars[i + 2] / 100, color = tint(book.stars[i + 3] / 100), x = X(s.x), y = Y(s.y), size = Math.min(17, 1.9 * 1.38 ** (6 - mag));
    if (mag < 4.2) halo(c, x, y, size * 6.5, color, mag < 2 ? 0.6 : 0.24);
    c.fillStyle = color;
    circle(c, size, x, y);
    c.globalAlpha = mag > 5 ? 0.66 : mag > 4 ? 0.85 : 1;
    c.fill();
    c.globalAlpha = 1;
    if (mag < 2.1) {
      c.fillStyle = color + "d9";
      spark(c, x, y, size * 7.5, size * 7.5, 0.035);
      c.fillStyle = "#ffffff";
      circle(c, size * 0.72, x, y);
      c.fill();
    }
  }
  c.restore();
}
type Box = [x: number, y: number, w: number, h: number];
/** Writes the name of a planet or of the Moon on the first free side. */
function call(c: Ctx, text: string, x: number, y: number, r: number, taken: Box[], font: string, color: string, around?: string) {
  c.font = font;
  const w = c.measureText(text).width / 2 + 14, sides = [[0, r + 38], [0, -r - 38], [r + w + 8, 0], [-r - w - 8, 0]];
  if (!sides.some(([dx, dy]) => tag(c, text, x + dx, y + dy, taken, font, color, false, around))) tag(c, text, x, y + r + 38, taken, font, color, true, around);
}
interface Seat { key: string; x: number; y: number; r: number }
/** Finds room for the Moon, the Sun and the planets that are up, each with the radius it asks for. */
function seated(c: Ctx, sky: Firmament, sizes: { moon: number; sun: number; planet: number }, thread: string, taken: Box[]) {
  const seats: Seat[] = [];
  const add = (key: string, { x, y, up }: { x: number; y: number; up: number }, r: number) => {
    if (up < 0.03) return;
    const real = { x: C.x + x * R, y: C.y + y * R }, seat: Seat = { key, r, ...real };
    // Who stands too close is drawn a little aside, tied to its real place by a thread.
    for (const other of seats) {
      const dx = seat.x - other.x, dy = seat.y - other.y, far = Math.hypot(dx, dy), free = other.r + r + 34;
      if (far >= free) continue;
      const k = far > 1 ? free / far : 0;
      [seat.x, seat.y] = k ? [other.x + dx * k, other.y + dy * k] : [other.x + free, other.y];
    }
    if (Math.hypot(seat.x - real.x, seat.y - real.y) > 1) {
      c.strokeStyle = c.fillStyle = thread;
      c.lineWidth = 3;
      c.beginPath();
      c.moveTo(real.x, real.y);
      c.lineTo(seat.x, seat.y);
      c.stroke();
      circle(c, 7, real.x, real.y);
      c.fill();
    }
    seats.push(seat);
    taken.push([seat.x, seat.y, r * 2 + 8, r * 2 + 8]);
  };
  add("moon", sky.moon, sizes.moon);
  for (const p of sky.planets) add(p.key, p, p.key === "sun" ? sizes.sun : sizes.planet);
  return seats;
}
function wanderers(c: Ctx, sky: Firmament, taken: Box[]) {
  const { moon } = sky, seats = seated(c, sky, { moon: 62, sun: 46, planet: 31 }, "#ffe3a4", taken);
  for (const { key, x, y, r } of seats) {
    c.save();
    c.globalCompositeOperation = "lighter";
    if (key === "moon") halo(c, x, y, 330, "#fff0c4", 0.25 + 0.45 * moon.light);
    else halo(c, x, y, r * 4.5, "#c98646", key === "sun" ? 1 : 0.6);
    c.restore();
  }
  for (const { key, x, y, r } of seats) {
    if (key === "moon") {
      lune(c, x, y, r, moon.light, moon.sun);
      continue;
    }
    circle(c, r + 7, x, y);
    c.fillStyle = metal(c, 0.8, x, y);
    c.fill();
    circle(c, r, x, y);
    c.fillStyle = "#2b0b14";
    c.fill();
    c.save();
    c.translate(x, y);
    c.scale((r * 1.18) / 20, (r * 1.18) / 20);
    c.strokeStyle = "#ffe9b4";
    c.lineWidth = 2.1;
    c.lineCap = c.lineJoin = "round";
    c.stroke(new Path2D(planetStroke(key)));
    c.restore();
  }
  for (const { key, x, y, r } of seats) call(c, planetName(key), x, y, r, taken, `700 ${key === "moon" ? 36 : 32}px ${CAPS}`, "#fff0c8");
}
/** The Moon with its real light; `sun` is the direction of the lit side. */
function lune(c: Ctx, x: number, y: number, r: number, light: number, sun: number) {
  c.save();
  c.translate(x, y);
  circle(c, r, 0, 0);
  c.fillStyle = "#3a1d22";
  c.fill();
  c.strokeStyle = "#ffe9b466";
  c.lineWidth = r * 0.03;
  c.stroke();
  c.save();
  c.rotate(sun);
  c.beginPath();
  c.arc(0, 0, r, -Math.PI / 2, Math.PI / 2);
  c.ellipse(0, 0, Math.abs(1 - 2 * light) * r, r, 0, Math.PI / 2, -Math.PI / 2, light < 0.5);
  c.clip();
  c.rotate(-sun);
  const g = c.createRadialGradient(-r * 0.25, -r * 0.3, r * 0.1, 0, 0, r);
  for (const [stop, color] of [[0, "#fffdf0"], [0.7, "#f8e5b4"], [1, "#d3a765"]] as const) g.addColorStop(stop, color);
  c.fillStyle = g;
  c.fillRect(-r, -r, r * 2, r * 2);
  for (const [mx, my, mr] of [[-0.35, -0.3, 0.3], [0.12, -0.42, 0.22], [0.35, -0.12, 0.2], [-0.45, 0.12, 0.24], [0.02, 0.05, 0.16], [0.28, 0.42, 0.12], [-0.15, 0.55, 0.1]]) {
    const sea = c.createRadialGradient(mx * r, my * r, 0, mx * r, my * r, mr * r);
    sea.addColorStop(0, "#b48b5570");
    sea.addColorStop(0.7, "#b48b5548");
    sea.addColorStop(1, "#b48b5500");
    c.fillStyle = sea;
    c.fillRect(-r, -r, r * 2, r * 2);
  }
  c.restore();
  c.restore();
}
/** Writes a name unless it would cover another or leave the sky. */
function tag(c: Ctx, text: string, x: number, y: number, taken: Box[], font: string, color: string, always = false, around = "#18060bcc") {
  c.font = font;
  const w = c.measureText(text).width + 24, h = 46;
  const inside = [-1, 1].every((side) => Math.hypot(x + (side * w) / 2 - C.x, y - C.y) < R - 24);
  if (!always && (!inside || taken.some(([bx, by, bw, bh]) => Math.abs(bx - x) < (bw + w) / 2 && Math.abs(by - y) < (bh + h) / 2))) return false;
  taken.push([x, y, w, h]);
  c.save();
  c.textAlign = "center";
  c.textBaseline = "middle";
  c.lineJoin = "round";
  c.strokeStyle = around;
  c.lineWidth = 9;
  c.strokeText(text, x, y);
  c.fillStyle = color;
  c.fillText(text, x, y);
  c.restore();
  return true;
}
interface Tones { great: string; small: string; star: string; around?: string }
const GILT: Tones = { great: "#ffdc96e6", small: "#e6c68ad0", star: "#f4ead9" };
function names(c: Ctx, sky: Firmament, book: Catalogue, taken: Box[], tones = GILT) {
  // The small figures keep only their lines, or the sky would be covered by words.
  for (const rank of [1, 2]) for (const f of book.figures) {
    if (f.rank !== rank) continue;
    const s = sky.spot(...f.at);
    if (s.up < 0.16) continue;
    const x = C.x + s.x * R, tall = f.lines.flat().map((at) => C.y + sky.spot(...at).y * R), low = Math.max(...tall);
    // A small figure keeps its name under it, a large one around it.
    const y = low - Math.min(...tall) < 190 ? low + 40 : C.y + s.y * R, font = `700 ${rank < 2 ? 34 : 29}px ${CAPS}`;
    // Tries a few places around the middle of the figure.
    for (const [dx, dy] of [[0, 0], [0, 52], [0, -52], [80, 30], [-80, 30]])
      if (tag(c, f.name.toUpperCase(), x + dx, y + dy, taken, font, rank < 2 ? tones.great : tones.small, false, tones.around)) break;
  }
  for (const [i, name] of Object.entries(book.named)) {
    const s = sky.spot(book.stars[+i * 4] / 100, book.stars[+i * 4 + 1] / 100), x = C.x + s.x * R, y = C.y + s.y * R;
    if (s.up > 0.12) for (const dy of [50, -50]) if (tag(c, name, x, y + dy, taken, `600 italic 36px ${TEXT}`, tones.star, false, tones.around)) break;
  }
}
/** Glass over the sky and the shade of the rim. */
export function glass(c: Ctx) {
  const shade = c.createRadialGradient(C.x, C.y, R * 0.86, C.x, C.y, R);
  shade.addColorStop(0, "#00000000");
  shade.addColorStop(1, "#0a0204cc");
  c.fillStyle = shade;
  c.fillRect(C.x - R, C.y - R, R * 2, R * 2);
  const shine = c.createLinearGradient(C.x - R, C.y - R, C.x + R * 0.3, C.y + R * 0.4);
  for (const [stop, color] of [[0, "#ffffff2e"], [0.34, "#ffffff12"], [0.35, "#ffffff00"], [1, "#ffffff00"]] as const) shine.addColorStop(stop, color);
  c.fillStyle = shine;
  c.fillRect(C.x - R, C.y - R, R * 2, R * 2);
}
/** What was up there. */
function facts(sky: Firmament, book: Catalogue): [string, string][] {
  const seen = sky.planets.filter((body) => body.key !== "sun" && body.up > 0).map((body) => planetName(body.key));
  return [
    ["Lua", phaseName(sky.moon.phase)],
    ["No alto do céu", book.figures.find((f) => f.id === sky.zenith)?.name ?? ""],
    ["Planetas no céu", seen.length ? new Intl.ListFormat("pt-BR").format(seen) : "Nenhum"],
  ];
}
export function caption(c: Ctx, p: Palette, words: Words, facts: [string, string][]) {
  c.textAlign = "center";
  c.textBaseline = "alphabetic";
  const gold = c.createLinearGradient(0, 3150, 0, 3310);
  p.title.forEach((color, i) => gold.addColorStop(i / 2, color));
  c.save();
  if (!p.paper) {
    c.shadowColor = "#000000cc";
    c.shadowBlur = (26 * c.canvas.width) / SHEET.w;
    c.shadowOffsetY = (8 * c.canvas.width) / SHEET.w;
  }
  c.fillStyle = gold;
  fit(c, words.title, (size) => `700 ${size}px ${TITLE}`, 168, 2380);
  c.fillText(words.title, 1500, 3302);
  c.restore();
  c.fillStyle = p.text;
  let y = 3418;
  if (words.names) {
    fit(c, words.names, (size) => `400 ${size}px ${HAND}`, 104, 2000);
    c.fillText(words.names, 1500, y + 12);
    y += 66;
  }
  // A thread with a gem in the middle.
  const thread = c.createLinearGradient(700, 0, 2300, 0);
  for (const [stop, alpha] of [[0, "00"], [0.5, "ff"], [1, "00"]] as const) thread.addColorStop(stop, p.line + alpha);
  c.fillStyle = thread;
  c.fillRect(700, y + 4, 1600, 4);
  c.fillStyle = p.line;
  spark(c, 1500, y + 6, 40, 40, 0.3);
  c.fillStyle = p.text;
  c.font = `700 54px ${CAPS}`;
  spaced(c, words.when.toUpperCase(), 1500, y + 104, 7);
  c.font = `600 56px ${TEXT}`;
  c.fillText(`${words.where} (${words.coordinates})`, 1500, y + 176);
  facts.forEach(([label, value], i) => {
    const x = 1500 + (i - 1) * 720;
    c.fillStyle = p.line;
    c.font = `700 32px ${CAPS}`;
    spaced(c, label.toUpperCase(), x, 3774, 5);
    c.fillStyle = p.text;
    fit(c, value, (size) => `600 ${size}px ${TEXT}`, 50, 680);
    c.fillText(value, x, 3828);
  });
}
/** Gold in the air, outside the sky so it is never taken for a star. */
export function sparkle(c: Ctx, p: Palette, { top, bottom }: Reach) {
  const roll = dice(29);
  c.save();
  if (!p.paper) c.globalCompositeOperation = "lighter";
  for (let i = 0; i < (260 * (bottom - top)) / SHEET.h; i++) {
    const x = 150 + roll() * 2700, y = top + 150 + roll() * (bottom - top - 300), r = 2 + roll() ** 4 * 9;
    if (Math.hypot(x - C.x, y - C.y) < DIAL.edge + 30 || (y > 3150 && y < 3900 && Math.abs(x - 1500) < 1150)) continue;
    halo(c, x, y, r * 5, p.glow[0], 0.5);
    c.fillStyle = p.line;
    c.globalAlpha = 0.35 + roll() * 0.6;
    circle(c, r, x, y);
    c.fill();
    c.globalAlpha = 1;
  }
  c.fillStyle = p.paper ? p.line : "#fff0c8";
  for (const [x, y, size] of [[372, 1010, 70], [2640, 860, 96], [300, 2650, 90], [2716, 2810, 60], [560, 700, 44], [2420, 560, 40]]) {
    if (!p.paper) halo(c, x, y, size * 2.6, "#c9a064", 0.6);
    spark(c, x, y, size, size * 0.7, 0.06);
  }
  c.restore();
}

function plainMoon(c: Ctx, x: number, y: number, r: number, { moon }: Firmament, { flat: { ground, ink }, paper }: Palette) {
  c.save();
  c.translate(x, y);
  c.rotate(moon.sun);
  circle(c, r + 9, 0, 0);
  c.fillStyle = ground;
  c.fill();
  circle(c, r, 0, 0);
  c.fillStyle = paper ? ink : ground;
  c.fill();
  c.strokeStyle = ink;
  c.stroke();
  c.beginPath();
  c.arc(0, 0, r - 2, -Math.PI / 2, Math.PI / 2);
  c.ellipse(0, 0, Math.abs(1 - 2 * moon.light) * (r - 2), r - 2, 0, Math.PI / 2, -Math.PI / 2, moon.light < 0.5);
  c.fillStyle = paper ? ground : ink;
  c.fill();
  c.restore();
}
/** The sky in flat ink, as in an old atlas: the same stars, without glow. */
function plainSky(c: Ctx, sky: Firmament, book: Catalogue, p: Palette, milky: ImageData, named: boolean) {
  const { ground, ink, accent } = p.flat, taken: Box[] = [], around = ground + "e0";
  c.save();
  circle(c, R);
  c.clip();
  if (named) milkyWay(c, sky, milky, p.paper ? accent : ink);
  figures(c, sky, book, (rank) => {
    c.strokeStyle = named ? accent : ink;
    c.globalAlpha = (rank < 3 ? 0.75 : 0.45) * (named && !p.paper ? 0.85 : 1);
    c.lineWidth = named ? 2.4 : 2.8;
    c.stroke();
  });
  c.fillStyle = ink;
  for (let i = 0; i < book.stars.length; i += 4) {
    const s = sky.spot(book.stars[i] / 100, book.stars[i + 1] / 100), mag = book.stars[i + 2] / 100;
    if (s.up < 0) continue;
    circle(c, Math.min(15, 2 * 1.37 ** (6 - mag)), C.x + s.x * R, C.y + s.y * R);
    c.globalAlpha = mag > 5 ? 0.7 : 1;
    c.fill();
  }
  c.globalAlpha = 1;
  const seats = seated(c, named ? sky : { ...sky, planets: [] }, { moon: 44, sun: 32, planet: 22 }, accent, taken);
  c.lineWidth = 4;
  for (const { key, x, y, r } of seats) {
    if (key === "moon") plainMoon(c, x, y, r, sky, p);
    else for (const [size, color] of [[r, ground], [r * 0.45, accent]] as const) {
      circle(c, size, x, y);
      c.fillStyle = color;
      c.fill();
      c.strokeStyle = accent;
      c.stroke();
    }
  }
  if (named) for (const { key, x, y, r } of seats) call(c, planetName(key), x, y, r, taken, `700 30px ${CAPS}`, ink, around);
  if (named) names(c, sky, book, taken, { great: accent, small: accent + "d0", star: ink, around });
  c.restore();
}
/** Runs a drawing of the sky with its disc moved to another place and size. */
function disc(c: Ctx, x: number, y: number, r: number, draw: () => void) {
  c.save();
  c.translate(x, y);
  c.scale(r / R, r / R);
  c.translate(-C.x, -C.y);
  draw();
  c.restore();
}
/** One line around the sky, one around the sheet, and the words. */
function lineModel(c: Ctx, sky: Firmament, book: Catalogue, words: Words, p: Palette, milky: ImageData, { top, bottom }: Reach) {
  const { ground, ink } = p.flat;
  c.fillStyle = ground;
  c.fillRect(0, top, SHEET.w, bottom - top);
  disc(c, 1500, 1450, 1080, () => plainSky(c, sky, book, p, milky, false));
  c.strokeStyle = c.fillStyle = ink;
  c.lineWidth = 17;
  c.strokeRect(140, top + 140, SHEET.w - 280, bottom - top - 280);
  circle(c, 1080, 1500, 1450);
  c.stroke();
  c.textAlign = "center";
  c.textBaseline = "alphabetic";
  if (words.names) {
    fit(c, words.names, (size) => `400 ${size}px ${HAND}`, 176, 2300);
    c.fillText(words.names, 1500, 2900);
  }
  fit(c, words.title, (size) => `600 ${size}px ${TEXT}`, words.names ? 104 : 150, 2300);
  c.fillText(words.title, 1500, words.names ? 3090 : 2980);
  c.font = `700 44px ${CAPS}`;
  [words.when, words.where, words.coordinates].forEach((text, i) => spaced(c, text.toUpperCase(), 1500, 3480 + i * 84, 6));
}
/** A page of a star atlas: the names above, the sky with its own names, and a record at the foot. */
function atlasModel(c: Ctx, sky: Firmament, book: Catalogue, words: Words, p: Palette, milky: ImageData, { top, bottom }: Reach) {
  const { ground, ink, accent } = p.flat, X = 1500, Y = 2030, r = 1130;
  c.fillStyle = ground;
  c.fillRect(0, top, SHEET.w, bottom - top);
  c.textAlign = "center";
  c.textBaseline = "alphabetic";
  c.fillStyle = accent;
  if (words.names) {
    c.font = `700 48px ${CAPS}`;
    spaced(c, words.title.toUpperCase(), X, 380, 14);
  }
  c.fillStyle = ink;
  fit(c, words.names || words.title, (size) => `italic 600 ${size}px ${TEXT}`, 236, 2500);
  c.fillText(words.names || words.title, X, words.names ? 630 : 560);
  disc(c, X, Y, r, () => plainSky(c, sky, book, p, milky, true));
  c.strokeStyle = c.fillStyle = accent;
  c.lineWidth = 6;
  circle(c, r, X, Y);
  c.stroke();
  for (let i = 0; i < 72; i++) at(c, i * 5, r, () => c.fillRect(-1.5, i % 6 ? -20 : -38, 3, i % 6 ? 12 : 30), X, Y);
  c.font = `700 40px ${CAPS}`;
  c.textBaseline = "middle";
  WINDS.forEach((wind, i) => at(c, -i * 90, r + 76, () => {
    c.rotate(rad(i * 90));
    c.fillText(wind[0], 0, 0);
  }, X, Y));
  c.textBaseline = "alphabetic";
  c.fillRect(200, 3456, 2600, 3);
  c.textAlign = "left";
  const record: [string, string][] = [["Data", words.when], ["Lugar", words.where], ...facts(sky, book)], widths = [650, 560, 420, 400, 450];
  let left = 200;
  record.forEach(([label, value], i) => {
    c.fillStyle = accent;
    c.font = `700 27px ${CAPS}`;
    c.fillText(label.toUpperCase(), left, 3546);
    c.fillStyle = ink;
    fit(c, value, (size) => `600 ${size}px ${TEXT}`, 52, widths[i] - 46);
    c.fillText(value, left, 3616);
    if (i === 1) {
      c.fillStyle = accent;
      c.font = `600 40px ${TEXT}`;
      c.fillText(words.coordinates, left, 3674);
    }
    left += widths[i];
  });
}

/** The map of light of the Milky Way, ready to be read point by point. */
export function readable(image: Image) {
  const c = sheet(image.width, image.height);
  c.drawImage(image, 0, 0);
  return c.getImageData(0, 0, image.width, image.height);
}
export interface Material { book: Catalogue; milky: ImageData; paper: Image }
function watchModel(c: Ctx, sky: Firmament, words: Words, palette: Palette, { book, milky, paper }: Material, reach: Reach) {
  ground(c, palette, paper, reach);
  engraving(c, palette, reach);
  sparkle(c, palette, reach);
  chain(c);
  watchCase(c, words.hour);
  c.save();
  circle(c, R);
  c.clip();
  heaven(c, sky, milky);
  stars(c, sky, book);
  const taken: Box[] = [];
  wanderers(c, sky, taken);
  names(c, sky, book, taken);
  glass(c);
  c.restore();
  band(c, R - 5, DIAL.rim, metal(c, 1.4));
  caption(c, palette, words, facts(sky, book));
}
/** Covers the whole sheet with the name of the house, on the slant. It is part of the pixels of every preview. */
function watermark(c: Ctx, p: Palette) {
  const [ink, edge] = p.paper ? ["#5e1428", "#fffaf0"] : ["#f8ecd9", "#0f0306"], word = "Arcana", wide = 760, tall = 330;
  c.save();
  c.translate(SHEET.w / 2, SHEET.h / 2);
  c.rotate(rad(-32));
  c.textAlign = "center";
  c.textBaseline = "middle";
  c.lineJoin = "round";
  c.font = `700 104px ${TITLE}`;
  for (let j = -8; j <= 8; j++) for (let i = -4; i <= 4; i++) {
    const x = (i + (j % 2 ? 0.5 : 0)) * wide, y = j * tall;
    // A dark and a light ink, so it can be read over any part of the art.
    c.globalAlpha = 0.12;
    c.strokeStyle = edge;
    c.lineWidth = 7;
    c.strokeText(word, x, y);
    c.globalAlpha = 0.17;
    c.fillStyle = ink;
    c.fillText(word, x, y);
    spark(c, x + wide / 2, y, 42, 42, 0.16);
  }
  c.restore();
}
/** The sky over a place, in one of its models. */
export function skyModel(c: Ctx, model: Model, sky: Firmament, words: Words, palette: Palette, material: Material, reach: Reach) {
  if (model === "watch") watchModel(c, sky, words, palette, material, reach);
  else (model === "line" ? lineModel : atlasModel)(c, sky, material.book, words, palette, material.milky, reach);
}
/** Draws one sheet. A preview always carries the watermark. */
export function paint(width: number, height: number, palette: Palette, preview: boolean, art: (c: Ctx, reach: Reach) => void): Canvas {
  const c = sheet(width, height), scale = width / SHEET.w, spare = height / scale - SHEET.h;
  if (spare < 0) throw new Error("The sheet is too short for the art");
  c.scale(scale, scale);
  c.translate(0, spare / 2);
  art(c, { top: -spare / 2, bottom: SHEET.h + spare / 2 });
  if (preview) watermark(c, palette);
  return c.canvas;
}

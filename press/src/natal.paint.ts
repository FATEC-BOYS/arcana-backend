import { Path2D, type SKRSContext2D } from "@napi-rs/canvas";
import { at, band, C, CAPS, caption, chain, circle, crown, curved, DIAL, engraving, glass, ground, halo, metal, R, sparkle, spark, TEXT, type Material, type Palette, type Reach, type Words } from "./frame.paint.ts";
import { planetName, planetStroke } from "./planets.ts";
import { SIGNS } from "./signs.ts";

/** Paints the sky of a birth: the signs around, the planets in their houses and the threads between them. */
type Ctx = SKRSContext2D;
/** Everything here comes calculated; degrees are counted along the zodiac, from the start of Aries. */
export interface Natal {
  bodies: { key: string; longitude: number; retrograde: boolean; /** Degrees that it may be away from there, when nobody knows the hour. */ drift: number }[];
  /** The start of each house, the first one being the ascendant. Empty when nobody knows the hour. */
  cusps: number[];
  threads: { from: string; to: string; tense: boolean }[];
}
const RING = { signs: DIAL.hours - 232, seats: 815, houses: 612, heart: 540 }, MEDAL = 74;
const ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"];
/** The ascendant, the bottom, the descendant and the top of the sky, each with the house that it opens. */
const ANGLES: [house: number, name: string][] = [[0, "ASC"], [3, "FC"], [6, "DESC"], [9, "MC"]];
/** Past this drift, in degrees, the degree of a planet would be a guess. */
const ROUGH = 1;
/** Closest two medals may sit, in degrees. */
const GAP = 12.8;
const rad = (deg: number) => (deg * Math.PI) / 180, turn = (deg: number) => ((deg % 360) + 360) % 360;
const spot = (deg: number, r: number) => ({ x: C.x + Math.sin(rad(deg)) * r, y: C.y - Math.cos(rad(deg)) * r });

/** Neighbours push each other apart until every medal is seen, and keep their order. */
function seats(bodies: Natal["bodies"]) {
  const items = bodies.map((body) => ({ ...body, seat: body.longitude })).sort((a, b) => a.seat - b.seat);
  for (let pass = 0; pass < 80; pass++) items.forEach((item, i) => {
    const next = items[(i + 1) % items.length], far = turn(next.seat - item.seat), missing = GAP - far;
    if (items.length < 2 || missing <= 0) return;
    item.seat -= missing / 2;
    next.seat += missing / 2;
  });
  return items;
}
function engrave(c: Ctx, stroke: string, size: number, color: string, width = 1.9) {
  c.save();
  c.scale(size / 20, size / 20);
  c.lineCap = c.lineJoin = "round";
  for (const [shift, ink, w] of [[0.5, "#120406", width + 0.6], [0, color, width]] as const) {
    c.save();
    c.translate(0, shift);
    c.strokeStyle = ink;
    c.lineWidth = w;
    c.stroke(new Path2D(stroke));
    c.restore();
  }
  c.restore();
}
function signs(c: Ctx, clock: (longitude: number) => number) {
  const inner = RING.signs, outer = DIAL.hours, middle = (inner + outer) / 2;
  SIGNS.forEach(({ name, stroke }, i) => {
    const from = clock(i * 30), to = clock(i * 30 + 30), deep = c.createRadialGradient(C.x, C.y, inner, C.x, C.y, outer);
    for (const [stop, color] of (i % 2 ? [[0, "#22070e"], [0.55, "#4a1120"], [1, "#2b0911"]] : [[0, "#3a0c18"], [0.55, "#701a2f"], [1, "#43101d"]]) as [number, string][]) deep.addColorStop(stop, color);
    c.beginPath();
    c.arc(C.x, C.y, outer, rad(from - 90), rad(to - 90), true);
    c.arc(C.x, C.y, inner, rad(to - 90), rad(from - 90));
    c.closePath();
    c.fillStyle = deep;
    c.fill();
    at(c, clock(i * 30 + 15), middle + 26, () => {
      // Every sign stands upright for who reads the sheet.
      c.rotate(-rad(clock(i * 30 + 15)));
      engrave(c, stroke, 112, "#eed097", 1.7);
    });
    c.font = `700 34px ${CAPS}`;
    c.textAlign = "center";
    c.textBaseline = "middle";
    c.fillStyle = "#dcb878";
    curved(c, name.toUpperCase(), clock(i * 30 + 15), inner + 42, 7);
  });
  for (let i = 0; i < 12; i++) at(c, clock(i * 30), inner, () => {
    c.fillStyle = "#c39a58";
    c.fillRect(-3, inner - outer, 6, outer - inner);
    spark(c, 0, (inner - outer) / 2, 34, 20, 0.18);
  });
  band(c, outer - 7, outer + 8, metal(c, 2));
  band(c, inner - 9, inner + 7, metal(c, 1.2));
  for (let i = 0; i < 360; i++) at(c, clock(i), inner - 9, () => {
    const long = i % 10 ? (i % 5 ? 11 : 19) : 30;
    c.fillStyle = i % 10 ? "#a98342" : "#ffe3a4";
    c.fillRect(-1.5, 0, i % 10 ? 2.6 : 4, long);
  });
}
function houses(c: Ctx, cusps: number[], clock: (longitude: number) => number) {
  c.save();
  c.strokeStyle = "#cfa96c";
  cusps.forEach((cusp, i) => at(c, clock(cusp), 0, () => {
    const angle = ANGLES.some(([house]) => house === i);
    c.globalAlpha = angle ? 0.95 : 0.42;
    c.lineWidth = angle ? 6 : 3;
    c.setLineDash(angle ? [] : [4, 13]);
    c.beginPath();
    c.moveTo(0, -RING.heart);
    c.lineTo(0, -(RING.signs - 40));
    c.stroke();
  }));
  c.restore();
  band(c, RING.heart, RING.houses, "#1b060ce0");
  for (const r of [RING.heart, RING.houses]) band(c, r - 4, r + 4, metal(c, 0.4));
  c.textAlign = "center";
  c.textBaseline = "middle";
  c.font = `700 36px ${CAPS}`;
  c.fillStyle = "#e4c48a";
  cusps.forEach((cusp, i) => {
    const { x, y } = spot(clock(cusp + turn(cusps[(i + 1) % 12] - cusp) / 2), (RING.heart + RING.houses) / 2);
    c.fillText(ROMAN[i], x, y + 2);
    at(c, clock(cusp), (RING.heart + RING.houses) / 2, () => {
      c.save();
      c.fillStyle = "#c39a58";
      spark(c, 0, 0, 20, 12, 0.2);
      c.restore();
    });
  });
}
/** The four points of the cross, on the gold of the watch. */
function angles(c: Ctx, cusps: number[], clock: (longitude: number) => number) {
  for (const [house, name] of ANGLES) at(c, clock(cusps[house]), DIAL.edge + 4, () => {
    c.fillStyle = metal(c, 0.4, 0, 0);
    c.beginPath();
    c.roundRect(-74, -32, 148, 64, 32);
    c.fill();
    c.fillStyle = "#4f0d1c";
    c.beginPath();
    c.roundRect(-66, -24, 132, 48, 24);
    c.fill();
    if (Math.cos(rad(clock(cusps[house]))) < -0.01) c.rotate(Math.PI);
    c.fillStyle = "#ffe7b4";
    c.font = `700 36px ${CAPS}`;
    c.textAlign = "center";
    c.textBaseline = "middle";
    c.fillText(name, 0, 2);
  });
}
/** The figure that is only of this person: harmony in gold, tension in ruby. */
function threads(c: Ctx, { bodies, threads }: Natal, clock: (longitude: number) => number) {
  const place = (key: string) => spot(clock(bodies.find((b) => b.key === key)!.longitude), RING.heart - 22);
  c.save();
  c.lineCap = "round";
  for (const { from, to, tense } of [...threads].sort((a, b) => +b.tense - +a.tense)) {
    const a = place(from), b = place(to), color = tense ? "#c2344b" : "#e0b765";
    c.beginPath();
    c.moveTo(a.x, a.y);
    c.lineTo(b.x, b.y);
    c.strokeStyle = color;
    for (const [width, alpha] of [[26, 0.07], [13, 0.14], [5.5, 0.95]]) {
      c.lineWidth = width;
      c.globalAlpha = alpha;
      c.stroke();
    }
  }
  c.globalAlpha = 1;
  for (const { key } of bodies) {
    const { x, y } = place(key);
    halo(c, x, y, 62, "#e8c07a", 0.55);
    c.fillStyle = "#ffe9bb";
    circle(c, 10, x, y);
    c.fill();
  }
  c.restore();
}
function planets(c: Ctx, { bodies }: Natal, clock: (longitude: number) => number) {
  for (const { key, longitude, seat, retrograde, drift } of seats(bodies)) {
    const real = spot(clock(longitude), RING.signs - 42), rim = spot(clock(seat), RING.seats + MEDAL + 18), { x, y } = spot(clock(seat), RING.seats);
    c.strokeStyle = c.fillStyle = "#ecca88";
    c.lineWidth = 4;
    c.beginPath();
    c.moveTo(real.x, real.y);
    c.lineTo(rim.x, rim.y);
    c.stroke();
    circle(c, 9, real.x, real.y);
    c.fill();
    halo(c, x, y, MEDAL * 2.6, "#b9683a", 0.55);
    circle(c, MEDAL + 11, x, y);
    c.fillStyle = metal(c, 0.8, x, y);
    c.fill();
    const glass = c.createRadialGradient(x - 20, y - 26, 4, x, y, MEDAL);
    for (const [stop, color] of [[0, "#9a2440"], [0.55, "#5b1224"], [1, "#2b0711"]] as const) glass.addColorStop(stop, color);
    circle(c, MEDAL, x, y);
    c.fillStyle = glass;
    c.fill();
    c.save();
    c.translate(x, y);
    engrave(c, planetStroke(key), 92, "#ffecc0", 1.8);
    c.restore();
    // Rounded down, as charts are read: 29°59′ is still that sign.
    const minutes = Math.floor((longitude % 30) * 60), degrees = Math.floor(minutes / 60);
    const text = (drift ? (drift > ROUGH ? "" : `≈${degrees}°`) : `${degrees}°${String(minutes % 60).padStart(2, "0")}′`) + (retrograde ? " R" : "");
    c.textAlign = "center";
    c.textBaseline = "middle";
    c.lineJoin = "round";
    c.font = `600 42px ${TEXT}`;
    // Right below the medal, towards the middle: the words are wider than tall, so the sides ask for more room.
    const side = Math.sin(rad(clock(seat))), low = spot(clock(seat), RING.seats - MEDAL - 42 - Math.abs(side) * (c.measureText(text).width / 2 - 12));
    c.strokeStyle = "#2d0a15";
    c.lineWidth = 16;
    c.strokeText(text, low.x, low.y);
    c.fillStyle = "#f6e6c6";
    c.fillText(text, low.x, low.y);
  }
}
/** Without the hour: the first of these that were in the same sign for that whole day. */
const TOLD = ["sun", "venus", "moon", "mars", "jupiter", "saturn"];
export function natalFacts({ bodies, cusps }: Natal): [string, string][] {
  const sign = (longitude: number) => SIGNS[Math.floor(turn(longitude) / 30)].name;
  const body = (key: string) => bodies.find((b) => b.key === key), fact = (key: string): [string, string] => [planetName(key), sign(body(key)!.longitude)];
  if (cusps.length) return [fact("sun"), ["Ascendente", sign(cusps[0])], fact("moon")];
  const sure = (key: string) => {
    const b = body(key);
    return !!b && sign(b.longitude - b.drift) === sign(b.longitude + b.drift);
  };
  return TOLD.filter(sure).slice(0, 3).map(fact);
}
export function natalModel(c: Ctx, natal: Natal, words: Words, palette: Palette, { paper }: Material, reach: Reach) {
  // The ascendant lies on the left and the signs go against the clock; without it, Aries takes its place.
  const first = natal.cusps[0] ?? 0, clock = (longitude: number) => turn(first - longitude - 90);
  ground(c, palette, paper, reach);
  engraving(c, palette, reach);
  sparkle(c, palette, reach);
  chain(c);
  crown(c);
  const deep = c.createRadialGradient(C.x, C.y, 40, C.x, C.y, RING.signs);
  for (const [stop, color] of [[0, "#3c0e1b"], [0.5, "#21070f"], [0.62, "#2d0a15"], [1, "#4a1222"]] as const) deep.addColorStop(stop, color);
  circle(c, RING.signs);
  c.fillStyle = deep;
  c.fill();
  signs(c, clock);
  if (natal.cusps.length) houses(c, natal.cusps, clock);
  else band(c, RING.heart - 4, RING.heart + 4, metal(c, 0.4));
  c.save();
  c.fillStyle = "#c39a58";
  c.globalAlpha = 0.28;
  spark(c, C.x, C.y, 300, 300, 0.05);
  at(c, 45, 0, () => spark(c, 0, 0, 190, 190, 0.06));
  c.restore();
  threads(c, natal, clock);
  planets(c, natal, clock);
  c.save();
  circle(c, R);
  c.clip();
  c.globalAlpha = 0.5;
  glass(c);
  c.restore();
  if (natal.cusps.length) angles(c, natal.cusps, clock);
  caption(c, palette, words, natalFacts(natal));
}

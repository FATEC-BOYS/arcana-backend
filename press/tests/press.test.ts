import assert from "node:assert/strict";
import { test } from "node:test";
import { createCanvas, loadImage } from "@napi-rs/canvas";
import { firmament, phaseName } from "../src/firmament.ts";
import { PALETTES, type Model } from "../src/frame.paint.ts";
import { natalFacts, type Natal } from "../src/natal.paint.ts";
import { press, type Recipe } from "../src/press.ts";

const SAO_PAULO = { label: "São Paulo, SP", latitude: -23.55, longitude: -46.63 }, height = (up: number) => (Math.asin(up) * 180) / Math.PI;
const near = (a: number, b: number, by: number) => assert.ok(Math.abs(a - b) < by, `${a} is not near ${b}`);
const recipe: Recipe = { model: "watch", palette: "wine", date: "2019-07-13", time: "20:30", place: SAO_PAULO, title: "O céu do nosso sim", names: "Marina e Łukasz" };
/** Three planets on the same degree, one of them at the very end of its sign. */
const natal: Natal = {
  bodies: [["sun", 81.5], ["moon", 120.5], ["venus", 119.99], ["mars", 120.5], ["pluto", 236]].map(([key, longitude]) => ({ key: key as string, longitude: longitude as number, retrograde: key === "pluto", drift: 0 })),
  cusps: Array.from({ length: 12 }, (_, i) => (215 + i * 30) % 360), threads: [{ from: "moon", to: "venus", tense: false }, { from: "moon", to: "pluto", tense: true }],
};
const unknown: Natal = { bodies: natal.bodies.map((b) => ({ ...b, drift: b.key === "moon" ? 7 : 0.4 })), cusps: [], threads: [] };
const moment = "2019-07-13T23:30:00Z";
const ARTS = ["watch", "line", "atlas", "natal"] as const;
const art = (model: Model | "natal", palette: string) => (model === "natal" ? { recipe: { ...recipe, palette }, natal } : { recipe: { ...recipe, model, palette }, moment });
async function pixels(bytes: Buffer, width: number) {
  const image = await loadImage(bytes), c = createCanvas(width, Math.round((width * image.height) / image.width)).getContext("2d");
  c.drawImage(image, 0, 0, c.canvas.width, c.canvas.height);
  return { image, data: c.getImageData(0, 0, c.canvas.width, c.canvas.height).data };
}

test("puts the sky where astronomy says it was", () => {
  // The pole star stands as high as the latitude, always to the north.
  const north = firmament(new Date("2024-03-01T03:00:00Z"), 51.5, 0), polaris = north.spot(37.95, 89.26);
  near(height(polaris.up), 51.5, 1);
  assert.ok(polaris.y < 0);
  assert.ok(firmament(new Date("2024-03-01T03:00:00Z"), SAO_PAULO.latitude, SAO_PAULO.longitude).spot(37.95, 89.26).up < 0);
  // Total eclipse of 2 July 2019 near La Serena: the Moon over the Sun, 13 degrees over the north-west.
  const eclipse = firmament(new Date("2019-07-02T20:39:30Z"), -29.9, -71.25), sun = eclipse.planets.find((p) => p.key === "sun")!;
  near(Math.hypot(sun.x - eclipse.moon.x, sun.y - eclipse.moon.y), 0, 0.01);
  near(height(sun.up), 13, 1);
  assert.ok(sun.y < 0 && sun.x > 0);
  assert.equal(phaseName(eclipse.moon.phase), "Nova");
  // The way back from the disc to the stars.
  const sky = firmament(new Date(moment), SAO_PAULO.latitude, SAO_PAULO.longitude), { x, y } = sky.spot(200, -40), [ra, dec] = sky.seen(x, y);
  near(ra, 200, 1e-5);
  near(dec, -40, 1e-5);
});
test("marks every part of every preview and never the file that was paid", async () => {
  const COLUMNS = 3, ROWS = 4, width = 848, tall = 1200;
  for (const model of ARTS) for (const palette of Object.keys(PALETTES)) {
    const job = art(model, palette);
    const [seen, clean] = await Promise.all([press({ ...job, kind: "preview", width, height: tall }), press({ ...job, kind: "print", width, height: tall, dpi: 300, format: "png" })]);
    const a = await pixels(seen, width), b = await pixels(clean, width);
    assert.deepEqual([a.image.width, a.image.height], [width, tall]);
    const changed = Array.from({ length: COLUMNS * ROWS }, () => 0);
    for (let y = 0; y < tall; y++) for (let x = 0; x < width; x++) {
      const i = (y * width + x) * 4, far = Math.abs(a.data[i] - b.data[i]) + Math.abs(a.data[i + 1] - b.data[i + 1]) + Math.abs(a.data[i + 2] - b.data[i + 2]);
      if (far > 45) changed[Math.floor((y * ROWS) / tall) * COLUMNS + Math.floor((x * COLUMNS) / width)]++;
    }
    for (const part of changed) assert.ok(part > (width * tall) / COLUMNS / ROWS / 50, `${model} in ${palette}: ${changed}`);
  }
});
test("keeps blue out of the art", async () => {
  for (const model of ARTS) for (const palette of Object.keys(PALETTES)) {
    const { data } = await pixels(await press({ ...art(model, palette), kind: "print", width: 600, height: 1067, dpi: 300, format: "png" }), 600);
    let blue = 0;
    for (let i = 0; i < data.length; i += 4) if (data[i + 2] > data[i] + 12) blue++;
    assert.ok(blue < data.length / 4 / 1000, `${model} in ${palette}: ${blue}`);
  }
});
test("writes the signs of a birth only as far as they are known", async () => {
  assert.deepEqual(natalFacts(natal), [["Sol", "Gêmeos"], ["Ascendente", "Escorpião"], ["Lua", "Leão"]]);
  // Without the hour there is no ascendant to tell, nor a planet that changed of sign on that day.
  assert.deepEqual(natalFacts(unknown), [["Sol", "Gêmeos"], ["Marte", "Leão"]]);
  assert.ok((await press({ recipe: { ...recipe, time: null }, natal: unknown, kind: "preview", width: 424, height: 600 })).length);
});
test("tells the print shop the size of the file", async () => {
  const A4 = { kind: "print", width: 2480, height: 3508, dpi: 300 } as const;
  const [png, pdf] = await Promise.all([press({ recipe, moment, ...A4, format: "png" }), press({ recipe, moment, ...A4, format: "pdf" })]);
  const image = await loadImage(png), size = png.indexOf("pHYs");
  // 300 dots per inch are 11811 dots per metre.
  assert.deepEqual([image.width, image.height, png.readUInt32BE(size + 4), png.readUInt32BE(size + 8), png[size + 12]], [2480, 3508, 11811, 11811, 1]);
  const text = pdf.toString("latin1"), [, wide, tall] = /MediaBox \[0 0 ([\d.]+) ([\d.]+)\]/.exec(text)!;
  near((+wide / 72) * 25.4, 210, 0.5);
  near((+tall / 72) * 25.4, 297, 0.5);
  // Every object is where the table of the file says.
  const table = text.slice(+/startxref\n(\d+)/.exec(text)![1]);
  assert.ok(table.startsWith("xref"));
  [...table.matchAll(/^(\d{10}) 00000 n/gm)].forEach(([, place], i) => assert.ok(text.startsWith(`${i + 1} 0 obj`, +place)));
});

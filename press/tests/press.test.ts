import assert from "node:assert/strict";
import { test } from "node:test";
import { createCanvas, loadImage } from "@napi-rs/canvas";
import { firmament, phaseName } from "../src/firmament.ts";
import { PALETTES, type Model } from "../src/frame.paint.ts";
import { press, type Recipe } from "../src/press.ts";

const SAO_PAULO = { label: "São Paulo, SP", latitude: -23.55, longitude: -46.63 }, height = (up: number) => (Math.asin(up) * 180) / Math.PI;
const near = (a: number, b: number, by: number) => assert.ok(Math.abs(a - b) < by, `${a} is not near ${b}`);
const recipe: Recipe = { model: "watch", palette: "wine", date: "2019-07-13", time: "20:30", place: SAO_PAULO, title: "O céu do nosso sim", names: "Marina e Łukasz" };
const moment = "2019-07-13T23:30:00Z";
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
  const COLUMNS = 3, ROWS = 4, width = 900;
  for (const model of ["watch", "line", "atlas"] as Model[]) for (const palette of Object.keys(PALETTES)) {
    const job = { recipe: { ...recipe, model, palette }, moment };
    const [seen, clean] = await Promise.all([press({ ...job, kind: "preview", side: 1200 }), press({ ...job, kind: "print", width, dpi: 300 })]);
    const a = await pixels(seen, width), b = await pixels(clean, width);
    assert.deepEqual([a.image.width, a.image.height], [900, 1200]);
    const changed = Array.from({ length: COLUMNS * ROWS }, () => 0);
    for (let y = 0; y < 1200; y++) for (let x = 0; x < width; x++) {
      const i = (y * width + x) * 4, far = Math.abs(a.data[i] - b.data[i]) + Math.abs(a.data[i + 1] - b.data[i + 1]) + Math.abs(a.data[i + 2] - b.data[i + 2]);
      if (far > 45) changed[Math.floor((y * ROWS) / 1200) * COLUMNS + Math.floor((x * COLUMNS) / width)]++;
    }
    for (const part of changed) assert.ok(part > (300 * 300) / 50, `${model} in ${palette}: ${changed}`);
  }
});
test("keeps blue out of the art", async () => {
  for (const model of ["watch", "line", "atlas"] as Model[]) for (const palette of Object.keys(PALETTES)) {
    const { data } = await pixels(await press({ recipe: { ...recipe, model, palette }, moment, kind: "print", width: 600, dpi: 300 }), 600);
    let blue = 0;
    for (let i = 0; i < data.length; i += 4) if (data[i + 2] > data[i] + 12) blue++;
    assert.ok(blue < data.length / 4 / 1000, `${model} in ${palette}: ${blue}`);
  }
});
test("tells the print shop the size of the file", async () => {
  const bytes = await press({ recipe, moment, kind: "print", width: 3543, dpi: 300 }), { width, height: tall } = await loadImage(bytes);
  assert.deepEqual([width, tall, bytes.readUInt16BE(14), bytes.readUInt16BE(16)], [3543, 4724, 300, 300]);
});

import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { GlobalFonts, loadImage } from "@napi-rs/canvas";
import { pdf, sized } from "./files.ts";
import { firmament, type Catalogue } from "./firmament.ts";
import { paint, PALETTES, readable, skyModel, type Material, type Model, type Words } from "./frame.paint.ts";
import { natalModel, type Natal } from "./natal.paint.ts";

interface Common {
  palette: string; date: string; /** Null when nobody knows the hour. */ time: string | null;
  place: { label: string; latitude: number; longitude: number }; title: string; names: string;
}
export type Recipe = Common & { model: Model };
/** The sky over a place at an instant, in UTC, or the chart of a birth, which comes calculated. */
type Art = { recipe: Recipe; moment: string } | { recipe: Common; natal: Natal };
export type Job = Art & (
  | { kind: "preview"; /** In pixels, as everything here. */ width: number; height: number }
  | { kind: "print"; width: number; height: number; dpi: number; format: "png" | "pdf" | "jpeg" }
);
const PREVIEW_QUALITY = 84, PRINT_QUALITY = 95;
/** Each file with its family. The decorative letters have no extended set. */
const FACES = [
  ["Cinzel", "cinzel-latin-700-normal"], ["Cinzel Extended", "cinzel-latin-ext-700-normal"],
  ["Cinzel Decorative", "cinzel-decorative-latin-700-normal"],
  ["Cormorant Garamond", "cormorant-garamond-latin-600-normal"], ["Cormorant Garamond Extended", "cormorant-garamond-latin-ext-600-normal"],
  ["Cormorant Garamond", "cormorant-garamond-latin-600-italic"], ["Cormorant Garamond Extended", "cormorant-garamond-latin-ext-600-italic"],
  ["Petit Formal Script", "petit-formal-script-latin-400-normal"], ["Petit Formal Script Extended", "petit-formal-script-latin-ext-400-normal"],
];

const asset = (name: string) => fileURLToPath(new URL(`../assets/${name}`, import.meta.url));
function fonts() {
  for (const [family, name] of FACES) {
    const file = `@fontsource/${name.slice(0, name.indexOf("-latin"))}/files/${name}.woff2`;
    if (!GlobalFonts.registerFromPath(fileURLToPath(import.meta.resolve(file)), family)) throw new Error(`The font ${file} could not be read`);
  }
}
async function gather(): Promise<Material> {
  const [book, milky, paper] = await Promise.all([readFile(asset("sky.json"), "utf8"), loadImage(asset("milky-way.webp")), loadImage(asset("paper.webp"))]);
  return { book: JSON.parse(book) as Catalogue, milky: readable(milky), paper };
}
const long = new Intl.DateTimeFormat("pt-BR", { dateStyle: "long", timeZone: "UTC" });
function angle(value: number, [positive, negative]: [string, string]) {
  const minutes = Math.round(Math.abs(value) * 60);
  return `${Math.floor(minutes / 60)}°${String(minutes % 60).padStart(2, "0")}′ ${value < 0 ? negative : positive}`;
}
function words({ date, time, place, title, names }: Common): Words {
  const [hour, minute] = (time ?? "").split(":").map(Number);
  return {
    title, names,
    when: long.format(new Date(date + "T00:00Z")) + (time ? `, ${time}` : ""),
    where: place.label,
    coordinates: `${angle(place.latitude, ["N", "S"])}, ${angle(place.longitude, ["L", "O"])}`,
    hour: time ? hour + minute / 60 : null,
  };
}
export async function press(job: Job): Promise<Buffer> {
  fonts();
  const { recipe } = job, preview = job.kind === "preview", palette = PALETTES[recipe.palette], said = words(recipe), material = await gather();
  const canvas = paint(job.width, job.height, palette, preview, (c, reach) => {
    if ("natal" in job) return natalModel(c, job.natal, said, palette, material, reach);
    const { latitude, longitude } = recipe.place;
    skyModel(c, job.recipe.model, firmament(new Date(job.moment), latitude, longitude), said, palette, material, reach);
  });
  if (preview) return canvas.encode("webp", PREVIEW_QUALITY);
  if (job.format === "png") return sized(await canvas.encode("png"), job.dpi);
  const picture = await canvas.encode("jpeg", PRINT_QUALITY);
  return job.format === "pdf" ? pdf(picture, job.width, job.height, job.dpi) : picture;
}

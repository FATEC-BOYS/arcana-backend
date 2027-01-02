import { crc32 } from "node:zlib";

/** A PNG keeps its size in a small block of its own, in dots per metre. */
export function sized(png: Buffer, dpi: number) {
  const HEADER_END = 33, block = Buffer.alloc(21), dots = Math.round(dpi / 0.0254);
  if (png.toString("latin1", 12, 16) !== "IHDR") throw new Error("The picture has no header for its size");
  block.writeUInt32BE(9, 0);
  block.write("pHYs", 4, "latin1");
  block.writeUInt32BE(dots, 8);
  block.writeUInt32BE(dots, 12);
  block[16] = 1;
  block.writeUInt32BE(crc32(block.subarray(4, 17)), 17);
  return Buffer.concat([png.subarray(0, HEADER_END), block, png.subarray(HEADER_END)]);
}
/** One page with the exact size of the paper, covered by the picture. */
export function pdf(jpeg: Buffer, width: number, height: number, dpi: number) {
  const points = (pixels: number) => ((pixels / dpi) * 72).toFixed(2), page = `${points(width)} 0 0 ${points(height)} 0 0`;
  const draw = `q ${page} cm /Art Do Q`;
  const objects: (string | [string, Buffer])[] = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${points(width)} ${points(height)}] /Resources << /XObject << /Art 4 0 R >> >> /Contents 5 0 R >>`,
    [`<< /Type /XObject /Subtype /Image /Width ${width} /Height ${height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.length} >>`, jpeg],
    [`<< /Length ${draw.length} >>`, Buffer.from(draw)],
  ];
  const parts: Buffer[] = [Buffer.from("%PDF-1.4\n%\xe2\xe3\xcf\xd3\n", "latin1")], places: number[] = [];
  let at = parts[0].length;
  const add = (part: Buffer) => {
    parts.push(part);
    at += part.length;
  };
  objects.forEach((object, i) => {
    const [head, body] = typeof object === "string" ? [object] : object;
    places.push(at);
    add(Buffer.from(`${i + 1} 0 obj\n${head}\n`));
    if (body) for (const part of [Buffer.from("stream\n"), body, Buffer.from("\nendstream\n")]) add(part);
    add(Buffer.from("endobj\n"));
  });
  const table = places.map((place) => `${String(place).padStart(10, "0")} 00000 n \n`).join("");
  add(Buffer.from(`xref\n0 ${objects.length + 1}\n0000000000 65535 f \n${table}trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${at}\n%%EOF\n`));
  return Buffer.concat(parts);
}

import { Body, Constellation, Equator, Illumination, MoonPhase, Observer, Rotation_EQJ_HOR, RotateVector, Vector } from "astronomy-engine";

/** The real sky over a place. The disc has radius 1, the zenith in the middle, the north on top and the east on the left. */
export interface Catalogue {
  /** Groups of four: right ascension and declination in hundredths of a degree, magnitude and colour index in hundredths. */
  stars: number[];
  named: Record<string, string>;
  figures: { id: string; name: string; rank: number; at: [number, number]; lines: [number, number][][] }[];
}
export interface Spot { x: number; y: number; /** Sine of the height; negative under the horizon. */ up: number }
export interface Firmament {
  spot(ra: number, dec: number): Spot;
  /** Right ascension and declination, in degrees, seen at a point of the disc. */
  seen(x: number, y: number): [ra: number, dec: number];
  planets: (Spot & { key: string })[];
  moon: Spot & { /** From 0, new, through 180, full. */ phase: number; light: number; /** Direction of the lit side on the disc, in radians. */ sun: number };
  /** Figure that is overhead. */
  zenith: string;
}
const RAD = Math.PI / 180;
const BODIES: [string, Body][] = [["sun", Body.Sun], ["mercury", Body.Mercury], ["venus", Body.Venus], ["mars", Body.Mars], ["jupiter", Body.Jupiter], ["saturn", Body.Saturn]];
type Triple = [number, number, number];
const direction = (ra: number, dec: number): Triple => [Math.cos(dec * RAD) * Math.cos(ra * RAD), Math.cos(dec * RAD) * Math.sin(ra * RAD), Math.sin(dec * RAD)];

export function firmament(at: Date, latitude: number, longitude: number): Firmament {
  const here = new Observer(latitude, longitude, 0), turn = Rotation_EQJ_HOR(at, here);
  // Where the three axes of the star catalogue point: north, west and up.
  const [a, b, c] = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map(([x, y, z]) => {
    const v = RotateVector(turn, new Vector(x, y, z, turn as never));
    return [v.x, v.y, v.z] as Triple;
  });
  const place = ([x, y, z]: Triple): Spot => {
    const north = a[0] * x + b[0] * y + c[0] * z, west = a[1] * x + b[1] * y + c[1] * z, up = a[2] * x + b[2] * y + c[2] * z;
    const k = 1 / Math.max(1e-6, 1 + up);
    return { x: west * k, y: -north * k, up };
  };
  const spot = (ra: number, dec: number) => place(direction(ra, dec));
  const seen = (x: number, y: number): [number, number] => {
    const far = x * x + y * y, up = (1 - far) / (1 + far), north = -y * (1 + up), west = x * (1 + up);
    const v = [a, b, c].map((axis) => axis[0] * north + axis[1] * west + axis[2] * up);
    return [(Math.atan2(v[1], v[0]) / RAD + 360) % 360, Math.asin(Math.max(-1, Math.min(1, v[2]))) / RAD];
  };
  const find = (body: Body) => {
    const { ra, dec } = Equator(body, at, here, false, true);
    return direction(ra * 15, dec);
  };
  const moon = find(Body.Moon), sun = find(Body.Sun), middle = place(moon);
  // A small step from the Moon towards the Sun shows, on the disc, which side is lit.
  const step = place(moon.map((v, i) => v + (sun[i] - v) * 0.01) as Triple);
  const [ra, dec] = seen(0, 0);
  return {
    spot, seen,
    planets: BODIES.map(([key, body]) => ({ key, ...place(find(body)) })),
    moon: { ...middle, phase: MoonPhase(at), light: Illumination(Body.Moon, at).phase_fraction, sun: Math.atan2(step.y - middle.y, step.x - middle.x) },
    zenith: Constellation(ra / 15, dec).symbol,
  };
}
/** Name of the phase; each quarter lasts about a day, like in an almanac. */
export function phaseName(phase: number) {
  const QUARTERS = ["Nova", "Quarto crescente", "Cheia", "Quarto minguante"], HALF_DAY = 6.1;
  const near = Math.round(phase / 90);
  return Math.abs(phase - near * 90) < HALF_DAY ? QUARTERS[near % 4] : phase < 180 ? "Crescente" : "Minguante";
}

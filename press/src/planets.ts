/** Names of the lights of the sky and their signs, in a box of 20 units. */
const PLANETS: Record<string, [name: string, stroke: string]> = {
  sun: ["Sol", "M0-7a7 7 0 1 0 .01 0ZM0-1a1 1 0 1 0 .01 0Z"],
  moon: ["Lua", "M3-9A9 9 0 1 0 3 9A11 11 0 0 1 3-9Z"],
  mercury: ["Mercúrio", "M0-5a4.5 4.5 0 1 0 .01 0ZM0 4V10M-3 7H3M-4-10Q0-3 4-10"],
  venus: ["Vênus", "M0-9a5 5 0 1 0 .01 0ZM0 1V10M-4 6H4"],
  mars: ["Marte", "M-2-3a6 6 0 1 0 .01 0ZM2-1 8-8M3-8H8V-3"],
  jupiter: ["Júpiter", "M-7-6C-3-11 3-7-1-1Q-3 3-7 4H7M4-9V9"],
  saturn: ["Saturno", "M-3-10V5M-7-6H1M-3-1C1-6 7-3 4 2Q1 6 4 9L7 7"],
  uranus: ["Urano", "M-7-9V1M7-9V1M-7-4H7M0-9V4M0 4a2.5 2.5 0 1 0 .01 0Z"],
  neptune: ["Netuno", "M-8-8Q-8 2 0 2T8-8M0-9V9M-4 6H4"],
  pluto: ["Plutão", "M0-9a3 3 0 1 0 .01 0ZM-6-6Q-6 1 0 1T6-6M0 1V10M-4 6H4"],
};
export const planetName = (key: string) => PLANETS[key][0];
export const planetStroke = (key: string) => PLANETS[key][1];

/** Draws one frame: reads the job from the standard input and writes the picture to the standard output. */
import { json } from "node:stream/consumers";
import { press, type Job } from "./press.ts";

process.stdout.write(await press((await json(process.stdin)) as Job));

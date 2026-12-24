// Compares the pipeline with the hand-checked list of the test clip. See pipeline/measure.py.
import { existsSync } from "node:fs";
import { DEFAULT_VIDEO, PIPELINE, PYTHON, run, stop } from "./shared.mjs";

if (!existsSync(PYTHON)) stop("The project is not set up yet. Run: npm run setup");
if (!existsSync(DEFAULT_VIDEO)) stop("Put pakistan-road-01.mp4 in the test-footage folder first.");
run(PYTHON, ["measure.py", ...process.argv.slice(2)], { cwd: PIPELINE });

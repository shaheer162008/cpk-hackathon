// Prepares a fresh copy of the project. Safe to run again after every `git pull`.
import { randomBytes } from "node:crypto";
import { copyFileSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import {
  DEFAULT_VIDEO,
  ENV_FILE,
  NEXT,
  PIPELINE,
  PYTHON,
  ROOT,
  WEB,
  filledIn,
  findUv,
  run,
  stop,
  works,
} from "./shared.mjs";

const step = (text) => console.log(`\n== ${text}`);

const [major, minor] = process.versions.node.split(".").map(Number);
if (major < 24 || (major === 24 && minor < 15)) {
  stop(`Node.js ${process.versions.node} is too old. Install 24.15 or later: https://nodejs.org`);
}
const uv = findUv();
if (!uv) {
  stop(
    "uv is missing. It installs Python and the pipeline's packages. Install it with\n" +
      "  winget install --id=astral-sh.uv -e\n" +
      "then open a new terminal and run npm run setup again.",
  );
}

step("Settings file");
if (!existsSync(ENV_FILE)) copyFileSync(path.join(ROOT, ".env.example"), ENV_FILE);
if (!filledIn().has("APP_SECRET")) {
  const secret = `APP_SECRET=${randomBytes(32).toString("hex")}`;
  const text = readFileSync(ENV_FILE, "utf8");
  const line = /^\s*APP_SECRET\s*=.*$/m;
  writeFileSync(ENV_FILE, line.test(text) ? text.replace(line, secret) : `${text}\n${secret}\n`);
}
console.log(".env is there");

const nvidia = works("nvidia-smi", ["-L"]);
step(`Pipeline packages, for ${nvidia ? "an NVIDIA card" : "the processor or Intel graphics"}`);
run(uv, ["sync", "--locked", "--extra", nvidia ? "cuda" : "cpu"], { cwd: PIPELINE });

step("Models. The first time this downloads about 700 MB and takes a few minutes");
run(PYTHON, ["prepare_models.py"], { cwd: PIPELINE });

step("Website packages");
// npm is a script on Windows, so it needs a shell. The command is fixed text.
run("npm ci --no-audit --no-fund", [], { cwd: WEB, shell: true });

step("Website");
run(process.execPath, [NEXT, "build"], { cwd: WEB });

const filled = filledIn();
const todo = [];
for (const name of ["EMAIL", "PASSWORD"]) {
  if (!filled.has(name)) todo.push(`Write ${name} in .env. Without it nobody can sign in.`);
}
if (!filled.has("OPEN_ROUTER")) todo.push("Write OPEN_ROUTER in .env, for AI Search.");
if (!filled.has("GEMINI_API_1")) todo.push("Write GEMINI_API_1 in .env, for make, model and colour.");
if (!existsSync(DEFAULT_VIDEO)) {
  todo.push(`Put ${path.basename(DEFAULT_VIDEO)} in the test-footage folder.`);
}
console.log("\nSetup is complete.");
if (todo.length) console.log(`\nStill to do:\n${todo.map((t) => `  - ${t}`).join("\n")}`);
console.log("\nStart it with: npm start\n");

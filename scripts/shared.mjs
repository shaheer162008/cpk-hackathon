import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
export const WEB = path.join(ROOT, "web");
export const PIPELINE = path.join(ROOT, "pipeline");
export const ENV_FILE = path.join(ROOT, ".env");
export const DEFAULT_VIDEO = path.join(ROOT, "test-footage", "pakistan-road-01.mp4");

const windows = process.platform === "win32";
export const PYTHON = path.join(
  PIPELINE,
  ".venv",
  windows ? "Scripts/python.exe" : "bin/python",
);
/** Started with node itself, so that no shell and no PATH is needed. */
export const NEXT = path.join(WEB, "node_modules", "next", "dist", "bin", "next");

export function stop(problem) {
  console.error(`\n${problem}\n`);
  process.exit(1);
}

export function run(command, args, options = {}) {
  const done = spawnSync(command, args, { stdio: "inherit", ...options });
  if (done.error) stop(`${command} could not start: ${done.error.message}`);
  if (done.status !== 0) stop(`This step failed: ${path.basename(command)} ${args.join(" ")}`);
}

export function works(command, args) {
  return spawnSync(command, args, { stdio: "ignore" }).status === 0;
}

/** uv is on the PATH only after the terminal is opened again, so look where it installs too. */
export function findUv() {
  const name = windows ? "uv.exe" : "uv";
  const places = [
    process.env.UV,
    "uv",
    path.join(homedir(), ".local", "bin", name),
    path.join(process.env.LOCALAPPDATA ?? "", "Microsoft", "WinGet", "Links", name),
  ];
  return places.find((place) => place && works(place, ["--version"]));
}

/** The names in .env that have a value. The values themselves are never shown. */
export function filledIn() {
  if (!existsSync(ENV_FILE)) return new Set();
  const lines = readFileSync(ENV_FILE, "utf8").split(/\r?\n/);
  return new Set(lines.map((l) => /^\s*([A-Z0-9_]+)\s*=\s*\S/.exec(l)?.[1]).filter(Boolean));
}

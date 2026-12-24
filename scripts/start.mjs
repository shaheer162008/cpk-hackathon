// Starts the pipeline service and the website, and stops both together.
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import net from "node:net";
import path from "node:path";
import { NEXT, PIPELINE, PYTHON, WEB, filledIn, stop } from "./shared.mjs";

const HOST = "127.0.0.1";
const PORTS = { pipeline: 8000, website: 3000 };

if (!existsSync(PYTHON) || !existsSync(path.join(WEB, ".next", "BUILD_ID"))) {
  stop("The project is not set up yet. Run: npm run setup");
}
const missing = ["EMAIL", "PASSWORD", "APP_SECRET"].filter((name) => !filledIn().has(name));
if (missing.length) stop(`Write ${missing.join(" and ")} in the .env file first.`);

const answers = (port) =>
  new Promise((resolve) => {
    const socket = net.connect({ port, host: HOST });
    socket.once("connect", () => resolve(true)).once("error", () => resolve(false));
    socket.once("close", () => socket.destroy());
    socket.once("connect", () => socket.end());
  });

for (const [name, port] of Object.entries(PORTS)) {
  if (await answers(port)) {
    stop(`Port ${port} is in use, so the ${name} cannot start. Is Vehicle Watch already running?`);
  }
}

const RESTARTS = 5;
const running = new Map();
let stopping = false;
function stopAll(code) {
  if (stopping) return;
  stopping = true;
  for (const child of running.values()) child.kill();
  process.exitCode = code;
}
function start(name, command, args, cwd, restarts = RESTARTS) {
  // With the fault handler, Python says where it was when a driver or a library crashes it.
  const env = { ...process.env, PYTHONFAULTHANDLER: "1" };
  const child = spawn(command, args, { cwd, env, stdio: ["ignore", "inherit", "inherit"] });
  running.set(name, child);
  const began = Date.now();
  child.on("error", (problem) => {
    console.error(`The ${name} could not start: ${problem.message}`);
    stopAll(1);
  });
  child.on("exit", (code) => {
    if (stopping) return;
    // One that stops at once has a real problem, so starting it again would not help.
    if (restarts > 0 && Date.now() - began > 20_000) {
      console.error(`\nThe ${name} stopped by itself (code ${code}). Starting it again.`);
      return start(name, command, args, cwd, restarts - 1);
    }
    console.error(`\nThe ${name} stopped. Vehicle Watch closes.`);
    stopAll(code || 1);
  });
}
for (const signal of ["SIGINT", "SIGTERM", "SIGHUP"]) process.on(signal, () => stopAll(0));

console.log("\nStarting Vehicle Watch. The first start can take a minute.\n");
const uvicorn = ["-m", "uvicorn", "app.main:app", "--host", HOST, "--port", String(PORTS.pipeline)];
start("pipeline", PYTHON, [...uvicorn, "--log-level", "warning"], PIPELINE);
const next = [NEXT, "start", "--hostname", HOST, "--port", String(PORTS.website)];
start("website", process.execPath, next, WEB);

while (!stopping && !((await answers(PORTS.pipeline)) && (await answers(PORTS.website)))) {
  await new Promise((resolve) => setTimeout(resolve, 300));
}
if (!stopping) {
  console.log(`\nVehicle Watch is open at http://localhost:${PORTS.website}`);
  console.log("Press Ctrl+C here to stop it.\n");
}

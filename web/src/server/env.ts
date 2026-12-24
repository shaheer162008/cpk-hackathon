import "server-only";
import { z } from "zod";

const Env = z.object({
  EMAIL: z.string().min(1),
  PASSWORD: z.string().min(1),
  APP_SECRET: z.string().min(32),
  OPEN_ROUTER: z.string().default(""),
  SEARCH_MODEL: z.string().default("nvidia/nemotron-3.5-super-vl:free"),
  PIPELINE_URL: z.url().default("http://127.0.0.1:8000"),
});

export type Env = z.infer<typeof Env>;

let checked: Env | undefined;

/** Settings from .env. Names what is missing, never a value. */
export function env(): Env {
  if (checked) return checked;
  const given = Object.fromEntries(Object.entries(process.env).filter(([, value]) => value !== ""));
  const result = Env.safeParse(given);
  if (!result.success) {
    const names = result.error.issues.map((issue) => issue.path.join("."));
    throw new Error(
      `Missing or invalid in .env: ${names.join(", ")}. Run "npm run setup" in the top folder.`,
    );
  }
  checked = result.data;
  return checked;
}

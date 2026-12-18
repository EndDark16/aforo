import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";

/** Accounts created in the e2e-smoke studio by the setup project, shared with the walk. */
export interface SmokeState {
  since: string;
  slug: string;
  className: string;
  owner: string;
  coach: string;
  client: string;
}

const DIR = path.join(__dirname, "..", "..", "test-results");
const FILE = path.join(DIR, "e2e-smoke.json");

/** Where the desktop walk leaves each role's signed-in browser state for the mobile walk. */
export function sessionFile(role: string): string {
  return path.join(DIR, `e2e-smoke-${role}.json`);
}

export async function saveState(state: SmokeState): Promise<void> {
  await mkdir(path.dirname(FILE), { recursive: true });
  await writeFile(FILE, JSON.stringify(state, null, 2));
}

export async function loadState(): Promise<SmokeState> {
  return JSON.parse(await readFile(FILE, "utf-8")) as SmokeState;
}

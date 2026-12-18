import { expect, test } from "@playwright/test";

import { demoActivity, purgeSmokeStudio } from "../api";
import { loadState } from "./state";

test("the public demo got no new data during the run", async ({ request }) => {
  const { since } = await loadState();
  const activity = await demoActivity(request, since);
  const touched = Object.fromEntries(
    Object.entries(activity).filter(([, n]) => n > 0),
  );
  expect(touched).toEqual({});
});

test("wipe the e2e-smoke studio", async ({ request }) => {
  await purgeSmokeStudio(request);
});

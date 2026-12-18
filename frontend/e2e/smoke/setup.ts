import { test } from "@playwright/test";

import {
  SMOKE_SLUG,
  activateCoach,
  createCoach,
  createStudio,
  purgeSmokeStudio,
  registerClient,
  sell,
} from "../api";
import { saveState } from "./state";

test("create the e2e-smoke studio with an owner, a coach and a client", async ({
  request,
}) => {
  const since = new Date(Date.now() - 5_000).toISOString();
  await purgeSmokeStudio(request); // a previous run may have stopped half-way
  const fx = await createStudio(request, SMOKE_SLUG);
  const coach = await createCoach(request, fx);
  await activateCoach(request, fx.slug, coach);
  const client = await registerClient(request, fx, "Cliente Smoke");
  await sell(request, fx, client);
  await saveState({
    since,
    slug: fx.slug,
    className: fx.className,
    owner: fx.owner.email,
    coach: coach.email,
    client: client.email,
  });
});

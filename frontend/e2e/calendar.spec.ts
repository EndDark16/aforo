import { expect, test } from "@playwright/test";

import { PASSWORD, createStudio, registerClient, sell } from "./api";
import { signIn } from "./helpers";

// Audit C1: the client's calendar opens on today, with the next bookable class first on screen.
test("the first class a client sees is today's next bookable one, without scrolling", async ({
  page,
  request,
}) => {
  const fx = await createStudio(request); // one class today, about 20 minutes from now
  const client = await registerClient(request, fx, "Clara Calendario");
  await sell(request, fx, client);
  await signIn(page, fx.slug, client.email, PASSWORD);
  await expect(page).toHaveURL(/\/reservar$/);

  const first = page.getByTestId("session-card").first();
  await expect(first).toContainText(fx.className);
  await expect(first).toBeInViewport();
  const box = await first.boundingBox();
  expect(box && box.y + box.height).toBeLessThanOrEqual(
    page.viewportSize()?.height ?? 0,
  );
  await expect(
    page.getByRole("heading", { name: /· Hoy$/ }).first(),
  ).toBeVisible();
});

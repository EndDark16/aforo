import { PASSWORD, book, createStudio, registerClient, sell } from "./api";
import { expect, test } from "./fixtures";
import { signIn } from "./helpers";

// Audit I6: everyone starts as present, staff tap only who missed, and save from a button in reach.
test("attendance starts as present and is saved from the fixed button", async ({
  page,
  request,
}) => {
  const fx = await createStudio(request);
  const ana = await registerClient(request, fx, "Ana Presente", "3100000016");
  await sell(request, fx, ana);
  await book(request, ana, fx.sessionId);

  await signIn(page, fx.slug, fx.owner.email, PASSWORD);
  await expect(page).toHaveURL(/\/estudio\/panel$/);
  await page.goto(`/estudio/clases/${fx.sessionId}`);

  const row = page
    .getByTestId("roster-row")
    .filter({ hasText: "Ana Presente" });
  await expect(
    row.getByRole("button", { name: "Asistió", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  const call = row.getByRole("link", { name: /Llamar a Ana Presente/ });
  await expect(call).toHaveText("310 000 0016");
  await expect(call).toHaveAttribute("href", "tel:+573100000016");
  // Only waitlist seats are labelled; a direct booking needs no tag.
  await expect(row).not.toContainText("Reserva directa");
  await expect(row).not.toContainText("Desde lista de espera");

  const saveButton = page.getByRole("button", { name: /^Guardar asistencia/ });
  await expect(saveButton).toHaveText("Guardar asistencia (1)");
  await expect(saveButton).toBeInViewport();
  await saveButton.click();
  await expect(page.getByText("Asistencia guardada.")).toBeVisible();
  await expect(saveButton).toHaveText("Guardar asistencia");
  await expect(saveButton).toBeDisabled();

  // Correcting one person is a single tap and a save of one change.
  await row.getByRole("button", { name: "No asistió", exact: true }).click();
  await expect(saveButton).toHaveText("Guardar asistencia (1)");
});

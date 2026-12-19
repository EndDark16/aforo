import { PASSWORD, book, createStudio, registerClient, sell } from "./api";
import { expect, test } from "./fixtures";
import { signIn, signOut } from "./helpers";

// Audits I8, I9, I12: the client's file as the front desk uses it.
test("staff open a client from the list and cancel a booking from the file", async ({
  page,
  request,
}) => {
  const fx = await createStudio(request);
  const ana = await registerClient(request, fx, "Ana Ficha");
  await sell(request, fx, ana);
  await book(request, ana, fx.sessionId);

  await signIn(page, fx.slug, fx.owner.email, PASSWORD);
  await expect(page).toHaveURL(/\/estudio\/panel$/);
  await page.goto("/estudio/clientes");
  const row = page.getByRole("row", { name: /Ana Ficha/ });
  // Balance and next expiry instead of an "Activo" label for everyone.
  await expect(row).toContainText("3");
  await expect(row).not.toContainText("Activo");
  // Anywhere on the row opens the file, not only the name.
  await row.click({ position: { x: 600, y: 10 } });
  await expect(page).toHaveURL(/\/estudio\/clientes\/.+/);

  await expect(page.getByText(/3 vencen el/)).toBeVisible();
  // The fixture studio has no cut-off, so the credit goes back; the dialog says which class and day.
  await page.getByRole("button", { name: "Cancelar", exact: true }).click();
  const confirm = page.getByRole("alertdialog");
  await expect(confirm).toContainText(`¿Cancelar ${fx.className} del`);
  await expect(confirm).toContainText(
    "Se libera el cupo y Ana Ficha recupera el crédito.",
  );
  await confirm.getByRole("button", { name: "Sí, cancelar" }).click();
  await expect(page.getByText("Sin reservas próximas.")).toBeVisible();
  await expect(
    page.getByText("Cancelada a tiempo · crédito devuelto"),
  ).toBeVisible();
  await expect(page.getByText(/4 vencen el/)).toBeVisible();
});

// Audits I10, I11: packages with their origin, and the unread mark of the inbox.
test("the client sees each package's origin and an unread mark until the email is opened", async ({
  page,
  request,
}) => {
  const fx = await createStudio(request);
  const beto = await registerClient(request, fx, "Beto Lotes");
  await sell(request, fx, beto);

  await signIn(page, fx.slug, beto.email, PASSWORD);
  await expect(page).toHaveURL(/\/reservar$/);
  await page.goto("/creditos");
  const lot = page.getByTestId("credit-lot").first();
  await expect(lot).toContainText("4 clases");
  await expect(lot).toContainText("4 de 4 disponibles");
  await expect(lot).toContainText("Comprado el");

  // The purchase email arrives through the outbox; the inbox link then says it is unread.
  const inbox = page
    .getByRole("navigation", { name: "Principal" })
    .getByRole("link", { name: /Bandeja/ });
  await expect(async () => {
    await page.reload();
    await expect(inbox).toContainText("1 sin leer", { timeout: 2_000 });
  }).toPass({ timeout: 40_000 });
  await inbox.click();
  const message = page.getByTestId("inbox-message").first();
  await expect(message).toHaveAttribute("data-unread", "true");
  await expect(message).toContainText("Nuevo");
  await message.locator("summary").click();
  await expect(message).not.toHaveAttribute("data-unread", "true");
  await expect(inbox).not.toContainText("sin leer");
  await signOut(page);
});

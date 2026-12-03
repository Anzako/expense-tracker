import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";
import { formatMoney, minorToInput } from "../src/money";
import { todayIso } from "../src/settlements";

const category = "Zakupy spożywcze";
const owner = "Ola E2E";
const guest = "Gabi E2E";
const manualMinor = 10_000;
const items = [
  { name: "Jabłka", minor: 2_000 },
  { name: "Chleb", minor: 1_000 },
];
const receiptMinor = items.reduce((sum, item) => sum + item.minor, 0);
const debtMinor = 1_205;
const paymentMinor = 2_500;

// Syntetyczny PNG 1×1 wygenerowany na potrzeby testu.
const receiptImage = {
  name: "e2e.png",
  mimeType: "image/png",
  buffer: Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGP4DwABAQEAsTj2FAAAAABJRU5ErkJggg==",
    "base64",
  ),
};

test("od rejestracji do sald po wydatkach, długu i spłacie", async ({
  page,
}) => {
  const runId = randomUUID();
  const email = `e2e-${runId}@example.com`;
  const password = randomUUID();
  const groupName = `Grupa E2E ${runId.slice(0, 8)}`;
  const manualTitle = "Zakupy E2E";
  const receiptTitle = "Paragon E2E";
  const previousYear = Number(todayIso().slice(0, 4)) - 1;
  const menu = page.getByRole("navigation", { name: "Menu główne" });
  const balances = page.getByRole("region", { name: "Salda osób" });
  const transfer = page
    .getByRole("region", { name: "Kto komu ile" })
    .getByRole("listitem")
    .filter({ hasText: `${guest} → ${owner}` });
  const entries = page.getByRole("region", { name: "Długi i spłaty" });
  const history = entries.getByRole("list", { name: "Ostatnie wpisy" });
  const expenseRow = (title: string) =>
    page.locator("tr", {
      has: page.getByText(title, { exact: true }),
    });

  async function expectBalances(minor: bigint) {
    const row = (person: string) =>
      balances.getByRole("listitem").filter({ hasText: person });
    await expect(
      row(owner).getByText(`+${formatMoney(minor)}`, { exact: true }),
    ).toBeVisible();
    await expect(
      row(guest).getByText(formatMoney(-minor), { exact: true }),
    ).toBeVisible();
  }

  await test.step("Rejestracja i logowanie", async () => {
    await page.goto("/");
    await page
      .getByRole("button", { name: "Nie masz konta? Zarejestruj się" })
      .click();
    await page.getByLabel("Adres e-mail").fill(email);
    await page.getByLabel("Jak Cię wyświetlać?").fill(owner);
    await page.getByLabel("Hasło", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Utwórz konto" }).click();
    await expect(
      page.getByText("Konto utworzone. Zaloguj się, aby zacząć.", {
        exact: true,
      }),
    ).toBeVisible();
    await page.getByLabel("Adres e-mail").fill(email);
    await page.getByLabel("Hasło", { exact: true }).fill(password);
    await page
      .getByRole("button", { name: "Zaloguj się", exact: true })
      .click();
    await expect(
      page.getByRole("button", { name: "Wyloguj się" }),
    ).toBeVisible();
  });

  await test.step("Utworzenie grupy i dodanie uczestnika", async () => {
    await expect(
      page.getByRole("heading", { name: "Nie ma jeszcze żadnej grupy" }),
    ).toBeVisible();
    // Przy pustej liście oba widoczne przyciski o tej nazwie otwierają ten sam dialog.
    await page
      .getByRole("button", { name: "Nowa grupa", exact: true })
      .first()
      .click();
    const group = page.getByRole("dialog", { name: "Nowa grupa" });
    await group.getByLabel("Nazwa grupy").fill(groupName);
    await group
      .getByRole("combobox", { name: "Rodzaj", exact: true })
      .selectOption({ label: "Dom" });
    await group.getByRole("button", { name: "Utwórz grupę" }).click();
    await expect(group).toBeHidden();
    await menu.getByRole("button", { name: "Osoby", exact: true }).click();
    const people = page.getByRole("region", { name: "Osoby" });
    await expect(people.getByText(owner, { exact: true })).toBeVisible();
    await people.getByLabel("Nowa osoba").fill(guest);
    await people.getByRole("button", { name: "Dodaj osobę" }).click();
    await expect(people.getByText(guest, { exact: true })).toBeVisible();
  });

  const manualShare = BigInt(manualMinor) / 2n;
  await test.step("Ręczny wydatek i równy podział", async () => {
    await menu.getByRole("button", { name: /^Wydatki/ }).click();
    await page
      .getByRole("button", { name: "Dodaj wydatek", exact: true })
      .click();
    const expense = page.getByRole("dialog", { name: "Dodaj wydatek" });
    await expense.getByLabel("Nazwa wydatku").fill(manualTitle);
    await expense
      .getByLabel("Kwota (zł)", { exact: true })
      .fill(minorToInput(manualMinor));
    await expense
      .getByLabel("Data", { exact: true })
      .fill(`${previousYear}-12-31`);
    await expense
      .getByRole("combobox", { name: "Kategoria", exact: true })
      .selectOption({ label: category });
    const split = expense.getByRole("group", { name: "Równy podział kosztu" });
    await expect(split.getByRole("checkbox", { name: owner })).toBeChecked();
    await expect(split.getByRole("checkbox", { name: guest })).toBeChecked();
    await expense.getByRole("button", { name: "Zapisz wydatek" }).click();
    await expect(expense).toBeHidden();
    await expect(
      expenseRow(manualTitle).getByText(formatMoney(manualMinor)),
    ).toBeVisible();
    await menu.getByRole("button", { name: "Rozliczenia" }).click();
    await expectBalances(manualShare);
  });

  const expenseBalance = manualShare + BigInt(receiptMinor) / 2n;
  await test.step("Paragon z ręcznie wpisanymi pozycjami", async () => {
    await menu.getByRole("button", { name: /^Wydatki/ }).click();
    await page.getByRole("button", { name: "Dodaj z paragonu" }).click();
    const expense = page.getByRole("dialog", {
      name: "Dodaj wydatek z paragonu",
    });
    await expense
      .getByLabel(/Wybierz obraz JPG, PNG lub WebP/)
      .setInputFiles(receiptImage);
    await expect(
      expense.getByRole("button", { name: "Odczytaj przez AI" }),
    ).toBeDisabled();
    await expense.getByLabel("Nazwa wydatku").fill(receiptTitle);
    await expense
      .getByLabel("Kwota (zł)", { exact: true })
      .fill(minorToInput(receiptMinor));
    await expense.getByLabel("Data", { exact: true }).fill(todayIso());
    for (const [index, item] of items.entries()) {
      await expense.getByRole("button", { name: "Dodaj pozycję" }).click();
      const row = expense.getByRole("group", { name: `Pozycja ${index + 1}` });
      await row.getByLabel("Nazwa produktu").fill(item.name);
      await row
        .getByLabel("Kwota (zł)", { exact: true })
        .fill(minorToInput(item.minor));
      await row
        .getByRole("combobox", { name: "Kategoria produktu", exact: true })
        .selectOption({ label: category });
    }
    await expense.getByRole("button", { name: "Zapisz wydatek" }).click();
    await expect(expense).toBeHidden();
    const saved = expenseRow(receiptTitle);
    await expect(saved.getByText(formatMoney(receiptMinor))).toBeVisible();
    await saved.getByRole("button", { name: "Paragon", exact: true }).click();
    const photo = page.getByRole("dialog", { name: "Zdjęcie paragonu" });
    await expect(
      photo.getByRole("img", { name: "Zapisany paragon" }),
    ).toHaveJSProperty("naturalWidth", 1);
    await photo.getByRole("button", { name: "Zamknij" }).click();
    await saved.getByRole("button", { name: "Edytuj" }).click();
    const edit = page.getByRole("dialog", { name: "Popraw wydatek" });
    for (const [index, item] of items.entries()) {
      const row = edit.getByRole("group", { name: `Pozycja ${index + 1}` });
      await expect(row.getByLabel("Nazwa produktu")).toHaveValue(item.name);
      await expect(row.getByLabel("Kwota (zł)", { exact: true })).toHaveValue(
        minorToInput(item.minor),
      );
    }
    await edit.getByRole("button", { name: "Zamknij formularz" }).click();
    await menu.getByRole("button", { name: "Rozliczenia" }).click();
    await expectBalances(expenseBalance);
  });

  await test.step("Wyszukiwanie wydatku z poprzedniego roku", async () => {
    await menu.getByRole("button", { name: /^Wydatki/ }).click();
    await page
      .getByRole("button", { name: "Ten miesiąc", exact: true })
      .click();
    await expect(expenseRow(receiptTitle)).toBeVisible();
    await expect(expenseRow(manualTitle)).toHaveCount(0);

    await page.getByRole("button", { name: "Wszystkie", exact: true }).click();
    await expect(expenseRow(manualTitle)).toBeVisible();
    await expect(expenseRow(receiptTitle)).toBeVisible();
    await page
      .getByRole("searchbox", { name: "Szukaj wydatku" })
      .fill("zakupy");
    await expect(
      page.getByText("Pokazano 1 z 1", { exact: true }),
    ).toBeVisible();
    await expect(expenseRow(manualTitle)).toBeVisible();
    await expect(expenseRow(receiptTitle)).toHaveCount(0);
    await expect(
      page
        .getByRole("region", { name: "Podsumowanie wydatków (cała historia)" })
        .getByText("2 wydatki", { exact: true }),
    ).toBeVisible();
    await menu.getByRole("button", { name: "Rozliczenia" }).click();
  });

  const withDebt = expenseBalance + BigInt(debtMinor);
  await test.step("Dług zwiększa proponowany przelew", async () => {
    await entries.getByRole("radio", { name: "Dług", exact: true }).check();
    await entries
      .getByRole("combobox", { name: "Kto jest winien", exact: true })
      .selectOption({ label: guest });
    await entries
      .getByRole("combobox", { name: "Komu", exact: true })
      .selectOption({ label: owner });
    await entries.getByLabel("Kwota (zł)").fill(minorToInput(debtMinor));
    await entries.getByRole("button", { name: "Dodaj dług" }).click();
    await expect(
      history.getByText(formatMoney(debtMinor), { exact: true }),
    ).toBeVisible();
    await expect(
      transfer.getByText(formatMoney(withDebt), { exact: true }),
    ).toBeVisible();
    await expectBalances(withDebt);
  });

  await test.step("Częściowa spłata zmniejsza salda i zapisuje się w historii", async () => {
    await entries.getByRole("radio", { name: "Spłata", exact: true }).check();
    await entries
      .getByRole("combobox", { name: "Płatnik", exact: true })
      .selectOption({ label: guest });
    await entries
      .getByRole("combobox", { name: "Odbiorca", exact: true })
      .selectOption({ label: owner });
    await entries.getByLabel("Kwota (zł)").fill(minorToInput(paymentMinor));
    await entries.getByRole("button", { name: "Dodaj spłatę" }).click();
    const remaining = withDebt - BigInt(paymentMinor);
    await expectBalances(remaining);
    await page.reload();
    await menu.getByRole("button", { name: "Rozliczenia" }).click();
    await expect(
      history.getByText(formatMoney(paymentMinor), { exact: true }),
    ).toBeVisible();
    await expect(
      transfer.getByText(formatMoney(remaining), { exact: true }),
    ).toBeVisible();
    await expectBalances(remaining);
  });
});

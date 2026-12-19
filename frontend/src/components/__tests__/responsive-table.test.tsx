import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ResponsiveTable, type Column } from "@/components/responsive-table";

interface Sale {
  id: string;
  client: string;
  method: string;
  amount: string;
}

const rows: Sale[] = [
  { id: "1", client: "Valentina Ríos", method: "Nequi", amount: "$ 140.000" },
  {
    id: "2",
    client: "Mateo Rodríguez",
    method: "Efectivo",
    amount: "$ 80.000",
  },
];

const columns: Column<Sale>[] = [
  { header: "Cliente", card: "title", cell: (s) => s.client },
  {
    header: "Medio",
    cell: (s) => s.method,
    cardCell: (s) => `Pagó con ${s.method}`,
  },
  { header: "Valor", card: "value", cell: (s) => s.amount },
  { header: "Nota", card: "hidden", cell: () => "interna" },
];

function screenWidth(phone: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn((query: string) => ({
      matches: phone && query.includes("max-width"),
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  );
}

describe("ResponsiveTable", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("is a table from 640 px up", () => {
    screenWidth(false);
    render(
      <ResponsiveTable
        label="Ventas"
        rows={rows}
        rowKey={(s) => s.id}
        columns={columns}
      />,
    );
    const table = screen.getByRole("table", { name: "Ventas" });
    expect(within(table).getAllByRole("columnheader")).toHaveLength(4);
    expect(within(table).getByText("Nequi")).toBeInTheDocument();
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
  });

  it("is a list of cards on phones, with the card texts and without hidden columns", () => {
    screenWidth(true);
    render(
      <ResponsiveTable
        label="Ventas"
        rows={rows}
        rowKey={(s) => s.id}
        columns={columns}
      />,
    );
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Ventas" });
    const cards = within(list).getAllByRole("listitem");
    expect(cards).toHaveLength(2);
    expect(cards[0]).toHaveTextContent("Valentina Ríos");
    expect(cards[0]).toHaveTextContent("$ 140.000");
    expect(cards[0]).toHaveTextContent("Pagó con Nequi");
    expect(cards[0]).not.toHaveTextContent("interna");
  });

  it("always shows cards when asked, for narrow columns", () => {
    screenWidth(false);
    render(
      <ResponsiveTable
        label="Créditos por vencer"
        layout="cards"
        rows={rows}
        rowKey={(s) => s.id}
        columns={columns}
      />,
    );
    expect(
      screen.getByRole("list", { name: "Créditos por vencer" }),
    ).toBeInTheDocument();
  });
});

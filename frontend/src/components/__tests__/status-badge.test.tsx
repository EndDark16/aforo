import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { STATES, StatusBadge, stateOf } from "@/components/status-badge";

describe("StatusBadge", () => {
  it("gives every state a Spanish label and a semantic tone", () => {
    expect(stateOf("booking", "confirmed")).toEqual(["Confirmada", "success"]);
    expect(stateOf("booking", "attended")).toEqual(["Asistió", "success"]);
    expect(stateOf("member", "active")).toEqual(["Activo", "success"]);
    expect(stateOf("waitlist", "waiting")).toEqual(["En espera", "warning"]);
    expect(stateOf("lot", "expiring")).toEqual(["Por vencer", "warning"]);
    expect(stateOf("booking", "cancelled")).toEqual(["Cancelada", "neutral"]);
    expect(stateOf("lot", "used")).toEqual(["Usado", "neutral"]);
    expect(stateOf("lot", "expired")).toEqual(["Vencido", "neutral"]);
    expect(stateOf("booking", "no_show")).toEqual(["No asistió", "danger"]);
    expect(stateOf("member", "blocked")).toEqual(["Bloqueado", "danger"]);
  });

  it("falls back to a neutral badge for an unknown state", () => {
    expect(stateOf("booking", "something_new")).toEqual([
      "something_new",
      "neutral",
    ]);
  });

  it("never paints a state with the brand red", () => {
    for (const [kind, table] of Object.entries(STATES)) {
      for (const status of Object.keys(table)) {
        const { container, unmount } = render(
          <StatusBadge kind={kind as "booking"} status={status} />,
        );
        expect(container.textContent).toBe(
          stateOf(kind as "booking", status)[0],
        );
        expect(container.innerHTML).not.toMatch(/primary|destructive/);
        unmount();
      }
    }
  });

  it("renders a custom label with the tone of its state", () => {
    render(
      <StatusBadge kind="member" status="blocked">
        Bloqueado hasta el 25 dic
      </StatusBadge>,
    );
    const badge = screen.getByText("Bloqueado hasta el 25 dic");
    expect(badge).toHaveAttribute("data-tone", "danger");
    expect(badge.className).toMatch(/text-red-800/);
  });

  it("paints confirmed bookings green", () => {
    render(<StatusBadge kind="booking" status="confirmed" />);
    expect(screen.getByText("Confirmada")).toHaveAttribute(
      "data-tone",
      "success",
    );
  });
});

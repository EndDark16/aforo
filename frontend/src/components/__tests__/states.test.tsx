import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { EmptyState, ErrorState } from "@/components/states";
import { ApiError } from "@/lib/api";

describe("state components", () => {
  it("shows the API message and the support code, and retries", async () => {
    const onRetry = vi.fn();
    render(
      <ErrorState
        error={new ApiError(500, { code: "INTERNAL_ERROR" }, "req-42")}
        onRetry={onRetry}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("req-42");
    await userEvent.click(screen.getByRole("button", { name: /reintentar/i }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("renders empty states with their title", () => {
    render(<EmptyState title="No tienes mensajes." />);
    expect(screen.getByText("No tienes mensajes.")).toBeInTheDocument();
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ServerStatus } from "@/components/server-status";

function renderStatus() {
  const client = new QueryClient();
  const invalidate = vi.spyOn(client, "invalidateQueries");
  render(
    <QueryClientProvider client={client}>
      <ServerStatus />
    </QueryClientProvider>,
  );
  return { invalidate };
}

let fetchMock: ReturnType<typeof vi.fn>;

beforeEach(() => {
  vi.useFakeTimers();
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("ServerStatus", () => {
  it("stays hidden when the API answers quickly", async () => {
    fetchMock.mockResolvedValue(new Response("{}", { status: 200 }));
    renderStatus();
    await act(() => vi.advanceTimersByTimeAsync(5000));
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("says the server is waking up after 3 seconds and refetches once it answers", async () => {
    let answer: (r: Response) => void = () => undefined;
    fetchMock.mockReturnValue(
      new Promise<Response>((resolve) => (answer = resolve)),
    );
    const { invalidate } = renderStatus();
    await act(() => vi.advanceTimersByTimeAsync(2999));
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(1));
    expect(screen.getByRole("status")).toHaveTextContent(
      "Despertando el servidor",
    );
    await act(async () => answer(new Response("{}", { status: 200 })));
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(invalidate).toHaveBeenCalled();
  });

  it("keeps retrying while the proxy reports the API down", async () => {
    fetchMock
      .mockResolvedValueOnce(new Response("", { status: 502 }))
      .mockResolvedValueOnce(new Response("{}", { status: 200 }));
    renderStatus();
    await act(() => vi.advanceTimersByTimeAsync(0));
    expect(screen.getByRole("status")).toHaveTextContent(
      "Despertando el servidor",
    );
    await act(() => vi.advanceTimersByTimeAsync(3000));
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("shows the offline notice when the browser loses the connection", async () => {
    fetchMock.mockResolvedValue(new Response("{}", { status: 200 }));
    renderStatus();
    await act(() => vi.advanceTimersByTimeAsync(0));
    act(() => {
      window.dispatchEvent(new Event("offline"));
    });
    expect(screen.getByRole("status")).toHaveTextContent("Sin conexión");
    act(() => {
      window.dispatchEvent(new Event("online"));
    });
    await act(() => vi.advanceTimersByTimeAsync(0));
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});

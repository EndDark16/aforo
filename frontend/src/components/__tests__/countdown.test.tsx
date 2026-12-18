import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Countdown } from "@/components/client/countdown";

describe("Countdown", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-17T12:00:00Z"));
  });
  afterEach(() => vi.useRealTimers());

  it("ticks down every second and reports expiry once", () => {
    const onExpire = vi.fn();
    render(<Countdown until="2026-12-17T12:01:05Z" onExpire={onExpire} />);
    expect(screen.getByText("1:05")).toBeInTheDocument();
    act(() => vi.advanceTimersByTime(5000));
    expect(screen.getByText("1:00")).toBeInTheDocument();
    act(() => vi.advanceTimersByTime(60_000));
    expect(screen.getByText("vencida")).toBeInTheDocument();
    expect(onExpire).toHaveBeenCalledTimes(1);
  });
});

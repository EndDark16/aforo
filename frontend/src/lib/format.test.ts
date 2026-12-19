import { describe, expect, it } from "vitest";

import {
  capitalize,
  formatAt,
  formatHour,
  formatRange,
  formatClock,
  formatCOPShort,
  percentChange,
  formatPhone,
  dayStart,
  formatCOP,
  formatDateTime,
  formatTime,
  localDateKey,
  minutesUntil,
  parseCOP,
  weekDays,
  weekStart,
} from "./format";

const TZ = "America/Bogota";

describe("COP money", () => {
  it("formats integers with dot thousands separators", () => {
    expect(formatCOP(140000)).toBe("$ 140.000");
    expect(formatCOP(1234567)).toBe("$ 1.234.567");
    expect(formatCOP(0)).toBe("$ 0");
    expect(formatCOP(-5000)).toBe("-$ 5.000");
  });

  it("parses what it formats, and plain digits", () => {
    expect(parseCOP("$ 140.000")).toBe(140000);
    expect(parseCOP("140000")).toBe(140000);
    expect(parseCOP("  ")).toBeNull();
    expect(parseCOP(formatCOP(987654))).toBe(987654);
  });
});

describe("dates in the studio time zone", () => {
  // 2026-12-17 23:30 UTC is 18:30 on Thursday in Bogotá (UTC-5).
  const instant = "2026-12-17T23:30:00Z";

  it("formats times in Spanish (Colombia) style", () => {
    expect(formatTime(instant, TZ)).toBe("6:30 p. m.");
    expect(formatTime("2026-12-17T11:05:00Z", TZ)).toBe("6:05 a. m.");
    expect(formatDateTime(instant, TZ)).toBe("jue 17 dic, 6:30 p. m.");
  });

  it("keys days by the local calendar date, not UTC", () => {
    expect(localDateKey("2026-12-18T03:00:00Z", TZ)).toBe("2026-12-17");
  });

  it("finds local midnight of the day", () => {
    expect(dayStart(new Date("2026-12-18T03:00:00Z"), TZ).toISOString()).toBe(
      "2026-12-17T05:00:00.000Z",
    );
  });

  it("starts the week on Monday at local midnight", () => {
    const start = weekStart(new Date(instant), TZ);
    expect(start.toISOString()).toBe("2026-12-14T05:00:00.000Z");
    const days = weekDays(start, TZ);
    expect(days).toHaveLength(7);
    expect(days.map((d) => localDateKey(d, TZ))).toEqual([
      "2026-12-14",
      "2026-12-15",
      "2026-12-16",
      "2026-12-17",
      "2026-12-18",
      "2026-12-19",
      "2026-12-20",
    ]);
  });

  it("counts whole minutes until a moment, never negative", () => {
    const now = new Date("2026-12-17T12:00:00Z");
    expect(minutesUntil("2026-12-17T12:30:00Z", now)).toBe(30);
    expect(minutesUntil("2026-12-17T11:00:00Z", now)).toBe(0);
  });

  it("capitalizes the first letter only", () => {
    expect(capitalize("jueves 17")).toBe("Jueves 17");
    expect(capitalize("")).toBe("");
  });
});

describe("formatPhone", () => {
  it("groups a Colombian mobile and dials it with the country code", () => {
    expect(formatPhone("3100000016")).toEqual({
      label: "310 000 0016",
      href: "tel:+573100000016",
    });
    expect(formatPhone("+57 310 000 0016")).toEqual({
      label: "310 000 0016",
      href: "tel:+573100000016",
    });
  });

  it("leaves other numbers as typed", () => {
    expect(formatPhone(" +1 (555) 010-2030 ")).toEqual({
      label: "+1 (555) 010-2030",
      href: "tel:+15550102030",
    });
  });
});

describe("formatCOPShort", () => {
  it("writes chart amounts the Colombian way", () => {
    expect(formatCOPShort(3_000_000)).toBe("$3 M");
    expect(formatCOPShort(1_500_000)).toBe("$1,5 M");
    expect(formatCOPShort(800_000)).toBe("$800 mil");
    expect(formatCOPShort(0)).toBe("$0");
  });
});

describe("percentChange", () => {
  it("compares with the previous value, or says nothing without one", () => {
    expect(percentChange(120, 100)).toBe("+20 %");
    expect(percentChange(95, 100)).toBe("-5 %");
    expect(percentChange(10, 0)).toBeNull();
  });
});

describe("formatClock", () => {
  it("reads schedule times on a 12-hour clock", () => {
    expect(formatClock("06:00")).toBe("6:00 a. m.");
    expect(formatClock("12:30:00")).toBe("12:30 p. m.");
    expect(formatClock("18:05")).toBe("6:05 p. m.");
    expect(formatClock("00:15")).toBe("12:15 a. m.");
  });
});

describe("one way to write dates and times", () => {
  it("uses the same pieces everywhere", () => {
    const at = new Date("2026-12-19T11:00:00Z");
    expect(formatAt(at, "America/Bogota")).toBe("sáb 19 dic a las 6:00 a. m.");
    expect(
      formatRange(at, new Date("2026-12-25T11:00:00Z"), "America/Bogota"),
    ).toBe("19 dic – 25 dic 2026");
    expect(formatHour(6)).toBe("6 a. m.");
    expect(formatHour(12)).toBe("12 p. m.");
    expect(formatHour(19)).toBe("7 p. m.");
  });
});

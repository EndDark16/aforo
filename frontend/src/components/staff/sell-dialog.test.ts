import { describe, expect, it } from "vitest";

import { formatDay } from "@/lib/format";

import { expiryDate } from "./sell-dialog";

describe("expiryDate", () => {
  it("counts the validity from the studio's local date, like the API", () => {
    // 11:30 p. m. on 31 Dec in Bogotá is already 1 Jan in UTC: the local date still counts.
    const lateNight = new Date("2027-01-01T04:30:00Z");
    expect(
      formatDay(expiryDate(lateNight, 30, "America/Bogota"), "America/Bogota"),
    ).toBe(formatDay(new Date("2027-01-30T17:00:00Z"), "America/Bogota"));
  });
});

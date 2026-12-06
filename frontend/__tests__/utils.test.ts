import { describe, expect, it } from "vitest";
import { formatBytes } from "@/lib/utils";

describe("Frontend utilities", () => {
  it("formats byte sizes cleanly", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(1024)).toBe("1 KB");
    expect(formatBytes(1048576)).toBe("1 MB");
  });
});

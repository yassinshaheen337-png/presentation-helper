import { describe, expect, it } from "vitest";
import { formatBytes, formatNumber, statusTone } from "@/lib/format";

describe("format helpers", () => {
  it("formats byte sizes", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(1024)).toBe("1.0 KB");
    expect(formatBytes(5 * 1024 * 1024)).toBe("5.0 MB");
  });

  it("maps statuses to badge tones", () => {
    expect(statusTone("ready")).toBe("ok");
    expect(statusTone("verified")).toBe("ok");
    expect(statusTone("needs_review")).toBe("warn");
    expect(statusTone("failed")).toBe("danger");
    expect(statusTone("conflicting")).toBe("danger");
    expect(statusTone("processing")).toBe("accent");
    expect(statusTone("unknown")).toBe("neutral");
  });

  it("formats numbers for both locales", () => {
    expect(formatNumber(1200, "en")).toContain("1");
    expect(formatNumber(1200, "ar")).not.toBe("");
  });
});

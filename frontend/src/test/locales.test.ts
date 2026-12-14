import { describe, expect, it } from "vitest";
import { ar } from "@/locales/ar";
import { en } from "@/locales/en";
import { translate } from "@/stores/preferences";

describe("translations", () => {
  it("has an Arabic string for every English key", () => {
    for (const key of Object.keys(en) as Array<keyof typeof en>) {
      expect(ar[key], `missing Arabic translation for ${key}`).toBeTruthy();
    }
  });

  it("keeps named placeholders identical between locales", () => {
    for (const key of Object.keys(en) as Array<keyof typeof en>) {
      const placeholders = (text: string) => (text.match(/\{[a-z_]+\}/gi) ?? []).sort().join(",");
      expect(placeholders(ar[key]), `placeholder mismatch for ${key}`).toBe(placeholders(en[key]));
    }
  });

  it("substitutes variables", () => {
    expect(translate("en", "library.pageCount", { count: 12 })).toContain("12");
    expect(translate("ar", "reader.page", { page: 3, total: 10 })).toContain("3");
  });

  it("falls back to the key when a translation is missing", () => {
    expect(translate("en", "does.not.exist" as never)).toBe("does.not.exist");
  });
});

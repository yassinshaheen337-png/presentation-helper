import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { Locale } from "@/types";
import { ar } from "@/locales/ar";
import { en, type TranslationKey } from "@/locales/en";

export type ThemeMode = "light" | "dark";

interface PreferencesState {
  locale: Locale;
  theme: ThemeMode;
  setLocale: (locale: Locale) => void;
  setTheme: (theme: ThemeMode) => void;
  toggleTheme: () => void;
}

const dictionaries = { ar, en } as const;

export const usePreferences = create<PreferencesState>()(
  persist(
    (set, get) => ({
      locale: "ar",
      theme: "light",
      setLocale: (locale) => {
        set({ locale });
        applyDocumentLocale(locale);
      },
      setTheme: (theme) => {
        set({ theme });
        applyDocumentTheme(theme);
      },
      toggleTheme: () => {
        const theme: ThemeMode = get().theme === "light" ? "dark" : "light";
        set({ theme });
        applyDocumentTheme(theme);
      },
    }),
    { name: "aaiw-preferences" },
  ),
);

export function applyDocumentLocale(locale: Locale): void {
  const dir = locale === "ar" ? "rtl" : "ltr";
  document.documentElement.setAttribute("dir", dir);
  document.documentElement.setAttribute("lang", locale);
}

export function applyDocumentTheme(theme: ThemeMode): void {
  document.documentElement.classList.toggle("dark", theme === "dark");
  document.documentElement.style.colorScheme = theme;
}

export function translate(locale: Locale, key: TranslationKey, vars?: Record<string, string | number>): string {
  let text: string = dictionaries[locale][key] ?? dictionaries.en[key] ?? key;
  if (vars) {
    for (const [name, value] of Object.entries(vars)) {
      text = text.replaceAll(`{${name}}`, String(value));
    }
  }
  return text;
}

export function useT() {
  const locale = usePreferences((state) => state.locale);
  return {
    locale,
    dir: locale === "ar" ? ("rtl" as const) : ("ltr" as const),
    t: (key: TranslationKey, vars?: Record<string, string | number>) => translate(locale, key, vars),
  };
}

export function initDocumentPreferences(): void {
  const { locale, theme } = usePreferences.getState();
  applyDocumentLocale(locale);
  applyDocumentTheme(theme);
}

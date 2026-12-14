import { BookOpen, Languages, Loader2, Moon, Sun } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { usePreferences, useT } from "@/stores/preferences";

export function AuthLayout({ children, title, subtitle }: { children: ReactNode; title: string; subtitle: string }) {
  const { t, locale } = useT();
  const { theme, toggleTheme, setLocale } = usePreferences();

  return (
    <div className="flex min-h-screen bg-canvas">
      <div className="relative hidden w-1/2 flex-col justify-between overflow-hidden border-e border-line bg-accent-soft p-10 lg:flex">
        <div className="flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-md bg-accent text-accent-ink">
            <BookOpen className="h-5 w-5" />
          </div>
          <span className="font-display text-base font-semibold text-ink">{t("app.name")}</span>
        </div>
        <div className="max-w-md">
          <p className="font-display text-3xl leading-tight text-ink">{t("app.tagline")}</p>
          <ul className="mt-8 space-y-3 text-sm text-ink/80">
            <li>· {t("dash.workflow.1")}</li>
            <li>· {t("dash.workflow.2")}</li>
            <li>· {t("dash.workflow.4")}</li>
          </ul>
        </div>
        <p className="text-[11px] text-ink/60">{t("auth.localNote")}</p>
        <div className="pointer-events-none absolute -bottom-24 -end-16 h-72 w-72 rounded-full border border-accent/15" />
        <div className="pointer-events-none absolute -bottom-10 -end-4 h-52 w-52 rounded-full border border-accent/20" />
      </div>

      <div className="flex w-full flex-col lg:w-1/2">
        <div className="flex items-center justify-between px-6 py-5">
          <div className="flex items-center gap-2 lg:invisible">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-accent text-accent-ink">
              <BookOpen className="h-4 w-4" />
            </div>
            <span className="font-display text-sm font-semibold">{t("app.name")}</span>
          </div>
          <div className="flex items-center gap-1">
            <Button variant="ghost" size="icon" onClick={() => setLocale(locale === "ar" ? "en" : "ar")} aria-label={t("common.language")}>
              <Languages className="h-4 w-4" />
            </Button>
            <Button variant="ghost" size="icon" onClick={toggleTheme} aria-label={theme === "dark" ? t("common.light") : t("common.dark")}>
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </Button>
          </div>
        </div>

        <div className="flex flex-1 items-center justify-center px-6 pb-16">
          <div className="w-full max-w-sm">
            <h1 className="font-display h-display text-2xl text-ink">{title}</h1>
            <p className="mt-1.5 text-sm text-muted">{subtitle}</p>
            <div className="mt-7">{children}</div>
          </div>
        </div>
      </div>
    </div>
  );
}

export function SubmitButton({ pending, children }: { pending: boolean; children: ReactNode }) {
  return (
    <Button type="submit" className="w-full" disabled={pending}>
      {pending ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
      {children}
    </Button>
  );
}

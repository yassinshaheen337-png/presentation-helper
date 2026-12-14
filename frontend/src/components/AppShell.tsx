import { useQuery } from "@tanstack/react-query";
import {
  BookOpen,
  ChevronLeft,
  Languages,
  Library,
  LogOut,
  Menu,
  Moon,
  Presentation,
  Settings,
  ShieldCheck,
  Sun,
  X,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { useLogout, useCurrentUser } from "@/hooks/useAuth";
import { cn } from "@/lib/cn";
import { api } from "@/services/api";
import { usePreferences, useT } from "@/stores/preferences";

function NavItem({
  to,
  icon,
  label,
  onNavigate,
}: {
  to: string;
  icon: ReactNode;
  label: string;
  onNavigate?: () => void;
}) {
  return (
    <NavLink
      to={to}
      onClick={onNavigate}
      className={({ isActive }) =>
        cn(
          "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-colors",
          isActive
            ? "bg-accent-soft font-medium text-accent"
            : "text-muted hover:bg-elevated hover:text-ink",
        )
      }
    >
      {icon}
      <span>{label}</span>
    </NavLink>
  );
}

export function AppShell() {
  const { t, locale } = useT();
  const user = useCurrentUser();
  const logout = useLogout();
  const { theme, toggleTheme, setLocale } = usePreferences();
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();

  const books = useQuery({
    queryKey: ["books", "sidebar"],
    queryFn: () => api.books.list({ limit: 8 }),
    staleTime: 30_000,
  });

  const nav = (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2.5 px-4 py-5">
        <div className="flex h-9 w-9 items-center justify-center rounded-md bg-accent text-accent-ink">
          <BookOpen className="h-5 w-5" />
        </div>
        <div className="min-w-0">
          <p className="truncate font-display text-sm font-semibold text-ink">{t("app.name")}</p>
          <p className="truncate text-[11px] text-muted">{t("app.tagline")}</p>
        </div>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 pb-4 scroll-thin">
        <NavItem to="/dashboard" icon={<BookOpen className="h-4 w-4" />} label={t("nav.dashboard")} onNavigate={() => setMobileOpen(false)} />
        <NavItem to="/library" icon={<Library className="h-4 w-4" />} label={t("nav.library")} onNavigate={() => setMobileOpen(false)} />
        <NavItem to="/presentations" icon={<Presentation className="h-4 w-4" />} label={t("nav.presentations")} onNavigate={() => setMobileOpen(false)} />

        <div className="px-3 pb-1 pt-5 text-[10px] font-semibold uppercase tracking-wider text-muted">
          {t("nav.books")}
        </div>
        {books.data?.items.length ? (
          books.data.items.map((book) => (
            <NavLink
              key={book.id}
              to={`/books/${book.id}`}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-2 rounded-md px-3 py-1.5 text-[13px] transition-colors",
                  isActive ? "text-accent" : "text-muted hover:text-ink",
                )
              }
            >
              <span
                className={cn(
                  "h-1.5 w-1.5 shrink-0 rounded-full",
                  book.status === "ready" ? "bg-ok" : book.status === "failed" ? "bg-danger" : "bg-warn",
                )}
              />
              <span className="truncate">{book.title}</span>
            </NavLink>
          ))
        ) : (
          <p className="px-3 text-[12px] text-muted">{t("library.empty")}</p>
        )}

        <div className="mt-3 space-y-1 border-t border-line pt-3">
          <NavItem to="/settings" icon={<Settings className="h-4 w-4" />} label={t("nav.settings")} onNavigate={() => setMobileOpen(false)} />
          {user?.role === "admin" || user?.role === "owner" ? (
            <NavItem to="/admin" icon={<ShieldCheck className="h-4 w-4" />} label={t("nav.admin")} onNavigate={() => setMobileOpen(false)} />
          ) : null}
        </div>
      </nav>

      <div className="border-t border-line p-3">
        <div className="mb-2 flex items-center justify-between gap-2">
          <button
            onClick={() => setLocale(locale === "ar" ? "en" : "ar")}
            className="inline-flex items-center gap-1.5 rounded-md px-2 py-1.5 text-xs text-muted hover:bg-elevated hover:text-ink"
            aria-label={t("common.language")}
          >
            <Languages className="h-3.5 w-3.5" />
            {locale === "ar" ? t("common.english") : t("common.arabic")}
          </button>
          <button
            onClick={toggleTheme}
            className="inline-flex items-center gap-1.5 rounded-md px-2 py-1.5 text-xs text-muted hover:bg-elevated hover:text-ink"
            aria-label={theme === "dark" ? t("common.light") : t("common.dark")}
          >
            {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </button>
        </div>
        <div className="flex items-center gap-2 rounded-md bg-elevated px-2.5 py-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-full bg-accent-soft text-[11px] font-semibold text-accent">
            {user?.display_name?.slice(0, 2).toUpperCase() ?? "?"}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-medium text-ink">{user?.display_name}</p>
            <p className="truncate text-[10px] text-muted">{user?.email}</p>
          </div>
          <Button variant="ghost" size="icon" onClick={() => logout.mutate()} aria-label={t("nav.signout")}>
            <LogOut className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-canvas">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 border-e border-line bg-surface lg:block">
        {nav}
      </aside>

      {mobileOpen ? (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setMobileOpen(false)} />
          <aside className="absolute inset-y-0 start-0 w-72 border-e border-line bg-surface">
            <button
              className="absolute end-3 top-4 rounded-md p-1.5 text-muted hover:bg-elevated"
              onClick={() => setMobileOpen(false)}
              aria-label={t("common.close")}
            >
              <X className="h-4 w-4" />
            </button>
            {nav}
          </aside>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-line bg-canvas/90 px-4 backdrop-blur lg:hidden">
          <button
            className="rounded-md p-2 text-muted hover:bg-elevated"
            onClick={() => setMobileOpen(true)}
            aria-label="Menu"
          >
            <Menu className="h-5 w-5" />
          </button>
          <span className="font-display text-sm font-semibold">{t("app.name")}</span>
          <Link to="/library" className="rounded-md p-2 text-muted hover:bg-elevated" aria-label={t("nav.library")}>
            <ChevronLeft className="h-5 w-5 rtl:rotate-180" />
          </Link>
        </header>
        <main key={location.pathname} className="fade-in mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-10">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

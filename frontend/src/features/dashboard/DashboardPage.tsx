import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Library,
  Loader2,
  Presentation,
  Sparkles,
} from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { Badge, Skeleton } from "@/components/ui/badge";
import { Card, CardBody, CardHeader, CardTitle, EmptyState, PageHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { formatDate, formatNumber, statusTone } from "@/lib/format";
import { api } from "@/services/api";
import { useT } from "@/stores/preferences";
import type { TranslationKey } from "@/locales/en";

function StatCard({
  icon,
  label,
  value,
  tone,
}: {
  icon: React.ReactNode;
  label: string;
  value: number | string;
  tone?: string;
}) {
  return (
    <Card>
      <CardBody className="flex items-center gap-3">
        <div className={`flex h-10 w-10 items-center justify-center rounded-md bg-elevated ${tone ?? "text-accent"}`}>
          {icon}
        </div>
        <div>
          <p className="text-[11px] font-medium uppercase tracking-wider text-muted">{label}</p>
          <p className="font-display text-2xl text-ink">{value}</p>
        </div>
      </CardBody>
    </Card>
  );
}

export function DashboardPage() {
  const { t, locale } = useT();
  const navigate = useNavigate();
  const books = useQuery({ queryKey: ["books", "dashboard"], queryFn: () => api.books.list({ limit: 100 }) });
  const presentations = useQuery({ queryKey: ["presentations", "dashboard"], queryFn: api.presentations.list });

  const bookItems = books.data?.items ?? [];
  const decks = presentations.data ?? [];
  const reviewCount = bookItems.filter((book) => book.status === "needs_review").length;
  const verifiedClaims = decks.reduce((sum, deck) => sum + (deck.verification_summary?.verified ?? 0), 0);
  const recentBooks = bookItems.slice(0, 4);
  const recentDecks = decks.slice(0, 4);
  const loading = books.isLoading || presentations.isLoading;

  return (
    <div>
      <PageHeader
        title={t("dash.title")}
        description={t("dash.subtitle")}
        actions={
          <Button onClick={() => navigate("/library/upload")}>
            <BookOpen className="h-4 w-4" />
            {t("dash.upload")}
          </Button>
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard icon={<Library className="h-4 w-4" />} label={t("dash.books")} value={formatNumber(books.data?.total ?? 0, locale)} />
        <StatCard
          icon={<AlertTriangle className="h-4 w-4" />}
          label={t("dash.needsReview")}
          value={formatNumber(reviewCount, locale)}
          tone={reviewCount ? "text-warn" : "text-ok"}
        />
        <StatCard
          icon={<Presentation className="h-4 w-4" />}
          label={t("dash.presentations")}
          value={formatNumber(decks.length, locale)}
        />
        <StatCard
          icon={<CheckCircle2 className="h-4 w-4" />}
          label={t("dash.verifiedClaims")}
          value={formatNumber(verifiedClaims, locale)}
          tone="text-ok"
        />
      </div>

      {loading ? (
        <div className="mt-6 grid gap-4 lg:grid-cols-2">
          <Skeleton className="h-56" />
          <Skeleton className="h-56" />
        </div>
      ) : bookItems.length === 0 ? (
        <div className="mt-6">
          <EmptyState
            icon={<BookOpen className="h-8 w-8" />}
            title={t("dash.empty.title")}
            body={t("dash.empty.body")}
            action={
              <Button onClick={() => navigate("/library/upload")}>
                <Sparkles className="h-4 w-4" />
                {t("dash.upload")}
              </Button>
            }
          />
        </div>
      ) : (
        <div className="mt-6 grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader className="flex items-center justify-between">
              <CardTitle>{t("dash.recentBooks")}</CardTitle>
              <Link to="/library" className="text-xs font-medium text-accent hover:underline">
                {t("nav.library")}
              </Link>
            </CardHeader>
            <CardBody className="divide-y divide-line p-0">
              {recentBooks.map((book) => (
                <Link
                  key={book.id}
                  to={`/books/${book.id}`}
                  className="flex items-center gap-3 px-5 py-3 transition-colors hover:bg-elevated"
                >
                  <div className="flex h-11 w-8 shrink-0 items-center justify-center overflow-hidden rounded-sm bg-accent-soft text-accent">
                    {book.has_cover ? (
                      <img src={api.books.coverUrl(book.id, book.updated_at)} alt="" className="h-full w-full object-cover" />
                    ) : (
                      <BookOpen className="h-4 w-4" />
                    )}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-ink">{book.title}</p>
                    <p className="mt-0.5 truncate text-xs text-muted">
                      {book.author || "—"} · {t("library.pageCount", { count: formatNumber(book.page_count, locale) })}
                    </p>
                  </div>
                  <Badge tone={statusTone(book.status)}>{t(`library.status.${book.status}` as TranslationKey)}</Badge>
                </Link>
              ))}
            </CardBody>
          </Card>

          <Card>
            <CardHeader className="flex items-center justify-between">
              <CardTitle>{t("dash.recentDecks")}</CardTitle>
              <Link to="/presentations" className="text-xs font-medium text-accent hover:underline">
                {t("nav.presentations")}
              </Link>
            </CardHeader>
            <CardBody className="divide-y divide-line p-0">
              {recentDecks.length ? (
                recentDecks.map((deck) => (
                  <Link
                    key={deck.id}
                    to={`/presentations/${deck.id}`}
                    className="flex items-center gap-3 px-5 py-3 transition-colors hover:bg-elevated"
                  >
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-accent-soft text-accent">
                      <Presentation className="h-4 w-4" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-ink">{deck.title}</p>
                      <p className="mt-0.5 text-xs text-muted">
                        {t("pres.slides", { count: deck.slide_count })} · {formatDate(deck.updated_at, locale)}
                      </p>
                    </div>
                    {deck.verification_summary ? (
                      <Badge tone={deck.verification_summary.export_allowed ? "ok" : "warn"}>
                        {deck.verification_summary.export_allowed ? t("pres.status.verified") : t("pres.status.needs_review")}
                      </Badge>
                    ) : null}
                  </Link>
                ))
              ) : (
                <div className="flex items-center justify-between px-5 py-6 text-sm text-muted">
                  <span>{t("pres.empty")}</span>
                  <Link to="/presentations/new" className="inline-flex items-center gap-1 text-accent hover:underline">
                    {t("pres.open")} <ArrowRight className="h-3.5 w-3.5 rtl:rotate-180" />
                  </Link>
                </div>
              )}
            </CardBody>
          </Card>
        </div>
      )}

      <Card className="mt-6">
        <CardHeader>
          <CardTitle>{t("dash.workflow")}</CardTitle>
        </CardHeader>
        <CardBody>
          <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {(["dash.workflow.1", "dash.workflow.2", "dash.workflow.3", "dash.workflow.4"] as const).map((key, index) => (
              <li key={key} className="flex gap-3">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-accent-soft text-[11px] font-semibold text-accent">
                  {index + 1}
                </span>
                <p className="text-xs leading-relaxed text-muted">{t(key)}</p>
              </li>
            ))}
          </ol>
        </CardBody>
      </Card>

      {presentations.isError || books.isError ? (
        <p className="mt-4 flex items-center gap-2 text-xs text-danger">
          <Loader2 className="h-3.5 w-3.5" />
          {t("common.error")}
        </p>
      ) : null}
    </div>
  );
}

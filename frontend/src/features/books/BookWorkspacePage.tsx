import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  FileText,
  Images,
  Loader2,
  Presentation,
  RefreshCw,
  Search,
  Sparkles,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Badge, Progress, Skeleton, Spinner } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, CardTitle, EmptyState, PageHeader } from "@/components/ui/card";
import { Input, Label, Textarea } from "@/components/ui/field";
import { Tabs } from "@/components/ui/overlay";
import { useDebounced } from "@/hooks/useDebounced";
import { errorMessage, useConfig } from "@/hooks/useAuth";
import { cn } from "@/lib/cn";
import { formatDate, formatNumber, statusTone } from "@/lib/format";
import { api } from "@/services/api";
import { useT } from "@/stores/preferences";
import type { TranslationKey } from "@/locales/en";

type Tab = "overview" | "reader" | "review" | "present";

const KNOWN_STAGES = new Set([
  "validating",
  "rendering",
  "extracting_text",
  "ocr",
  "structuring",
  "blocks",
  "completed",
]);

function stageLabel(t: ReturnType<typeof useT>["t"], stage: string): string {
  return KNOWN_STAGES.has(stage) ? t(`status.stage.${stage}` as TranslationKey) : stage || "—";
}

function JobCard({ bookId, onRefresh }: { bookId: string; onRefresh: () => void }) {
  const { t, locale } = useT();
  const queryClient = useQueryClient();
  const workspace = useQuery({
    queryKey: ["book", bookId, "workspace"],
    queryFn: () => api.books.workspace(bookId),
    refetchInterval: (query) => {
      const jobs = query.state.data?.jobs ?? [];
      const book = query.state.data?.book;
      const active = jobs.some((job) => ["queued", "processing"].includes(job.status));
      return active || book?.status === "processing" || book?.status === "queued" ? 2500 : false;
    },
  });

  const reprocess = useMutation({
    mutationFn: () => api.books.reprocess(bookId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["book", bookId] });
      onRefresh();
    },
  });

  const jobs = workspace.data?.jobs ?? [];
  const latest = jobs[0];

  return (
    <Card>
      <CardHeader className="flex items-center justify-between gap-3">
        <CardTitle>{t("book.processing")}</CardTitle>
        {workspace.data ? (
          <Badge tone={statusTone(workspace.data.book.status)}>
            {t(`library.status.${workspace.data.book.status}` as TranslationKey)}
          </Badge>
        ) : null}
      </CardHeader>
      <CardBody className="space-y-3">
        {latest ? (
          <>
            <Progress
              value={latest.progress}
              label={`${stageLabel(t, latest.stage)} · ${latest.progress}%`}
            />
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted">
              <span>
                {t("status.queued")} → {t("status.completed")} · {t("book.attempt")} {latest.attempts}/
                {latest.max_attempts}
              </span>
              <span>{formatDate(latest.created_at, locale)}</span>
            </div>
            {latest.error_message ? (
              <p className="rounded-md border border-danger/20 bg-danger-soft px-3 py-2 text-xs text-danger">
                {latest.error_code}: {latest.error_message}
              </p>
            ) : null}
            {workspace.data?.book.status_detail ? (
              <p className="text-xs text-muted">{workspace.data.book.status_detail}</p>
            ) : null}
          </>
        ) : (
          <p className="text-sm text-muted">{t("common.none")}</p>
        )}

        <Button variant="secondary" size="sm" onClick={() => reprocess.mutate()} disabled={reprocess.isPending}>
          {reprocess.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
          {t("book.reprocess")}
        </Button>
        {reprocess.isError ? <p className="text-xs text-danger">{errorMessage(reprocess.error)}</p> : null}
      </CardBody>
    </Card>
  );
}

function ReviewPanel({ bookId, pageNumber, onChanged }: { bookId: string; pageNumber: number; onChanged: () => void }) {
  const { t } = useT();
  const queryClient = useQueryClient();
  const page = useQuery({
    queryKey: ["book", bookId, "page", pageNumber],
    queryFn: () => api.books.page(bookId, pageNumber),
    retry: 0,
  });
  const [text, setText] = useState("");

  useEffect(() => {
    if (page.data) {
      setText(page.data.blocks.map((block) => block.text).join("\n\n"));
    }
  }, [page.data?.id, page.data]);

  const save = useMutation({
    mutationFn: (payload: { text?: string; resolve_review?: boolean; review_note?: string }) =>
      api.books.correctPage(bookId, pageNumber, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["book", bookId] });
      void queryClient.invalidateQueries({ queryKey: ["books"] });
      onChanged();
    },
  });

  if (page.isLoading) return <Skeleton className="h-64" />;
  if (page.isError) return <p className="text-sm text-danger">{errorMessage(page.error)}</p>;
  if (!page.data) return null;

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-2">
        <CardTitle>
          {t("common.page")} {pageNumber}
        </CardTitle>
        <Badge tone={page.data.needs_review ? "warn" : "ok"}>
          {page.data.needs_review ? t("library.status.needs_review") : t("library.status.ready")}
        </Badge>
      </CardHeader>
      <CardBody className="space-y-4">
        {page.data.review_reason ? (
          <p className="rounded-md border border-warn/20 bg-warn-soft px-3 py-2 text-xs text-warn">
            <strong className="me-1">{t("book.reviewReason")}:</strong>
            {page.data.review_reason}
          </p>
        ) : null}

        {page.data.ocr_candidate ? (
          <div className="space-y-2 rounded-md border border-line bg-elevated px-3 py-2">
            <p className="text-xs font-medium text-ink">
              {t("book.ocrCandidate")}
            </p>
            {page.data.ocr_candidate_reason ? (
              <p className="text-[11px] text-muted">
                <strong className="me-1">{t("book.ocrReason")}:</strong>
                {page.data.ocr_candidate_reason}
              </p>
            ) : null}
            {page.data.ocr_text ? (
              <div>
                <Label>{t("book.ocrText")}</Label>
                <pre
                  className="mt-1 max-h-40 overflow-auto whitespace-pre-wrap rounded-md border border-line bg-surface px-2 py-1 font-mono text-[11px] text-muted"
                  dir="auto"
                >
                  {page.data.ocr_text}
                </pre>
              </div>
            ) : (
              <p className="text-[11px] text-warn">{t("book.ocrUnavailable")}</p>
            )}
          </div>
        ) : null}

        {page.data.raw_text_original && page.data.raw_text_original !== page.data.raw_text ? (
          <details className="rounded-md border border-line bg-elevated px-3 py-2">
            <summary className="cursor-pointer text-xs font-medium text-ink">
              {t("book.originalText")}
            </summary>
            <pre
              className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap font-mono text-[11px] text-muted"
              dir="auto"
            >
              {page.data.raw_text_original}
            </pre>
          </details>
        ) : null}

        <div className="grid gap-4 md:grid-cols-2">
          <div className="overflow-hidden rounded-md border border-line bg-elevated">
            <img
              src={api.books.pageImageUrl(bookId, pageNumber, 120)}
              alt={t("common.page") + " " + pageNumber}
              className="w-full object-contain"
            />
          </div>
          <div>
            <Label htmlFor="correction">{t("book.manualText")}</Label>
            <Textarea
              id="correction"
              value={text}
              onChange={(event) => setText(event.target.value)}
              className="min-h-64 font-mono text-xs"
              dir="auto"
            />
            <p className="mt-1 text-[11px] text-muted">{t("book.manualTextHint")}</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button onClick={() => save.mutate({ text })} disabled={save.isPending}>
            {save.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileText className="h-4 w-4" />}
            {t("book.saveText")}
          </Button>
          <Button
            variant="secondary"
            onClick={() => save.mutate({ resolve_review: true, review_note: "Reviewed by professor" })}
            disabled={save.isPending || !page.data.needs_review}
          >
            <CheckCircle2 className="h-4 w-4" />
            {t("book.markReviewed")}
          </Button>
        </div>
        {save.isError ? <p className="text-xs text-danger">{errorMessage(save.error)}</p> : null}
      </CardBody>
    </Card>
  );
}

function ReaderTab({ bookId, pageCount, initialPage }: { bookId: string; pageCount: number; initialPage: number }) {
  const { t, locale } = useT();
  const [pageNumber, setPageNumber] = useState(Math.min(Math.max(1, initialPage), Math.max(1, pageCount)));
  const [zoom, setZoom] = useState(100);
  const [jump, setJump] = useState("");
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebounced(search.trim(), 350);

  const page = useQuery({
    queryKey: ["book", bookId, "page", pageNumber],
    queryFn: () => api.books.page(bookId, pageNumber),
    retry: 0,
  });

  const hits = useQuery({
    queryKey: ["book", bookId, "search", debouncedSearch],
    queryFn: () => api.books.search(bookId, debouncedSearch),
    enabled: debouncedSearch.length >= 2,
  });

  const go = (next: number) => {
    setPageNumber(Math.min(Math.max(1, next), Math.max(1, pageCount)));
  };

  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
      <div className="space-y-6">
        <Card>
          <CardHeader className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle>
              {t("reader.page", { page: pageNumber, total: pageCount })}
              {page.data?.needs_review ? (
                <Badge tone="warn" className="ms-2">
                  {t("reader.warning")}
                </Badge>
              ) : null}
            </CardTitle>
            <div className="flex items-center gap-1.5">
              <Button variant="ghost" size="icon" aria-label={t("common.previous")} onClick={() => go(pageNumber - 1)} disabled={pageNumber <= 1}>
                <ChevronLeft className="h-4 w-4 rtl:rotate-180" />
              </Button>
              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  const value = Number.parseInt(jump, 10);
                  if (Number.isFinite(value)) go(value);
                  setJump("");
                }}
                className="flex items-center gap-1.5"
              >
                <Input
                  value={jump}
                  onChange={(event) => setJump(event.target.value)}
                  className="h-8 w-16 text-center"
                  placeholder={String(pageNumber)}
                  aria-label={t("book.jumpToPage")}
                  inputMode="numeric"
                />
              </form>
              <Button variant="ghost" size="icon" aria-label={t("common.next")} onClick={() => go(pageNumber + 1)} disabled={pageNumber >= pageCount}>
                <ChevronRight className="h-4 w-4 rtl:rotate-180" />
              </Button>
              <span className="mx-1 h-5 w-px bg-line" />
              <Button variant="ghost" size="icon" aria-label={t("book.zoom")} onClick={() => setZoom((value) => Math.max(60, value - 20))}>
                <ZoomOut className="h-4 w-4" />
              </Button>
              <span className="w-10 text-center text-[11px] text-muted">{zoom}%</span>
              <Button variant="ghost" size="icon" aria-label={t("book.zoom")} onClick={() => setZoom((value) => Math.min(240, value + 20))}>
                <ZoomIn className="h-4 w-4" />
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setZoom(100)}>
                {t("reader.fitWidth")}
              </Button>
            </div>
          </CardHeader>
          <CardBody className="bg-elevated/50">
            <div className="mx-auto max-w-full overflow-auto scroll-thin">
              <img
                src={api.books.pageImageUrl(bookId, pageNumber, zoom > 120 ? 200 : 120)}
                alt={t("common.page") + " " + pageNumber}
                style={{ width: `${zoom}%` }}
                className="mx-auto min-w-[280px] rounded-sm border border-line bg-white shadow-soft transition-[width] duration-200"
              />
            </div>
            <p className="mt-3 text-center text-[11px] text-muted">{t("reader.sourceOfTruth")}</p>
          </CardBody>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>{t("book.blocks")}</CardTitle>
          </CardHeader>
          <CardBody>
            {page.isLoading ? (
              <Skeleton className="h-40" />
            ) : page.isError ? (
              <p className="text-sm text-danger">{errorMessage(page.error)}</p>
            ) : page.data && page.data.blocks.length ? (
              <div className="space-y-2">
                {page.data.blocks.map((block) => (
                  <button
                    key={block.id}
                    onClick={() => go(block.page_number)}
                    className={cn(
                      "block w-full rounded-md border px-3 py-2 text-start text-sm transition-colors",
                      block.needs_review
                        ? "border-warn/30 bg-warn-soft/60 text-ink"
                        : "border-line bg-surface text-ink hover:bg-elevated",
                    )}
                  >
                    <div className="mb-1 flex items-center gap-2 text-[10px] uppercase tracking-wider text-muted">
                      <span>{block.block_type}</span>
                      <span>· {Math.round(block.confidence * 100)}%</span>
                      {block.needs_review ? <Badge tone="warn">{t("book.lowConfidence")}</Badge> : null}
                    </div>
                    <p className={block.language === "ar" ? "prose-ar" : ""} dir={block.language === "ar" ? "rtl" : "ltr"}>
                      {block.text}
                    </p>
                  </button>
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted">{t("book.noText")}</p>
            )}
          </CardBody>
        </Card>
      </div>

      <div className="space-y-4">
        <Card>
          <CardHeader>
            <CardTitle>{t("reader.searchInBook")}</CardTitle>
          </CardHeader>
          <CardBody>
            <div className="relative">
              <Search className="pointer-events-none absolute start-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
              <Input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder={t("reader.searchHint")}
                className="ps-9"
              />
            </div>
            {debouncedSearch.length >= 2 ? (
              <div className="mt-3">
                {hits.isLoading ? (
                  <Spinner className="text-muted" />
                ) : hits.data ? (
                  <>
                    <p className="mb-2 text-[11px] text-muted">{t("reader.hits", { count: formatNumber(hits.data.total, locale) })}</p>
                    <ul className="space-y-1.5">
                      {hits.data.hits.map((hit) => (
                        <li key={hit.block_id}>
                          <button
                            onClick={() => go(hit.page_number)}
                            className="w-full rounded-md border border-line bg-elevated px-2.5 py-2 text-start hover:border-accent/40"
                          >
                            <span className="text-[10px] font-medium text-accent">
                              {t("common.page")} {hit.page_number}
                            </span>
                            <p className="mt-0.5 line-clamp-2 text-xs text-ink">{hit.snippet}</p>
                          </button>
                        </li>
                      ))}
                      {hits.data.hits.length === 0 ? <li className="text-xs text-muted">{t("common.none")}</li> : null}
                    </ul>
                  </>
                ) : null}
              </div>
            ) : (
              <p className="mt-2 text-xs text-muted">{t("reader.searchHint")}</p>
            )}
          </CardBody>
        </Card>

        <Card>
          <CardBody className="space-y-2 text-xs text-muted">
            <p className="flex items-center gap-1.5">
              <FileText className="h-3.5 w-3.5" />
              {page.data?.extraction_method ?? "—"}
            </p>
            <p>
              {t("book.lowConfidence")}: {page.data ? `${Math.round(page.data.confidence * 100)}%` : "—"}
            </p>
            <p>{t("reader.clickBlock")}</p>
          </CardBody>
        </Card>
      </div>
    </div>
  );
}

export function BookWorkspacePage() {
  const { bookId = "" } = useParams();
  const { t, locale } = useT();
  const queryClient = useQueryClient();
  const [params] = useSearchParams();
  const config = useConfig();
  const initialTab = (params.get("tab") as Tab | null) ?? "overview";
  const [tab, setTab] = useState<Tab>(["overview", "reader", "review", "present"].includes(initialTab) ? initialTab : "overview");
  const [reviewPage, setReviewPage] = useState<number | null>(null);
  const [selectedLessons, setSelectedLessons] = useState<string[]>([]);
  const photoInput = useRef<HTMLInputElement>(null);

  const workspace = useQuery({
    queryKey: ["book", bookId, "workspace"],
    queryFn: () => api.books.workspace(bookId),
    refetchInterval: (query) => {
      const book = query.state.data?.book;
      return book && ["pending", "queued", "processing"].includes(book.status) ? 2500 : false;
    },
  });

  const detail = useQuery({ queryKey: ["book", bookId, "detail"], queryFn: () => api.books.get(bookId) });

  const addPages = useMutation({
    mutationFn: (files: File[]) => {
      const form = new FormData();
      for (const file of files) form.append("files", file);
      return api.books.addPages(bookId, form);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["book", bookId] });
      void queryClient.invalidateQueries({ queryKey: ["books"] });
    },
  });

  const book = workspace.data?.book;
  const pageCount = book?.page_count ?? 0;
  const initialPage = Number.parseInt(params.get("page") ?? "1", 10) || 1;
  const reviewPages = useMemo(() => workspace.data?.needs_review_pages ?? [], [workspace.data?.needs_review_pages]);
  const lessons = useMemo(
    () => (workspace.data?.chapters ?? []).flatMap((chapter) => chapter.lessons.map((lesson) => ({ ...lesson, chapterTitle: chapter.title }))),
    [workspace.data?.chapters],
  );

  useEffect(() => {
    if (reviewPage === null && reviewPages.length) setReviewPage(reviewPages[0]);
  }, [reviewPage, reviewPages]);

  if (workspace.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-24" />
        <Skeleton className="h-64" />
      </div>
    );
  }

  if (workspace.isError || !book) {
    return (
      <Card>
        <CardBody className="space-y-3 py-8 text-center">
          <p className="text-sm text-danger">{errorMessage(workspace.error)}</p>
          <Link to="/library" className="inline-flex h-9 items-center rounded-md bg-accent px-4 text-sm text-accent-ink">
            {t("nav.library")}
          </Link>
        </CardBody>
      </Card>
    );
  }

  const toggleLesson = (id: string) => {
    setSelectedLessons((current) => (current.includes(id) ? current.filter((item) => item !== id) : [...current, id]));
  };

  return (
    <div>
      <PageHeader
        title={book.title}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <Badge tone={statusTone(book.status)}>{t(`library.status.${book.status}` as TranslationKey)}</Badge>
            {book.author ? <span>{book.author}</span> : null}
            {book.subject ? <span>· {book.subject}</span> : null}
            <span>· {t("library.pageCount", { count: formatNumber(book.page_count, locale) })}</span>
          </span>
        }
        actions={
          <>
            {book.source_kind === "pdf" ? (
              <a
                href={api.books.fileUrl(bookId)}
                target="_blank"
                rel="noreferrer"
                className="inline-flex h-10 items-center gap-2 rounded-md border border-line bg-surface px-4 text-sm font-medium text-ink hover:bg-elevated"
              >
                <ExternalLink className="h-4 w-4" />
                {t("book.openOriginal")}
              </a>
            ) : null}
            <Button variant="secondary" onClick={() => photoInput.current?.click()} disabled={addPages.isPending}>
              {addPages.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Images className="h-4 w-4" />}
              {t("book.addPhotos")}
            </Button>
            <input
              ref={photoInput}
              type="file"
              accept="image/*"
              multiple
              className="sr-only"
              onChange={(event) => {
                const files = Array.from(event.target.files ?? []);
                if (files.length) addPages.mutate(files);
                event.target.value = "";
              }}
            />
          </>
        }
      />

      {book.status === "needs_review" || reviewPages.length ? (
        <div className="mb-4 flex flex-wrap items-center gap-2 rounded-md border border-warn/20 bg-warn-soft px-3 py-2 text-xs text-warn">
          <AlertTriangle className="h-4 w-4" />
          <span>{t("library.reviewBanner")}</span>
          <button className="font-medium underline" onClick={() => setTab("review")}>
            {t("book.reviewTitle")} ({reviewPages.length})
          </button>
        </div>
      ) : null}

      <Tabs
        tabs={[
          { value: "overview", label: t("book.tabs.overview") },
          { value: "reader", label: t("book.tabs.reader"), count: book.page_count },
          { value: "review", label: t("book.tabs.review"), count: reviewPages.length },
          { value: "present", label: t("book.tabs.present") },
        ]}
        value={tab}
        onChange={(value) => setTab(value as Tab)}
        className="mb-5"
      />

      {tab === "overview" ? (
        <div className="grid gap-4 lg:grid-cols-[1.6fr_1fr]">
          <div className="space-y-4">
            <Card>
              <CardHeader>
                <CardTitle>{t("book.outline")}</CardTitle>
              </CardHeader>
              <CardBody>
                {workspace.data?.chapters.length ? (
                  <ol className="space-y-4">
                    {workspace.data.chapters.map((chapter) => (
                      <li key={chapter.id}>
                        <div className="flex items-center justify-between gap-2">
                          <p className="font-display text-sm font-semibold text-ink">{chapter.title}</p>
                          <span className="text-[11px] text-muted">
                            {t("common.pages")} {chapter.start_page}–{chapter.end_page}
                          </span>
                        </div>
                        <ul className="mt-2 space-y-1.5 border-s border-line ps-3">
                          {chapter.lessons.map((lesson) => (
                            <li key={lesson.id} className="flex items-center justify-between gap-2 text-xs">
                              <span className="text-ink">{lesson.title}</span>
                              <span className="shrink-0 text-muted">
                                {lesson.start_page}–{lesson.end_page}
                              </span>
                            </li>
                          ))}
                        </ul>
                      </li>
                    ))}
                  </ol>
                ) : (
                  <p className="text-sm text-muted">{t("book.noOutline")}</p>
                )}
              </CardBody>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>{t("book.detail")}</CardTitle>
              </CardHeader>
              <CardBody className="grid gap-3 text-xs sm:grid-cols-2">
                <div>
                  <p className="text-muted">{t("book.originalFile")}</p>
                  <p className="mt-0.5 break-all text-ink" dir="ltr">
                    {book.original_filename}
                  </p>
                </div>
                <div>
                  <p className="text-muted">{t("common.created")}</p>
                  <p className="mt-0.5 text-ink">{formatDate(book.created_at, locale)}</p>
                </div>
                <div>
                  <p className="text-muted">{t("common.updated")}</p>
                  <p className="mt-0.5 text-ink">{formatDate(book.updated_at, locale)}</p>
                </div>
                <div>
                  <p className="text-muted">Pipeline</p>
                  <p className="mt-0.5 text-ink" dir="ltr">
                    {detail.data?.pipeline_version || "—"}
                  </p>
                </div>
                <div className="sm:col-span-2">
                  <p className="text-muted">{t("book.checksum")}</p>
                  <p className="mt-0.5 break-all font-mono text-[10px] text-ink" dir="ltr">
                    {detail.data?.sha256 || "—"}
                  </p>
                </div>
                {detail.isError ? <p className="text-danger">{errorMessage(detail.error)}</p> : null}
              </CardBody>
            </Card>
          </div>

          <div className="space-y-4">
            <JobCard bookId={bookId} onRefresh={() => void queryClient.invalidateQueries({ queryKey: ["book", bookId] })} />
            <Card>
              <CardHeader>
                <CardTitle>{t("book.tabs.reader")}</CardTitle>
              </CardHeader>
              <CardBody className="space-y-2">
                <Button className="w-full" onClick={() => setTab("reader")}>
                  <BookOpen className="h-4 w-4" />
                  {t("library.read")}
                </Button>
                <Link
                  to={`/presentations/new/${bookId}`}
                  className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-md border border-line bg-surface text-sm font-medium text-ink hover:bg-elevated"
                >
                  <Presentation className="h-4 w-4" />
                  {t("book.tabs.present")}
                </Link>
              </CardBody>
            </Card>
          </div>
        </div>
      ) : null}

      {tab === "reader" ? <ReaderTab bookId={bookId} pageCount={pageCount} initialPage={initialPage} /> : null}

      {tab === "review" ? (
        reviewPages.length ? (
          <div className="grid gap-4 lg:grid-cols-[220px_1fr]">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">{t("book.reviewTitle")}</CardTitle>
              </CardHeader>
              <CardBody className="space-y-1 p-2">
                {reviewPages.map((page) => (
                  <button
                    key={page}
                    onClick={() => setReviewPage(page)}
                    className={cn(
                      "flex w-full items-center justify-between rounded-md px-2.5 py-2 text-sm",
                      reviewPage === page ? "bg-accent-soft font-medium text-accent" : "text-ink hover:bg-elevated",
                    )}
                  >
                    <span>{t("common.page")} {page}</span>
                    <ChevronRight className="h-3.5 w-3.5 rtl:rotate-180" />
                  </button>
                ))}
              </CardBody>
            </Card>
            <div>{reviewPage ? <ReviewPanel bookId={bookId} pageNumber={reviewPage} onChanged={() => setReviewPage(null)} /> : null}</div>
          </div>
        ) : (
          <EmptyState icon={<CheckCircle2 className="h-8 w-8" />} title={t("book.reviewEmpty")} />
        )
      ) : null}

      {tab === "present" ? (
        <div className="grid gap-4 lg:grid-cols-[1.6fr_1fr]">
          <Card>
            <CardHeader>
              <CardTitle>{t("deck.lessons")}</CardTitle>
            </CardHeader>
            <CardBody>
              {lessons.length ? (
                <div className="space-y-4">
                  {workspace.data?.chapters.map((chapter) => (
                    <div key={chapter.id}>
                      <p className="mb-2 font-display text-sm font-semibold text-ink">{chapter.title}</p>
                      <ul className="space-y-1.5">
                        {chapter.lessons.map((lesson) => (
                          <li key={lesson.id}>
                            <label className="flex cursor-pointer items-start gap-2.5 rounded-md border border-line px-3 py-2 hover:bg-elevated">
                              <input
                                type="checkbox"
                                className="mt-0.5 h-4 w-4 accent-[var(--accent)]"
                                checked={selectedLessons.includes(lesson.id)}
                                onChange={() => toggleLesson(lesson.id)}
                              />
                              <span className="min-w-0 flex-1">
                                <span className="block text-sm text-ink">{lesson.title}</span>
                                <span className="text-[11px] text-muted">
                                  {t("common.pages")} {lesson.start_page}–{lesson.end_page}
                                </span>
                              </span>
                            </label>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-sm text-muted">{t("book.noOutline")}</p>
              )}
            </CardBody>
          </Card>

          <div>
            <Card className="lg:sticky lg:top-6">
              <CardHeader>
                <CardTitle>{t("deck.title")}</CardTitle>
              </CardHeader>
              <CardBody className="space-y-3">
                <div className="flex items-center justify-between text-sm">
                  <span className="text-muted">{t("deck.lessons")}</span>
                  <span className="font-medium text-ink">{selectedLessons.length}</span>
                </div>
                <div className="flex gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    className="flex-1"
                    onClick={() => setSelectedLessons(lessons.map((lesson) => lesson.id))}
                  >
                    {t("book.selectAll")}
                  </Button>
                  <Button variant="ghost" size="sm" className="flex-1" onClick={() => setSelectedLessons([])}>
                    {t("common.none")}
                  </Button>
                </div>
                {selectedLessons.length === 0 ? (
                  <p className="text-xs text-warn">{t("deck.selectFirst")}</p>
                ) : null}
                <Link
                  to={`/presentations/new/${bookId}?lessons=${selectedLessons.join(",")}`}
                  aria-disabled={selectedLessons.length === 0}
                  onClick={(event) => {
                    if (selectedLessons.length === 0) event.preventDefault();
                  }}
                  className={cn(
                    "inline-flex h-10 w-full items-center justify-center gap-2 rounded-md bg-accent text-sm font-medium text-accent-ink",
                    selectedLessons.length === 0 && "pointer-events-none opacity-50",
                  )}
                >
                  <Sparkles className="h-4 w-4" />
                  {t("deck.generate")}
                </Link>
                <p className="text-[11px] leading-relaxed text-muted">{t("deck.modeNote")}</p>
                {config.data && !config.data.ai_available ? (
                  <p className="text-[11px] text-muted">{t("settings.aiNone")}</p>
                ) : null}
              </CardBody>
            </Card>
          </div>
        </div>
      ) : null}
    </div>
  );
}

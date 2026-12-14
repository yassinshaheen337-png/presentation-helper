import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  ArchiveRestore,
  BookOpen,
  Grid2x2,
  Loader2,
  Plus,
  Search,
  Trash2,
  Upload,
} from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Badge, Progress, Skeleton } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, EmptyState, PageHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/field";
import { Dialog } from "@/components/ui/overlay";
import { formatDate, formatNumber, statusTone } from "@/lib/format";
import { api } from "@/services/api";
import { errorMessage } from "@/hooks/useAuth";
import { useT } from "@/stores/preferences";
import type { Book } from "@/types";
import type { TranslationKey } from "@/locales/en";

function BookCover({ book }: { book: Book }) {
  const { t } = useT();
  const [failed, setFailed] = useState(false);
  if (!book.has_cover || failed) {
    return (
      <div className="flex h-24 w-18 shrink-0 items-center justify-center rounded-md border border-line bg-accent-soft text-accent">
        <BookOpen className="h-6 w-6" />
      </div>
    );
  }
  return (
    <img
      src={api.books.coverUrl(book.id, book.updated_at)}
      alt={t("library.noCover")}
      onError={() => setFailed(true)}
      className="h-24 w-18 shrink-0 rounded-md border border-line object-cover"
    />
  );
}

export function LibraryPage() {
  const { t, locale } = useT();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const [pendingDelete, setPendingDelete] = useState<Book | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const books = useQuery({
    queryKey: ["books", "library", search, showArchived],
    queryFn: () => api.books.list({ q: search.trim() || undefined, include_archived: showArchived, limit: 100 }),
    refetchInterval: (query) =>
      query.state.data?.items.some((book) => ["pending", "queued", "processing"].includes(book.status))
        ? 3000
        : false,
  });

  const activeProcessing = books.data?.items.some((book) =>
    ["pending", "queued", "processing"].includes(book.status),
  );

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["books"] });
  };

  const archive = useMutation({
    mutationFn: (book: Book) => (book.archived_at ? api.books.unarchive(book.id) : api.books.archive(book.id)),
    onSuccess: refresh,
    onError: (error) => setActionError(errorMessage(error)),
  });

  const remove = useMutation({
    mutationFn: (book: Book) => api.books.remove(book.id),
    onSuccess: () => {
      setPendingDelete(null);
      refresh();
    },
    onError: (error) => setActionError(errorMessage(error)),
  });

  const items = books.data?.items ?? [];

  return (
    <div>
      <PageHeader
        title={t("library.title")}
        description={t("library.subtitle")}
        actions={
          <>
            <Button variant="secondary" onClick={() => navigate("/library/upload")}>
              <Upload className="h-4 w-4" />
              {t("library.upload")}
            </Button>
            <Link
              to="/library/upload?mode=photos"
              className="inline-flex h-10 items-center justify-center gap-2 rounded-md bg-accent px-4 text-sm font-medium text-accent-ink shadow-soft hover:opacity-90"
            >
              <Plus className="h-4 w-4" />
              {t("library.uploadPhotos")}
            </Link>
          </>
        }
      />

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div className="relative min-w-0 flex-1 sm:max-w-sm">
          <Search className="pointer-events-none absolute start-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
          <Input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder={t("library.search")}
            className="ps-9"
            aria-label={t("library.search")}
          />
        </div>
        <Button
          variant={showArchived ? "subtle" : "secondary"}
          onClick={() => setShowArchived((value) => !value)}
        >
          <Archive className="h-4 w-4" />
          {t("library.showArchived")}
        </Button>
        {activeProcessing ? (
          <span className="inline-flex items-center gap-1.5 text-xs text-muted">
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
            {t("library.processingTitle")}
          </span>
        ) : null}
      </div>

      {actionError ? (
        <p className="mb-4 rounded-md border border-danger/20 bg-danger-soft px-3 py-2 text-xs text-danger">{actionError}</p>
      ) : null}

      {books.isLoading ? (
        <div className="space-y-3">
          <Skeleton className="h-32" />
          <Skeleton className="h-32" />
          <Skeleton className="h-32" />
        </div>
      ) : books.isError ? (
        <Card>
          <CardBody className="text-sm text-danger">{errorMessage(books.error)}</CardBody>
        </Card>
      ) : items.length === 0 ? (
        <EmptyState
          icon={<Grid2x2 className="h-8 w-8" />}
          title={search ? t("common.none") : t("library.empty")}
          body={search ? t("library.search") : t("library.emptyBody")}
          action={
            <Link
              to="/library/upload"
              className="inline-flex h-10 items-center justify-center gap-2 rounded-md bg-accent px-4 text-sm font-medium text-accent-ink"
            >
              <Upload className="h-4 w-4" />
              {t("library.upload")}
            </Link>
          }
        />
      ) : (
        <div className="space-y-3">
          {items.map((book) => (
            <Card key={book.id} className="overflow-hidden">
              <CardBody className="flex flex-wrap items-start gap-4 sm:flex-nowrap">
                <Link to={`/books/${book.id}`} className="shrink-0">
                  <BookCover book={book} />
                </Link>

                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link to={`/books/${book.id}`} className="font-display text-base text-ink hover:text-accent">
                      {book.title}
                    </Link>
                    <Badge tone={statusTone(book.status)}>
                      {t(`library.status.${book.status}` as TranslationKey)}
                    </Badge>
                    {book.archived_at ? <Badge tone="neutral">{t("library.archived")}</Badge> : null}
                    {book.source_kind === "photos" ? <Badge tone="accent">{t("library.photos")}</Badge> : null}
                  </div>

                  <p className="mt-1 text-sm text-muted">
                    {book.author || "—"}
                    {book.edition ? ` · ${book.edition}` : ""}
                    {book.subject ? ` · ${book.subject}` : ""}
                  </p>

                  <p className="mt-1 text-xs text-muted">
                    {t("library.pageCount", { count: formatNumber(book.page_count, locale) })} ·{" "}
                    {formatDate(book.updated_at, locale)}
                  </p>

                  {book.status === "processing" || book.status === "queued" ? (
                    <div className="mt-2 max-w-xs">
                      <Progress value={book.status === "queued" ? 5 : 45} label={book.status_detail || book.status} />
                    </div>
                  ) : book.status_detail ? (
                    <p className="mt-1 text-xs text-warn">{book.status_detail}</p>
                  ) : null}
                </div>

                <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                  <Link
                    to={`/books/${book.id}`}
                    className="inline-flex h-8 items-center justify-center gap-1.5 rounded-md border border-line bg-surface px-3 text-xs font-medium text-ink hover:bg-elevated"
                  >
                    <BookOpen className="h-3.5 w-3.5" />
                    {t("library.openWorkspace")}
                  </Link>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={book.archived_at ? t("library.unarchive") : t("library.archive")}
                    title={book.archived_at ? t("library.unarchive") : t("library.archive")}
                    onClick={() => archive.mutate(book)}
                    disabled={archive.isPending}
                  >
                    {book.archived_at ? <ArchiveRestore className="h-4 w-4" /> : <Archive className="h-4 w-4" />}
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={t("common.delete")}
                    title={t("common.delete")}
                    onClick={() => setPendingDelete(book)}
                  >
                    <Trash2 className="h-4 w-4 text-danger" />
                  </Button>
                </div>
              </CardBody>
            </Card>
          ))}
        </div>
      )}

      <Dialog
        open={pendingDelete !== null}
        onClose={() => setPendingDelete(null)}
        title={t("common.delete")}
        description={t("library.deleteConfirm")}
        footer={
          <>
            <Button variant="secondary" onClick={() => setPendingDelete(null)}>
              {t("common.cancel")}
            </Button>
            <Button
              variant="danger"
              onClick={() => pendingDelete && remove.mutate(pendingDelete)}
              disabled={remove.isPending}
            >
              {remove.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4" />}
              {t("common.delete")}
            </Button>
          </>
        }
      >
        <p className="text-sm text-ink">{pendingDelete?.title}</p>
      </Dialog>
    </div>
  );
}

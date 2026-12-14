import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BadgeCheck,
  Download,
  FileCheck2,
  Loader2,
  Plus,
  Presentation as PresentationIcon,
  Trash2,
} from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Badge, Skeleton } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, EmptyState, PageHeader } from "@/components/ui/card";
import { Dialog } from "@/components/ui/overlay";
import { errorMessage } from "@/hooks/useAuth";
import { formatDate } from "@/lib/format";
import { api } from "@/services/api";
import { useT } from "@/stores/preferences";
import type { Presentation } from "@/types";
import type { TranslationKey } from "@/locales/en";

export function PresentationsPage() {
  const { t, locale } = useT();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [pendingDelete, setPendingDelete] = useState<Presentation | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const presentations = useQuery({ queryKey: ["presentations"], queryFn: api.presentations.list });

  const remove = useMutation({
    mutationFn: (presentation: Presentation) => api.presentations.remove(presentation.id),
    onSuccess: () => {
      setPendingDelete(null);
      void queryClient.invalidateQueries({ queryKey: ["presentations"] });
    },
    onError: (error) => setActionError(errorMessage(error)),
  });

  const items = presentations.data ?? [];

  return (
    <div>
      <PageHeader
        title={t("pres.title")}
        description={t("pres.subtitle")}
        actions={
          <Button onClick={() => navigate("/presentations/new")}>
            <Plus className="h-4 w-4" />
            {t("deck.title")}
          </Button>
        }
      />

      {actionError ? (
        <p className="mb-4 rounded-md border border-danger/20 bg-danger-soft px-3 py-2 text-xs text-danger">{actionError}</p>
      ) : null}

      {presentations.isLoading ? (
        <div className="grid gap-3 md:grid-cols-2">
          <Skeleton className="h-40" />
          <Skeleton className="h-40" />
        </div>
      ) : presentations.isError ? (
        <Card>
          <CardBody className="text-sm text-danger">{errorMessage(presentations.error)}</CardBody>
        </Card>
      ) : items.length === 0 ? (
        <EmptyState
          icon={<PresentationIcon className="h-8 w-8" />}
          title={t("pres.empty")}
          body={t("pres.emptyBody")}
          action={
            <Button onClick={() => navigate("/presentations/new")}>
              <Plus className="h-4 w-4" />
              {t("deck.title")}
            </Button>
          }
        />
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {items.map((deck) => {
            const summary = deck.verification_summary;
            const allowed = summary?.export_allowed ?? false;
            return (
              <Card key={deck.id} className="flex flex-col">
                <CardBody className="flex flex-1 flex-col">
                  <div className="flex items-start gap-3">
                    <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-md bg-accent-soft text-accent">
                      <PresentationIcon className="h-5 w-5" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <Link to={`/presentations/${deck.id}`} className="font-display text-base text-ink hover:text-accent">
                        {deck.title}
                      </Link>
                      {deck.subtitle ? <p className="mt-0.5 line-clamp-1 text-xs text-muted">{deck.subtitle}</p> : null}
                      <p className="mt-1 text-[11px] text-muted">
                        {t("pres.slides", { count: deck.slide_count })} · {formatDate(deck.updated_at, locale)}
                      </p>
                    </div>
                    <Badge tone={allowed ? "ok" : "warn"}>
                      {allowed ? t("pres.status.verified") : t("pres.status.needs_review")}
                    </Badge>
                  </div>

                  {summary ? (
                    <div className="mt-3 flex flex-wrap gap-1.5 text-[11px] text-muted">
                      <span className="inline-flex items-center gap-1 rounded-full bg-ok-soft px-2 py-0.5 text-ok">
                        <BadgeCheck className="h-3 w-3" />
                        {summary.verified}/{summary.total}
                      </span>
                      {summary.blocking ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-warn-soft px-2 py-0.5 text-warn">
                          {t("verify.exportBlocked", { count: summary.blocking })}
                        </span>
                      ) : null}
                      <span>{t(`deck.level.${deck.academic_level}` as TranslationKey)}</span>
                    </div>
                  ) : null}

                  <div className="mt-auto flex flex-wrap items-center gap-1.5 pt-4">
                    <Button size="sm" onClick={() => navigate(`/presentations/${deck.id}`)}>
                      {t("pres.open")}
                    </Button>
                    <Button size="sm" variant="secondary" onClick={() => navigate(`/presentations/${deck.id}/verify`)}>
                      <FileCheck2 className="h-3.5 w-3.5" />
                      {t("pres.verify")}
                    </Button>
                    {allowed ? (
                      <a
                        href={api.presentations.exportUrl(deck.id)}
                        download
                        className="inline-flex h-8 items-center gap-1.5 rounded-md border border-line bg-surface px-3 text-xs font-medium text-ink hover:bg-elevated"
                      >
                        <Download className="h-3.5 w-3.5" />
                        {t("pres.export")}
                      </a>
                    ) : (
                      <span
                        className="inline-flex h-8 cursor-not-allowed items-center gap-1.5 rounded-md border border-line bg-elevated px-3 text-xs text-muted"
                        title={t("pres.exportBlocked")}
                      >
                        <Download className="h-3.5 w-3.5" />
                        {t("pres.export")}
                      </span>
                    )}
                    <Button
                      size="sm"
                      variant="ghost"
                      className="ms-auto"
                      aria-label={t("common.delete")}
                      onClick={() => setPendingDelete(deck)}
                    >
                      <Trash2 className="h-3.5 w-3.5 text-danger" />
                    </Button>
                  </div>

                  {!allowed && summary?.blocking ? (
                    <p className="mt-2 text-[11px] text-warn">{t("pres.exportBlocked")}</p>
                  ) : null}
                </CardBody>
              </Card>
            );
          })}
        </div>
      )}

      <Dialog
        open={pendingDelete !== null}
        onClose={() => setPendingDelete(null)}
        title={t("common.delete")}
        description={pendingDelete?.title}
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
        <p className="text-sm text-muted">{pendingDelete?.subtitle}</p>
      </Dialog>
    </div>
  );
}

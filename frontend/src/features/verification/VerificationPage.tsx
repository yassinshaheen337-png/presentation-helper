import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  BadgeCheck,
  Download,
  ExternalLink,
  FileWarning,
  Loader2,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Badge, Skeleton } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, CardTitle, PageHeader } from "@/components/ui/card";
import { FieldError, Label, Select, Textarea } from "@/components/ui/field";
import { Dialog } from "@/components/ui/overlay";
import { errorMessage } from "@/hooks/useAuth";
import { cn } from "@/lib/cn";
import { formatDate, formatNumber } from "@/lib/format";
import { api } from "@/services/api";
import { useT } from "@/stores/preferences";
import type { Claim, ClaimStatus } from "@/types";
import type { TranslationKey as Key } from "@/locales/en";

const BLOCKING: ClaimStatus[] = ["unsupported", "conflicting", "needs_human_review"];

function claimTone(status: ClaimStatus): "ok" | "warn" | "danger" | "neutral" | "accent" {
  switch (status) {
    case "verified":
      return "ok";
    case "partially_supported":
      return "accent";
    case "conflicting":
    case "unsupported":
      return "danger";
    case "needs_human_review":
      return "warn";
    default:
      return "neutral";
  }
}

const ORIGIN_LABEL: Record<string, string> = {
  source_extract: "source",
  ai_rewrite: "ai_rewrite",
  manual_edit: "manual",
  external: "external",
};

export function VerificationPage() {
  const { presentationId = "" } = useParams();
  const { t, locale } = useT();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const report = useQuery({
    queryKey: ["presentation", presentationId, "verification"],
    queryFn: () => api.presentations.verification(presentationId),
  });
  const detail = useQuery({
    queryKey: ["presentation", presentationId],
    queryFn: () => api.presentations.get(presentationId),
  });

  const [filter, setFilter] = useState<"all" | "blocking">("all");
  const [activeClaim, setActiveClaim] = useState<Claim | null>(null);
  const [resolution, setResolution] = useState<"accepted_as_external" | "accepted_with_edit" | "dismissed">(
    "accepted_as_external",
  );
  const [note, setNote] = useState("");
  const [newText, setNewText] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const resolve = useMutation({
    mutationFn: () => {
      if (!activeClaim) throw new Error("No claim");
      return api.presentations.resolveClaim(presentationId, activeClaim.id, {
        resolution,
        note: note.trim(),
        new_text: resolution === "accepted_with_edit" ? newText.trim() : null,
      });
    },
    onSuccess: () => {
      setActiveClaim(null);
      setNote("");
      setNewText("");
      setFormError(null);
      void queryClient.invalidateQueries({ queryKey: ["presentation", presentationId] });
      void queryClient.invalidateQueries({ queryKey: ["presentations"] });
    },
    onError: (error) => setFormError(errorMessage(error)),
  });

  const openResolve = (claim: Claim) => {
    setActiveClaim(claim);
    setResolution("accepted_as_external");
    setNote("");
    setNewText(claim.text);
    setFormError(null);
  };

  const summary = report.data?.summary;
  const slides = useMemo(() => detail.data?.slides ?? [], [detail.data?.slides]);
  const slideById = useMemo(() => new Map(slides.map((slide, index) => [slide.id, { slide, index }])), [slides]);

  const claims = report.data?.claims ?? [];
  const visible = claims.filter((claim) => {
    const isBlocking = BLOCKING.includes(claim.status) && !claim.resolution;
    return filter === "all" || isBlocking;
  });

  const grouped = useMemo(() => {
    const groups = new Map<string, Claim[]>();
    for (const claim of visible) {
      const list = groups.get(claim.slide_id) ?? [];
      list.push(claim);
      groups.set(claim.slide_id, list);
    }
    return [...groups.entries()].sort((a, b) => {
      const ai = slideById.get(a[0])?.index ?? 999;
      const bi = slideById.get(b[0])?.index ?? 999;
      return ai - bi;
    });
  }, [visible, slideById]);

  if (report.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-24" />
        <Skeleton className="h-52" />
      </div>
    );
  }

  if (report.isError || !report.data) {
    return (
      <Card>
        <CardBody className="space-y-3 py-8 text-center">
          <p className="text-sm text-danger">{errorMessage(report.error)}</p>
          <Button onClick={() => navigate("/presentations")}>{t("nav.presentations")}</Button>
        </CardBody>
      </Card>
    );
  }

  const allowed = summary?.export_allowed ?? false;

  return (
    <div>
      <PageHeader
        title={t("verify.title")}
        description={`${report.data.book_title || t("pres.title")} · ${t("verify.subtitle")}`}
        actions={
          <>
            <Button variant="secondary" onClick={() => navigate(`/presentations/${presentationId}`)}>
              <ArrowLeft className="h-4 w-4 rtl:rotate-180" />
              {t("pres.open")}
            </Button>
            {allowed ? (
              <a
                href={api.presentations.exportUrl(presentationId)}
                download
                className="inline-flex h-10 items-center gap-2 rounded-md bg-accent px-4 text-sm font-medium text-accent-ink hover:opacity-90"
              >
                <Download className="h-4 w-4" />
                {t("pres.export")}
              </a>
            ) : (
              <span
                className="inline-flex h-10 cursor-not-allowed items-center gap-2 rounded-md border border-line bg-elevated px-4 text-sm text-muted"
                title={t("pres.exportBlocked")}
              >
                <Download className="h-4 w-4" />
                {t("pres.export")}
              </span>
            )}
          </>
        }
      />

      <Card className="mb-5">
        <CardHeader className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle>{t("verify.summary")}</CardTitle>
          <Badge tone={allowed ? "ok" : "danger"}>
            {allowed ? t("verify.exportAllowed") : t("verify.exportBlocked", { count: summary?.blocking ?? 0 })}
          </Badge>
        </CardHeader>
        <CardBody className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          {(
            [
              ["verify.total", summary?.total ?? 0, "neutral"],
              ["verify.verified", summary?.verified ?? 0, "ok"],
              ["verify.partially_supported", summary?.partially_supported ?? 0, "accent"],
              ["verify.unsupported", summary?.unsupported ?? 0, "danger"],
              ["verify.conflicting", summary?.conflicting ?? 0, "danger"],
              ["verify.needs_human_review", summary?.needs_human_review ?? 0, "warn"],
            ] as const
          ).map(([key, value, tone]) => (
            <div key={key} className="rounded-md border border-line bg-elevated/50 px-3 py-2.5">
              <p className="text-[10px] font-medium uppercase tracking-wider text-muted">{t(key)}</p>
              <p
                className={cn(
                  "mt-1 font-display text-xl",
                  tone === "ok"
                    ? "text-ok"
                    : tone === "danger"
                      ? "text-danger"
                      : tone === "warn"
                        ? "text-warn"
                        : tone === "accent"
                          ? "text-accent"
                          : "text-ink",
                )}
              >
                {formatNumber(value, locale)}
              </p>
            </div>
          ))}
        </CardBody>
      </Card>

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Button variant={filter === "all" ? "primary" : "secondary"} size="sm" onClick={() => setFilter("all")}>
          {t("verify.filter.all")}
        </Button>
        <Button
          variant={filter === "blocking" ? "primary" : "secondary"}
          size="sm"
          onClick={() => setFilter("blocking")}
        >
          <ShieldAlert className="h-3.5 w-3.5" />
          {t("verify.filter.blocking")} ({summary?.blocking ?? 0})
        </Button>
        {!allowed ? (
          <span className="ms-auto inline-flex items-center gap-1.5 text-[11px] text-warn">
            <FileWarning className="h-3.5 w-3.5" />
            {t("pres.exportBlocked")}
          </span>
        ) : (
          <span className="ms-auto inline-flex items-center gap-1.5 text-[11px] text-ok">
            <ShieldCheck className="h-3.5 w-3.5" />
            {t("verify.exportAllowed")}
          </span>
        )}
      </div>

      {visible.length === 0 ? (
        <Card>
          <CardBody className="py-10 text-center text-sm text-muted">
            {filter === "blocking" ? t("verify.exportAllowed") : t("verify.empty")}
          </CardBody>
        </Card>
      ) : (
        <div className="space-y-4">
          {grouped.map(([slideId, slideClaims]) => {
            const entry = slideById.get(slideId);
            const slide = entry?.slide;
            return (
              <Card key={slideId}>
                <CardHeader className="flex flex-wrap items-center justify-between gap-2 py-3">
                  <div className="min-w-0">
                    <p className="text-[10px] uppercase tracking-wider text-muted">
                      {t("editor.slide")} {(entry?.index ?? 0) + 1}
                    </p>
                    <CardTitle className="truncate text-sm">{slide?.title || t("editor.slide")}</CardTitle>
                  </div>
                  {slide?.sources.length ? (
                    <div className="flex flex-wrap gap-1.5">
                      {slide.sources.slice(0, 4).map((source, index) => (
                        <Link
                          key={`${source.page_number}-${index}`}
                          to={`/books/${source.book_id || detail.data?.book_id || ""}?tab=reader&page=${source.page_number}`}
                          className="inline-flex items-center gap-1 rounded-full border border-line bg-elevated px-2 py-0.5 text-[10px] text-ink hover:border-accent/40"
                        >
                          <ExternalLink className="h-2.5 w-2.5" />
                          {t("verify.openSource", { page: source.page_number })}
                        </Link>
                      ))}
                    </div>
                  ) : null}
                </CardHeader>
                <CardBody className="space-y-3">
                  {slideClaims.map((claim) => {
                    const resolved = Boolean(claim.resolution);
                    const blocking = BLOCKING.includes(claim.status) && !resolved;
                    return (
                      <div
                        key={claim.id}
                        className={cn(
                          "rounded-md border px-3 py-3",
                          blocking ? "border-warn/30 bg-warn-soft/30" : "border-line bg-surface",
                        )}
                      >
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge tone={claimTone(claim.status)}>{t(`verify.${claim.status}` as Key)}</Badge>
                          <Badge tone="neutral">{ORIGIN_LABEL[claim.origin] ?? claim.origin}</Badge>
                          {resolved ? <Badge tone="ok">{t("verify.resolved")}</Badge> : null}
                          <span className="ms-auto text-[10px] text-muted">{claim.method}</span>
                        </div>

                        <p className="mt-2 text-sm text-ink" dir="auto">
                          {claim.text}
                        </p>

                        <p className="mt-1.5 text-xs leading-relaxed text-muted">{claim.explanation}</p>

                        {claim.evidence_text ? (
                          <div className="mt-2 rounded-md bg-elevated px-2.5 py-2">
                            <p className="mb-0.5 text-[10px] font-semibold uppercase tracking-wider text-muted">
                              {t("verify.evidence")}
                            </p>
                            <p className="line-clamp-4 whitespace-pre-wrap text-[11px] leading-relaxed text-ink" dir="auto">
                              {claim.evidence_text}
                            </p>
                          </div>
                        ) : (
                          <p className="mt-2 text-[11px] text-warn">{t("verify.noEvidence")}</p>
                        )}

                        <div className="mt-2 flex flex-wrap items-center gap-2">
                          {claim.source_pages.map((page) => (
                            <Link
                              key={page}
                              to={`/books/${detail.data?.book_id || ""}?tab=reader&page=${page}`}
                              className="inline-flex items-center gap-1 rounded-full bg-accent-soft px-2 py-0.5 text-[10px] font-medium text-accent hover:opacity-80"
                            >
                              <ExternalLink className="h-2.5 w-2.5" />
                              {t("verify.openSource", { page })}
                            </Link>
                          ))}
                          {claim.checked_at ? (
                            <span className="text-[10px] text-muted">
                              {t("verify.checked")}: {formatDate(claim.checked_at, locale)}
                            </span>
                          ) : null}
                          <Button size="sm" variant="secondary" className="ms-auto" onClick={() => openResolve(claim)}>
                            {t("verify.resolve")}
                          </Button>
                        </div>

                        {resolved ? (
                          <p className="mt-2 rounded-md bg-ok-soft px-2.5 py-1.5 text-[11px] text-ok">
                            {t(`verify.resolution.${claim.resolution}` as Key)}
                            {claim.resolution_note ? ` — ${claim.resolution_note}` : ""}
                          </p>
                        ) : null}
                      </div>
                    );
                  })}
                </CardBody>
              </Card>
            );
          })}
        </div>
      )}

      <Dialog
        open={activeClaim !== null}
        onClose={() => setActiveClaim(null)}
        title={t("verify.resolve")}
        description={activeClaim?.text}
        footer={
          <>
            <Button variant="secondary" onClick={() => setActiveClaim(null)}>
              {t("common.cancel")}
            </Button>
            <Button onClick={() => resolve.mutate()} disabled={resolve.isPending}>
              {resolve.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <BadgeCheck className="h-4 w-4" />}
              {t("verify.applyResolution")}
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <div>
            <Label htmlFor="resolution">{t("verify.resolve")}</Label>
            <Select
              id="resolution"
              value={resolution}
              onChange={(event) =>
                setResolution(event.target.value as "accepted_as_external" | "accepted_with_edit" | "dismissed")
              }
            >
              <option value="accepted_as_external">{t("verify.resolution.accepted_as_external")}</option>
              <option value="accepted_with_edit">{t("verify.resolution.accepted_with_edit")}</option>
              <option value="dismissed">{t("verify.resolution.dismissed")}</option>
            </Select>
          </div>

          {resolution === "accepted_with_edit" ? (
            <div>
              <Label htmlFor="new-text">{t("verify.claim")}</Label>
              <Textarea id="new-text" value={newText} onChange={(event) => setNewText(event.target.value)} rows={4} dir="auto" />
              <p className="mt-1 text-[11px] text-muted">{t("editor.warning")}</p>
            </div>
          ) : null}

          <div>
            <Label htmlFor="note">{t("verify.resolutionNote")}</Label>
            <Textarea id="note" value={note} onChange={(event) => setNote(event.target.value)} rows={2} maxLength={1000} dir="auto" />
          </div>

          <FieldError>{formError ?? (resolve.isError ? errorMessage(resolve.error) : undefined)}</FieldError>

          {activeClaim && BLOCKING.includes(activeClaim.status) ? (
            <p className="flex items-start gap-1.5 rounded-md border border-warn/20 bg-warn-soft px-2.5 py-2 text-[11px] text-warn">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              {activeClaim.explanation}
            </p>
          ) : null}
        </div>
      </Dialog>
    </div>
  );
}

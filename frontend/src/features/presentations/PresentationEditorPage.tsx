import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowDown,
  ArrowUp,
  BadgeCheck,
  Check,
  Download,
  FileCheck2,
  History,
  Loader2,
  Plus,
  RotateCcw,
  Sparkles,
  Trash2,
  Wand2,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { SlideCanvas } from "@/components/SlideCanvas";
import { Badge, Skeleton } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { FieldError, Input, Label, Select, Textarea } from "@/components/ui/field";
import { Dialog, Tabs } from "@/components/ui/overlay";
import { errorMessage } from "@/hooks/useAuth";
import { cn } from "@/lib/cn";
import { formatDate } from "@/lib/format";
import { api } from "@/services/api";
import { useT } from "@/stores/preferences";
import type { ChatPreview, PresentationDetail, Slide, SlideElement, SlideLayout } from "@/types";

type Draft = {
  title: string;
  notes: string;
  layout: SlideLayout;
  elements: SlideElement[];
};

const LAYOUTS: SlideLayout[] = [
  "title",
  "title_content",
  "bullets",
  "two_column",
  "comparison",
  "quote",
  "section",
  "image_side",
  "references",
];

function blankElement(type: "text" | "bullets", index: number): SlideElement {
  return {
    id: `el_manual_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`,
    type,
    text: "",
    items: [],
    table: null,
    image_url: "",
    asset_id: null,
    attribution: "",
    level: 0,
    x: 6,
    y: Math.min(78, 28 + index * 10),
    w: 88,
    h: 20,
    align: "start",
    claim_ids: [],
    claim_exempt: false,
  };
}

function draftFromSlide(slide: Slide): Draft {
  return {
    title: slide.title,
    notes: slide.notes,
    layout: slide.layout,
    elements: slide.elements.map((element) => ({ ...element, items: [...element.items] })),
  };
}

function tableText(element: SlideElement): string {
  if (!element.table) return "";
  const lines = [];
  if (element.table.headers.length) lines.push(element.table.headers.join(" | "));
  for (const row of element.table.rows) lines.push(row.join(" | "));
  return lines.join("\n");
}

function parseTable(text: string): { headers: string[]; rows: string[][] } {
  const lines = text.split("\n").map((line) => line.trim()).filter(Boolean);
  const grid = lines.map((line) => line.split("|").map((cell) => cell.trim()));
  if (!grid.length) return { headers: [], rows: [] };
  return { headers: grid[0], rows: grid.slice(1) };
}

function ElementEditor({
  element,
  index,
  onChange,
  onRemove,
}: {
  element: SlideElement;
  index: number;
  onChange: (patch: Partial<SlideElement>) => void;
  onRemove: () => void;
}) {
  const { t } = useT();
  return (
    <div className="rounded-md border border-line bg-elevated/40 p-2.5">
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-muted">
          {index + 1} · {element.type}
        </span>
        <Button variant="ghost" size="icon" aria-label={t("editor.remove")} onClick={onRemove}>
          <X className="h-3.5 w-3.5 text-danger" />
        </Button>
      </div>

      {element.type === "bullets" ? (
        <Textarea
          value={element.items.join("\n")}
          onChange={(event) => onChange({ items: event.target.value.split("\n") })}
          placeholder={t("editor.bulletPlaceholder")}
          rows={Math.max(3, Math.min(8, element.items.length + 1))}
          className="min-h-16 text-xs"
          dir="auto"
        />
      ) : element.type === "table" ? (
        <Textarea
          value={tableText(element)}
          onChange={(event) => onChange({ table: parseTable(event.target.value) })}
          rows={4}
          className="min-h-16 font-mono text-[11px]"
          dir="auto"
        />
      ) : element.type === "image" ? (
        <p className="text-xs text-muted">{element.attribution || element.image_url || "—"}</p>
      ) : (
        <Textarea
          value={element.text}
          onChange={(event) => onChange({ text: event.target.value })}
          rows={element.type === "heading" ? 2 : 3}
          className="min-h-14 text-xs"
          dir="auto"
        />
      )}
    </div>
  );
}

export function PresentationEditorPage() {
  const { presentationId = "" } = useParams();
  const { t, locale } = useT();
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const detail = useQuery({
    queryKey: ["presentation", presentationId],
    queryFn: () => api.presentations.get(presentationId),
  });
  const versions = useQuery({
    queryKey: ["presentation", presentationId, "versions"],
    queryFn: () => api.presentations.versions(presentationId),
  });
  const book = useQuery({
    queryKey: ["book", detail.data?.book_id, "detail"],
    queryFn: () => api.books.get(detail.data!.book_id!),
    enabled: Boolean(detail.data?.book_id),
  });

  const [selectedSlideId, setSelectedSlideId] = useState("");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [dirty, setDirty] = useState(false);
  const [panel, setPanel] = useState<"content" | "ai" | "history">("content");
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [instruction, setInstruction] = useState("");
  const [onlySelected, setOnlySelected] = useState(true);
  const [preview, setPreview] = useState<ChatPreview | null>(null);

  const slides = useMemo(() => detail.data?.slides ?? [], [detail.data?.slides]);
  const selectedSlide = useMemo(
    () => slides.find((slide) => slide.id === selectedSlideId) ?? null,
    [slides, selectedSlideId],
  );
  const selectedIndex = selectedSlide ? slides.findIndex((slide) => slide.id === selectedSlide.id) : -1;

  useEffect(() => {
    if (detail.data && (!selectedSlideId || !detail.data.slides.some((slide) => slide.id === selectedSlideId))) {
      setSelectedSlideId(detail.data.slides[0]?.id ?? "");
    }
  }, [detail.data, selectedSlideId]);

  useEffect(() => {
    const slide = detail.data?.slides.find((item) => item.id === selectedSlideId);
    if (!slide) return;
    setDraft(draftFromSlide(slide));
    setDirty(false);
  }, [detail.data?.id, selectedSlideId]);

  const setQueryDetail = (data: PresentationDetail) => {
    queryClient.setQueryData(["presentation", presentationId], data);
  };

  const updateSlide = useMutation({
    mutationFn: (payload: { title: string; notes: string; layout: SlideLayout; elements: SlideElement[] }) => {
      if (!selectedSlideId) throw new Error("No slide selected");
      return api.presentations.updateSlide(presentationId, selectedSlideId, payload);
    },
    onSuccess: (data) => {
      setQueryDetail(data);
      const slide = data.slides.find((item) => item.id === selectedSlideId);
      if (slide) {
        setDraft(draftFromSlide(slide));
        setDirty(false);
      }
      void queryClient.invalidateQueries({ queryKey: ["presentation", presentationId, "versions"] });
      void queryClient.invalidateQueries({ queryKey: ["presentations"] });
    },
    onError: (error) => setActionError(errorMessage(error)),
  });

  const addSlide = useMutation({
    mutationFn: () =>
      api.presentations.addSlide(presentationId, {
        after_index: Math.max(0, selectedIndex),
        title: t("editor.addSlide"),
        layout: "title_content",
      }),
    onSuccess: (data) => {
      setQueryDetail(data);
      const next = data.slides[Math.min(selectedIndex + 1, data.slides.length - 1)];
      if (next) setSelectedSlideId(next.id);
      void queryClient.invalidateQueries({ queryKey: ["presentation", presentationId, "versions"] });
    },
    onError: (error) => setActionError(errorMessage(error)),
  });

  const deleteSlide = useMutation({
    mutationFn: () => api.presentations.deleteSlide(presentationId, selectedSlideId),
    onSuccess: (data) => {
      setQueryDetail(data);
      const next = data.slides[Math.max(0, Math.min(selectedIndex, data.slides.length - 1))];
      setSelectedSlideId(next?.id ?? "");
      setDeleteOpen(false);
      void queryClient.invalidateQueries({ queryKey: ["presentation", presentationId, "versions"] });
    },
    onError: (error) => {
      setActionError(errorMessage(error));
      setDeleteOpen(false);
    },
  });

  const reorder = useMutation({
    mutationFn: (ids: string[]) => api.presentations.reorder(presentationId, ids),
    onSuccess: (data) => setQueryDetail(data),
    onError: (error) => setActionError(errorMessage(error)),
  });

  const updateTheme = useMutation({
    mutationFn: (theme: string) => api.presentations.updateTheme(presentationId, theme),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["presentation", presentationId] }),
    onError: (error) => setActionError(errorMessage(error)),
  });

  const restoreVersion = useMutation({
    mutationFn: (versionId: string) => api.presentations.restore(presentationId, versionId),
    onSuccess: (data) => {
      setQueryDetail(data);
      setSelectedSlideId(data.slides[0]?.id ?? "");
      void queryClient.invalidateQueries({ queryKey: ["presentation", presentationId, "versions"] });
    },
    onError: (error) => setActionError(errorMessage(error)),
  });

  const chatPreview = useMutation({
    mutationFn: () => api.presentations.chatPreview(presentationId, instruction.trim(), onlySelected ? selectedSlideId : undefined),
    onSuccess: (data) => setPreview(data),
    onError: (error) => setActionError(errorMessage(error)),
  });

  const chatApply = useMutation({
    mutationFn: () => api.presentations.chatApply(presentationId, instruction.trim(), preview?.preview_slides ?? []),
    onSuccess: (data) => {
      setQueryDetail(data);
      setPreview(null);
      setInstruction("");
      const slide = data.slides.find((item) => item.id === selectedSlideId);
      if (slide) setDraft(draftFromSlide(slide));
      void queryClient.invalidateQueries({ queryKey: ["presentation", presentationId, "versions"] });
    },
    onError: (error) => setActionError(errorMessage(error)),
  });

  const moveSlide = (direction: -1 | 1) => {
    if (!detail.data || selectedIndex < 0) return;
    const target = selectedIndex + direction;
    if (target < 0 || target >= slides.length) return;
    const ids = slides.map((slide) => slide.id);
    [ids[selectedIndex], ids[target]] = [ids[target], ids[selectedIndex]];
    reorder.mutate(ids);
  };

  const applyDraft = () => {
    if (!draft) return;
    setActionError(null);
    const elements = draft.elements
      .map((element) =>
        element.type === "bullets"
          ? { ...element, items: element.items.map((item) => item.trim()).filter(Boolean) }
          : element,
      )
      .filter((element) => {
        if (element.type === "bullets") return element.items.length > 0;
        if (element.type === "table") return Boolean(element.table && (element.table.rows.length || element.table.headers.length));
        if (element.type === "image") return Boolean(element.image_url);
        return Boolean(element.text.trim());
      });
    updateSlide.mutate({ title: draft.title, notes: draft.notes, layout: draft.layout, elements });
  };

  if (detail.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-20" />
        <Skeleton className="h-80" />
      </div>
    );
  }

  if (detail.isError || !detail.data) {
    return (
      <Card>
        <CardBody className="space-y-3 py-8 text-center">
          <p className="text-sm text-danger">{errorMessage(detail.error)}</p>
          <Button onClick={() => navigate("/presentations")}>{t("nav.presentations")}</Button>
        </CardBody>
      </Card>
    );
  }

  const deck = detail.data;
  const allowed = deck.verification_summary?.export_allowed ?? false;
  const blocking = deck.verification_summary?.blocking ?? 0;
  const sourcePdfAllowed = deck.book_id && book.data?.source_kind === "pdf";

  return (
    <div>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="font-display h-display text-2xl text-ink">{deck.title}</h1>
            <Badge tone={allowed ? "ok" : "warn"}>
              {allowed ? t("pres.status.verified") : t("pres.status.needs_review")}
            </Badge>
          </div>
          <p className="mt-1 text-sm text-muted">
            {deck.subtitle || "—"} · {t("pres.slides", { count: deck.slide_count })} · {formatDate(deck.updated_at, locale)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="secondary" onClick={() => navigate(`/presentations/${presentationId}/verify`)}>
            <FileCheck2 className="h-4 w-4" />
            {t("pres.verify")}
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
        </div>
      </div>

      {actionError ? (
        <div className="mb-4 flex items-start justify-between gap-2 rounded-md border border-danger/20 bg-danger-soft px-3 py-2 text-xs text-danger">
          <span>{actionError}</span>
          <button onClick={() => setActionError(null)} aria-label={t("common.close")}>
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      ) : null}

      {blocking ? (
        <p className="mb-4 rounded-md border border-warn/20 bg-warn-soft px-3 py-2 text-xs text-warn">
          {t("verify.exportBlocked", { count: blocking })}{" "}
          <Link to={`/presentations/${presentationId}/verify`} className="font-medium underline">
            {t("verify.title")}
          </Link>
        </p>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-[210px_minmax(0,1fr)] xl:grid-cols-[210px_minmax(0,1fr)_340px]">
        <Card className="h-fit">
          <CardHeader className="flex items-center justify-between py-3">
            <CardTitle className="text-sm">{t("editor.slides")}</CardTitle>
            <Button variant="ghost" size="icon" aria-label={t("editor.addSlide")} onClick={() => addSlide.mutate()}>
              <Plus className="h-4 w-4" />
            </Button>
          </CardHeader>
          <CardBody className="max-h-[60vh] space-y-2 overflow-y-auto p-2 scroll-thin">
            {slides.map((slide, index) => (
              <button
                key={slide.id}
                onClick={() => setSelectedSlideId(slide.id)}
                className={cn(
                  "flex w-full items-center gap-2 rounded-md border p-1.5 text-start transition-colors",
                  slide.id === selectedSlideId
                    ? "border-accent bg-accent-soft"
                    : "border-transparent hover:bg-elevated",
                )}
              >
                <span className="w-4 shrink-0 text-center text-[10px] text-muted">{index + 1}</span>
                <div className="w-20 shrink-0 overflow-hidden rounded-sm border border-line">
                  <SlideCanvas slide={slide} theme={deck.theme} language={deck.language} />
                </div>
                <span className="line-clamp-2 min-w-0 text-[11px] text-ink">{slide.title || t("editor.slide")}</span>
              </button>
            ))}
          </CardBody>
        </Card>

        <div className="min-w-0 space-y-3">
          {selectedSlide ? (
            <>
              <SlideCanvas slide={selectedSlide} theme={deck.theme} language={deck.language} />
              <div className="flex flex-wrap items-center gap-1.5">
                <Button variant="ghost" size="icon" aria-label={t("editor.moveUp")} onClick={() => moveSlide(-1)} disabled={selectedIndex <= 0 || reorder.isPending}>
                  <ArrowUp className="h-4 w-4" />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label={t("editor.moveDown")}
                  onClick={() => moveSlide(1)}
                  disabled={selectedIndex >= slides.length - 1 || reorder.isPending}
                >
                  <ArrowDown className="h-4 w-4" />
                </Button>
                <Button variant="ghost" size="icon" aria-label={t("editor.deleteSlide")} onClick={() => setDeleteOpen(true)}>
                  <Trash2 className="h-4 w-4 text-danger" />
                </Button>
                <span className="mx-1 h-5 w-px bg-line" />
                <span className="text-[11px] text-muted">{t("editor.theme")}</span>
                <Select
                  value={deck.theme}
                  onChange={(event) => updateTheme.mutate(event.target.value)}
                  className="h-8 w-auto text-xs"
                  aria-label={t("editor.theme")}
                >
                  {(["academic_classic", "modern_minimal", "scientific_visual"] as const).map((theme) => (
                    <option key={theme} value={theme}>
                      {t(`deck.theme.${theme}`)}
                    </option>
                  ))}
                </Select>
                {sourcePdfAllowed ? (
                  <a
                    href={api.presentations.sourcePdfUrl(presentationId)}
                    className="ms-auto inline-flex h-8 items-center gap-1.5 rounded-md border border-line bg-surface px-2.5 text-[11px] font-medium text-ink hover:bg-elevated"
                  >
                    <Download className="h-3 w-3" />
                    {t("pres.exportSource")}
                  </a>
                ) : null}
              </div>

              <Card>
                <CardHeader className="flex flex-wrap items-center justify-between gap-2 py-3">
                  <CardTitle className="text-sm">{t("editor.sources")}</CardTitle>
                  {allowed ? (
                    <span className="inline-flex items-center gap-1 text-[11px] text-ok">
                      <BadgeCheck className="h-3.5 w-3.5" />
                      {t("verify.exportAllowed")}
                    </span>
                  ) : null}
                </CardHeader>
                <CardBody className="flex flex-wrap gap-1.5 py-3">
                  {selectedSlide.sources.length ? (
                    selectedSlide.sources.map((source, index) => (
                      <Link
                        key={`${source.page_number}-${index}`}
                        to={`/books/${source.book_id || deck.book_id || ""}?tab=reader&page=${source.page_number}`}
                        className="inline-flex items-center gap-1 rounded-full border border-line bg-elevated px-2.5 py-1 text-[11px] text-ink hover:border-accent/40"
                        title={source.snippet}
                      >
                        {t("verify.openSource", { page: source.page_number })}
                      </Link>
                    ))
                  ) : (
                    <p className="text-xs text-muted">{t("editor.noSource")}</p>
                  )}
                </CardBody>
              </Card>
            </>
          ) : (
            <Card>
              <CardBody className="py-12 text-center text-sm text-muted">{t("common.none")}</CardBody>
            </Card>
          )}
        </div>

        <div className="min-w-0">
          <Tabs
            tabs={[
              { value: "content", label: t("editor.content") },
              { value: "ai", label: t("editor.ai") },
              { value: "history", label: t("editor.versions") },
            ]}
            value={panel}
            onChange={(value) => setPanel(value as typeof panel)}
            className="mb-3"
          />

          {panel === "content" && draft && selectedSlide ? (
            <Card>
              <CardBody className="space-y-3">
                <div>
                  <Label htmlFor="slide-title">{t("editor.title")}</Label>
                  <Input
                    id="slide-title"
                    value={draft.title}
                    onChange={(event) => {
                      setDraft({ ...draft, title: event.target.value });
                      setDirty(true);
                    }}
                    maxLength={400}
                  />
                </div>

                <div>
                  <Label htmlFor="slide-layout">Layout</Label>
                  <Select
                    id="slide-layout"
                    value={draft.layout}
                    onChange={(event) => {
                      setDraft({ ...draft, layout: event.target.value as SlideLayout });
                      setDirty(true);
                    }}
                  >
                    {LAYOUTS.map((layout) => (
                      <option key={layout} value={layout}>
                        {layout}
                      </option>
                    ))}
                  </Select>
                </div>

                <div className="space-y-2">
                  {draft.elements.map((element, index) => (
                    <ElementEditor
                      key={element.id}
                      element={element}
                      index={index}
                      onChange={(patch) => {
                        const elements = draft.elements.map((item, itemIndex) =>
                          itemIndex === index ? { ...item, ...patch } : item,
                        );
                        setDraft({ ...draft, elements });
                        setDirty(true);
                      }}
                      onRemove={() => {
                        setDraft({ ...draft, elements: draft.elements.filter((_, itemIndex) => itemIndex !== index) });
                        setDirty(true);
                      }}
                    />
                  ))}
                </div>

                <div className="flex gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    className="flex-1"
                    onClick={() => {
                      setDraft({ ...draft, elements: [...draft.elements, blankElement("text", draft.elements.length)] });
                      setDirty(true);
                    }}
                  >
                    <Plus className="h-3.5 w-3.5" />
                    {t("editor.addText")}
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    className="flex-1"
                    onClick={() => {
                      setDraft({ ...draft, elements: [...draft.elements, blankElement("bullets", draft.elements.length)] });
                      setDirty(true);
                    }}
                  >
                    <Plus className="h-3.5 w-3.5" />
                    {t("editor.addBullets")}
                  </Button>
                </div>

                <div>
                  <Label htmlFor="notes">{t("editor.notes")}</Label>
                  <Textarea
                    id="notes"
                    value={draft.notes}
                    onChange={(event) => {
                      setDraft({ ...draft, notes: event.target.value });
                      setDirty(true);
                    }}
                    rows={3}
                    dir="auto"
                  />
                </div>

                <FieldError>{updateSlide.isError ? errorMessage(updateSlide.error) : undefined}</FieldError>

                <div className="flex gap-2">
                  <Button className="flex-1" onClick={applyDraft} disabled={!dirty || updateSlide.isPending}>
                    {updateSlide.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Check className="h-4 w-4" />}
                    {updateSlide.isPending ? t("editor.applying") : t("editor.apply")}
                  </Button>
                  <Button
                    variant="secondary"
                    onClick={() => {
                      setDraft(draftFromSlide(selectedSlide));
                      setDirty(false);
                    }}
                    disabled={!dirty}
                  >
                    {t("common.cancel")}
                  </Button>
                </div>
                <p className="text-[11px] leading-relaxed text-muted">{t("editor.warning")}</p>
              </CardBody>
            </Card>
          ) : null}

          {panel === "ai" ? (
            <Card>
              <CardBody className="space-y-3">
                <div className="flex items-center gap-2 text-sm font-medium text-ink">
                  <Wand2 className="h-4 w-4 text-accent" />
                  {t("editor.ai")}
                </div>
                <Textarea
                  value={instruction}
                  onChange={(event) => setInstruction(event.target.value)}
                  placeholder={t("editor.aiPlaceholder")}
                  rows={3}
                  maxLength={2000}
                  dir="auto"
                />
                <label className="flex items-center gap-2 text-xs text-muted">
                  <input
                    type="checkbox"
                    className="h-3.5 w-3.5 accent-[var(--accent)]"
                    checked={onlySelected}
                    onChange={(event) => setOnlySelected(event.target.checked)}
                  />
                  {t("editor.slide")} · {selectedIndex + 1}
                </label>
                <Button
                  className="w-full"
                  variant="secondary"
                  onClick={() => chatPreview.mutate()}
                  disabled={instruction.trim().length < 3 || chatPreview.isPending}
                >
                  {chatPreview.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                  {t("editor.preview")}
                </Button>

                {preview ? (
                  <div className="space-y-3 rounded-md border border-line bg-elevated/50 p-3">
                    {!preview.available ? (
                      <p className="text-xs text-warn">{preview.message || t("editor.aiUnavailable")}</p>
                    ) : preview.changed_slide_ids.length === 0 ? (
                      <p className="text-xs text-muted">{t("editor.noChanges")}</p>
                    ) : (
                      <>
                        <p className="text-xs text-ok">{t("editor.previewReady")}</p>
                        <div className="max-h-56 space-y-2 overflow-y-auto scroll-thin">
                          {preview.preview_slides.map((slide) => (
                            <div key={slide.id} className="space-y-1">
                              <p className="text-[11px] font-medium text-ink">{slide.title}</p>
                              <SlideCanvas slide={slide} theme={deck.theme} language={deck.language} />
                            </div>
                          ))}
                        </div>
                        <div className="flex gap-2">
                          <Button size="sm" className="flex-1" onClick={() => chatApply.mutate()} disabled={chatApply.isPending}>
                            {chatApply.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />}
                            {t("editor.applyPreview")}
                          </Button>
                          <Button size="sm" variant="secondary" onClick={() => setPreview(null)}>
                            {t("editor.discardPreview")}
                          </Button>
                        </div>
                      </>
                    )}
                  </div>
                ) : (
                  <p className="text-[11px] leading-relaxed text-muted">{t("editor.aiUnavailable")}</p>
                )}
              </CardBody>
            </Card>
          ) : null}

          {panel === "history" ? (
            <Card>
              <CardHeader className="flex items-center gap-2 py-3">
                <History className="h-4 w-4 text-muted" />
                <CardTitle className="text-sm">{t("editor.versions")}</CardTitle>
              </CardHeader>
              <CardBody className="space-y-2 p-2">
                {versions.isLoading ? (
                  <Skeleton className="h-16" />
                ) : versions.data?.length ? (
                  versions.data.map((version) => (
                    <div key={version.id} className="flex items-center justify-between gap-2 rounded-md border border-line px-2.5 py-2">
                      <div className="min-w-0">
                        <p className="truncate text-xs text-ink">
                          {t("editor.versionNote", { n: version.version, note: version.note })}
                        </p>
                        <p className="text-[10px] text-muted">{formatDate(version.created_at, locale)}</p>
                      </div>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => restoreVersion.mutate(version.id)}
                        disabled={restoreVersion.isPending}
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        {t("editor.restore")}
                      </Button>
                    </div>
                  ))
                ) : (
                  <p className="px-2 py-4 text-center text-xs text-muted">{t("editor.noVersions")}</p>
                )}
              </CardBody>
            </Card>
          ) : null}
        </div>
      </div>

      <Dialog
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        title={t("editor.deleteSlide")}
        description={selectedSlide?.title}
        footer={
          <>
            <Button variant="secondary" onClick={() => setDeleteOpen(false)}>
              {t("common.cancel")}
            </Button>
            <Button variant="danger" onClick={() => deleteSlide.mutate()} disabled={deleteSlide.isPending}>
              {deleteSlide.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4" />}
              {t("common.delete")}
            </Button>
          </>
        }
      />
    </div>
  );
}

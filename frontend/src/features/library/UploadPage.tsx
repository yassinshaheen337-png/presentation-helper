import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, FileText, Images, Loader2, Upload, X } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, CardTitle, PageHeader } from "@/components/ui/card";
import { FieldError, Input, Label, Select, Textarea } from "@/components/ui/field";
import { Tabs } from "@/components/ui/overlay";
import { formatBytes } from "@/lib/format";
import { useConfig, errorMessage } from "@/hooks/useAuth";
import { api } from "@/services/api";
import { useT } from "@/stores/preferences";

type Mode = "pdf" | "photos";

const BOOK_LANGUAGES: Array<{ value: string; labelAr: string; labelEn: string }> = [
  { value: "auto", labelAr: "اكتشاف تلقائي", labelEn: "Detect automatically" },
  { value: "ar", labelAr: "العربية", labelEn: "Arabic" },
  { value: "en", labelAr: "الإنجليزية", labelEn: "English" },
  { value: "mixed", labelAr: "مختلط", labelEn: "Mixed" },
];

export function UploadPage() {
  const { t, locale } = useT();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [params] = useSearchParams();
  const config = useConfig();
  const initialMode: Mode = params.get("mode") === "photos" ? "photos" : "pdf";

  const [mode, setMode] = useState<Mode>(initialMode);
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [photos, setPhotos] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [meta, setMeta] = useState({
    title: "",
    author: "",
    edition: "",
    subject: "",
    language: "auto",
    description: "",
  });
  const pdfInput = useRef<HTMLInputElement>(null);
  const photoInput = useRef<HTMLInputElement>(null);

  const maxPdfMb = config.data?.max_pdf_mb ?? 100;
  const maxImageMb = config.data?.max_image_mb ?? 20;

  const upload = useMutation({
    mutationFn: async () => {
      const form = new FormData();
      if (mode === "pdf") {
        if (!pdfFile) throw new Error(t("error.invalid_input"));
        form.append("file", pdfFile);
      } else {
        if (!photos.length) throw new Error(t("error.invalid_input"));
        for (const photo of photos) form.append("files", photo);
      }
      form.append("title", meta.title.trim());
      form.append("author", meta.author.trim());
      form.append("edition", meta.edition.trim());
      form.append("subject", meta.subject.trim());
      form.append("language", meta.language);
      form.append("description", meta.description.trim());
      return mode === "pdf" ? api.books.uploadPdf(form) : api.books.uploadPhotos(form);
    },
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: ["books"] });
      navigate(`/books/${result.book.id}`);
    },
  });

  const addPhotos = (files: FileList | null) => {
    if (!files) return;
    setFormError(null);
    const accepted: File[] = [];
    for (const file of Array.from(files)) {
      if (!file.type.startsWith("image/")) {
        setFormError(t("error.not_an_image"));
        continue;
      }
      if (file.size > maxImageMb * 1024 * 1024) {
        setFormError(t("error.file_too_large"));
        continue;
      }
      accepted.push(file);
    }
    setPhotos((current) => [...current, ...accepted]);
  };

  const choosePdf = (files: FileList | null) => {
    const file = files?.[0];
    if (!file) return;
    setFormError(null);
    if (!file.name.toLowerCase().endsWith(".pdf") && file.type !== "application/pdf") {
      setFormError(t("error.not_a_pdf"));
      return;
    }
    if (file.size > maxPdfMb * 1024 * 1024) {
      setFormError(t("error.file_too_large"));
      return;
    }
    setPdfFile(file);
  };

  const totalPhotoBytes = useMemo(() => photos.reduce((sum, file) => sum + file.size, 0), [photos]);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setFormError(null);
    if (mode === "pdf" && !pdfFile) {
      setFormError(t("library.dropzone"));
      return;
    }
    if (mode === "photos" && photos.length === 0) {
      setFormError(t("library.dropzonePhotos"));
      return;
    }
    upload.mutate();
  };

  return (
    <div>
      <PageHeader
        title={t("upload.title")}
        description={t("upload.subtitle")}
        actions={
          <Button variant="secondary" onClick={() => navigate("/library")}>
            {t("common.back")}
          </Button>
        }
      />

      <Tabs
        tabs={[
          { value: "pdf", label: t("upload.tabPdf") },
          { value: "photos", label: t("upload.tabPhotos") },
        ]}
        value={mode}
        onChange={(value) => {
          setMode(value);
          setFormError(null);
        }}
        className="mb-5"
      />

      <form onSubmit={submit} className="grid gap-5 lg:grid-cols-[1.4fr_1fr]">
        <div className="space-y-5">
          <Card>
            <CardHeader>
              <CardTitle>{mode === "pdf" ? t("library.file") : t("library.photos")}</CardTitle>
            </CardHeader>
            <CardBody>
              {mode === "pdf" ? (
                <div>
                  <input
                    ref={pdfInput}
                    type="file"
                    accept="application/pdf,.pdf"
                    className="sr-only"
                    onChange={(event) => choosePdf(event.target.files)}
                  />
                  <div
                    role="button"
                    tabIndex={0}
                    onClick={() => pdfInput.current?.click()}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") pdfInput.current?.click();
                    }}
                    onDragOver={(event) => {
                      event.preventDefault();
                      setDragging(true);
                    }}
                    onDragLeave={() => setDragging(false)}
                    onDrop={(event) => {
                      event.preventDefault();
                      setDragging(false);
                      choosePdf(event.dataTransfer.files);
                    }}
                    className={`flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed px-6 py-12 text-center transition-colors ${
                      dragging ? "border-accent bg-accent-soft" : "border-line bg-elevated/40 hover:border-accent/50"
                    }`}
                  >
                    <FileText className="h-8 w-8 text-muted" />
                    <p className="mt-3 text-sm font-medium text-ink">{t("library.dropzone")}</p>
                    <p className="mt-1 text-xs text-muted">
                      {t("library.maxSize", { size: maxPdfMb, image: maxImageMb })}
                    </p>
                  </div>

                  {pdfFile ? (
                    <div className="mt-3 flex items-center gap-2 rounded-md border border-line bg-elevated px-3 py-2">
                      <FileText className="h-4 w-4 shrink-0 text-accent" />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm text-ink" dir="ltr">
                          {pdfFile.name}
                        </p>
                        <p className="text-[11px] text-muted">{formatBytes(pdfFile.size)}</p>
                      </div>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={t("editor.remove")}
                        onClick={() => setPdfFile(null)}
                      >
                        <X className="h-4 w-4" />
                      </Button>
                    </div>
                  ) : null}
                </div>
              ) : (
                <div>
                  <input
                    ref={photoInput}
                    type="file"
                    accept="image/*"
                    multiple
                    className="sr-only"
                    onChange={(event) => {
                      addPhotos(event.target.files);
                      event.target.value = "";
                    }}
                  />
                  <div
                    role="button"
                    tabIndex={0}
                    onClick={() => photoInput.current?.click()}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") photoInput.current?.click();
                    }}
                    onDragOver={(event) => {
                      event.preventDefault();
                      setDragging(true);
                    }}
                    onDragLeave={() => setDragging(false)}
                    onDrop={(event) => {
                      event.preventDefault();
                      setDragging(false);
                      addPhotos(event.dataTransfer.files);
                    }}
                    className={`flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed px-6 py-12 text-center transition-colors ${
                      dragging ? "border-accent bg-accent-soft" : "border-line bg-elevated/40 hover:border-accent/50"
                    }`}
                  >
                    <Images className="h-8 w-8 text-muted" />
                    <p className="mt-3 text-sm font-medium text-ink">{t("library.dropzonePhotos")}</p>
                    <p className="mt-1 text-xs text-muted">
                      {t("library.maxSize", { size: maxPdfMb, image: maxImageMb })}
                    </p>
                  </div>

                  {photos.length ? (
                    <div className="mt-3 space-y-1.5">
                      <p className="text-xs text-muted">
                        {t("library.selected", { count: photos.length })} · {formatBytes(totalPhotoBytes)}
                      </p>
                      <ul className="max-h-56 space-y-1.5 overflow-y-auto scroll-thin pe-1">
                        {photos.map((photo, index) => (
                          <li
                            key={`${photo.name}-${index}`}
                            className="flex items-center gap-2 rounded-md border border-line bg-elevated px-3 py-1.5"
                          >
                            <span className="w-5 text-center text-[11px] text-muted">{index + 1}</span>
                            <span className="min-w-0 flex-1 truncate text-xs text-ink" dir="ltr">
                              {photo.name}
                            </span>
                            <span className="text-[11px] text-muted">{formatBytes(photo.size)}</span>
                            <Button
                              variant="ghost"
                              size="icon"
                              aria-label={t("editor.remove")}
                              onClick={() => setPhotos((current) => current.filter((_, i) => i !== index))}
                            >
                              <X className="h-3.5 w-3.5" />
                            </Button>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </div>
              )}

              {config.data && !config.data.ocr_available && mode === "photos" ? (
                <p className="mt-4 flex items-start gap-2 rounded-md border border-warn/20 bg-warn-soft px-3 py-2 text-xs text-warn">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  {t("upload.ocrMissing")}
                </p>
              ) : null}
            </CardBody>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{t("upload.metadata")}</CardTitle>
            </CardHeader>
            <CardBody className="grid gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <Label htmlFor="title">{t("library.title_field")}</Label>
                <Input
                  id="title"
                  value={meta.title}
                  onChange={(event) => setMeta({ ...meta, title: event.target.value })}
                  placeholder={mode === "pdf" ? (pdfFile?.name ?? "") : ""}
                  maxLength={400}
                />
              </div>
              <div>
                <Label htmlFor="author">{t("library.author")}</Label>
                <Input
                  id="author"
                  value={meta.author}
                  onChange={(event) => setMeta({ ...meta, author: event.target.value })}
                  maxLength={300}
                />
              </div>
              <div>
                <Label htmlFor="edition">{t("library.edition")}</Label>
                <Input
                  id="edition"
                  value={meta.edition}
                  onChange={(event) => setMeta({ ...meta, edition: event.target.value })}
                  maxLength={120}
                />
              </div>
              <div>
                <Label htmlFor="subject">{t("library.subject")}</Label>
                <Input
                  id="subject"
                  value={meta.subject}
                  onChange={(event) => setMeta({ ...meta, subject: event.target.value })}
                  maxLength={200}
                />
              </div>
              <div>
                <Label htmlFor="language">{t("library.language")}</Label>
                <Select
                  id="language"
                  value={meta.language}
                  onChange={(event) => setMeta({ ...meta, language: event.target.value })}
                >
                  {BOOK_LANGUAGES.map((item) => (
                    <option key={item.value} value={item.value}>
                      {(locale) === "ar" ? item.labelAr : item.labelEn}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="sm:col-span-2">
                <Label htmlFor="description">{t("library.description")}</Label>
                <Textarea
                  id="description"
                  value={meta.description}
                  onChange={(event) => setMeta({ ...meta, description: event.target.value })}
                  maxLength={5000}
                  rows={3}
                />
              </div>
            </CardBody>
          </Card>
        </div>

        <div>
          <Card className="lg:sticky lg:top-6">
            <CardHeader>
              <CardTitle>{t("upload.start")}</CardTitle>
            </CardHeader>
            <CardBody className="space-y-4">
              <div className="flex items-center justify-between text-sm">
                <span className="text-muted">
                  {mode === "pdf" ? t("library.file") : t("library.pageCount", { count: photos.length })}
                </span>
                <Badge tone="accent">{mode === "pdf" ? "PDF" : t("library.photos")}</Badge>
              </div>
              {mode === "pdf" && pdfFile ? (
                <p className="truncate text-xs text-muted" dir="ltr">
                  {pdfFile.name} · {formatBytes(pdfFile.size)}
                </p>
              ) : null}
              {mode === "photos" && photos.length ? (
                <p className="text-xs text-muted">
                  {t("library.selected", { count: photos.length })} · {formatBytes(totalPhotoBytes)}
                </p>
              ) : null}

              <FieldError>{formError ?? (upload.isError ? errorMessage(upload.error) : undefined)}</FieldError>

              <Button type="submit" className="w-full" disabled={upload.isPending}>
                {upload.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
                {upload.isPending ? t("library.uploading") : t("upload.start")}
              </Button>

              <p className="text-[11px] leading-relaxed text-muted">
                {config.data?.ocr_available ? (
                  <span className="inline-flex items-center gap-1.5 text-ok">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    {t("settings.ocrAvailable")}
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1.5">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    {t("settings.ocrNone")}
                  </span>
                )}
              </p>
            </CardBody>
          </Card>
        </div>
      </form>
    </div>
  );
}

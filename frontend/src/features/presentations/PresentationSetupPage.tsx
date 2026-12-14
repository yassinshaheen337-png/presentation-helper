import { useMutation, useQuery } from "@tanstack/react-query";
import { BookOpen, Loader2, Sparkles } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Badge, Skeleton } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, CardTitle, EmptyState, PageHeader } from "@/components/ui/card";
import { FieldError, Input, Label, Select, Textarea } from "@/components/ui/field";
import { errorMessage, useConfig, useCurrentUser } from "@/hooks/useAuth";
import { api } from "@/services/api";
import { useT } from "@/stores/preferences";
import type { PresentationConfig } from "@/types";

type Theme = PresentationConfig["theme"];
const THEMES: Theme[] = ["academic_classic", "modern_minimal", "scientific_visual"];
const LEVELS = ["undergraduate", "graduate", "postgraduate", "professional"] as const;

export function PresentationSetupPage() {
  const { t, locale } = useT();
  const { bookId } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const user = useCurrentUser();
  const config = useConfig();

  const books = useQuery({ queryKey: ["books", "setup"], queryFn: () => api.books.list({ limit: 100 }) });
  const [selectedBookId, setSelectedBookId] = useState(bookId ?? "");
  const workspace = useQuery({
    queryKey: ["book", selectedBookId, "workspace"],
    queryFn: () => api.books.workspace(selectedBookId),
    enabled: Boolean(selectedBookId),
  });

  const preselected = useMemo(() => {
    const raw = params.get("lessons");
    return raw ? raw.split(",").filter(Boolean) : [];
  }, [params]);

  const [title, setTitle] = useState("");
  const [subtitle, setSubtitle] = useState("");
  const [language, setLanguage] = useState<"ar" | "en">(locale);
  const [level, setLevel] = useState<(typeof LEVELS)[number]>("undergraduate");
  const [slideCount, setSlideCount] = useState(12);
  const [theme, setTheme] = useState<Theme>("academic_classic");
  const [objectives, setObjectives] = useState("");
  const [instructions, setInstructions] = useState("");
  const [professor, setProfessor] = useState(user?.display_name ?? "");
  const [university, setUniversity] = useState(user?.profile?.institution ?? "");
  const [citation, setCitation] = useState<PresentationConfig["citation_style"]>("page");
  const [includeReferences, setIncludeReferences] = useState(true);
  const [selectedLessons, setSelectedLessons] = useState<string[]>(preselected);
  const [formError, setFormError] = useState<string | null>(null);
  const [initialized, setInitialized] = useState(false);

  useEffect(() => {
    if (!selectedBookId && books.data?.items.length) {
      const firstReady = books.data.items.find((book) => book.status === "ready") ?? books.data.items[0];
      setSelectedBookId(firstReady.id);
    }
  }, [books.data, selectedBookId]);

  useEffect(() => {
    if (initialized || !workspace.data || workspace.data.book.id !== selectedBookId) return;
    const book = workspace.data.book;
    setTitle(book.title);
    setSubtitle("");
    if (book.language === "ar" || book.language === "en") setLanguage(book.language);
    if (!professor) setProfessor(user?.display_name ?? "");
    if (!university) setUniversity(user?.profile?.institution ?? "");
    const available = new Set(workspace.data.chapters.flatMap((chapter) => chapter.lessons.map((lesson) => lesson.id)));
    const preset = preselected.filter((id) => available.has(id));
    if (preset.length) setSelectedLessons(preset);
    else if (!selectedLessons.length) {
      setSelectedLessons(workspace.data.chapters.flatMap((chapter) => chapter.lessons.map((lesson) => lesson.id)).slice(0, 3));
    }
    setInitialized(true);
  }, [initialized, preselected, professor, selectedBookId, selectedLessons.length, university, user, workspace.data]);

  const create = useMutation({
    mutationFn: (payload: PresentationConfig) => api.presentations.create(payload),
    onSuccess: (presentation) => navigate(`/presentations/${presentation.id}`),
    onError: (error) => setFormError(errorMessage(error)),
  });

  const lessons = workspace.data?.chapters.flatMap((chapter) => chapter.lessons) ?? [];
  const toggleLesson = (id: string) => {
    setSelectedLessons((current) => (current.includes(id) ? current.filter((item) => item !== id) : [...current, id]));
  };

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setFormError(null);
    if (!selectedBookId) {
      setFormError(t("deck.from"));
      return;
    }
    if (!title.trim()) {
      setFormError(t("error.invalid_input"));
      return;
    }
    if (!selectedLessons.length) {
      setFormError(t("deck.selectFirst"));
      return;
    }
    create.mutate({
      title: title.trim(),
      subtitle: subtitle.trim(),
      language,
      academic_level: level,
      slide_count: slideCount,
      theme,
      learning_objectives: objectives
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean)
        .slice(0, 12),
      additional_instructions: instructions.trim(),
      professor_name: professor.trim(),
      university_name: university.trim(),
      citation_style: citation,
      lesson_ids: selectedLessons,
      include_references_slide: includeReferences,
    });
  };

  if (books.isLoading) return <Skeleton className="h-96" />;

  if (!books.data?.items.length) {
    return (
      <EmptyState
        icon={<BookOpen className="h-8 w-8" />}
        title={t("library.empty")}
        body={t("dash.empty.body")}
        action={
          <Link
            to="/library/upload"
            className="inline-flex h-10 items-center gap-2 rounded-md bg-accent px-4 text-sm font-medium text-accent-ink"
          >
            {t("dash.upload")}
          </Link>
        }
      />
    );
  }

  return (
    <div>
      <PageHeader
        title={t("deck.title")}
        description={t("deck.subtitle")}
        actions={
          <Button variant="secondary" onClick={() => navigate(-1)}>
            {t("common.back")}
          </Button>
        }
      />

      <form onSubmit={submit} className="grid gap-4 lg:grid-cols-[1.3fr_1fr]">
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>{t("deck.from")}</CardTitle>
            </CardHeader>
            <CardBody className="space-y-4">
              <div>
                <Label htmlFor="book">{t("deck.from")}</Label>
                <Select
                  id="book"
                  value={selectedBookId}
                  onChange={(event) => {
                    setSelectedBookId(event.target.value);
                    setInitialized(false);
                    setSelectedLessons([]);
                  }}
                >
                  {books.data.items.map((book) => (
                    <option key={book.id} value={book.id}>
                      {book.title} — {book.page_count} {t("common.pages")}
                    </option>
                  ))}
                </Select>
              </div>

              <div>
                <div className="mb-2 flex items-center justify-between">
                  <Label className="mb-0">{t("deck.lessons")}</Label>
                  <div className="flex gap-1">
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() => setSelectedLessons(lessons.map((lesson) => lesson.id))}
                    >
                      {t("book.selectAll")}
                    </Button>
                    <Button type="button" size="sm" variant="ghost" onClick={() => setSelectedLessons([])}>
                      {t("common.none")}
                    </Button>
                  </div>
                </div>
                <p className="mb-2 text-[11px] text-muted">{t("deck.lessonsHint")}</p>
                {workspace.isLoading ? (
                  <Skeleton className="h-28" />
                ) : workspace.isError ? (
                  <p className="text-xs text-danger">{errorMessage(workspace.error)}</p>
                ) : lessons.length ? (
                  <div className="max-h-72 space-y-3 overflow-y-auto scroll-thin pe-1">
                    {workspace.data?.chapters.map((chapter) => (
                      <div key={chapter.id}>
                        <p className="mb-1.5 font-display text-xs font-semibold text-ink">{chapter.title}</p>
                        <ul className="space-y-1">
                          {chapter.lessons.map((lesson) => (
                            <li key={lesson.id}>
                              <label className="flex cursor-pointer items-start gap-2.5 rounded-md border border-line px-2.5 py-1.5 hover:bg-elevated">
                                <input
                                  type="checkbox"
                                  className="mt-0.5 h-3.5 w-3.5 accent-[var(--accent)]"
                                  checked={selectedLessons.includes(lesson.id)}
                                  onChange={() => toggleLesson(lesson.id)}
                                />
                                <span className="flex-1 text-xs text-ink">{lesson.title}</span>
                                <span className="shrink-0 text-[10px] text-muted">
                                  {lesson.start_page}–{lesson.end_page}
                                </span>
                              </label>
                            </li>
                          ))}
                        </ul>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-warn">{t("book.noOutline")}</p>
                )}
              </div>
            </CardBody>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{t("deck.settings")}</CardTitle>
            </CardHeader>
            <CardBody className="grid gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <Label htmlFor="title">{t("deck.presentationTitle")}</Label>
                <Input id="title" value={title} onChange={(event) => setTitle(event.target.value)} maxLength={400} required />
              </div>
              <div className="sm:col-span-2">
                <Label htmlFor="subtitle">{t("deck.subtitleField")}</Label>
                <Input id="subtitle" value={subtitle} onChange={(event) => setSubtitle(event.target.value)} maxLength={400} />
              </div>
              <div>
                <Label htmlFor="language">{t("deck.language")}</Label>
                <Select id="language" value={language} onChange={(event) => setLanguage(event.target.value as "ar" | "en")}>
                  <option value="ar">{t("common.arabic")}</option>
                  <option value="en">{t("common.english")}</option>
                </Select>
              </div>
              <div>
                <Label htmlFor="level">{t("deck.level")}</Label>
                <Select id="level" value={level} onChange={(event) => setLevel(event.target.value as (typeof LEVELS)[number])}>
                  {LEVELS.map((value) => (
                    <option key={value} value={value}>
                      {t(`deck.level.${value}`)}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label htmlFor="slides">{t("deck.slideCount")}</Label>
                <Input
                  id="slides"
                  type="number"
                  min={2}
                  max={40}
                  value={slideCount}
                  onChange={(event) => setSlideCount(Math.max(2, Math.min(40, Number(event.target.value) || 2)))}
                />
              </div>
              <div>
                <Label htmlFor="theme">{t("common.theme")}</Label>
                <Select id="theme" value={theme} onChange={(event) => setTheme(event.target.value as Theme)}>
                  {THEMES.map((value) => (
                    <option key={value} value={value}>
                      {t(`deck.theme.${value}`)}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="sm:col-span-2">
                <Label htmlFor="objectives">{t("deck.objectives")}</Label>
                <Textarea
                  id="objectives"
                  value={objectives}
                  onChange={(event) => setObjectives(event.target.value)}
                  rows={3}
                  placeholder={t("deck.objectivesHint")}
                />
                <p className="mt-1 text-[11px] text-muted">{t("deck.objectivesHint")}</p>
              </div>
              <div className="sm:col-span-2">
                <Label htmlFor="instructions">{t("deck.instructions")}</Label>
                <Textarea
                  id="instructions"
                  value={instructions}
                  onChange={(event) => setInstructions(event.target.value)}
                  rows={2}
                  maxLength={2000}
                />
              </div>
              <div>
                <Label htmlFor="professor">{t("deck.professor")}</Label>
                <Input id="professor" value={professor} onChange={(event) => setProfessor(event.target.value)} maxLength={200} />
              </div>
              <div>
                <Label htmlFor="university">{t("deck.university")}</Label>
                <Input id="university" value={university} onChange={(event) => setUniversity(event.target.value)} maxLength={200} />
              </div>
              <div>
                <Label htmlFor="citation">{t("deck.citation")}</Label>
                <Select
                  id="citation"
                  value={citation}
                  onChange={(event) => setCitation(event.target.value as PresentationConfig["citation_style"])}
                >
                  <option value="page">{t("deck.citation.page")}</option>
                  <option value="author_page">{t("deck.citation.author_page")}</option>
                  <option value="footnote">{t("deck.citation.footnote")}</option>
                </Select>
              </div>
              <div className="flex items-end pb-2">
                <label className="flex cursor-pointer items-center gap-2 text-sm text-ink">
                  <input
                    type="checkbox"
                    className="h-4 w-4 accent-[var(--accent)]"
                    checked={includeReferences}
                    onChange={(event) => setIncludeReferences(event.target.checked)}
                  />
                  {t("deck.references")}
                </label>
              </div>
            </CardBody>
          </Card>
        </div>

        <div>
          <Card className="lg:sticky lg:top-6">
            <CardHeader>
              <CardTitle>{t("deck.generate")}</CardTitle>
            </CardHeader>
            <CardBody className="space-y-3">
              <div className="flex items-center justify-between text-sm">
                <span className="text-muted">{t("deck.lessons")}</span>
                <Badge tone="accent">{selectedLessons.length}</Badge>
              </div>
              <div className="flex items-center justify-between text-sm">
                <span className="text-muted">{t("deck.slideCount")}</span>
                <span className="font-medium text-ink">{slideCount}</span>
              </div>
              <FieldError>{formError ?? (create.isError ? errorMessage(create.error) : undefined)}</FieldError>
              <Button type="submit" className="w-full" disabled={create.isPending || selectedLessons.length === 0}>
                {create.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                {create.isPending ? t("deck.generating") : t("deck.generate")}
              </Button>
              <p className="rounded-md bg-elevated px-3 py-2 text-[11px] leading-relaxed text-muted">{t("deck.modeNote")}</p>
              {config.data ? (
                <p className="text-[11px] leading-relaxed text-muted">
                  {config.data.ai_available
                    ? t("deck.aiNote", { provider: config.data.ai_provider })
                    : t("settings.aiNone")}
                </p>
              ) : null}
            </CardBody>
          </Card>
        </div>
      </form>
    </div>
  );
}

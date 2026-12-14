import type {
  AdminOverview,
  AppConfig,
  AuthStatus,
  Book,
  BookList,
  BookPage,
  BookWorkspace,
  ChatPreview,
  Claim,
  Job,
  LoginPayload,
  Outline,
  Presentation,
  PresentationConfig,
  PresentationDetail,
  RegisterPayload,
  SearchHit,
  Slide,
  SlideElement,
  User,
  VerificationReport,
  Version,
} from "@/types";

const BASE = "/api/v1";

export class ApiError extends Error {
  code: string;
  status: number;
  details: Record<string, unknown>;

  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  form?: FormData;
  signal?: AbortSignal;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, form, signal } = options;
  const headers: Record<string, string> = {};
  let payload: BodyInit | undefined;
  if (form) {
    payload = form;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const response = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: payload,
    credentials: "same-origin",
    signal,
  });
  if (response.status === 204) {
    return undefined as T;
  }
  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (!response.ok) {
    const error = (data as { error?: { code?: string; message?: string; details?: Record<string, unknown> } })
      ?.error;
    throw new ApiError(
      response.status,
      error?.code ?? `http_${response.status}`,
      error?.message ?? "The request failed.",
      error?.details ?? {},
    );
  }
  return data as T;
}

function qs(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export interface LoginPayloadLike {
  email: string;
  password: string;
}

export const api = {
  auth: {
    status: () => request<AuthStatus>("/auth/status"),
    login: (payload: LoginPayload) => request<User>("/auth/login", { method: "POST", body: payload }),
    register: (payload: RegisterPayload) =>
      request<User>("/auth/register", { method: "POST", body: payload }),
    logout: () => request<{ message: string }>("/auth/logout", { method: "POST" }),
    me: () => request<User>("/auth/me"),
    updateProfile: (payload: Record<string, unknown>) =>
      request<User>("/auth/profile", { method: "PATCH", body: payload }),
    updateDisplayName: (display_name: string) =>
      request<User>("/auth/display-name", { method: "PATCH", body: { display_name } }),
    changePassword: (current_password: string, new_password: string) =>
      request<{ message: string }>("/auth/password", {
        method: "POST",
        body: { current_password, new_password },
      }),
  },
  config: () => request<AppConfig>("/config"),
  books: {
    list: (params: { q?: string; status?: string; include_archived?: boolean; limit?: number } = {}) =>
      request<BookList>(`/books${qs(params)}`),
    get: (id: string) => request<Book>(`/books/${id}`),
    uploadPdf: (form: FormData) =>
      request<{ book: Book; job_id: string }>("/books", { method: "POST", form }),
    uploadPhotos: (form: FormData) =>
      request<{ book: Book; job_id: string }>("/books/photos", { method: "POST", form }),
    update: (id: string, payload: Partial<Book>) =>
      request<Book>(`/books/${id}`, { method: "PATCH", body: payload }),
    archive: (id: string) => request<Book>(`/books/${id}/archive`, { method: "POST" }),
    unarchive: (id: string) => request<Book>(`/books/${id}/unarchive`, { method: "POST" }),
    remove: (id: string) => request<{ message: string }>(`/books/${id}`, { method: "DELETE" }),
    restore: (id: string) => request<Book>(`/books/${id}/restore`, { method: "POST" }),
    outline: (id: string) => request<Outline>(`/books/${id}/outline`),
    workspace: (id: string) => request<BookWorkspace>(`/books/${id}/workspace`),
    page: (id: string, page: number) => request<BookPage>(`/books/${id}/pages/${page}`),
    correctPage: (id: string, page: number, payload: { text?: string; resolve_review?: boolean; review_note?: string }) =>
      request<BookPage>(`/books/${id}/pages/${page}`, { method: "PATCH", body: payload }),
    search: (id: string, q: string) =>
      request<{ query: string; hits: SearchHit[]; total: number }>(`/books/${id}/search${qs({ q })}`),
    jobs: (id: string) => request<Job[]>(`/books/${id}/jobs`),
    reprocess: (id: string) => request<{ book: Book; job_id: string }>(`/books/${id}/reprocess`, { method: "POST" }),
    addPages: (id: string, form: FormData) =>
      request<{ added: number; total_pages: number; job_id: string }>(`/books/${id}/pages`, {
        method: "POST",
        form,
      }),
    coverUrl: (id: string, bust?: string) => `${BASE}/books/${id}/cover${bust ? `?v=${bust}` : ""}`,
    pageImageUrl: (id: string, page: number, dpi?: number) =>
      `${BASE}/books/${id}/pages/${page}/image${dpi ? `?dpi=${dpi}` : ""}`,
    fileUrl: (id: string) => `${BASE}/books/${id}/file`,
  },
  presentations: {
    list: () => request<Presentation[]>("/presentations"),
    get: (id: string) => request<PresentationDetail>(`/presentations/${id}`),
    create: (config: PresentationConfig) =>
      request<Presentation>("/presentations", { method: "POST", body: config }),
    remove: (id: string) => request<{ message: string }>(`/presentations/${id}`, { method: "DELETE" }),
    updateTheme: (id: string, theme: string) =>
      request<Presentation>(`/presentations/${id}/theme`, { method: "PATCH", body: { theme } }),
    verification: (id: string) => request<VerificationReport>(`/presentations/${id}/verification`),
    resolveClaim: (id: string, claimId: string, payload: { resolution: string; note?: string; new_text?: string | null }) =>
      request<Claim>(`/presentations/${id}/claims/${claimId}/resolve`, { method: "POST", body: payload }),
    linkEvidence: (id: string, claimId: string, block_id: string) =>
      request<Claim>(`/presentations/${id}/claims/${claimId}/evidence`, {
        method: "POST",
        body: { block_id },
      }),
    updateSlide: (id: string, slideId: string, payload: { title?: string; elements?: SlideElement[]; notes?: string; layout?: string }) =>
      request<PresentationDetail>(`/presentations/${id}/slides/${slideId}`, {
        method: "PATCH",
        body: payload,
      }),
    addSlide: (id: string, payload: { after_index: number; title: string; layout?: string }) =>
      request<PresentationDetail>(`/presentations/${id}/slides`, { method: "POST", body: payload }),
    deleteSlide: (id: string, slideId: string) =>
      request<PresentationDetail>(`/presentations/${id}/slides/${slideId}`, { method: "DELETE" }),
    reorder: (id: string, slide_ids: string[]) =>
      request<PresentationDetail>(`/presentations/${id}/reorder`, { method: "POST", body: { slide_ids } }),
    versions: (id: string) => request<Version[]>(`/presentations/${id}/versions`),
    restore: (id: string, versionId: string) =>
      request<PresentationDetail>(`/presentations/${id}/versions/${versionId}/restore`, { method: "POST" }),
    chatPreview: (id: string, instruction: string, slideId?: string) =>
      request<ChatPreview>(`/presentations/${id}/chat/preview`, {
        method: "POST",
        body: { instruction, slide_id: slideId ?? null },
      }),
    chatApply: (id: string, instruction: string, slides: Slide[]) =>
      request<PresentationDetail>(`/presentations/${id}/chat/apply`, {
        method: "POST",
        body: { instruction, slides },
      }),
    exportUrl: (id: string) => `${BASE}/presentations/${id}/export/pptx`,
    sourcePdfUrl: (id: string, pages?: number[]) =>
      `${BASE}/presentations/${id}/export/source-pdf${pages?.length ? `?pages=${pages.join(",")}` : ""}`,
  },
  admin: {
    overview: () => request<AdminOverview>("/admin/overview"),
    retryJob: (jobId: string) => request<{ message: string }>(`/admin/jobs/${jobId}/retry`, { method: "POST" }),
    toggleUser: (userId: string) =>
      request<{ message: string; is_active: boolean }>(`/admin/users/${userId}/toggle-active`, {
        method: "POST",
      }),
  },
};

export function download(url: string, filename?: string): void {
  const link = document.createElement("a");
  link.href = url;
  if (filename) link.download = filename;
  link.rel = "noopener";
  document.body.appendChild(link);
  link.click();
  link.remove();
}

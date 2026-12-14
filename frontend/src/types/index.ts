export type Locale = "ar" | "en";

export interface Profile {
  academic_title: string;
  institution: string;
  department: string;
  preferred_language: Locale;
  bio: string;
}

export interface User {
  id: string;
  email: string;
  display_name: string;
  role: "user" | "admin" | "owner";
  is_active: boolean;
  profile: Profile | null;
  workspace_id: string;
  workspace_name: string;
}

export interface AuthStatus {
  authenticated: boolean;
  user: User | null;
  google_oauth_enabled: boolean;
  registration_enabled: boolean;
  ai_provider: string;
  ocr_available: boolean;
}

export interface AppConfig {
  ai_provider: string;
  ai_available: boolean;
  ai_model: string;
  ocr_available: boolean;
  ocr_provider: string;
  google_oauth_enabled: boolean;
  registration_enabled: boolean;
  max_pdf_mb: number;
  max_image_mb: number;
  themes: string[];
}

export type BookStatus =
  | "pending"
  | "queued"
  | "processing"
  | "ready"
  | "needs_review"
  | "failed";

export interface Book {
  id: string;
  title: string;
  author: string;
  edition: string;
  subject: string;
  language: string;
  description: string;
  source_kind: "pdf" | "photos";
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  page_count: number;
  status: BookStatus;
  status_detail: string;
  archived_at: string | null;
  has_cover: boolean;
  created_at: string;
  updated_at: string;
  sha256?: string;
  pipeline_version?: string;
}

export interface BookList {
  items: Book[];
  total: number;
  limit: number;
  offset: number;
}

export interface ContentBlock {
  id: string;
  page_id: string;
  page_number: number;
  block_type: "heading" | "paragraph" | "list_item" | "table" | "figure" | string;
  text: string;
  language: string;
  confidence: number;
  bbox: string;
  order_index: number;
  needs_review: boolean;
  data: string;
}

export interface BookPage {
  id: string;
  page_number: number;
  width: number;
  height: number;
  language: string;
  extraction_method: string;
  confidence: number;
  needs_review: boolean;
  review_reason: string;
  char_count: number;
  ocr_confidence: number | null;
  raw_text: string;
  raw_text_original: string;
  ocr_candidate: boolean;
  ocr_candidate_reason: string;
  ocr_text: string;
  ocr_state: string;
  corrected_by: string | null;
  corrected_at: string | null;
  blocks: ContentBlock[];
}

export interface Lesson {
  id: string;
  chapter_id: string;
  title: string;
  order_index: number;
  start_page: number;
  end_page: number;
}

export interface Chapter {
  id: string;
  title: string;
  order_index: number;
  start_page: number;
  end_page: number;
  lessons: Lesson[];
}

export interface Outline {
  chapters: Chapter[];
  page_count: number;
}

export interface Job {
  id: string;
  job_type: string;
  status: "queued" | "processing" | "completed" | "failed" | "needs_review";
  stage: string;
  progress: number;
  attempts: number;
  max_attempts: number;
  error_code: string;
  error_message: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  result: string;
}

export interface BookWorkspace {
  book: Book;
  chapters: Chapter[];
  needs_review_pages: number[];
  jobs: Job[];
}

export type ClaimStatus =
  | "verified"
  | "partially_supported"
  | "unsupported"
  | "conflicting"
  | "needs_human_review";

export interface VerificationSummary {
  total: number;
  verified: number;
  partially_supported: number;
  unsupported: number;
  conflicting: number;
  needs_human_review: number;
  blocking: number;
  export_allowed: boolean;
}

export interface SourceRef {
  book_id: string;
  page_number: number;
  block_id?: string | null;
  snippet: string;
}

export type SlideLayout =
  | "title"
  | "title_content"
  | "bullets"
  | "two_column"
  | "comparison"
  | "quote"
  | "section"
  | "image_side"
  | "references";

export interface SlideElement {
  id: string;
  type: "heading" | "text" | "bullets" | "table" | "image" | "quote" | "caption";
  text: string;
  items: string[];
  table: { headers: string[]; rows: string[][] } | null;
  image_url: string;
  asset_id: string | null;
  attribution: string;
  level: number;
  x: number;
  y: number;
  w: number;
  h: number;
  align: "start" | "center" | "end";
  claim_ids: string[];
  claim_exempt: boolean;
}

export interface Slide {
  id: string;
  order_index: number;
  layout: SlideLayout;
  title: string;
  elements: SlideElement[];
  notes: string;
  sources: SourceRef[];
  claim_ids: string[];
  is_title_slide: boolean;
}

export interface Presentation {
  id: string;
  title: string;
  subtitle: string;
  language: Locale;
  academic_level: string;
  theme: "academic_classic" | "modern_minimal" | "scientific_visual";
  professor_name: string;
  university_name: string;
  generation_mode: string;
  status: string;
  book_id: string | null;
  slide_count: number;
  created_at: string;
  updated_at: string;
  verification_summary: VerificationSummary | null;
}

export interface PresentationDetail extends Presentation {
  slides: Slide[];
  config: Record<string, unknown>;
}

export interface Claim {
  id: string;
  slide_id: string;
  text: string;
  origin: string;
  element_id: string;
  status: ClaimStatus;
  explanation: string;
  evidence_text: string;
  source_pages: number[];
  method: string;
  checked_at: string | null;
  resolution: string;
  resolution_note: string;
}

export interface VerificationReport {
  presentation_id: string;
  summary: VerificationSummary;
  claims: Claim[];
  generated_at: string;
  book_title: string;
}

export interface Version {
  id: string;
  version: number;
  note: string;
  created_at: string;
}

export interface ChatPreview {
  instruction: string;
  provider: string;
  available: boolean;
  message: string;
  preview_slides: Slide[];
  changed_slide_ids: string[];
}

export interface PresentationConfig {
  title: string;
  subtitle: string;
  language: Locale;
  academic_level: "undergraduate" | "graduate" | "postgraduate" | "professional";
  slide_count: number;
  theme: "academic_classic" | "modern_minimal" | "scientific_visual";
  learning_objectives: string[];
  additional_instructions: string;
  professor_name: string;
  university_name: string;
  citation_style: "page" | "author_page" | "footnote";
  lesson_ids: string[];
  include_references_slide: boolean;
}

export interface SearchHit {
  block_id: string;
  page_number: number;
  snippet: string;
  block_type: string;
}

export interface AdminUserRow {
  id: string;
  email: string;
  display_name: string;
  role: string;
  is_active: boolean;
  book_count: number;
  created_at: string;
  last_login_at: string | null;
}

export interface AdminJobRow {
  id: string;
  job_type: string;
  status: string;
  stage: string;
  progress: number;
  attempts: number;
  error_code: string;
  error_message: string;
  book_title: string;
  created_at: string;
  finished_at: string | null;
}

export interface AdminOverview {
  users: AdminUserRow[];
  jobs: AdminJobRow[];
  storage: {
    originals_bytes: number;
    page_images_bytes: number;
    assets_bytes: number;
    exports_bytes: number;
    book_count: number;
    presentation_count: number;
  };
  audit_events: Array<{
    id: string;
    action: string;
    target_type: string;
    target_id: string;
    created_at: string;
    meta: Record<string, unknown>;
  }>;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface RegisterPayload {
  email: string;
  password: string;
  display_name: string;
  locale: Locale;
}

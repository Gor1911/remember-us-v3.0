// ─── API Envelope ─────────────────────────────────────────────────────────────

export interface ApiOk<T> {
  success: true;
  data: T;
}

export interface ApiError {
  success: false;
  error: string;
  code: string;
}

export type ApiResponse<T> = ApiOk<T> | ApiError;

// ─── User ─────────────────────────────────────────────────────────────────────

export type UserRole = 'owner' | 'admin' | 'curator' | 'guest';

export interface User {
  id: string;
  email: string;
  display_name: string;
  role: UserRole;
  created_at: string;
  terms_accepted_at?: string | null;
  terms_version?: string;
}

// ─── Memorial Page ─────────────────────────────────────────────────────────────

export type PackageType = 'standard' | 'premium';
export type PortraitStatus = 'none' | 'pending' | 'processing' | 'done' | 'failed';

export type PaymentIssue = 'refunded' | 'disputed' | 'dispute_lost';

export type PageState = 'draft' | 'moderation' | 'active';
export type PageType  = 'civilian' | 'military';

export interface PageOwner {
  id: string;
  /** Present only in authenticated list responses. */
  email?: string;
  display_name: string;
  role: UserRole;
}

export interface TimelineEntry {
  id: string;
  year: number;
  title: string;
  description: string;
  order: number;
}

export interface MilitaryAward {
  id: string;
  name: string;
  description: string;
  awarded_date: string | null;
  model_3d_url: string | null;
  order: number;
}

export interface MediaFile {
  id: string;
  media_type: 'portrait' | 'photo' | 'video' | 'document' | 'model_3d' | 'living_portrait' | 'animation_source';
  file_url: string;
  original_filename: string;
  is_primary_portrait: boolean;
  caption: string;
  alt_text: string;
  order: number;
}

/**
 * The photo the Living Portrait is made from (owner/admin only). `media_type` says where it comes
 * from: the main photo, a gallery photo, or a photo uploaded only for the portrait.
 */
export interface AnimationSource {
  id: string;
  media_type: 'portrait' | 'photo' | 'animation_source';
  file_url: string;
}

export interface QrCode {
  id: string;
  qr_url: string;
  scan_count: number;
  last_scanned_at: string | null;
}

export interface MemorialPageListItem {
  id: string;
  slug: string;
  page_type: PageType;
  state: PageState;
  first_name: string;
  last_name: string;
  birth_date: string | null;
  death_date: string | null;
  /** Absent for guests. */
  owner?: PageOwner;
  primary_portrait: string | null;
  /** Admin rejection note — present only if the API exposes it. */
  moderation_note?: string;
  created_at: string;
  // Owner/admin only (absent for guests)
  is_paid?: boolean;
  package_type?: PackageType | '';
  paid_at?: string | null;
  portrait_animation_status?: PortraitStatus;
  /**
   * The photo to animate, or the main photo when none was chosen. Detail: owner/admin.
   * List: admins, Premium memorials only.
   */
  animation_source?: AnimationSource | null;
  hidden?: boolean;
  hidden_reason?: string;
  /** Owner/admin only: an approved version exists, so guests keep seeing it while edits are reviewed. */
  has_published_version?: boolean;
  /** Owner/admin only: grows with every content edit; an approval names the version reviewed. */
  content_version?: number;
  /** Admins only, in lists: a refund or dispute to decide on. */
  payment_issue?: PaymentIssue | null;
}

export interface MemorialPageDetail extends MemorialPageListItem {
  full_name: string;
  biography: string;
  military_rank: string | null;
  military_branch: string | null;
  service_start: string | null;
  service_end: string | null;
  /** Signed URL of the living portrait video; non-null only when status is 'done'. */
  portrait_animated_url: string | null;
  approved_at: string | null;
  memorial_url: string;
  timeline_entries: TimelineEntry[];
  military_awards: MilitaryAward[];
  media_files: MediaFile[];
  qr_code: QrCode | null;
  updated_at: string;
}

// ─── Request bodies ────────────────────────────────────────────────────────────

export interface RegisterPayload {
  email: string;
  password: string;
  display_name: string;
  accept_terms: boolean;
}

export interface CreatePagePayload {
  page_type: PageType;
  first_name: string;
  last_name: string;
  /** Required on create, at least 20 characters after trimming. */
  biography: string;
  birth_date?: string;
  death_date?: string;
  military_rank?: string;
  military_branch?: string;
  service_start?: string;
  service_end?: string;
  /** When present, replaces all timeline entries; order = position in the list. */
  timeline_entries?: TimelineEntryPayload[];
  /** When present, replaces all awards; order = position in the list. */
  military_awards?: MilitaryAwardPayload[];
}

export interface TimelineEntryPayload {
  year: number;
  title: string;
  description: string;
}

export interface MilitaryAwardPayload {
  name: string;
  description: string;
  awarded_date: string | null;
}

export type UpdatePagePayload = Partial<Omit<CreatePagePayload, 'page_type'>>;

// ─── Access: shareable link + QR (two keys) ────────────────────────────────────

export interface PageAccessQr {
  exists: boolean;
  is_active: boolean;
  /** URL encoded in the QR image (`/q/<token>`). */
  qr_target_url: string | null;
  /** Signed PNG preview URL. */
  image_url: string | null;
  scan_count: number;
  last_scanned_at: string | null;
  /** A QR made before two-key access may encode the web link — resetting the link would break it. */
  legacy_link_qr: boolean;
}

export interface PageAccess {
  memorial_url: string;
  qr: PageAccessQr;
  /** Present after rotate-link. */
  slug?: string;
}

// ─── Payments ──────────────────────────────────────────────────────────────────

export interface Plan {
  id: PackageType;
  name: string;
  amount_cents: number;
  currency: string;
  available: boolean;
}

export type PaymentStatus = 'pending' | 'paid' | 'failed' | 'expired' | 'refunded';

export interface PaymentSessionStatus {
  status: PaymentStatus;
  package: PackageType;
  page: { slug: string; state: PageState; first_name: string; last_name: string };
}

// ─── Reports (complaints) ──────────────────────────────────────────────────────

export type ReportCategory = 'inappropriate' | 'privacy' | 'copyright' | 'impersonation' | 'other';
export type ReportStatus = 'open' | 'resolved' | 'dismissed';

export interface ReportPayload {
  category: ReportCategory;
  message: string;
  contact_email?: string;
}

export interface Report {
  id: string;
  category: ReportCategory;
  message: string;
  contact_email: string;
  status: ReportStatus;
  created_at: string;
  resolution_note: string;
  page: { slug: string; first_name: string; last_name: string; state: PageState; hidden: boolean };
}

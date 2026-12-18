export interface SourceRef {
  id: string;
  title: string;
  url: string | null;
  page: number | null;
  source_type: string;
  fetched_at: string | null;
  stale: boolean;
}

export type ReplyType =
  | "chat"
  | "answer"
  | "clarify"
  | "fallback_menu"
  | "not_found"
  | "out_of_scope"
  | "form_assist";

export interface FormRef {
  form_id: string;
  service_key: string;
  title: string;
  subtitle: string;
  is_official_govt_pdf: boolean;
  fillable: boolean;
  template_ref: string;
  source_url: string;
  blank_pdf_url: string;
}

export interface FormFieldItem {
  key: string;
  label: string;
  label_kn?: string;
  field_type: "text" | "date" | "select" | "textarea" | "tel" | "email" | "number";
  required: boolean;
  placeholder: string;
  options: string[];
  section?: string;
}

export interface AssistStateMeta {
  mode: "form" | "letter";
  service: string;
  form_id: string | null;
  title: string;
  fields: FormFieldItem[];
  missing_required: string[];
  ready: boolean;
}

export interface ChatApiResponse {
  reply: string;
  type: ReplyType;
  service: string | null;
  options: string[];
  sources: SourceRef[];
  forms?: FormRef[];
  assist_prompt?: string | null;
  assist_state?: AssistStateMeta | null;
  assist_draft_updates?: Record<string, string>;
  speech_text?: string | null;
  speech_lang?: string | null;
  audio_base64?: string | null;
  audio_mime_type?: string | null;
  tts_provider?: string | null;
}

export interface ServiceItem {
  key: string;
  label: string;
  department_name: string | null;
  department_contact: string | null;
  required_slots: string[];
  description: string | null;
}

export interface SessionTurn {
  role: "user" | "assistant";
  text: string;
}

export interface SessionData {
  id: string;
  turns: SessionTurn[];
  active_service: string | null;
  pending: { question: string; options: string[] } | null;
}

const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "/api";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(
    () => controller.abort(new Error("Request timed out. Please try again.")),
    90_000
  );
  try {
    const resp = await fetch(`${API_BASE}${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
    });
    if (!resp.ok) {
      const detail = await resp.text().catch(() => "");
      throw new Error(`HTTP ${resp.status}: ${detail || resp.statusText}`);
    }
    return (await resp.json()) as T;
  } finally {
    window.clearTimeout(timeoutId);
  }
}

export function fetchServices(): Promise<{ services: ServiceItem[] }> {
  return requestJson("/services");
}

export function sendChat(
  sessionId: string,
  message: string,
  includeAudio = false,
  language?: string,
  cloudAudio = false
): Promise<ChatApiResponse> {
  return requestJson("/chat", {
    method: "POST",
    body: JSON.stringify({
      session_id: sessionId,
      message,
      include_audio: includeAudio,
      cloud_tts: cloudAudio,
      language,
    }),
  });
}

export function fetchSession(sessionId: string): Promise<SessionData> {
  return requestJson(`/sessions/${encodeURIComponent(sessionId)}`);
}

export function deleteSession(sessionId: string): Promise<{ status: string; deleted: boolean }> {
  return requestJson(`/sessions/${encodeURIComponent(sessionId)}`, {
    method: "DELETE",
  });
}

export interface VoiceChatApiResponse extends ChatApiResponse {
  transcript: string;
  detected_language: string;
  stt_provider: string;
  speech_text: string;
  speech_lang: string;
  audio_base64: string | null;
  audio_mime_type: string | null;
  tts_provider: string;
}

export interface VoiceTtsApiResponse {
  speech_text: string;
  speech_lang: string;
  audio_base64: string | null;
  audio_mime_type: string | null;
  tts_provider: string;
}

export function transcribeVoice(params: {
  sessionId: string;
  audioBase64: string;
  mimeType: string;
  language?: string;
}): Promise<{ transcript: string; language: string; provider: string }> {
  return requestJson("/voice/transcribe", {
    method: "POST",
    body: JSON.stringify({
      session_id: params.sessionId,
      audio_base64: params.audioBase64,
      mime_type: params.mimeType,
      language: params.language,
      synthesize_audio: false,
    }),
  });
}

export function sendVoiceChat(params: {
  sessionId: string;
  audioBase64: string;
  mimeType: string;
  language?: string;
}): Promise<VoiceChatApiResponse> {
  return requestJson("/voice/chat", {
    method: "POST",
    body: JSON.stringify({
      session_id: params.sessionId,
      audio_base64: params.audioBase64,
      mime_type: params.mimeType,
      language: params.language,
      synthesize_audio: true,
    }),
  });
}

export interface LetterQuestion {
  key: string;
  label: string;
}

export interface LetterSpecItem {
  service_key: string;
  label: string;
  label_kn: string;
  recipient_title: string;
  recipient_address: string;
  template_ref: string;
  request_types: string[];
  enclosures: string[];
  fields: FormFieldItem[];
}

export interface FormCatalogItem extends FormRef {
  title_kn: string;
  subtitle_kn: string;
  enclosures: string[];
  fields: FormFieldItem[];
}

export interface FormsCatalogResponse {
  forms: FormCatalogItem[];
  letters: Record<string, LetterSpecItem>;
}

export interface LetterRequestPayload {
  full_name: string;
  address: string;
  phone?: string;
  email?: string;
  place?: string;
  letter_date?: string;
  service_key: string;
  reason?: string;
  language?: string;
  extra_details?: Record<string, string>;
  letter_text?: string;
  use_ai_polish?: boolean;
}

export function fetchFormsCatalog(): Promise<FormsCatalogResponse> {
  return requestJson("/forms");
}

function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function fetchPdfAndDownload(
  path: string,
  fallbackFilename: string,
  init?: RequestInit
): Promise<void> {
  const resp = await fetch(`${API_BASE}${path}`, init);
  if (!resp.ok) {
    const detail = await resp.text().catch(() => "");
    throw new Error(`HTTP ${resp.status}: ${detail || resp.statusText}`);
  }
  const cd = resp.headers.get("Content-Disposition") ?? "";
  const match = cd.match(/filename="?([^"]+)"?/i);
  const filename = match?.[1] || fallbackFilename;
  const blob = await resp.blob();
  triggerBlobDownload(blob, filename);
}

export function downloadBlankFormPdf(formId: string, language = "en"): Promise<void> {
  return fetchPdfAndDownload(
    `/forms/${encodeURIComponent(formId)}/blank?language=${encodeURIComponent(language)}`,
    `${formId}_official_blank.pdf`
  );
}

export function downloadFilledFormPdf(
  formId: string,
  values: Record<string, string>,
  language = "en"
): Promise<void> {
  return fetchPdfAndDownload(`/forms/${encodeURIComponent(formId)}/fill`, `${formId}_filled_draft.pdf`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ values, language }),
  });
}

export function generateApplicationLetter(params: LetterRequestPayload): Promise<{
  status: "needs_info" | "done";
  questions?: LetterQuestion[];
  letter_text?: string;
  template_ref?: string;
  recipient?: string;
  enclosures?: string[];
}> {
  return requestJson("/letter/generate", {
    method: "POST",
    body: JSON.stringify(params),
  });
}

export function downloadLetterPdf(params: LetterRequestPayload): Promise<void> {
  return fetchPdfAndDownload(
    "/letter/pdf",
    `${params.service_key || "mcc"}_application_letter.pdf`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params),
    }
  );
}

export function synthesizeSpeech(params: {
  text: string;
  type: ReplyType;
  language?: string;
}): Promise<VoiceTtsApiResponse> {
  return requestJson("/voice/tts", {
    method: "POST",
    body: JSON.stringify(params),
  });
}

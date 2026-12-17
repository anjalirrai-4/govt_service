import { useCallback, useEffect, useRef, useState } from "react";
import { AlertCircle, Mic, WifiOff } from "lucide-react";
import {
  deleteSession,
  fetchSession,
  fetchServices,
  sendChat,
  transcribeVoice,
  type AssistStateMeta,
  type ChatApiResponse,
  type FormRef,
  type ReplyType,
  type ServiceItem,
  type SourceRef,
} from "./api/client";
import { ClarifyPrompt } from "./components/ClarifyPrompt";
import { Composer } from "./components/Composer";
import { EmptyState } from "./components/EmptyState";
import { FormAssistMessage } from "./components/FormAssistMessage";
import { HeaderBar } from "./components/HeaderBar";
import { MobileServicesDrawer } from "./components/MobileServicesDrawer";
import { ServiceSheetMessage } from "./components/ServiceSheetMessage";
import { ServiceSidebar, type ChatHistoryItem } from "./components/ServiceSidebar";
import { LetterGeneratorModal } from "./components/LetterGeneratorModal";
import { useSpeechPlayback } from "./hooks/useSpeechPlayback";
import { useVoiceRecorder, type RecordedAudio, type VoiceStopResult } from "./hooks/useVoiceRecorder";
import { UI_STRINGS, type UiLang } from "./i18n";

function toInstantSpeechText(reply: string): string {
  const body = reply.split(/\*\*(?:Sources|ಮೂಲಗಳು)\*\*/)[0] ?? reply;
  return body
    .replace(/https?:\/\/[^\s)\]]+/g, "the link shown on screen")
    .replace(/\[\d+\]/g, "")
    .replace(/\*\*/g, "")
    .replace(/\bRs\.?\s*(\d[\d,]*(?:\.\d+)?)/gi, "$1 rupees")
    .replace(/₹\s*(\d[\d,]*(?:\.\d+)?)/g, "$1 rupees")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 380);
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  isVoice?: boolean;
  type?: ReplyType;
  options?: string[];
  sources?: SourceRef[];
  forms?: FormRef[];
  assistPrompt?: string | null;
  assistState?: AssistStateMeta | null;
  speechText?: string;
  speechLang?: string;
  audioBase64?: string | null;
  audioMimeType?: string | null;
}

const SESSION_KEY = "mcc_session_id";
const LANG_KEY = "mcc_ui_lang";
const AUTO_SPEAK_KEY = "mcc_auto_speak";

function getOrCreateSessionId(): string {
  const existing = localStorage.getItem(SESSION_KEY);
  if (existing) return existing;
  const fresh =
    typeof crypto !== "undefined" && crypto.randomUUID
      ? crypto.randomUUID()
      : `sess-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  localStorage.setItem(SESSION_KEY, fresh);
  return fresh;
}

function getInitialLang(): UiLang {
  const saved = localStorage.getItem(LANG_KEY);
  return saved === "kn" ? "kn" : "en";
}

function getInitialAutoSpeak(): boolean {
  const saved = localStorage.getItem(AUTO_SPEAK_KEY);
  return saved === null ? true : saved === "true";
}

function inferRestoredType(text: string): ReplyType {
  if (/^\*\*.+\*\*/.test(text.trim())) return "answer";
  if (/couldn't find verified|ಪರಿಶೀಲಿಸಿದ ಅಧಿಕೃತ ಮಾಹಿತಿ/i.test(text)) return "not_found";
  if (/\n\d+\.\s+/.test(text)) return "clarify";
  return "chat";
}

export function App() {
  const [lang, setLang] = useState<UiLang>(getInitialLang);
  const [autoSpeak, setAutoSpeak] = useState<boolean>(getInitialAutoSpeak);
  const [sessionId, setSessionId] = useState<string>(getOrCreateSessionId);
  const [services, setServices] = useState<ServiceItem[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [lastFailedText, setLastFailedText] = useState<string | null>(null);
  const [offline, setOffline] = useState<boolean>(
    typeof navigator !== "undefined" ? !navigator.onLine : false
  );
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [letterModalOpen, setLetterModalOpen] = useState(false);
  const [liveAnnouncement, setLiveAnnouncement] = useState("");
  const [voiceDraft, setVoiceDraft] = useState<string | null>(null);
  const [assistDraftValues, setAssistDraftValues] = useState<Record<string, string>>({});
  const [chatHistory, setChatHistory] = useState<ChatHistoryItem[]>(() => {
    try {
      const raw = localStorage.getItem("mcc_chat_history");
      return raw ? (JSON.parse(raw) as ChatHistoryItem[]) : [];
    } catch {
      return [];
    }
  });

  useEffect(() => {
    const firstUser = messages.find((m) => m.role === "user");
    if (!firstUser) return;
    const title = firstUser.text.trim().slice(0, 42) + (firstUser.text.trim().length > 42 ? "…" : "");
    setChatHistory((prev) => {
      const filtered = prev.filter((c) => c.id !== sessionId);
      const next = [{ id: sessionId, title }, ...filtered].slice(0, 20);
      try {
        localStorage.setItem("mcc_chat_history", JSON.stringify(next));
      } catch {
        // ignore storage quota errors
      }
      return next;
    });
  }, [messages, sessionId]);
  const mainRef = useRef<HTMLElement>(null);

  const strings = UI_STRINGS[lang];
  const playback = useSpeechPlayback();

  useEffect(() => {
    document.documentElement.lang = lang;
    localStorage.setItem(LANG_KEY, lang);
  }, [lang]);

  useEffect(() => {
    localStorage.setItem(AUTO_SPEAK_KEY, String(autoSpeak));
  }, [autoSpeak]);

  useEffect(() => {
    const onOnline = () => setOffline(false);
    const onOffline = () => setOffline(true);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetchServices()
      .then((res) => {
        if (!cancelled) setServices(res.services);
      })
      .catch(() => {
        // Keep empty service list if backend temporarily unavailable
      });

    fetchSession(sessionId)
      .then((sess) => {
        if (cancelled || sess.turns.length === 0) return;
        const restored: ChatMessage[] = sess.turns.map((turn, idx) => {
          const isLast = idx === sess.turns.length - 1;
          const inferredType =
            turn.role === "assistant" ? inferRestoredType(turn.text) : undefined;
          return {
            id: `restored-${idx}`,
            role: turn.role,
            text: turn.text,
            type: inferredType,
            options:
              isLast && turn.role === "assistant" && sess.pending
                ? sess.pending.options
                : [],
            sources: [],
          };
        });
        setMessages(restored);
      })
      .catch(() => {
        // Fresh session if load fails
      });

    return () => {
      cancelled = true;
    };
  }, [sessionId]);

  useEffect(() => {
    if (messages.length > 0 || loading || transcribing || errorMsg) {
      const el = mainRef.current;
      if (el) {
        el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
      }
    }
  }, [messages, loading, transcribing, errorMsg]);

  const speakMessage = useCallback(
    (msg: ChatMessage) => {
      if (playback.playingId === msg.id) {
        playback.stop();
        return;
      }
      const cleanSpeech = msg.speechText || toInstantSpeechText(msg.text);
      const hasKannada = /[\u0C80-\u0CFF]/.test(cleanSpeech);
      playback.play({
        id: msg.id,
        speechText: cleanSpeech,
        speechLang: msg.speechLang ?? (hasKannada || lang === "kn" ? "kn-IN" : "en-IN"),
        audioBase64: msg.audioBase64,
        audioMimeType: msg.audioMimeType,
      });
    },
    [lang, playback]
  );

  const handleSend = useCallback(
    async (text: string, isRetry = false, isVoice = false) => {
      const clean = text.trim();
      if (!clean || loading) return;

      playback.stop();
      setErrorMsg(null);
      setLastFailedText(null);
      if (!isRetry) {
        const userMsg: ChatMessage = {
          id: `u-${Date.now()}`,
          role: "user",
          text: clean,
          isVoice,
        };
        setMessages((prev) => [...prev, userMsg]);
      }

      setLoading(true);
      try {
        const resp: ChatApiResponse = await sendChat(sessionId, clean, autoSpeak, lang, false);
        if (resp.assist_draft_updates && Object.keys(resp.assist_draft_updates).length > 0) {
          setAssistDraftValues((prev) => ({ ...prev, ...resp.assist_draft_updates }));
        } else if (
          resp.type === "form_assist" &&
          resp.assist_state &&
          resp.assist_state.missing_required.length ===
            resp.assist_state.fields.filter((f) => f.required).length
        ) {
          // Fresh form/letter assist session: reset previous form values
          setAssistDraftValues({});
        }
        const assistantMsg: ChatMessage = {
          id: `a-${Date.now()}`,
          role: "assistant",
          text: resp.reply,
          type: resp.type,
          options: resp.options,
          sources: resp.sources,
          forms: resp.forms ?? [],
          assistPrompt: resp.assist_prompt ?? null,
          assistState: resp.assist_state ?? null,
          speechText: resp.speech_text ?? undefined,
          speechLang: resp.speech_lang ?? undefined,
          audioBase64: resp.audio_base64 ?? null,
          audioMimeType: resp.audio_mime_type ?? null,
        };
        setMessages((prev) => [...prev, assistantMsg]);
        setLiveAnnouncement(strings.newAnswerAnnouncement);
        if (autoSpeak) {
          speakMessage(assistantMsg);
        }
      } catch (err) {
        setLastFailedText(clean);
        setErrorMsg(err instanceof Error ? err.message : strings.errorBody);
      } finally {
        setLoading(false);
      }
    },
    [
      autoSpeak,
      lang,
      loading,
      playback,
      sessionId,
      speakMessage,
      strings.errorBody,
      strings.newAnswerAnnouncement,
    ]
  );

  const submitAudio = useCallback(
    async (audio: RecordedAudio) => {
      setErrorMsg(null);
      setLastFailedText(null);
      setTranscribing(true);
      setLoading(true);
      try {
        const resp = await transcribeVoice({
          sessionId,
          audioBase64: audio.base64,
          mimeType: audio.mimeType,
          language: lang === "kn" ? "kn" : undefined,
        });
        setTranscribing(false);
        setLoading(false);
        if (resp.transcript.trim()) {
          await handleSend(resp.transcript, false, true);
        }
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : strings.errorBody);
        setTranscribing(false);
        setLoading(false);
      }
    },
    [handleSend, lang, sessionId, strings.errorBody]
  );

  const handleVoiceResult = useCallback(
    async (res: VoiceStopResult | null) => {
      if (!res) return;
      if (res.transcript && res.transcript.trim()) {
        await handleSend(res.transcript, false, true);
      } else if (res.audio) {
        await submitAudio(res.audio);
      }
    },
    [handleSend, submitAudio]
  );

  const recorder = useVoiceRecorder((autoRes) => {
    void handleVoiceResult(autoRes);
  });

  const handleToggleVoice = useCallback(async () => {
    playback.stop();
    if (recorder.recording) {
      const res = await recorder.stopRecording();
      await handleVoiceResult(res);
    } else {
      await recorder.startRecording(lang);
    }
  }, [handleVoiceResult, lang, playback, recorder]);

  const handleNewChat = useCallback(async () => {
    playback.stop();
    const fresh =
      typeof crypto !== "undefined" && crypto.randomUUID
        ? crypto.randomUUID()
        : `sess-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    localStorage.setItem(SESSION_KEY, fresh);
    setMessages([]);
    setAssistDraftValues({});
    setErrorMsg(null);
    setLastFailedText(null);
    recorder.clearMicError();
    setSessionId(fresh);
  }, [playback, recorder]);

  const handleSelectChat = useCallback(
    (id: string) => {
      if (id === sessionId || loading) return;
      playback.stop();
      localStorage.setItem(SESSION_KEY, id);
      setMessages([]);
      setAssistDraftValues({});
      setErrorMsg(null);
      setLastFailedText(null);
      recorder.clearMicError();
      setSessionId(id);
    },
    [loading, playback, recorder, sessionId]
  );

  const handleDeleteChat = useCallback(
    (id: string) => {
      setChatHistory((prev) => {
        const next = prev.filter((c) => c.id !== id);
        try {
          localStorage.setItem("mcc_chat_history", JSON.stringify(next));
        } catch {
          // ignore storage errors
        }
        return next;
      });
      void deleteSession(id).catch(() => { });
      if (id === sessionId) {
        void handleNewChat();
      }
    },
    [handleNewChat, sessionId]
  );

  const handleSelectService = useCallback(
    (svc: ServiceItem) => {
      void handleSend(svc.label);
    },
    [handleSend]
  );

  return (
    <div className="bg-civic-gradient fixed inset-0 flex w-full overflow-hidden text-ink">
      <ServiceSidebar
        services={services}
        strings={strings}
        onSelectService={handleSelectService}
        onNewChat={() => void handleNewChat()}
        disabled={loading}
        chatHistory={chatHistory}
        activeSessionId={sessionId}
        onSelectChat={handleSelectChat}
        onDeleteChat={handleDeleteChat}
      />

      <MobileServicesDrawer
        open={mobileMenuOpen}
        onClose={() => setMobileMenuOpen(false)}
        services={services}
        strings={strings}
        onSelectService={handleSelectService}
      />

      <div className="flex h-full min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
        <HeaderBar
          strings={strings}
          lang={lang}
          onLangChange={setLang}
          autoSpeak={autoSpeak}
          onToggleAutoSpeak={() => {
            if (autoSpeak) playback.stop();
            setAutoSpeak((v) => !v);
          }}
          onNewChat={() => void handleNewChat()}
          onOpenLetterGenerator={() => setLetterModalOpen(true)}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          mobileMenuOpen={mobileMenuOpen}
          disabled={loading}
        />

        {offline ? (
          <div
            role="alert"
            className="shrink-0 border-b border-amber-border bg-amber-bg px-4 py-2 text-sm text-amber-ink"
          >
            <div className="mx-auto flex max-w-[740px] items-center gap-2">
              <WifiOff className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{strings.offlineBanner}</span>
            </div>
          </div>
        ) : null}

        {recorder.micError ? (
          <div
            role="alert"
            className="shrink-0 border-b border-amber-border bg-amber-bg px-4 py-2 text-sm text-amber-ink"
          >
            <div className="mx-auto max-w-[740px]">{strings.voiceMicUnavailable}</div>
          </div>
        ) : null}

        <main
          ref={mainRef}
          id="main-content"
          tabIndex={-1}
          className="min-h-0 flex-1 overflow-y-auto px-4 py-6 sm:px-6"
        >
          <div className="mx-auto flex w-full max-w-[740px] flex-col space-y-5">
            {messages.length === 0 ? (
              <EmptyState
                strings={strings}
                services={services}
                onSelectService={handleSelectService}
                recording={recorder.recording}
                elapsedSec={recorder.elapsedSec}
                onToggleVoice={() => void handleToggleVoice()}
                voiceDisabled={offline || loading}
              />
            ) : null}

            {messages.map((msg, idx) => {
              const isLatest = idx === messages.length - 1;
              if (msg.role === "user") {
                return (
                  <div
                    key={msg.id}
                    className="civic-fade-in ml-auto max-w-[85%] rounded-sheet border border-border bg-surface-muted px-4 py-2.5 text-base leading-relaxed text-ink"
                  >
                    {msg.isVoice ? (
                      <p className="mb-1 flex items-center gap-1.5 text-xs font-medium text-ink-muted">
                        <Mic className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                        <span>{strings.voiceSpokenPrefix}</span>
                      </p>
                    ) : null}
                    <p className="whitespace-pre-wrap">{msg.text}</p>
                  </div>
                );
              }

              if (
                msg.type === "clarify" ||
                msg.type === "fallback_menu" ||
                msg.type === "out_of_scope"
              ) {
                return (
                  <ClarifyPrompt
                    key={msg.id}
                    reply={msg.text}
                    options={msg.options ?? []}
                    isLatest={isLatest}
                    disabled={loading || offline}
                    strings={strings}
                    onSelectOption={(opt) => void handleSend(opt)}
                    isPlaying={playback.playingId === msg.id}
                    onToggleSpeak={() => void speakMessage(msg)}
                  />
                );
              }

              if (msg.type === "form_assist") {
                return (
                  <FormAssistMessage
                    key={msg.id}
                    reply={msg.text}
                    assistState={msg.assistState ?? null}
                    draftValues={assistDraftValues}
                    onUpdateDraftValue={(k, v) =>
                      setAssistDraftValues((prev) => ({ ...prev, [k]: v }))
                    }
                    isLatest={isLatest}
                    disabled={loading || offline}
                    lang={lang}
                    strings={strings}
                    onSendChat={(txt) => void handleSend(txt)}
                  />
                );
              }

              return (
                <ServiceSheetMessage
                  key={msg.id}
                  messageId={msg.id}
                  reply={msg.text}
                  type={msg.type ?? "answer"}
                  sources={msg.sources ?? []}
                  forms={msg.forms ?? []}
                  assistPrompt={msg.assistPrompt}
                  isLatest={isLatest}
                  disabled={loading || offline}
                  lang={lang}
                  strings={strings}
                  isPlaying={playback.playingId === msg.id}
                  onToggleSpeak={() => void speakMessage(msg)}
                  onSelectAssistChoice={(choice) => void handleSend(choice)}
                />
              );
            })}

            {loading ? (
              <div className="rounded-sheet border border-border bg-surface p-4">
                <p className="text-sm font-medium text-ink-muted">
                  {transcribing ? strings.voiceTranscribing : strings.searching}
                </p>
                <progress
                  aria-label={transcribing ? strings.voiceTranscribing : strings.searching}
                  className="mt-2 h-1.5 w-full overflow-hidden rounded-civic accent-primary"
                />
              </div>
            ) : null}

            {errorMsg ? (
              <div
                role="alert"
                className="rounded-sheet border border-error-border bg-error-bg p-4 text-error-ink"
              >
                <div className="flex items-start gap-2.5">
                  <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
                  <div className="flex-1">
                    <p className="font-semibold">{strings.errorTitle}</p>
                    <p className="mt-1 text-sm">{strings.errorBody}</p>
                    {lastFailedText ? (
                      <button
                        type="button"
                        onClick={() => void handleSend(lastFailedText, true)}
                        className="mt-3 inline-flex min-h-[44px] items-center rounded-civic border border-error-border bg-surface px-4 text-sm font-medium text-error-ink hover:bg-surface-muted"
                      >
                        {strings.retry}
                      </button>
                    ) : null}
                  </div>
                </div>
              </div>
            ) : null}
          </div>

          <div aria-live="polite" aria-atomic="true" className="visually-hidden">
            {liveAnnouncement}
          </div>
        </main>

        <Composer
          strings={strings}
          disabled={loading || offline}
          recording={recorder.recording}
          elapsedSec={recorder.elapsedSec}
          transcribing={transcribing}
          liveTranscript={recorder.liveTranscript}
          onToggleVoice={() => void handleToggleVoice()}
          onSend={(txt) => void handleSend(txt)}
          prefillText={voiceDraft}
          onPrefillConsumed={() => setVoiceDraft(null)}
        />
        <LetterGeneratorModal
          open={letterModalOpen}
          onClose={() => setLetterModalOpen(false)}
          services={services}
          lang={lang}
        />
      </div>
    </div>
  );
}

export default App;

import { useCallback, useEffect, useRef, useState } from "react";
import { AlertCircle, Mic, WifiOff } from "lucide-react";
import {
  deleteSession,
  fetchSession,
  fetchServices,
  sendChat,
  sendVoiceChat,
  synthesizeSpeech,
  type ChatApiResponse,
  type ReplyType,
  type ServiceItem,
  type SourceRef,
} from "./api/client";
import { ClarifyPrompt } from "./components/ClarifyPrompt";
import { Composer } from "./components/Composer";
import { EmptyState } from "./components/EmptyState";
import { HeaderBar } from "./components/HeaderBar";
import { MobileServicesDrawer } from "./components/MobileServicesDrawer";
import { ServiceSheetMessage } from "./components/ServiceSheetMessage";
import { ServiceSidebar } from "./components/ServiceSidebar";
import { useSpeechPlayback } from "./hooks/useSpeechPlayback";
import { useVoiceRecorder, type RecordedAudio } from "./hooks/useVoiceRecorder";
import { UI_STRINGS, type UiLang } from "./i18n";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  isVoice?: boolean;
  type?: ReplyType;
  options?: string[];
  sources?: SourceRef[];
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
  const [liveAnnouncement, setLiveAnnouncement] = useState("");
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
    async (msg: ChatMessage) => {
      if (playback.playingId === msg.id) {
        playback.stop();
        return;
      }
      if (msg.speechText) {
        playback.play({
          id: msg.id,
          speechText: msg.speechText,
          speechLang: msg.speechLang ?? (lang === "kn" ? "kn-IN" : "en-IN"),
          audioBase64: msg.audioBase64,
          audioMimeType: msg.audioMimeType,
        });
        return;
      }
      try {
        const tts = await synthesizeSpeech({
          text: msg.text,
          type: msg.type ?? "answer",
          language: lang,
        });
        playback.play({
          id: msg.id,
          speechText: tts.speech_text,
          speechLang: tts.speech_lang,
          audioBase64: tts.audio_base64,
          audioMimeType: tts.audio_mime_type,
        });
      } catch {
        playback.play({
          id: msg.id,
          speechText: msg.text,
          speechLang: lang === "kn" ? "kn-IN" : "en-IN",
        });
      }
    },
    [lang, playback]
  );

  const submitAudio = useCallback(
    async (audio: RecordedAudio) => {
      setErrorMsg(null);
      setLastFailedText(null);
      setTranscribing(true);
      setLoading(true);
      try {
        const resp = await sendVoiceChat({
          sessionId,
          audioBase64: audio.base64,
          mimeType: audio.mimeType,
          language: lang === "kn" ? "kn" : undefined,
        });
        const userMsg: ChatMessage = {
          id: `uv-${Date.now()}`,
          role: "user",
          text: resp.transcript,
          isVoice: true,
        };
        const assistantMsg: ChatMessage = {
          id: `av-${Date.now()}`,
          role: "assistant",
          text: resp.reply,
          type: resp.type,
          options: resp.options,
          sources: resp.sources,
          speechText: resp.speech_text,
          speechLang: resp.speech_lang,
          audioBase64: resp.audio_base64,
          audioMimeType: resp.audio_mime_type,
        };
        setMessages((prev) => [...prev, userMsg, assistantMsg]);
        setLiveAnnouncement(strings.newAnswerAnnouncement);
        if (autoSpeak) {
          playback.play({
            id: assistantMsg.id,
            speechText: resp.speech_text,
            speechLang: resp.speech_lang,
            audioBase64: resp.audio_base64,
            audioMimeType: resp.audio_mime_type,
          });
        }
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : strings.errorBody);
      } finally {
        setTranscribing(false);
        setLoading(false);
      }
    },
    [autoSpeak, lang, playback, sessionId, strings.errorBody, strings.newAnswerAnnouncement]
  );

  const recorder = useVoiceRecorder((autoAudio) => {
    void submitAudio(autoAudio);
  });

  const handleToggleVoice = useCallback(async () => {
    playback.stop();
    if (recorder.recording) {
      const audio = await recorder.stopRecording();
      if (audio) {
        await submitAudio(audio);
      }
    } else {
      await recorder.startRecording();
    }
  }, [playback, recorder, submitAudio]);

  const handleSend = useCallback(
    async (text: string, isRetry = false) => {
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
        };
        setMessages((prev) => [...prev, userMsg]);
      }

      setLoading(true);
      try {
        const resp: ChatApiResponse = await sendChat(sessionId, clean, autoSpeak);
        const assistantMsg: ChatMessage = {
          id: `a-${Date.now()}`,
          role: "assistant",
          text: resp.reply,
          type: resp.type,
          options: resp.options,
          sources: resp.sources,
          speechText: resp.speech_text ?? undefined,
          speechLang: resp.speech_lang ?? undefined,
          audioBase64: resp.audio_base64 ?? null,
          audioMimeType: resp.audio_mime_type ?? null,
        };
        setMessages((prev) => [...prev, assistantMsg]);
        setLiveAnnouncement(strings.newAnswerAnnouncement);
        if (autoSpeak) {
          void speakMessage(assistantMsg);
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
      loading,
      playback,
      sessionId,
      speakMessage,
      strings.errorBody,
      strings.newAnswerAnnouncement,
    ]
  );

  const handleNewChat = useCallback(async () => {
    playback.stop();
    try {
      await deleteSession(sessionId);
    } catch {
      // Proceed resetting local session even if server wipe fails
    }
    const fresh =
      typeof crypto !== "undefined" && crypto.randomUUID
        ? crypto.randomUUID()
        : `sess-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    localStorage.setItem(SESSION_KEY, fresh);
    setMessages([]);
    setErrorMsg(null);
    setLastFailedText(null);
    recorder.clearMicError();
    setSessionId(fresh);
  }, [playback, recorder, sessionId]);

  const handleSelectService = useCallback(
    (svc: ServiceItem) => {
      void handleSend(svc.label);
    },
    [handleSend]
  );

  return (
    <div className="fixed inset-0 flex w-full overflow-hidden bg-paper text-ink">
      <ServiceSidebar
        services={services}
        strings={strings}
        onSelectService={handleSelectService}
        onNewChat={() => void handleNewChat()}
        disabled={loading}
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

              return (
                <ServiceSheetMessage
                  key={msg.id}
                  messageId={msg.id}
                  reply={msg.text}
                  type={msg.type ?? "answer"}
                  sources={msg.sources ?? []}
                  strings={strings}
                  isPlaying={playback.playingId === msg.id}
                  onToggleSpeak={() => void speakMessage(msg)}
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
          onToggleVoice={() => void handleToggleVoice()}
          onSend={(txt) => void handleSend(txt)}
        />
      </div>
    </div>
  );
}

export default App;

import { useCallback, useEffect, useRef, useState } from "react";

export interface RecordedAudio {
  base64: string;
  mimeType: string;
}

export interface VoiceStopResult {
  transcript?: string;
  audio?: RecordedAudio;
}

interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: ArrayLike<{
    isFinal: boolean;
    0: { transcript: string };
  }>;
}

interface SpeechRecognitionLike {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  onresult: ((ev: SpeechRecognitionEventLike) => void) | null;
  onerror: ((ev: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

const MAX_RECORDING_MS = 28_000;

function pickMimeType(): string {
  if (typeof MediaRecorder === "undefined") return "audio/webm";
  const candidates = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];
  for (const c of candidates) {
    if (MediaRecorder.isTypeSupported(c)) return c;
  }
  return "audio/webm";
}

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => {
      const res = String(reader.result || "");
      const idx = res.indexOf(",");
      resolve(idx >= 0 ? res.slice(idx + 1) : res);
    };
    reader.onerror = () => reject(reader.error ?? new Error("Failed to read audio"));
    reader.readAsDataURL(blob);
  });
}

export function useVoiceRecorder(onAutoStop?: (res: VoiceStopResult) => void) {
  const [recording, setRecording] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [micError, setMicError] = useState<string | null>(null);
  const [liveTranscript, setLiveTranscript] = useState("");

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const speechRecDisabledRef = useRef(false);
  const finalTextRef = useRef("");
  const interimTextRef = useRef("");
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);
  const maxTimerRef = useRef<number | null>(null);
  const stopResolveRef = useRef<((res: VoiceStopResult | null) => void) | null>(null);
  const onAutoStopRef = useRef(onAutoStop);
  onAutoStopRef.current = onAutoStop;

  const isMediaSupported =
    typeof navigator !== "undefined" &&
    Boolean(navigator.mediaDevices?.getUserMedia) &&
    typeof MediaRecorder !== "undefined";
  const isSupported = isMediaSupported || Boolean(getSpeechRecognitionCtor());

  const cleanupTimers = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (maxTimerRef.current !== null) {
      window.clearTimeout(maxTimerRef.current);
      maxTimerRef.current = null;
    }
  }, []);

  const cleanupMedia = useCallback(() => {
    cleanupTimers();
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    recorderRef.current = null;
    if (recognitionRef.current) {
      try {
        recognitionRef.current.abort();
      } catch {
        // ignore
      }
      recognitionRef.current = null;
    }
  }, [cleanupTimers]);

  useEffect(() => cleanupMedia, [cleanupMedia]);

  const startMediaFallback = useCallback(async () => {
    if (!isMediaSupported) {
      setMicError("unsupported");
      setRecording(false);
      return false;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = pickMimeType();
      const rec = new MediaRecorder(stream, { mimeType });
      chunksRef.current = [];
      streamRef.current = stream;
      recorderRef.current = rec;
      setElapsedSec(0);
      setRecording(true);

      rec.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };

      rec.onstop = async () => {
        setRecording(false);
        const blob = new Blob(chunksRef.current, { type: rec.mimeType || mimeType });
        cleanupTimers();
        streamRef.current?.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
        recorderRef.current = null;
        if (blob.size < 200) {
          stopResolveRef.current?.(null);
          stopResolveRef.current = null;
          return;
        }
        try {
          const base64 = await blobToBase64(blob);
          const result: VoiceStopResult = {
            audio: { base64, mimeType: blob.type || mimeType },
          };
          if (stopResolveRef.current) {
            stopResolveRef.current(result);
            stopResolveRef.current = null;
          } else {
            onAutoStopRef.current?.(result);
          }
        } catch {
          stopResolveRef.current?.(null);
          stopResolveRef.current = null;
        }
      };

      rec.start(250);
      timerRef.current = window.setInterval(() => {
        setElapsedSec((prev) => prev + 1);
      }, 1000);
      maxTimerRef.current = window.setTimeout(() => {
        if (recorderRef.current && recorderRef.current.state !== "inactive") {
          recorderRef.current.stop();
        }
      }, MAX_RECORDING_MS);
      return true;
    } catch {
      cleanupMedia();
      setRecording(false);
      setMicError("denied");
      return false;
    }
  }, [cleanupMedia, cleanupTimers, isMediaSupported]);

  const stopRecording = useCallback((): Promise<VoiceStopResult | null> => {
    const sr = recognitionRef.current;
    if (sr) {
      return new Promise((resolve) => {
        let settled = false;
        const done = (res: VoiceStopResult | null) => {
          if (settled) return;
          settled = true;
          window.clearTimeout(fallbackTimer);
          stopResolveRef.current = null;
          setLiveTranscript("");
          resolve(res);
        };
        const fallbackTimer = window.setTimeout(() => {
          const txt = (finalTextRef.current + " " + interimTextRef.current).trim();
          setRecording(false);
          cleanupTimers();
          recognitionRef.current = null;
          done(txt ? { transcript: txt } : null);
        }, 450);
        stopResolveRef.current = done;
        try {
          sr.stop();
        } catch {
          const txt = (finalTextRef.current + " " + interimTextRef.current).trim();
          setRecording(false);
          cleanupTimers();
          recognitionRef.current = null;
          done(txt ? { transcript: txt } : null);
        }
      });
    }

    const rec = recorderRef.current;
    if (!rec || rec.state === "inactive") {
      setRecording(false);
      return Promise.resolve(null);
    }
    return new Promise((resolve) => {
      let settled = false;
      const done = (res: VoiceStopResult | null) => {
        if (settled) return;
        settled = true;
        window.clearTimeout(fallbackTimer);
        stopResolveRef.current = null;
        resolve(res);
      };
      const fallbackTimer = window.setTimeout(() => {
        setRecording(false);
        cleanupMedia();
        done(null);
      }, 1500);
      stopResolveRef.current = done;
      try {
        rec.stop();
      } catch {
        setRecording(false);
        cleanupMedia();
        done(null);
      }
    });
  }, [cleanupMedia, cleanupTimers]);

  const startRecording = useCallback(
    async (lang: "en" | "kn" = "en") => {
      setMicError(null);
      setLiveTranscript("");
      finalTextRef.current = "";
      interimTextRef.current = "";

      if (!isSupported) {
        setMicError("unsupported");
        return false;
      }

      const Ctor = !speechRecDisabledRef.current ? getSpeechRecognitionCtor() : null;
      if (Ctor) {
        try {
          const sr = new Ctor();
          sr.lang = lang === "kn" ? "kn-IN" : "en-IN";
          sr.interimResults = true;
          sr.continuous = true;
          sr.maxAlternatives = 1;
          recognitionRef.current = sr;
          setElapsedSec(0);
          setRecording(true);

          let fellBack = false;
          sr.onresult = (ev) => {
            let finalAcc = "";
            let interimAcc = "";
            for (let i = 0; i < ev.results.length; i += 1) {
              const r = ev.results[i];
              const chunk = r[0]?.transcript ?? "";
              if (r.isFinal) {
                finalAcc += chunk + " ";
              } else {
                interimAcc += chunk + " ";
              }
            }
            finalTextRef.current = finalAcc.trim();
            interimTextRef.current = interimAcc.trim();
            setLiveTranscript((finalAcc + interimAcc).trim());
          };

          sr.onerror = (ev) => {
            if (
              (ev.error === "network" || ev.error === "service-not-allowed") &&
              !finalTextRef.current &&
              !interimTextRef.current
            ) {
              fellBack = true;
              speechRecDisabledRef.current = true;
              recognitionRef.current = null;
              cleanupTimers();
              void startMediaFallback();
              return;
            }
            if (ev.error === "not-allowed") {
              setMicError("denied");
            }
          };

          sr.onend = () => {
            if (fellBack) return;
            const txt = (finalTextRef.current + " " + interimTextRef.current).trim();
            setRecording(false);
            setLiveTranscript("");
            cleanupTimers();
            recognitionRef.current = null;
            const res = txt ? { transcript: txt } : null;
            if (stopResolveRef.current) {
              stopResolveRef.current(res);
              stopResolveRef.current = null;
            } else if (res) {
              onAutoStopRef.current?.(res);
            }
          };

          sr.start();
          timerRef.current = window.setInterval(() => {
            setElapsedSec((prev) => prev + 1);
          }, 1000);
          maxTimerRef.current = window.setTimeout(() => {
            try {
              recognitionRef.current?.stop();
            } catch {
              // ignore
            }
          }, MAX_RECORDING_MS);
          return true;
        } catch {
          speechRecDisabledRef.current = true;
          recognitionRef.current = null;
        }
      }

      return startMediaFallback();
    },
    [cleanupTimers, isSupported, startMediaFallback]
  );

  return {
    isSupported,
    recording,
    elapsedSec,
    micError,
    liveTranscript,
    clearMicError: () => setMicError(null),
    startRecording,
    stopRecording,
  };
}

import { useCallback, useEffect, useRef, useState } from "react";

export interface RecordedAudio {
  base64: string;
  mimeType: string;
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

export function useVoiceRecorder(onAutoStop?: (audio: RecordedAudio) => void) {
  const [recording, setRecording] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [micError, setMicError] = useState<string | null>(null);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);
  const maxTimerRef = useRef<number | null>(null);
  const stopResolveRef = useRef<((audio: RecordedAudio | null) => void) | null>(null);
  const onAutoStopRef = useRef(onAutoStop);
  onAutoStopRef.current = onAutoStop;

  const isSupported =
    typeof navigator !== "undefined" &&
    Boolean(navigator.mediaDevices?.getUserMedia) &&
    typeof MediaRecorder !== "undefined";

  const cleanupMedia = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (maxTimerRef.current !== null) {
      window.clearTimeout(maxTimerRef.current);
      maxTimerRef.current = null;
    }
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    recorderRef.current = null;
  }, []);

  useEffect(() => cleanupMedia, [cleanupMedia]);

  const stopRecording = useCallback((): Promise<RecordedAudio | null> => {
    const rec = recorderRef.current;
    if (!rec || rec.state === "inactive") {
      setRecording(false);
      return Promise.resolve(null);
    }
    return new Promise((resolve) => {
      let settled = false;
      const done = (audio: RecordedAudio | null) => {
        if (settled) return;
        settled = true;
        window.clearTimeout(fallbackTimer);
        stopResolveRef.current = null;
        resolve(audio);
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
  }, [cleanupMedia]);

  const startRecording = useCallback(async () => {
    setMicError(null);
    if (!isSupported) {
      setMicError("unsupported");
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
        cleanupMedia();
        if (blob.size < 200) {
          stopResolveRef.current?.(null);
          stopResolveRef.current = null;
          return;
        }
        try {
          const base64 = await blobToBase64(blob);
          const audio: RecordedAudio = { base64, mimeType: blob.type || mimeType };
          if (stopResolveRef.current) {
            stopResolveRef.current(audio);
            stopResolveRef.current = null;
          } else {
            onAutoStopRef.current?.(audio);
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
  }, [cleanupMedia, isSupported]);

  return {
    isSupported,
    recording,
    elapsedSec,
    micError,
    clearMicError: () => setMicError(null),
    startRecording,
    stopRecording,
  };
}

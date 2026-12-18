import { useCallback, useEffect, useRef, useState } from "react";

export interface PlaybackPayload {
  id: string;
  speechText: string;
  speechLang: string;
  audioBase64?: string | null;
  audioMimeType?: string | null;
}

const PREFERRED_VOICE_PATTERNS = [
  /google\s*uk\s*english\s*male/i,
  /prabhat/i,
  /andrew/i,
  /daniel/i,
  /oliver/i,
  /rishi/i,
  /guy/i,
  /arthur/i,
  /ryan/i,
  /male/i,
  /natural|neural|google/i,
];

function pickCalmVoice(
  voices: SpeechSynthesisVoice[],
  lang: string
): SpeechSynthesisVoice | undefined {
  const prefix = (lang || "en-IN").slice(0, 2).toLowerCase();
  const langVoices = voices.filter((v) => v.lang.toLowerCase().startsWith(prefix));
  const pool = langVoices.length > 0 ? langVoices : voices;
  const nonEspeak = pool.filter((v) => !/espeak/i.test(v.name));
  const candidates = nonEspeak.length > 0 ? nonEspeak : pool;

  for (const pat of PREFERRED_VOICE_PATTERNS) {
    const hit = candidates.find((v) => pat.test(v.name));
    if (hit) return hit;
  }
  return candidates[0];
}

function splitSpeechSentences(text: string): string[] {
  const cleaned = text.replace(/\s+/g, " ").trim();
  if (cleaned.length <= 220) return [cleaned];
  const parts = cleaned.match(/[^.!?]+[.!?]*/g) ?? [cleaned];
  const chunks: string[] = [];
  let current = "";
  for (const part of parts) {
    const trimmed = part.trim();
    if (!trimmed) continue;
    if ((current + " " + trimmed).trim().length <= 220) {
      current = (current + " " + trimmed).trim();
    } else {
      if (current) chunks.push(current);
      current = trimmed;
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

export function useSpeechPlayback() {
  const [playingId, setPlayingId] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const voicesRef = useRef<SpeechSynthesisVoice[]>([]);
  const cancelledRef = useRef(false);

  useEffect(() => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const syncVoices = () => {
      voicesRef.current = window.speechSynthesis.getVoices();
    };
    syncVoices();
    window.speechSynthesis.addEventListener?.("voiceschanged", syncVoices);
    return () => {
      window.speechSynthesis.removeEventListener?.("voiceschanged", syncVoices);
    };
  }, []);

  const stop = useCallback(() => {
    cancelledRef.current = true;
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setPlayingId(null);
  }, []);

  useEffect(() => stop, [stop]);

  const play = useCallback(
    (payload: PlaybackPayload) => {
      stop();
      cancelledRef.current = false;
      if (!payload.speechText.trim()) return;

      const speakBrowser = () => {
        if (typeof window !== "undefined" && "speechSynthesis" in window) {
          const available =
            voicesRef.current.length > 0
              ? voicesRef.current
              : window.speechSynthesis.getVoices();
          const chosen = pickCalmVoice(available, payload.speechLang || "en-IN");
          const sentences = splitSpeechSentences(payload.speechText);
          setPlayingId(payload.id);

          sentences.forEach((sentence, idx) => {
            const utt = new SpeechSynthesisUtterance(sentence);
            utt.lang = payload.speechLang || "en-IN";
            utt.rate = 0.96;
            utt.pitch = 0.92;
            utt.volume = 0.95;
            if (chosen) utt.voice = chosen;
            if (idx === sentences.length - 1) {
              utt.onend = () => {
                if (!cancelledRef.current) setPlayingId(null);
              };
            }
            utt.onerror = () => {
              if (!cancelledRef.current) setPlayingId(null);
            };
            window.speechSynthesis.speak(utt);
          });
          window.speechSynthesis.resume?.();
        }
      };

      if (payload.audioBase64 && payload.audioMimeType) {
        const audio = new Audio(`data:${payload.audioMimeType};base64,${payload.audioBase64}`);
        audioRef.current = audio;
        setPlayingId(payload.id);
        audio.onended = () => setPlayingId(null);
        audio.onerror = () => speakBrowser();
        void audio.play().catch(() => speakBrowser());
        return;
      }

      speakBrowser();
    },
    [stop]
  );

  return { playingId, play, stop };
}

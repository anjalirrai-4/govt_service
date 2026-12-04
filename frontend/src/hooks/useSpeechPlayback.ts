import { useCallback, useEffect, useRef, useState } from "react";

export interface PlaybackPayload {
  id: string;
  speechText: string;
  speechLang: string;
  audioBase64?: string | null;
  audioMimeType?: string | null;
}

export function useSpeechPlayback() {
  const [playingId, setPlayingId] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const stop = useCallback(() => {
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
      if (!payload.speechText.trim()) return;

      if (payload.audioBase64 && payload.audioMimeType) {
        const audio = new Audio(`data:${payload.audioMimeType};base64,${payload.audioBase64}`);
        audioRef.current = audio;
        setPlayingId(payload.id);
        audio.onended = () => setPlayingId(null);
        audio.onerror = () => setPlayingId(null);
        void audio.play().catch(() => setPlayingId(null));
        return;
      }

      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        const utt = new SpeechSynthesisUtterance(payload.speechText);
        utt.lang = payload.speechLang || "en-IN";
        utt.rate = 0.92;
        utt.pitch = 1.0;
        const voices = window.speechSynthesis.getVoices();
        const exact = voices.find((v) =>
          v.lang.toLowerCase().startsWith(utt.lang.slice(0, 2).toLowerCase())
        );
        if (exact) utt.voice = exact;
        utt.onend = () => setPlayingId(null);
        utt.onerror = () => setPlayingId(null);
        setPlayingId(payload.id);
        window.speechSynthesis.speak(utt);
      }
    },
    [stop]
  );

  return { playingId, play, stop };
}

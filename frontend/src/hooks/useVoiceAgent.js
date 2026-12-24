import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { createSTT, STT_ERROR_MESSAGES } from "../speech/stt.js";
import { createTTS } from "../speech/tts.js";

/**
 * Drives one patient conversation.
 * status: idle | starting | listening | ready | processing | speaking | ending | ended
 *   ready = conversation open, mic not listening (paused, no mic, or text-only)
 */
const MAX_SILENT_RETRIES = 2;
const TOOL_LABELS = {
  get_doctors: "Looked up doctors",
  get_clinic_information: "Looked up clinic info",
  check_availability: "Checked availability",
  book_appointment: "Booked appointment",
  get_appointment: "Looked up appointment",
  cancel_appointment: "Cancelled appointment",
  reschedule_appointment: "Rescheduled appointment",
  end_conversation: "Ended conversation",
};

export function toolLabel(name) {
  return TOOL_LABELS[name] || name;
}

export function useVoiceAgent() {
  const [status, setStatusState] = useState("idle");
  const [messages, setMessages] = useState([]);
  const [interim, setInterim] = useState("");
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [booking, setBooking] = useState(null);
  const [summary, setSummary] = useState(null);
  const [lastLatency, setLastLatency] = useState(null);
  const [voiceOut, setVoiceOutState] = useState(true);
  const [micStream, setMicStream] = useState(null);
  const [micAvailable, setMicAvailable] = useState(true);

  const statusRef = useRef("idle");
  const convRef = useRef(null);
  const sttRef = useRef(null);
  const ttsRef = useRef(null);
  const silentRetries = useRef(0);
  const micOk = useRef(false);
  const voiceOutRef = useRef(true);
  const sendRef = useRef(null);
  const streamRef = useRef(null);
  const turnRef = useRef(0); // bumps on every new user turn so stale async flows stop

  const setStatus = useCallback((s) => {
    statusRef.current = s;
    setStatusState(s);
  }, []);

  const isOpen = () => !["idle", "starting", "ending", "ended"].includes(statusRef.current);

  const setVoiceOut = (v) => {
    voiceOutRef.current = v;
    setVoiceOutState(v);
    if (!v) ttsRef.current?.cancel();
  };

  const postEvents = (events) => {
    const conv = convRef.current;
    if (!conv) return;
    api(`/conversations/${conv.conversation_id}/events`, {
      method: "POST",
      body: { session_id: conv.session_id, events },
    }).catch(() => {});
  };

  const releaseMic = () => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    setMicStream(null);
  };

  /** End the conversation without waiting for a response (works while the page is unloading). */
  const closeOnServer = () => {
    const conv = convRef.current;
    const blob = new Blob([JSON.stringify({ session_id: conv.session_id })], { type: "application/json" });
    navigator.sendBeacon?.(`/api/conversations/${conv.conversation_id}/end`, blob);
  };

  const listen = useCallback(() => {
    if (!isOpen()) return;
    if (!micOk.current || !sttRef.current?.supported) {
      setStatus("ready");
      return;
    }
    setInterim("");
    setStatus("listening");
    sttRef.current.start();
  }, [setStatus]);

  /** Speak a reply and record TTS timings. ctx: { replyAt, originAt, sttMs, backend } */
  const speak = useCallback(
    async (text, ctx) => {
      const input = ctx?.sttMs != null ? "voice" : "text";
      if (!voiceOutRef.current || !ttsRef.current?.supported) {
        if (ctx) {
          const e2e = Math.round(ctx.replyAt - ctx.originAt);
          setLastLatency({ ...ctx.backend, stt_ms: ctx.sttMs, e2e_ms: e2e });
          postEvents([{ event_type: "e2e", latency_ms: e2e, metadata: { input, voice_output: false } }]);
        }
        return;
      }
      setStatus("speaking");
      let startedAt = null;
      const result = await ttsRef.current.speak(text, { onStart: (t) => (startedAt = t) });
      if (ctx && startedAt) {
        const ttsMs = Math.round(startedAt - ctx.replyAt);
        const e2e = Math.round(startedAt - ctx.originAt);
        const duration = Math.round(performance.now() - startedAt);
        setLastLatency({ ...ctx.backend, stt_ms: ctx.sttMs, tts_ms: ttsMs, e2e_ms: e2e });
        postEvents([
          { event_type: "tts", latency_ms: ttsMs, metadata: { provider: "speech_synthesis" } },
          { event_type: "e2e", latency_ms: e2e, metadata: { input } },
          ...(result.cancelled ? [] : [{ event_type: "tts_duration", latency_ms: duration }]),
        ]);
      }
    },
    [setStatus]
  );

  const finish = useCallback(async () => {
    const conv = convRef.current;
    if (!conv || ["ending", "ended"].includes(statusRef.current)) return;
    setStatus("ending");
    sttRef.current?.abort();
    ttsRef.current?.cancel();
    setInterim("");
    releaseMic();
    try {
      const res = await api(`/conversations/${conv.conversation_id}/end`, {
        method: "POST",
        body: { session_id: conv.session_id },
      });
      setSummary(res.summary);
    } catch (e) {
      setError(e.message);
    }
    setStatus("ended");
  }, [setStatus]);

  const sendText = useCallback(
    async (rawText, timing = {}) => {
      const text = rawText.trim();
      const conv = convRef.current;
      if (!text || !conv || !isOpen() || statusRef.current === "processing") return;
      const myTurn = ++turnRef.current;
      sttRef.current?.abort();
      ttsRef.current?.cancel();
      setInterim("");
      setError(null);
      setMessages((m) => [...m, { role: "user", text, via: timing.sttMs != null ? "voice" : "text" }]);
      setStatus("processing");
      const sentAt = performance.now();

      let res;
      try {
        res = await api(`/conversations/${conv.conversation_id}/messages`, {
          method: "POST",
          body: {
            session_id: conv.session_id,
            text,
            client_timing: timing.sttMs != null ? { stt_ms: timing.sttMs, stt_provider: "web_speech" } : null,
          },
        });
      } catch (e) {
        if (myTurn !== turnRef.current) return;
        setError(e.message);
        setStatus("ready");
        return;
      }
      const replyAt = performance.now();
      if (!isOpen() || myTurn !== turnRef.current) return;

      setMessages((m) => [
        ...m,
        {
          role: "assistant",
          text: res.reply,
          tools: res.tool_calls.map((t) => ({ name: t.name, success: !!t.result?.success })),
          booking: res.booking,
          failed: !!res.error,
        },
      ]);
      if (res.booking) setBooking(res.booking);

      await speak(res.reply, {
        replyAt,
        originAt: timing.speechEndAt ?? sentAt,
        sttMs: timing.sttMs ?? null,
        backend: res.latency,
      });

      if (myTurn !== turnRef.current) return;
      if (res.ended) {
        finish();
      } else if (statusRef.current === "speaking" || statusRef.current === "processing") {
        silentRetries.current = 0;
        listen();
      }
    },
    [finish, listen, speak, setStatus]
  );
  sendRef.current = sendText;

  // Create speech engines once.
  useEffect(() => {
    ttsRef.current = createTTS();
    sttRef.current = createSTT({
      onInterim: (t) => setInterim(t),
      onFinal: (t, timing) => {
        silentRetries.current = 0;
        sendRef.current?.(t, timing);
      },
      onError: (code) => {
        if (code === "no-speech" || code === "aborted") return;
        if (code === "not-allowed" || code === "service-not-allowed" || code === "audio-capture") {
          micOk.current = false;
          setMicAvailable(false);
        }
        setError(STT_ERROR_MESSAGES[code] || `Speech recognition error: ${code}`);
      },
      onEnd: ({ gotFinal }) => {
        if (gotFinal || statusRef.current !== "listening") return;
        if (micOk.current && silentRetries.current < MAX_SILENT_RETRIES) {
          silentRetries.current += 1;
          sttRef.current.start();
        } else {
          setStatus("ready");
          setInterim("");
          if (micOk.current) setNotice("I didn't hear anything. Tap the microphone when you're ready to speak.");
        }
      },
    });
    if (!sttRef.current.supported) {
      setMicAvailable(false);
    }

    // Close an open conversation if the tab is closed or the patient leaves this page.
    const onHide = () => {
      if (isOpen()) closeOnServer();
    };
    window.addEventListener("pagehide", onHide);
    return () => {
      window.removeEventListener("pagehide", onHide);
      onHide();
      statusRef.current = "idle"; // stops in-flight turns from speaking on another page
      sttRef.current?.abort();
      ttsRef.current?.cancel();
      streamRef.current?.getTracks().forEach((t) => t.stop());
    };
  }, [setStatus]);

  const start = useCallback(async () => {
    if (!["idle", "ended"].includes(statusRef.current)) return;
    setStatus("starting");
    setMessages([]);
    setBooking(null);
    setSummary(null);
    setError(null);
    setNotice(null);
    setLastLatency(null);
    silentRetries.current = 0;

    micOk.current = false;
    if (sttRef.current?.supported && navigator.mediaDevices?.getUserMedia) {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
        if (statusRef.current !== "starting") {
          stream.getTracks().forEach((t) => t.stop()); // left the page while the permission prompt was open
          return;
        }
        streamRef.current = stream;
        setMicStream(stream);
        micOk.current = true;
        setMicAvailable(true);
      } catch {
        setMicAvailable(false);
        setNotice("Microphone access is unavailable, so you can type your messages instead.");
      }
    } else {
      setNotice("Voice input isn't supported in this browser (try Chrome or Edge). You can type instead.");
    }

    try {
      const conv = await api("/conversations", { method: "POST" });
      convRef.current = conv;
      if (statusRef.current !== "starting") return closeOnServer();
      setMessages([{ role: "assistant", text: conv.greeting }]);
      setStatus("ready");
      const myTurn = turnRef.current;
      await speak(conv.greeting, null);
      if (myTurn === turnRef.current && ["speaking", "ready"].includes(statusRef.current)) listen();
    } catch (e) {
      setError(e.message);
      setStatus("idle");
      releaseMic();
    }
  }, [listen, speak, setStatus]);

  /** Main mic button during a conversation. */
  const toggleMic = useCallback(() => {
    setNotice(null);
    const s = statusRef.current;
    if (s === "listening") {
      sttRef.current?.abort();
      setInterim("");
      setStatus("ready");
    } else if (s === "speaking") {
      ttsRef.current?.cancel(); // skip the rest of the reply; flow continues to listening
    } else if (s === "ready") {
      silentRetries.current = 0;
      listen();
    }
  }, [listen, setStatus]);

  const clearData = useCallback(async () => {
    const conv = convRef.current;
    if (!conv) return;
    try {
      await api(`/conversations/${conv.conversation_id}?session_id=${conv.session_id}`, { method: "DELETE" });
    } catch (e) {
      setError(e.message);
      return;
    }
    convRef.current = null;
    setMessages([]);
    setBooking(null);
    setSummary(null);
    setLastLatency(null);
    setNotice("Your demo conversation has been deleted.");
    setStatus("idle");
  }, [setStatus]);

  return {
    status,
    messages,
    interim,
    error,
    notice,
    booking,
    summary,
    lastLatency,
    voiceOut,
    setVoiceOut,
    micStream,
    micAvailable,
    start,
    stop: finish,
    toggleMic,
    sendText,
    clearData,
    dismissError: () => setError(null),
  };
}

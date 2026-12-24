/**
 * Speech-to-text abstraction. The rest of the app only uses this interface:
 *
 *   const stt = createSTT({ onInterim, onFinal, onError, onEnd })
 *   stt.supported / stt.provider / stt.start() / stt.stop() / stt.abort()
 *
 * onFinal(text, { sttMs }) — sttMs is the time from the end of speech to the final transcript.
 * To swap providers (e.g. Whisper on the backend), add another factory with the same shape.
 */

function createWebSpeechSTT({ onInterim, onFinal, onError, onEnd, lang = "en-IN" }) {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Recognition) {
    return { supported: false, provider: "none", start() {}, stop() {}, abort() {} };
  }

  let rec = null;
  let speechEndAt = null;
  let lastInterimAt = null;
  let gotFinal = false;

  function start() {
    abort();
    rec = new Recognition();
    rec.lang = lang;
    rec.continuous = false;
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    speechEndAt = null;
    lastInterimAt = null;
    gotFinal = false;

    rec.onspeechend = () => {
      speechEndAt = performance.now();
    };
    rec.onresult = (event) => {
      let interim = "";
      let final = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const r = event.results[i];
        if (r.isFinal) final += r[0].transcript;
        else interim += r[0].transcript;
      }
      if (interim) {
        lastInterimAt = performance.now();
        onInterim?.(interim);
      }
      if (final.trim()) {
        gotFinal = true;
        const now = performance.now();
        // Fall back to the last interim result if the browser never fired speechend.
        const endAt = speechEndAt ?? lastInterimAt ?? now;
        onFinal?.(final.trim(), { sttMs: Math.round(now - endAt), speechEndAt: endAt });
      }
    };
    rec.onerror = (event) => onError?.(event.error);
    rec.onend = () => {
      const r = rec;
      rec = null;
      if (r) onEnd?.({ gotFinal });
    };
    try {
      rec.start();
    } catch {
      rec = null;
      onError?.("start-failed");
      onEnd?.({ gotFinal: false }); // the browser won't fire onend, so leave "listening" here
    }
  }

  function stop() {
    rec?.stop();
  }

  function abort() {
    if (rec) {
      const r = rec;
      rec = null;
      r.onend = null;
      r.onresult = null;
      r.onerror = null;
      try {
        r.abort();
      } catch {
        /* already stopped */
      }
    }
  }

  return { supported: true, provider: "web_speech", start, stop, abort };
}

export function createSTT(handlers) {
  return createWebSpeechSTT(handlers);
}

export const STT_ERROR_MESSAGES = {
  "not-allowed": "Microphone access was blocked. Allow it in your browser's site settings, or type instead.",
  "service-not-allowed": "Speech recognition is not allowed in this browser. Please type instead.",
  "audio-capture": "No microphone was found. Please connect one or type instead.",
  network: "Speech recognition needs an internet connection in this browser. You can type instead.",
  "start-failed": "Could not start the microphone. Please try again.",
};

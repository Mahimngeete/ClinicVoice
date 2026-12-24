/**
 * Text-to-speech abstraction over the browser's speechSynthesis.
 *
 *   const tts = createTTS()
 *   await tts.speak(text, { onStart })   // resolves when finished or cancelled
 *   tts.cancel()
 *
 * Text is split into sentences: Chrome cuts off long utterances, and short
 * chunks start playing sooner.
 */

function pickVoice() {
  const voices = window.speechSynthesis.getVoices();
  const english = voices.filter((v) => v.lang?.toLowerCase().startsWith("en"));
  const prefs = [
    (v) => /en-IN/i.test(v.lang) && /female|neerja|heera|google/i.test(v.name),
    (v) => /en-IN/i.test(v.lang),
    (v) => /google uk english female|aria|jenny|samantha|zira/i.test(v.name),
    (v) => /en-GB|en-US/i.test(v.lang),
  ];
  for (const p of prefs) {
    const v = english.find(p);
    if (v) return v;
  }
  return english[0] || null;
}

function splitSentences(text) {
  return (text.match(/[^.!?]+[.!?]+["')\]]*|\S[^.!?]*$/g) || [text]).map((s) => s.trim()).filter(Boolean);
}

export function createTTS() {
  const synth = typeof window !== "undefined" ? window.speechSynthesis : null;
  if (!synth) {
    return { supported: false, provider: "none", speak: async () => ({ cancelled: true }), cancel() {} };
  }
  // Voices load asynchronously in Chrome.
  let voice = pickVoice();
  synth.onvoiceschanged = () => {
    voice = pickVoice();
  };

  let token = 0;

  function speak(text, { onStart } = {}) {
    synth.cancel();
    const my = ++token;
    const chunks = splitSentences(text);
    return new Promise((resolve) => {
      let started = false;
      let i = 0;
      // Safety net: some browsers occasionally never fire onend.
      let watchdog = null;
      const finish = (cancelled) => {
        clearTimeout(watchdog);
        resolve({ cancelled });
      };
      const next = () => {
        if (my !== token) return finish(true);
        if (i >= chunks.length) return finish(false);
        const u = new SpeechSynthesisUtterance(chunks[i++]);
        if (voice) u.voice = voice;
        u.lang = voice?.lang || "en-IN";
        u.rate = 1.03;
        u.onstart = () => {
          if (!started) {
            started = true;
            onStart?.(performance.now());
          }
        };
        let done = false;
        const advance = () => {
          if (done) return;
          done = true;
          clearTimeout(watchdog);
          next();
        };
        u.onend = advance;
        u.onerror = advance;
        clearTimeout(watchdog);
        watchdog = setTimeout(advance, 4000 + u.text.length * 120);
        synth.speak(u);
      };
      next();
    });
  }

  function cancel() {
    token++;
    synth.cancel();
  }

  return { supported: true, provider: "speech_synthesis", speak, cancel };
}

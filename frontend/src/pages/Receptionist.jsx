import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import Waveform from "../components/Waveform.jsx";
import { Card, ErrorBanner, Logo, Spinner, formatDate, formatTime, ms } from "../components/ui.jsx";
import { toolLabel, useVoiceAgent } from "../hooks/useVoiceAgent.js";

const STATUS_TEXT = {
  idle: { title: "Ready when you are", sub: "Press the microphone to talk to our receptionist." },
  starting: { title: "Connecting…", sub: "Requesting microphone access." },
  listening: { title: "Listening…", sub: "Go ahead and speak. I'll respond when you pause." },
  ready: { title: "Paused", sub: "Tap the microphone to speak, or type below." },
  processing: { title: "One moment…", sub: "Checking that for you." },
  speaking: { title: "Speaking", sub: "Tap the microphone to skip ahead." },
  ending: { title: "Wrapping up…", sub: "Saving the conversation summary." },
  ended: { title: "Conversation ended", sub: "Thank you for contacting the clinic." },
};

function MicButton({ status, onStart, onToggle }) {
  const inCall = !["idle", "ended", "starting", "ending"].includes(status);
  const listening = status === "listening";
  const busy = status === "starting" || status === "ending" || status === "processing";
  const label = !inCall ? "Start conversation" : listening ? "Stop listening" : status === "speaking" ? "Skip and speak" : "Start listening";

  return (
    <div className="relative grid place-items-center">
      {listening && <span className="pulse-ring absolute h-32 w-32 rounded-full bg-sky-400/40" />}
      {status === "speaking" && <span className="pulse-ring absolute h-32 w-32 rounded-full bg-teal-400/30" />}
      <button
        type="button"
        onClick={inCall ? onToggle : onStart}
        disabled={busy}
        aria-label={label}
        title={label}
        className={`relative grid h-32 w-32 place-items-center rounded-full text-white shadow-xl transition focus-visible:outline-4 disabled:cursor-wait ${
          listening
            ? "bg-gradient-to-br from-sky-500 to-sky-600 shadow-sky-500/40"
            : status === "speaking"
              ? "bg-gradient-to-br from-teal-500 to-teal-600 shadow-teal-500/40"
              : "bg-gradient-to-br from-sky-500 to-teal-500 shadow-sky-500/30 hover:scale-105"
        }`}
      >
        {busy ? (
          <Spinner className="h-10 w-10" />
        ) : (
          <svg viewBox="0 0 24 24" className="h-12 w-12" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
            <path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Z" fill={listening ? "currentColor" : "none"} />
            <path d="M19 11a7 7 0 0 1-14 0M12 18v3" />
          </svg>
        )}
      </button>
    </div>
  );
}

function BookingCard({ booking }) {
  const d = booking.booking_details || booking.updated_appointment_details || booking.appointment;
  if (!d) return null;
  const cancelled = d.status === "cancelled";
  return (
    <div
      className={`rounded-2xl border p-4 ${cancelled ? "border-rose-200 bg-rose-50" : "border-emerald-200 bg-emerald-50"}`}
      role="status"
    >
      <div className={`flex items-center gap-2 text-sm font-semibold ${cancelled ? "text-rose-700" : "text-emerald-700"}`}>
        <span className={`grid h-5 w-5 place-items-center rounded-full text-white ${cancelled ? "bg-rose-500" : "bg-emerald-500"}`}>
          {cancelled ? "✕" : "✓"}
        </span>
        {cancelled ? "Appointment cancelled" : booking.updated_appointment_details ? "Appointment rescheduled" : "Appointment confirmed"}
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
        <dt className="text-slate-500">Appointment ID</dt>
        <dd className="font-mono font-semibold text-slate-900">{d.appointment_id}</dd>
        <dt className="text-slate-500">Patient</dt>
        <dd className="text-slate-900">{d.patient_name}</dd>
        <dt className="text-slate-500">Doctor</dt>
        <dd className="text-slate-900">{d.doctor_name}</dd>
        <dt className="text-slate-500">When</dt>
        <dd className="text-slate-900">
          {formatDate(d.appointment_date)}, {formatTime(d.appointment_time)}
        </dd>
      </dl>
    </div>
  );
}

function SummaryCard({ summary, onClear }) {
  return (
    <Card className="p-4">
      <h3 className="text-sm font-semibold text-slate-900">Conversation summary</h3>
      {summary?.narrative && <p className="mt-2 text-sm text-slate-600">{summary.narrative}</p>}
      {summary?.unresolved_requests?.length > 0 && (
        <p className="mt-2 text-sm text-amber-700">Unresolved: {summary.unresolved_requests.join("; ")}</p>
      )}
      <div className="mt-3 flex flex-wrap gap-2 text-xs">
        <button onClick={onClear} className="rounded-lg border border-slate-200 px-3 py-1.5 text-slate-600 hover:bg-slate-50">
          Delete my demo data
        </button>
      </div>
    </Card>
  );
}

function Transcript({ messages, interim, status }) {
  const end = useRef(null);
  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, interim, status]);

  if (!messages.length) {
    return (
      <div className="grid h-full place-items-center p-8 text-center text-sm text-slate-400">
        <div>
          <p className="font-medium text-slate-500">Your conversation will appear here.</p>
          <p className="mt-1">Try: “I'd like to book a dentist appointment tomorrow.”</p>
        </div>
      </div>
    );
  }

  return (
    <ol className="space-y-4 p-4 sm:p-6" aria-live="polite">
      {messages.map((m, i) => (
        <li key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
          <div className={`max-w-[85%] ${m.role === "user" ? "items-end" : "items-start"} flex flex-col gap-1.5`}>
            <span className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
              {m.role === "user" ? `You${m.via === "text" ? " (typed)" : ""}` : "Receptionist"}
            </span>
            <div
              className={`rounded-2xl px-4 py-2.5 text-[15px] leading-relaxed ${
                m.role === "user"
                  ? "rounded-br-md bg-sky-600 text-white"
                  : m.failed
                    ? "rounded-bl-md bg-amber-50 text-amber-900 ring-1 ring-amber-200"
                    : "rounded-bl-md bg-slate-100 text-slate-800"
              }`}
            >
              {m.text}
            </div>
            {m.tools?.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {m.tools.map((t, j) => (
                  <span
                    key={j}
                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${
                      t.success ? "bg-teal-50 text-teal-700 ring-teal-200" : "bg-slate-50 text-slate-500 ring-slate-200"
                    }`}
                  >
                    {t.success ? "✓" : "•"} {toolLabel(t.name)}
                  </span>
                ))}
              </div>
            )}
          </div>
        </li>
      ))}
      {interim && (
        <li className="flex justify-end">
          <div className="max-w-[85%] rounded-2xl rounded-br-md border border-dashed border-sky-300 px-4 py-2.5 text-[15px] italic text-sky-700">
            {interim}…
          </div>
        </li>
      )}
      {status === "processing" && (
        <li className="flex items-center gap-2 text-sm text-slate-400">
          <Spinner /> Receptionist is checking…
        </li>
      )}
      <li ref={end} />
    </ol>
  );
}

export default function Receptionist() {
  const a = useVoiceAgent();
  const [draft, setDraft] = useState("");
  const inCall = !["idle", "ended", "starting", "ending"].includes(a.status);
  const s = STATUS_TEXT[a.status];

  const submit = (e) => {
    e.preventDefault();
    if (!draft.trim()) return;
    a.sendText(draft);
    setDraft("");
  };

  return (
    <div className="flex min-h-screen flex-col bg-gradient-to-b from-white to-sky-50/60">
      <header className="border-b border-slate-200/70 bg-white/80 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
          <Logo />
          <nav className="flex items-center gap-4 text-sm">
            <span className="hidden rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-700 ring-1 ring-amber-200 sm:inline">
              Demo — use fictional details
            </span>
            <Link to="/admin" className="text-slate-600 hover:text-slate-900">
              Admin
            </Link>
          </nav>
        </div>
      </header>

      <main className="mx-auto grid w-full max-w-6xl flex-1 gap-6 px-4 py-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        {/* Voice panel */}
        <section className="flex flex-col gap-4">
          <Card className="flex flex-col items-center px-6 py-8 text-center">
            <p className="text-xs font-semibold uppercase tracking-widest text-teal-600">Virtual receptionist</p>
            <h1 className="mt-2 text-2xl font-semibold text-slate-900" aria-live="polite">
              {s.title}
            </h1>
            <p className="mt-1 text-sm text-slate-500">{s.sub}</p>

            <div className="my-8">
              <MicButton status={a.status} onStart={a.start} onToggle={a.toggleMic} />
            </div>

            <Waveform mode={a.status} stream={a.micStream} />

            <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
              {inCall ? (
                <button
                  onClick={a.stop}
                  className="rounded-xl border border-rose-200 bg-white px-4 py-2 text-sm font-medium text-rose-600 hover:bg-rose-50"
                >
                  End conversation
                </button>
              ) : a.status === "ended" ? (
                <button
                  onClick={a.start}
                  className="rounded-xl bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-700"
                >
                  Start a new conversation
                </button>
              ) : null}
              <label className="flex cursor-pointer items-center gap-2 text-sm text-slate-600">
                <input
                  type="checkbox"
                  checked={a.voiceOut}
                  onChange={(e) => a.setVoiceOut(e.target.checked)}
                  className="h-4 w-4 accent-teal-600"
                />
                Spoken replies
              </label>
            </div>

            {a.lastLatency && (
              <p className="mt-4 text-xs text-slate-400">
                Last response: {ms(a.lastLatency.e2e_ms)} total · LLM {ms(a.lastLatency.llm_ms)} · tools{" "}
                {ms(a.lastLatency.tool_ms)}
                {a.lastLatency.stt_ms != null && <> · STT {ms(a.lastLatency.stt_ms)}</>}
              </p>
            )}
          </Card>

          <ErrorBanner message={a.error} onClose={a.dismissError} />
          {a.notice && (
            <div className="rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-800" role="status">
              {a.notice}
            </div>
          )}
          {a.booking && <BookingCard booking={a.booking} />}
          {a.status === "ended" && <SummaryCard summary={a.summary} onClear={a.clearData} />}

          <p className="px-1 text-xs leading-relaxed text-slate-400">
            Audio is processed by your browser's speech service and is not recorded by ClinicVoice. Text transcripts
            are saved so the clinic can review bookings. This assistant handles appointments only and cannot give
            medical advice. In an emergency, call your local emergency number.
          </p>
        </section>

        {/* Transcript panel */}
        <Card className="flex min-h-[420px] flex-col overflow-hidden lg:h-[calc(100vh-7.5rem)]">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
            <h2 className="text-sm font-semibold text-slate-900">Live transcript</h2>
            {!a.micAvailable && <span className="text-xs text-slate-400">Text mode</span>}
          </div>
          <div className="flex-1 overflow-y-auto">
            <Transcript messages={a.messages} interim={a.interim} status={a.status} />
          </div>
          <form onSubmit={submit} className="flex gap-2 border-t border-slate-100 p-3">
            <label htmlFor="msg" className="sr-only">
              Type a message
            </label>
            <input
              id="msg"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              disabled={!inCall}
              placeholder={inCall ? "Type a message instead of speaking…" : "Start a conversation to type"}
              className="flex-1 rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm outline-none focus:border-sky-400 focus:bg-white focus:ring-2 focus:ring-sky-100 disabled:cursor-not-allowed"
              autoComplete="off"
            />
            <button
              type="submit"
              disabled={!inCall || !draft.trim() || a.status === "processing"}
              className="rounded-xl bg-sky-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-sky-700 disabled:opacity-40"
            >
              Send
            </button>
          </form>
        </Card>
      </main>
    </div>
  );
}

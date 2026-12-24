import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Badge, Card, ErrorBanner, formatDateTime, ms } from "../../components/ui.jsx";
import { useAdminAction, useAdminData } from "../../hooks/useAdminData.js";
import { PageHeader } from "./AdminLayout.jsx";

const EVENT_STYLE = {
  stt: "bg-sky-100 text-sky-700",
  llm: "bg-indigo-100 text-indigo-700",
  tool: "bg-teal-100 text-teal-700",
  tts: "bg-amber-100 text-amber-700",
  tts_duration: "bg-amber-50 text-amber-600",
  e2e: "bg-slate-200 text-slate-700",
  turn: "bg-slate-100 text-slate-600",
  error: "bg-rose-100 text-rose-700",
};

function eventText(e) {
  const m = e.metadata || {};
  switch (e.event_type) {
    case "tool":
      return `${m.tool}(${Object.entries(m.args || {}).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(", ")}) → ${m.success ? "success" : m.error}`;
    case "llm":
      return m.purpose === "summary"
        ? "Summary generation"
        : `LLM round ${m.round}${m.function_calls?.length ? ` → called ${m.function_calls.join(", ")}` : " → spoke reply"}${m.prompt_tokens ? ` · ${m.prompt_tokens}/${m.output_tokens ?? 0} tokens` : ""}`;
    case "turn":
      return `Backend turn complete (LLM ${ms(m.llm_ms)}, tools ${ms(m.tool_ms)})${m.error ? ` · error: ${m.error}` : ""}`;
    case "stt":
      return "Speech recognised";
    case "tts":
      return "Speech playback started";
    case "tts_duration":
      return "Speech playback finished";
    case "e2e":
      return `End-to-end response (${m.input || "voice"} input)`;
    case "error":
      return `Error in ${m.stage}: ${m.detail}`;
    default:
      return e.event_type;
  }
}

function Field({ label, children }) {
  return (
    <>
      <dt className="text-slate-500">{label}</dt>
      <dd className="text-slate-900">{children || <span className="text-slate-400">—</span>}</dd>
    </>
  );
}

export default function ConversationDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { data: c, error } = useAdminData(`/conversations/${id}`);
  const [run, action] = useAdminAction();
  const [showRaw, setShowRaw] = useState(false);
  const s = c?.summary;

  const remove = async () => {
    if (!window.confirm(`Delete conversation #${id} and its transcript?`)) return;
    if (await run(`/conversations/${id}`, { method: "DELETE" })) navigate("/admin/conversations");
  };

  return (
    <>
      <Link to="/admin/conversations" className="text-sm text-sky-700 hover:underline">
        ← All conversations
      </Link>
      <div className="mt-2">
        <PageHeader
          title={`Conversation #${id}`}
          subtitle={c ? `Started ${formatDateTime(c.started_at)}${c.ended_at ? ` · ended ${formatDateTime(c.ended_at)}` : " · in progress"}` : ""}
          actions={
            <button onClick={remove} className="rounded-xl border border-rose-200 px-3 py-2 text-sm text-rose-600 hover:bg-rose-50">
              Delete
            </button>
          }
        />
      </div>
      <ErrorBanner message={error || action.error} />

      {c && (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <Card className="overflow-hidden">
            <h2 className="border-b border-slate-100 px-5 py-3 font-semibold text-slate-900">Transcript</h2>
            <ol className="space-y-3 p-5">
              {c.transcript.map((t, i) => (
                <li key={i} className={`flex ${t.role === "user" ? "justify-end" : ""}`}>
                  <div className="max-w-[85%]">
                    <div className={`text-[11px] text-slate-400 ${t.role === "user" ? "text-right" : ""}`}>
                      {t.role === "user" ? "Patient" : "Receptionist"} · {t.ts?.slice(11, 19)}
                    </div>
                    <div
                      className={`mt-0.5 rounded-2xl px-3.5 py-2 text-sm ${
                        t.role === "user" ? "bg-sky-600 text-white" : "bg-slate-100 text-slate-800"
                      }`}
                    >
                      {t.text}
                    </div>
                    {t.tools && (
                      <div className="mt-1 text-[11px] text-teal-700">
                        Tools: {t.tools.map((x) => `${x.name}${x.success ? " ✓" : " ✕"}`).join(", ")}
                      </div>
                    )}
                  </div>
                </li>
              ))}
            </ol>
          </Card>

          <div className="space-y-6">
            <Card className="p-5">
              <h2 className="font-semibold text-slate-900">Summary</h2>
              {s?.narrative && <p className="mt-2 text-sm leading-relaxed text-slate-600">{s.narrative}</p>}
              <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
                <Field label="Patient">{c.patient_name}</Field>
                <Field label="Intent">{(c.intent || "").replaceAll("_", " ")}</Field>
                <Field label="Outcome">
                  <Badge value={c.outcome || "in_progress"} />
                </Field>
                <Field label="Appointment">{c.appointment_id && <span className="font-mono">{c.appointment_id}</span>}</Field>
                <Field label="Doctor">{s?.doctor_requested}</Field>
                <Field label="Date">{s?.appointment_date}</Field>
                <Field label="Unresolved">{s?.unresolved_requests?.length ? s.unresolved_requests.join("; ") : null}</Field>
              </dl>
              {!s && <p className="mt-3 text-xs text-slate-400">A summary is generated when the conversation ends.</p>}
            </Card>

            <Card className="overflow-hidden">
              <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
                <h2 className="font-semibold text-slate-900">Agent timeline</h2>
                <button onClick={() => setShowRaw(!showRaw)} className="text-xs text-sky-700 hover:underline">
                  {showRaw ? "Hide" : "Show"} raw
                </button>
              </div>
              <ol className="max-h-[560px] divide-y divide-slate-50 overflow-y-auto">
                {c.events.length === 0 && <li className="px-5 py-6 text-sm text-slate-400">No events.</li>}
                {c.events.map((e) => (
                  <li key={e.id} className="px-5 py-2.5 text-xs">
                    <div className="flex items-start gap-2">
                      <span className={`shrink-0 rounded px-1.5 py-0.5 font-mono font-semibold uppercase ${EVENT_STYLE[e.event_type] || "bg-slate-100"}`}>
                        {e.event_type}
                      </span>
                      <span className="min-w-0 flex-1 break-words text-slate-700">{eventText(e)}</span>
                      <span className="shrink-0 tabular-nums text-slate-500">{ms(e.latency_ms)}</span>
                    </div>
                    {showRaw && e.metadata && (
                      <pre className="mt-1.5 overflow-x-auto rounded bg-slate-50 p-2 text-[10px] text-slate-500">
                        {JSON.stringify(e.metadata, null, 2)}
                      </pre>
                    )}
                  </li>
                ))}
              </ol>
            </Card>
          </div>
        </div>
      )}
    </>
  );
}

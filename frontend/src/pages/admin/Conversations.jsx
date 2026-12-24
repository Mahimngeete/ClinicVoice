import { Link } from "react-router-dom";
import { Badge, Card, ErrorBanner, formatDateTime } from "../../components/ui.jsx";
import { useAdminData } from "../../hooks/useAdminData.js";
import { PageHeader } from "./AdminLayout.jsx";

function duration(s) {
  if (s == null) return "—";
  return s >= 60 ? `${Math.floor(s / 60)}m ${s % 60}s` : `${s}s`;
}

export default function Conversations() {
  const { data, error } = useAdminData("/conversations", { refreshMs: 15000 });

  return (
    <>
      <PageHeader title="Conversations" subtitle="Every receptionist session with its transcript, outcome and summary." />
      <ErrorBanner message={error} />
      <Card className="overflow-x-auto">
        <table className="w-full min-w-[760px] text-left text-sm">
          <thead className="border-b border-slate-100 bg-slate-50/70 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-5 py-3 font-medium">#</th>
              <th className="px-5 py-3 font-medium">Started</th>
              <th className="px-5 py-3 font-medium">Patient</th>
              <th className="px-5 py-3 font-medium">Intent</th>
              <th className="px-5 py-3 font-medium">Outcome</th>
              <th className="px-5 py-3 font-medium">Booking</th>
              <th className="px-5 py-3 font-medium">Duration</th>
              <th className="px-5 py-3 font-medium">Messages</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data?.length === 0 && (
              <tr>
                <td colSpan={8} className="px-5 py-8 text-center text-slate-400">
                  No conversations yet.
                </td>
              </tr>
            )}
            {data?.map((c) => (
              <tr key={c.conversation_id} className="hover:bg-slate-50/60">
                <td className="px-5 py-3">
                  <Link to={`/admin/conversations/${c.conversation_id}`} className="font-mono text-xs font-semibold text-sky-700 hover:underline">
                    #{c.conversation_id}
                  </Link>
                </td>
                <td className="px-5 py-3 text-slate-600">{formatDateTime(c.started_at)}</td>
                <td className="px-5 py-3 font-medium text-slate-800">{c.patient_name || <span className="text-slate-400">—</span>}</td>
                <td className="px-5 py-3 text-slate-600">{(c.intent || "—").replaceAll("_", " ")}</td>
                <td className="px-5 py-3">
                  <Badge value={c.outcome || (c.ended_at ? "no_action" : "in_progress")} />
                </td>
                <td className="px-5 py-3 font-mono text-xs">{c.appointment_id || "—"}</td>
                <td className="px-5 py-3 text-slate-600">{c.ended_at ? duration(c.duration_seconds) : "in progress"}</td>
                <td className="px-5 py-3 text-slate-600">{c.message_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  );
}

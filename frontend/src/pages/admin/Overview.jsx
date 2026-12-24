import { Link } from "react-router-dom";
import { Badge, Card, ErrorBanner, formatDateTime } from "../../components/ui.jsx";
import { useAdminData } from "../../hooks/useAdminData.js";
import { PageHeader } from "./AdminLayout.jsx";

function Stat({ label, value, tone }) {
  return (
    <Card className="p-5">
      <p className="text-sm text-slate-500">{label}</p>
      <p className={`mt-2 text-3xl font-semibold tabular-nums ${tone}`}>{value ?? "—"}</p>
    </Card>
  );
}

export default function Overview() {
  const { data, error } = useAdminData("/metrics/overview", { refreshMs: 10000 });

  return (
    <>
      <PageHeader title="Overview" subtitle="Live clinic activity. Refreshes every 10 seconds." />
      <ErrorBanner message={error} />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Total appointments" value={data?.total_appointments} tone="text-slate-900" />
        <Stat label="Today" value={data?.todays_appointments} tone="text-sky-700" />
        <Stat label="Upcoming" value={data?.upcoming_appointments} tone="text-teal-700" />
        <Stat label="Cancelled" value={data?.cancelled_appointments} tone="text-rose-600" />
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4">
        <Stat label="Conversations" value={data?.total_conversations} tone="text-slate-900" />
        <Stat
          label="Conversations that booked"
          value={
            data
              ? `${data.conversations_with_booking}${data.total_conversations ? ` (${Math.round((100 * data.conversations_with_booking) / data.total_conversations)}%)` : ""}`
              : null
          }
          tone="text-emerald-700"
        />
      </div>

      <Card className="mt-6 overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
          <h2 className="font-semibold text-slate-900">Recent conversations</h2>
          <Link to="/admin/conversations" className="text-sm text-sky-700 hover:underline">
            View all
          </Link>
        </div>
        <ul className="divide-y divide-slate-100">
          {data?.recent_conversations?.length === 0 && <li className="px-5 py-6 text-sm text-slate-400">No conversations yet.</li>}
          {data?.recent_conversations?.map((c) => (
            <li key={c.conversation_id}>
              <Link to={`/admin/conversations/${c.conversation_id}`} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-5 py-3 hover:bg-slate-50">
                <span className="w-14 font-mono text-xs text-slate-400">#{c.conversation_id}</span>
                <span className="min-w-32 flex-1 text-sm font-medium text-slate-800">{c.patient_name || "Unknown caller"}</span>
                <span className="text-xs text-slate-500">{(c.intent || "—").replaceAll("_", " ")}</span>
                <Badge value={c.outcome || (c.ended_at ? "no_action" : "in_progress")} />
                <span className="w-28 text-right text-xs text-slate-400">{formatDateTime(c.started_at)}</span>
              </Link>
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}

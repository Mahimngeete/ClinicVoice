import { useMemo, useState } from "react";
import { Badge, Card, ErrorBanner, formatDate, formatTime } from "../../components/ui.jsx";
import { useAdminAction, useAdminData } from "../../hooks/useAdminData.js";
import { PageHeader } from "./AdminLayout.jsx";

export default function Appointments() {
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [doctorId, setDoctorId] = useState("");

  const query = useMemo(() => {
    const p = new URLSearchParams();
    if (status) p.set("status", status);
    if (search.trim()) p.set("search", search.trim());
    if (doctorId) p.set("doctor_id", doctorId);
    const s = p.toString();
    return `/appointments${s ? `?${s}` : ""}`;
  }, [status, search, doctorId]);

  const { data, error, reload } = useAdminData(query, { refreshMs: 15000 });
  const doctors = useAdminData("/doctors?include_inactive=true").data;
  const [run, action] = useAdminAction();

  const cancel = async (a) => {
    if (!window.confirm(`Cancel ${a.appointment_id} for ${a.patient_name}?`)) return;
    if (await run(`/appointments/${a.appointment_id}/cancel`, { method: "POST", body: { reason: "Cancelled by admin" } })) reload();
  };

  return (
    <>
      <PageHeader title="Appointments" subtitle="Every booking made by the receptionist or by staff." />
      <div className="mb-4 flex flex-wrap gap-3">
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search patient name…"
          aria-label="Search patient name"
          className="w-56 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm outline-none focus:border-sky-400 focus:ring-2 focus:ring-sky-100"
        />
        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          aria-label="Filter by status"
          className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
        >
          <option value="">All statuses</option>
          <option value="booked">Booked</option>
          <option value="cancelled">Cancelled</option>
        </select>
        <select
          value={doctorId}
          onChange={(e) => setDoctorId(e.target.value)}
          aria-label="Filter by doctor"
          className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
        >
          <option value="">All doctors</option>
          {doctors?.map((d) => (
            <option key={d.doctor_id} value={d.doctor_id}>
              {d.name}
            </option>
          ))}
        </select>
      </div>

      <ErrorBanner message={error || action.error} onClose={action.error ? action.clearError : undefined} />

      <Card className="mt-2 overflow-x-auto">
        <table className="w-full min-w-[760px] text-left text-sm">
          <thead className="border-b border-slate-100 bg-slate-50/70 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-5 py-3 font-medium">ID</th>
              <th className="px-5 py-3 font-medium">Patient</th>
              <th className="px-5 py-3 font-medium">Doctor</th>
              <th className="px-5 py-3 font-medium">Date</th>
              <th className="px-5 py-3 font-medium">Time</th>
              <th className="px-5 py-3 font-medium">Status</th>
              <th className="px-5 py-3" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data?.length === 0 && (
              <tr>
                <td colSpan={7} className="px-5 py-8 text-center text-slate-400">
                  No appointments found.
                </td>
              </tr>
            )}
            {data?.map((a) => (
              <tr key={a.appointment_id} className="hover:bg-slate-50/60">
                <td className="px-5 py-3 font-mono text-xs font-semibold text-slate-700">{a.appointment_id}</td>
                <td className="px-5 py-3">
                  <div className="font-medium text-slate-900">{a.patient_name}</div>
                  {a.phone_number && <div className="text-xs text-slate-400">{a.phone_number}</div>}
                </td>
                <td className="px-5 py-3">
                  <div className="text-slate-800">{a.doctor_name}</div>
                  <div className="text-xs text-slate-400">{a.specialization}</div>
                </td>
                <td className="px-5 py-3 text-slate-700">{formatDate(a.appointment_date)}</td>
                <td className="px-5 py-3 text-slate-700">{formatTime(a.appointment_time)}</td>
                <td className="px-5 py-3">
                  <Badge value={a.status} />
                </td>
                <td className="px-5 py-3 text-right">
                  {a.status === "booked" && (
                    <button
                      onClick={() => cancel(a)}
                      disabled={action.busy}
                      className="rounded-lg px-2.5 py-1 text-xs font-medium text-rose-600 hover:bg-rose-50"
                    >
                      Cancel
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  );
}

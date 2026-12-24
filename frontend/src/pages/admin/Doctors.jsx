import { Badge, Card, ErrorBanner } from "../../components/ui.jsx";
import { useAdminAction, useAdminData } from "../../hooks/useAdminData.js";
import { PageHeader } from "./AdminLayout.jsx";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export default function Doctors() {
  const { data, error, reload } = useAdminData("/doctors?include_inactive=true");
  const [run, action] = useAdminAction();

  const toggle = async (d) => {
    if (await run(`/doctors/${d.doctor_id}`, { method: "PATCH", body: { is_active: !d.is_active } })) reload();
  };

  return (
    <>
      <PageHeader
        title="Doctors"
        subtitle="Fictional demo doctors. Inactive doctors are hidden from the receptionist and cannot be booked."
      />
      <ErrorBanner message={error || action.error} onClose={action.error ? action.clearError : undefined} />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {data?.map((d) => (
          <Card key={d.doctor_id} className={`p-5 ${d.is_active ? "" : "opacity-70"}`}>
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3">
                <span className="grid h-11 w-11 place-items-center rounded-full bg-gradient-to-br from-sky-100 to-teal-100 font-semibold text-sky-700">
                  {d.name.replace("Dr. ", "").split(" ").map((p) => p[0]).join("")}
                </span>
                <div>
                  <h2 className="font-semibold text-slate-900">{d.name}</h2>
                  <p className="text-sm text-teal-700">{d.specialization}</p>
                </div>
              </div>
              <Badge value={d.is_active ? "active" : "inactive"} />
            </div>

            <div className="mt-4 flex gap-1">
              {DAYS.map((day) => (
                <span
                  key={day}
                  className={`flex-1 rounded-md py-1 text-center text-[11px] font-medium ${
                    d.available_days.includes(day) ? "bg-sky-50 text-sky-700" : "bg-slate-50 text-slate-300"
                  }`}
                >
                  {day}
                </span>
              ))}
            </div>

            <dl className="mt-4 grid grid-cols-2 gap-y-1.5 text-sm">
              <dt className="text-slate-500">Hours</dt>
              <dd className="text-slate-800">{d.working_hours}</dd>
              <dt className="text-slate-500">Break</dt>
              <dd className="text-slate-800">{d.break || "—"}</dd>
              <dt className="text-slate-500">Slot length</dt>
              <dd className="text-slate-800">{d.slot_duration_minutes} min</dd>
              <dt className="text-slate-500">Doctor ID</dt>
              <dd className="text-slate-800">{d.doctor_id}</dd>
            </dl>

            <button
              onClick={() => toggle(d)}
              disabled={action.busy}
              className={`mt-5 w-full rounded-xl border py-2 text-sm font-medium ${
                d.is_active
                  ? "border-slate-200 text-slate-600 hover:bg-slate-50"
                  : "border-sky-200 bg-sky-50 text-sky-700 hover:bg-sky-100"
              }`}
            >
              {d.is_active ? "Deactivate" : "Activate"}
            </button>
          </Card>
        ))}
      </div>
    </>
  );
}

import { useState } from "react";
import { Link, Navigate, NavLink, Outlet, useNavigate } from "react-router-dom";
import { getToken, setToken } from "../../api.js";
import { Logo } from "../../components/ui.jsx";

const NAV = [
  { to: "/admin", label: "Overview", end: true, icon: "M3 13h8V3H3v10Zm0 8h8v-6H3v6Zm10 0h8V11h-8v10Zm0-18v6h8V3h-8Z" },
  { to: "/admin/appointments", label: "Appointments", icon: "M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z" },
  { to: "/admin/doctors", label: "Doctors", icon: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-7 9a7 7 0 0 1 14 0" },
  { to: "/admin/conversations", label: "Conversations", icon: "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v10Z" },
  { to: "/admin/performance", label: "Performance", icon: "M22 12h-4l-3 9L9 3l-3 9H2" },
];

export default function AdminLayout() {
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  if (!getToken()) return <Navigate to="/admin/login" replace />;

  const logout = () => {
    setToken(null);
    navigate("/admin/login");
  };

  const nav = (
    <nav className="flex flex-col gap-1">
      {NAV.map((n) => (
        <NavLink
          key={n.to}
          to={n.to}
          end={n.end}
          onClick={() => setOpen(false)}
          className={({ isActive }) =>
            `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
              isActive ? "bg-sky-50 text-sky-700" : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
            }`
          }
        >
          <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d={n.icon} />
          </svg>
          {n.label}
        </NavLink>
      ))}
    </nav>
  );

  return (
    <div className="min-h-screen bg-slate-50 lg:flex">
      <aside className="hidden w-60 shrink-0 flex-col border-r border-slate-200 bg-white p-4 lg:flex">
        <div className="mb-6 px-2">
          <Logo to="/admin" />
        </div>
        {nav}
        <div className="mt-auto space-y-1 border-t border-slate-100 pt-4 text-sm">
          <Link to="/receptionist" className="block rounded-lg px-3 py-2 text-slate-600 hover:bg-slate-50">
            Open receptionist ↗
          </Link>
          <button onClick={logout} className="w-full rounded-lg px-3 py-2 text-left text-slate-600 hover:bg-slate-50">
            Log out
          </button>
        </div>
      </aside>

      <div className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3 lg:hidden">
        <Logo to="/admin" />
        <button onClick={() => setOpen(!open)} className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm" aria-expanded={open}>
          Menu
        </button>
      </div>
      {open && (
        <div className="border-b border-slate-200 bg-white p-3 lg:hidden">
          {nav}
          <button onClick={logout} className="mt-2 w-full rounded-lg px-3 py-2 text-left text-sm text-slate-600 hover:bg-slate-50">
            Log out
          </button>
        </div>
      )}

      <main className="min-w-0 flex-1 p-4 sm:p-8">
        <Outlet />
      </main>
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions}
    </div>
  );
}

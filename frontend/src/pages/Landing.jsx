import { Link } from "react-router-dom";
import { Logo } from "../components/ui.jsx";

const FEATURES = [
  { title: "Talk, don't fill forms", body: "Patients book, reschedule or cancel by simply speaking, with live transcripts on screen." },
  { title: "Real availability", body: "Every slot offered comes from the clinic's schedule. The assistant can't invent times." },
  { title: "No double bookings", body: "Bookings are checked again and locked in the database, even when two people ask at once." },
  { title: "Full visibility", body: "Staff see every appointment, transcript, summary and response time in one dashboard." },
];

export default function Landing() {
  return (
    <div className="min-h-screen bg-white">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4">
        <Logo />
        <Link to="/admin" className="text-sm font-medium text-slate-600 hover:text-slate-900">
          Admin dashboard
        </Link>
      </header>

      <main>
        <section className="relative overflow-hidden">
          <div className="absolute inset-0 -z-10 bg-[radial-gradient(60%_60%_at_70%_20%,var(--color-sky-100),transparent),radial-gradient(40%_50%_at_10%_80%,var(--color-teal-50),transparent)]" />
          <div className="mx-auto max-w-6xl px-4 pb-20 pt-16 sm:pt-24">
            <p className="inline-flex rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-700 ring-1 ring-teal-200">
              AI virtual receptionist
            </p>
            <h1 className="mt-5 max-w-3xl text-4xl font-semibold tracking-tight text-slate-900 sm:text-6xl">
              Your clinic's front desk, <span className="bg-gradient-to-r from-sky-600 to-teal-500 bg-clip-text text-transparent">always answering.</span>
            </h1>
            <p className="mt-5 max-w-2xl text-lg text-slate-600">
              ClinicVoice talks with patients in natural speech, checks doctors' real schedules and books, moves or
              cancels appointments without anyone touching a form.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link
                to="/receptionist"
                className="inline-flex items-center gap-2 rounded-xl bg-sky-600 px-5 py-3 font-medium text-white shadow-lg shadow-sky-600/20 hover:bg-sky-700"
              >
                <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                  <path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Z" />
                  <path d="M19 11a7 7 0 0 1-14 0M12 18v3" />
                </svg>
                Start a conversation
              </Link>
              <Link
                to="/admin"
                className="rounded-xl border border-slate-200 bg-white px-5 py-3 font-medium text-slate-700 hover:bg-slate-50"
              >
                Open dashboard
              </Link>
            </div>
            <p className="mt-4 text-sm text-slate-400">Works best in Chrome or Edge. You can also type instead of speaking.</p>
          </div>
        </section>

        <section className="mx-auto grid max-w-6xl gap-4 px-4 pb-20 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map((f) => (
            <div key={f.title} className="rounded-2xl border border-slate-200 p-5">
              <h3 className="font-semibold text-slate-900">{f.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">{f.body}</p>
            </div>
          ))}
        </section>
      </main>

      <footer className="border-t border-slate-100 py-6 text-center text-xs text-slate-400">
        Demonstration project with fictional clinic data. Not for medical advice.
      </footer>
    </div>
  );
}

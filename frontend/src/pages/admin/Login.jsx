import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, setToken } from "../../api.js";
import { Card, ErrorBanner, Logo, Spinner } from "../../components/ui.jsx";

export default function Login() {
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { token } = await api("/admin/login", { method: "POST", body: { password } });
      setToken(token);
      navigate("/admin", { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid min-h-screen place-items-center bg-gradient-to-b from-white to-sky-50 px-4">
      <Card className="w-full max-w-sm p-8">
        <Logo />
        <h1 className="mt-6 text-xl font-semibold text-slate-900">Clinic admin</h1>
        <p className="mt-1 text-sm text-slate-500">Sign in to view appointments and conversations.</p>
        <form onSubmit={submit} className="mt-6 space-y-4">
          <div>
            <label htmlFor="pw" className="text-sm font-medium text-slate-700">
              Password
            </label>
            <input
              id="pw"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoFocus
              className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm outline-none focus:border-sky-400 focus:ring-2 focus:ring-sky-100"
            />
          </div>
          <ErrorBanner message={error} />
          <button
            type="submit"
            disabled={busy || !password}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-sky-600 py-2.5 text-sm font-medium text-white hover:bg-sky-700 disabled:opacity-50"
          >
            {busy && <Spinner />} Sign in
          </button>
        </form>
      </Card>
    </div>
  );
}

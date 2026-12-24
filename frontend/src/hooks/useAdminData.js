import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, setToken } from "../api.js";

/** Fetch an admin endpoint; redirects to login on 401. */
export function useAdminData(path, { refreshMs } = {}) {
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const latestRequest = useRef(0);

  const load = useCallback(async () => {
    const request = ++latestRequest.current;
    const isStale = () => request !== latestRequest.current;
    try {
      const d = await api(path, { admin: true });
      if (isStale()) return; // a newer request (e.g. a changed filter) replaced this one
      setData(d);
      setError(null);
    } catch (e) {
      if (isStale()) return;
      if (e.status === 401) {
        setToken(null);
        navigate("/admin/login", { replace: true });
        return;
      }
      setError(e.message);
    }
  }, [path, navigate]);

  useEffect(() => {
    load();
    const id = refreshMs && setInterval(load, refreshMs);
    return () => {
      clearInterval(id);
      latestRequest.current++; // ignore responses that arrive after leaving
    };
  }, [load, refreshMs]);

  return { data, error, reload: load };
}

/** Run an admin mutation; returns [run, { busy, error }]. */
export function useAdminAction() {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const run = useCallback(
    async (path, opts) => {
      setBusy(true);
      setError(null);
      try {
        return (await api(path, { ...opts, admin: true })) ?? true; // 204 -> true; failures -> null
      } catch (e) {
        if (e.status === 401) {
          setToken(null);
          navigate("/admin/login", { replace: true });
        } else setError(e.message);
        return null;
      } finally {
        setBusy(false);
      }
    },
    [navigate]
  );
  return [run, { busy, error, clearError: () => setError(null) }];
}

import { useState } from "react";
import { Card, ErrorBanner, formatDateTime, ms } from "../../components/ui.jsx";
import { useAdminData } from "../../hooks/useAdminData.js";
import { PageHeader } from "./AdminLayout.jsx";

const HEADLINE = ["e2e", "turn", "llm", "stt"];

/** Single-series bar chart of recent response latencies, with per-bar hover tooltip. */
function LatencyBars({ points, label }) {
  const [hover, setHover] = useState(null);
  if (!points.length) {
    return <p className="py-10 text-center text-sm text-slate-400">No measurements yet. Have a conversation first.</p>;
  }
  const W = 720;
  const H = 200;
  const padL = 44;
  const padB = 8;
  const max = Math.max(...points.map((p) => p.ms)) * 1.1 || 1;
  const step = (W - padL) / points.length;
  const barW = Math.max(2, Math.min(22, step - 2)); // 2px surface gap between bars
  const ticks = [0, max / 2, max].map((v) => Math.round(v));
  const y = (v) => H - padB - (v / max) * (H - padB - 8);

  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-56 w-full" role="img" aria-label={`${label}, last ${points.length} responses`}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={padL} x2={W} y1={y(t)} y2={y(t)} stroke="currentColor" className="text-slate-100" />
            <text x={padL - 6} y={y(t) + 4} textAnchor="end" className="fill-slate-400 text-[11px]">
              {t >= 1000 ? `${(t / 1000).toFixed(1)}s` : `${t}ms`}
            </text>
          </g>
        ))}
        {points.map((p, i) => {
          const x = padL + i * step + (step - barW) / 2;
          const top = y(p.ms);
          const h = Math.max(1, H - padB - top);
          const r = Math.min(4, barW / 2, h);
          return (
            <g key={i} onMouseEnter={() => setHover({ i, p })} onMouseLeave={() => setHover(null)}>
              {/* hit target larger than the mark */}
              <rect x={padL + i * step} y={0} width={step} height={H} fill="transparent" />
              <path
                d={`M${x},${H - padB} V${top + r} Q${x},${top} ${x + r},${top} H${x + barW - r} Q${x + barW},${top} ${x + barW},${top + r} V${H - padB} Z`}
                className={hover?.i === i ? "fill-sky-700" : "fill-sky-500"}
              />
            </g>
          );
        })}
        <line x1={padL} x2={W} y1={H - padB} y2={H - padB} stroke="currentColor" className="text-slate-300" />
      </svg>
      {hover && (
        <div
          className="pointer-events-none absolute top-0 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-lg"
          style={{ left: `${Math.min(80, ((padL + hover.i * step) / W) * 100)}%` }}
        >
          <div className="font-semibold text-slate-900">{ms(hover.p.ms)}</div>
          <div className="text-slate-500">{formatDateTime(hover.p.ts)}</div>
        </div>
      )}
    </div>
  );
}

export default function Performance() {
  const { data, error } = useAdminData("/metrics/latency", { refreshMs: 15000 });
  const stages = data?.stages || [];
  const byKey = Object.fromEntries(stages.map((s) => [s.key, s]));
  const e2e = (data?.recent || []).filter((r) => r.type === "e2e");
  const series = e2e.length ? e2e : (data?.recent || []).filter((r) => r.type === "turn");
  const seriesLabel = e2e.length ? "End-to-end response latency" : "Backend turn latency";

  return (
    <>
      <PageHeader
        title="Performance"
        subtitle="Measured latency for every stage of the voice pipeline. Browser stages are reported by the patient's browser."
      />
      <ErrorBanner message={error} />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {HEADLINE.map((k) => (
          <Card key={k} className="p-5">
            <p className="text-sm text-slate-500">{byKey[k]?.label || k}</p>
            <p className="mt-2 text-3xl font-semibold tabular-nums text-slate-900">{ms(byKey[k]?.avg_ms)}</p>
            <p className="mt-1 text-xs text-slate-400">
              avg · p95 {ms(byKey[k]?.p95_ms)} · n={byKey[k]?.count ?? 0}
            </p>
          </Card>
        ))}
      </div>

      <Card className="mt-6 p-5">
        <h2 className="font-semibold text-slate-900">{seriesLabel}</h2>
        <p className="text-sm text-slate-500">Last {series.length} responses, oldest on the left. Hover a bar for details.</p>
        <div className="mt-4">
          <LatencyBars points={series} label={seriesLabel} />
        </div>
      </Card>

      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <Card className="overflow-x-auto">
          <h2 className="border-b border-slate-100 px-5 py-3 font-semibold text-slate-900">All stages</h2>
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-5 py-2 font-medium">Stage</th>
                <th className="px-3 py-2 text-right font-medium">Count</th>
                <th className="px-3 py-2 text-right font-medium">Avg</th>
                <th className="px-3 py-2 text-right font-medium">p50</th>
                <th className="px-3 py-2 text-right font-medium">p95</th>
                <th className="px-5 py-2 text-right font-medium">Max</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 tabular-nums">
              {stages.map((s) => (
                <tr key={s.key}>
                  <td className="px-5 py-2.5 text-slate-800">{s.label}</td>
                  <td className="px-3 py-2.5 text-right text-slate-600">{s.count}</td>
                  <td className="px-3 py-2.5 text-right text-slate-900">{ms(s.avg_ms)}</td>
                  <td className="px-3 py-2.5 text-right text-slate-600">{ms(s.p50_ms)}</td>
                  <td className="px-3 py-2.5 text-right text-slate-600">{ms(s.p95_ms)}</td>
                  <td className="px-5 py-2.5 text-right text-slate-600">{ms(s.max_ms)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>

        <Card className="overflow-x-auto">
          <h2 className="border-b border-slate-100 px-5 py-3 font-semibold text-slate-900">Tool execution</h2>
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-5 py-2 font-medium">Tool</th>
                <th className="px-3 py-2 text-right font-medium">Calls</th>
                <th className="px-3 py-2 text-right font-medium">Success</th>
                <th className="px-5 py-2 text-right font-medium">Avg time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 tabular-nums">
              {data?.tools?.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-5 py-6 text-center text-slate-400">
                    No tool calls yet.
                  </td>
                </tr>
              )}
              {data?.tools?.map((t) => (
                <tr key={t.tool}>
                  <td className="px-5 py-2.5 font-mono text-xs text-slate-800">{t.tool}</td>
                  <td className="px-3 py-2.5 text-right text-slate-600">{t.calls}</td>
                  <td className="px-3 py-2.5 text-right text-slate-900">{Math.round(t.success_rate * 100)}%</td>
                  <td className="px-5 py-2.5 text-right text-slate-600">{ms(t.avg_ms)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="px-5 pb-4 pt-2 text-xs text-slate-400">
            “Success” counts calls the backend accepted. Rejections such as a taken slot or a missing confirmation are
            expected safety behavior.
          </p>
        </Card>
      </div>
    </>
  );
}

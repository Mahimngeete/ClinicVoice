import { useEffect, useRef, useState } from "react";

const BARS = 28;

/** Live microphone level (0..1) from a MediaStream, while `active`. */
function useMicLevels(stream, active) {
  const [levels, setLevels] = useState(() => Array(BARS).fill(0));
  const raf = useRef(0);

  useEffect(() => {
    if (!stream || !active) {
      setLevels(Array(BARS).fill(0));
      return;
    }
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    const ctx = new Ctx();
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 128;
    analyser.smoothingTimeConstant = 0.75;
    const src = ctx.createMediaStreamSource(stream);
    src.connect(analyser);
    const data = new Uint8Array(analyser.frequencyBinCount);
    let last = 0;
    const loop = (t) => {
      raf.current = requestAnimationFrame(loop);
      if (t - last < 40) return;
      last = t;
      analyser.getByteFrequencyData(data);
      const next = Array.from({ length: BARS }, (_, i) => {
        const idx = Math.floor((Math.abs(i - BARS / 2) / (BARS / 2)) * (data.length * 0.6));
        return Math.min(1, data[idx] / 200);
      });
      setLevels(next);
    };
    raf.current = requestAnimationFrame(loop);
    return () => {
      cancelAnimationFrame(raf.current);
      src.disconnect();
      ctx.close().catch(() => {});
    };
  }, [stream, active]);

  return levels;
}

export default function Waveform({ mode, stream }) {
  const levels = useMicLevels(stream, mode === "listening");
  const color =
    mode === "listening" ? "bg-sky-500" : mode === "speaking" ? "bg-teal-500" : mode === "processing" ? "bg-indigo-400" : "bg-slate-300";

  return (
    <div className="flex h-16 items-center justify-center gap-[3px]" aria-hidden="true">
      {levels.map((lvl, i) => {
        let style;
        if (mode === "listening") {
          style = { transform: `scaleY(${0.12 + lvl * 0.88})`, transition: "transform 60ms linear" };
        } else if (mode === "speaking" || mode === "processing") {
          style = {
            animation: `wave ${mode === "speaking" ? 0.9 : 1.6}s ease-in-out ${(i % 7) * 0.09}s infinite`,
            transform: "scaleY(0.35)",
          };
        } else {
          style = { transform: "scaleY(0.12)" };
        }
        return <span key={i} className={`h-full w-[5px] origin-center rounded-full ${color}`} style={style} />;
      })}
    </div>
  );
}

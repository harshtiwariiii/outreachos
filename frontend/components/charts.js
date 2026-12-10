"use client";

// Dependency-free SVG charts. Colours come from CSS custom properties that
// were checked with the palette validator (categorical: 3 slots all-pairs in
// light + dark; stage ramp: ordinal). Text always uses text tokens.

import { useEffect, useRef, useState } from "react";
import { STAGE_LABEL, STAGES, shortDate } from "@/lib/format";
import { IconTable } from "./Icons";

function useWidth() {
  const ref = useRef(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    if (!ref.current) return undefined;
    const ro = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref, width];
}

const niceMax = (v) => {
  if (v <= 4) return 4;
  const step = Math.pow(10, Math.floor(Math.log10(v)));
  const n = Math.ceil(v / step);
  return (n <= 2 ? 2 : n <= 5 ? 5 : 10) * step;
};

/* ------------------------------------------------------------------ stage funnel */
// Ordinal horizontal bars: one hue, darker = later stage.
export function StageFunnel({ distribution, onSelect }) {
  const max = Math.max(1, ...distribution.map((d) => d.count));
  const [hover, setHover] = useState(null);
  return (
    <div className="funnel" role="list" aria-label="Accounts by buying stage">
      {STAGES.map((stage, i) => {
        const d = distribution.find((x) => x.stage === stage) || { count: 0 };
        return (
          <div
            key={stage}
            className="funnel-row"
            role="listitem"
            onMouseEnter={() => setHover(stage)}
            onMouseLeave={() => setHover(null)}
            onClick={onSelect ? () => onSelect(stage) : undefined}
            style={{ cursor: onSelect ? "pointer" : "default" }}
            title={`${STAGE_LABEL[stage]}: ${d.count} account(s)`}
          >
            <span className="label">{STAGE_LABEL[stage]}</span>
            <div className="funnel-track">
              <div
                className={`funnel-bar mark ${hover && hover !== stage ? "dim" : ""}`}
                style={{ width: `${(d.count / max) * 100}%`, background: `var(--stage-${i + 1})` }}
              />
            </div>
            <span className="val">{d.count}</span>
          </div>
        );
      })}
    </div>
  );
}

/* ------------------------------------------------------------------ trend lines */
// Multi-series line chart (same unit, one axis) with crosshair tooltip,
// legend, end labels and a table view.
export function TrendChart({ points, series, height = 220 }) {
  const [ref, width] = useWidth();
  const [hoverIdx, setHoverIdx] = useState(null);
  const [asTable, setAsTable] = useState(false);
  const pad = { top: 12, right: 92, bottom: 26, left: 30 };
  const innerW = Math.max(10, width - pad.left - pad.right);
  const innerH = height - pad.top - pad.bottom;
  const maxVal = niceMax(Math.max(1, ...points.flatMap((p) => series.map((s) => p[s.key]))));
  const x = (i) => pad.left + (points.length <= 1 ? innerW / 2 : (i / (points.length - 1)) * innerW);
  const y = (v) => pad.top + innerH - (v / maxVal) * innerH;
  const ticks = [0, maxVal / 2, maxVal];

  const onMove = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const px = e.clientX - rect.left;
    const i = Math.round(((px - pad.left) / innerW) * (points.length - 1));
    setHoverIdx(Math.max(0, Math.min(points.length - 1, i)));
  };

  // End labels: nudge apart if they would collide (keep a leader to the line end).
  const last = points.length - 1;
  const ends = series
    .map((s) => ({ ...s, v: points[last]?.[s.key] ?? 0 }))
    .map((s) => ({ ...s, ly: y(s.v) }))
    .sort((a, b) => a.ly - b.ly);
  for (let i = 1; i < ends.length; i++) {
    if (ends[i].ly - ends[i - 1].ly < 14) ends[i].ly = ends[i - 1].ly + 14;
  }

  return (
    <div>
      <div className="row-between" style={{ marginBottom: 10 }}>
        <div className="legend">
          {series.map((s) => (
            <span key={s.key}><span className="key-line" style={{ background: s.color }} />{s.label}</span>
          ))}
        </div>
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => setAsTable((v) => !v)} aria-pressed={asTable}>
          <IconTable /> {asTable ? "Chart" : "Table"}
        </button>
      </div>
      {asTable ? (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr><th>Week of</th>{series.map((s) => <th key={s.key} className="num">{s.label}</th>)}</tr>
            </thead>
            <tbody>
              {points.map((p) => (
                <tr key={p.week_start}>
                  <td>{shortDate(p.week_start)}</td>
                  {series.map((s) => <td key={s.key} className="num">{p[s.key]}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="chart" ref={ref}>
          {width > 0 && (
            <svg height={height} role="img" aria-label="Weekly activity trend">
              {ticks.map((t) => (
                <g key={t}>
                  <line className={t === 0 ? "axis-line" : "grid-line"} x1={pad.left} x2={pad.left + innerW} y1={y(t)} y2={y(t)} />
                  <text x={pad.left - 8} y={y(t) + 4} textAnchor="end" className="tabular">{t}</text>
                </g>
              ))}
              {points.map((p, i) =>
                i % (points.length > 6 ? 2 : 1) === 0 || i === last ? (
                  <text key={p.week_start} x={x(i)} y={height - 6} textAnchor="middle">{shortDate(p.week_start)}</text>
                ) : null
              )}
              {hoverIdx !== null && (
                <line className="axis-line" x1={x(hoverIdx)} x2={x(hoverIdx)} y1={pad.top} y2={pad.top + innerH} />
              )}
              {series.map((s) => (
                <g key={s.key}>
                  <path
                    d={points.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p[s.key])}`).join(" ")}
                    fill="none" stroke={s.color} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round"
                  />
                  <circle cx={x(last)} cy={y(points[last]?.[s.key] ?? 0)} r="4" fill={s.color} stroke="var(--surface)" strokeWidth="2" />
                  {hoverIdx !== null && (
                    <circle cx={x(hoverIdx)} cy={y(points[hoverIdx][s.key])} r="4" fill={s.color} stroke="var(--surface)" strokeWidth="2" />
                  )}
                </g>
              ))}
              {ends.map((s) => (
                <g key={s.key}>
                  {Math.abs(s.ly - y(s.v)) > 2 && (
                    <line x1={x(last) + 6} y1={y(s.v)} x2={x(last) + 12} y2={s.ly} stroke="var(--axis)" />
                  )}
                  <text x={x(last) + 14} y={s.ly + 4}>
                    <tspan className="value-label">{s.v}</tspan> {s.short || s.label}
                  </text>
                </g>
              ))}
              <rect
                className="hit" x={pad.left - 10} y={pad.top} width={innerW + 20} height={innerH}
                onPointerMove={onMove} onPointerLeave={() => setHoverIdx(null)}
              />
            </svg>
          )}
          {hoverIdx !== null && width > 0 && (
            <div className="tooltip" style={{ left: x(hoverIdx), top: pad.top + 4 }}>
              <div className="tt-title">Week of {shortDate(points[hoverIdx].week_start)}</div>
              {series.map((s) => (
                <div className="tt-row" key={s.key}>
                  <span className="key" style={{ background: s.color }} />
                  <strong>{points[hoverIdx][s.key]}</strong>
                  <span>{s.label}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ bar list */
// Single-series horizontal bars (no legend needed; the card title names it).
export function BarList({ items, valueLabel = "" }) {
  const max = Math.max(1, ...items.map((i) => i.value));
  const [hover, setHover] = useState(null);
  return (
    <div className="funnel" role="list">
      {items.map((item) => (
        <div
          key={item.key}
          className="funnel-row"
          role="listitem"
          style={{ gridTemplateColumns: "150px 1fr 30px" }}
          onMouseEnter={() => setHover(item.key)}
          onMouseLeave={() => setHover(null)}
          title={`${item.label}: ${item.value} ${valueLabel}`}
        >
          <span className="label truncate">{item.label}</span>
          <div className="funnel-track" style={{ height: 14 }}>
            <div
              className={`funnel-bar mark ${hover && hover !== item.key ? "dim" : ""}`}
              style={{ width: `${(item.value / max) * 100}%`, background: "var(--series-1)" }}
            />
          </div>
          <span className="val">{item.value}</span>
        </div>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ score ring */
export function ScoreRing({ score, size = 132, caption = "intent score" }) {
  const r = 52;
  const c = 2 * Math.PI * r;
  const v = score ?? 0;
  return (
    <div className="ring-wrap" style={{ width: size, height: size }}>
      <svg viewBox="0 0 120 120" aria-hidden>
        <circle cx="60" cy="60" r={r} fill="none" stroke="var(--grid)" strokeWidth="9" />
        {score !== null && score !== undefined && (
          <circle
            cx="60" cy="60" r={r} fill="none" stroke="var(--accent)" strokeWidth="9" strokeLinecap="round"
            strokeDasharray={`${(v / 100) * c} ${c}`} style={{ transition: "stroke-dasharray 0.5s ease" }}
          />
        )}
      </svg>
      <div className="ring-center">
        <div>
          <div className="big tabular">{score ?? "—"}</div>
          <div className="cap">{caption}</div>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ score history */
export function ScoreHistory({ analyses, height = 120 }) {
  const [ref, width] = useWidth();
  const [hoverIdx, setHoverIdx] = useState(null);
  const pts = [...analyses].reverse(); // oldest first
  if (pts.length < 2) {
    return <p className="muted small">Run the analysis again after new signals arrive to see the score trend.</p>;
  }
  const pad = { top: 10, right: 34, bottom: 22, left: 28 };
  const innerW = Math.max(10, width - pad.left - pad.right);
  const innerH = height - pad.top - pad.bottom;
  const x = (i) => pad.left + (i / (pts.length - 1)) * innerW;
  const y = (v) => pad.top + innerH - (v / 100) * innerH;
  const last = pts.length - 1;
  const onMove = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const i = Math.round(((e.clientX - rect.left - pad.left) / innerW) * last);
    setHoverIdx(Math.max(0, Math.min(last, i)));
  };
  return (
    <div className="chart" ref={ref}>
      {width > 0 && (
        <svg height={height} role="img" aria-label="Intent score history">
          {[0, 50, 100].map((t) => (
            <g key={t}>
              <line className={t === 0 ? "axis-line" : "grid-line"} x1={pad.left} x2={pad.left + innerW} y1={y(t)} y2={y(t)} />
              <text x={pad.left - 8} y={y(t) + 4} textAnchor="end">{t}</text>
            </g>
          ))}
          <text x={pad.left} y={height - 4}>{shortDate(pts[0].created_at)}</text>
          <text x={pad.left + innerW} y={height - 4} textAnchor="end">{shortDate(pts[last].created_at)}</text>
          {hoverIdx !== null && <line className="axis-line" x1={x(hoverIdx)} x2={x(hoverIdx)} y1={pad.top} y2={pad.top + innerH} />}
          <path
            d={pts.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p.intent_score)}`).join(" ")}
            fill="none" stroke="var(--series-1)" strokeWidth="2" strokeLinejoin="round"
          />
          <circle cx={x(last)} cy={y(pts[last].intent_score)} r="4" fill="var(--series-1)" stroke="var(--surface)" strokeWidth="2" />
          <text x={x(last) + 8} y={y(pts[last].intent_score) + 4} className="value-label">{pts[last].intent_score}</text>
          {hoverIdx !== null && (
            <circle cx={x(hoverIdx)} cy={y(pts[hoverIdx].intent_score)} r="4" fill="var(--series-1)" stroke="var(--surface)" strokeWidth="2" />
          )}
          <rect className="hit" x={pad.left - 8} y={pad.top} width={innerW + 16} height={innerH} onPointerMove={onMove} onPointerLeave={() => setHoverIdx(null)} />
        </svg>
      )}
      {hoverIdx !== null && (
        <div className="tooltip" style={{ left: x(hoverIdx), top: pad.top }}>
          <div className="tt-title">{new Date(pts[hoverIdx].created_at).toLocaleString()}</div>
          <div className="tt-row"><span className="key" style={{ background: "var(--series-1)" }} /><strong>{pts[hoverIdx].intent_score}</strong><span>{STAGE_LABEL[pts[hoverIdx].stage]}</span></div>
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ split bar */
// Ordered parts of a whole (e.g. email pipeline draft -> approved -> sent).
export function SplitBar({ parts }) {
  const total = parts.reduce((s, p) => s + p.value, 0);
  return (
    <div>
      <div className="split-bar" role="img" aria-label={parts.map((p) => `${p.label} ${p.value}`).join(", ")}>
        {total === 0 ? (
          <span style={{ flex: 1, background: "var(--grid)" }} />
        ) : (
          parts.filter((p) => p.value > 0).map((p) => (
            <span key={p.label} title={`${p.label}: ${p.value}`} style={{ flex: p.value, background: p.color }} />
          ))
        )}
      </div>
      <div className="legend" style={{ marginTop: 10 }}>
        {parts.map((p) => (
          <span key={p.label}><span className="key-rect" style={{ background: p.color }} />{p.label} <strong className="tabular" style={{ color: "var(--text)" }}>{p.value}</strong></span>
        ))}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ reply rate by stage */
// Single measure (reply rate) per ordinal band. The bar scale is a fixed 0–100 %
// so bands are compared honestly; colour is the validated stage ramp, and every
// row carries its numbers as text ("2 of 3"), so colour is never the only cue.
export function RateByStage({ bands }) {
  const [hover, setHover] = useState(null);
  return (
    <div className="funnel" role="list" aria-label="Reply rate by intent stage at send time">
      {bands.map((b, i) => {
        const pctValue = b.reply_rate === null ? 0 : Math.round(b.reply_rate * 100);
        const text = b.delivered ? `${pctValue}% · ${b.replied} of ${b.delivered}` : "no emails sent";
        return (
          <div
            key={b.stage}
            className="funnel-row"
            role="listitem"
            style={{ gridTemplateColumns: "150px 1fr 104px" }}
            onMouseEnter={() => setHover(b.stage)}
            onMouseLeave={() => setHover(null)}
            title={`${STAGE_LABEL[b.stage]} (score ${b.min_score}–${b.max_score}): ${text}`}
          >
            <span className="label truncate">
              {STAGE_LABEL[b.stage]} <span className="subtle tabular">{b.min_score}–{b.max_score}</span>
            </span>
            <div className="funnel-track" style={{ height: 14, background: "var(--grid)", borderRadius: "0 4px 4px 0" }}>
              {b.delivered > 0 && (
                <div
                  className={`funnel-bar mark ${hover && hover !== b.stage ? "dim" : ""}`}
                  style={{ width: `${pctValue}%`, background: `var(--stage-${i + 1})` }}
                />
              )}
            </div>
            <span className={`val small ${b.delivered ? "" : "subtle"}`} style={{ fontWeight: b.delivered ? 650 : 400 }}>{text}</span>
          </div>
        );
      })}
    </div>
  );
}

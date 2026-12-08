import { useState } from 'react';
import { money, mon, monthLong, num, pct } from '../format.js';
import { Empty } from './States.jsx';

const kfmt = v => (v >= 1000 ? `$${Math.round(v / 1000)}k` : `$${Math.round(v)}`);

// Monthly net revenue as ink bars, with each month's plan as a coral tick.
export function RevenueChart({ months }) {
  const [hover, setHover] = useState(null);
  if (!months.length) return <Empty title="No plan for this period">Monthly plans cover the months with targets in the warehouse.</Empty>;

  const W = 1000, H = 280, L = 56, B = 28, T = 8;
  const top = Math.max(...months.map(m => Math.max(m.revenue, m.plan)));
  const max = top * 1.08;
  const step = (W - L) / months.length, bw = Math.min(40, step * 0.56);
  const y = v => T + (H - T - B) * (1 - v / max);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map(f => top * f);
  const every = months.length > 12 ? 2 : 1;
  const m = hover != null ? months[hover] : null;

  return (
    <>
      <p className="readout" aria-live="polite">
        {m ? <><b>{monthLong(m.month)}</b>: <span className="fig">{money(m.revenue)}</span> net against a <span className="fig">{money(m.plan)}</span> plan ({pct(m.revenue / m.plan)})</>
          : 'Point at a month, or tab to it, to read its figures.'}
      </p>
      <div className="scroll chart-scroll">
        <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Monthly net revenue against plan">
          {ticks.map(v => (
            <g key={v}>
              <line className="grid" x1={L} x2={W} y1={y(v)} y2={y(v)} />
              <text x={L - 8} y={y(v) + 4} textAnchor="end">{kfmt(v)}</text>
            </g>
          ))}
          {months.map((d, i) => {
            const cx = L + step * i + step / 2;
            return (
              <g key={d.month} className="m" tabIndex={0}
                aria-label={`${monthLong(d.month)}: ${money(d.revenue)} against ${money(d.plan)} plan`}
                onMouseEnter={() => setHover(i)} onFocus={() => setHover(i)}
                onMouseLeave={() => setHover(null)} onBlur={() => setHover(null)}>
                <rect className="hit" x={cx - step / 2 + 2} y={T} width={step - 4} height={H - T - B} rx="4" />
                <rect className="bar" x={cx - bw / 2} y={y(d.revenue)} width={bw} height={Math.max(0, y(0) - y(d.revenue))} rx="2" />
                <line className="plan" x1={cx - bw / 2 - 6} x2={cx + bw / 2 + 6} y1={y(d.plan)} y2={y(d.plan)} />
                {i % every === 0 && <text x={cx} y={H - 8} textAnchor="middle">{mon(d.month)}</text>}
              </g>
            );
          })}
        </svg>
      </div>
      <div className="legend"><span><i className="k-bar" />Net revenue</span><span><i className="k-plan" />Plan</span></div>
    </>
  );
}

// Units on hand by month as a simple line.
export function StockChart({ points }) {
  if (!points.length) return <Empty title="No stock counts yet">Stock appears once the inventory table has monthly counts.</Empty>;
  const W = 560, H = 200, L = 52, B = 26, T = 12;
  const vals = points.map(p => p.units);
  const max = Math.max(...vals) * 1.1, min = Math.min(...vals) * 0.9;
  const x = i => L + (W - L - 12) * (points.length === 1 ? 0.5 : i / (points.length - 1));
  const y = v => T + (H - T - B) * (1 - (v - min) / (max - min || 1));
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img"
      aria-label={`Units on hand by month, from ${num(vals[0])} to ${num(vals[vals.length - 1])}`}>
      {[min, (min + max) / 2, max].map(v => (
        <g key={v}>
          <line className="grid" x1={L} x2={W} y1={y(v)} y2={y(v)} />
          <text x={L - 8} y={y(v) + 4} textAnchor="end">{num(Math.round(v))}</text>
        </g>
      ))}
      <polyline className="line" points={points.map((p, i) => `${x(i).toFixed(1)},${y(p.units).toFixed(1)}`).join(' ')} />
      {points.map((p, i) => (
        <g key={p.month}>
          <circle className="dot" cx={x(i)} cy={y(p.units)} r="3.5"><title>{`${mon(p.month)}: ${num(p.units)} units`}</title></circle>
          {i % 2 === 0 && <text x={x(i)} y={H - 6} textAnchor="middle">{mon(p.month)}</text>}
        </g>
      ))}
    </svg>
  );
}

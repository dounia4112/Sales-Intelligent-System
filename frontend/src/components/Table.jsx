import { useSearchParams } from 'react-router-dom';

const TEXT_KEYS = new Set(['name', 'segment', 'region', 'account_manager', 'category', 'brand']);

// Sort state lives in the URL (?sort=revenue&dir=desc) so a sorted table can be shared.
export function useSort(defaultKey) {
  const [params, setParams] = useSearchParams();
  const key = params.get('sort') || defaultKey;
  const dir = params.get('dir') || (TEXT_KEYS.has(key) ? 'asc' : 'desc');

  const toggle = k => {
    const next = new URLSearchParams(params);
    const nextDir = k === key ? (dir === 'asc' ? 'desc' : 'asc') : (TEXT_KEYS.has(k) ? 'asc' : 'desc');
    next.set('sort', k);
    next.set('dir', nextDir);
    setParams(next, { replace: true });
  };

  const sort = rows => [...rows].sort((a, b) => {
    const x = a[key], y = b[key], s = dir === 'asc' ? 1 : -1;
    if (x == null && y == null) return 0;
    if (x == null) return 1;                       // missing values always last
    if (y == null) return -1;
    return typeof x === 'string' ? s * x.localeCompare(y) : s * (x - y);
  });

  return { key, dir, toggle, sort };
}

export function SortTh({ sorter, k, children, numeric = false }) {
  const active = sorter.key === k;
  return (
    <th scope="col" className={numeric ? 'n' : undefined}
      aria-sort={active ? (sorter.dir === 'asc' ? 'ascending' : 'descending') : undefined}>
      <button type="button" onClick={() => sorter.toggle(k)}>
        {children}
        <svg viewBox="0 0 10 10" aria-hidden="true"><path d="M5 2 9 8H1z" fill="currentColor" /></svg>
      </button>
    </th>
  );
}

export function SearchBox({ value, onChange, label }) {
  return (
    <label className="search">
      <span className="vh">{label}</span>
      <svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
        <circle cx="7" cy="7" r="4.75" /><path d="M10.5 10.5 14 14" />
      </svg>
      <input type="search" placeholder={label} autoComplete="off" value={value} onChange={e => onChange(e.target.value)} />
    </label>
  );
}

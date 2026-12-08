import { createContext, useContext, useEffect } from 'react';
import { Link, NavLink, Route, Routes, useLocation, useSearchParams } from 'react-router-dom';
import { useApi } from './api.js';
import { ErrorState, Skeleton } from './components/States.jsx';
import Overview from './pages/Overview.jsx';
import Accounts from './pages/Accounts.jsx';
import Products from './pages/Products.jsx';
import Operations from './pages/Operations.jsx';
import Recommend from './pages/Recommend.jsx';
import NotFound from './pages/NotFound.jsx';

const MetaContext = createContext(null);
export const useMeta = () => useContext(MetaContext);

// The period lives in the URL (?p=2026) and is shared by every view but Recommend.
export function usePeriod() {
  const meta = useMeta();
  const [params, setParams] = useSearchParams();
  const p = params.get('p');
  const period = meta.periods.includes(p) ? p : 'all';
  const setPeriod = value => {
    const next = new URLSearchParams(params);
    if (value === 'all') next.delete('p'); else next.set('p', value);
    setParams(next, { replace: true });
  };
  return [period, setPeriod];
}

// Builds a link that keeps the current period.
export function useHref() {
  const [params] = useSearchParams();
  const p = params.get('p');
  return path => (p ? `${path}?p=${p}` : path);
}

const VIEWS = [
  ['/', 'Overview'],
  ['/accounts', 'Accounts'],
  ['/products', 'Products'],
  ['/operations', 'Operations'],
  ['/recommend', 'Recommend'],
];
const TITLES = { '': 'Overview', accounts: 'Accounts', products: 'Products', operations: 'Operations', recommend: 'Recommend' };

function PeriodSwitch() {
  const meta = useMeta();
  const [period, setPeriod] = usePeriod();
  return (
    <div className="period" role="group" aria-label="Period">
      {meta.periods.map(p => (
        <button key={p} type="button" aria-pressed={p === period} onClick={() => setPeriod(p)}>
          {p === 'all' ? 'All time' : p}
        </button>
      ))}
    </div>
  );
}

function Shell() {
  const href = useHref();
  const { pathname } = useLocation();
  const section = pathname.split('/')[1] || '';

  useEffect(() => {
    document.title = `${TITLES[section] || 'Not found'}, Sales Intelligence`;
    window.scrollTo(0, 0);
  }, [section]);

  return (
    <>
      <header className="bar">
        <div className="wrap">
          <Link className="word" to={href('/')}>Sales Intelligence</Link>
          <nav className="tabs" aria-label="Views">
            {VIEWS.map(([to, label]) => (
              <NavLink key={to} to={href(to)} end={to === '/'}>{label}</NavLink>
            ))}
          </nav>
          {section !== 'recommend' && <PeriodSwitch />}
        </div>
      </header>
      <main className="wrap">
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/accounts" element={<Accounts />} />
          <Route path="/products" element={<Products />} />
          <Route path="/operations" element={<Operations />} />
          <Route path="/recommend" element={<Recommend />} />
          <Route path="/recommend/:id" element={<Recommend />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
    </>
  );
}

export default function App() {
  const meta = useApi('/api/meta');
  if (meta.error) {
    return <main className="wrap"><div className="sheet boot"><ErrorState message={meta.error} onRetry={meta.retry} /></div></main>;
  }
  if (!meta.data) return <main className="wrap"><div className="sheet boot"><Skeleton rows={6} /></div></main>;
  return (
    <MetaContext.Provider value={meta.data}>
      <Shell />
    </MetaContext.Provider>
  );
}

import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useHref, useMeta, usePeriod } from '../App.jsx';
import { useApi } from '../api.js';
import { Empty, Loaded } from '../components/States.jsx';
import { SearchBox, SortTh, useSort } from '../components/Table.jsx';
import { day, money, pct, periodWords } from '../format.js';

export default function Accounts() {
  const meta = useMeta();
  const [period] = usePeriod();
  const href = useHref();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const sorter = useSort('revenue');
  const res = useApi(`/api/accounts?period=${period}`);
  const q = params.get('q') || '';
  const seg = params.get('seg') || '';

  const setParam = (k, v) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v); else next.delete(k);
    setParams(next, { replace: true });
  };
  const clear = () => { const next = new URLSearchParams(params); next.delete('q'); next.delete('seg'); setParams(next, { replace: true }); };

  return (
    <>
      <div className="head"><div>
        <h1>Accounts</h1>
        <p>Every account on the books with its sales {periodWords(period)}. Credit used is net revenue in the period divided by the credit limit.</p>
      </div></div>
      <section className="sheet" aria-label="Account book">
        <div className="tools">
          <SearchBox label="Search accounts" value={q} onChange={v => setParam('q', v)} />
          <label><span className="vh">Segment</span>
            <select className="sel" value={seg} onChange={e => setParam('seg', e.target.value)}>
              <option value="">All segments</option>
              {meta.segments.map(s => <option key={s}>{s}</option>)}
            </select>
          </label>
          {res.data && <span className="count" aria-live="polite">{countText(res.data, q, seg)}</span>}
        </div>
        <Loaded result={res} rows={8}>
          {rows => {
            const shown = sorter.sort(filter(rows, q, seg));
            if (!shown.length) {
              return <Empty title="No account matches" action={<button type="button" className="btn" onClick={clear}>Clear search and segment</button>}>Try another name or segment.</Empty>;
            }
            return (
              <div className="scroll">
                <table>
                  <thead><tr>
                    <SortTh sorter={sorter} k="name">Account</SortTh>
                    <SortTh sorter={sorter} k="segment">Segment</SortTh>
                    <SortTh sorter={sorter} k="region">Region</SortTh>
                    <SortTh sorter={sorter} k="account_manager">Manager</SortTh>
                    <SortTh sorter={sorter} k="orders" numeric>Orders</SortTh>
                    <SortTh sorter={sorter} k="revenue" numeric>Net revenue</SortTh>
                    <SortTh sorter={sorter} k="last_order" numeric>Last order</SortTh>
                    <SortTh sorter={sorter} k="credit_used" numeric>Credit used</SortTh>
                  </tr></thead>
                  <tbody>
                    {shown.map(r => (
                      <tr key={r.id} className="go" onClick={e => { if (!e.target.closest('a')) navigate(href(`/recommend/${r.id}`)); }}>
                        <td><Link to={href(`/recommend/${r.id}`)}>{r.name}</Link></td>
                        <td>{r.segment}</td><td>{r.region}</td><td>{r.account_manager}</td>
                        <td className="n fig">{r.orders}</td>
                        <td className="n fig">{money(r.revenue)}</td>
                        <td className="n fig">{r.last_order ? day(r.last_order) : 'None'}</td>
                        <td className="n"><span className="fig">{pct(r.credit_used)}</span>{r.credit_used > 1 && <span className="over">Over limit</span>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          }}
        </Loaded>
      </section>
    </>
  );
}

function filter(rows, q, seg) {
  const needle = q.trim().toLowerCase();
  return rows.filter(r => (!seg || r.segment === seg) && (!needle || r.name.toLowerCase().includes(needle)));
}
function countText(rows, q, seg) {
  const n = filter(rows, q, seg).length;
  return n === rows.length ? `${rows.length} accounts` : `${n} of ${rows.length} accounts`;
}

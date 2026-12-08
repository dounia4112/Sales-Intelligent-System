import { useSearchParams } from 'react-router-dom';
import { useMeta, usePeriod } from '../App.jsx';
import { useApi } from '../api.js';
import { Empty, Loaded } from '../components/States.jsx';
import { SearchBox, SortTh, useSort } from '../components/Table.jsx';
import { day, money, num, pct, periodWords } from '../format.js';

export default function Products() {
  const meta = useMeta();
  const [period] = usePeriod();
  const [params, setParams] = useSearchParams();
  const sorter = useSort('revenue');
  const res = useApi(`/api/products?period=${period}`);
  const q = params.get('q') || '';
  const cat = params.get('cat') || '';

  const setParam = (k, v) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v); else next.delete(k);
    setParams(next, { replace: true });
  };
  const clear = () => { const next = new URLSearchParams(params); next.delete('q'); next.delete('cat'); setParams(next, { replace: true }); };

  return (
    <>
      <div className="head"><div>
        <h1>Products</h1>
        <p>The catalogue with what each product sold {periodWords(period)}. Stock is the warehouse count on {day(meta.stock_date)}; only some products are tracked.</p>
      </div></div>
      <section className="sheet" aria-label="Product list">
        <div className="tools">
          <SearchBox label="Search products or brands" value={q} onChange={v => setParam('q', v)} />
          <label><span className="vh">Category</span>
            <select className="sel" value={cat} onChange={e => setParam('cat', e.target.value)}>
              <option value="">All categories</option>
              {meta.categories.map(c => <option key={c}>{c}</option>)}
            </select>
          </label>
          {res.data && <span className="count" aria-live="polite">{countText(res.data, q, cat)}</span>}
        </div>
        <Loaded result={res} rows={8}>
          {rows => {
            const shown = sorter.sort(filter(rows, q, cat));
            if (!shown.length) {
              return <Empty title="No product matches" action={<button type="button" className="btn" onClick={clear}>Clear search and category</button>}>Try another name, brand or category.</Empty>;
            }
            return (
              <div className="scroll">
                <table>
                  <thead><tr>
                    <SortTh sorter={sorter} k="name">Product</SortTh>
                    <SortTh sorter={sorter} k="category">Category</SortTh>
                    <SortTh sorter={sorter} k="brand">Brand</SortTh>
                    <SortTh sorter={sorter} k="price" numeric>List price</SortTh>
                    <SortTh sorter={sorter} k="units" numeric>Units sold</SortTh>
                    <SortTh sorter={sorter} k="revenue" numeric>Net revenue</SortTh>
                    <SortTh sorter={sorter} k="margin" numeric>Margin</SortTh>
                    <SortTh sorter={sorter} k="stock" numeric>In stock</SortTh>
                  </tr></thead>
                  <tbody>
                    {shown.map(r => (
                      <tr key={r.id}>
                        <td>{r.name}<span className="s">{r.subcategory}</span></td>
                        <td>{r.category}</td><td>{r.brand}</td>
                        <td className="n fig">{money(r.price)}</td>
                        <td className="n fig">{r.units}</td>
                        <td className="n fig">{money(r.revenue)}</td>
                        <td className="n fig">{pct(r.margin, 1)}</td>
                        <td className="n fig">{r.stock == null ? <span className="muted">Not tracked</span> : num(r.stock)}</td>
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

function filter(rows, q, cat) {
  const needle = q.trim().toLowerCase();
  return rows.filter(r => (!cat || r.category === cat) && (!needle || `${r.name} ${r.brand}`.toLowerCase().includes(needle)));
}
function countText(rows, q, cat) {
  const n = filter(rows, q, cat).length;
  return n === rows.length ? `${rows.length} products` : `${n} of ${rows.length} products`;
}

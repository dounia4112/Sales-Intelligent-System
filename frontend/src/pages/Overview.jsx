import { Link } from 'react-router-dom';
import { useHref, usePeriod } from '../App.jsx';
import { useApi } from '../api.js';
import { RevenueChart } from '../components/Charts.jsx';
import { Empty, Loaded } from '../components/States.jsx';
import { money, pct, periodWords, plural } from '../format.js';

export default function Overview() {
  const [period] = usePeriod();
  const href = useHref();
  const res = useApi(`/api/overview?period=${period}`);

  return (
    <>
      <div className="head"><div>
        <h1>Overview</h1>
        <p>Net revenue after discounts, {periodWords(period)}. Gross profit is revenue less the cost of the goods sold.</p>
      </div></div>
      <Loaded result={res} rows={6} chart>
        {d => d.figures.orders === 0
          ? <div className="sheet"><Empty title="No sales in this period">Pick another period at the top right.</Empty></div>
          : <>
            <dl className="figs">
              <div><dt>Net revenue</dt><dd className="fig">{money(d.figures.revenue)}
                <span className="note">{d.figures.plan ? `${pct(d.figures.revenue / d.figures.plan)} of the ${money(d.figures.plan)} plan` : 'No plan set'}</span></dd></div>
              <div><dt>Gross margin</dt><dd className="fig">{pct(d.figures.gross_margin, 1)}
                <span className="note">{money(d.figures.gross_profit)} gross profit</span></dd></div>
              <div><dt>Orders</dt><dd className="fig">{d.figures.orders}<span className="note">{plural(d.figures.lines, 'order line')}</span></dd></div>
              <div><dt>Average order</dt><dd className="fig">{money(d.figures.average_order)}<span className="note">Net, per order</span></dd></div>
              <div><dt>Accounts buying</dt><dd className="fig">{d.figures.accounts_buying}<span className="note">of {d.figures.accounts_total} on the books</span></dd></div>
            </dl>
            <div className="stack">
              <section className="sheet" aria-labelledby="rv-h">
                <div className="sheet-head"><div>
                  <h2 id="rv-h">Revenue against plan</h2>
                  <p className="sub">{d.figures.months_on_plan} of {d.months.length} months reached their plan.</p>
                </div></div>
                <RevenueChart months={d.months} />
              </section>
              <div className="two">
                <section className="sheet" aria-labelledby="cat-h">
                  <div className="sheet-head"><div><h2 id="cat-h">Category mix</h2><p className="sub">Share of net revenue.</p></div></div>
                  <ul className="rows">
                    {d.categories.map(c => (
                      <li key={c.name}>
                        <span>{c.name}</span>
                        <span className="track"><span style={{ width: `${(c.revenue / d.categories[0].revenue * 100).toFixed(1)}%` }} /></span>
                        <span className="r fig">{pct(c.share)}</span>
                        <span className="r fig">{money(c.revenue)}</span>
                      </li>
                    ))}
                  </ul>
                </section>
                <section className="sheet" aria-labelledby="top-h">
                  <div className="sheet-head"><div><h2 id="top-h">Top accounts</h2><p className="sub">Open one to see what to offer it next.</p></div></div>
                  <table>
                    <thead><tr><th scope="col">Account</th><th scope="col" className="n">Orders</th><th scope="col" className="n">Net revenue</th></tr></thead>
                    <tbody>
                      {d.top_accounts.map(a => (
                        <tr key={a.id}>
                          <td><Link to={href(`/recommend/${a.id}`)}>{a.name}</Link><span className="s">{a.segment}, {a.region}</span></td>
                          <td className="n fig">{a.orders}</td>
                          <td className="n fig">{money(a.revenue)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </section>
              </div>
            </div>
          </>}
      </Loaded>
    </>
  );
}

import { Link } from 'react-router-dom';
import { useHref, usePeriod } from '../App.jsx';
import { useApi } from '../api.js';
import { StockChart } from '../components/Charts.jsx';
import { Empty, Loaded } from '../components/States.jsx';
import { day, money, num, pct, periodWords } from '../format.js';

export default function Operations() {
  const [period] = usePeriod();
  const href = useHref();
  const res = useApi(`/api/operations?period=${period}`);

  return (
    <>
      <div className="head"><div>
        <h1>Operations</h1>
        <p>How orders placed {periodWords(period)} moved from order to cash, and what marketing spent.</p>
      </div></div>
      <Loaded result={res} rows={8}>
        {d => {
          const total = d.stages.reduce((s, x) => s + (x.days || 0), 0);
          return (
            <div className="stack">
              <section className="sheet" aria-labelledby="otc-h">
                <div className="sheet-head"><div>
                  <h2 id="otc-h">Order to cash</h2>
                  <p className="sub">Average days in each stage, {d.orders} orders.{total ? ` About ${Math.round(total)} days from order to money in.` : ''}</p>
                </div></div>
                {!d.orders ? <Empty title="No orders in this period">Pick another period at the top right.</Empty> : <>
                  <div className="journey" role="img" aria-label={d.stages.map(s => `${s.label} ${s.days ?? 'n/a'} days`).join(', ')}>
                    {d.stages.map(s => (
                      <div key={s.label} style={{ flex: `${Math.max(s.days || 0, 0.5)} 1 0` }}>
                        <b>{s.days ?? 'n/a'}</b><span>{s.label}</span>
                      </div>
                    ))}
                  </div>
                  <dl className="stages">
                    <div><dt>Paid</dt><dd className="fig">{d.paid} of {d.orders}</dd></div>
                    <div><dt>Paid later than terms</dt><dd className="fig">{d.paid_late} ({pct(d.paid ? d.paid_late / d.paid : null)})</dd></div>
                    <div><dt>Awaiting payment</dt><dd className="fig">{d.awaiting_payment}</dd></div>
                    <div><dt>Days to ship, slowest</dt><dd className="fig">{d.slowest_ship_days ?? 'n/a'}</dd></div>
                  </dl>
                </>}
              </section>
              <div className="two">
                <section className="sheet" aria-labelledby="slow-h">
                  <div className="sheet-head"><div><h2 id="slow-h">Slowest to cash</h2><p className="sub">Paid orders with the longest wait from order to payment.</p></div></div>
                  {d.slowest_to_cash.length ? (
                    <table>
                      <thead><tr><th scope="col">Order</th><th scope="col" className="n">Days</th><th scope="col" className="n">Against terms</th></tr></thead>
                      <tbody>
                        {d.slowest_to_cash.map(o => (
                          <tr key={o.order_id}>
                            <td><Link to={href(`/recommend/${o.customer_id}`)}>{o.account}</Link><span className="s fig">{o.order_id}, {day(o.order_date)}</span></td>
                            <td className="n fig">{o.days}</td>
                            <td className="n">{o.late_by > 0 ? <><span className="fig">{o.late_by}</span> days late</> : 'On time'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : <Empty title="No paid orders in this period">Paid orders appear here once their payment date is recorded.</Empty>}
                </section>
                <section className="sheet" aria-labelledby="inv-h">
                  <div className="sheet-head"><div><h2 id="inv-h">Stock on hand</h2><p className="sub">Units across tracked products, monthly count. Not filtered by period.</p></div></div>
                  <StockChart points={d.stock} />
                </section>
              </div>
              <section className="sheet" aria-labelledby="camp-h">
                <div className="sheet-head"><div><h2 id="camp-h">Campaigns</h2><p className="sub">Campaigns that started {period === 'all' ? 'at any time' : `in ${period}`}.</p></div></div>
                {d.campaigns.length ? (
                  <div className="scroll">
                    <table>
                      <thead><tr>
                        <th scope="col">Campaign</th><th scope="col">Channel</th><th scope="col">Ran</th>
                        <th scope="col" className="n">Budget</th><th scope="col" className="n">Spent</th><th scope="col" className="n">Clicks</th>
                        <th scope="col" className="n">Click rate</th><th scope="col" className="n">Cost per click</th><th scope="col" className="n">Products</th>
                      </tr></thead>
                      <tbody>
                        {d.campaigns.map(c => (
                          <tr key={c.campaign_name}>
                            <td>{c.campaign_name}</td><td>{c.channel}</td>
                            <td className="fig">{day(c.start_date)} to {day(c.end_date)}</td>
                            <td className="n fig">{money(c.budget)}</td>
                            <td className="n"><span className="fig">{money(c.spent)}</span>{c.spent > c.budget && <span className="over">Over budget</span>}</td>
                            <td className="n fig">{num(c.clicks)}</td>
                            <td className="n fig">{pct(c.impressions ? c.clicks / c.impressions : null, 1)}</td>
                            <td className="n fig">{c.clicks ? `$${(c.spent / c.clicks).toFixed(2)}` : 'n/a'}</td>
                            <td className="n fig">{c.products}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : <Empty title="No campaigns started in this period">Pick another period at the top right.</Empty>}
              </section>
            </div>
          );
        }}
      </Loaded>
    </>
  );
}

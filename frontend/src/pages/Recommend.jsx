import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useHref, useMeta } from '../App.jsx';
import { useApi } from '../api.js';
import { Empty, ErrorState, Loaded, Skeleton } from '../components/States.jsx';
import { SearchBox } from '../components/Table.jsx';
import { MON, day, money, pct, plural } from '../format.js';

export default function Recommend() {
  const meta = useMeta();
  const { id } = useParams();
  const navigate = useNavigate();
  const href = useHref();
  const [q, setQ] = useState('');
  const list = useApi('/api/accounts?period=all');
  const model = useApi('/api/model');
  const cardRef = useRef(null);
  const moved = useRef(false);

  // Latest buyers first, accounts that never ordered last.
  const accounts = useMemo(() => (list.data || []).slice().sort((a, b) =>
    (b.last_order || '').localeCompare(a.last_order || '') || a.name.localeCompare(b.name)), [list.data]);
  const selected = id || accounts[0]?.id;
  const detail = useApi(selected ? `/api/accounts/${selected}` : null);

  // After a pick from the list, bring the card into view if the page was scrolled away from it.
  useEffect(() => {
    if (!moved.current || !detail.data || !cardRef.current) return;
    moved.current = false;
    const top = cardRef.current.getBoundingClientRect().top;
    if (top < 64 || top > window.innerHeight * 0.6) cardRef.current.scrollIntoView({ block: 'start' });
  }, [detail.data]);

  const needle = q.trim().toLowerCase();
  const shown = accounts.filter(a => !needle || a.name.toLowerCase().includes(needle));
  const pick = accId => { moved.current = true; navigate(href(`/recommend/${accId}`), { replace: true }); };

  return (
    <>
      <div className="head">
        <div><h1>Recommend</h1><p>Five products each account has not bought yet, ranked by the recommender, with the reason for each.</p></div>
        {meta.model && <p className="muted">Model {meta.model}, built {day(meta.generated)}</p>}
      </div>
      <div className="bench">
        <aside className="sheet alist" aria-label="Accounts">
          <div className="top">
            <SearchBox label="Search accounts" value={q} onChange={setQ} />
            {list.data && <span className="count" aria-live="polite">{shown.length === accounts.length ? `${accounts.length} accounts, latest buyers first` : `${shown.length} of ${accounts.length} accounts`}</span>}
          </div>
          <Loaded result={list} rows={8}>
            {() => shown.length ? (
              <ul>
                {shown.map(a => (
                  <li key={a.id}>
                    <button type="button" className="acct" aria-current={String(a.id) === String(selected)} onClick={() => pick(a.id)}>
                      <b>{a.name}</b><span>{a.segment}, {a.orders ? plural(a.orders, 'order') : 'no orders yet'}</span>
                    </button>
                  </li>
                ))}
              </ul>
            ) : <Empty title="No account matches that name" action={<button type="button" className="btn" onClick={() => setQ('')}>Clear search</button>} />}
          </Loaded>
        </aside>
        <div className="brief" ref={cardRef}>
          {detail.error ? <div className="sheet"><ErrorState message={detail.error} onRetry={detail.retry} /></div>
            : !detail.data || detail.loading ? <div className="sheet"><Skeleton rows={7} /></div>
              : <Brief a={detail.data} model={model} />}
        </div>
      </div>
    </>
  );
}

function Brief({ a, model }) {
  const cold = a.orders === 0;
  const stamp = !a.invoices.total ? null
    : a.invoices.open ? <span className="stamp open">{plural(a.invoices.open, 'invoice')} open</span>
      : <span className="stamp">Paid in full</span>;
  return (
    <>
      <section className="sheet card" aria-labelledby="card-h" key={a.id}>
        <span className="tab">{a.segment}, {a.region}</span>
        {stamp}
        <h2 id="card-h">{a.name}</h2>
        <p className="who">{a.contact} in {a.city}. Looked after by {a.account_manager}, pays on {a.payment_terms}.</p>
        <dl className="facts">
          <div><dt>Orders</dt><dd className="fig">{a.orders}</dd></div>
          <div><dt>Net spend</dt><dd className="fig">{money(a.spent)}</dd></div>
          <div><dt>Products bought</dt><dd className="fig">{a.products_bought}</dd></div>
          <div><dt>Last order</dt><dd className="fig">{a.last_order ? day(a.last_order) : 'None yet'}</dd></div>
        </dl>
      </section>

      <section className="sheet" aria-labelledby="off-h">
        <div className="sheet-head"><div><h2 id="off-h">Offer next</h2><p className="sub">Best first. The score runs from 0 to 1.</p></div></div>
        {cold && <p className="cold">This account has never ordered, so only segment popularity and margin can rank its picks.</p>}
        {a.picks.length ? (
          <ol className="picks">
            {a.picks.map(p => (
              <li className="pick" key={p.rank}>
                <span className="no" aria-hidden="true">{p.rank}</span>
                <div>
                  <div className="name">{p.product}</div>
                  <div className="meta">{p.category}, {p.subcategory}, {p.brand}. List price <span className="fig">{money(p.price)}</span></div>
                  <p className="why"><em>{p.reason_label}.</em> {p.reason}.</p>
                </div>
                <div className="score">
                  <div className="track" role="img" aria-label={`Score ${p.score.toFixed(2)} out of 1`}><span style={{ width: `${(p.score * 100).toFixed(1)}%` }} /></div>
                  <p><span>Score</span><b>{p.score.toFixed(2)}</b></p>
                </div>
              </li>
            ))}
          </ol>
        ) : <Empty title="No picks for this account">Rerun the recommender to include it: python -m ml.recommend</Empty>}
      </section>

      <div className="two">
        <section className="sheet" aria-labelledby="hist-h">
          <div className="sheet-head"><div><h2 id="hist-h">Bought so far</h2><p className="sub">Newest first. The picks are based on these.</p></div></div>
          {cold ? <Empty title="No orders yet">The picks above come from what other {a.segment} accounts buy most.</Empty> : (
            <table>
              <thead><tr><th scope="col">Date</th><th scope="col">Product</th><th scope="col" className="n">Net</th></tr></thead>
              <tbody>
                {a.history.map((h, i) => (
                  <tr key={`${h.order_id}-${i}`}>
                    <td className="fig">{day(h.date)}</td>
                    <td>{h.product}<span className="s">{plural(h.quantity, 'unit')}, {h.category}</span></td>
                    <td className="n fig">{money(h.net)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
        <Trust model={model} />
      </div>
    </>
  );
}

function Trust({ model }) {
  if (model.error) return <section className="board"><h2>How far to trust the picks</h2><p>{model.error}</p></section>;
  if (!model.data) return <section className="board" aria-busy="true"><h2>How far to trust the picks</h2></section>;
  const m = model.data;
  if (!m.model || !m.random || !m.popular) return null;
  let period = 'the latest months';
  if (m.holdout.start && m.holdout.end) {
    const end = new Date(`${m.holdout.end}T00:00:00Z`); end.setUTCDate(end.getUTCDate() - 1);
    period = `${MON[+m.holdout.start.slice(5, 7) - 1]} to ${MON[end.getUTCMonth()]} ${end.getUTCFullYear()}`;
  }
  const max = Math.max(m.model.hit, m.random.hit, m.popular.hit) || 1;
  const row = (label, s, cls) => (
    <div className={cls}>
      <dt>{label}</dt>
      <dd><div className="t"><span style={{ width: `${(s.hit / max * 100).toFixed(1)}%` }} /></div></dd>
      <dd className="v">{pct(s.hit)}</dd>
    </div>
  );
  return (
    <section className="board" aria-labelledby="tr-h">
      <h2 id="tr-h">How far to trust the picks</h2>
      <p>We hid the orders from {period} and asked the model to predict them. For <b>{Math.round(m.model.hit * m.model.customers)} of {m.model.customers}</b> accounts one of the five picks was bought. Random picks did about as well.</p>
      <dl className="cmp" aria-label="Accounts where a pick was bought">
        {row('This model', m.model, 'ours')}
        {row('Random picks', m.random)}
        {row('Most popular', m.popular)}
      </dl>
      {m.pattern_found === false && <p>The data is the reason: customers here mix categories and brands no more than chance would. Use the picks to open a conversation, not as a forecast.</p>}
    </section>
  );
}

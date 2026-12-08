// The non-full states every data region needs: loading, error and empty.

export function Skeleton({ rows = 4, chart = false }) {
  return (
    <div className="skeleton" aria-busy="true" aria-label="Loading">
      <span className="sk sk-title" />
      {chart && <span className="sk sk-chart" />}
      {Array.from({ length: rows }, (_, i) => <span key={i} className="sk sk-row" />)}
    </div>
  );
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="state" role="alert">
      <b>This part did not load</b>
      <p>{message}</p>
      {onRetry && <button type="button" className="btn" onClick={onRetry}>Try again</button>}
    </div>
  );
}

export function Empty({ title, children, action }) {
  return (
    <div className="state">
      <b>{title}</b>
      {children && <p>{children}</p>}
      {action}
    </div>
  );
}

// Shows loading or error for a useApi result, otherwise renders children(data).
export function Loaded({ result, rows, chart, children }) {
  if (result.error) return <ErrorState message={result.error} onRetry={result.retry} />;
  if (result.loading && !result.data) return <Skeleton rows={rows} chart={chart} />;
  return children(result.data);
}

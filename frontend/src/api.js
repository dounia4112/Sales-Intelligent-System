import { useCallback, useEffect, useState } from 'react';

// Fetch JSON from the API and track loading, error and data for one path.
export function useApi(path) {
  const [nonce, setNonce] = useState(0);
  const [state, setState] = useState({ loading: true, data: null, error: null });

  useEffect(() => {
    if (!path) return undefined;
    let live = true;
    setState(s => ({ ...s, loading: true, error: null }));
    fetch(path)
      .then(async r => {
        if (!r.ok) {
          let detail;
          try { detail = (await r.json()).detail; } catch { /* body was not JSON */ }
          throw new Error(detail || `The server answered ${r.status}.`);
        }
        return r.json();
      })
      .then(data => live && setState({ loading: false, data, error: null }))
      .catch(e => live && setState({
        loading: false, data: null,
        error: e instanceof TypeError ? 'Could not reach the server. Check that the API is running.' : e.message,
      }));
    return () => { live = false; };
  }, [path, nonce]);

  const retry = useCallback(() => setNonce(n => n + 1), []);
  return { ...state, retry };
}

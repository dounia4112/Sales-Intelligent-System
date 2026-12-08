import { Link } from 'react-router-dom';

export default function NotFound() {
  return (
    <>
      <div className="head"><div><h1>Page not found</h1><p>There is no view at this address.</p></div></div>
      <Link className="btn" to="/">Go to the overview</Link>
    </>
  );
}

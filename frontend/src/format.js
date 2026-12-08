export const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export const money = v => v == null || !isFinite(v) ? 'n/a'
  : (v < 0 ? '-$' : '$') + Math.round(Math.abs(v)).toLocaleString('en-US');
export const pct = (v, d = 0) => v == null || !isFinite(v) ? 'n/a' : (v * 100).toFixed(d) + '%';
export const num = v => v == null ? 'n/a' : Number(v).toLocaleString('en-US');
export const day = d => d ? `${+d.slice(8, 10)} ${MON[+d.slice(5, 7) - 1]} ${d.slice(0, 4)}` : '';
export const mon = m => `${MON[+m.slice(5, 7) - 1]} ${m.slice(2, 4)}`;
export const monthLong = m => `${MON[+m.slice(5, 7) - 1]} ${m.slice(0, 4)}`;
export const periodWords = p => (p === 'all' ? 'all time' : `in ${p}`);
export const plural = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;

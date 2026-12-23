import { esc } from './core.js';
const paths = {
  markets: 'M3 20h18M5 16v-5h3v5zm6 0V4h3v12zm6 0V8h3v8z',
  wallet:
    'M20 8V6H5a2 2 0 0 1 0-4h13v4M3 4v14a2 2 0 0 0 2 2h15v-5M21 10h-6a2.5 2.5 0 0 0 0 5h6zM16 12.5h.2',
  analytics: 'M3 3v17h18M6 14l5-5 4 3 6-8m-5 0h5v5',
  refresh: 'M20 7v-5m0 5h-5m5 0a9 9 0 0 0-16 .5M4 17v5m0-5h5m-5 0a9 9 0 0 0 16-.5',
  settings:
    'm10 2-.6 2.7-2 .9-2.5-1.2-2.1 3.5 2.2 2-.1 2.4-2.3 2 2 3.5 2.6-.9 2.2 1.2.6 2.8h4l.7-2.7 2-1.1 2.7.9 2-3.5-2.2-1.9.1-2.4 2.1-2-2-3.5-2.7 1-2-1L14 2ZM15.5 11.6a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0',
  search: 'M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0m-2 5.5L21 21',
  filters: 'M3 6h4m4 0h10M3 12h10m4 0h4M3 18h6m4 0h8M7 4v4h4V4zM13 10v4h4v-4zM9 16v4h4v-4z',
  star: 'm12 2 3 6.5 7.2 1-5.3 5.1 1.3 7.1L12 18.3l-6.2 3.4 1.3-7.1-5.3-5.1L9 8.5Z',
  gift: 'M3 8h18v4H3zM5 12v9h14v-9m-7-4v13M12 8C2 8 5 1 8 3c2 1 4 5 4 5Zm0 0c10 0 7-7 4-5-2 1-4 5-4 5Z',
  plus: 'M12 5v14M5 12h14',
  close: 'm6 6 12 12M18 6 6 18',
  exit: 'M10 4H4v16h16v-6M14 3h7v7M21 3 10 14',
  down: 'M12 4v16m-6-6 6 6 6-6',
  up: 'M12 20V4m-6 6 6-6 6 6',
  info: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v5m0-9v.5',
  right: 'm9 6 6 6-6 6',
  shield: 'm12 2 8 3v6c0 6-5 9-8 11-3-2-8-5-8-11V5ZM8 12l3 3 5-6',
  vault: 'M3 4h18v16H3zm5 8a4 4 0 1 1 8 0 4 4 0 1 1-8 0m4-4v8m-4-4h8',
  bank: 'm2 8 10-5 10 5ZM3 21h18M5 18V11m5 7V11m4 7V11m5 7V11',
  diamond: 'm12 2 9 10-9 10-9-10Zm0 5 4 5-4 5-4-5Z',
  eye: 'M2 12S6 5 12 5s10 7 10 7-4 7-10 7S2 12 2 12Zm7 0a3 3 0 1 1 6 0 3 3 0 1 1-6 0',
  save: 'M12 2v13m-5-5 5 5 5-5M3 15v6h18v-6',
};
export const icon = (k, s = 18, fill = false) =>
  `<svg aria-hidden="true" class="ic" width="${s}" height="${s}" viewBox="0 0 24 24" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" fill="${fill ? 'currentColor' : 'none'}" stroke-width="1.7"><path d="${paths[k] || paths.diamond}"/></svg>`;
const palette = {
  Aave: '#b5a3ff',
  Compound: '#4bd2a1',
  Morpho: '#659fea',
  Sky: '#9e9def',
  Fluid: '#61baff',
  Spark: '#f19d70',
  Suilend: '#72cfff',
  Euler: '#fb9580',
  Kamino: '#54d7c4',
  Jupiter: '#c1d676',
  Binance: '#f4c044',
  Bybit: '#edb05c',
  USDC: '#2777c6',
  USDT: '#1b997b',
  USDT0: '#23836c',
  USDS: '#ea793d',
  RLUSD: '#455d79',
  PYUSD: '#315b9e',
  EURC: '#2873b8',
  DAI: '#c39127',
  USDG: '#7962b0',
};
const brandMarks = {
  Aave: 'M3 16a9 9 0 0 1 18 0M9 14v2m6-2v2',
  Compound: 'M5 15v4l3 1v-5zm6-6v11l3-1V8zm6-5v14l3-1V3Z',
  Morpho: 'M3 3l8 6v6l-8-5zM21 3l-8 6v6l8-5zM11 15l-6 5v-6l6-5m2 6 6 5v-6l-6-5',
  Sky: 'M12 2v20M2 12h20M4 5l16 14M4 19 20 5',
  Fluid: 'M3 10c8 0 6-6 17-6M3 15c8 0 6-6 17-6M3 20c8 0 6-6 17-6',
};
export function mark(name, coin = false) {
  const first = name.split(' ')[0],
    color = Object.hasOwn(palette, first) ? palette[first] : '#667783';
  const path = !coin && Object.hasOwn(brandMarks, first) ? brandMarks[first] : '';
  return `<span aria-hidden="true" style="--brand:${color}" class="${coin ? 'coin' : 'mark'}">${path ? `<svg width="22" height="22" stroke="currentColor" fill="none" stroke-width="${first === 'Morpho' ? 1.6 : 2.6}" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><path d="${path}"/></svg>` : coin && name.startsWith('USDT') ? '₮' : coin && ['USDC', 'EURC'].includes(name) ? (name === 'USDC' ? '$' : '€') : esc(first.slice(0, 1))}</span>`;
}

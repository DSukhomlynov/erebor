// Page-specific enhancements share the existing server state and save routine.
import { computeLedger, ledgerSummary } from './ledger.js';
import { comparison } from './compare.js';
import { marketExtras, priceCard, sharedCard, summaryStrip } from './risks.js';
import { settingsTools, eventList } from './watch-ui.js';

export function enhance(ctx) {
  const { page, db } = ctx;
  if (page === 'detail') return marketExtras(ctx);
  if (page === 'settings') return settingsTools(ctx);
  if (page === 'analytics') {
    const ledger = computeLedger(db.markets, db.state.entries);
    const [left, right] = document.querySelectorAll('#main .grid2 > div');
    comparison(db, ledger);
    left.insertAdjacentHTML('beforeend', sharedCard(db, ledger.positions));
    right.insertAdjacentHTML('afterbegin', priceCard(db));
    right.insertAdjacentHTML('beforeend', eventList(db, true));
  }
  if (page === 'markets') {
    const hero = document.querySelector('#main .hero');
    hero?.insertAdjacentHTML(
      'afterend',
      summaryStrip(db, ledgerSummary(db.markets, db.state.entries)),
    );
  }
}

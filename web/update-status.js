// Refresh coverage is independent of table filters, ratings and starred rows.
import { canRefresh, esc, fresh, fullDate, pct } from './core.js';
import { t, translate, chainName, marketName } from './i18n.js';
import { ui } from './i18n-ui.js';
import { icon } from './icons.js';

export const statusTitle = t('Состояние обновления', 'Update status');

export function updateGroup(m) {
  if (!fresh(m)) return 'missing';
  const q = m.quote;
  if (
    q.bonusUnverified ||
    q.vaultRewardUnverified ||
    q.statusUnverified ||
    q.campaignScan === 'partial' ||
    q.crossCheck === 'conflict' ||
    q.coverage === 'base_only'
  )
    return 'partial';
  return 'updated';
}

const headings = {
  missing: [t('Нет свежей ставки', 'No fresh rate'), 'bad'],
  partial: [t('Неполные данные', 'Partial data'), 'gold'],
  updated: [t('Обновлено', 'Updated'), 'good'],
};

function reason(m, latest) {
  const q = m.quote;
  if (!fresh(m)) {
    const message = latest?.errors?.find((v) =>
      m.liveSource ? v.startsWith(m.liveSource + ' · ') : v.startsWith('DeFi · ' + m.id + ' · '),
    );
    if (message) return translate(message);
    if (!latest && (!q || q.snapshot))
      return t('Первая проверка ещё не завершена', 'First check pending');
    if (q?.snapshot) return t('Есть только архивная ставка', 'Only an archive rate is available');
    if (q?.expired) return t('Акция завершена', 'Promotion ended');
    if (q?.stale) return t('Ставка устарела', 'Last rate is stale');
    return t('Не получена актуальная ставка', 'No current rate returned');
  }
  const notes = [];
  if (q.crossCheck === 'conflict')
    notes.push(t('Ставки источников расходятся', 'Sources report different rates'));
  if (q.vaultRewardUnverified)
    notes.push(
      t('Не удалось проверить награду Morpho за текущий час', 'Current Morpho reward unavailable'),
    );
  if (q.statusUnverified) notes.push(t('Статус рынка не подтверждён', 'Market status unverified'));
  if (q.bonusUnverified || q.coverage === 'base_only')
    notes.push(t('База обновлена, бонусы не подтверждены', 'Base updated, rewards unverified'));
  if (q.campaignScan === 'partial')
    notes.push(t('Список кампаний Merkl неполный', 'Incomplete Merkl campaign list'));
  if (notes.length) return notes.join(' · ');
  if (q.indicative) return t('Ставка займа, только для справки', 'Borrowing rate for reference');
  if (q.conditional) return t('Ставка зависит от условий', 'Conditions apply');
  return translate(q.source || '');
}

function item(m, latest) {
  const stamp = m.quote && !m.quote.snapshot ? fullDate(m.quote.at) : '—';
  return `<button class="update-row" data-open="${esc(m.id)}">
    <span><b>${esc(m.protocol)} · ${esc(m.asset)}</b> · ${esc(chainName(m))}</span>
    <small>${esc(marketName(m))}</small>
    <span class="update-note">${esc(reason(m, latest))}</span>
    <small>${t('Последняя ставка', 'Last rate')} · ${esc(stamp)}</small>
    ${icon('right', 14)}
  </button>`;
}

function discoveryItem(offer) {
  const address = String(offer.receiptAddress || '');
  const short = address.length > 15 ? address.slice(0, 8) + '…' + address.slice(-6) : address;
  const contract = address
    ? `<small>${t('Контракт', 'Contract')} · <code title="${esc(address)}">${esc(short)}</code></small>`
    : '';
  const prefix = offer.conditional ? t('До ', 'Up to ') : '';
  return `<li class="update-discovery">
    <span><b>${esc(offer.protocol)} · ${esc(offer.asset)}</b> · ${esc(translate(offer.chain))}</span>
    <span>${prefix}${esc(pct(offer.rate))} ${esc(offer.unit)}</span>
    ${contract}
    <small>${t('Проверено', 'Checked')} · ${esc(fullDate(offer.at))}</small>
  </li>`;
}

function discoveries(offers) {
  if (!Array.isArray(offers) || !offers.length) return '';
  return `<details data-update-group="discoveries">
    <summary>${t('Новые предложения вне каталога', 'New offers outside the catalog')} · ${offers.length}</summary>
    <p>${t(
      'У этих предложений пока нет оценки надёжности. Проверьте условия на площадке. Они не входят в расчёты и счётчик обновлений.',
      'These offers have no reliability rating yet. Check the terms with the provider. They are excluded from calculations and the update count.',
    )}</p>
    <ul>${offers.map(discoveryItem).join('')}</ul>
  </details>`;
}

export function updateBody(db) {
  const groups = { missing: [], partial: [], updated: [] };
  const monitored = db.markets.filter(canRefresh);
  for (const m of monitored) groups[updateGroup(m)].push(m);
  const retryCount = monitored.length - groups.updated.length;
  const latest = db.runs[0];
  const blocks = Object.entries(groups).map(([key, markets]) => {
    const [heading, color] = headings[key];
    const open = markets.length && (key !== 'updated' || !retryCount);
    return `<details data-update-group="${key}" ${open ? 'open' : ''}>
      <summary class="${color}">${heading} · ${markets.length}</summary>
      ${markets.map((m) => item(m, latest)).join('') || `<p>${t('Нет предложений', 'No offers')}</p>`}
    </details>`;
  });
  return `<div id="updateStatus">
    <div class="update-totals">
      <strong>${groups.updated.length} / ${monitored.length}</strong>
      <span>${ui.updated}</span>
      <small>${latest ? ui.lastCheck + ' · ' + fullDate(latest.at) : ui.notChecked}</small>
      <button class="btn primary" data-go="retry" data-count="${retryCount}">
        ${icon('refresh', 15)}${t('Повторить для проблемных', 'Retry affected offers')}
      </button>
      <p role="status" id="updateNotice"></p>
    </div>
    ${blocks.join('')}
    ${
      latest?.errors?.length
        ? `<details data-update-group="notes">
      <summary>${t('Сообщения источников', 'Provider messages')} · ${latest.errors.length}</summary>
      ${latest.errors.map((s) => `<p>${esc(translate(s))}</p>`).join('')}
    </details>`
        : ''
    }
    ${discoveries(db.discoveries)}
  </div>`;
}

// Update controls without replacing all rows or stealing focus on every poll.
export function updateControls(dialog, sync) {
  const button = dialog.querySelector('[data-go="retry"]');
  if (!button) return;
  button.disabled = sync.running || sync.offline || !Number(button.dataset.count);
  button.classList.toggle('spin', sync.running);
  const notice = dialog.querySelector('#updateNotice');
  if (sync.running || sync.offline || sync.lastError)
    notice.textContent = sync.offline
      ? ui.offlineFlag
      : sync.running
        ? ui.refreshing
        : translate(sync.lastError);
  else if ([ui.refreshing, ui.disconnected].includes(notice.textContent)) notice.textContent = '';
}

export function redrawUpdates(dialog, db) {
  const old = dialog.querySelector('#updateStatus');
  if (!dialog.open || !old) return;
  const offset = dialog.scrollTop;
  const focused = old.contains(document.activeElement) ? document.activeElement : null;
  const currentGroup = focused?.closest('details')?.dataset.updateGroup;
  const open = new Set(
    [...old.querySelectorAll('details[open]')].map((el) => el.dataset.updateGroup),
  );
  old.outerHTML = updateBody(db);
  for (const group of dialog.querySelectorAll('details[data-update-group]')) {
    if (
      open.has(group.dataset.updateGroup) &&
      group.querySelector('.update-row, .update-discovery')
    )
      group.open = true;
  }
  updateControls(dialog, db.sync);
  if (focused) {
    const target =
      [...dialog.querySelectorAll('.update-row')].find(
        (x) => x.dataset.open === focused.dataset.open,
      ) ||
      dialog.querySelector(`[data-update-group="${currentGroup}"] summary`) ||
      dialog.querySelector('[data-go="retry"]:enabled') ||
      dialog.querySelector('[data-go="close"]');
    target.focus({ preventScroll: true });
  }
  dialog.scrollTop = offset;
}

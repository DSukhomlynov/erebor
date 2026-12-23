import { date, esc as e, fmt, pct } from './core.js';
import { lang, marketName, t, translate } from './i18n.js';

const option = (v, label, current) =>
  `<option value="${e(v)}" ${v === current ? 'selected' : ''}>${e(label)}</option>`;

export function follows(m, s) {
  if (m.manual || s.hidden.includes(m.id)) return false;
  return (
    s.notes[m.id]?.watch ??
    (s.alerts.scope === 'all' || (s.alerts.scope === 'stars' && s.stars.includes(m.id)))
  );
}

export function watchSelector(m, s) {
  if (m.manual) return '';
  const value = s.notes[m.id]?.watch;
  const current = value == null ? '' : value ? 'yes' : 'no';
  return `<label class="field"><span>${t('Уведомления для рынка', 'Market alerts')}</span>
    <select name="watch">${option('', t('Как в настройках', 'Use watchlist settings'), current)}
    ${option('yes', t('Включить для этого рынка', 'Always watch this market'), current)}
    ${option('no', t('Отключить для этого рынка', 'Mute this market'), current)}</select></label>
    ${s.hidden.includes(m.id) ? `<small>${t('Скрытые рынки не участвуют в оповещениях.', 'Hidden markets are excluded from alerts.')}</small>` : ''}`;
}

const labels = {
  above: t('Достигнут порог APR', 'APR threshold reached'),
  below: t('APR ниже порога', 'APR below threshold'),
  rise: t('Рост ставки', 'Rate increase'),
  fall: t('Снижение ставки', 'Rate decrease'),
  new: t('Новый вариант', 'New opportunity'),
  expiry: t('Бонус заканчивается', 'Bonus ending'),
  expired: t('Бонус завершён', 'Bonus ended'),
  depth: t('Снижение ликвидности', 'Liquidity drop'),
  depeg: t('Отклонение цены', 'Peg deviation'),
  peg_ok: t('Возврат в диапазон', 'Back in range'),
  blocked: t('Ограничение', 'Restriction'),
  digest: t('Сводка за день', 'Daily summary'),
};
const statuses = {
  local: t('На ПК', 'Local'),
  sent: t('Отправлено', 'Sent'),
  error: t('Сбой доставки', 'Delivery failed'),
  queued: t('В очереди', 'Queued'),
  unconfirmed: t('Нет подтверждения', 'Unconfirmed'),
  expired: t('Устарело', 'Outdated'),
  cancelled: t('Отменено', 'Cancelled'),
};
const reasons = {
  withdraw: t('Вывод на паузе', 'Withdrawals paused'),
  zero: t('Нет свободной ликвидности', 'No free liquidity'),
  paused: t('Вклады на паузе', 'Deposits paused'),
  check: t('Проверь условия', 'Check availability'),
};
export function eventText(data) {
  const c = data.code;
  if (c === 'digest')
    return `${t('Свежие ставки', 'Fresh quotes')} ${data.fresh}/${data.watched} · ${t('Ограничения', 'Restrictions')} ${data.blocked}`;
  if (c === 'blocked') return reasons[data.reason];
  if (c === 'depth') return '−' + pct(data.pct);
  if (data.end) return date(new Date(data.end * 1000).toISOString());
  if (data.asset)
    return `${data.asset} · ${fmt(data.value, 5)} ${data.currency} (${pct(data.pct)})`;
  return (
    (data.previous != null ? pct(data.previous) + ' → ' : '') +
    pct(data.value) +
    (data.unit === 'APY' ? ' APY' : ' APR')
  );
}

export function eventList(db, settingsLink = false) {
  const events = db.notifications.events;
  const name = (id) => {
    const m = db.markets.find((r) => r.id === id);
    return m
      ? [m.asset, m.protocol, m.kind === 'defi' ? m.chain : '', marketName(m)]
          .filter(Boolean)
          .join(' · ')
      : '';
  };
  const body = events
    .map(({ timestamp, event: v, status }) => {
      const title = name(v.market);
      const leads = (v.leads || [])
        .map(
          (x) =>
            `<small>${e(name(x.market))} · ${pct(x.value)} ${x.unit === 'APY' ? 'APY' : 'APR'}</small>`,
        )
        .join('');
      return `<article class="watch-event"><div class="spread">
        <b class="${['depeg', 'blocked', 'depth'].includes(v.code) ? 'bad' : 'gold'}">${e(labels[v.code])}</b>
        <small>${e(date(new Date(timestamp * 1000).toISOString()))}</small></div>
        ${title ? `<button type="button" data-open="${e(v.market)}">${e(title)} ↗</button>` : ''}
        <div class="spread"><span>${e(eventText(v))}</span><small class="${status === 'error' ? 'bad' : ''}">${e(statuses[status])}</small></div>${leads}</article>`;
    })
    .join('');
  return `<section class="card watch-feed" id="alert-feed"><h2>${t('Журнал уведомлений', 'Alert history')}</h2>
    ${body ? `<div class="watch-entries">${body}</div>` : `<p>${t('Пока событий нет. Добавь рынок в избранное или включи оповещения в его карточке.', 'No events yet. Star a market or enable alerts in its details.')}</p>`}
    ${settingsLink ? `<a href="#settings" class="gold">${t('Настроить уведомления', 'Configure alerts')} →</a>` : ''}
  </section>`;
}

function watchForm(db) {
  const cfg = db.state.alerts;
  const n = (
    k,
    label,
    lo = 0,
    hi = 10000,
    step = '.01',
  ) => `<label class="field"><span>${label}</span>
    <input type="number" name="${k}" min="${lo}" max="${hi}" step="${step}" value="${e(cfg[k])}" required></label>`;
  const check = (k, label) =>
    `<label class="check"><input type="checkbox" name="${k}" ${cfg[k] ? 'checked' : ''}>${label}</label>`;
  const hour = (k, label) =>
    `<label class="field"><span>${label}</span><select name="${k}">${Array.from({ length: 24 }, (_, i) => option(i, String(i).padStart(2, '0') + ':00', cfg[k])).join('')}</select></label>`;
  const watched = db.markets.filter((m) => follows(m, db.state));
  return `<section class="card" id="watch-rules">
    <div class="spread"><h2>${t('Уведомления', 'Alerts')}</h2><span class="watch-total">${t('Рынков', 'Watched')} · ${watched.length}</span></div>
    <p>${t('События сохраняются на ПК. Для отправки в Telegram нужна отдельная настройка.', 'Events are saved locally. Telegram delivery requires a separate setup.')}</p>
    <form id="watch-form">
      <label class="field"><span>${t('Какие рынки отслеживать', 'Markets to monitor')}</span>
      <select name="scope">${option('stars', t('Избранное', 'Favorites'), cfg.scope)}
       ${option('all', t('Все видимые рынки', 'All visible markets'), cfg.scope)}
       ${option('selected', t('Только включённые вручную', 'Only individually enabled markets'), cfg.scope)}</select></label>
      <p>${t('У каждой карточки свой переключатель. Ручные и скрытые рынки исключены. При смене параметров первая проверка задаёт точку отсчёта.', 'Each market has its own override. Hidden and custom markets are excluded. The first check after a threshold change sets a baseline.')}</p>
      <div class="formgrid">
        ${n('minScore', t('Рейтинг для входа от', 'Minimum rating for leads'), 1, 10, '.1')}
        ${n('apr', t('Порог APR, %', 'APR threshold, %'))}
        ${n('move', t('Изменение, п. п.', 'Move, percentage points'), 0.01)}
        ${n('liquidity', t('Падение ликвидности, %', 'Liquidity drop, %'), 0.01, 100)}
        ${n('deviation', t('Отклонение цены, %', 'Peg deviation, %'), 0.01, 100)}
        ${n('expiry', t('До конца бонуса, ч', 'Bonus expiry, hours'), 1, 720, 1)}
      </div>
      <div class="formgrid">
      ${check('apyEnabled', t('Отдельно следить за APY', 'Also monitor APY separately'))}
      ${n('apy', t('Порог APY, %', 'APY threshold, %'))}</div>
      <p>${t('Для рынков с капитализацией, включая Aave V4 и Merkl. Изменения сравниваются только в одинаковых единицах.', 'For compounded rates, including Aave V4 and Merkl. Changes are compared only within the same unit.')}</p>
      <details class="watch-types"><summary>${t('События и ограничения', 'Events and restrictions')}</summary>
      ${check('crossings', t('Переход через порог ставки в обе стороны', 'Rate crosses the threshold in either direction'))}
      ${check('movement', t('Рост или снижение ставки между проверками', 'Rate rises or falls between checks'))}
      ${check('new', t('Новые подходящие рынки', 'New qualifying markets'))}
      ${check('withdrawal', t('Ограничения вкладов и вывода', 'Deposit and withdrawal restrictions'))}
      ${check('depth', t('Снижение свободной ликвидности', 'Drop in free liquidity'))}
      ${check('peg', t('Отклонение цены и возврат в диапазон', 'Peg deviation and return to range'))}
      ${check('bonuses', t('Приближение и окончание бонусов', 'Upcoming and expired bonuses'))}
      <p>${t('Для предложений нужны свежая ставка, цена в пределах порога и отсутствие ограничений. В DeFi также нужна известная положительная ликвидность. Бонусы без подтверждения или срока исключены. Проверки рисков не зависят от рейтинга.', 'Leads require a current rate, price within the configured range and no active restriction. DeFi leads also require positive reported liquidity. Rewards without confirmation or a known end date are excluded. Risk checks apply at any rating.')}</p>
      </details>
      <h3>${t('Расписание по Киеву', 'Schedule in Kyiv time')}</h3>
      ${check('daily', t('Сводка после указанного часа', 'Daily summary after the selected hour'))}
      <div class="formgrid">${hour('digestHour', t('Сводка', 'Daily summary'))}
      <label class="field"><span>${t('Язык Telegram', 'Telegram language')}</span>
        <select name="language">${option('ru', 'Русский', cfg.language)}${option('en', 'English', cfg.language)}</select></label></div>
      ${check('quiet', t('Отложить Telegram на тихие часы', 'Hold Telegram delivery during quiet hours'))}
      <div class="formgrid">${hour('quietStart', t('С', 'From'))}${hour('quietEnd', t('До', 'Until'))}</div>
      <p>${t('Сводка доступна при автообновлении. Когда приложение закрыто или компьютер спит, проверок нет. Снятые с наблюдения рынки исключаются из очереди.', 'The summary uses automatic checks. No checks run with the app closed or the computer asleep. Unwatched markets are removed from the queue.')}</p>
      <p class="bad" id="watch-error" role="alert"></p>
      <button class="btn primary">${t('Сохранить правила', 'Save rules')}</button>
    </form>
  </section>`;
}

function channel(db) {
  const sync = db.sync,
    on = db.notifications.enabled,
    ready = !sync.offline && sync.configured;
  return `<section class="card" id="telegram">
    <div class="spread"><h2>Telegram</h2><span class="${on && ready ? 'good' : 'dim'}">${sync.offline ? t('Офлайн', 'Offline') : !sync.configured ? t('Не подключён', 'Not configured') : on ? t('Включён', 'Active') : t('Выключен', 'Off')}</span></div>
    <p>${t('Сообщения содержат названия рынков и публичные показатели. Балансы, операции и заметки остаются на ПК.', 'Messages contain market names and public figures. Balances, transactions and notes stay on this computer.')}</p>
    <details ${!sync.configured ? 'open' : ''}><summary>${t('Как подключить', 'How to connect')}</summary>
    <ol><li>${t('Создай своего бота в', 'Create a private bot using')} <a target="_blank" rel="noopener noreferrer" class="gold" href="https://t.me/BotFather">@BotFather</a>. ${t('Напиши своему боту /start.', 'Send /start to your bot.')}</li>
    <li>${t('Запусти Telegram.cmd на ПК. Введи токен и числовой ID личного чата. Если ID неизвестен, оставь поле пустым и отправь одноразовую команду своему боту. На macOS и Linux используй команду', 'Run Telegram.cmd on your PC. Enter the bot token and numeric private chat ID. If you don’t know the ID, leave it blank and send the one-time command to your bot. On macOS and Linux run')} <code>python3 app.py --setup-telegram</code>.</li>
    <li>${t('Обнови страницу, проверь доставку и включи отправку. Токен хранится на ПК в отдельном файле без шифрования. Не публикуй его.', 'Reload this page, test delivery and turn it on. The token is stored in a separate local plaintext file. Keep it private.')}</li></ol></details>
    ${sync.notifyError ? `<p class="bad">${t('Последняя отправка не подтверждена. Проверь настройки бота.', 'The last delivery was not confirmed. Check your bot setup.')}</p>` : ''}
    <div class="actions">
    <button type="button" id="bot-test" class="btn" ${ready ? '' : 'disabled'}>${t('Тестовое сообщение', 'Send test')}</button>
    <button type="button" id="bot-switch" class="btn ${on ? '' : 'primary'}" ${ready || on ? '' : 'disabled'}>${on ? t('Отключить', 'Turn off') : t('Включить', 'Turn on')}</button></div>
    <p id="telegram-status" role="status"></p></section>`;
}

export function settingsTools({ db, api, toast, save }) {
  const right = document.querySelector('#main .grid2 > div:last-child');
  right.insertAdjacentHTML('afterbegin', watchForm(db) + channel(db));
  document.querySelector('#main .grid2 > div').insertAdjacentHTML('beforeend', eventList(db));
  const form = document.getElementById('watch-form');
  form.oninput = () => {
    form.dataset.dirty = 'true';
  };
  form.onsubmit = async (ev) => {
    ev.preventDefault();
    const data = new FormData(form),
      cfg = {};
    for (const [k, v] of Object.entries(db.state.alerts)) {
      cfg[k] =
        typeof v === 'boolean' ? data.has(k) : typeof v === 'number' ? +data.get(k) : data.get(k);
    }
    if (cfg.quiet && cfg.quietStart === cfg.quietEnd) {
      form.querySelector('#watch-error').textContent = t(
        'Укажи разное время начала и конца.',
        'Choose different start and end times.',
      );
      return;
    }
    if (await save({ alerts: cfg })) toast(t('Правила сохранены', 'Rules saved'));
  };
  const test = document.getElementById('bot-test'),
    toggle = document.getElementById('bot-switch'),
    status = document.getElementById('telegram-status');
  const responses = {
    missing: t('Не найдены данные бота.', 'No bot credentials found.'),
    offline: t('Режим офлайн.', 'Offline mode.'),
    wait: t('Подожди 30 секунд перед следующим тестом.', 'Wait 30 seconds before another test.'),
    sent: t('Сообщение отправлено.', 'Test sent.'),
    failed: t(
      'Нет подтверждения. Проверь токен, ID чата и доступ к Telegram.',
      'No confirmation. Check token, chat ID and connectivity.',
    ),
  };
  test.onclick = async () => {
    test.disabled = true;
    status.textContent = t('Отправляю…', 'Sending…');
    try {
      const { status: result } = await api('telegram/test', { language: lang });
      status.textContent = responses[result] || responses.failed;
    } catch (err) {
      status.textContent = translate(err.message);
    } finally {
      test.disabled = false;
    }
  };
  toggle.onclick = async () => {
    if (form.dataset.dirty) return toast(t('Сначала сохрани правила.', 'Save your rules first.'));
    toggle.disabled = true;
    try {
      const on = !db.notifications.enabled;
      if (!(await api('telegram', { on })).ok) return toast(responses.missing);
      db.notifications.enabled = on;
      toast(
        on
          ? t('Telegram включён', 'Telegram enabled')
          : t('Telegram выключен', 'Telegram disabled'),
      );
      toggle.textContent = on ? t('Отключить', 'Turn off') : t('Включить', 'Turn on');
      const badge = document.querySelector('#telegram .spread > span');
      badge.textContent = on ? t('Включён', 'Active') : t('Выключен', 'Off');
      badge.className = on ? 'good' : 'dim';
    } catch (err) {
      toast(translate(err.message));
    } finally {
      toggle.disabled = false;
    }
  };
}

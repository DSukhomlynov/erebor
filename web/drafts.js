// A refresh must not erase unsubmitted settings or turn a live quote into an
// old manual rate. Preserve only the in-page input, never write it to disk.
import { t } from './i18n.js';

export function captureDrafts(skip = '') {
  const drafts = [];
  for (const selector of ['#watch-form', '#calc', '#threshold']) {
    if (selector === skip) continue;
    const form = document.querySelector(selector + '[data-dirty]');
    if (!form) continue;
    const fields = [...form.elements]
      .filter((el) => el.name)
      .map((el) => [el.name, el.type === 'checkbox' ? el.checked : el.value]);
    const sections = [...form.querySelectorAll('details')].map((node) => node.open);
    drafts.push({ selector, fields, sections });
  }
  return drafts;
}

export function restoreDrafts(drafts) {
  for (const { selector, fields, sections } of drafts) {
    const form = document.querySelector(selector);
    if (!form) continue;
    const lost = [];
    for (const [name, value] of fields) {
      const field = form.elements.namedItem(name);
      if (!field) continue;
      if (field.type === 'checkbox') field.checked = value;
      else {
        field.value = value;
        if (field.tagName === 'SELECT' && field.value !== value) {
          field.value = '';
          if (selector === '#calc') lost.push(name === 'origin' ? 'before' : 'after');
        }
      }
    }
    form.querySelectorAll('details').forEach((node, i) => (node.open = !!sections[i]));
    form.dataset.dirty = 'true';
    if (selector === '#calc') {
      for (const name of lost) form.elements.namedItem(name).value = '';
      form.oninput();
      if (lost.length)
        document.getElementById('comparison').textContent = t(
          'Рынок больше не подходит для сравнения. Проверь цену и доступность вывода, затем выбери другой рынок.',
          'This market no longer qualifies. Check its price and withdrawal status, then select another market.',
        );
    }
  }
}

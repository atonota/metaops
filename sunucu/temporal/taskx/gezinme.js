function render() {
  for (const key of Object.keys(pages)) {
    const active = key === state.page;
    const tab = el('sekme-' + key);
    tab.setAttribute('aria-selected', String(active));
    tab.tabIndex = active ? 0 : -1;
    const panel = el('gx-' + key);
    panel.hidden = !active;
    panel.setAttribute('role', 'tabpanel');
    panel.setAttribute('aria-labelledby', tab.id);
  }
  applyFilters();
  const panel = el('gx-' + state.page);
  if (state.page === 'takvim') {
    const [start, end] = period();
    panel.innerHTML = calendarHeader(start, end) + (visible.length ?
      (state.mode === 'gun' ? dayView() : monthWeek(start, end)) : '');
  } else if (state.page === 'kanban') {
    panel.innerHTML = visible.length ? board() : '';
  } else if (state.page === 'liste') {
    panel.innerHTML = visible.length ? `<h2>Görev listesi</h2>${table(visible)}` : '';
  } else if (state.page === 'genel') {
    overview();
  } else {
    for (const product of panel.querySelectorAll('[data-urun]')) {
      product.hidden = !included('proje', product.dataset.urun);
    }
  }
  document.title = `${pages[state.page]} | TaskX`;
}

function update(changes, focus, push = true) {
  state = {...state, offset: 0, ...changes};
  render();
  save(push);
  if (focus) {
    const panel = el('gx-' + state.page);
    const target = panel.querySelector(focus) || panel.querySelector('#gx-donem');
    if (target) {
      target.focus({preventScroll: true});
      if (focus === '#gx-donem') panel.scrollIntoView({block: 'start'});
      else target.scrollIntoView({block: 'nearest'});
    }
  }
}
function choosePage(page) {
  if (page !== state.page) update({page});
  el('sekme-' + page).focus();
}
function changeFilter(key, name, active) {
  const picked = new Set(state.selected[key] || []);
  if (active) picked.add(name);
  else picked.delete(name);
  update({selected: {...state.selected, [key]: [...picked]}}, null, false);
}
function closeFilters(except) {
  for (const group of menu.querySelectorAll('details[open]')) {
    if (group !== except) group.open = false;
  }
}
function periodChange(delta) {
  if (!delta) return today;
  let date;
  if (state.mode === 'ay') {
    const first = firstOfMonth(state.day, delta);
    const last = addDays(firstOfMonth(first, 1), -1);
    const desired = addDays(first, asDate(state.day).getUTCDate() - 1);
    date = desired > last ? last : desired;
  } else {
    date = addDays(state.day, delta * (state.mode === 'hafta' ? 7 : 1));
  }
  return date > today ? today : date;
}

function handleClick(event) {
  const button = event.target.closest('button');
  if (!button) return;
  const d = button.dataset;
  if (d.sayfa) {
    choosePage(d.sayfa);
  } else if (button.id === 'gx-ac') {
    const open = button.getAttribute('aria-expanded') !== 'true';
    button.setAttribute('aria-expanded', String(open));
    menu.classList.toggle('gx-acik', open);
  } else if (button.id === 'gx-temizle') {
    if (state.page === 'kuyruk') {
      update({selected: {...state.selected, proje: []}}, null, false);
      menu.querySelector('summary').focus();
    } else {
      el('gorev-ara').value = '';
      update({query: '', selected: {}}, null, false);
      el('gorev-ara').focus();
    }
  } else if (d.kaldir) {
    changeFilter(d.kaldir, options[d.kaldir][d.index], false);
    (el('gx-etiketler').querySelector('button') || (state.page === 'kuyruk' ? menu.querySelector('summary') : el('gorev-ara'))).focus();
  } else if (d.mod) {
    if (d.mod === state.mode) return;
    const from = state.mode === 'gun' ? state.from : state.mode;
    update({mode: d.mod, from, origin: null}, `[data-mod="${d.mod}"]`);
  } else if (d.adim) {
    const day = periodChange(Number(d.adim));
    update({day}, `[data-adim="${d.adim}"]:not(:disabled)`);
    if (!Number(d.adim) && state.mode !== 'gun') {
      const current = el('gx-takvim').querySelector('[aria-current=date], [data-tarih="' + today + '"]');
      if (current) {
        current.querySelector('.gx-gun-ac')?.focus({preventScroll: true});
        current.scrollIntoView({block: 'center'});
      }
    }
  } else if (d.git) {
    const day = d.git;
    const groups = buckets(visible, day);
    const group = d.olcu || ['biten', 'eklenen', 'acilan', 'iptal', 'kalan'].find(key => groups[key].length) || 'biten';
    const origin = {day, shortcut: Boolean(button.closest('#gx-bugun')), metric: d.olcu};
    update({day, mode: 'gun', from: state.mode, origin, group}, '#gx-donem');
  } else if (d.olcu) {
    update({group: d.olcu}, `[data-olcu="${d.olcu}"]`, false);
  } else if (button.id === 'gx-don') {
    const origin = state.origin?.day === state.day ? state.origin : null;
    const source = origin?.shortcut ? '#gx-bugun' : `[data-gun="${state.day}"]`;
    const target = mainKeys.includes(origin?.metric) ? `[data-olcu="${origin.metric}"]` : '.gx-gun-ac';
    update({mode: state.from, origin: null}, `${source} ${target}`);
  } else if (d.urunListesi) {
    update({selected: {...state.selected, proje: [d.urunListesi]}, page: 'liste'});
    el('sekme-liste').focus();
  } else if (d.sirala) {
    update({order: d.sirala, reverse: state.order === d.sirala && !state.reverse}, `[data-sirala="${d.sirala}"]`, false);
  } else if (d.liste) {
    update({offset: state.offset + Number(d.liste)}, '.gx-tablo', false);
  } else if (d.devam) {
    const seen = button.parentElement.querySelectorAll('details').length;
    const rows = boardRows[d.devam];
    button.insertAdjacentHTML('beforebegin', rows.slice(seen, seen + 15).map(t => taskCard(t, true)).join(''));
    button.parentElement.querySelectorAll('summary')[seen].focus();
    if (rows.length <= seen + 15) button.remove();
  }
}

menu.innerHTML = pageTabs() + filterMenu();
const search = el('gorev-ara');
function resume() {
  restore();
  search.value = state.query;
  render();
}
menu.addEventListener('keydown', event => {
  const tab = event.target.closest('[role="tab"]');
  if (tab) {
    const names = Object.keys(pages);
    const index = names.indexOf(tab.dataset.sayfa);
    const next = {ArrowLeft: index - 1, ArrowRight: index + 1, Home: 0, End: names.length - 1}[event.key];
    if (typeof next === 'number') {
      event.preventDefault();
      choosePage(names[(next + names.length) % names.length]);
    }
  }
  if (event.key === 'Escape') {
    const group = event.target.closest('details[open]');
    if (group) {
      event.preventDefault();
      group.open = false;
      group.querySelector('summary').focus();
    } else if (menu.classList.contains('gx-acik') && event.target !== search) {
      el('gx-ac').click();
      el('gx-ac').focus();
    }
  }
});
document.addEventListener('click', event => closeFilters(event.target.closest('details')), true);
document.addEventListener('focusin', event => closeFilters(event.target.closest('details')));
menu.addEventListener('change', event => {
  const box = event.target;
  if (box.type === 'checkbox') changeFilter(box.name, options[box.name][box.value], box.checked);
});
search.addEventListener('input', () => update({query: search.value}, null, false));
app.addEventListener('click', handleClick);
window.addEventListener('popstate', resume);
resume();
save();
menu.hidden = false;

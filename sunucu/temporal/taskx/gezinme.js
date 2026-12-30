let restoring = false;
function changeUI(changes, push = true) {
  if (restoring) return;
  let changed = false;
  for (const [key, value] of Object.entries(changes)) {
    if ((state.ui[key] || '') === value) continue;
    if (value) state.ui[key] = value;
    else delete state.ui[key];
    changed = true;
  }
  if (changed) {
    // Pivot yüklenirken kullanıcı başka bir seçim yaptıysa geç gelen görev odağı almasın.
    if (state.ui.task && !el('gx-ayrinti').open) {
      delete state.ui.task;
      delete state.ui.taskProduct;
    }
    save(push);
  }
}

function render(revealDay = '') {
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
      (state.mode === 'gun' ? dayView() : monthWeek(start, end, revealDay)) : '');
  } else if (state.page === 'kanban') {
    panel.innerHTML = board();
  } else if (state.page === 'liste') {
    panel.innerHTML = '<h2>Görev listesi</h2>' + (visible.length ? table(visible) : '');
  } else if (state.page === 'genel') {
    overview();
  } else if (state.page === 'pivot') {
    renderPivotPanel(panel);
  } else {
    loadSection('kuyruk');
    applyProducts('kuyruk');
  }
  const controls = ['gx-filtreler', 'gx-adet', 'gx-secili'];
  if (state.page === 'kanban') {
    controls.push('gx-pano-ad');
    if (visible.length) controls.push('gx-pano-aciklama', 'gx-pano-durum');
  }
  el('gx-ac').setAttribute('aria-controls', controls.join(' '));
  syncSearchResult();
  syncDetails(panel, true);
  if (tablePage(state) && !panel.querySelector('.gx-tablo')) delete state.offsets[state.page];
  if (state.page === 'kanban' && !visible.length) state.laneLimits = {};
  if (state.ui.sortMenu && !panel.querySelector('.gx-sira-ac')) delete state.ui.sortMenu;
  if (state.ui.jump && !panel.querySelector('[data-ilk]')) delete state.ui.jump;
}

function update(changes, focus, push = true) {
  const next = {...state, ...changes, ui: {...state.ui}};
  if (next.page !== state.page) {
    setFilterPanel(false);
    next.fromOverview = Boolean(changes.fromOverview);
    next.ui = state.ui.refresh ? {refresh: state.ui.refresh} : {};
  }
  if (changes.sorts || changes.mode || changes.group || changes.day) delete next.ui.sortMenu;
  if (changes.day || changes.mode || changes.selected || 'query' in changes) delete next.ui.jump;
  if (next.query !== state.query || next.selected !== state.selected) {
    next.offsets = {};
    next.laneLimits = {};
    delete next.ui.task;
    delete next.ui.taskProduct;
    next.pivotCell = null;
  } else if (changes.sorts) {
    next.offsets = {...state.offsets, [state.page]: 0};
  } else if (next.day !== state.day || next.group !== state.group || next.mode !== state.mode) {
    next.offsets = {...state.offsets, takvim: 0};
  }
  const revealDay = state.mode === 'gun' && next.mode === 'ay' && next.page === 'takvim' ? next.day : '';
  state = next;
  render(revealDay);
  save(push);
  if (focus) {
    const panel = el('gx-' + state.page);
    const sortButton = panel.querySelector('.gx-sira-ac');
    const match = focus.startsWith('[data-sirala') && sortButton?.getClientRects().length
      ? sortButton : panel.querySelector(focus);
    const target = match?.getClientRects().length ? match
      : match?.closest('[data-gun]')?.querySelector('.gx-gun-ac') || panel.querySelector('#gx-donem');
    if (target) {
      target.focus({preventScroll: true});
      if (focus === '#gx-donem') panel.scrollIntoView({block: 'start'});
      else target.scrollIntoView({block: focus === '.gx-tablo' ? 'start' : 'nearest'});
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
  update({selected: {...state.selected, [key]: [...picked]}});
}
function syncSearchResult() {
  const status = el('gx-arama-sonucu');
  let text = '';
  if (state.page === 'kanban' && boardSearchResult && !menu.classList.contains('gx-acik')) {
    // Beş sütun görünüyorsa görevler zaten ekranda. Genişlik eşiğini CSS belirler.
    const other = el('gx-kanban').querySelector('.gx-sutun:not(.gx-etkin)');
    if (other && getComputedStyle(other).display === 'none') text = boardSearchResult;
  }
  if (status.textContent !== text) status.textContent = text;
}
function setFilterPanel(open) {
  menu.classList.toggle('gx-acik', open);
  el('gx-ac').setAttribute('aria-expanded', String(open));
  if (!restoring && state.page === 'kanban') syncSearchResult();
}
function filterSheet() {
  return getComputedStyle(el('gx-filtreler')).display !== 'flex';
}

function positionFilter() {
  const group = menu.querySelector('[data-filtre][open]');
  if (!group) return;
  const panel = group.querySelector('[data-filtre-panel]');
  const sheet = filterSheet();
  const viewport = window.visualViewport;
  if (sheet && viewport) {
    const bottom = document.documentElement.clientHeight - viewport.offsetTop - viewport.height;
    panel.style.setProperty('--gx-filtre-taban', `${Math.max(0, bottom)}px`);
    panel.style.setProperty('--gx-filtre-yukseklik', `${viewport.height}px`);
  } else {
    panel.style.setProperty('--gx-filtre-ust', `${group.getBoundingClientRect().bottom}px`);
  }
  if (panel.open && panel.matches(':modal') === sheet) return;
  // Ekran dönerse açık alanı, aramayı ve kullanıcının odağını koru.
  const focus = document.activeElement;
  if (panel.open) panel.close();
  if (sheet) panel.showModal();
  else panel.show();
  if (panel.contains(focus)) focus.focus({preventScroll: true});
}

function updateChoiceRange(list) {
  const group = list.closest('[data-filtre][open]');
  if (!group) return;
  const rows = list.querySelectorAll('label:not([hidden])');
  const count = rows.length;
  const limit = list.scrollHeight - list.clientHeight;
  // Tarayıcı kaydırma konumunu kesirli, yükseklikleri tam piksel olarak verebilir.
  const tolerance = Math.min(1, limit / 2);
  const up = count > 0 && limit > 0 && list.scrollTop > tolerance;
  const down = count > 0 && limit > 0 && list.scrollTop < limit - tolerance;
  const label = group.querySelector('[data-filtre-aralik]');
  const compact = getComputedStyle(label).getPropertyValue('--gx-filtre-kisa').trim() === '1';
  let text = compact ? `Tümü (${count})` : `${count} seçeneğin tümü`;
  if (count < 2) text = `${count} seçenek`;
  let sample = '';
  if (up || down) {
    const {top, bottom} = list.getBoundingClientRect();
    let first = 0, last = 0, partial = 0;
    for (const [i, row] of rows.entries()) {
      const box = row.getBoundingClientRect();
      if (box.bottom <= top) continue;
      if (box.top >= bottom) break;
      // Çok kısa ekranda tek bir satır bile bütünüyle sığmayabilir.
      if (!partial) partial = i + 1;
      if (box.top < top - 0.5 || box.bottom > bottom + 0.5) continue;
      if (!first) first = i + 1;
      last = i + 1;
    }
    const range = first === last ? first || partial : `${first}–${last}`;
    const describe = value => compact ? `${value} / ${count}` : `${count} seçenekten ${value}`;
    text = describe(range);
    // En uzun aralığa yer ayır. Sayaç değişince liste yeniden boyutlanmasın.
    sample = describe(`${count}–${count}`);
  }
  list.toggleAttribute('data-yukari', up);
  list.toggleAttribute('data-asagi', down);
  // Ekran okuyucuya yalnız arama sonuçlarının sayısı bildirilir.
  if (label.dataset.aralikOrnegi !== sample) label.dataset.aralikOrnegi = sample;
  if (label.textContent !== text) label.firstElementChild.textContent = text;
}

let choiceFrame = null;
const choiceSizes = new ResizeObserver(([entry]) => {
  if (choiceFrame !== null) return;
  const list = entry.target.closest('.gx-secimler');
  if (!list) return;
  choiceFrame = requestAnimationFrame(() => {
    choiceFrame = null;
    updateChoiceRange(list);
  });
});

function openFilter(group, term = '') {
  if (state.page !== 'kuyruk') setFilterPanel(true);
  group.querySelector('summary').focus({preventScroll: true});
  group.querySelector('[data-filtre-ara]').value = term;
  searchChoices(group);
  group.open = true;
  positionFilter();
  const list = group.querySelector('.gx-secimler');
  list.scrollTop = 0;
  choiceSizes.observe(list);
  for (const row of list.querySelectorAll('label')) choiceSizes.observe(row);
  updateChoiceRange(list);
  changeUI({filter: urlFields[group.dataset.filtre], filterSearch: term});
}

function closeFilter(group, results = false, restoreFocus = true) {
  const collapse = results && state.page !== 'kuyruk' && filterSheet();
  choiceSizes.disconnect();
  if (choiceFrame !== null) cancelAnimationFrame(choiceFrame);
  choiceFrame = null;
  const list = group.querySelector('.gx-secimler');
  list.removeAttribute('data-yukari');
  list.removeAttribute('data-asagi');
  group.querySelector('[data-filtre-panel]').close();
  group.open = false;
  if (collapse) setFilterPanel(false);
  const expanded = menu.classList.contains('gx-acik') && (filterSheet() || state.ui.panel);
  // Dışarı tıklandığında odağı taşıma. Geri tuşu yine açık menüye dönsün.
  changeUI({filter: '', filterSearch: '', panel: expanded ? 'filters' : ''});
  if (restoreFocus) (collapse ? el('gx-ac') : group.querySelector('summary')).focus();
}

function closeFilters(except) {
  for (const group of menu.querySelectorAll('[data-filtre][open]')) {
    if (group !== except) closeFilter(group, false, false);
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
  const row = event.target.closest('.gx-tablo tbody tr');
  const button = event.target.closest('button') || row?.querySelector('.gx-kayit');
  if (!button) return;
  const d = button.dataset;
  if (d.gorev) {
    if (event.detail && row && window.getSelection()?.isCollapsed === false) return;
    const task = currentTask(d.gorev, d.gorevUrun);
    if (task) {
      taskDialog.open(task, button);
      changeUI({task: d.gorev, taskProduct: d.gorevUrun});
    }
    return;
  }
  if (d.sayfa) {
    choosePage(d.sayfa);
  } else if (button.id === 'gx-ac') {
    const open = button.getAttribute('aria-expanded') !== 'true';
    setFilterPanel(open);
    changeUI({panel: open ? 'filters' : ''});
  } else if (button.id === 'gx-temizle') {
    if (state.page === 'kuyruk') {
      update({selected: {...state.selected, proje: []}});
      menu.querySelector('summary').focus();
    } else {
      el('gorev-ara').value = '';
      update({query: '', selected: {}});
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
  } else if (button.hasAttribute('data-bos-gunler')) {
    const expanded = state.openMonth !== d.bosGunler;
    state.openMonth = expanded ? d.bosGunler : null;
    button.setAttribute('aria-expanded', String(expanded));
    button.querySelector('span').textContent = emptyDaysLabel(d.adet, expanded);
    el('gx-gunler').classList.toggle('gx-kisa', !expanded);
    button.focus({preventScroll: true});
    save(true);
  } else if (d.ilk) {
    changeUI({jump: 'first-active-day'});
    jumpToFirstDay();
  } else if (d.git) {
    const day = d.git;
    const groups = buckets(visible, day);
    const group = d.olcu || ['biten', 'eklenen', 'acilan', 'iptal', 'kalan'].find(key => groups[key].length) || 'biten';
    const origin = {day, shortcut: Boolean(button.closest('#gx-bugun')), metric: d.olcu};
    update({day, mode: 'gun', from: state.mode, origin, group}, '#gx-donem');
  } else if (d.olcu) {
    update({group: d.olcu}, `[data-olcu="${d.olcu}"]`);
  } else if (button.id === 'gx-don') {
    const origin = state.origin?.day === state.day ? state.origin : null;
    const source = origin?.shortcut ? '#gx-bugun' : `[data-gun="${state.day}"]`;
    const target = mainKeys.includes(origin?.metric) ? `[data-olcu="${origin.metric}"]` : '.gx-gun-ac';
    update({mode: state.from, origin: null}, `${source} ${target}`);
  } else if (button.hasAttribute('data-ilgi')) {
    update({page: 'kanban', lane: 'engel', fromOverview: true}, '#gx-sutun-engel h3');
  } else if (button.hasAttribute('data-ilgi-don')) {
    update({page: 'genel'}, '[data-ilgi]');
  } else if (d.urunListesi) {
    update({selected: {...state.selected, proje: [d.urunListesi]}, page: 'liste'});
    el('sekme-liste').focus();
  } else if (d.pano) {
    selectLane(d.pano);
  } else if (button.matches('.gx-sira-ac')) {
    const open = button.getAttribute('aria-expanded') !== 'true';
    button.setAttribute('aria-expanded', String(open));
    changeUI({sortMenu: open ? 'open' : ''});
  } else if (d.sirala || d.siraYon) {
    const current = sorting();
    const order = d.sirala || d.siraYon;
    const sort = {order, reverse: current.order === order && !current.reverse};
    const focus = d.siraYon ? '[data-sira-yon]' : `[data-sirala="${order}"]`;
    update({sorts: {...state.sorts, [state.page]: sort}}, focus);
  } else if (d.liste) {
    const offset = state.offsets[state.page] + Number(d.liste);
    update({offsets: {...state.offsets, [state.page]: offset}}, '.gx-tablo');
  } else if (d.devam) {
    const seen = button.parentElement.querySelectorAll('.gx-kayit').length;
    const rows = boardRows[d.devam];
    const limit = Math.min(rows.length, seen + 15);
    state.laneLimits[d.devam] = limit;
    button.insertAdjacentHTML('beforebegin', rows.slice(seen, limit).map(t => taskCard(t, true)).join(''));
    button.parentElement.querySelectorAll('.gx-kayit')[seen].focus();
    if (limit === rows.length) button.remove();
    save(true);
  }
}

function selectLane(key, push = true) {
  state.lane = key;
  for (const button of el('gx-kanban').querySelectorAll('[data-pano]')) {
    const active = button.dataset.pano === key;
    button.setAttribute('aria-pressed', String(active));
    el(button.getAttribute('aria-controls')).classList.toggle('gx-etkin', active);
  }
  save(push);
}

menu.innerHTML = pageTabs() + filterMenu();
const search = el('gorev-ara');
const taskDialog = prepareTaskDialog();
const refresh = el('yenileme');
refresh?.addEventListener('click', () => {
  const paused = refresh.getAttribute('aria-pressed') === 'true';
  changeUI({refresh: paused ? 'paused' : ''});
});

function jumpToFirstDay() {
  const panel = el('gx-takvim');
  const day = panel.querySelector('[data-ilk]')?.dataset.ilk;
  const target = [...panel.querySelectorAll('[data-gun] .gx-gun-ac')].find(button => button.dataset.git === day);
  target?.focus({preventScroll: true});
  target?.scrollIntoView({block: 'start'});
}

function currentTask(code, product) {
  return visible.find(t => String(t.kimlik) === code && String(t.proje ?? '') === product);
}
function taskButton(panel, ui) {
  return [...panel.querySelectorAll('[data-gorev]')].find(button =>
    button.dataset.gorev === ui.task && button.dataset.gorevUrun === ui.taskProduct);
}
function restoreTask(panel) {
  const ui = state.ui;
  if (!ui.task) return false;
  // Adresteki ürün ve görev kodu birlikte doğrulandı. Filtreler yalnız listeyi daraltır.
  const row = filterRows.get(JSON.stringify([ui.taskProduct, ui.task]));
  if (!row) {
    delete ui.task;
    delete ui.taskProduct;
    return false;
  }
  if (state.page === 'pivot' && !pivotView) return true;
  const button = taskButton(panel, ui);
  const opener = button?.getClientRects().length ? button : el('sekme-' + state.page);
  let note = '';
  if (!visible.includes(row.task)) {
    const filtered = filterKeys().some(key => !included(key, row.fields[key]));
    note = filtered ? 'Bu görev seçili filtrelere uymuyor.' : 'Bu görev aramanıza uymuyor.';
  }
  taskDialog.open(row.task, opener, note);
  return true;
}

// Geri ve ileri gezinirken yeni bir geçmiş kaydı açma.
function resume(event) {
  const previous = state;
  restoring = true;
  editing = null;
  try {
    taskDialog.close(false);
    closeFilters();
    restore();
    const ui = state.ui;
    search.value = state.query;
    if (refresh && (refresh.getAttribute('aria-pressed') === 'true') !== (ui.refresh === 'paused')) {
      refresh.click();
    }
    setFilterPanel(ui.panel === 'filters');
    render();
    const panel = el('gx-' + state.page);
    if (restoreTask(panel)) return;
    if (ui.filter) {
      const key = urlKey(urlFields, ui.filter);
      const group = [...menu.querySelectorAll('[data-filtre]')].find(item => item.dataset.filtre === key);
      if (group && !group.hidden) {
        openFilter(group, ui.filterSearch);
        return;
      }
    }
    if (ui.jump) {
      jumpToFirstDay();
      return;
    }
    if (!event) return;
    let target;
    if (previous.page === state.page && previous.ui.task) target = taskButton(panel, previous.ui);
    else if (ui.sortMenu || previous.ui.sortMenu) target = panel.querySelector('.gx-sira-ac');
    else if (ui.pivotMenu || previous.ui.pivotMenu) {
      target = panel.querySelector('[data-axis][open] summary') || panel.querySelector('[data-axis] summary');
    } else if (previous.page === state.page && (previous.ui.filter || previous.ui.panel !== ui.panel)) {
      const filter = [...menu.querySelectorAll('[data-filtre]')].find(item => urlFields[item.dataset.filtre] === previous.ui.filter);
      target = filter && (ui.panel || !filterSheet() || state.page === 'kuyruk')
        ? filter.querySelector('summary') : el('gx-ac');
    } else if (previous.fromOverview && state.page === 'genel') target = panel.querySelector('[data-ilgi]');
    else if (state.fromOverview) target = panel.querySelector('.gx-sutun.gx-etkin h3');
    (target?.getClientRects().length ? target : el('sekme-' + state.page)).focus({preventScroll: true});
  } finally {
    restoring = false;
    save();
  }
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
    const group = event.target.closest('[data-filtre][open]');
    if (group) {
      event.preventDefault();
      closeFilter(group);
    }
  }
});
function closeSortOutside(event) {
  if (restoring || !state.ui.sortMenu || event.target.closest('.gx-sira, .gx-tablo thead')) return;
  el('gx-' + state.page).querySelector('.gx-sira-ac')?.setAttribute('aria-expanded', 'false');
  changeUI({sortMenu: ''});
}
document.addEventListener('click', event => {
  closeFilters(event.target.closest('details'));
  closeSortOutside(event);
}, true);
// Geniş görünümde de aynı durumu tut. Daralınca açık filtre ve odağı kaybolmasın.
document.addEventListener('focusin', event => {
  if (restoring) return;
  const group = event.target.closest('[data-filtre]');
  closeFilters(group);
  if (state.page !== 'kuyruk' && (group || event.target.closest('#gx-secili'))) setFilterPanel(true);
});
menu.addEventListener('click', event => {
  const group = event.target.closest('[data-filtre]');
  if (!group) return;
  if (event.target.closest('summary')) {
    event.preventDefault();
    if (group.open) closeFilter(group);
    else openFilter(group);
  } else if (event.target.closest('[data-filtre-kapat]')) {
    closeFilter(group);
  } else if (event.target.closest('[data-filtre-goster]')) {
    closeFilter(group, true);
  } else if (event.target.closest('[data-filtre-temizle]')) {
    group.querySelector('[data-filtre-kapat]').focus({preventScroll: true});
    group.querySelector('[data-filtre-ara]').value = '';
    delete state.ui.filterSearch;
    update({selected: {...state.selected, [group.dataset.filtre]: []}});
  } else if (event.target.matches('[data-filtre-panel]')) {
    const box = event.target.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right ||
        event.clientY < box.top || event.clientY > box.bottom) closeFilter(group);
  }
});
menu.addEventListener('cancel', event => {
  if (event.target.matches('[data-filtre-panel]')) {
    event.preventDefault();
    closeFilter(event.target.closest('[data-filtre]'));
  }
}, true);
// Yazmaya başlarken tek kayıt aç. Sonraki harflerle aynı kaydı güncelle.
let editing;
function startSearch(input) {
  const start = editing !== input;
  editing = input;
  return start;
}
menu.addEventListener('focusout', () => { editing = null; });
menu.addEventListener('input', event => {
  if (!event.target.matches('[data-filtre-ara]')) return;
  const group = event.target.closest('[data-filtre]');
  group.querySelector('.gx-secimler').scrollTop = 0;
  searchChoices(group);
  changeUI({filterSearch: event.target.value}, startSearch(event.target));
});
menu.addEventListener('scroll', event => {
  if (event.target.matches('.gx-secimler')) updateChoiceRange(event.target);
}, true);
new ResizeObserver(positionFilter).observe(el('gx-filtreler'));
new ResizeObserver(syncSearchResult).observe(el('gx-kanban'));
window.visualViewport?.addEventListener('resize', positionFilter);
window.visualViewport?.addEventListener('scroll', positionFilter);
menu.addEventListener('change', event => {
  const box = event.target;
  if (box.matches('[data-filtre] input[type=checkbox]')) changeFilter(box.name, options[box.name][box.value], box.checked);
});
search.addEventListener('input', () => update({query: search.value}, null, startSearch(search)));
app.addEventListener('toggle', event => {
  const panel = el('gx-' + state.page);
  if (event.target.matches('details') && panel.contains(event.target)) syncDetails(panel, false);
}, true);
app.addEventListener('click', handleClick);
app.addEventListener('keydown', event => {
  if (event.key !== 'Escape' || event.defaultPrevented) return;
  if (event.target !== search && event.target.closest('#gx-menu, .gx-pano-sec') &&
      menu.classList.contains('gx-acik') && el('gx-ac').getClientRects().length) {
    event.preventDefault();
    setFilterPanel(false);
    changeUI({panel: ''});
    el('gx-ac').focus();
    return;
  }
  const panel = event.target.closest('[role=tabpanel]');
  const sort = panel?.querySelector('.gx-sira-ac[aria-expanded=true]');
  if (sort) {
    sort.setAttribute('aria-expanded', 'false');
    changeUI({sortMenu: ''});
    sort.focus();
  }
});
app.addEventListener('focusin', event => {
  const lane = event.target.closest('[data-grup]')?.dataset.grup;
  if (!restoring && lane && state.page === 'kanban' && lane !== state.lane) selectLane(lane, false);
});
window.addEventListener('popstate', resume);
menu.hidden = false;
resume();

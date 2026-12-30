// Bağlantı yalnız açık görünümü anlatır. Diğer sekmelerin seçimleri geçmişte kalır.
const taskPageSize = 30;
const firstLaneSize = 10;
const urlViews = {takvim: 'calendar', kanban: 'kanban', liste: 'list', genel: 'overview', kuyruk: 'queues', pivot: 'pivot'};
const urlPeriods = {ay: 'month', hafta: 'week', gun: 'day'};
const urlMetrics = {eklenen: 'added', biten: 'completed', kalan: 'remaining', acilan: 'reopened', iptal: 'cancelled'};
const urlFields = {proje: 'product', durum: 'status', seviye: 'level', hesap: 'account', kuyruk: 'queue', kaynak: 'source'};
const urlSorts = {kimlik: 'task', proje: 'product', durum: 'status', seviye: 'level', hesap: 'account', eklenen: 'created'};
const urlLanes = {sirada: 'queued', suruyor: 'in-progress', engel: 'blocked', bitti: 'completed', iptal: 'cancelled'};
const urlLimits = {sirada: 'queuedLimit', suruyor: 'inProgressLimit', engel: 'blockedLimit', bitti: 'completedLimit', iptal: 'cancelledLimit'};
const urlStatuses = {
  ana_dal: 'merged', bekliyor: 'awaiting-merge', calisiyor: 'in-progress', sirada: 'queued',
  engelli: 'blocked', kapandi: 'pull-request-closed', gereksiz: 'pull-request-missing',
  bilinmiyor: 'unverified', iptal: 'cancelled', kabul: 'accepted', inceleme: 'in-review'
};
const statusNames = new Map([['Bilinmiyor', 'unknown']]);
for (const [key, value] of Object.entries(urlStatuses)) {
  if (data.durumlar[key]) statusNames.set(data.durumlar[key], value);
}
const levelNames = new Map([
  ['PoC', 'poc'], ['MVP', 'mvp'], ['MVP sonrası', 'post-mvp'], ['Büyüme', 'scale'],
  ['Kurumsal', 'enterprise'], ['Seviyesiz', 'none']
]);
const sourceNames = new Map([['Arşiv', 'archive'], ['Yayına hazırlık', 'release-preparation'], ['Geliştirme', 'development']]);

// Kayıt sayısı sıfıra düşse de bağlantıdaki tanımlı filtre kaldırılabilsin.
function retainLinkedFilters(params) {
  if (params.get('view') === 'queues') return;
  const labels = {durum: statusNames.keys(), seviye: levelNames.keys(), kaynak: sourceNames.keys()};
  for (const key of ['hesap', 'kuyruk']) {
    const known = data.filterOptions?.[urlFields[key]];
    labels[key] = ['Belirtilmedi', ...(Array.isArray(known) ? known : [])];
  }
  for (const [key, names] of Object.entries(labels)) {
    const selected = new Set(params.getAll(urlFields[key]));
    if (!selected.size) continue;
    for (const label of names) {
      if (typeof label !== 'string' || !label.trim() || options[key].includes(label)) continue;
      if (selected.has(urlOption(key, label))) options[key].push(label);
    }
    options[key].sort(tr.compare);
  }
}
retainLinkedFilters(new URLSearchParams(location.search));

function urlKey(names, value) {
  return Object.keys(names).find(key => names[key] === value);
}
function urlOption(key, value) {
  if (value === 'Belirtilmedi') return 'unspecified';
  if (key === 'durum') return statusNames.get(value) || 'unknown';
  if (key === 'kaynak') return sourceNames.get(value);
  if (key === 'seviye') return levelNames.get(value) || value;
  if (key === 'kuyruk') return value.replace(/(^| )Kuyruk (\d+)$/, '$1Queue $2');
  if (key === 'hesap' && value === 'Bilinmiyor') return 'unknown';
  return value;
}
// "all" toplamı ile aynı adlı ürün veya hesabı birbirinden ayır.
function urlCell(key, value) {
  if (value === '') return 'all';
  const name = urlOption(key, value);
  return name === 'all' || name.startsWith('value-') ? 'value-' + name : name;
}
function tablePage(current) {
  return current.page === 'liste' || (current.page === 'takvim' && current.mode === 'gun');
}
function taskParameters(current) {
  const params = new URLSearchParams({view: urlViews[current.page]});
  if (current.page === 'takvim') {
    params.set('period', urlPeriods[current.mode]);
    params.set('date', current.day);
    if (current.mode === 'gun') {
      params.set('metric', urlMetrics[current.group]);
      if (current.from === 'hafta') params.set('returnPeriod', 'week');
    }
    if (current.openMonth === firstOfMonth(current.day)) params.set('expandedMonth', current.day.slice(0, 7));
  }
  if (current.page === 'kanban') {
    if (current.lane) params.set('lane', urlLanes[current.lane]);
    for (const [key, name] of Object.entries(urlLimits)) {
      if (current.laneLimits[key] > firstLaneSize) params.set(name, current.laneLimits[key]);
    }
    if (current.fromOverview) params.set('from', 'overview');
  }
  if (current.page === 'pivot') {
    const {pivotRow, pivotCol, pivotCell} = current;
    params.set('row', urlFields[pivotRow]);
    params.set('column', urlFields[pivotCol]);
    if (pivotCell) {
      params.set('rowValue', urlCell(pivotRow, pivotCell.row));
      params.set('columnValue', urlCell(pivotCol, pivotCell.col));
      if (pivotCell.limit > taskPageSize) params.set('limit', pivotCell.limit);
    }
  }
  for (const [key, name] of Object.entries(urlFields)) {
    if (current.page === 'kuyruk' && key !== 'proje') continue;
    const values = (current.selected[key] || []).map(value => urlOption(key, value)).sort();
    for (const value of values) params.append(name, value);
  }
  if (current.page !== 'kuyruk' && current.query) params.set('search', current.query);
  if (tablePage(current)) {
    const sort = current.sorts[current.page];
    if (sort) {
      params.set('sort', urlSorts[sort.order]);
      params.set('direction', sort.reverse ? 'desc' : 'asc');
    }
    const offset = current.offsets[current.page];
    if (offset) params.set('page', 1 + offset / taskPageSize);
  }
  const ui = panelParameters(current, key => current.ui[key]);
  for (const [name, value] of Object.entries(ui)) params.set(name, value);
  return params;
}

function inputText(value) {
  return typeof value === 'string' ? value.replace(/[\r\n]/g, '') : '';
}
function panelParameters(current, read) {
  const ui = {};
  if (read('refresh') === 'paused') ui.refresh = 'paused';
  if (current.page === 'takvim' && current.mode === 'ay' && read('jump') === 'first-active-day') {
    ui.jump = 'first-active-day';
  }
  if (['takvim', 'genel'].includes(current.page)) {
    const keys = inputText(read('details')).split(',').filter(key => /^[a-z0-9][a-z0-9_.-]*$/.test(key));
    if (keys.length) ui.details = [...new Set(keys)].sort().join(',');
  }
  if (current.page !== 'kuyruk' && read('panel') === 'filters') ui.panel = 'filters';
  const filter = read('filter');
  if (urlKey(urlFields, filter) && (current.page !== 'kuyruk' || filter === 'product')) {
    ui.filter = filter;
    const term = inputText(read('filterSearch'));
    if (term) ui.filterSearch = term;
  }
  if (tablePage(current) && read('sortMenu') === 'open') ui.sortMenu = 'open';
  if (current.page === 'pivot' && ['row', 'column'].includes(read('pivotMenu'))) ui.pivotMenu = read('pivotMenu');
  const task = read('task');
  if (task && typeof task === 'string' && (tablePage(current) || ['kanban', 'pivot'].includes(current.page))) {
    const product = read('taskProduct');
    const matches = [...filterRows.values()].filter(({task: t}) =>
      String(t.kimlik) === task && (!product || t.proje === product));
    if (matches.length === 1) {
      ui.task = task;
      ui.taskProduct = matches[0].task.proje;
      delete ui.filter;
      delete ui.filterSearch;
      delete ui.sortMenu;
      delete ui.pivotMenu;
    }
  }
  return ui;
}
function validDay(day) {
  if (typeof day !== 'string' || !/^(?!0000)\d{4}-\d{2}-\d{2}$/.test(day)) return false;
  const date = asDate(day);
  return Number.isFinite(date.getTime()) && asKey(date) === day;
}
function countParameter(raw, max) {
  const n = typeof raw === 'string' && /^[1-9]\d*$/.test(raw) ? Number(raw) : raw;
  return Number.isSafeInteger(n) && n > 0 && n <= max ? n : 0;
}
function readFilters(next, params, saved) {
  const queues = next.page === 'kuyruk';
  next.query = inputText(queues ? saved.query : params.get('search') ?? saved.query);
  for (const [key, name] of Object.entries(urlFields)) {
    const previous = saved.selected?.[key];
    const incoming = (!queues || key === 'proje') && params.has(name);
    const choices = new Set(incoming ? params.getAll(name) : Array.isArray(previous) ? previous : []);
    if (!choices.size) continue;
    // Eski kayıtlarda kuyruk adının başında ürün adı yoktu.
    if (key === 'kuyruk' && !incoming) {
      for (const {task, fields} of filterRows.values()) {
        if (task.kuyruk && choices.has(task.kuyruk)) choices.add(fields.kuyruk);
      }
    }
    next.selected[key] = options[key].filter(value => choices.has(incoming ? urlOption(key, value) : value));
  }
}
function readTables(next, params, saved) {
  for (const page of ['liste', 'takvim']) {
    const current = tablePage(next) && page === next.page;
    const legacy = saved.page === page;
    const old = saved.sorts?.[page] || (legacy ? saved : null);
    const order = current && params.has('sort') ? urlKey(urlSorts, params.get('sort')) : old?.order;
    if (typeof order === 'string' && Object.hasOwn(urlSorts, order)) {
      const reverse = current && (params.has('direction') || params.has('sort'))
        ? params.get('direction') === 'desc' : old.reverse === true;
      next.sorts[page] = {order, reverse};
    }
    const offset = current && params.has('page')
      ? (countParameter(params.get('page'), Math.ceil(tasks.length / taskPageSize)) - 1) * taskPageSize
      : saved.offsets?.[page] ?? (legacy ? saved.offset : 0);
    if (Number.isSafeInteger(offset) && offset > 0 && offset < tasks.length && offset % taskPageSize === 0) {
      next.offsets[page] = offset;
    }
  }
}
function selection(params, name, names, old) {
  if (params.has(name)) return urlKey(names, params.get(name));
  return typeof old === 'string' && Object.hasOwn(names, old) ? old : undefined;
}
function readPivot(next, params, saved) {
  next.pivotRow = selection(params, 'row', urlFields, saved.pivotRow) || 'proje';
  next.pivotCol = selection(params, 'column', urlFields, saved.pivotCol) || 'durum';
  if (next.pivotCol === next.pivotRow) {
    const other = next.pivotRow === 'durum' ? 'proje' : 'durum';
    if (params.has('column') && !params.has('row')) next.pivotRow = other;
    else next.pivotCol = other;
  }
  const cell = saved.pivotCell;
  const incoming = params.has('rowValue') || params.has('columnValue');
  function choice(key, name, old) {
    if (incoming) {
      const value = params.get(name);
      return value === 'all' ? '' : options[key].find(item => urlCell(key, item) === value);
    }
    return old === '' || options[key].includes(old) ? old : undefined;
  }
  const row = choice(next.pivotRow, 'rowValue', cell?.row);
  const col = choice(next.pivotCol, 'columnValue', cell?.col);
  if (row === undefined || col === undefined) return;
  next.pivotCell = {row, col};
  const max = Math.ceil(tasks.length / taskPageSize) * taskPageSize;
  const limit = countParameter(params.get('limit') ?? cell?.limit, max);
  if (limit > taskPageSize && limit % taskPageSize === 0) next.pivotCell.limit = limit;
}

function stateFromParameters(params, saved) {
  const next = initialState();
  if (!saved || typeof saved.page !== 'string' || !Object.hasOwn(pages, saved.page)) saved = {};
  next.page = selection(params, 'view', urlViews, saved.page) || next.page;
  const inactive = new URLSearchParams();
  const calendar = next.page === 'takvim' ? params : inactive;
  const board = next.page === 'kanban' ? params : inactive;
  next.mode = selection(calendar, 'period', urlPeriods, saved.mode) || next.mode;
  next.group = selection(calendar, 'metric', urlMetrics, saved.group) || next.group;
  next.from = selection(calendar, 'returnPeriod', urlPeriods, saved.from) === 'hafta' ? 'hafta' : 'ay';
  const day = calendar.get('date') ?? saved.day;
  if (validDay(day)) next.day = day > today ? today : day;
  const expanded = calendar.has('expandedMonth') ? calendar.get('expandedMonth') + '-01' : saved.openMonth;
  if (validDay(expanded) && expanded.endsWith('-01') && expanded <= today) next.openMonth = expanded;
  if (saved.origin?.day === next.day) {
    const {shortcut, metric} = saved.origin;
    next.origin = {day: next.day, shortcut: shortcut === true, metric: mainKeys.includes(metric) ? metric : null};
  }
  next.lane = selection(board, 'lane', urlLanes, saved.lane) || null;
  next.fromOverview = next.page === 'kanban' && (params.has('from') ? params.get('from') === 'overview' : saved.fromOverview === true);
  for (const [key, name] of Object.entries(urlLimits)) {
    const limit = countParameter(board.get(name) ?? saved.laneLimits?.[key], tasks.length);
    if (limit > firstLaneSize) next.laneLimits[key] = limit;
  }
  readFilters(next, params, saved);
  readTables(next, params, saved);
  readPivot(next, next.page === 'pivot' ? params : inactive, saved);
  next.ui = panelParameters(next, key => params.get(key) ?? saved.ui?.[key]);
  return next;
}

'use strict';

const el = id => document.getElementById(id);
const app = el('gx');
const data = JSON.parse(el('gx-veri').textContent);
const today = data.bugun;
const last = data.son_gun || (data.eski ? data.olcum?.slice(0,10) : today);
const observed = data.olcum && !Number.isNaN(Date.parse(data.olcum))
  ? new Date(data.olcum).toLocaleString('tr', {dateStyle: 'full', timeStyle: 'short', timeZone: 'Europe/Istanbul'}) : '';
const tasks = data.gorevler;
const menu = el('gx-menu');
const icons = {
  takvim: 'M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM3 10h18M8 3v4m8-4v4M8 14h2m4 0h2m-8 3h2',
  kanban: 'M4 4h4v16H4zM10 4h4v10h-4zM16 4h4v13h-4z',
  liste: 'M4 6h1m4 0h11M4 12h1m4 0h11M4 18h1m4 0h11',
  genel: 'M4 20h16M6 16v-5m6 5V4m6 12V8',
  kuyruk: 'M4 6h16v5H4zM4 14h16v5H4zM7 8.5h1m-1 8h1',
  pivot: 'M4 4h16v16H4zM4 10h16M10 4v16M14 14h3m-3 3h3',
  ara: 'M18 10.5a7.5 7.5 0 1 0-15 0 7.5 7.5 0 0 0 15 0Zm-2 5.5 5 5',
  sirala: 'M7 20V4m-4 4 4-4 4 4M17 4v16m-4-4 4 4 4-4',
  artan: 'M12 20V4m-7 7 7-7 7 7',
  azalan: 'M12 4v16m-7-7 7 7 7-7',
  filtre: 'M3 7h5m4 0h9M3 17h10m4 0h4M8 5h4v4H8zM13 15h4v4h-4z',
  asagi: 'M6 9l6 6 6-6',
  once: 'M15 6l-6 6 6 6',
  sonra: 'M9 6l6 6-6 6',
  ilerle: 'M4 12h16m-6-6 6 6-6 6',
  sirada: 'M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18Z',
  suruyor: 'M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18Zm0 5v4l3 2',
  engel: 'M12 3 22 20H2ZM12 9v4m0 3v.1',
  bitti: 'M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18ZM8 12l3 3 5-6',
  iptal: 'M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18ZM6 18 18 6',
  kapat: 'M6 6l12 12M6 18 18 6',
  ac: 'M6 18 18 6M6 6h12v12'
};
function icon(key) {
  return `<svg class="gx-ikon" aria-hidden="true" focusable="false" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[key]}"/></svg>`;
}
function esc(value) {
  const entities = {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'};
  return String(value ?? '').replace(/[&<>"']/g, c => entities[c]);
}
const tr = new Intl.Collator('tr', {numeric: true, sensitivity: 'base'});
const pages = {takvim: 'Takvim', kanban: 'Kanban', liste: 'Liste', genel: 'Genel bakış', kuyruk: 'Kuyruklar', pivot: 'Pivot'};
const modes = {ay: 'Ay', hafta: 'Hafta', gun: 'Gün'};
const metrics = {eklenen: 'Eklenen', biten: 'Biten', kalan: 'Kalan', acilan: 'Yeniden açılan', iptal: 'İptal edilen'};
const keys = Object.keys(metrics);
const mainKeys = keys.slice(0, 3);
const dayNames = ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar'];
const filters = {proje: 'Ürün', durum: 'Durum', seviye: 'Seviye', hesap: 'Hesap', kuyruk: 'Kuyruk', kaynak: 'Kaynak'};
const values = (t, k) => {
  if (k === 'durum') return t.plane_durum === 'Cancelled' ? 'İptal edildi' : data.durumlar[t.durum] || 'Bilinmiyor';
  if (k === 'kaynak') return t.arsiv ? 'Arşiv' : t.yayin ? 'Yayına hazırlık' : 'Geliştirme';
  if (k === 'kuyruk' && t.kuyruk && t.proje) return `${t.proje} ${t.kuyruk}`;
  return t[k] || 'Belirtilmedi';
};
const searchKey = text => text.toLocaleLowerCase('tr').replace(/ı/g, 'i');
// Bir Plane görevi, birden fazla kod değişikliği içerse de tek kayıt sayılır.
const filterRows = new Map();
for (const task of tasks) {
  const id = JSON.stringify([task.proje, task.kimlik]);
  if (filterRows.has(id)) continue;
  const text = searchKey([task.kimlik, task.baslik, task.yayin, task.proje].join(' '));
  const fields = Object.fromEntries(Object.keys(filters).map(key => [key, values(task, key)]));
  filterRows.set(id, {task, text, fields});
}
const options = Object.fromEntries(Object.keys(filters).map(key => [
  key, [...new Set(Array.from(filterRows.values(), row => row.fields[key]))].sort(tr.compare)
]));
const formatFilterCount = new Intl.NumberFormat('tr-TR', {useGrouping: false}).format;
const queueProducts = new Set(data.urunler || options.proje);
options.proje = [...new Set([...options.proje, ...queueProducts])].sort(tr.compare);
let state = {
  page: 'takvim', mode: 'ay', day: last || today, group: 'biten', selected: {}, query: '',
  pivotRow: 'proje', pivotCol: 'durum', pivotCell: null,
  lane: null, sorts: {}, offsets: {}, laneLimits: {}, from: 'ay', openMonth: null, fromOverview: false
};
let visible = tasks;

function save(push = false) {
  history[push ? 'pushState' : 'replaceState']({gx: state}, '');
}
function restore() {
  const last = history.state?.gx;
  if (last && Object.hasOwn(pages, last.page) && Object.hasOwn(modes, last.mode)) {
    const {offset = 0, offsets = {[last.page]: offset}, laneLimits = {}, ...saved} = last;
    const sorts = saved.sorts || (saved.order ? {[saved.page]: {order: saved.order, reverse: saved.reverse}} : {});
    state = {...state, ...saved, sorts, offsets, laneLimits};
    if (state.day > today) state.day = today;
    // Eski seçimlerde aynı kuyruk adı tüm ürünler için geçerliydi.
    const savedQueues = state.selected.kuyruk || [];
    if (savedQueues.length) {
      const queues = new Set(savedQueues);
      for (const {task, fields} of filterRows.values()) {
        if (task.kuyruk && savedQueues.includes(task.kuyruk)) queues.add(fields.kuyruk);
      }
      state.selected.kuyruk = [...queues];
    }
    for (const key of Object.keys(filters)) {
      state.selected[key] = (state.selected[key] || []).filter(value => options[key].includes(value));
    }
  }
}
function pageTabs() {
  return `<div role="tablist" aria-label="Görev görünümleri">${Object.entries(pages).map(([key, name]) =>
    `<button id="sekme-${key}" type="button" role="tab" data-sayfa="${key}" aria-controls="gx-${key}" aria-label="${name}" title="${name}">${icon(key)}</button>`
  ).join('')}</div>`;
}

function filterMenu() {
  const groups = Object.entries(filters).map(([key, label]) => {
    const choices = options[key].map((value, i) => `
      <label><input type="checkbox" name="${key}" value="${i}">
        <span data-filtre-ad>${esc(value)}</span><span data-filtre-sayi></span></label>`).join('');
    return `<details data-filtre="${key}">
      <summary aria-haspopup="dialog" aria-controls="gx-sec-${key}"><span>${label}</span>${icon('asagi')}</summary>
      <dialog id="gx-sec-${key}" data-filtre-panel aria-labelledby="gx-sec-ad-${key}">
        <div class="gx-filtre-ust">
          <h3 id="gx-sec-ad-${key}">${label}</h3><span data-filtre-secili></span>
          <button type="button" data-filtre-kapat autofocus>${icon('kapat')}Kapat</button>
        </div>
        <div class="gx-filtre-ara">${icon('ara')}
          <input type="search" data-filtre-ara placeholder="${label} ara" aria-label="${label} ara" autocomplete="off">
        </div>
        <div class="gx-filtre-ozet">
          <span data-filtre-adet role="status"></span>
          <span data-filtre-aralik aria-hidden="true"><span></span></span>
          <span class="gx-filtre-yon" aria-hidden="true">${icon('artan')}${icon('azalan')}</span>
          <span data-filtre-birim>Görev</span>
        </div>
        <div class="gx-secimler" role="group" aria-label="${label}">
          ${choices}<p data-filtre-bos hidden></p>
        </div>
        <div class="gx-filtre-alt">
          <button type="button" data-filtre-temizle aria-label="${label} seçimini temizle">Temizle</button>
          <button type="button" data-filtre-goster></button>
        </div>
      </dialog></details>`;
  }).join('');
  return `<div class="gx-arac" role="search" aria-label="Görevleri filtrele">
    <label id="gx-arama">${icon('ara')}<input type="search" id="gorev-ara" placeholder="Görev ara" aria-label="Görev ara" aria-description="Görev adını veya kodunu yazın." autocomplete="off"></label>
    <button type="button" id="gx-ac" aria-expanded="false" aria-controls="gx-filtreler">${icon('filtre')}Filtreler</button>
    <div id="gx-filtreler">${groups}</div><span id="gx-adet" role="status"></span></div>
    <div id="gx-secili" hidden><div id="gx-etiketler"></div>
      <button id="gx-temizle" type="button">Filtreleri temizle</button></div>`;
}

function filterKeys() {
  return state.page === 'kuyruk' ? ['proje'] : Object.keys(filters);
}
function included(key, value) {
  return !state.selected[key]?.length || state.selected[key].includes(value);
}
function filterTasks(keys, words) {
  const counts = Object.fromEntries(keys.map(key => [key, new Map()]));
  visible = [];
  for (const {task, text, fields} of filterRows.values()) {
    if (!words.every(word => text.includes(word))) continue;
    // Bir alanın sayacı, o alandaki seçimi dışarıda bırakır.
    const missed = keys.filter(key => !included(key, fields[key]));
    if (missed.length > 1) continue;
    if (!missed.length) visible.push(task);
    for (const key of missed.length ? missed : keys) {
      const value = fields[key];
      counts[key].set(value, (counts[key].get(value) || 0) + 1);
    }
  }
  return counts;
}

function searchChoices(group) {
  const key = group.dataset.filtre;
  const words = searchKey(group.querySelector('[data-filtre-ara]').value.trim()).split(/\s+/);
  let shown = 0;
  for (const box of group.querySelectorAll('input[type=checkbox]')) {
    const name = options[key][box.value];
    const unavailable = state.page === 'kuyruk' && !queueProducts.has(name) && !box.checked;
    const row = box.closest('label');
    row.hidden = unavailable || !words.every(word => searchKey(name).includes(word));
    if (!row.hidden) shown++;
  }
  const total = group.querySelector('[data-filtre-adet]');
  const label = `${formatFilterCount(shown)} seçenek`;
  if (total.textContent !== label) total.textContent = label;
  const empty = group.querySelector('[data-filtre-bos]');
  empty.hidden = Boolean(shown);
  empty.textContent = words[0] ? 'Aramanıza uyan seçenek yok.' : 'Seçenek yok.';
  if (group.open) updateChoiceRange(group.querySelector('.gx-secimler'));
}

function applyFilters() {
  const fields = filterKeys();
  const queue = state.page === 'kuyruk';
  const words = queue ? [] : searchKey(state.query.trim()).split(/\s+/);
  const counts = filterTasks(fields, words);
  const total = queue ? [...queueProducts].filter(name => included('proje', name)).length : visible.length;
  const result = `${formatFilterCount(total)} ${queue ? 'ürünü' : 'görevi'} göster`;
  const tags = [];
  for (const group of menu.querySelectorAll('[data-filtre]')) {
    const key = group.dataset.filtre;
    group.hidden = !fields.includes(key);
    if (group.hidden) continue;
    const active = state.selected[key] || [];
    group.querySelector('summary span').textContent = filters[key] + (active.length ? ` (${active.length})` : '');
    group.querySelector('[data-filtre-secili]').textContent = active.length ? `${formatFilterCount(active.length)} seçili` : 'Tümü';
    group.querySelector('[data-filtre-temizle]').disabled = !active.length;
    group.querySelector('[data-filtre-goster]').textContent = result;
    group.querySelector('[data-filtre-birim]').hidden = queue;
    for (const box of group.querySelectorAll('input[type=checkbox]')) {
      const name = options[key][box.value];
      const amount = counts[key].get(name) || 0;
      const badge = box.closest('label').querySelector('[data-filtre-sayi]');
      box.checked = active.includes(name);
      box.disabled = !queue && !amount && !box.checked;
      box.setAttribute('aria-label', name);
      badge.hidden = queue;
      badge.textContent = queue ? '' : formatFilterCount(amount);
      box.setAttribute('aria-description', queue ? '' : `${badge.textContent} görev`);
      if (box.checked) {
        const label = esc(`${filters[key]} ${name}`);
        tags.push(`<button type="button" data-kaldir="${key}" data-index="${box.value}" aria-label="${label} filtresini kaldır">${label}${icon('kapat')}</button>`);
      }
    }
    searchChoices(group);
  }
  el('gx-arama').hidden = queue;
  el('gx-ac').hidden = queue;
  menu.classList.toggle('gx-tek-filtre', queue);
  const count = el('gx-adet');
  count.hidden = queue || state.page === 'pivot';
  count.textContent = count.hidden ? '' : `${visible.length} görev`;
  menu.classList.toggle('gx-suzuldu', !queue && Boolean(tags.length || state.query));
  el('gx-etiketler').innerHTML = tags.join('');
  el('gx-secili').hidden = !tags.length && (queue || !state.query);
  const alerts = [];
  if (!queue) {
    if (data.eski) alerts.push(observed ? 'Son görev kaydı ' + esc(observed) + '. Daha yeni veri yok.' : 'Görev kaydı güncel değil.');
    const staleNotice = /^Takvim güncellenemedi\. Son kayıt saat \d{2}:\d{2} itibarıyla geçerli\.$/;
    if (data.uyari && !(data.eski && staleNotice.test(data.uyari))) alerts.push(esc(data.uyari));
    if (!data.eski && data.eksik && !data.uyari) alerts.push('TaskX bazı kayıtları okuyamadı. Sayılar eksik olabilir.');
    const unknown = visible.filter(t => !t.eklenen).length;
    if (unknown) alerts.push(`${unknown} görevin eklenme tarihi yok. Eklenen ve kalan sayıları yalnız bilinen kayıtları gösterir.`);
    if (!visible.length) {
      alerts.push(tasks.length ? 'Filtrelere uyan görev yok.' : 'Görev kaydı bulunamadı.');
    }
  }
  el('gx-bilgi').innerHTML = alerts.map(text => `<p class="gx-uyari">${text}</p>`).join('');
}

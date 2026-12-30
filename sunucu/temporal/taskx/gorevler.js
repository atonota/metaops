function taskInfo(t) {
  const fields = [];
  const item = (label, value) => {
    if (value) fields.push(`<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`);
  };
  item('Şu anki durum', values(t, 'durum'));
  const planeLabels = {'Done': 'Bitti', 'Todo': 'Sırada', 'Backlog': 'Sırada', 'In Progress': 'Sürüyor', 'Cancelled': 'İptal edildi', 'Blocked': 'Engelli'};
  item('Plane durumu', planeLabels[t.plane_durum] || t.plane_durum);
  item('Ürün', t.proje);
  item('Seviye', values(t, 'seviye'));
  item('Hesap', values(t, 'hesap'));
  item('Kuyruk', t.kuyruk);
  item('Kaynak', values(t, 'kaynak'));
  item('Yayın maddesi', t.yayin);
  item('Eklendi', t.eklenen ? labelDate(t.eklenen) : 'Tarih bilinmiyor');
  for (const key of ['biten', 'acilan', 'iptal']) {
    item(metrics[key], t[key]?.map(date => labelDate(date)).join(', '));
  }
  if (t.basladi && !Number.isNaN(Date.parse(t.basladi))) {
    item('Başlangıç', new Date(t.basladi).toLocaleString('tr', {
      dateStyle: 'full', timeStyle: 'short', timeZone: 'Europe/Istanbul'
    }));
  }
  if (t.sureler) {
    for (const [field, title] of [['kodlama_sn', 'Kodlama'], ['test_bekleme_sn', 'Test bekleme']]) {
      const seconds = t.sureler[field];
      if (Number.isInteger(seconds) && seconds >= 0) {
        item(title, `${Math.floor(seconds / 3600)} saat ${Math.floor(seconds / 60) % 60} dakika ${seconds % 60} saniye`);
      }
    }
    item('Son aşama', data.asamalar[t.sureler.asama]);
  }
  item('Kod isteği', data.kodlar[t.pr_kod]);
  const link = t.pr_url && /^https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/pull\/\d+$/.test(t.pr_url)
    ? `<a href="${esc(t.pr_url)}" aria-label="${esc(t.kimlik)} için GitHub isteğini aç">GitHub isteğini aç ${icon('ac')}</a>` : '';
  return `<div class="gx-icerik"><dl>${fields.join('')}</dl>${link}</div>`;
}
function taskCard(t, compact = false) {
  const badges = compact ? `<span class="gx-rozet"><span>${esc(t.proje)}</span><span>${esc(values(t, 'durum'))}</span></span>` : '';
  return `<button type="button" class="gx-kayit" data-gorev="${esc(t.kimlik)}" data-gorev-urun="${esc(t.proje)}" aria-haspopup="dialog" aria-controls="gx-ayrinti">
    <span><b>${esc(t.kimlik)}</b><span class="gx-ad">${esc(t.baslik || 'Görev adı yok')}</span>${badges}</span>
    ${icon('ilerle')}</button>`;
}

// Ayrıntılar, kullanıcı görev seçtiğinde ortak pencereye yazılır.
function prepareTaskDialog() {
  app.insertAdjacentHTML('beforeend', `<dialog id="gx-ayrinti" aria-labelledby="gx-ayrinti-kod gx-ayrinti-baslik">
    <div class="gx-ayrinti-ust">
      <strong id="gx-ayrinti-kod"></strong>
      <button id="gx-ayrinti-kapat" type="button" autofocus>${icon('kapat')}Kapat</button>
    </div>
    <div class="gx-ayrinti-govde" role="region" aria-label="Görev ayrıntıları" tabindex="0"></div>
  </dialog>`);
  const dialog = el('gx-ayrinti');
  const content = dialog.querySelector('.gx-ayrinti-govde');
  let opener;
  function closeTask(restoreFocus = true) {
    if (!dialog.open) return;
    dialog.removeAttribute('data-acik');
    dialog.inert = true;
    dialog.close();
    if (restoreFocus && opener?.isConnected) opener.focus({preventScroll: true});
    opener = null;
    // Yalnız görsel içeriği geçiş sonuna kadar tut. Yeni açılan görevi silme.
    const heading = content.firstElementChild;
    Promise.allSettled(dialog.getAnimations().map(animation => animation.finished)).then(() => {
      if (dialog.open || content.firstElementChild !== heading) return;
      dialog.inert = false;
      content.replaceChildren();
    });
  }
  function dismiss() {
    closeTask();
    changeUI({task: '', taskProduct: ''});
  }
  el('gx-ayrinti-kapat').addEventListener('click', dismiss);
  dialog.addEventListener('cancel', event => {
    event.preventDefault();
    dismiss();
  });
  dialog.addEventListener('click', event => {
    if (event.target !== dialog) return;
    const box = dialog.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right ||
        event.clientY < box.top || event.clientY > box.bottom) dismiss();
  });
  function openTask(task, button, note = '') {
    if (dialog.open) return;
    opener = button;
    opener?.focus({preventScroll: true});
    el('gx-ayrinti-kod').textContent = task.kimlik;
    const notice = note ? `<p class="gx-uyari" id="gx-ayrinti-uyari">${esc(note)}</p>` : '';
    content.innerHTML = `<h2 id="gx-ayrinti-baslik">${esc(task.baslik || 'Görev adı yok')}</h2>${notice}${taskInfo(task)}`;
    if (note) dialog.setAttribute('aria-describedby', 'gx-ayrinti-uyari');
    else dialog.removeAttribute('aria-describedby');
    dialog.inert = false;
    dialog.showModal();
    el('gx-ayrinti-kapat').focus({preventScroll: true});
    content.scrollTop = 0;
    // Geçişin başlangıç konumunu tarayıcıya hesaplat.
    dialog.getBoundingClientRect();
    dialog.setAttribute('data-acik', '');
  }
  return {open: openTask, close: closeTask};
}
function sorting() {
  return state.sorts[state.page] || {order: 'kimlik', reverse: false};
}

function table(rows) {
  const {order, reverse} = sorting();
  const columns = {kimlik: 'Görev', proje: 'Ürün', durum: 'Şu anki durum', seviye: 'Seviye', hesap: 'Hesap', eklenen: 'Eklendi'};
  const size = taskPageSize;
  const sorted = rows.slice().sort((a, b) => {
    const compare = tr.compare(values(a, order), values(b, order)) || tr.compare(a.kimlik, b.kimlik);
    return reverse ? -compare : compare;
  });
  const saved = state.offsets[state.page];
  const offset = Number.isSafeInteger(saved) && saved >= 0 && saved < rows.length && saved % size === 0 ? saved : 0;
  state.offsets[state.page] = offset;
  const direction = reverse ? 'azalan' : 'artan';
  const flip = reverse ? 'Artan sırada göster' : 'Azalan sırada göster';
  const headings = Object.entries(columns).map(([key, heading]) => {
    const active = order === key;
    const sort = active ? (reverse ? 'descending' : 'ascending') : 'none';
    const hint = active ? flip : 'Artan sırada göster';
    return `<th role="columnheader" scope="col" aria-sort="${sort}">
      <button type="button" data-sirala="${key}" title="${hint}" aria-description="${hint}">
        <span>${heading}</span>${icon(active ? direction : 'sirala')}</button></th>`;
  }).join('');
  const cell = (key, value) => `<td role="cell"><span class="gx-alan-adi">${columns[key]}</span>${esc(value)}</td>`;
  const body = sorted.slice(offset, offset + size).map(t => `<tr role="row">
    <td role="cell">${taskCard(t)}</td>
    ${['proje', 'durum', 'seviye', 'hesap'].map(k => cell(k, values(t, k))).join('')}
    ${cell('eklenen', t.eklenen ? labelDate(t.eklenen) : 'Bilinmiyor')}</tr>`).join('');
  const max = Math.min(offset + size, rows.length);
  const pager = rows.length <= size ? '' : `<div class="gx-sayfalar">
    <button type="button" data-liste="-${size}" ${offset === 0 ? 'disabled' : ''}>Önceki</button>
    <span role="status">${rows.length} görevden ${offset + 1}–${max}</span>
    <button type="button" data-liste="${size}" ${max === rows.length ? 'disabled' : ''}>Sonraki</button></div>`;
  return `<div class="gx-liste-baslik">
    <div class="gx-sira" role="group" aria-label="Sıralama">
      <button class="gx-sira-ac" type="button" aria-controls="gx-siralar-${state.page}" aria-expanded="${state.ui.sortMenu === 'open'}">
        Sırala <span>${columns[order]}</span></button>
      <button type="button" data-sira-yon="${order}" title="${flip}" aria-description="${flip}">
        ${icon(direction)}${reverse ? 'Azalan' : 'Artan'}</button>
    </div>
    ${pager}</div>
    <div class="gx-tablo" role="region" aria-label="Görev listesi" tabindex="0">
      <table role="table" aria-label="Görevler">
        <thead role="rowgroup" id="gx-siralar-${state.page}"><tr role="row">${headings}</tr></thead>
        <tbody role="rowgroup">${body}</tbody>
      </table>
    </div>`;
}
function laneFor(t) {
  if (t.durum === 'iptal' || t.plane_durum === 'Cancelled') return 'iptal';
  if (t.kapali) return 'bitti';
  if (t.durum === 'sirada') return 'sirada';
  return ['engelli', 'kapandi', 'bilinmiyor', 'gereksiz'].includes(t.durum) ? 'engel' : 'suruyor';
}

function attentionLabel(rows) {
  if (!rows.length) return 'Engel yok';
  return rows.every(t => t.durum === 'engelli') ? 'Engel var' : 'Kontrol gerekli';
}

let boardRows;
let boardSearchResult = '';
function board() {
  boardSearchResult = '';
  const back = state.fromOverview
    ? `<button type="button" data-ilgi-don>${icon('once')}Genel bakışa dön</button>` : '';
  const heading = `<div class="gx-pano-baslik"><h2 id="gx-pano-ad">Kanban</h2>${back}</div>`;
  if (!visible.length) return heading;
  const cols = {sirada: 'Sırada', suruyor: 'Sürüyor', engel: '', bitti: 'Bitti', iptal: 'İptal edildi'};
  const groups = Object.fromEntries(Object.keys(cols).map(k => [k, []]));
  for (const t of visible) groups[laneFor(t)].push(t);
  cols.engel = attentionLabel(groups.engel);
  boardRows = groups;
  const populated = Object.keys(cols).filter(key => groups[key].length);
  if (state.query.trim()) {
    const total = populated.length > 1 ? `Toplam ${visible.length} görev bulundu. ` : '';
    boardSearchResult = total + populated.map(key =>
      `“${cols[key]}” sütununda ${groups[key].length} görev bulundu.`).join(' ');
  }
  const current = Object.hasOwn(cols, state.lane) ? state.lane : populated[0] || 'sirada';
  const choices = Object.entries(cols).map(([key, label]) =>
    `<button type="button" data-pano="${key}" aria-pressed="${current === key}" aria-controls="gx-sutun-${key}">
      <span>${label}</span><b>${groups[key].length}</b></button>`).join('');
  const hint = populated.length === 1
    ? `“Kanban” başlığının altındaki “${cols[populated[0]]}” sütununu seçin.`
    : '“Kanban” başlığının altından görev olan bir sütun seçin.';
  const empty = `<p>Bu durumda görev yok.<span class="gx-pano-ipucu">
    “Filtreler” düğmesine dokunun. ${hint}</span></p>`;
  const cards = Object.entries(cols).map(([key, label]) => {
    const rows = groups[key];
    const saved = state.laneLimits[key];
    const limit = Math.min(rows.length, Number.isSafeInteger(saved) && saved > firstLaneSize ? saved : firstLaneSize);
    state.laneLimits[key] = limit;
    const list = rows.slice(0, limit).map(t => taskCard(t, true)).join('');
    const more = rows.length > limit ? `<button type="button" data-devam="${key}">Daha fazla göster</button>` : '';
    return `<div class="gx-sutun${current === key ? ' gx-etkin' : ''}" data-grup="${key}" id="gx-sutun-${key}">
      <h3 tabindex="-1">${icon(key)}${label}<span>${rows.length}</span></h3>${list || empty}${more}</div>`;
  }).join('');
  return `${heading}<p id="gx-pano-aciklama" class="gx-aciklama">Her sütun görevlerin şu anki durumunu gösterir.</p>
    <div id="gx-pano-durum" class="gx-pano-sec" role="group" aria-label="Görev durumu">${choices}</div>
    <div class="gx-pano">${cards}</div>`;
}

function overview() {
  const todayRows = last && visible.length && buckets(visible, last);
  const attention = visible.filter(t => laneFor(t) === 'engel');
  const label = attentionLabel(attention);
  const action = visible.length ? `<button type="button" data-ilgi="${attention.length}"
    aria-label="${label}, ${attention.length} görev. Kanban’da aç">
    ${icon('engel')}${label} <b>${attention.length}</b> ${icon('ilerle')}</button>` : '';
  const summary = todayRows ? mainKeys.map(k => metric(todayRows, k)).join('') : '';
  const filtered = state.query || Object.keys(filters).some(k => k !== 'proje' && state.selected[k]?.length);
  el('gx-toplam').hidden = Boolean(filtered || state.selected.proje?.length);
  el('gx-urunler').hidden = Boolean(filtered);
  if (!filtered) loadSection('genel');
  applyProducts('genel');
  const productNames = [...new Set([...(data.urunler || []), ...options.proje])];
  const products = productNames.filter(name => included('proje', name)).map(name => {
    const rows = visible.filter(t => t.proje === name);
    if (!rows.length) return '';
    const remaining = last ? `${buckets(rows, last).kalan.length} açık` : 'Açık görev sayısı bilinmiyor';
    return `<button type="button" data-urun-listesi="${esc(name)}"><strong>${esc(name)}</strong>
      <span>${rows.length} görev</span><b>${remaining}</b>${icon('sonra')}</button>`;
  }).join('');
  el('gx-dagilim').innerHTML = `
    <section class="gx-gunluk-ozeti" aria-labelledby="gx-gunluk-baslik">
      <div class="gx-genel-baslik">
        <h2 id="gx-gunluk-baslik">${!data.eski && last === today ? 'Bugün Plane’de' : 'Son Plane kaydı'}</h2>
        ${action}
      </div>
      ${summary ? `<div class="gx-ozet">${summary}</div>` : ''}
    </section>
    ${products ? `<section class="gx-urun-ozeti" aria-labelledby="gx-urun-baslik">
      <h2 id="gx-urun-baslik">Ürünlere göre görevler</h2>
      <div class="gx-urun-listesi">${products}</div>
    </section>` : ''}
    ${filtered ? '<p class="gx-aciklama">Tüm ürün ayrıntılarını görmek için görev filtrelerini temizleyin.</p>' : ''}`;
}

function taskInfo(t) {
  const fields = [];
  const item = (label, value) => {
    if (value) fields.push(`<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`);
  };
  item('Ürün', t.proje);
  item('Seviye', values(t, 'seviye'));
  item('Kaynak', values(t, 'kaynak'));
  item('Yayın maddesi', t.yayin);
  item('Hesap', values(t, 'hesap'));
  item('Kuyruk', t.kuyruk);
  item('Şu anki durum', values(t, 'durum'));
  const planeLabels = {'Done': 'Bitti', 'Todo': 'Sırada', 'Backlog': 'Sırada', 'In Progress': 'Sürüyor', 'Cancelled': 'İptal edildi', 'Blocked': 'Engelli'};
  item('Plane durumu', planeLabels[t.plane_durum] || t.plane_durum);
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
  const badges = compact ? `<span class="gx-rozet">${esc(t.proje)} ${esc(values(t, 'durum'))}</span>` : '';
  return `<details class="gx-kayit"><summary>
    <span><b>${esc(t.kimlik)}</b> ${esc(t.baslik || 'Görev adı yok')}${badges}</span>${icon('asagi')}</summary>
    ${taskInfo(t)}</details>`;
}
function table(rows) {
  const columns = {kimlik: 'Görev', proje: 'Ürün', durum: 'Şu anki durum', seviye: 'Seviye', hesap: 'Hesap', eklenen: 'Eklendi'};
  const size = 30;
  const sorted = rows.slice().sort((a, b) => {
    const compare = tr.compare(values(a, state.order), values(b, state.order)) || tr.compare(a.kimlik, b.kimlik);
    return state.reverse ? -compare : compare;
  });
  if (state.offset >= rows.length) state.offset = 0;
  const headings = Object.entries(columns).map(([key, heading]) => {
    const sort = state.order === key ? (state.reverse ? 'descending' : 'ascending') : 'none';
    return `<th scope="col" aria-sort="${sort}">
      <button type="button" data-sirala="${key}">${heading}${sort !== 'none' ? icon('asagi') : ''}</button></th>`;
  }).join('');
  const body = sorted.slice(state.offset, state.offset + size).map(t => `<tr>
    <td>${taskCard(t)}</td><td>${esc(t.proje)}</td><td>${esc(values(t, 'durum'))}</td>
    <td>${esc(values(t, 'seviye'))}</td><td>${esc(values(t, 'hesap'))}</td>
    <td>${t.eklenen ? labelDate(t.eklenen) : 'Bilinmiyor'}</td></tr>`).join('');
  const max = Math.min(state.offset + size, rows.length);
  const pager = rows.length <= size ? '' : `<div class="gx-sayfalar">
    <button type="button" data-liste="-${size}" ${state.offset === 0 ? 'disabled' : ''}>Önceki</button>
    <span role="status">${rows.length} görevden ${state.offset + 1}–${max}</span>
    <button type="button" data-liste="${size}" ${max === rows.length ? 'disabled' : ''}>Sonraki</button></div>`;
  return `<p class="gx-aciklama">Ayrıntılar için görev adını seçin. <span class="gx-tablo-ipucu">Diğer sütunları görmek için tabloyu sağa kaydırın.</span></p>${pager}
    <div class="gx-tablo" role="region" aria-label="Görev listesi" tabindex="0">
      <table><thead><tr>${headings}</tr></thead><tbody>${body}</tbody></table></div>`;
}
let boardRows;
function board() {
  const cols = {sirada: 'Sırada', suruyor: 'Sürüyor', engel: 'İlgi bekliyor', bitti: 'Bitti', iptal: 'İptal edildi'};
  const groups = Object.fromEntries(Object.keys(cols).map(k => [k, []]));
  for (const t of visible) {
    let col;
    if (t.durum === 'iptal' || t.plane_durum === 'Cancelled') col = 'iptal';
    else if (t.kapali) col = 'bitti';
    else if (t.durum === 'sirada') col = 'sirada';
    else if (['engelli', 'kapandi', 'bilinmiyor', 'gereksiz'].includes(t.durum)) col = 'engel';
    else col = 'suruyor';
    groups[col].push(t);
  }
  boardRows = groups;
  const cards = Object.entries(cols).map(([key, label]) => {
    const rows = groups[key];
    const list = rows.slice(0, 10).map(t => taskCard(t, true)).join('');
    const more = rows.length > 10 ? `<button type="button" data-devam="${key}">Daha fazla göster</button>` : '';
    return `<div class="gx-sutun" data-grup="${key}">
      <h3>${label}<span>${rows.length}</span></h3>${list || '<p>Görev yok.</p>'}${more}</div>`;
  }).join('');
  return `<h2>Kanban</h2><p class="gx-aciklama">Görevler bugünkü durumlarına göre sıralanır. Görev adını seçerek ayrıntıları açabilirsiniz.</p>
    <div class="gx-pano">${cards}</div>`;
}

function overview() {
  const todayRows = last && buckets(visible, last);
  const summary = todayRows ? mainKeys.map(k => metric(todayRows, k)).join('') : '';
  const filtered = state.query || Object.keys(filters).some(k => k !== 'proje' && state.selected[k]?.length);
  el('gx-toplam').hidden = Boolean(filtered || state.selected.proje?.length);
  el('gx-urunler').hidden = Boolean(filtered);
  for (const section of el('gx-urunler').querySelectorAll('section.proje')) {
    section.hidden = !included('proje', section.querySelector('h2').id.slice(6));
  }
  const products = options.proje.filter(name => included('proje', name)).map(name => {
    const rows = visible.filter(t => t.proje === name);
    if (!rows.length) return '';
    const remaining = last ? buckets(rows, last).kalan.length : 'Bilinmiyor';
    return `<button type="button" data-urun-listesi="${esc(name)}"><strong>${esc(name)}</strong>
      <span>${rows.length} görev</span><span>${remaining} açık</span>${icon('sonra')}</button>`;
  }).join('');
  el('gx-dagilim').innerHTML = `<h2>${!data.eski && last === today ? 'Bugün Plane’de' : 'Son Plane kaydı'}</h2><div class="gx-ozet">${summary}</div>
    <div class="gx-urun-listesi">${products}</div>
    ${filtered ? '<p class="gx-aciklama">Tüm ürün ayrıntılarını görmek için görev filtrelerini temizleyin.</p>' : ''}`;
}

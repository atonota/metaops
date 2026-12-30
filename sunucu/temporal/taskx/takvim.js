// A civil date is a calendar key. Never use the browser's local timezone.
const asDate = key => new Date(key + 'T00:00:00Z');
const asKey = date => date.toISOString().slice(0, 10);
const weekday = key => (asDate(key).getUTCDay() + 6) % 7;
function addDays(key, n) {
  const d = asDate(key);
  d.setUTCDate(d.getUTCDate() + n);
  return asKey(d);
}
function labelDate(key, form = 'full') {
  const d = asDate(key);
  const month = d.toLocaleDateString('tr', {month: 'long', timeZone: 'UTC'});
  if (form === 'month') return `${month} ${d.getUTCFullYear()}`;
  const short = `${d.getUTCDate()} ${month}`;
  return form === 'short' ? short : `${short} ${d.getUTCFullYear()} ${dayNames[weekday(key)]}`;
}
function firstOfMonth(key, n = 0) {
  const d = asDate(key);
  d.setUTCDate(1);
  d.setUTCMonth(d.getUTCMonth() + n);
  return asKey(d);
}
function period(key = state.day) {
  if (state.mode === 'ay') return [firstOfMonth(key), addDays(firstOfMonth(key, 1), -1)];
  if (state.mode === 'hafta') {
    const monday = addDays(key, -weekday(key));
    return [monday, addDays(monday, 6)];
  }
  return [key, key];
}
function buckets(rows, start, end = start) {
  const groups = Object.fromEntries(keys.map(k => [k, []]));
  const inRange = date => date && start <= date && date <= end;
  for (const t of rows) {
    if (inRange(t.eklenen)) groups.eklenen.push(t);
    if (t.araliklar.some(([a, b]) => a <= end && (!b || end < b))) groups.kalan.push(t);
    for (const k of ['biten', 'acilan', 'iptal']) {
      if (t[k]?.some(inRange)) groups[k].push(t);
    }
  }
  return groups;
}
function metric(groups, k, label = metrics[k], tag = 'span', day = '') {
  const count = groups[k].length;
  const sign = !count ? '' : k === 'eklenen' ? '+' : k === 'biten' ? '−' : '';
  const button = day ? ` type="button" data-git="${day}" aria-label="${labelDate(day)}, ${label} ${count}. Görevleri aç"`
    : tag === 'button' ? ` type="button" aria-pressed="${state.group === k}"` : '';
  return `<${tag} data-olcu="${k}" data-sayi="${count}"${button}><span>${label}</span><b>${sign}${count}</b></${tag}>`;
}

function calendarHeader(start, end) {
  const heading = state.mode === 'ay' ? labelDate(start, 'month') :
    state.mode === 'gun' ? labelDate(start) : `${labelDate(start, 'short')} – ${labelDate(end, 'short')} ${end.slice(0, 4)}`;
  const mode = modes[state.mode].toLocaleLowerCase('tr');
  const switches = Object.entries(modes).map(([key, label]) =>
    `<button type="button" data-mod="${key}" aria-pressed="${key === state.mode}">${label}</button>`).join('');
  const back = state.mode === 'gun'
    ? `<button type="button" id="gx-don">${icon('once')}${state.from === 'hafta' ? 'Haftaya dön' : 'Aya dön'}</button>` : '';
  return `${back}<div class="gx-tarih">
    <h2 id="gx-donem" tabindex="-1" aria-live="polite">${heading}</h2>
    <div class="gx-tarih-sec">
      <button type="button" data-adim="-1" aria-label="Önceki ${mode}">${icon('once')}</button>
      <button type="button" data-adim="0">Bugün</button>
      <button type="button" data-adim="1" aria-label="Sonraki ${mode}" ${end >= today ? 'disabled' : ''}>${icon('sonra')}</button>
    </div>
    <div role="group" class="gx-mod" aria-label="Takvim görünümü">${switches}</div>
  </div>`;
}

function emptyDaysLabel(count, expanded) {
  return `İlk ${count} boş günü ${expanded ? 'gizle' : 'göster'}`;
}

function monthWeek(start, end, revealDay) {
  const month = state.mode === 'ay';
  const finalDay = end < last ? end : last;
  const groups = start <= finalDay ? buckets(visible, start, finalDay) : null;
  const dayCells = [];
  let firstActive = '';
  let emptyDays = 0;
  if (month) {
    for (let i = 0; i < weekday(start); i++) dayCells.push('<div class="gx-bos"></div>');
  }
  for (let key = start; key <= end; key = addDays(key, 1)) {
    const n = asDate(key).getUTCDate();
    const name = dayNames[weekday(key)];
    const current = key === today;
    const dateName = current ? `${n} Bugün, ${labelDate(key)}` : labelDate(key);
    const title = `<span class="gx-gun-no" data-kisa="${current ? '' : ['Pzt','Sal','Çar','Per','Cum','Cmt','Paz'][weekday(key)]}"><b>${n}</b><span>${name}</span>${current ? '<em>Bugün</em>' : ''}</span>`;
    if (key > today || !last || key > last) {
      const future = key > today;
      dayCells.push(`<div class="gx-ileri" data-tarih="${key}" aria-label="${labelDate(key)}">
        ${title}<span class="${future ? 'gx-gelecek' : 'gx-veri-yok'}">${future ? 'Henüz gelmedi' : 'Veri yok'}</span></div>`);
      continue;
    }
    const stats = buckets(visible, key);
    const quiet = month && keys.every(k => !stats[k].length);
    if (!quiet && !firstActive) firstActive = key;
    const leading = quiet && !firstActive;
    if (leading) emptyDays++;
    const desc = quiet ? 'Görev yok' : (month ? mainKeys : keys)
      .map(k => `${metrics[k]} ${stats[k].length}`).join(', ');
    const figures = mainKeys.map(k => metric(stats, k, metrics[k], 'button', key)).join('');
    const preview = month ? '' : `<span class="gx-ek-bilgi">Yeniden açılan ${stats.acilan.length}</span>
      <span class="gx-ek-bilgi">İptal edilen ${stats.iptal.length}</span>`;
    dayCells.push(`<div role="group" data-gun="${key}" class="${quiet ? 'gx-sessiz' : ''}"${leading ? ' data-baslangic' : ''}
        aria-label="${dateName}, ${desc}" ${current ? 'aria-current="date"' : ''}>
      <button type="button" class="gx-gun-ac" data-git="${key}" aria-label="${dateName}, ${desc}. Günü aç">${title}</button>
      ${quiet ? '<span class="gx-sifir">Görev yok</span>' : ''}${figures}${preview}</div>`);
  }
  while (dayCells.length % 7 !== 0) dayCells.push('<div class="gx-bos"></div>');
  const jump = month && firstActive && firstActive > start
    ? `<button type="button" data-ilk="${firstActive}">${icon('asagi')}Görev olan ilk güne git</button>` : '';
  // Özet yalnız ilk dolu günden önceki boş, kaydı bilinen günleri kapsar.
  const compact = month && firstActive && emptyDays >= 3;
  if (compact && revealDay && revealDay < firstActive) state.openMonth = start;
  const expanded = state.openMonth === start;
  const toggle = compact ? `<button type="button" data-bos-gunler="${start}"
    aria-controls="gx-gunler" aria-expanded="${expanded}" data-adet="${emptyDays}">
    <span>${emptyDaysLabel(emptyDays, expanded)}</span>${icon('asagi')}</button>` : '';
  const days = dayNames.map(name => `<span>${name}</span>`).join('');
  const title = month ? 'Ay toplamı' : 'Hafta toplamı';
  const remaining = data.eski && finalDay === last ? 'Son kayıtta kalan'
    : finalDay === today ? 'Şu an kalan'
    : finalDay === end ? 'Dönem sonunda kalan' : 'Son kayıtta kalan';
  const summary = groups ? `<div class="gx-donem-toplam" role="group" aria-label="${title}">
    <strong>${title}</strong><div class="gx-gunluk">
      ${metric(groups, 'eklenen')}
      ${metric(groups, 'biten')}
      ${metric(groups, 'kalan', remaining)}
    </div></div>` : '';
  const focusDay = finalDay === last && groups ? buckets(visible, finalDay) : null;
  const shortcut = focusDay ? `<div role="group" id="gx-bugun" aria-label="${labelDate(finalDay)}">
    <button type="button" class="gx-gun-ac" data-git="${finalDay}">
      <span>${!data.eski && last === today ? 'Bugün' : 'Son kayıt'}</span>
      <span>${labelDate(last, 'short')}</span>
    </button>
    <div class="gx-gunluk">${mainKeys.map(k => metric(focusDay, k, metrics[k], 'button', finalDay)).join('')}</div>
    </div>` : '';
  return `${summary ? `<div class="gx-kiyas">${summary}${shortcut}</div>` : ''}
    <div class="gx-gun-baslik"><h3>Günler</h3>${toggle}${jump}</div>
    <div class="gx-takvim ${month ? 'gx-ay' : 'gx-hafta'}">
      <div class="gx-gun-adlari" aria-hidden="true">${days}</div>
      <div id="gx-gunler" class="gx-gunler${compact && !expanded ? ' gx-kisa' : ''}">${dayCells.join('')}</div>
    </div>
    ${groups ? productBreakdown(start, finalDay) : ''}
    <details class="gx-yardim"><summary>Görevler nasıl sayılır? ${icon('asagi')}</summary>
      <p>Kalan sayısı önceki günlerden gelen açık görevleri de içerir.</p>
      <p>TaskX her gün için Türkiye saatini kullanır. ${observed ? 'Son görev kaydı ' + esc(observed) + '.' : ''}</p>
      <p>Her grupta aynı Plane görevi bir kez sayılır. Dönem toplamı günlük sayıların toplamından farklı olabilir.</p>
      <p>Kalan sayısı yalnız o anda açık görevleri içerir. TaskX iptalleri bitenlere eklemez.</p>
      <p>Filtreler görevlerin bugünkü bilgilerine göre çalışır. Takvimdeki bitiş tarihini Plane belirler.</p>
    </details>`;
}
function productBreakdown(start, end) {
  const parts = options.proje.map(name => {
    const rows = visible.filter(t => t.proje === name);
    if (!rows.length) return '';
    const totals = buckets(rows, start, end);
    return `<div class="gx-alt-toplam"><strong>${esc(name)}</strong>${mainKeys.map(k => metric(totals, k)).join('')}</div>`;
  }).join('');
  const period = {ay: 'Ay', hafta: 'Hafta', gun: 'Gün'}[state.mode];
  return `<h3>Ürünlere göre ${period.toLocaleLowerCase('tr')} toplamları</h3>${parts}`;
}
function dayView() {
  if (!last || state.day > last) return '<p class="gx-uyari">Bu gün için veri yok.</p>';
  const groups = buckets(visible, state.day);
  const rows = groups[state.group];
  const totals = keys.map(k => metric(groups, k, metrics[k], 'button')).join('');
  const previous = buckets(visible, addDays(state.day, -1)).kalan.length;
  const current = groups.kalan.length;
  const change = current - previous;
  const difference = change === 0 ? 'Açık görev sayısı değişmedi.'
    : `Açık görev sayısı ${Math.abs(change)} ${change > 0 ? 'arttı' : 'azaldı'}.`;
  const stale = data.eski && state.day === last;
  const label = stale ? `Son kayıtta ${current} açık görev vardı. Kalan sayısı son kayda kadardır.`
    : state.day === today ? `Şu an ${current} açık görev var. Kalan sayısı son okumaya kadardır.`
    : `Gün sonunda ${current} açık görev vardı.`;
  return `<div class="gx-ozet" role="group" aria-label="Günün hareketleri">${totals}</div>
    <h3>${metrics[state.group]} görevler (${rows.length})</h3>
    ${rows.length ? table(rows) : '<p class="gx-uyari">Bu grupta görev yok. Başka bir grup seçebilirsiniz.</p>'}
    <p class="gx-aciklama">Önceki günün sonunda ${previous} açık görev vardı. ${label} <strong>${difference}</strong></p>
    <details class="gx-yardim"><summary>Görevler nasıl sayılır? ${icon('asagi')}</summary>
      <p>Bir görev aynı gün birkaç kez açılıp kapanabilir. Her grupta bir kez sayılır. Yalnız açık görevler kalana girer.</p></details>
    ${productBreakdown(state.day, state.day)}`;
}

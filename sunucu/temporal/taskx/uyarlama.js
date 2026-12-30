// Narrow layouts work without downloading or parsing the wide layout.
const wideQuery = window.matchMedia('(min-width: 64rem) and (min-height: 34rem)');
let wideStyle;
function syncLayout() {
  if (!wideQuery.matches || wideStyle || !data.genis) return;
  const link = document.createElement('link');
  link.rel = 'stylesheet';
  link.href = data.genis;
  link.media = wideQuery.media;
  link.onerror = () => {
    link.remove();
    wideStyle = null;
  };
  wideStyle = link;
  document.head.append(link);
}
wideQuery.addEventListener('change', syncLayout);
window.addEventListener('online', syncLayout);
syncLayout();

// İlk açılışta indir. Geç gelen yanıt için daima güncel filtreleri kullan.
let pivotView;
let pivotAttempt = 0;
function renderPivotPanel(panel) {
  if (pivotView) {
    const total = pivotView.renderPivot({panel, visible, filters, values, state, update, save, changeUI, tr, esc, icon, taskCard});
    const count = el('gx-adet');
    count.textContent = `${total} görev`;
    count.hidden = false;
  } else if (panel.getAttribute('aria-busy') !== 'true' && !el('gx-pivot-retry')) {
    loadPivot(panel);
  }
}

async function loadPivot(panel) {
  panel.setAttribute('aria-busy', 'true');
  panel.innerHTML = '<h2>Pivot</h2><p role="status">Tablo yükleniyor.</p>';
  const link = document.createElement('link');
  link.rel = 'stylesheet';
  // Başarısız modül isteği tarayıcının önbelleğinde kalabilir.
  const suffix = pivotAttempt ? '?retry=' + pivotAttempt : '';
  link.href = data.pivotCss + suffix;
  let timer;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(reject, 15000);
  });
  const style = new Promise((resolve, reject) => {
    link.onload = resolve;
    link.onerror = reject;
    document.head.append(link);
  });
  try {
    const files = Promise.all([import(data.pivotJs + suffix), style]);
    const [view] = await Promise.race([files, timeout]);
    pivotView = view;
  } catch {
    link.remove();
    pivotAttempt++;
    const reload = pivotAttempt >= 2;
    panel.innerHTML = `<h2>Pivot</h2><p class="gx-uyari" role="alert">Tablo yüklenemedi.
      <button type="button" id="gx-pivot-retry">${reload ? 'Sayfayı yenile' : 'Tekrar dene'}</button></p>`;
    el('gx-pivot-retry').onclick = () => {
      if (reload) {
        save();
        location.reload();
        return;
      }
      el('sekme-pivot').focus({preventScroll: true});
      loadPivot(panel);
    };
  } finally {
    clearTimeout(timer);
    panel.setAttribute('aria-busy', 'false');
  }
  if (pivotView && state.page === 'pivot') {
    renderPivotPanel(panel);
    restoreTask(panel);
    save();
  }
}

// Section URLs point to the same snapshot as the calendar. An expired page
// must be refreshed before displaying a newer snapshot alongside old totals.
const sectionTargets = {genel: ['gx-toplam', 'gx-urunler'], kuyruk: ['gx-kuyruk']};
function applyProducts(name) {
  const blocks = name === 'genel' ? '#gx-urunler section.proje' : '#gx-kuyruk [data-urun]';
  for (const block of document.querySelectorAll(blocks)) {
    const product = block.dataset.urun || block.querySelector('h2').id.slice('proje-'.length);
    block.hidden = !included('proje', product);
  }
}
// Aynı seviyeyi farklı ürünlerde ayrı tut. Adresi yalnız bu sayfadaki alanlarla eşleştir.
function syncDetails(panel, fromAddress) {
  if (state.page !== 'genel' && state.page !== 'takvim') return;
  if (state.page === 'genel' && !panel.dataset.yuklendi && !el('gx-urunler').hidden) return;
  const requested = new Set(state.ui.details?.split(','));
  const names = new Map();
  const open = [];
  for (const group of panel.querySelectorAll('details')) {
    let name = group.dataset.detail;
    if (group.matches('.gx-yardim, .gx-kod-notlari')) name = 'counts';
    if (group.matches('.hiz-gecmisi')) name = 'hours';
    if (group.matches('.gx-urun-detay')) name = 'product-' + group.closest('.proje').dataset.urun;
    if (group.matches('.onceki')) name = 'previous';
    if (!name) continue;
    const parent = group.parentElement.closest('details');
    if (names.has(parent)) name = names.get(parent) + '-' + name;
    names.set(group, name);
    const shown = !group.closest('[hidden]') && (!parent || parent.open);
    const expanded = shown && (fromAddress ? requested.has(name) : group.open);
    if (group.open !== expanded) group.open = expanded;
    if (expanded) open.push(name);
  }
  const details = open.join(',');
  if (fromAddress) {
    if (details) state.ui.details = details;
    else delete state.ui.details;
  } else {
    changeUI({details});
  }
}

function watchHourScroll(panel) {
  const hint = panel.querySelector('.gx-saat-yon');
  if (!hint) return;
  const list = panel.querySelector('.hiz-gunler');
  function sync() {
    const end = list.scrollHeight - list.clientHeight;
    hint.hidden = !list.clientHeight || end <= 1;
    hint.toggleAttribute('data-ust', list.scrollTop > 1);
    hint.toggleAttribute('data-alt', end - list.scrollTop > 1);
  }
  list.addEventListener('scroll', sync, {passive: true});
  const observer = new ResizeObserver(sync);
  observer.observe(list);
  for (const day of list.children) observer.observe(day);
}

async function loadSection(name) {
  if (!Object.hasOwn(sectionTargets, name)) return;
  const panel = el('gx-' + name);
  if (panel.dataset.yuklendi || panel.getAttribute('aria-busy') === 'true') return;
  if (panel.querySelector('[data-yeniden]')) return;
  panel.setAttribute('aria-busy', 'true');
  const status = document.createElement('p');
  status.className = 'gx-uyari';
  status.setAttribute('role', 'status');
  status.textContent = 'Ayrıntılar yükleniyor.';
  (name === 'genel' ? el('gx-urunler') : panel).prepend(status);
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15000);
  let expired = false;
  try {
    const response = await fetch(data.bolumler[name], {
      signal: controller.signal, mode: 'same-origin', cache: 'no-store', redirect: 'error',
    });
    expired = response.status === 404;
    if (!response.ok) throw Error();
    const content = await response.json();
    const targets = sectionTargets[name];
    if (!targets.every(id => typeof content[id] === 'string')) throw Error();
    for (const id of targets) el(id).innerHTML = content[id];
    panel.dataset.yuklendi = 'true';
    status.remove();
  } catch {
    const action = document.createElement('button');
    action.type = 'button';
    action.dataset.yeniden = name;
    action.textContent = expired ? 'Sayfayı yenile' : 'Tekrar dene';
    action.onclick = () => {
      if (expired) return location.reload();
      status.remove();
      el('sekme-' + name).focus({preventScroll: true});
      loadSection(name);
    };
    status.textContent = expired ? 'Bu kayıt artık sunucuda yok. ' : 'Ayrıntılar yüklenemedi. ';
    status.append(action);
  } finally {
    clearTimeout(timeout);
    panel.setAttribute('aria-busy', 'false');
  }
  if (panel.dataset.yuklendi) {
    applyProducts(name);
    if (name === 'genel') watchHourScroll(panel);
    if (state.page === name) {
      syncDetails(panel, true);
      save();
    }
  }
}

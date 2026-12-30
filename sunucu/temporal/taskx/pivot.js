// Boş anahtar o eksenin toplamını gösterir. Filtreler boş alanlara ad verir.
export function pivotData(tasks, row, col, values, compare) {
  const cells = new Map([['', new Map([['', []]])]]);
  const seen = new Set();
  const add = (r, c, task) => {
    if (!cells.has(r)) cells.set(r, new Map());
    const line = cells.get(r);
    if (!line.has(c)) line.set(c, []);
    line.get(c).push(task);
  };
  for (const task of tasks) {
    const key = JSON.stringify([task.proje, task.kimlik]);
    if (seen.has(key)) continue;
    seen.add(key);
    const r = String(values(task, row));
    const c = String(values(task, col));
    add(r, c, task);
    add(r, '', task);
    add('', c, task);
    add('', '', task);
  }
  const labels = map => [...map.keys()].filter(Boolean).sort(compare);
  return {rows: labels(cells), cols: labels(cells.get('')), cells, total: seen.size};
}

function preparePanel(panel, filters, icon) {
  const closeOthers = event => {
    for (const group of panel.querySelectorAll('details[open]')) {
      if (!group.contains(event.target)) group.open = false;
    }
  };
  document.addEventListener('click', closeOthers, true);
  document.addEventListener('focusin', closeOthers);
  const axis = (name, label) => `<details>
    <summary id="gx-pivot-${name}" aria-keyshortcuts="ArrowDown"><span>${label}<b></b></span>${icon('asagi')}</summary>
    <div class="gx-secimler" role="radiogroup" aria-label="${label}">
      ${Object.entries(filters).map(([key, title]) => `<label>
        <input type="radio" name="pivot-${name}" value="${key}"><span>${title}</span>
      </label>`).join('')}
    </div>
  </details>`;
  panel.innerHTML = `<div class="gx-pano-baslik"><h2>Pivot</h2>
    <div class="gx-pivot-axes">
      ${axis('row', 'Satır')}
      <button id="gx-pivot-swap" type="button" title="Satır ve sütunu değiştir" aria-label="Satır ve sütunu değiştir">
        <svg aria-hidden="true" class="gx-ikon" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
          <path d="M3 8h17l-4-4M21 16H4l4 4"/>
        </svg>
      </button>
      ${axis('col', 'Sütun')}
    </div></div>
    <p class="gx-pivot-tip" id="gx-pivot-tip">Görevleri görmek için bir sayı seçin.
      <span hidden>Diğer sütunlar için tabloyu yana kaydırın.</span></p>
    <div id="gx-pivot-scroll" tabindex="0" role="region" aria-label="Görev sayıları" aria-describedby="gx-pivot-tip">
      <table id="gx-pivot-table"></table>
    </div>
    <section id="gx-pivot-detail" aria-labelledby="gx-pivot-heading" hidden></section>`;

  panel.querySelector('.gx-pivot-axes').addEventListener('keydown', event => {
    const group = event.target.closest('details');
    if (!group) return;
    if (event.key === 'ArrowDown' && event.target.matches('summary')) {
      event.preventDefault();
      closeOthers(event);
      group.open = true;
      group.querySelector('input:checked').focus();
    } else if (group.open && (event.key === 'Escape' || (event.key === 'Enter' && event.target.matches('input')))) {
      event.preventDefault();
      closeAxis(group);
    }
  });

  // Çok uzun başlık, sayıları örtmeden sığarsa kaydırma sırasında sabit kalsın.
  const scroll = panel.querySelector('#gx-pivot-scroll');
  const table = scroll.querySelector('table');
  scroll.addEventListener('keydown', event => {
    if (event.target !== scroll || event.defaultPrevented || event.altKey || event.ctrlKey ||
        event.metaKey || event.shiftKey || scroll.scrollWidth <= scroll.clientWidth) return;
    if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return;
    event.preventDefault();
    const step = Math.ceil(scroll.clientWidth / 3);
    scroll.scrollLeft += event.key === 'ArrowRight' ? step : -step;
  });
  const observer = new ResizeObserver(() => {
    const first = table.tHead?.querySelector('th');
    if (!first || !scroll.clientWidth) return;
    panel.querySelector('#gx-pivot-tip span').hidden = scroll.scrollWidth <= scroll.clientWidth;
    const stick = first.offsetWidth <= scroll.clientWidth / 2;
    scroll.toggleAttribute('data-sticky', stick);
    scroll.style.setProperty('--gx-pivot-left', stick ? first.offsetWidth + 'px' : '0px');
    scroll.style.setProperty('--gx-pivot-top', table.tHead.offsetHeight + 'px');
  });
  observer.observe(table);
  observer.observe(scroll);
}

function renderTable(table, matrix, rowLabel, colLabel, esc) {
  const {rows, cols, cells} = matrix;
  const label = (r, c) => [r, c].filter(Boolean).join(', ') || 'Genel toplam';
  function cell(r, c) {
    const n = cells.get(r).get(c)?.length || 0;
    if (!n) return '<td>0</td>';
    return `<td><button type="button" data-pivot-row="${esc(r)}" data-pivot-col="${esc(c)}"
      aria-controls="gx-pivot-detail" aria-expanded="false"
      aria-label="${esc(label(r, c))}, ${n} görev">${n}</button></td>`;
  }
  function line(r) {
    return `<tr><th scope="row">${esc(r || 'Toplam')}</th>${cols.map(c => cell(r, c)).join('')}${cell(r, '')}</tr>`;
  }
  table.setAttribute('aria-label', `Satırda ${rowLabel}, sütunda ${colLabel}. Görev sayıları.`);
  table.innerHTML = `<thead><tr><th scope="col">${rowLabel}</th>
    ${cols.map(c => `<th scope="col">${esc(c)}</th>`).join('')}<th scope="col">Toplam</th></tr></thead>
    <tbody>${rows.map(line).join('')}</tbody><tfoot>${line('')}</tfoot>`;
}

function showDetail(context, matrix, origin, moveFocus) {
  const {panel, state, taskCard, esc, icon, save} = context;
  const detail = panel.querySelector('#gx-pivot-detail');
  const selected = state.pivotCell;
  const tasks = selected && matrix.cells.get(selected.row)?.get(selected.col);
  const previous = panel.querySelector('[data-pivot-row][aria-expanded=true]');
  previous?.setAttribute('aria-expanded', 'false');
  detail.hidden = !tasks?.length;
  if (detail.hidden) {
    state.pivotCell = null;
    detail.replaceChildren();
    if (moveFocus) previous?.focus();
    return;
  }

  if (!origin) {
    origin = [...panel.querySelectorAll('[data-pivot-row]')].find(button =>
      button.dataset.pivotRow === selected.row && button.dataset.pivotCol === selected.col);
  }
  origin.setAttribute('aria-expanded', 'true');
  const title = [selected.row, selected.col].filter(Boolean).join(', ') || 'Genel toplam';
  detail.innerHTML = `<div class="gx-pano-baslik">
    <h3 id="gx-pivot-heading" tabindex="-1">${esc(title)} <span>${tasks.length} görev</span></h3>
    <button id="gx-pivot-back" type="button">${icon('once')}Tabloya dön</button></div>
    <div class="gx-pivot-tasks"></div>
    <button id="gx-pivot-more" type="button">Daha fazla görev göster</button>`;
  const list = detail.querySelector('.gx-pivot-tasks');
  const more = detail.querySelector('#gx-pivot-more');
  const batch = 30;
  function append(limit) {
    const start = list.childElementCount;
    const cards = tasks.slice(start, limit).map(task => taskCard(task, true));
    list.insertAdjacentHTML('beforeend', cards.join(''));
    more.hidden = limit >= tasks.length;
    if (start) list.children[start].focus();
  }
  append(selected.limit || batch);
  more.onclick = () => {
    selected.limit = list.childElementCount + batch;
    append(selected.limit);
    save();
  };
  if (moveFocus) {
    const heading = detail.querySelector('h3');
    heading.focus({preventScroll: true});
    heading.scrollIntoView({block: 'start'});
  }
}

function closeAxis(group) {
  group.open = false;
  group.querySelector('summary').focus();
}

export function renderPivot(context) {
  const {panel, visible, filters, values, state, update, save, tr, esc, icon} = context;
  if (!panel.querySelector('#gx-pivot-table')) preparePanel(panel, filters, icon);
  const row = state.pivotRow;
  const col = state.pivotCol;
  const matrix = pivotData(visible, row, col, values, tr.compare);
  const controls = panel.querySelector('.gx-pivot-axes');
  for (const [name, key] of [['row', row], ['col', col]]) {
    controls.querySelector(`#gx-pivot-${name} b`).textContent = filters[key];
    controls.querySelector(`[name="pivot-${name}"][value="${key}"]`).checked = true;
  }
  const scroll = panel.querySelector('#gx-pivot-scroll');
  scroll.hidden = !matrix.total;
  panel.querySelector('#gx-pivot-tip').hidden = !matrix.total;
  const table = scroll.querySelector('table');
  if (matrix.total) renderTable(table, matrix, filters[row], filters[col], esc);
  else table.replaceChildren();
  showDetail(context, matrix, null, false);

  const swap = () => update({pivotRow: col, pivotCol: row, pivotCell: null}, null, false);
  controls.onchange = event => {
    const {name, value} = event.target;
    if (value === row || value === col) return swap();
    const field = name === 'pivot-row' ? 'pivotRow' : 'pivotCol';
    update({[field]: value, pivotCell: null}, null, false);
  };
  // Etikete dokununca tarayıcı, bağlı girişe de bir tıklama gönderir.
  // Ok tuşlarıyla gezerken seçenekler açık kalır.
  let clickedLabel;
  controls.onclick = event => {
    if (event.target.closest('#gx-pivot-swap')) return swap();
    if (event.detail) clickedLabel = event.target.closest('label');
    if (clickedLabel?.control === event.target) {
      closeAxis(clickedLabel.closest('details'));
      clickedLabel = null;
    }
  };
  panel.onclick = event => {
    const origin = event.target.closest('[data-pivot-row]');
    if (!origin && !event.target.closest('#gx-pivot-back')) return;
    const opening = origin && origin.getAttribute('aria-expanded') === 'false';
    state.pivotCell = opening ? {row: origin.dataset.pivotRow, col: origin.dataset.pivotCol} : null;
    showDetail(context, matrix, origin, true);
    save();
  };
  return matrix.total;
}

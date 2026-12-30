// Use an existing Playwright BrowserContext. No credentials or fixture data in the repository.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

// sRGB luminance of opaque surfaces and foregrounds reported by the browser.
function contrast(a, b) {
  function luminance(rgb) {
    assert.match(rgb, /^rgb\(/);
    const [r,g,b] = rgb.match(/[\d.]+/g).map(Number).map(n => n / 255)
      .map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
    return .2126 * r + .7152 * g + .0722 * b;
  }
  const x = luminance(a), y = luminance(b);
  return (Math.max(x, y) + .05) / (Math.min(x, y) + .05);
}

export async function checkColumns(page) {
  const lanes = await page.locator('#gx-kanban [data-grup]:visible').evaluateAll(columns =>
    columns.map(column => {
      const title = column.querySelector('h3');
      const badge = title.querySelector('span:last-child');
      const card = column.querySelector('.gx-kayit');
      const box = title.getBoundingClientRect();
      return {
        title: title.textContent.trim(), top: box.top, size: parseFloat(getComputedStyle(title).fontSize),
        badge: getComputedStyle(badge).backgroundColor, ink: getComputedStyle(badge).color,
        surface: getComputedStyle(column).backgroundColor, heading: getComputedStyle(title).color,
        above: !card || card.getBoundingClientRect().top >= box.bottom,
        first: card ? Math.round(card.getBoundingClientRect().top) : null,
      };
    }));
  assert.ok(lanes.length > 0 && lanes.every(l => l.above));
  assert.equal(new Set(lanes.map(l => Math.round(l.top))).size, 1);
  assert.ok(new Set(lanes.map(l => l.first).filter(x => x !== null)).size <= 1);
  for (const lane of lanes) {
    assert.ok(lane.size >= 17 && lane.surface.startsWith('rgb(') && lane.badge.startsWith('rgb('), JSON.stringify(lane));
    assert.ok(contrast(lane.ink,lane.badge) >= 4.5, lane.title);
    assert.ok(contrast(lane.heading,lane.surface) >= 4.5, lane.title);
  }
}

export async function checkDividers(page) {
  const filters = await page.locator('#gx-filtreler details:visible summary').evaluateAll(items =>
    items.map(button => {
      const lines = ['::before', '::after'].flatMap(side => {
        const style = getComputedStyle(button, side);
        if (style.display === 'none' || ['none', 'normal'].includes(style.content)) return [];
        return [{
          left: parseFloat(style.left), right: parseFloat(style.right),
          height: parseFloat(style.height), width: parseFloat(style.width),
          alpha: Number(style.opacity), interactive: style.pointerEvents,
        }];
      });
      return {top: Math.round(button.getBoundingClientRect().top), open: button.parentElement.open, lines};
    }));
  assert.ok(filters.length);
  // Ortak çizgi, bitişik iki düğmeden yalnız birinin içinde durur.
  for (const [index, item] of filters.entries()) {
    const prev = filters[index - 1], next = filters[index + 1];
    const left = item.lines.filter(l => l.left === 0).length;
    const right = item.lines.filter(l => l.right === 0).length;
    const hasPrev = prev?.top === item.top, hasNext = next?.top === item.top;
    assert.equal(left + right, item.lines.length);
    assert.equal(left + (hasPrev ? prev.lines.filter(l => l.right === 0).length : 0), Number(hasPrev));
    if (!hasNext) assert.equal(right, 0);
    if (item.open) {
      assert.equal(left, Number(hasPrev));
      assert.equal(right, Number(hasNext));
    }
    for (const line of item.lines) {
      assert.equal(Math.min(line.left, line.right), 0);
      assert.ok(line.height > 0);
      assert.equal(line.width, 1);
      assert.equal(line.alpha, .33);
      assert.equal(line.interactive, 'none');
    }
  }
}

export async function vurgu(page, url, save = async () => {}) {
  const loc = s => page.locator(s);
  const rows = [];
  for (const width of [320, 1366]) {
    await page.setViewportSize({width, height: 880});
    await page.goto(url);
    await page.evaluate(() => document.fonts.ready);
    if (width === 1366) {
      const path = await loc('#gx-veri').evaluate(e => JSON.parse(e.textContent).genis);
      await page.waitForFunction(href => [...document.styleSheets].some(s => s.href?.endsWith(href)), path);
    }
    await loc('#sekme-kanban').click();
    assert.equal(await loc('#gx-kanban [data-grup]:visible').count(), width === 320 ? 1 : 5);
    await checkColumns(page);
    if (width === 320) await loc('#gx-ac').click();
    const filters = loc('#gx-filtreler details:visible');
    assert.equal(await filters.count(), 6);
    await checkDividers(page);
    const borders = await filters.evaluateAll(items => items.filter(item =>
      [item,item.querySelector('summary')].some(e => {
        const s = getComputedStyle(e);
        return ['Top','Right','Bottom','Left'].every(side => parseFloat(s['border'+side+'Width']) > 0);
      })).length);
    await save(width, 'filtreler');
    await loc('[data-filtre=proje] summary').click();
    await save(width, 'acik');
    await loc('[data-filtre=proje] [data-filtre-kapat]').click();
    if (width === 320) await loc('#gx-ac').click();
    for (const [name, selector] of [['kanban','.gx-pano .gx-kayit'],['liste','.gx-tablo tbody tr'],['genel','[data-urun-listesi]']]) {
      if (name !== 'kanban') await loc('#sekme-' + name).click();
      if (name === 'genel') await loc('#gx-genel[data-yuklendi]').waitFor();
      const card = loc(selector + ':visible').first();
      await card.scrollIntoViewIfNeeded();
      const style = () => card.evaluate(async e => {
        e.getBoundingClientRect();
        const items = [e,...e.querySelectorAll('*')].filter(c =>
          c.getClientRects().length && (c.matches('svg') ||
            [...c.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())));
        const read = () => ({bg:getComputedStyle(e).backgroundColor,
          colors:items.map(c => getComputedStyle(c).color),height:e.getBoundingClientRect().height});
        // Yazı ile zemin renk değiştirirken de birbirinden ayırt edilebilmeli.
        const animations = e.getAnimations({subtree:true});
        for (const a of animations) a.currentTime = a.effect.getComputedTiming().endTime / 2;
        const middle = read();
        await Promise.allSettled(animations.map(a => a.finished));
        return {middle, end:read()};
      });
      const sample = async () => {
        const {middle,end} = await style();
        for (const color of middle.colors) {
          assert.ok(contrast(color,middle.bg) >= 4.5, name + ' geçişi ' + color + ' ' + middle.bg);
        }
        return end;
      };
      await page.mouse.move(0,0);
      const idle = await sample();
      await card.hover();
      const hover = await sample();
      await save(width, name);
      await page.mouse.move(0,0);
      const after = await sample();
      assert.deepEqual(after, idle);
      assert.equal(hover.height, idle.height);
      rows.push({width,name,borders,base:idle.bg,hover:hover.bg,change:contrast(idle.bg,hover.bg),
        text:Math.min(...hover.colors.map(color => contrast(color,hover.bg)))});
    }
  }
  for (const r of rows) {
    assert.ok(r.change >= 3 && r.text >= 4.5 && r.borders === 0, JSON.stringify(rows));
  }
  return rows;
}

// Sınama için tarayıcı saatini ilerlet. Okuma açıkken sayfa değişmemeli.
export async function yenileme(page, url) {
  await page.clock.install();
  await page.goto(url);
  const nav = await page.evaluate(() => performance.timeOrigin);
  const bekle = async () => {
    await page.clock.fastForward(60000);
    assert.equal(await page.evaluate(() => performance.timeOrigin), nav);
  };
  const pause = page.locator('#yenileme');
  await pause.click();
  await bekle();
  await pause.click();
  await page.locator('#gorev-ara').click();
  await bekle();
  await page.keyboard.press('Tab');
  await bekle();
  await page.locator('#gx-ac').click();
  await bekle();
  await page.locator('#gx-ac').click();
  await page.locator('#sekme-liste').click();
  await page.locator('#gx-liste .gx-sira-ac').click();
  await bekle();
  await page.locator('#gx-liste .gx-sira-ac').click();
  await page.locator('#sekme-kanban').click();
  const card = page.locator('#gx-kanban .gx-kayit:visible').first();
  await card.click();
  await bekle();
  await page.locator('#gx-ayrinti-kapat').click();
  await page.locator('#gx-ayrinti').waitFor({state: 'hidden'});
  assert.ok(await card.evaluate(e => e === document.activeElement));
  await Promise.all([
    page.waitForEvent('load', {timeout: 10000}),
    page.clock.fastForward(60000),
  ]);
  assert.equal(await page.locator('#sekme-kanban').getAttribute('aria-selected'), 'true');
}

export async function dagitim(page, url) {
  const traffic = [];
  page.on('request', req => traffic.push(new URL(req.url()).pathname));
  const wide = () => traffic.filter(u => u.startsWith('/static/wide-')).length;
  const sections = name => traffic.filter(u => u.endsWith('/' + name + '.json')).length;
  const el = s => page.locator(s);
  const resize = async (width, height) => {
    await page.setViewportSize({width, height});
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  };
  await resize(320, 760);
  await page.goto(url);
  await page.evaluate(() => document.fonts.ready);
  const stamp = await el('#gx-veri').evaluate(e => JSON.parse(e.textContent));
  assert.equal(wide(), 0);
  assert.equal(traffic.filter(u => u.startsWith('/sections/')).length, 0);
  assert.equal(traffic.some(u => u.includes('echarts')), false);
  assert.ok(stamp.pivotJs && stamp.pivotCss);
  assert.ok(!traffic.includes(stamp.pivotJs) && !traffic.includes(stamp.pivotCss));
  const input = el('#gorev-ara');
  const query = stamp.gorevler[0].kimlik;
  await input.fill(query);
  for (const size of [[390, 325], [844, 390], [1023, 800], [1025, 543]]) {
    await resize(...size);
    assert.equal(wide(), 0);
  }
  const loaded = page.waitForResponse(r => new URL(r.url()).pathname === stamp.genis);
  await resize(1024, 544);
  const sheet = await loaded;
  assert.ok(sheet.ok());
  assert.match(sheet.headers()['content-type'], /text\/css/);
  await page.waitForFunction(() => [...document.styleSheets].some(s => s.href?.includes('/static/wide-')));
  for (const size of [[1025,545], [390,844], [1366,850], [320,760]]) {
    await resize(...size);
    assert.equal(await input.inputValue(), query);
  }
  assert.equal(wide(), 1);
  assert.equal(await input.evaluate(e => document.activeElement === e), true);
  await resize(1366, 850);
  const group = el('[data-filtre="proje"]');
  await group.locator('summary').click();
  const option = group.locator('input[type=checkbox]:enabled').first();
  await option.check();
  await option.focus();
  await resize(390, 844);
  assert.ok(await option.isVisible(), 'Daralan ekranda açık filtre kayboldu');
  assert.ok(await option.evaluate(e => document.activeElement === e));
  assert.ok(await option.isChecked());
  assert.equal(await el('#gx-ac').getAttribute('aria-expanded'), 'true');
  await option.uncheck();
  await option.press('Escape');
  await page.keyboard.press('Escape');
  assert.equal(await el('#gx-ac').getAttribute('aria-expanded'), 'false');
  assert.equal(new URL(page.url()).searchParams.has('panel'), false);
  assert.equal(new URL(page.url()).searchParams.has('filter'), false);
  await group.waitFor({state: 'hidden'});
  assert.ok(await group.isHidden());
  await resize(320, 760);
  await el('#sekme-genel').click();
  assert.equal(sections('overview'), 0);
  await el('#sekme-takvim').click();
  await input.fill('');
  const blocked = '**/sections/overview.json?version=*';
  await page.route(blocked, route => route.fulfill({status:503, body:''}), {times:1});
  await el('#sekme-genel').click();
  await el('[data-yeniden=genel]').waitFor();
  assert.equal(sections('queues'), 0);
  const product = el('[data-urun-listesi]').first();
  let releaseOverview;
  const ready = new Promise(resolve => {releaseOverview = resolve;});
  await page.route(blocked, async route => {
    await ready;
    await route.continue();
  }, {times:1});
  try {
    await el('[data-yeniden=genel]').click();
    await product.focus();
  } finally { releaseOverview(); }
  await el('#gx-genel[data-yuklendi]').waitFor();
  assert.ok(await product.evaluate(e => document.activeElement === e));
  assert.ok(await el('#gx-urunler section.proje').count());
  assert.equal(sections('overview'), 2);
  let release;
  const gate = new Promise(resolve => {release = resolve;});
  await page.route('**/sections/queues.json?version=*', async route => {
    await gate;
    await route.continue();
  });
  try {
    await el('#sekme-kuyruk').click();
    await el('#gx-kuyruk[aria-busy=true]').waitFor();
    await el('#sekme-takvim').click();
    await el('#sekme-kuyruk').click();
    await el('#sekme-takvim').click();
  } finally { release(); }
  await el('#gx-kuyruk[data-yuklendi]').waitFor({state:'attached'});
  assert.equal(await el('#sekme-takvim').getAttribute('aria-selected'), 'true');
  await el('#sekme-genel').click();
  await el('#sekme-kuyruk').click();
  assert.ok(await el('#gx-kuyruk [data-urun]').count());
  assert.equal(sections('queues'), 1);
  assert.equal(sections('overview'), 2);
  await resize(1366, 850);
  await el('#sekme-kanban').click();
  const card = el('#gx-kanban [data-grup]:has(.gx-kayit)').last().locator('.gx-kayit').first();
  await card.click();
  await el('#gx-ayrinti[open]').waitFor();
  await resize(390, 844);
  await el('#gx-ayrinti-kapat').click();
  await el('#gx-ayrinti').waitFor({state:'hidden'});
  assert.ok(await card.isVisible());
  assert.ok(await card.evaluate(e => e === document.activeElement));
  assert.equal(wide(), 1);
  return traffic;
}

export async function simetri(page) {
  const sizes = await page.locator('.gx-gunler').evaluate(grid => {
    const days = [...grid.children].filter(d => d.getClientRects().length);
    const folded = [...grid.querySelectorAll('[data-baslangic]')].filter(day =>
      !day.getClientRects().length && day.classList.contains('gx-sessiz'));
    const rects = days.map(d => d.getBoundingClientRect());
    const range = values => values.length ? Math.max(...values) - Math.min(...values) : 0;
    const alignment = ['eklenen','biten','kalan'].map(key => range(days.flatMap((day,i) => {
      const button = day.querySelector('[data-olcu="' + key + '"]');
      if (!button?.getClientRects().length) return [];
      const b = button.getBoundingClientRect();
      return [b.x - rects[i].x];
    })));
    return {
      count: days.length, folded: folded.length, heights: range(rects.map(r => r.height)),
      widths: range(rects.map(r => r.width)), offset: Math.max(...alignment),
      columns: rects.filter(r => Math.abs(r.top - rects[0].top) < 1).length,
    };
  });
  assert.ok(sizes.count > 0 && sizes.count + sizes.folded >= 7 &&
    sizes.heights <= 1 && sizes.widths <= 1 && sizes.offset <= 1,
    'Takvim satırları eşit ve sayılar hizalı olmalı ' + JSON.stringify(sizes));
  assert.ok([1,7].includes(sizes.columns));
  return sizes;
}

export async function denetle(page, kaydet = async () => {}) {
  const loc = selector => page.locator(selector);
  const tap = async selector => {
    if (await page.evaluate(() => navigator.maxTouchPoints > 0)) await loc(selector).tap();
    else await loc(selector).click();
  };
  async function gorunum(ad) {
    const hizalar = await page.evaluate(() => {
      const ana = document.documentElement;
      const kucuk = Array.from(document.querySelectorAll('main *')).filter(el =>
        el.getClientRects().length && parseFloat(getComputedStyle(el).fontSize) < 14 &&
        Array.from(el.childNodes).some(n => n.nodeType === 3 && n.textContent.trim())
      ).slice(0, 4).map(e => e.className);
      return [Math.max(0, ana.scrollWidth - ana.clientWidth), kucuk];
    });
    await kaydet(ad);
    assert.deepEqual(hizalar, [0, []], ad);
  }
  async function ayrinti(view) {
    const card = loc('button.gx-kayit[data-gorev]:visible').first();
    assert.equal(await card.getAttribute('aria-haspopup'), 'dialog');
    const code = await card.getAttribute('data-gorev');
    const dialog = loc('dialog#gx-ayrinti[open]');
    const touch = await page.evaluate(() => navigator.maxTouchPoints > 0);
    await card.scrollIntoViewIfNeeded();
    const height = await card.evaluate(e => e.getBoundingClientRect().height);
    if (view === 'kanban' && await page.evaluate(() => matchMedia('(any-hover: hover)').matches)) {
      const style = () => card.evaluate(async e => {
        e.getBoundingClientRect();
        await Promise.allSettled(e.getAnimations().map(a => a.finished));
        return [getComputedStyle(e).backgroundColor, getComputedStyle(e).boxShadow];
      });
      await page.mouse.move(0, 0);
      const idle = await style();
      await card.hover();
      const [background, shadow] = await style();
      assert.notEqual(background, idle[0]);
      assert.doesNotMatch(shadow, /inset/);
      assert.equal(await card.evaluate(e => getComputedStyle(e).borderLeftWidth), '0px');
      await gorunum('kart-vurgu');
    }
    if (view === 'liste') await card.press('Enter');
    else if (touch) await card.tap();
    else await card.click();
    await dialog.waitFor();
    await dialog.evaluate(e => Promise.allSettled(e.getAnimations().map(a => a.finished)));
    assert.ok(await dialog.evaluate(e => e.matches(':modal') && e.contains(document.activeElement)));
    assert.equal(await loc('#gx-ayrinti-kod').textContent(), code);
    assert.ok(await loc('#gx-ayrinti-baslik').isVisible());
    assert.ok(await loc('.gx-ayrinti-govde').evaluate(e => e.scrollWidth <= e.clientWidth));
    assert.equal(await card.evaluate(e => e.getBoundingClientRect().height), height);
    await gorunum('ayrinti-' + view);
    if (view === 'liste') await page.keyboard.press('Escape');
    else if (view === 'kanban') {
      await card.evaluate(e => {
        const dialog = document.getElementById('gx-ayrinti');
        document.getElementById('gx-ayrinti-kapat').addEventListener('click', () => {
          e.dataset.closedImmediately = String(!dialog.open && document.activeElement === e);
        }, {once:true});
      });
      await tap('#gx-ayrinti-kapat');
      assert.equal(await card.getAttribute('data-closed-immediately'), 'true');
    }
    else if (touch) await page.touchscreen.tap(2, 2);
    else await page.mouse.click(2, 2);
    await dialog.waitFor({state:'hidden'});
    assert.ok(await card.evaluate(e => document.activeElement === e));
  }
  const alan = await loc('#gx-veri').evaluate(n => JSON.parse(n.textContent));
  assert.ok(alan.genis && alan.bolumler);
  const wideScreen = await page.evaluate(() =>
    matchMedia('(min-width: 64rem) and (min-height: 34rem)').matches
  );
  if (wideScreen) {
    await page.waitForFunction(href => [...document.styleSheets].some(s => s.href?.endsWith(href)), alan.genis);
  }
  const profile = await page.evaluate(() => ({
    width: innerWidth, rem: parseFloat(getComputedStyle(document.documentElement).fontSize),
  }));
  const phone = profile.width <= 390 && profile.rem === 16;
  const bugun = alan.bugun;
  const gun = '[data-gun][aria-current="date"]';
  const deger = (k, selector = gun) => loc(selector + ' [data-olcu="' + k + '"]').first().getAttribute('data-sayi');
  const etkin = k => loc('[data-sayfa="' + k + '"]').getAttribute('aria-selected');
  async function gununGruplari(mod) {
    assert.match(await loc(gun + ' .gx-gun-ac').getAttribute('aria-label'), /Bugün/);
    for (const grup of ['eklenen', 'biten', 'kalan']) {
      const sayi = await deger(grup);
      const hedef = gun + ' [data-olcu="' + grup + '"]';
      await tap(hedef);
      const secili = loc('button[data-olcu][aria-pressed="true"]');
      assert.equal(await secili.getAttribute('data-olcu'), grup, mod + ' ' + grup);
      assert.equal(await secili.getAttribute('data-sayi'), sayi);
      await tap('#gx-don');
      assert.equal(await loc('[data-mod="' + mod + '"]').getAttribute('aria-pressed'), 'true');
      await loc(hedef).focus();
      await page.keyboard.press(grup === 'biten' ? 'Space' : 'Enter');
      assert.equal(await secili.getAttribute('data-olcu'), grup);
      await tap('#gx-don');
    }
  }
  assert.equal(await page.getByRole('tab').count(), 6);
  const kume = await page.getByRole('tablist').evaluate(el => {
    const style = getComputedStyle(el);
    const buttons = [...el.querySelectorAll('[role=tab]')];
    const box = el.getBoundingClientRect();
    return {
      ortak: !['transparent', 'rgba(0, 0, 0, 0)'].includes(style.backgroundColor),
      bosluk: parseFloat(style.paddingLeft) > 0 && parseFloat(style.paddingTop) > 0,
      erisim: buttons.every(b => {
        const r = b.getBoundingClientRect();
        return r.height >= 44 && r.width >= 44 && r.left >= box.left && r.right <= box.right + .5;
      }),
    };
  });
  assert.deepEqual(kume, {ortak:true, bosluk:true, erisim:true}, 'Altı sekme ortak bir grupta olmalı');
  const tabRows = await page.getByRole('tab').evaluateAll(tabs => {
    const rows = new Map();
    for (const tab of tabs) {
      const y = Math.round(tab.getBoundingClientRect().top);
      rows.set(y, (rows.get(y) || 0) + 1);
    }
    return [...rows.values()];
  });
  assert.deepEqual(tabRows, [6], 'Altı simge her genişlikte yan yana olmalı');
  for (const name of ['Takvim', 'Kanban', 'Liste', 'Genel bakış', 'Kuyruklar', 'Pivot']) {
    const tab = page.getByRole('tab', {name, exact:true});
    assert.equal(await tab.getAttribute('title'), name);
    assert.equal((await tab.innerText()).trim(), '');
    const icon = await tab.locator('svg').boundingBox();
    assert.ok(icon && icon.width >= 20 && icon.height >= 20);
  }
  assert.equal(await etkin('takvim'), 'true');
  assert.equal(await loc('[data-mod="ay"]').getAttribute('aria-pressed'), 'true');
  assert.equal(await loc(gun).getAttribute('data-gun'), bugun);
  for (const key of ['Eklenen', 'Biten', 'Kalan']) assert.ok((await loc(gun).innerText()).includes(key));
  const acik = alan.gorevler.filter(g => !g.kapali);
  assert.equal(Number(await deger('kalan')), acik.length);
  assert.equal(Number(await deger('eklenen')), alan.gorevler.filter(g => g.eklenen === bugun).length);
  assert.equal(Number(await deger('biten')), alan.gorevler.filter(g => g.biten.includes(bugun)).length);
  await gorunum('ay');
  const ay = await simetri(page);
  if (phone) assert.equal(ay.columns, 1);
  if (wideScreen && profile.rem === 16) assert.equal(ay.columns, 7);
  if (ay.columns === 7) {
    assert.equal(await loc('.gx-gunler .gx-sessiz .gx-sifir:visible').count(), 0);
    assert.ok(await loc('.gx-gunler .gx-sessiz .gx-gun-ac').evaluateAll(days =>
      days.every(day => day.getClientRects().length && day.getAttribute('aria-label').includes('Görev yok'))));
  }
  const fold = loc('[data-bos-gunler]');
  const initialBlank = await loc('.gx-gunler [data-gun]').evaluateAll(days =>
    days.findIndex(day => !day.classList.contains('gx-sessiz')));
  if (phone && initialBlank >= 3) assert.ok(await fold.isVisible());
  if (await fold.isVisible()) {
    const first = loc('.gx-gunler [data-gun]').first();
    assert.equal(await fold.getAttribute('aria-expanded'), 'false');
    assert.equal(ay.folded, initialBlank);
    assert.ok(await first.isHidden());
    const icon = await fold.locator('.gx-ikon').elementHandle();
    await tap('[data-bos-gunler]');
    assert.ok(await first.isVisible());
    assert.equal(await fold.getAttribute('aria-expanded'), 'true');
    assert.ok(await icon.evaluate(e => e.isConnected));
    assert.equal((await simetri(page)).folded, 0);
    await tap('[data-bos-gunler]');
    assert.ok(await first.isHidden());
    assert.ok(await fold.evaluate(b => b === document.activeElement));
  } else if (wideScreen && profile.rem === 16) {
    assert.ok(await loc('.gx-gunler [data-gun]').evaluateAll(days =>
      days.length > 0 && days.every(day => day.getClientRects().length > 0)));
  }
  if (await loc('[data-ilk]').isVisible()) {
    const key = await loc('[data-ilk]').getAttribute('data-ilk');
    await tap('[data-ilk]');
    assert.ok(await loc('[data-gun="' + key + '"]').evaluate(el => {
      const r = el.getBoundingClientRect();
      return r.top < innerHeight && r.bottom > 0;
    }));
  }
  if (initialBlank >= 3) {
    const lastSilent = loc('.gx-gunler [data-gun]').nth(initialBlank - 1);
    const previous = await lastSilent.getAttribute('data-gun');
    await loc('.gx-gunler [data-gun]:not(.gx-sessiz) .gx-gun-ac').first().click();
    await tap('[data-adim="-1"]');
    await tap('#gx-don');
    assert.ok(await lastSilent.isVisible());
    assert.equal(await page.evaluate(() => document.activeElement.dataset.git), previous);
    await tap('[data-adim="0"]');
  }
  await gununGruplari('ay');
  await tap('[data-adim="-1"]');
  assert.equal(await loc(gun).count(), 0);
  await tap('[data-adim="0"]');
  await tap('[data-mod="hafta"]');
  assert.equal(await loc('[data-mod="hafta"]').getAttribute('aria-pressed'), 'true');
  await gorunum('hafta');
  await simetri(page);
  await gununGruplari('hafta');
  await tap(gun + ' .gx-gun-ac');
  assert.equal(await loc('[data-mod="gun"]').getAttribute('aria-pressed'), 'true');
  await gorunum('gun');
  await tap('button[data-olcu="kalan"]');
  if (await loc('button.gx-kayit:visible').count()) {
    assert.ok(await loc('#gx-don').evaluate(b =>
      b.getBoundingClientRect().top < document.querySelector('#gx-takvim .gx-kayit').getBoundingClientRect().top));
    await ayrinti('gun');
  }
  await tap('#gx-don');
  assert.equal(await loc('[data-mod="hafta"]').getAttribute('aria-pressed'), 'true');
  await tap('[data-mod="ay"]');
  const proje = loc('[data-filtre="proje"]');
  await revealFilters(page);
  assert.equal(await loc('[data-filtre]').count(), 6);
  await tap('[data-filtre="proje"] summary');
  const secim = proje.locator('label:has(input[type=checkbox]:enabled)').first();
  await checkDividers(page);
  const ad = (await secim.locator('[data-filtre-ad]').textContent()).trim();
  assert.ok(alan.gorevler.some(t => t.proje === ad), ad);
  await secim.click();
  await gorunum('filtre');
  if (await proje.evaluate(x => x.open)) await tap('[data-filtre="proje"] [data-filtre-goster]');
  assert.equal(Number(await deger('kalan')), acik.filter(t => t.proje === ad).length);
  await revealFilters(page);
  await tap('#gx-temizle');
  assert.equal(Number(await deger('kalan')), acik.length);
  await tap('#sekme-kanban');
  assert.equal(await etkin('kanban'), 'true');
  await checkColumns(page);
  await gorunum('kanban');
  if (await loc('#gx-kanban .gx-sutun:visible').count() === 1) await revealFilters(page);
  if (await loc('[data-pano="bitti"]').isVisible()) {
    await tap('[data-pano="bitti"]');
    assert.equal(await loc('[data-pano="bitti"]').getAttribute('aria-pressed'), 'true');
    assert.equal(await loc('#gx-kanban .gx-sutun:visible').count(), 1);
    assert.ok(await loc('#gx-kanban [data-grup="bitti"]').isVisible());
    if (!await loc('#gx-kanban .gx-kayit:visible').count()) {
      const populated = loc('[data-grup]:has(.gx-kayit)').first();
      await tap('[data-pano="' + await populated.getAttribute('data-grup') + '"]');
    }
  }
  await ayrinti('kanban');
  const more = loc('#gx-kanban [data-devam]:visible').first();
  const lane = await more.count() ? await more.getAttribute('data-devam') : null;
  const cards = loc('#gx-kanban [data-grup="' + lane + '"] .gx-kayit');
  let expanded;
  if (lane) {
    await tap('#gx-kanban [data-devam="' + lane + '"]');
    expanded = await cards.count();
    assert.ok(expanded > 10);
  }
  await tap('#sekme-liste');
  assert.equal(await etkin('liste'), 'true');
  await gorunum('liste');
  const sort = '#gx-liste .gx-sira-ac';
  if (phone) {
    assert.ok(await loc(sort).isVisible());
    assert.ok(await loc('#gx-liste .gx-tablo').evaluate(t => t.scrollWidth <= t.clientWidth));
  }
  if (await loc(sort).isVisible()) await tap(sort);
  const headings = loc('#gx-liste [data-sirala]');
  assert.equal(await headings.count(), 6);
  assert.equal(await headings.locator('svg:visible').count(), 6);
  const styles = await headings.evaluateAll(buttons => buttons.map(b => {
    const divider = getComputedStyle(b, '::before');
    return {
      radius: getComputedStyle(b).borderRadius,
      left: b.getBoundingClientRect().left,
      hasDivider: !['none', 'normal'].includes(divider.content),
      alpha: Number(divider.opacity),
    };
  }));
  for (const item of styles) {
    assert.equal(item.radius, '0px');
    assert.equal(item.hasDivider, item.left > styles[0].left + 1, 'Yalnız sütunların arasında ayraç olmalı.');
    if (item.hasDivider) assert.equal(item.alpha, .33);
  }
  await gorunum('siralama');
  await tap('#gx-liste [data-sirala="proje"]');
  assert.ok(await loc('#gx-liste [aria-sort=ascending] [data-sirala="proje"]').count());
  const direction = '#gx-liste [data-sira-yon="proje"]';
  if (await loc(sort).isVisible()) {
    await tap(direction);
    assert.equal(await loc('#gx-liste [aria-sort=descending] [data-sirala=proje]').count(),1);
    assert.equal((await loc(direction).innerText()).trim(),'Azalan');
    await tap(direction);
    assert.equal((await loc(direction).innerText()).trim(),'Artan');
  } else {
    await tap('#gx-liste [data-sirala=proje]');
    assert.equal(await loc('#gx-liste [aria-sort=descending] [data-sirala=proje]').count(),1);
    await tap('#gx-liste [data-sirala=proje]');
  }
  assert.equal(await loc('#gx-liste [aria-sort=ascending] [data-sirala=proje]').count(),1);
  if (await loc('#gx-liste [data-liste="30"]').count()) {
    await tap('#gx-liste [data-liste="30"]');
    assert.ok(await loc('#gx-liste [data-liste="-30"]').isEnabled());
    const first = loc('#gx-liste .gx-kayit').first();
    const code = await first.getAttribute('data-gorev');
    await tap('#sekme-kanban');
    if (lane) assert.equal(await cards.count(), expanded, 'Ek kartlar korunsun');
    await tap('#sekme-liste');
    assert.equal(await first.getAttribute('data-gorev'), code, 'İkinci sayfa korunsun');
    await tap('#sekme-takvim');
    await tap('#gx-bugun [data-olcu="kalan"]');
    if (await loc('#gx-takvim .gx-kayit').count()) {
      const sirala = '#gx-takvim .gx-sira-ac';
      if (await loc(sirala).isVisible()) await tap(sirala);
      await tap('#gx-takvim [data-sirala="eklenen"]');
      assert.ok(await loc('#gx-takvim [aria-sort=ascending] [data-sirala="eklenen"]').count());
    }
    await tap('#gx-don');
    await tap('#sekme-liste');
    assert.ok(await loc('#gx-liste [aria-sort=ascending] [data-sirala="proje"]').count());
    assert.equal(await first.getAttribute('data-gorev'), code, 'Günün sıralaması listeyi değiştirmemeli');
    await tap('#gx-liste [data-liste="-30"]');
  }
  const kod = alan.gorevler[0].kimlik;
  await loc('#gorev-ara').fill('arama-bulunamayacak-000000');
  assert.equal(await loc('#gx-liste tbody tr').count(), 0);
  assert.ok(await loc('#gx-liste h2').first().isVisible());
  await tap('#sekme-kanban');
  if (await loc('#gx-ac').isVisible()) await revealFilters(page);
  assert.ok(await loc('#gx-kanban h2').first().isVisible());
  assert.equal(await loc('#gx-kanban [data-gorev]').count(), 0);
  await gorunum('sonuc-yok');
  await tap('#sekme-liste');
  await loc('#gorev-ara').fill(kod);
  await loc('#gx-liste tbody tr').first().waitFor();
  await ayrinti('liste');
  await page.reload({waitUntil:'load'});
  assert.equal(await etkin('liste'), 'true');
  assert.equal(await loc('#gorev-ara').inputValue(), kod);
  await revealFilters(page);
  await tap('#gx-temizle');
  await tap('#sekme-genel');
  await loc('#gx-genel[data-yuklendi="true"]').waitFor();
  await gorunum('genel');
  const historyToggle = loc('#gx-toplam .hiz-gecmisi > summary');
  if (await historyToggle.count()) {
    await historyToggle.focus();
    await page.keyboard.press('Enter');
    const hours = loc('#gx-toplam .hiz-gunler');
    await hours.waitFor();
    assert.ok(await hours.locator('h3').count());
    for (const part of [0, .5, 1]) {
      const scroll = await hours.evaluate(async (list, ratio) => {
        list.scrollTop = ratio * (list.scrollHeight - list.clientHeight);
        for (let i = 0; i < 3; i++) await new Promise(done => requestAnimationFrame(done));
        return {top:list.scrollTop, remaining:list.scrollHeight - list.clientHeight - list.scrollTop};
      }, part);
      const cue = loc('#gx-toplam .gx-saat-yon');
      assert.equal(await cue.locator('.gx-yukari').isVisible(), scroll.top > 1);
      assert.equal(await cue.locator('.gx-asagi').isVisible(), scroll.remaining > 1);
    }
    await historyToggle.focus();
    await page.keyboard.press('Enter');
    await hours.waitFor({state:'hidden'});
  }
  for (const part of ['.gx-gunluk-ozeti', '.gx-urun-ozeti']) {
    const section = loc('#gx-dagilim ' + part);
    assert.ok(await section.isVisible(), part);
    assert.ok(await section.locator('h2,h3').first().isVisible(), part);
  }
  const productInfo = loc('#gx-urunler .proje > details.gx-urun-detay').first();
  if (await loc('#gx-urunler .proje').count()) {
    const summary = productInfo.locator(':scope > summary');
    assert.ok(await summary.isVisible());
    const wasOpen = await productInfo.evaluate(d => d.open);
    await summary.click();
    assert.equal(await productInfo.evaluate(d => d.open), !wasOpen);
    await summary.click();
    assert.equal(await productInfo.evaluate(d => d.open), wasOpen);
  }
  const dikkat = loc('#gx-genel [data-ilgi]');
  const expected = alan.gorevler.filter(t => !t.kapali && t.plane_durum !== 'Cancelled' &&
    ['engelli', 'kapandi', 'bilinmiyor', 'gereksiz'].includes(t.durum));
  assert.ok(await dikkat.isVisible());
  assert.equal(Number(await dikkat.getAttribute('data-ilgi')), expected.length);
  const warning = !expected.length ? 'Engel yok'
    : expected.every(t => t.durum === 'engelli') ? 'Engel var' : 'Kontrol gerekli';
  assert.ok((await dikkat.innerText()).includes(warning));
  assert.ok((await dikkat.getAttribute('aria-label')).includes(warning));
  if (expected.length) {
    await tap('#gx-genel [data-ilgi]');
    assert.equal(await etkin('kanban'), 'true');
    const column = loc('#gx-kanban [data-grup=engel]');
    assert.ok(await column.isVisible());
    assert.ok((await column.locator('h3').innerText()).includes(warning));
    assert.ok((await loc('[data-pano=engel]').textContent()).includes(warning));
    assert.ok(await column.evaluate(e => e.contains(document.activeElement)));
    const codes = await column.locator('[data-gorev]').evaluateAll(rows => rows.map(r => r.dataset.gorev));
    assert.ok(codes.length && codes.every(code => expected.some(t => t.kimlik === code)));
    await gorunum('ilgi');
    const waiting = loc('[data-grup=sirada] .gx-kayit').first();
    if (!await waiting.isVisible()) await revealFilters(page);
    if (await loc('[data-pano=sirada]').isVisible() || await waiting.isVisible()) {
      if (await loc('[data-pano=sirada]').isVisible()) await tap('[data-pano=sirada]');
      else await waiting.focus();
      await tap('#sekme-liste');
      await page.goBack();
      await loc('#gx-kanban:visible').waitFor();
      assert.ok(await loc('[data-grup=sirada].gx-etkin').evaluate(e => e.contains(document.activeElement)));
    }
    await tap('[data-ilgi-don]');
    await page.waitForFunction(() => document.activeElement.hasAttribute('data-ilgi'));
    assert.equal(await etkin('genel'), 'true');
    const focusProject = expected[0].proje;
    await revealFilters(page);
    await tap('[data-filtre="proje"] summary');
    await proje.getByText(focusProject, {exact:true}).click();
    if (await proje.evaluate(x => x.open)) await tap('[data-filtre="proje"] [data-filtre-goster]');
    const filtered = expected.filter(t => t.proje === focusProject);
    assert.equal(Number(await dikkat.getAttribute('data-ilgi')), filtered.length);
    await tap('#gx-genel [data-ilgi]');
    assert.ok(await column.isVisible());
    const subset = await column.locator('[data-gorev]').evaluateAll(rows => rows.map(r => r.dataset.gorev));
    assert.ok(subset.length && subset.every(code => filtered.some(t => t.kimlik === code)));
    await page.goBack();
    await page.waitForFunction(() => document.activeElement.hasAttribute('data-ilgi'));
    assert.equal(await etkin('genel'), 'true');
    assert.equal(Number(await dikkat.getAttribute('data-ilgi')), filtered.length);
    await revealFilters(page);
    await tap('#gx-temizle');
  }
  await tap('#sekme-kuyruk');
  await loc('#gx-kuyruk[data-yuklendi="true"]').waitFor();
  await gorunum('kuyruk');
  await checkDividers(page);
  const queueProjects = loc('#gx-kuyruk [data-urun]:visible');
  const totalProjects = await queueProjects.count();
  if (totalProjects > 1) {
    const project = await queueProjects.first().getAttribute('data-urun');
    await tap('[data-filtre="proje"] summary');
    await proje.getByText(project, {exact:true}).click();
    if (await proje.evaluate(x => x.open)) await tap('[data-filtre="proje"] [data-filtre-goster]');
    assert.equal(await queueProjects.count(), 1);
    assert.equal(await queueProjects.getAttribute('data-urun'), project);
    await gorunum('kuyruk-urun');
    await tap('#gx-temizle');
    assert.equal(await queueProjects.count(), totalProjects);
  }
  await loc('#sekme-kuyruk').focus();
  await page.keyboard.press('Home');
  assert.equal(await etkin('takvim'), 'true');
  await page.keyboard.press('ArrowRight');
  assert.equal(await etkin('kanban'), 'true');
  await page.keyboard.press('Tab');
  await page.keyboard.press('Shift+Tab');
  const odak = await page.evaluate(async () => {
    const active = document.activeElement;
    await Promise.allSettled(active.getAnimations().map(a => a.finished));
    const css = getComputedStyle(active);
    return {
      id: active.id, outline: css.outlineStyle, shadow: css.boxShadow,
      image: css.backgroundImage, repeat: css.backgroundRepeat, size: css.backgroundSize,
      position: css.backgroundPosition, radius: parseFloat(css.borderBottomLeftRadius),
      curve: css.transitionTimingFunction, duration: parseFloat(css.transitionDuration),
      reduced: matchMedia('(prefers-reduced-motion: reduce)').matches,
    };
  });
  assert.equal(odak.id, 'sekme-kanban');
  assert.equal(odak.outline, 'none');
  assert.equal(odak.shadow, 'none');
  assert.match(odak.image, /linear-gradient/);
  assert.equal(odak.repeat, 'no-repeat');
  const pad = odak.size.match(/100% - ([1-9][\d.]*)px\) 3px/);
  assert.ok(pad && Number(pad[1]) >= odak.radius * 2);
  assert.match(odak.position, /100% - [1-9][\d.]*px/);
  assert.match(odak.curve, /cubic-bezier\(0\.65, 0, 0\.35, 1\)/);
  assert.ok(odak.reduced ? odak.duration <= .001 : odak.duration > 0);
  await gorunum('odak');
  const focusedCard = loc('#gx-kanban .gx-kayit:visible').first();
  await focusedCard.press('Enter');
  await loc('#gx-ayrinti:visible').waitFor();
  await page.keyboard.press('Escape');
  await loc('#gx-ayrinti').waitFor({state: 'hidden'});
  assert.ok(await focusedCard.evaluate(e => {
    const css = getComputedStyle(e);
    return document.activeElement === e && css.outlineStyle === 'none' &&
      css.boxShadow === 'none' && css.backgroundImage.includes('linear-gradient');
  }));
  await gorunum('kart-odak');
  const refresh = loc('#yenileme');
  async function checkRefresh(paused) {
    assert.equal(await refresh.getAttribute('aria-pressed'), String(paused));
    assert.equal(await refresh.locator('span').last().innerText(),
      paused ? 'Yenilemeyi başlat' : 'Yenilemeyi durdur');
    assert.equal(await refresh.locator('.gx-baslat:visible').count(), Number(paused));
    assert.equal(await refresh.locator('.gx-durdur:visible').count(), Number(!paused));
    assert.equal(await refresh.locator('svg:visible').count(), 1);
  }
  await checkRefresh(false);
  await refresh.focus();
  await page.keyboard.press('Space');
  await checkRefresh(true);
  await gorunum('yenileme-durdu');
  assert.ok(await refresh.evaluate(async b => {
    await Promise.allSettled(b.getAnimations().map(a => a.finished));
    const css = getComputedStyle(b);
    const focus = css.getPropertyValue('--gx-odak').trim();
    return css.boxShadow === 'none' && css.outlineStyle === 'none' && css.backgroundImage.includes('linear-gradient')
      && focus === css.getPropertyValue('--gx-marka').trim();
  }));
  await page.keyboard.press('Space');
  await checkRefresh(false);
}

async function activation(page) {
  const touch = await page.evaluate(() => navigator.maxTouchPoints > 0);
  return target => touch ? target.tap() : target.click();
}

async function revealFilters(page) {
  const button = page.locator('#gx-ac');
  if (await button.isVisible() && await button.getAttribute('aria-expanded') === 'false') {
    await (await activation(page))(button);
    assert.equal(await button.getAttribute('aria-expanded'), 'true');
  }
}

export async function kanbanFilters(page, url, save = async () => {}) {
  const el = selector => page.locator(selector);
  const press = await activation(page);
  const button = el('#gx-ac');
  const search = el('#gorev-ara');
  const parameter = key => new URL(page.url()).searchParams.get(key);
  const lane = el('#gx-kanban .gx-sutun.gx-etkin');
  const cards = lane.locator('[data-gorev]');
  const first = cards.first();
  await page.goto(new URL('/?view=kanban', url).href);
  await page.evaluate(() => document.fonts.ready);
  const compact = await el('#gx-kanban [data-grup]:visible').count() === 1;
  const verify = async open => {
    assert.ok(await search.isVisible());
    const shown = open ? 'visible' : 'hidden';
    for (const selector of ['#gx-kanban h2', '#gx-kanban .gx-aciklama', '#gx-kanban .gx-pano-sec']) {
      await el(selector).waitFor({state:shown});
    }
    assert.equal(await el('#gx-kanban [data-pano]:visible').count(), open ? 5 : 0);
    assert.equal(await button.getAttribute('aria-expanded'), String(open));
    assert.equal(parameter('panel'), open ? 'filters' : null);
    for (const selector of ['#gx-filtreler', '#gx-adet']) await el(selector).waitFor({state:shown});
    assert.equal(await el('[data-filtre]:visible').count(), open ? 6 : 0);
    assert.ok(await first.isVisible());
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  };
  if (!compact) {
    assert.equal(await el('#gx-kanban [data-grup]:visible').count(), 5);
    assert.ok(await el('#gx-kanban h2').isVisible());
    assert.ok(await el('#gx-kanban .gx-aciklama').isVisible());
    await checkColumns(page);
    await save('desktop');
    return;
  }
  assert.ok(await button.isVisible());
  await verify(false);
  await save('closed');
  const before = await first.getAttribute('data-gorev');
  const top = await first.evaluate(card => card.getBoundingClientRect().top);
  await press(button);
  await verify(true);
  assert.ok(await first.evaluate(card => card.getBoundingClientRect().top) > top);
  await save('open');
  await page.goBack();
  await verify(false);
  await page.goForward();
  await verify(true);
  await page.reload();
  await verify(true);
  assert.equal(await first.getAttribute('data-gorev'), before);
  await press(el('[data-pano=bitti]'));
  assert.equal(parameter('lane'), 'completed');
  assert.equal(await lane.getAttribute('data-grup'), 'bitti');
  await press(button);
  await verify(false);
  const code = await first.getAttribute('data-gorev');
  // Arama sonucu başka bir sütundaysa kullanıcıya nasıl ulaşacağını göster.
  await search.fill(before);
  assert.equal(parameter('lane'), 'completed');
  assert.equal(await cards.count(), 0);
  assert.match(await lane.innerText(), /Filtreler/);
  assert.match(await lane.innerText(), /Kanban.*Sırada/s);
  const status = el('#gx-arama-sonucu[role=status][aria-atomic=true]');
  assert.equal(await status.count(), 1);
  assert.match(await status.ariaSnapshot(), /Sırada/);
  assert.ok(await search.evaluate(s => s === document.activeElement));
  assert.ok(await el('#gx-pano-durum').isHidden());
  await save('other-column');
  await search.fill('ZZZ-no-task-21878348');
  assert.equal(await status.textContent(), '');
  assert.match(await el('#gx-bilgi').innerText(), /Filtrelere uyan görev yok/);
  await search.fill(before);
  await press(button);
  await el('[data-pano=sirada]').waitFor();
  assert.equal(await status.textContent(), '');
  assert.doesNotMatch(await lane.innerText(), /Filtreler/);
  await press(el('[data-pano=sirada]'));
  assert.equal(await first.getAttribute('data-gorev'), before);
  await press(el('[data-pano=bitti]'));
  await press(button);
  await search.fill(code);
  await verify(false);
  assert.equal(parameter('search'), code);
  assert.match(await status.ariaSnapshot(), /Bitti/);
  assert.equal(await first.getAttribute('data-gorev'), code);
  assert.ok(await el('#gx-secili').isHidden());
  await save('search');
  // macOS WebKit, tam klavye erişimi kapalıysa düğmelere Option+Tab ile geçer.
  await search.focus();
  await page.keyboard.press('Tab');
  const optionTab = process.platform === 'darwin' &&
    page.context().browser()?.browserType().name() === 'webkit' &&
    await page.evaluate(() => document.activeElement === document.body);
  if (optionTab) {
    await search.focus();
    await page.keyboard.press('Alt+Tab');
  }
  assert.ok(await button.evaluate(b => b === document.activeElement));
  assert.ok(await button.evaluate(b => b.matches(':focus-visible') && getComputedStyle(b).backgroundImage !== 'none'));
  await page.keyboard.press(optionTab ? 'Alt+Shift+Tab' : 'Shift+Tab');
  assert.ok(await search.evaluate(s => s === document.activeElement));
  await page.keyboard.press(optionTab ? 'Alt+Tab' : 'Tab');
  assert.ok(await button.evaluate(b => b === document.activeElement));
  await page.keyboard.press('Enter');
  await verify(true);
  assert.ok(await el('#gx-temizle').isVisible());
  await page.keyboard.press('Escape');
  await verify(false);
  assert.ok(await button.evaluate(b => b === document.activeElement));
  await page.reload();
  await verify(false);
  assert.equal(parameter('lane'), 'completed');
  assert.equal(await search.inputValue(), code);
  await press(first);
  await el('#gx-ayrinti[open]').waitFor();
  assert.equal(await el('#gx-ayrinti-kod').textContent(), code);
  await press(el('#gx-ayrinti-kapat'));
  await verify(false);
  await revealFilters(page);
  await press(el('[data-filtre=proje] summary'));
  await press(el('[data-filtre=proje] label:has(input[type=checkbox]:enabled)').first());
  await press(el('[data-filtre=proje] [data-filtre-goster]'));
  await verify(false);
  assert.ok(parameter('product'));
  assert.ok(await el('#gx-secili').isHidden());
  await revealFilters(page);
  await el('#gx-etiketler [data-kaldir=proje]').waitFor();
  await press(el('#gx-temizle'));
  assert.equal(parameter('product'), null);
  assert.equal(await search.inputValue(), '');
}

// İlk yüklemede tabloyu indirme. Satır, sütun ve hücreleri kaynak kayıtlardan doğrula.
export async function pivot(page, url, save = async () => {}) {
  const loc = s => page.locator(s);
  const activate = await activation(page);
  const traffic = [];
  page.on('request', req => traffic.push(new URL(req.url()).pathname));
  await page.goto(url);
  const data = await loc('#gx-veri').evaluate(e => JSON.parse(e.textContent));
  const assets = () => traffic.filter(path => path === data.pivotJs || path === data.pivotCss).sort();
  const tab = loc('#sekme-pivot');
  const table = loc('#gx-pivot-table');
  const count = loc('#gx-pivot-table [data-pivot-row=""][data-pivot-col=""]');
  const number = async btn => Number((await btn.innerText()).replace(/\D/g, ''));
  await loc('#sekme-takvim').focus();
  assert.deepEqual(assets(), []);
  await page.keyboard.press('End');
  assert.equal(await tab.getAttribute('aria-selected'), 'true');
  await table.waitFor();
  await page.evaluate(() => document.fonts.ready);
  assert.deepEqual(assets(), [data.pivotJs, data.pivotCss].sort());
  await save('tablo');
  await loc('#gx-pivot-row').focus();
  await page.keyboard.press('ArrowDown');
  const rowChoices = loc('#gx-pivot-row + .gx-secimler');
  const motion = await rowChoices.evaluate(e => ({
    duration: parseFloat(getComputedStyle(e).transitionDuration),
    open: e.parentElement.open,
    reduced: matchMedia('(prefers-reduced-motion: reduce)').matches,
  }));
  assert.ok(motion.open && motion.duration > 0);
  assert.equal(motion.duration <= .001, motion.reduced);
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  assert.ok(await rowChoices.evaluate(e => !e.parentElement.open));
  assert.equal(await loc('input[name="pivot-row"]:checked').inputValue(), 'seviye');
  assert.equal(await loc('input[name="pivot-col"]:checked').inputValue(), 'durum');
  await activate(loc('#gx-pivot-row'));
  await activate(loc('#gx-pivot input[name="pivot-row"][value="proje"] + span'));
  const region = loc('#gx-pivot-scroll');
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  if (await region.evaluate(e => e.scrollWidth > e.clientWidth)) {
    await region.focus();
    await page.keyboard.press('ArrowRight');
    await page.waitForFunction(() => document.querySelector('#gx-pivot-scroll').scrollLeft > 0);
    await page.keyboard.press('ArrowLeft');
    await page.waitForFunction(() => document.querySelector('#gx-pivot-scroll').scrollLeft === 0);
    if (await region.getAttribute('data-sticky') === null) {
      await region.evaluate(e => {e.scrollLeft = e.scrollWidth; e.scrollIntoView({block:'start'});});
      assert.ok(await table.locator('tbody tr:first-child td:last-child .gx-pivot-row-name').isVisible());
      await save('sag');
      await region.evaluate(e => {e.scrollLeft = 0;});
    }
  }
  const unique = new Map();
  for (const t of data.gorevler) unique.set(JSON.stringify([t.proje, t.kimlik]), t);
  const tasks = [...unique.values()];
  const status = t => t.plane_durum === 'Cancelled' ? 'İptal edildi' : data.durumlar[t.durum] || 'Bilinmiyor';
  assert.equal(await number(count), tasks.length);
  const cells = table.locator('button[data-pivot-row][data-pivot-col]');
  const results = await cells.evaluateAll(items => items.map(b =>
    [b.dataset.pivotRow, b.dataset.pivotCol, Number(b.innerText.replace(/\D/g,''))]));
  const matches = (row, col) => tasks.filter(t =>
    (!row || (t.proje || 'Belirtilmedi') === row) && (!col || status(t) === col));
  for (const [row,col,n] of results) assert.equal(n, matches(row,col).length);
  const groups = results.filter(([row,col]) => row && col);
  assert.equal(groups.reduce((sum,cell) => sum + cell[2],0), tasks.length);
  assert.equal(results.filter(([r,c]) => r && !c).length, new Set(tasks.map(t => t.proje)).size);
  assert.equal(results.filter(([r,c]) => !r && c).length, new Set(tasks.map(status)).size);
  const i = results.findIndex(([row,col,n]) => row && col && n > 0);
  assert.ok(i >= 0);
  await activate(cells.nth(i));
  const task = loc('#gx-pivot-detail [data-gorev]').first();
  await task.waitFor();
  const code = await task.getAttribute('data-gorev');
  assert.ok(matches(...results[i]).some(t => t.kimlik === code));
  await save('gorevler');
  await activate(task);
  await loc('#gx-ayrinti[open]').waitFor();
  assert.equal(await loc('#gx-ayrinti-kod').textContent(), code);
  await page.keyboard.press('Escape');
  await loc('#gx-ayrinti').waitFor({state:'hidden'});
  assert.ok(await task.evaluate(e => e === document.activeElement));
  await activate(loc('#gx-pivot-back'));
  await activate(loc('#gx-pivot-swap'));
  const selected = axis => loc('#gx-pivot input[name="pivot-' + axis + '"]:checked').inputValue();
  assert.equal(await selected('row'), 'durum');
  assert.equal(await selected('col'), 'proje');
  assert.equal(await number(count), tasks.length);
  await activate(loc('#gx-pivot-row'));
  await save('alanlar');
  await activate(loc('#gx-pivot input[name="pivot-row"][value="hesap"] + span'));
  assert.ok(!await loc('#gx-pivot-row').evaluate(e => e.parentElement.open));
  assert.equal(await selected('row'), 'hesap');
  await loc('#gx-pivot-col').focus();
  await page.keyboard.press('ArrowDown');
  assert.ok(await loc('[name="pivot-col"]:checked').evaluate(e => document.activeElement === e));
  await page.keyboard.press('Escape');
  assert.ok(await loc('#gx-pivot-col').evaluate(e => document.activeElement === e));
  await activate(loc('#sekme-liste'));
  await loc('#gorev-ara').fill(code);
  await activate(tab);
  await table.waitFor();
  assert.equal(await selected('row'), 'hesap');
  assert.equal(await number(count), await number(loc('#gx-adet')));
  assert.ok(await number(count) > 0 && await number(count) < tasks.length);
  await loc('#gorev-ara').fill('aranan-gorev-yok-0000');
  await loc('#gx-bilgi').getByText('Filtrelere uyan görev yok.').waitFor();
  assert.equal(await cells.count(), 0);
  await revealFilters(page);
  await activate(loc('#gx-temizle'));
  assert.equal(await number(count), tasks.length);
  assert.deepEqual(assets(), [data.pivotJs, data.pivotCss].sort());
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
}

async function kaydirmaYonu(group, fraction) {
  const info = await group.locator('.gx-secimler').evaluate(async (box, part) => {
    await document.fonts.ready;
    const panel = box.closest('dialog');
    await Promise.allSettled(panel.getAnimations({subtree:true}).map(a => a.finished));
    box.scrollTop = part * (box.scrollHeight - box.clientHeight);
    for (let i = 0; i < 3; i++) await new Promise(done => requestAnimationFrame(done));
    const direction = panel.querySelector('.gx-filtre-yon');
    await Promise.allSettled(direction.getAnimations({subtree:true}).map(a => a.finished));
    const {top, bottom} = box.getBoundingClientRect();
    const rows = [...box.querySelectorAll('label:not([hidden])')];
    const shown = rows.flatMap((label, i) => {
      const r = label.getBoundingClientRect();
      return r.top >= top - .5 && r.bottom <= bottom + .5 ? [i + 1] : [];
    });
    return {
      count: rows.length, shown,
      arrows: [...direction.querySelectorAll('.gx-ikon')].map(icon =>
        icon.getClientRects().length ? Number(getComputedStyle(icon).opacity) : 0),
      range: panel.querySelector('[data-filtre-aralik]').innerText,
      top:box.scrollTop, remaining:box.scrollHeight - box.clientHeight - box.scrollTop,
      up:box.hasAttribute('data-yukari'), down:box.hasAttribute('data-asagi'),
    };
  }, fraction);
  const tolerance = Math.min(1, (info.top + info.remaining) / 2);
  assert.equal(info.up, info.count > 0 && info.top > tolerance);
  assert.equal(info.down, info.count > 0 && info.remaining > tolerance);
  assert.deepEqual(info.arrows, [Number(info.up), Number(info.down)]);
  const values = info.range.match(/\d+/g).map(Number);
  if ((info.up || info.down) && info.shown.length) {
    const endpoints = [...new Set([info.shown[0], info.shown.at(-1)])];
    assert.deepEqual(values, info.range.includes('/') ? [...endpoints, info.count] : [info.count, ...endpoints]);
  } else if (!info.up && !info.down) {
    assert.deepEqual(values, [info.count]);
  }
}

export async function filtre(page, url, save = async () => {}) {
  await page.goto(url);
  const loc = s => page.locator(s);
  const activate = await activation(page);
  await activate(loc('#sekme-liste'));
  const data = await loc('#gx-veri').evaluate(e => JSON.parse(e.textContent));
  const tasks = [...new Map(data.gorevler.map(t => [JSON.stringify([t.proje,t.kimlik]),t])).values()];
  const group = key => loc('[data-filtre="' + key + '"]');
  const open = async key => {
    // Kapanış sürerken grup görünse bile artık etkileşim almaz.
    const toggle = loc('#gx-ac');
    if (await toggle.isVisible()) {
      if (await toggle.getAttribute('aria-expanded') === 'false') await activate(toggle);
      assert.equal(await toggle.getAttribute('aria-expanded'), 'true');
    }
    await activate(group(key).locator('summary'));
    await group(key).locator('[data-filtre-panel]').waitFor();
    await checkDividers(page);
  };
  const total = async () => Number((await loc('#gx-adet').innerText()).replace(/\D/g,''));
  const name = t => t.hesap || 'Belirtilmedi';
  const account = group('hesap');
  const list = account.locator('label:has(input[type=checkbox])');
  const check = async rows => {
    const counts = await list.evaluateAll(labels => labels.map(label => [
      label.querySelector('[data-filtre-ad]').textContent,
      Number(label.querySelector('[data-filtre-sayi]').textContent.replace(/\D/g,'')),
    ]));
    assert.equal(counts.length, new Set(tasks.map(name)).size);
    for (const [text,n] of counts) assert.equal(n, rows.filter(t => name(t) === text).length);
  };
  const status = group('durum');
  await open('durum');
  for (const fraction of [0, .5, 1]) await kaydirmaYonu(status, fraction);
  await status.locator('[data-filtre-ara]').fill('bulunmayan-arama-0000');
  await kaydirmaYonu(status, 0);
  await activate(status.locator('[data-filtre-kapat]'));
  await open('hesap');
  await kaydirmaYonu(account, 0);
  await check(tasks);
  await save('hesap');
  const search = account.locator('[data-filtre-ara]');
  await search.fill('bulunmayan-arama-0000');
  assert.equal(await list.locator('input:visible').count(),0);
  assert.equal(await total(), tasks.length);
  await search.fill('');
  const first = list.filter({has:loc('input:enabled')}).first();
  const selected = await first.locator('[data-filtre-ad]').textContent();
  await activate(first);
  await check(tasks);
  const matching = tasks.filter(t => name(t) === selected);
  assert.equal(await total(), matching.length);
  await save('secili');
  if (await list.count() > 1) {
    const second = list.nth(1);
    const other = await second.locator('[data-filtre-ad]').textContent();
    await activate(second);
    assert.equal(await total(), matching.length + tasks.filter(t => name(t) === other).length);
    await check(tasks);
    await activate(second);
    assert.equal(await total(), matching.length);
  }
  await activate(account.locator('[data-filtre-goster]'));
  await account.locator('[data-filtre-panel]').waitFor({state:'hidden'});
  await open('proje');
  const project = matching[0].proje;
  await activate(group('proje').getByText(project,{exact:true}));
  await activate(group('proje').locator('[data-filtre-goster]'));
  await open('hesap');
  const subset = tasks.filter(t => t.proje === project);
  await check(subset);
  assert.equal(await total(), subset.filter(t => name(t) === selected).length);
  await activate(account.locator('[data-filtre-temizle]'));
  assert.equal(await total(), subset.length);
  assert.equal(await list.locator('input:checked').count(),0);
  await page.keyboard.press('Escape');
  await account.locator('[data-filtre-panel]').waitFor({state:'hidden'});
  assert.equal(await loc('#gx-etiketler button').count(),1);
  await activate(loc('#sekme-pivot'));
  const all = loc('#gx-pivot-table [data-pivot-row=""][data-pivot-col=""]');
  await all.waitFor();
  assert.equal(Number((await all.innerText()).replace(/\D/g,'')),subset.length);
  await revealFilters(page);
  await activate(loc('#gx-temizle'));
  assert.equal(await total(),tasks.length);
  const code = tasks[0].kimlik;
  await loc('#gorev-ara').fill(code);
  await open('hesap');
  const contains = value => String(value).toLocaleLowerCase('tr').replace(/ı/g,'i');
  await check(tasks.filter(t => contains([t.kimlik,t.baslik,t.yayin,t.proje].join(' ')).includes(contains(code))));
  await activate(account.locator('[data-filtre-kapat]'));
  assert.ok(await account.locator('summary').evaluate(e => e === document.activeElement));
  await activate(loc('#gx-temizle'));
}

// Serve two snapshots in the test tab only. The second one has no active work.
export async function changedTasks(page, url, save = async () => {}) {
  const el = selector => page.locator(selector);
  const query = () => new URL(page.url()).searchParams;
  const original = await page.request.get(url);
  const html = await original.text();
  const marker = /(<script type="application\/json" id="gx-veri">)(.+?)(<\/script>)/s;
  const data = JSON.parse(html.match(marker)[2]);
  const task = data.gorevler[0];
  const other = data.gorevler.find(t => t.kimlik !== task.kimlik);
  assert.ok(other);
  task.durum = 'engelli';
  task.plane_durum = 'Engelli';
  task.hesap = 'Claude 01';
  task.kuyruk = 'Kuyruk 1';
  const queue = task.proje + ' Queue 1';
  data.filterOptions = {account:[task.hesap], queue:[task.proje + ' ' + task.kuyruk]};
  data.gorevler = [task, {...other, durum:'sirada', hesap:'', kuyruk:''}];
  const root = new URL('/', url);
  const matches = u => u.origin === root.origin && u.pathname === root.pathname;
  const fixture = route => route.fulfill({
    status:200, contentType:'text/html; charset=utf-8',
    body:html.replace(marker, (_, start, json, end) =>
      start + JSON.stringify(data).replaceAll('<', '\\u003c') + end),
  });
  await page.route(matches, fixture);
  try {
    const links = [];
    for (const [key, value] of [['account',task.hesap], ['queue',queue], ['status','blocked']]) {
      await page.goto(root.href + '?' + new URLSearchParams({view:'list', [key]:value}));
      assert.equal(await el('#gx-liste [data-gorev]').count(), 1);
      links.push([key, value, page.url()]);
    }
    await el('#gx-liste [data-gorev]').click();
    const href = page.url();
    Object.assign(task, {durum:'sirada', plane_durum:'Todo', hesap:'', kuyruk:''});
    await page.goto(href);
    await el('#gx-ayrinti[open]').waitFor();
    assert.equal(await el('#gx-ayrinti-kod').textContent(), task.kimlik);
    assert.match(await el('#gx-ayrinti').innerText(), /Bu görev seçili filtrelere uymuyor\./);
    await save('changed');
    await el('#gx-ayrinti-kapat').click();
    assert.equal(query().get('status'), 'blocked');
    for (const [key, value, link] of links) {
      await page.goto(link);
      assert.equal(query().get(key), value);
      assert.equal(await el('#gx-liste [data-gorev]').count(), 0);
      await save('empty-' + key);
      await revealFilters(page);
      await el('#gx-etiketler [data-kaldir]').click();
      assert.equal(query().get(key), null);
      assert.equal(await el('#gx-liste [data-gorev]').count(), 2);
    }
  } finally {
    await page.unroute(matches, fixture);
  }
}

export async function pivotHistory(page, url) {
  const el = selector => page.locator(selector);
  const menu = () => new URL(page.url()).searchParams.get('pivotMenu');
  await page.goto(new URL('/?view=pivot&row=product&column=status', url).href);
  for (const [axis, id] of [['row','row'], ['column','col']]) {
    await el('#gx-pivot-' + id).click();
    assert.equal(menu(), axis);
    await el('[name="pivot-' + id + '"]:checked + span').click();
    assert.equal(menu(), null);
    await page.goBack();
    const open = el('[data-axis=' + axis + '][open]');
    await open.waitFor();
    assert.equal(menu(), axis);
    await page.goForward();
    await open.waitFor({state:'detached'});
    assert.equal(menu(), null);
  }
}

// Open the copied address without relying on the original history entry.
export async function addresses(page, url, save = async () => {}) {
  const el = selector => page.locator(selector);
  const params = () => new URL(page.url()).searchParams;
  const check = expected => {
    for (const [key, value] of Object.entries(expected)) {
      assert.equal(params().get(key), value, key + ' ' + page.url());
    }
  };
  const copy = async () => {
    const href = page.url();
    await page.goto('about:blank');
    await page.goto(href);
  };
  await page.goto(url);
  check({view:'calendar', period:'month'});
  await el('[data-mod=hafta]').click();
  check({period:'week'});
  await el('[data-mod=gun]').click();
  check({period:'day', returnPeriod:'week', metric:'completed'});
  const date = params().get('date');
  assert.match(date, /^\d{4}-\d{2}-\d{2}$/);
  await copy();
  check({date, period:'day'});
  assert.equal(await el('[data-mod=gun]').getAttribute('aria-pressed'), 'true');
  await el('#sekme-liste').click();
  check({view:'list', period:null, date:null});
  const productFilter = el('[data-filtre=proje]');
  if (await productFilter.isVisible()) {
    await productFilter.locator('summary').click();
    check({filter:'product'});
    await el('#gx-liste h2').click({position:{x:15, y:10}});
    check({filter:null});
    await page.goBack();
    await productFilter.locator('[data-filtre-panel][open]').waitFor();
    check({filter:'product'});
    await page.goForward();
    await productFilter.locator('[data-filtre-panel]').waitFor({state:'hidden'});
    check({filter:null});
  }
  const menu = el('#gx-liste .gx-sira-ac');
  if (await menu.isVisible()) {
    await menu.click();
    check({sortMenu:'open'});
  }
  await el('#gx-liste [data-sirala=proje]').click();
  check({sort:'product', direction:'asc', sortMenu:null});
  const next = el('#gx-liste [data-liste="30"]');
  if (await next.isVisible() && await next.isEnabled()) {
    await next.click();
    check({page:'2'});
  }
  const card = el('#gx-liste [data-gorev]:visible').first();
  const task = await card.getAttribute('data-gorev');
  const taskProduct = await card.getAttribute('data-gorev-urun');
  await card.click();
  check({task, taskProduct});
  await page.goBack();
  await el('#gx-ayrinti').waitFor({state:'hidden'});
  check({task:null, taskProduct:null, view:'list'});
  await page.goForward();
  await el('#gx-ayrinti[open]').waitFor();
  check({task, taskProduct});
  await copy();
  await el('#gx-ayrinti[open]').waitFor();
  assert.equal(await el('#gx-ayrinti-kod').textContent(), task);
  await save('task');
  await el('#gx-ayrinti-kapat').click();
  await el('#gx-ayrinti').waitFor({state:'hidden'});
  check({task:null, taskProduct:null});
  const query = 'İş & plan + #1';
  await el('#gorev-ara').fill(query);
  await page.waitForFunction(term => new URL(location.href).searchParams.get('search') === term, query);
  await copy();
  assert.equal(await el('#gorev-ara').inputValue(), query);
  await page.goto(new URL('/?view=list&status=blocked&status=queued&status=blocked&bad=value', url).href);
  assert.deepEqual(params().getAll('status'), ['blocked','queued']);
  check({bad:null});
  await el('#sekme-kanban').click();
  check({view:'kanban'});
  const lane = el('button[data-pano=engel]');
  if (await el('#gx-kanban .gx-sutun:visible').count() === 1) await revealFilters(page);
  if (await lane.isVisible()) {
    await lane.click();
    check({lane:'blocked'});
  }
  await save('kanban');
  await page.goto(new URL('/?view=pivot&row=product&column=status', url).href);
  await el('#gx-pivot-table [data-pivot-row=""][data-pivot-col=""]').click();
  check({row:'product', column:'status', rowValue:'all', columnValue:'all'});
  await copy();
  await el('#gx-pivot-detail [data-gorev]').first().waitFor();
  await el('#sekme-genel').click();
  check({view:'overview', row:null, column:null, rowValue:null, columnValue:null});
  await el('#gx-toplam .hiz-gecmisi > summary').click();
  await page.waitForFunction(() => new URL(location.href).searchParams.get('details') === 'hours');
  await copy();
  await el('#gx-toplam .hiz-gecmisi[open]').waitFor();
  await save('overview');
  await el('#sekme-kuyruk').click();
  check({view:'queues', details:null});
  await el('#gx-kuyruk[data-yuklendi]').waitFor();
  await el('#yenileme').click();
  check({refresh:'paused'});
  await page.reload();
  assert.equal(await el('#yenileme').getAttribute('aria-pressed'), 'true');
  await el('#yenileme').click();
  check({refresh:null});
  await page.goto(new URL('/?view=calendar&date=2026-02-31&task=invalid&filter=invalid&page=-2', url).href);
  assert.notEqual(params().get('date'), '2026-02-31');
  check({task:null, filter:null, page:null});
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [url, motor = 'chromium'] = process.argv.slice(2);
  assert.ok(url && ['chromium', 'firefox', 'webkit'].includes(motor));
  const browser = await createRequire(import.meta.url)('playwright')[motor].launch();
  try {
    for (const width of [320, 360, 375, 390, 740, 820, 1366]) {
      const page = await browser.newPage({
        viewport: {width, height: width === 740 ? 350 : 860},
        hasTouch: width <= 820, reducedMotion: width === 320 ? 'reduce' : 'no-preference',
      });
      await page.goto(url);
      await page.evaluate(() => document.fonts.ready);
      await denetle(page);
      await pivot(page, url);
      await filtre(page, url);
      await addresses(page, url);
      await kanbanFilters(page, url);
      console.log(motor, width, 'pass');
      await page.close();
    }
    const hybrid = await browser.newPage({hasTouch: true});
    await changedTasks(hybrid, url);
    await pivotHistory(hybrid, url);
    await dagitim(hybrid, url);
    await hybrid.close();
    const mouse = await browser.newPage();
    await vurgu(mouse, url);
    await mouse.close();
    const refresh = await browser.newPage({viewport:{width:320,height:760}});
    await yenileme(refresh, url);
    await refresh.close();
  } finally {
    await browser.close();
  }
}

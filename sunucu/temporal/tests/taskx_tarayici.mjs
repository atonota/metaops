// Use an existing Playwright BrowserContext. No credentials or fixture data in the repository.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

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
  const alan = await loc('#gx-veri').evaluate(n => JSON.parse(n.textContent));
  const bugun = alan.bugun;
  const gun = '[data-gun][aria-current="date"]';
  const deger = (k, selector = gun) => loc(selector + ' [data-olcu="' + k + '"]').first().getAttribute('data-sayi');
  const etkin = k => loc('[data-sayfa="' + k + '"]').getAttribute('aria-selected');
  async function gununGruplari(mod) {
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
  assert.equal(await page.getByRole('tab').count(), 5);
  assert.equal(await etkin('takvim'), 'true');
  assert.equal(await loc('[data-mod="ay"]').getAttribute('aria-pressed'), 'true');
  assert.equal(await loc(gun).getAttribute('data-gun'), bugun);
  for (const key of ['Eklenen', 'Biten', 'Kalan']) assert.ok((await loc(gun).innerText()).includes(key));
  const acik = alan.gorevler.filter(g => !g.kapali);
  assert.equal(Number(await deger('kalan')), acik.length);
  assert.equal(Number(await deger('eklenen')), alan.gorevler.filter(g => g.eklenen === bugun).length);
  assert.equal(Number(await deger('biten')), alan.gorevler.filter(g => g.biten.includes(bugun)).length);
  await gorunum('ay');
  await gununGruplari('ay');
  await tap('[data-adim="-1"]');
  assert.equal(await loc(gun).count(), 0);
  await tap('[data-adim="0"]');
  await tap('[data-mod="hafta"]');
  assert.equal(await loc('[data-mod="hafta"]').getAttribute('aria-pressed'), 'true');
  await gorunum('hafta');
  await gununGruplari('hafta');
  await tap(gun + ' .gx-gun-ac');
  assert.equal(await loc('[data-mod="gun"]').getAttribute('aria-pressed'), 'true');
  await gorunum('gun');
  await tap('button[data-olcu="kalan"]');
  await tap('#gx-don');
  assert.equal(await loc('[data-mod="hafta"]').getAttribute('aria-pressed'), 'true');
  await tap('[data-mod="ay"]');
  const proje = loc('[data-filtre="proje"]');
  if (!await proje.isVisible()) await tap('#gx-ac');
  assert.equal(await loc('[data-filtre]').count(), 6);
  await tap('[data-filtre="proje"] summary');
  const secim = proje.locator('label').first();
  const ad = (await secim.innerText()).trim();
  await secim.click();
  await gorunum('filtre');
  if (await proje.evaluate(x => x.open)) await tap('[data-filtre="proje"] summary');
  assert.equal(Number(await deger('kalan')), acik.filter(t => t.proje === ad).length);
  await tap('#gx-temizle');
  assert.equal(Number(await deger('kalan')), acik.length);
  await tap('#sekme-kanban');
  assert.equal(await etkin('kanban'), 'true');
  await gorunum('kanban');
  await tap('#sekme-liste');
  assert.equal(await etkin('liste'), 'true');
  await gorunum('liste');
  const kod = alan.gorevler[0].kimlik;
  await loc('#gorev-ara').fill('arama-bulunamayacak-000000');
  assert.equal(await loc('#gx-liste tbody tr').count(), 0);
  await loc('#gorev-ara').fill(kod);
  await loc('#gx-liste tbody tr').first().waitFor();
  await loc('#gx-liste .gx-kayit summary').first().click();
  await gorunum('ayrinti');
  await page.reload({waitUntil:'load'});
  assert.equal(await etkin('liste'), 'true');
  assert.equal(await loc('#gorev-ara').inputValue(), kod);
  await tap('#gx-temizle');
  await tap('#sekme-genel');
  await gorunum('genel');
  await tap('#sekme-kuyruk');
  await gorunum('kuyruk');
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
      curve: css.transitionTimingFunction, duration: parseFloat(css.transitionDuration),
      reduced: matchMedia('(prefers-reduced-motion: reduce)').matches,
    };
  });
  assert.equal(odak.id, 'sekme-kanban');
  assert.equal(odak.outline, 'none');
  assert.match(odak.shadow, /inset/);
  assert.match(odak.curve, /cubic-bezier\(0\.65, 0, 0\.35, 1\)/);
  assert.ok(odak.reduced ? odak.duration <= .001 : odak.duration > 0);
  await gorunum('odak');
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
      console.log(motor, width, 'pass');
      await page.close();
    }
  } finally {
    await browser.close();
  }
}

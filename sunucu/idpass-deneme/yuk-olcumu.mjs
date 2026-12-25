// IP-S01 yük ölçümü. Deneme ortamında çalışır, canlıya istek atmaz.
// Her işçi döngüde iki istek yapar: giriş sayfası (auth ucu) ve belirteç ucu (parola ile giriş).
// Kullanım: node yuk-olcumu.mjs  (ortam: DENEME_KULLANICI, DENEME_PAROLA, SURE_SN, ISCI, HEDEF_HIZ)
const TABAN = process.env.TABAN ?? 'http://127.0.0.1:18190/realms/platform';
const DIS = process.env.DIS_ADRES ?? 'https://b3d.tail943ef4.ts.net:8447';
const SURE = Number(process.env.SURE_SN ?? 600) * 1000;
const ISCI = Number(process.env.ISCI ?? 50);
const HIZ = Number(process.env.HEDEF_HIZ ?? 10); // saniyedeki giriş hedefi
const kullanici = process.env.DENEME_KULLANICI, parola = process.env.DENEME_PAROLA;
if (!kullanici || !parola) throw new Error('DENEME_KULLANICI ve DENEME_PAROLA gerekli');
// account-console istemcisi PKCE ister ve yalnız S256 yöntemini kabul eder.
import { createHash } from 'node:crypto';
const dogrulayici = 'yuk-olcumu-dogrulayici-' + 'x'.repeat(40);
const meydan = createHash('sha256').update(dogrulayici).digest('base64url');
const authUrl = `${TABAN}/protocol/openid-connect/auth?client_id=account-console&response_type=code&scope=openid` +
  `&redirect_uri=${encodeURIComponent(DIS + '/realms/platform/account/')}&state=yuk&code_challenge=${meydan}&code_challenge_method=S256`;
let sayfaHatasi = 0;
// HESAP_SAYISI > 1 ise her işçi kendi hesabını kullanır: yuk1@deneme.test, yuk2@deneme.test ...
// Tek hesapla bütün girişler aynı kullanıcı kaydında sıraya girer. Bu, ölçümü bozar.
const HESAP = Number(process.env.HESAP_SAYISI ?? 1);
const govdeOf = (i) => new URLSearchParams({ grant_type: 'password', client_id: 'admin-cli',
  username: HESAP > 1 ? `yuk${(i % HESAP) + 1}@deneme.test` : kullanici, password: parola }).toString();
const sayfa = [], belirtec = [];
let istek = 0, sunucuHatasi = 0, basarili = 0, aktif = 0, enCokAktif = 0;
async function olc(dizi, fn) {
  const t = performance.now();
  istek++;
  try {
    const r = await fn();
    await r.arrayBuffer();
    dizi.push(performance.now() - t);
    if (r.status >= 500) sunucuHatasi++;
    return r.status;
  } catch { sunucuHatasi++; dizi.push(performance.now() - t); return 0; }
}
const bitis = Date.now() + SURE;
const aralik = (ISCI / HIZ) * 1000; // her işçinin bir giriş döngüsü
async function isci(i) {
  await new Promise((r) => setTimeout(r, (i * aralik) / ISCI));
  while (Date.now() < bitis) {
    const bas = Date.now();
    aktif++; enCokAktif = Math.max(enCokAktif, aktif);
    const ps = await olc(sayfa, () => fetch(authUrl, { signal: AbortSignal.timeout(10000) }));
    if (ps !== 200) sayfaHatasi++;
    const s = await olc(belirtec, () => fetch(`${TABAN}/protocol/openid-connect/token`, {
      method: 'POST', headers: { 'content-type': 'application/x-www-form-urlencoded' }, body: govdeOf(i), signal: AbortSignal.timeout(10000) }));
    if (s === 200) basarili++;
    aktif--;
    const bekle = aralik - (Date.now() - bas);
    if (bekle > 0) await new Promise((r) => setTimeout(r, bekle));
  }
}
const p = (d, q) => { const s = [...d].sort((a, b) => a - b); return Math.round(s[Math.min(s.length - 1, Math.floor(q * s.length))]); };
const t0 = Date.now();
await Promise.all(Array.from({ length: ISCI }, (_, i) => isci(i)));
const sn = (Date.now() - t0) / 1000;
console.log(JSON.stringify({
  sure_sn: Math.round(sn), isci: ISCI, en_cok_eszamanli_giris: enCokAktif, istek, basarili_giris: basarili,
  saniyedeki_giris: +(basarili / sn).toFixed(2), sunucu_hatasi: sunucuHatasi, giris_sayfasi_200_olmayan: sayfaHatasi,
  hata_orani_yuzde: +((sunucuHatasi / istek) * 100).toFixed(3),
  giris_sayfasi_ms: { p50: p(sayfa, 0.5), p95: p(sayfa, 0.95), p99: p(sayfa, 0.99) },
  belirtec_ucu_ms: { p50: p(belirtec, 0.5), p95: p(belirtec, 0.95), p99: p(belirtec, 0.99) },
}, null, 1));

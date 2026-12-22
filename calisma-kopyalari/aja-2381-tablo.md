# Birleşmemiş 117 çalışma kopyası: AJA-2381 tablosu

Bu belge frappesetup deposunun 117 çalışma kopyasını tek tek sınıflar.
Liste 28 Kasım 2026 Cumartesi günü çıkarıldı.
Denetim 22 Aralık 2026 Salı günü yapıldı.

Müşterinin kararı şudur: "Güvenli merge için öncelik ver ve sonra sil."

## Özet

Her satırın sonucu üç değerden biridir:

- Dalın bütün dosyaları aynı içerikle yeni depodaysa sonuç "taşındı" olur.
- Dalın işi başka yerde zaten varsa sonuç "gereksiz" olur.
- Dalın bazı dosyaları hiçbir yeni depoda yoksa sonuç "PR gerekli" olur.

Sayılar şöyledir:

| Sonuç | Bu işte kaldırıldı | Önceden kaldırılmıştı | Duruyor | Toplam |
|---|---|---|---|---|
| taşındı | 5 | 12 | 0 | 17 |
| gereksiz | 16 | 56 | 0 | 72 |
| PR gerekli | 0 | 18 | 10 | 28 |
| Toplam | 21 | 86 | 10 | 117 |

## Neler yapıldı

1. Bu işte 21 çalışma kopyası kaldırıldı.
2. Kaldırma için `git worktree remove` kullanıldı. `--force` kullanılmadı.
3. Hiçbir dal silinmedi. Kaldırılan 21 kopyanın dalı aynı commit'te duruyor.
4. Kaldırılan kopyaların hiçbirinde kaydedilmemiş değişiklik yoktu. Bu yüzden yedek gerekmedi.
5. 86 kopya bu işten önce kaldırılmıştı. Bu kopyaları kimin kaldırdığı kayıtta yok.
6. "PR gerekli" olan 10 kopya yerinde bırakıldı.

## Sınıflama nasıl yapıldı

Bir ajan her dal için şu adımları uyguladı:

1. Ajan dalın ucunu buldu. Dal yoksa listedeki commit'i kullandı.
2. Ajan `origin/backend` ve `origin/main` dallarında olmayan commit'leri saydı.
3. Bu sayı sıfırsa sonuç "gereksiz" oldu. Commit'lerin hepsi GitHub'da duruyor.
4. Ajan dalın değiştirdiği dosyaları buldu.
5. Ajan her dosyanın içeriğini yeni depolarda aradı.
6. Yeni depolar şunlardır: `atonota/corecore`, `metafrappe/frontend`, `atonota-web` ve `safeboard`.
7. Bütün dosyalar aynı içerikle bulunduysa sonuç "taşındı" oldu.
8. Bulunmayan her dosyanın hedef depoda daha yeni sürümü varsa sonuç "gereksiz" oldu.
9. Kalan dallarda sonuç "PR gerekli" oldu.

`backend/` altındaki dosyalar `atonota/corecore` deposunda aranır. Örneğin `backend/apps/x.py` dosyası corecore içinde `apps/x.py` olarak aranır.
Diğer dosyalar frappesetup deposunun `origin/main` dalında aranır.

## Sınırlar

- Dosya karşılaştırması içeriğe bakar. Kodun anlamına bakmaz.
- "Daha yeni sürüm var" sonucu, dalın değişikliğinin hedefe girdiğini kanıtlamaz. Dal yerinde durduğu için iş kaybolmaz.
- "PR gerekli" olan 28 dal için PR açılmadı. Bu dalların işinin hâlâ gerekli olduğuna takım karar vermelidir.
- Örneğin `packages/press-ai` paketi ve `press_tr` içindeki `fixture_cleanup.py` yeni depolarda yok.
- Bu dallar için PR açılırsa kopya, PR `main` dalına birleştikten sonra kaldırılır.

## Kaldırılan kopyayı geri açma

Kaldırılan bir kopya gerekirse frappesetup klasöründe şu komutu çalıştırın:

```bash
git worktree add <klasör> <dal>
```

## Tablo

| Sıra | Klasör | Dal | Commit | Sonuç | Neden | Kopya |
|---|---|---|---|---|---|---|
| 1 | `/private/tmp/g128r6` | dalsız | `7ad8a607` | gereksiz | Commit'lerin hepsi GitHub'daki frappesetup dallarında var. | önceden kaldırılmıştı |
| 2 | `/private/tmp/g128r6f` | dalsız | `a275f1ea` | gereksiz | Commit'lerin hepsi GitHub'daki frappesetup dallarında var. | önceden kaldırılmıştı |
| 3 | `/private/tmp/rv526` | dalsız | `9882a4de` | gereksiz | Commit'lerin hepsi GitHub'daki frappesetup dallarında var. | önceden kaldırılmıştı |
| 4 | `~/.config/frappesetup-pr/worktrees/27-kasim-1` | `yayin/27-kasim-1` | `d0a31b2b` | gereksiz | 207 dosya aynı içerikle yeni depoda var. Kalan 40 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 5 | `~/.config/frappesetup-pr/worktrees/aja1015` | `pc/aja1015-g138-semgrep` | `9aa0b878` | gereksiz | 15 dosya aynı içerikle yeni depoda var. Kalan 5 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 6 | `~/.config/frappesetup-pr/worktrees/aja1027` | `pc/aja1027-bandit-test` | `a776e900` | gereksiz | 23 dosya aynı içerikle yeni depoda var. Kalan 7 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 7 | `~/.config/frappesetup-pr/worktrees/aja1029` | `pc/aja1029-recovery-rebuild` | `d8fa2b94` | gereksiz | 28 dosya aynı içerikle yeni depoda var. Kalan 1 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 8 | `~/.config/frappesetup-pr/worktrees/aja1137` | `pc/aja1137-semgrep-ozet` | `b2cce6c9` | gereksiz | 28 dosya aynı içerikle yeni depoda var. Kalan 2 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 9 | `~/.config/frappesetup-pr/worktrees/aja427` | `pc/aja420-anahtar-silme` | `f695b01a` | gereksiz | 20 dosya aynı içerikle yeni depoda var. Kalan 9 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 10 | `~/.config/frappesetup-pr/worktrees/aja521` | `pc/g128-source-ledger` | `bdc51de8` | gereksiz | Commit'lerin hepsi GitHub'daki frappesetup dallarında var. | önceden kaldırılmıştı |
| 11 | `~/.config/frappesetup-pr/worktrees/aja530` | `pc/g121-surface-matrix-evidence` | `029e06ac` | gereksiz | 7 dosya aynı içerikle yeni depoda var. Kalan 3 dosyanın daha yeni sürümü hedef depoda var. | bu işte kaldırıldı |
| 12 | `~/.config/frappesetup-pr/worktrees/aja532` | `pc/g85-ai-permission-evidence` | `9f641023` | taşındı | 1 dosyanın hepsi aynı içerikle yeni depoda var. | bu işte kaldırıldı |
| 13 | `~/.config/frappesetup-pr/worktrees/aja544` | `pc/g11-test-hardening` | `e9025520` | gereksiz | 1 dosya aynı içerikle yeni depoda var. Kalan 2 dosyanın daha yeni sürümü hedef depoda var. | bu işte kaldırıldı |
| 14 | `~/.config/frappesetup-pr/worktrees/aja545` | `pc/g11-requirement-text` | `8589fa48` | gereksiz | 0 dosya aynı içerikle yeni depoda var. Kalan 2 dosyanın daha yeni sürümü hedef depoda var. | bu işte kaldırıldı |
| 15 | `~/.config/frappesetup-pr/worktrees/aja556` | `pc/g81-evidence-notes` | `f3ac844c` | gereksiz | 0 dosya aynı içerikle yeni depoda var. Kalan 1 dosyanın daha yeni sürümü hedef depoda var. | bu işte kaldırıldı |
| 16 | `~/.config/frappesetup-pr/worktrees/aja560` | `pc/g7-g8-press-cleanup` | `3d714e01` | PR gerekli | Şu dosyalar yeni depolarda yok: `fixture_cleanup.py`, `test_fixture_cleanup.py`, `press-fixture-cleanup.md`. PR açılmadı. | önceden kaldırılmıştı |
| 17 | `~/.config/frappesetup-pr/worktrees/aja572` | `pc/g121-list-tests` | `554c71d4` | gereksiz | 7 dosya aynı içerikle yeni depoda var. Kalan 3 dosyanın daha yeni sürümü hedef depoda var. | bu işte kaldırıldı |
| 18 | `~/.config/frappesetup-pr/worktrees/aja575` | `pc/g9-g10-pricing` | `6c51271c` | PR gerekli | Şu dosyalar yeni depolarda yok: `fixture_cleanup.py`, `plan_stubs.py`, `test_fixture_cleanup.py` ve 3 dosya daha. PR açılmadı. | önceden kaldırılmıştı |
| 19 | `~/.config/frappesetup-pr/worktrees/aja579` | `pc/g118-license-files` | `7a7a206d` | PR gerekli | Şu dosyalar yeni depolarda yok: `LICENSE-CONTENT`. PR açılmadı. | duruyor |
| 20 | `~/.config/frappesetup-pr/worktrees/aja581` | `pc/g9-g10-limits-try` | `95894d69` | PR gerekli | Şu dosyalar yeni depolarda yok: `fixture_cleanup.py`, `plan_stubs.py`, `test_fixture_cleanup.py` ve 3 dosya daha. PR açılmadı. | önceden kaldırılmıştı |
| 21 | `~/.config/frappesetup-pr/worktrees/aja585` | `pc/g166-paid-plan` | `48e0f90a` | gereksiz | 13 dosya aynı içerikle yeni depoda var. Kalan 4 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 22 | `~/.config/frappesetup-pr/worktrees/aja597` | `pc/g10-kur-denetimi` | `2e7b172d` | PR gerekli | Şu dosyalar yeni depolarda yok: `fixture_cleanup.py`, `plan_stubs.py`, `test_fixture_cleanup.py` ve 3 dosya daha. PR açılmadı. | duruyor |
| 23 | `~/.config/frappesetup-pr/worktrees/aja601` | `pc/g8-team-tier-conditions` | `596e48ee` | PR gerekli | Şu dosyalar yeni depolarda yok: `test_fixture_cleanup.py`. PR açılmadı. | duruyor |
| 24 | `~/.config/frappesetup-pr/worktrees/backend-13` | `yayin/backend-13` | `fe2ee408` | gereksiz | 19 dosya aynı içerikle yeni depoda var. Kalan 6 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 25 | `~/.config/frappesetup-pr/worktrees/backend-15` | `yayin/backend-15` | `f9b85f1e` | gereksiz | 63 dosya aynı içerikle yeni depoda var. Kalan 22 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 26 | `~/.config/frappesetup-pr/worktrees/backend-16` | `yayin/backend-16` | `51c25b8c` | gereksiz | 83 dosya aynı içerikle yeni depoda var. Kalan 47 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 27 | `~/.config/frappesetup-pr/worktrees/backend-17` | `yayin/backend-17` | `3a35ded1` | gereksiz | 95 dosya aynı içerikle yeni depoda var. Kalan 57 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 28 | `~/.config/frappesetup-pr/worktrees/backend-19` | `yayin/backend-19` | `5472c524` | gereksiz | 54 dosya aynı içerikle yeni depoda var. Kalan 3 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 29 | `~/.config/frappesetup-pr/worktrees/backend-19b` | `yayin/backend-19b` | `82cc6607` | gereksiz | 54 dosya aynı içerikle yeni depoda var. Kalan 3 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 30 | `~/.config/frappesetup-pr/worktrees/backend-19c` | `yayin/backend-19c` | `bbd87686` | gereksiz | 54 dosya aynı içerikle yeni depoda var. Kalan 12 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 31 | `~/.config/frappesetup-pr/worktrees/backend-20` | `yayin/backend-20` | `60eaac02` | taşındı | 21 dosyanın hepsi aynı içerikle yeni depoda var. | önceden kaldırılmıştı |
| 32 | `~/.config/frappesetup-pr/worktrees/backend-20261126b` | `yayin/backend-20261126b` | `b9cd6bf2` | gereksiz | 24 dosya aynı içerikle yeni depoda var. Kalan 4 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 33 | `~/.config/frappesetup-pr/worktrees/backend-23` | `yayin/backend-23` | `2fbffcc0` | gereksiz | 1 dosya aynı içerikle yeni depoda var. Kalan 7 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 34 | `~/.config/frappesetup-pr/worktrees/backend-mvp` | `yayin/backend-mvp` | `fba277f8` | PR gerekli | Şu dosyalar yeni depolarda yok: `KARARLAR.md`, `frappe-python-standartlari.md`, `handoffs.md`. PR açılmadı. | önceden kaldırılmıştı |
| 35 | `~/.config/frappesetup-pr/worktrees/backend-mvp-3` | `yayin/backend-mvp-3` | `d17b6736` | PR gerekli | Şu dosyalar yeni depolarda yok: `KARARLAR.md`, `frappe-python-standartlari.md`, `handoffs.md`. PR açılmadı. | önceden kaldırılmıştı |
| 36 | `~/.config/frappesetup-pr/worktrees/g40-g41-g155-press-tr` | `yayin/g40-g41-g155-press-tr` | `6c4484a0` | taşındı | 28 dosyanın hepsi aynı içerikle yeni depoda var. | önceden kaldırılmıştı |
| 37 | `~/.config/frappesetup-pr/worktrees/gorsel-16` | `yayin/gorsel-16` | `10be6788` | gereksiz | 83 dosya aynı içerikle yeni depoda var. Kalan 22 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 38 | `~/.config/frappesetup-pr/worktrees/gorsel-16b` | `yayin/gorsel-16b` | `d94de04e` | gereksiz | 83 dosya aynı içerikle yeni depoda var. Kalan 22 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 39 | `~/.config/frappesetup-pr/worktrees/gorsel-17` | `yayin/gorsel-17` | `fee8b8d0` | gereksiz | 83 dosya aynı içerikle yeni depoda var. Kalan 29 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 40 | `~/.paperclip/instances/default/isolated-workspaces/7a5ebc45-2e84-41af-a4ad-8d767b014f19/ecf77f79-8e54-4590-8498-5dee8edc483f/be` | dalsız | `41dfbb1d` | taşındı | 8 dosyanın hepsi aynı içerikle yeni depoda var. | önceden kaldırılmıştı |
| 41 | `~/aja473` | `pc/aja473-hesap-baglama` | `7d758b96` | taşındı | 23 dosyanın hepsi aynı içerikle yeni depoda var. | önceden kaldırılmıştı |
| 42 | `.pane/scratch/aja154-gates` | dalsız | `974a6886` | taşındı | 5 dosyanın hepsi aynı içerikle yeni depoda var. | önceden kaldırılmıştı |
| 43 | `.pane/scratch/aja448-wt` | `pc/ceviri-ve-sure-testi` | `2eb0234c` | gereksiz | 0 dosya aynı içerikle yeni depoda var. Kalan 1 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 44 | `.pane/scratch/qa-aja393` | dalsız | `971c33e0` | gereksiz | Commit'lerin hepsi GitHub'daki frappesetup dallarında var. | önceden kaldırılmıştı |
| 45 | `worktrees/aja1003` | `pc/aja981-ikinci-onay` | `dd51be0c` | gereksiz | 6 dosya aynı içerikle yeni depoda var. Kalan 14 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 46 | `worktrees/aja1038-g138` | `pc/aja1037-g138-baglantilar` | `103fc3a2` | PR gerekli | Şu dosyalar yeni depolarda yok: `aja1038-help-links.md`. PR açılmadı. | önceden kaldırılmıştı |
| 47 | `worktrees/aja1044-g138-yeniden` | `pc/aja1043-g138-yeniden` | `f2b5c821` | PR gerekli | Şu dosyalar yeni depolarda yok: `aja1038-help-links.md`, `aja1044-help-rebuild.md`. PR açılmadı. | önceden kaldırılmıştı |
| 48 | `worktrees/aja1293-koyu-gecis` | `pc/aja1293-koyu-gecis` | `4148572c` | taşındı | 5 dosyanın hepsi aynı içerikle yeni depoda var. | bu işte kaldırıldı |
| 49 | `worktrees/aja1328-liste-siniri` | `pc/aja1312-liste-siniri` | `c460e4c3` | gereksiz | Commit'lerin hepsi GitHub'daki frappesetup dallarında var. | önceden kaldırılmıştı |
| 50 | `worktrees/aja1330` | `pc/aja1312-get-all` | `0211df7e` | gereksiz | Commit'lerin hepsi GitHub'daki frappesetup dallarında var. | önceden kaldırılmıştı |
| 51 | `worktrees/aja1371` | `pc/aja1371-kanit-yayin` | `65cd41e4` | gereksiz | 0 dosya aynı içerikle yeni depoda var. Kalan 1 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 52 | `worktrees/aja1476` | `pc/aja1476-packages-yorum` | `d27bef55` | PR gerekli | Şu dosyalar yeni depolarda yok: `__init__.py`, `app_changes.py`, `app_static.py` ve 26 dosya daha. PR açılmadı. | önceden kaldırılmıştı |
| 53 | `worktrees/aja1497-propr-k62` | `pc/aja1497-propr-k62` | `9c6ab875` | gereksiz | Commit'lerin hepsi GitHub'daki frappesetup dallarında var. | önceden kaldırılmıştı |
| 54 | `worktrees/aja1617-ai-identity` | `pc/aja1617-ai-identity` | `71a2d0bf` | gereksiz | Commit'lerin hepsi GitHub'daki frappesetup dallarında var. | önceden kaldırılmıştı |
| 55 | `worktrees/aja215-kurumsal-saglayici` | `pc/aja215-kurumsal-saglayici` | `860e24cf` | PR gerekli | Şu dosyalar yeni depolarda yok: `plt_enterprise_idp_domain.json`, `test_enterprise_membership.py`, `test_enterprise_rules.py` ve 1 dosya daha. PR açılmadı. | önceden kaldırılmıştı |
| 56 | `worktrees/aja349-sso` | `pc/aja349-sso-membership` | `971c33e0` | gereksiz | Commit'lerin hepsi GitHub'daki frappesetup dallarında var. | önceden kaldırılmıştı |
| 57 | `worktrees/aja831-rol-testleri` | `pc/aja831-rol-testleri` | `9364c70e` | taşındı | 6 dosyanın hepsi aynı içerikle yeni depoda var. | önceden kaldırılmıştı |
| 58 | `worktrees/aja833` | `pc/aja833-bayi-api` | `e86866b7` | gereksiz | 24 dosya aynı içerikle yeni depoda var. Kalan 5 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 59 | `worktrees/aja857-backend-taban` | `pc/aja857-backend-taban` | `088b9863` | PR gerekli | Şu dosyalar yeni depolarda yok: `test_role_profile_seed.py`, `test_role_tenant_admin_with_g62.py`, `role_profiles.py`. PR açılmadı. | önceden kaldırılmıştı |
| 60 | `worktrees/aja894` | `pc/aja857-aja833-birlesik` | `1d102243` | PR gerekli | Şu dosyalar yeni depolarda yok: `test_role_profile_seed.py`, `test_role_tenant_admin_with_g62.py`, `role_profiles.py`. PR açılmadı. | önceden kaldırılmıştı |
| 61 | `worktrees/aja929-test` | dalsız | `4d1bd57f` | gereksiz | 0 dosya aynı içerikle yeni depoda var. Kalan 1 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 62 | `worktrees/aja947-red` | dalsız | `53de037f` | taşındı | 4 dosyanın hepsi aynı içerikle yeni depoda var. | önceden kaldırılmıştı |
| 63 | `worktrees/b9f-note` | `pc/b9f-devir-notu` | `cb885fcd` | PR gerekli | Şu dosyalar yeni depolarda yok: `dns-records.md`, `offsite-backup.md`, `secrets-management.md`. PR açılmadı. | duruyor |
| 64 | `worktrees/g163-kalan` | `pc/g163-kalan` | `27bb77c0` | gereksiz | Commit'lerin hepsi GitHub'daki frappesetup dallarında var. | önceden kaldırılmıştı |
| 65 | `worktrees/g168-asistan-rol` | `pc/g168-asistan-rol` | `1b3fa6c0` | PR gerekli | Şu dosyalar yeni depolarda yok: `panel_roles.py`, `test_panel_roles.py`, `action.yml` ve 11 dosya daha. PR açılmadı. | önceden kaldırılmıştı |
| 66 | `worktrees/handoff-ops-release` | `pc/handoff-ops-release` | `e4f08c04` | gereksiz | Commit'lerin hepsi GitHub'daki frappesetup dallarında var. | önceden kaldırılmıştı |
| 67 | `worktrees/login-devir-notu` | `pc/login-devir-notu` | `4ca91d86` | gereksiz | 0 dosya aynı içerikle yeni depoda var. Kalan 1 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 68 | `worktrees/paperclip-upload-backup` | `pc/upload-backup` | `162d0057` | PR gerekli | Şu dosyalar yeni depolarda yok: `test_upload_backup.py`, `upload_backup.py`, `upload-backup.md`. PR açılmadı. | duruyor |
| 69 | `worktrees/pc-ai-identity` | `pc/ai-identity` | `81580617` | PR gerekli | Şu dosyalar yeni depolarda yok: `INTERFACE.md`, `config.py`, `credentials.py` ve 7 dosya daha. PR açılmadı. | duruyor |
| 70 | `worktrees/pc-ai-service-setup` | `pc/ai-service-setup` | `21c3570b` | gereksiz | 5 dosya aynı içerikle yeni depoda var. Kalan 5 dosyanın daha yeni sürümü hedef depoda var. | bu işte kaldırıldı |
| 71 | `worktrees/pc-ai-tool-guard` | `pc/ai-tool-guard` | `af070774` | PR gerekli | Şu dosyalar yeni depolarda yok: `attacks.json`, `INTERFACE.md`, `attacks.json` ve 4 dosya daha. PR açılmadı. | duruyor |
| 72 | `worktrees/pc-ai-usage-credit` | `pc/ai-usage-credit` | `ca847369` | gereksiz | 15 dosya aynı içerikle yeni depoda var. Kalan 3 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 73 | `worktrees/pc-aja1053-epic-brand` | `pc/aja1053-epic-brand` | `1848bdf7` | gereksiz | 1 dosya aynı içerikle yeni depoda var. Kalan 9 dosyanın daha yeni sürümü hedef depoda var. | bu işte kaldırıldı |
| 74 | `worktrees/pc-aja138-tema-gorsel` | `pc/aja138-tema-gorsel` | `c5c09723` | gereksiz | 24 dosya aynı içerikle yeni depoda var. Kalan 1 dosyanın daha yeni sürümü hedef depoda var. | bu işte kaldırıldı |
| 75 | `worktrees/pc-aja1395-v2` | `pc/aja1387-guvenlik-yonergesi-v2` | `0dcf41ab` | gereksiz | 4 dosya aynı içerikle yeni depoda var. Kalan 2 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 76 | `worktrees/pc-app-module-manifest` | `pc/app-module-manifest` | `ca18a674` | gereksiz | 4 dosya aynı içerikle yeni depoda var. Kalan 4 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 77 | `worktrees/pc-backup-restore` | `pc/backup-restore` | `7c9c1602` | gereksiz | 3 dosya aynı içerikle yeni depoda var. Kalan 6 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 78 | `worktrees/pc-ci-backend-gates` | `pc/ci-backend-gates` | `c51128e4` | PR gerekli | Şu dosyalar yeni depolarda yok: `test_ci_backend_gates.py`. PR açılmadı. | önceden kaldırılmıştı |
| 79 | `worktrees/pc-feature-gates` | `pc/feature-gates` | `b5f6961e` | gereksiz | 4 dosya aynı içerikle yeni depoda var. Kalan 2 dosyanın daha yeni sürümü hedef depoda var. | bu işte kaldırıldı |
| 80 | `worktrees/pc-fixture-cleanup` | `pc/fixture-cleanup` | `225ce211` | PR gerekli | Şu dosyalar yeni depolarda yok: `fixture_cleanup.py`, `test_fixture_cleanup.py`, `press-fixture-cleanup.md`. PR açılmadı. | duruyor |
| 81 | `worktrees/pc-g132-surrogate-id` | `pc/g132-surrogate-id` | `74e95e51` | PR gerekli | Şu dosyalar yeni depolarda yok: `test_record_identity.py`, `platform_core-record-identity.openapi.yaml`, `g132-surrogate-id.md`. PR açılmadı. | duruyor |
| 82 | `worktrees/pc-g90-ai-masking-evidence` | `pc/g90-ai-masking-evidence` | `326248b6` | gereksiz | 0 dosya aynı içerikle yeni depoda var. Kalan 1 dosyanın daha yeni sürümü hedef depoda var. | bu işte kaldırıldı |
| 83 | `worktrees/pc-handoff-dns-backup` | `pc/handoff-dns-backup` | `01e786dc` | gereksiz | Commit'lerin hepsi GitHub'daki frappesetup dallarında var. | önceden kaldırılmıştı |
| 84 | `worktrees/pc-handoff-staging-press` | `pc/handoff-staging-press` | `e788be1f` | gereksiz | Commit'lerin hepsi GitHub'daki frappesetup dallarında var. | önceden kaldırılmıştı |
| 85 | `worktrees/pc-headless-setup-wizard` | `pc/headless-setup-wizard` | `4407f374` | gereksiz | 9 dosya aynı içerikle yeni depoda var. Kalan 1 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 86 | `worktrees/pc-job-status-events` | `pc/job-status-events` | `72d87970` | gereksiz | 32 dosya aynı içerikle yeni depoda var. Kalan 1 dosyanın daha yeni sürümü hedef depoda var. | bu işte kaldırıldı |
| 87 | `worktrees/pc-mcp-oauth-client` | `pc/mcp-oauth-client` | `f60a6fe5` | gereksiz | 3 dosya aynı içerikle yeni depoda var. Kalan 5 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 88 | `worktrees/pc-name-copy-cleanup` | `pc/name-copy-cleanup` | `e83f433d` | gereksiz | 0 dosya aynı içerikle yeni depoda var. Kalan 7 dosyanın daha yeni sürümü hedef depoda var. | bu işte kaldırıldı |
| 89 | `worktrees/pc-operator-identity` | `pc/operator-identity` | `05e9ea8d` | taşındı | 15 dosyanın hepsi aynı içerikle yeni depoda var. | bu işte kaldırıldı |
| 90 | `worktrees/pc-p1-backend-ci` | `pc/p1-backend-ci` | `1a644959` | PR gerekli | Şu dosyalar yeni depolarda yok: `test_backend_ci.py`, `backend-ci.md`. PR açılmadı. | önceden kaldırılmıştı |
| 91 | `worktrees/pc-p1-i18n-pagination-tests` | `pc/p1-i18n-pagination-tests` | `649276da` | taşındı | 12 dosyanın hepsi aynı içerikle yeni depoda var. | bu işte kaldırıldı |
| 92 | `worktrees/pc-p1-identity-tests-calls` | `pc/p1-identity-tests-calls` | `05dfc471` | taşındı | 7 dosyanın hepsi aynı içerikle yeni depoda var. | önceden kaldırılmıştı |
| 93 | `worktrees/pc-p1-identity-tests-press` | `pc/p1-identity-tests-press` | `cf9eb3e0` | taşındı | 4 dosyanın hepsi aynı içerikle yeni depoda var. | önceden kaldırılmıştı |
| 94 | `worktrees/pc-p1-identity-tests-roles` | `pc/p1-identity-tests-roles` | `36833a39` | taşındı | 6 dosyanın hepsi aynı içerikle yeni depoda var. | önceden kaldırılmıştı |
| 95 | `worktrees/pc-p1-identity-tests-ui` | `pc/p1-identity-tests-ui` | `f2179600` | gereksiz | 2 dosya aynı içerikle yeni depoda var. Kalan 2 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 96 | `worktrees/pc-p1-privacy-audit-tests` | `pc/p1-privacy-audit-tests` | `561ad8d9` | PR gerekli | Şu dosyalar yeni depolarda yok: `aja-95-privacy-audit.md`. PR açılmadı. | önceden kaldırılmıştı |
| 97 | `worktrees/pc-p1-session-bootstrap-tests` | `pc/p1-session-bootstrap-tests` | `4a7692a3` | taşındı | 13 dosyanın hepsi aynı içerikle yeni depoda var. | bu işte kaldırıldı |
| 98 | `worktrees/pc-plans-try-pricing` | `pc/plans-try-pricing` | `ae4b11de` | gereksiz | 0 dosya aynı içerikle yeni depoda var. Kalan 6 dosyanın daha yeni sürümü hedef depoda var. | bu işte kaldırıldı |
| 99 | `worktrees/pc-record-sharing` | `pc/record-sharing` | `17b3f8b2` | gereksiz | 16 dosya aynı içerikle yeni depoda var. Kalan 5 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 100 | `worktrees/pc-record-sync` | `pc/record-sync` | `a8de7c41` | gereksiz | 0 dosya aynı içerikle yeni depoda var. Kalan 1 dosyanın daha yeni sürümü hedef depoda var. | bu işte kaldırıldı |
| 101 | `worktrees/pc-safe-fetch` | `pc/safe-fetch` | `ef34b072` | PR gerekli | Şu dosyalar yeni depolarda yok: `document_renderer.py`, `test_document_renderer.py`, `g-146-safe-fetch.md` ve 1 dosya daha. PR açılmadı. | önceden kaldırılmıştı |
| 102 | `worktrees/pc-secure-upload` | `pc/secure-upload` | `2822e635` | PR gerekli | Şu dosyalar yeni depolarda yok: `test_secure_upload.py`, `__init__.py`, `policy.py`. PR açılmadı. | duruyor |
| 103 | `worktrees/pc-source-ledger` | `pc/source-ledger` | `06982325` | gereksiz | 1 dosya aynı içerikle yeni depoda var. Kalan 4 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 104 | `worktrees/pc-support-access-consent` | `pc/support-access-consent` | `a5c5857e` | gereksiz | 8 dosya aynı içerikle yeni depoda var. Kalan 11 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 105 | `worktrees/pc-support-tenant-session` | `pc/support-tenant-session` | `7e44a370` | taşındı | 29 dosyanın hepsi aynı içerikle yeni depoda var. | önceden kaldırılmıştı |
| 106 | `worktrees/pc-theme-screen-tests` | `pc/theme-screen-tests` | `5795dd6b` | gereksiz | 24 dosya aynı içerikle yeni depoda var. Kalan 1 dosyanın daha yeni sürümü hedef depoda var. | bu işte kaldırıldı |
| 107 | `worktrees/pc-theme-screen-tests-qa` | dalsız | `5795dd6b` | gereksiz | 24 dosya aynı içerikle yeni depoda var. Kalan 1 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 108 | `worktrees/pc-tr-email` | `pc/tr-email` | `fc0bfc42` | PR gerekli | Şu dosyalar yeni depolarda yok: `outbound-email-preparation.md`, `test_delivery.py`. PR açılmadı. | önceden kaldırılmıştı |
| 109 | `worktrees/pc-tr-localization` | `pc/tr-localization` | `adb31ec7` | gereksiz | 25 dosya aynı içerikle yeni depoda var. Kalan 15 dosyanın daha yeni sürümü hedef depoda var. | bu işte kaldırıldı |
| 110 | `worktrees/pc-tr-setup-defaults` | `pc/tr-setup-defaults` | `02515ab5` | gereksiz | 2 dosya aynı içerikle yeni depoda var. Kalan 1 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 111 | `worktrees/press-tr/.pane/scratch/e2e-preview` | dalsız | `f099504b` | gereksiz | 362 dosya aynı içerikle yeni depoda var. Kalan 4 dosyanın daha yeni sürümü hedef depoda var. Listede 6 kaydedilmemiş dosya vardı. Kopya bu işten önce kaldırılmıştı. | önceden kaldırılmıştı |
| 112 | `worktrees/qa1004-ikinci-onay` | dalsız | `dd51be0c` | gereksiz | 6 dosya aynı içerikle yeni depoda var. Kalan 14 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 113 | `worktrees/site-karar-farklari` | `site/site-karar-farklari` | `9fbf60ae` | PR gerekli | Şu dosyalar yeni depolarda yok: `INTERFACE.md`, `infrastructure.json`, `jobs-diagnostics.json` ve 3 dosya daha. PR açılmadı. | önceden kaldırılmıştı |
| 114 | `worktrees/site-metin-kirilimi` | `site/site-metin-kirilimi` | `84b19440` | gereksiz | 0 dosya aynı içerikle yeni depoda var. Kalan 8 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 115 | `worktrees/site-tipografi` | `site/site-tipografi` | `b675f664` | gereksiz | 0 dosya aynı içerikle yeni depoda var. Kalan 7 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 116 | `worktrees/yerel-calistirma` | `yerel-calistirma` | `7f134d1d` | gereksiz | 12 dosya aynı içerikle yeni depoda var. Kalan 5 dosyanın daha yeni sürümü hedef depoda var. | önceden kaldırılmıştı |
| 117 | `~/wt/aja878` | `pc/aja878-schema-probe` | `f5401beb` | taşındı | 2 dosyanın hepsi aynı içerikle yeni depoda var. | önceden kaldırılmıştı |

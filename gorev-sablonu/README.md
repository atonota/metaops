# Görev şablonu

`sablon.json` dosyasını kopyalayın. Görev bilgilerini `data` bölümüne yazın.
Şablonun sürümü 0.2.0'dır. `ornek.json` dosyası dolu bir örnek gösterir.

## Her görev için alanlar

| Alan | Ne yazılır? |
| --- | --- |
| `meta` | Görev kimliği, yazım tarihi, yazan kişi ve dil |
| `target` | Görev kayıt sistemi ve kayıt durumu |
| `project`, `repository` | Proje adı ve deponun `sahip/depo` adresi |
| `task_title`, `task_type` | Görev başlığı ve türü |
| `problem_statement`, `expected_result` | Sorun ve beklenen sonuç |
| `acceptance_criteria` | İşin kabul koşulları. En az bir koşula `verify.how` ile doğrulama yöntemi yazın. |
| `out_of_scope` | Bu görevde yapılmayacak en az bir iş |
| `moves_data` | Görev veri taşıyorsa `true`, taşımıyorsa `false` |
| `risks` | Her kayıt için `risk` ve `mitigation` alanlarına riski ve önlemi yazın. |
| `open_questions` | Her sorunun engellediği koşul kimliklerini `blocks` listesine yazın. |
| `examples` | Her örneğin bağlı olduğu koşul kimliklerini `covers` listesine yazın. |
| `delivery` | `rules_path` alanına depo kural dosyasının yolunu yazın. `rules_version` alanına sürümünü yazın. |

Görev veri taşıyorsa en az bir risk ve önlem yazın.
Görev riskli bir dosyaya dokunuyorsa aynı kural geçerlidir.
Betik riskli yolları `birlestirme/kurallar.json` dosyasından okur.
Açık bir soru kabul koşulunu engelliyorsa görev hazır değildir.

## Türe göre ek alanlar

| Tür | Alanlar |
| --- | --- |
| Özellik (`feature`) | `personas` kullanıcıyı anlatır. `user_stories` kullanıcının isteğini anlatır. `success_metric` başarı ölçüsünü yazar. |
| Hata (`bug`) | `reproduction_steps` hatayı görme adımlarını yazar. `severity` hatanın önemini yazar. |
| Altyapı veya bakım (`infrastructure`, `maintenance`) | `touched_paths` dosya yollarını yazar. `rollback` geri alma planını yazar. |
| Araştırma (`research`) | `research_question` soruyu yazar. `output_format` çıktının biçimini yazar. |
| Birden çok alt iş (`epic`) | `sub_items` en az iki alt iş içerir. |

## Komut ve örnek çıktı

Depo klasöründe şu komutu çalıştırın.

```sh
python3 -I gorev-sablonu/denetle.py gorev-sablonu/ornek.json
```

```text
Görev hazır değil.

Eksikler
- open_questions içindeki Q-01 sorusunu yanıtlayın.

Uyarılar
- expected_result alanında sayıyla yazılmış bir ölçü yok.
```

Uyarılar görevin hazır olmasını engellemez.
Betik eksik görev için de 0 çıkış kodu verir.
Betik bir dosyayı okuyamazsa 2 çıkış kodu verir.

Testleri depo klasöründe çalıştırın.

```sh
python3 -I -m unittest discover -s gorev-sablonu/tests
```

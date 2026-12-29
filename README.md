# GridShield

Türkiye elektrik şebekesinin aşırı sıcaklara, kuraklığa, yakıt kesintisine ve talep artışına ne kadar dayanabildiğini saat saat simüle eder. Her senaryo, 2006-2025 arasındaki 20 yılın gerçek havası ve rastgele santral arızalarıyla 100 kez denenir.

## Çalıştırma

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m streamlit run app.py
```

Uygulamanın kullandığı veriler `data/processed` içinde hazırdır; indirme gerekmez.

## Yeniden üretme

| Komut (`.venv\Scripts\python` ile) | Ne yapar? |
|---|---|
| `-m gridshield.data` | Ham verileri indirir (yaklaşık 180 MB) ve işler |
| `-m gridshield.model` | Talep, rüzgâr ve güneş modellerini kurar, sınar |
| `-m gridshield.build_regions "<dosya>"` | Bölge verisini ve il sınırlarını üretir (isteğe bağlı; dosya aşağıdaki şebeke veri setindedir, elle indirilir) |
| `-m gridshield.scenarios` | Hazır senaryoları çalıştırır, karşılaştırma dosyasını yazar |
| `-m pytest` | Testleri çalıştırır |

Sıra önemlidir: her adım bir öncekinin çıktısını kullanır. ENTSO-E saatlik yük verisi yeniden dağıtılamadığı için depoda yoktur; modeli yeniden kurmak isteyenler ilk komutla kendileri indirir.

## Sonuçlar

Sayılar tahmin değil, senaryolar arası karşılaştırma içindir.

| Senaryo | Kesinti görülen deneme | Ortalama açık (GWh/yıl) | En büyük açık (GW) |
|---|---|---|---|
| Bugünkü sistem | %0 | 0 | 0 |
| Aşırı sıcak dalgası (+5 °C, 14 gün) | %11 | 3,9 | 3,9 |
| Kuraklık (su %40 az) | %7 | 0,9 | 2,2 |
| Kış gaz kesintisi (gazın yarısı, -5 °C) | %21 | 18,3 | 4,7 |
| Rüzgârsız ve kapalı kış | %0 | 0 | 0 |
| Talep sıçraması (+%15 ve 2 GW) | %90 | 329 | 8,3 |
| Birleşik yaz krizi | %100 | 1.396 | 14,8 |
| Birleşik kriz + önlemler | %79 | 476 | 11,7 |

Sıcak dalgasındaki açığın neredeyse tamamı 2025 havasından gelir: zaten rekor sıcak geçen bir temmuza 5 °C daha eklenir. Diğer yıllarda aynı dalga çok az kesinti üretir ya da hiç üretmez.

Sonuçlar talep düzeyine çok duyarlıdır: talep %7 düşük alınırsa sıcak dalgasındaki kesinti tamamen kaybolur, birleşik krizdeki açık 499 GWh'ye iner. Talep modeli en sıcak günleri fazla bulduğu için sıcak dalgası sonuçları kötümser tarafta sayılmalıdır.

### Hangi önlem işe yarar?

5 GW eklendiğinde açıktaki azalma. En iyi önlem krize göre değişir:

| Kriz | Batarya | Güneş | Rüzgâr | Talep azaltma |
|---|---|---|---|---|
| Aşırı sıcak dalgası | %76 | %78 | %68 | %85 |
| Kış gaz kesintisi | %45 | %25 | %72 | %66 |
| Talep sıçraması | %35 | %38 | %51 | %56 |
| Birleşik yaz krizi | %4 | %22 | %19 | %18 |

Batarya 4 saatlik, talep azaltma günde en çok 4 saatliktir. Eşit güç eşit maliyet demek değildir; maliyet aşağıda. Uygulamadaki "Hangi önlem işe yarar?" sekmesi aynı karşılaştırmayı istediğin senaryo için yapar.

### Aynı parayla hangisi?

Yılda 200 milyon dolar harcandığında açıktaki azalma. Aralık, pahalı ve ucuz maliyet arasıdır:

| Kriz | Batarya | Güneş | Rüzgâr | Talep azaltma* |
|---|---|---|---|---|
| Aşırı sıcak dalgası | %66-69 | %52-78 | %22-31 | %10 |
| Kış gaz kesintisi | %35-37 | %15-26 | %26-35 | %0 |
| Talep sıçraması | %27-29 | %23-38 | %17-23 | %7 |
| Birleşik yaz krizi | %3 | %12-22 | %5-7 | %3 |

*TEİAŞ'ın 2026 ihale koşullarıyla ve o yaz alınan 0,87 GW ile sınırlıdır: yalnızca temmuz-eylül, 18.00-22.00. Bu yüzden bütçenin çoğu harcanmaz.

Güneş ve rüzgâr ayrıca yıl boyunca gaz tasarrufu sağlar; tutarı uygulamada ayrı gösterilir. Maliyetler genel kaynaklardan alınmıştır, yatırım tavsiyesi değildir.

### Hangi bölge daha kırılgan?

"Bölgeler" sekmesi Türkiye'yi yedi bölgeye ayırır ve elektriğin bölgeler arasında taşınıp taşınamadığını sınar. Hatların %70'i kullanılabilir sayıldığında:

| Durum | Toplam açık (GWh/yıl) | Hatlar yüzünden | En çok etkilenen |
|---|---|---|---|
| Bugünkü sistem | 0 | 0 | - |
| Aşırı sıcak dalgası | 3,9 | 0 | Bütün bölgeler |
| Bugünkü sistem, temmuzda 14 gün Marmara'daki kömür ve gazın yarısı yok | 1,8 | 1,3 | Marmara |
| Aynısı, dörtte üçü yok | 67,8 | 50,5 | Marmara |

Bu bir yer tahmini değildir: hat verisi 2016'dan kalmadır, güneşin bölgelere dağılımı varsayımdır.

Yöntem, varsayımlar ve sınırlar: [docs/YONTEM.md](docs/YONTEM.md)

## Lisans ve veri kaynakları

Kod [MIT lisansı](LICENSE) ile paylaşılır. Bu lisans `data/` klasöründeki verileri kapsamaz; onlar kaynaklarının koşullarına bağlıdır:

- **Ember:** `ember_monthly.csv` ve `ember_yearly.csv`, [Ember](https://ember-energy.org/data/electricity-data/) verisinden Türkiye seçilip düzenlenerek üretildi. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **NASA POWER:** `weather.parquet`, sekiz noktanın verisi birleştirilip ağırlıklandırılarak üretildi. These data were obtained from the NASA Langley Research Center (LaRC) POWER Project funded through the NASA Earth Science/Applied Science Program. [Kaynak gösterme](https://power.larc.nasa.gov/docs/referencing/).
- **Şebeke:** `regions.json`, Peker, Kocaman ve Kara'nın (2018) [azaltılmış Türkiye şebekesi veri setinden](https://doi.org/10.17632/dv3vjnwwf9.1) (CC BY 4.0) ve kömür santrallerinin yeri için [WRI Global Power Plant Database](https://github.com/wri/global-power-plant-database)'den (CC BY 4.0) bölge toplamlarına indirgenerek üretildi. Ham dosyalar depoda yoktur.
- **İl sınırları:** `data/geo/iller.geojson`, © OpenStreetMap katkıcıları, [geoBoundaries](https://www.geoboundaries.org/) aracılığıyla. Koordinatlar yuvarlandı, bölge adı eklendi. Bu dosya [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/) ile paylaşılır.
- **Maliyetler:** [Ember, Türkiye](https://ember-energy.org/latest-insights/8-7-billion-coal-subsidy-contradicts-turkiyes-renewable-goals/supporting-materials) ve [Ember, batarya](https://ember-energy.org/latest-insights/how-cheap-is-battery-storage/) (CC BY 4.0); IRENA (2026), [Renewable power generation costs in 2025](https://www.irena.org/-/media/Files/IRENA/Agency/Publication/2026/Jul/IRENA_TEC_RPGC_2025_Executive_summary_2026.pdf), © IRENA. Yalnızca tekil sayılar kullanıldı.
- **ENTSO-E:** Saatlik yük verisi yalnızca model kurulurken kullanılır ve depoda bulunmaz. İndirenler [ENTSO-E kullanım koşullarına](https://www.entsoe.eu/about/legal-and-regulatory/disclaimer) uymalıdır.

Bu bağımsız bir çalışmadır; adı geçen kurumlarla bağlantısı yoktur ve onlar tarafından onaylanmamıştır. Sonuçlar resmî değerlendirme değildir; işletme, yatırım veya güvenlik kararlarında kullanılmamalıdır.

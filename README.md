# Şebeke Kalkanı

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
| Aşırı sıcak dalgası (+5 °C, 14 gün) | %4 | 0,4 | 2,2 |
| Kuraklık (su %40 az) | %11 | 1,0 | 2,2 |
| Kış gaz kesintisi (gazın yarısı, -5 °C) | %39 | 53 | 6,6 |
| Rüzgârsız ve kapalı kış | %0 | 0 | 0 |
| Talep sıçraması (+%15 ve 2 GW) | %93 | 374 | 8,4 |
| Birleşik yaz krizi | %100 | 1.417 | 13,3 |
| Birleşik kriz + önlemler | %87 | 465 | 12,1 |

Sıcak dalgasındaki açığın neredeyse tamamı 2025 havasından gelir: zaten rekor sıcak geçen bir temmuza 5 °C daha eklenir. Diğer yıllarda aynı dalga neredeyse hiç kesinti üretmez.

**Sıcak dalgasında belirsizlik büyüktür.** Model, hissedilen sıcaklık 33 °C'yi geçince klimaların tam güce ulaştığını ve talebin artmadığını varsayar. 2023-2025 zirveleri bunu destekler, ama bu kadar sıcak gün azdır. Talep artmayı sürdürürse sonuç şöyle değişir:

| Klima sınırı yoksa | Kesinti görülen deneme | Ortalama açık (GWh/yıl) | En büyük açık (GW) |
|---|---|---|---|
| Aşırı sıcak dalgası | %32 | 24,5 | 6,6 |
| Birleşik yaz krizi | %100 | 1.723 | 17,6 |

### Hangi önlem işe yarar?

5 GW eklendiğinde açıktaki azalma. En iyi önlem krize göre değişir:

| Kriz | Batarya | Güneş | Rüzgâr | Talep azaltma |
|---|---|---|---|---|
| Aşırı sıcak dalgası | %100 | %74 | %84 | %100 |
| Aşırı sıcak dalgası, klima sınırı yok | %43 | %56 | %51 | %59 |
| Kış gaz kesintisi | %60 | %30 | %65 | %59 |
| Talep sıçraması | %43 | %40 | %55 | %59 |
| Birleşik yaz krizi | %5 | %20 | %18 | %18 |

Batarya 4 saatlik, talep azaltma günde en çok 4 saatliktir. Eşit güç eşit maliyet demek değildir; maliyet aşağıda. Uygulamadaki "Hangi önlem işe yarar?" sekmesi aynı karşılaştırmayı istediğin senaryo için yapar.

### Aynı parayla hangisi?

Yılda 200 milyon dolar harcandığında açıktaki azalma. Aralık, pahalı ve ucuz maliyet arasıdır:

| Kriz | Batarya | Güneş | Rüzgâr | Talep azaltma* |
|---|---|---|---|---|
| Aşırı sıcak dalgası | %100 | %52-75 | %32-43 | %21 |
| Aşırı sıcak dalgası, klima sınırı yok | %35-37 | %35-57 | %17-23 | %8 |
| Kış gaz kesintisi | %42-46 | %17-30 | %22-30 | %0 |
| Talep sıçraması | %34-36 | %24-40 | %18-25 | %7 |
| Birleşik yaz krizi | %4 | %11-21 | %5-7 | %3 |

*TEİAŞ'ın 2026 ihale koşullarıyla ve o yaz alınan 0,87 GW ile sınırlıdır: yalnızca temmuz-eylül, 18.00-22.00. Bu yüzden bütçenin çoğu harcanmaz.

Güneş ve rüzgâr ayrıca yıl boyunca gaz tasarrufu sağlar; tutarı uygulamada ayrı gösterilir. Maliyetler genel kaynaklardan alınmıştır, yatırım tavsiyesi değildir.

### Hangi bölge daha kırılgan?

"Bölgeler" sekmesi Türkiye'yi yedi bölgeye ayırır ve elektriğin bölgeler arasında taşınıp taşınamadığını sınar. Hatların %70'i kullanılabilir sayıldığında:

| Durum | Toplam açık (GWh/yıl) | Hatlar yüzünden | En çok etkilenen |
|---|---|---|---|
| Bugünkü sistem | 0 | 0 | - |
| Aşırı sıcak dalgası | 0,4 | 0 | Bütün bölgeler |
| Bugünkü sistem, temmuzda 14 gün Marmara'daki kömür ve gazın yarısı yok | 1,6 | 0,7 | Marmara |
| Aynısı, dörtte üçü yok | 74,5 | 50,0 | Marmara |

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

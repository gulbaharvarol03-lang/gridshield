# Yöntem

## Veri

| Kaynak | Kullanım | Kapsam |
|---|---|---|
| ENTSO-E Power Statistics | Türkiye saatlik yükü | Ocak 2016 - Temmuz 2019 |
| Ember | Aylık üretim ve talep; yıllık kurulu güç | 2018 - Kasım 2026; 2015 - 2025 |
| NASA POWER | Sekiz noktada saatlik sıcaklık, rüzgâr, güneş | 2006 - 2025 |

Open Power System Data Türkiye'yi içermez. EPİAŞ üyelik, ENTSO-E API'si kişisel anahtar istediği için kullanılmadı. Güncel saatlik yük bulunmadığından talebin saatlik biçimi 2017-2018'den, düzeyi 2025'ten gelir.

## Hesap

1. **Talep:** Saat, gün türü, bayram, mevsim ve sıcaklıkla doğrusal regresyon. Isıtma ve soğutma duyarlılığı 2022-2024 aylık talebine göre artırıldı (soğutma x1,23, ısıtma x1,34).
2. **Rüzgâr ve güneş:** Hava verisinden kapasite faktörü. 2024-2025'te ölçülen fazla tahmin (rüzgâr %5,6, güneş %14,5) simülasyonda düşülür.
3. **Hidrolik:** 2018-2025'ten rastgele bir su yılı seçilir. Haftalık su, haftanın en zor saatlerine dağıtılır.
4. **Kömür ve gaz:** Rastgele arıza ve onarım, mevsimlik bakım ve sıcakta güç kaybı düşülür.
5. **Denge:** Kalan talep sırayla batarya, kömür, gaz, ithalat ve talep azaltma ile karşılanır. Artan kısım karşılanamayan taleptir. Batarya yalnızca açık varken boşalır.

Bütün senaryolar aynı rastgele arızaları kullanır; aradaki fark şanstan değil senaryodan gelir.

## Bölgesel hesap

`gridshield/regions.py`, ulusal modelin saatlik sonucunu yedi bölgeye paylaştırır ve bölgeler arası hatların yetip yetmediğine bakar.

- **Talep:** Bölge payları, 2016 verisinin ay ve saat ortalamasıdır; düzey ulusal modelden gelir.
- **Kömür, gaz, hidrolik, rüzgâr:** 2016 kurulu güç payları. Kömürün yeri WRI listesinden, kalan termik doğal gaz sayılır.
- **Hatlar:** Bölge sınırını geçen 400 kV hatların ısıl sınırları toplanır, %70'i kullanılabilir sayılır (arayüzden değiştirilebilir). Türü yazılmamış tek hat en düşük sınırla alınır.
- **En az açık:** Her saatte 127 bölge grubunun her biri için "talep - üretim - gelen hatlar" hesaplanır; en büyüğü en az açıktır. Testte doğrusal programla aynı sonucu verir. Hat sınırı kaldırılınca ulusal modelin sonucu elde edilir.
- **Açığın dağılımı:** Darboğazın gerisindeki bölgelere tüketim oranında yazılır.
- **Yedek (%):** Bölgenin üretimi ve gelen hatların toplamı talebi ne kadar aşıyor? Yılın en dar saati, 100 denemenin ortalaması. Komşularda verecek elektrik olduğu varsayılır.

Varsayımlar: güneşin %50'si İç Anadolu, %20'si Güneydoğu, %15'i Ege, %15'i Akdeniz; ithalatın %48'i Marmara, %52'si Karadeniz; jeotermal Ege; batarya ve talep azaltma tüketim oranında.

## Sınama

| Ne? | Sonuç |
|---|---|
| Saatlik talep, 2019 (modele gösterilmedi) | %3,8 hata; geçen yılı kopyalamak %5,1 |
| Aylık talep dağılımı, 2025 | %1,2 hata |
| 28 Temmuz 2025 14.00, rekor saat | Model 58,7 GW, gerçekleşen 59 GW |
| 2025'in en yüksek saati | Model 63,1 GW (23 Temmuz), gerçekleşen 59 GW |
| En yüksek günlük tüketim, 23 Temmuz 2025 | Model 1.271 GWh, gerçekleşen 1.211 GWh |
| 2025 benzetimi | Kesinti yok; yıllık kömür + gaz üretimi Ember'e %5'ten yakın |

2025 benzetimi rüzgâr, güneş ve talep düzeyi için bağımsız bir sınama değildir; bunlar kısmen 2025 verisiyle ayarlandı. Model kömürü gazdan önce çalıştırdığı için kömür payını yüksek bulur; bu, toplam açığı etkilemez.

Rekorların kaynağı: [Ember](https://ember-energy.org/tr/analizler/artan-sogutma-tuketimi-gunes-enerjisi-ve-esneklik-cozumleri-ile-karsilanabilir/turkiyede-sogutma-kaynakli-elektrik-tuketimi-artiy) (saatlik), [NTV](https://www.ntv.com.tr/ekonomi/asir-sicaklar-nedeniyle-gunluk-elektrik-tuketiminde-rekor-kirildi,67jt6AkeZUCNsSGZSUfVdw) (günlük, TEİAŞ verisi).

## Varsayımlar

Aşağıdakiler ölçüm değil, proje varsayımıdır (`gridshield/simulate.py` başında):

| | Kömür | Gaz |
|---|---|---|
| Arızalı güç payı | %10 | %6 |
| Ortalama onarım | 72 saat | 48 saat |
| Sürekli ulaşılabilen güç | %90 | %90 |
| Bakım tepe payı (ilkbahar, sonbahar) | %12 | %12 |
| Sıcakta kayıp | 20 °C üstünde %0,2/°C | 15 °C üstünde %0,6/°C |

- Hidroliğin aynı anda en çok %75'i çalışır; haftalık suyun %25'i kaydırılamaz.
- Talep azaltma günde en çok 4 saat tam güçle kullanılır (arayüzden değiştirilebilir).
- İthalat sınırı 1,35 GW'tır ([Ember](https://ember-energy.org/tr/analizler/turkiye-enterkonneksiyon-sayesinde-20-ayda-500-milyon-dolarlik-elektrik-ihrac-etti/)). İhracat yoktur.
- Şehirlerin talep, rüzgâr ve güneş ağırlıkları `gridshield/data.py` içindedir.

## Sınırlar

- Ana modelde Türkiye tek nokta sayılır; hat sınırları yalnızca bölgesel hesapta vardır. Tek tek hat arızası, bölge içi kısıt, frekans ve gerilim sorunları görülmez.
- Bölgesel hesap 2016 hat ve santral dağılımını kullanır; sonradan yapılan hat ve santraller payları değiştirmiş olabilir. Akış yalnızca kapasiteyle sınırlıdır, elektriğin hatlara fiziksel dağılımı hesaplanmaz; bu, açığı küçük gösterebilir. Barajlar ulusal ihtiyaca göre çalışır, bölgesel darboğaza göre yeniden ayarlanmaz; bu ise açığı büyütebilir.
- Hava yılı ile su yılı ayrı seçilir; sıcak ve kurak yılların birlikte gelme eğilimi yalnızca senaryoyla verilir.
- Barajlardan kriz anında fazladan su bırakılması hesaba katılmaz; bu, uzun krizlerde açığı büyütür.
- Su en zor saatlere yayıldığı için açık küçük ama uzun görünebilir. Kesinti saatinden çok GWh değeri anlamlıdır.
- Talep azaltma günün ilk açık saatinden başlar; en kötü saate saklanmaz. Ertelenen tüketimin sonradan geri gelmesi hesaba katılmaz.
- Önlem karşılaştırması eşit güce göredir; maliyet, kurulum süresi ve bağlantı kısıtı içermez.

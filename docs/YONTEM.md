# Yöntem

## Veri

| Kaynak | Kullanım | Kapsam |
|---|---|---|
| ENTSO-E Power Statistics | Türkiye saatlik yükü | Ocak 2016 - Temmuz 2019 |
| Ember | Aylık üretim ve talep; yıllık kurulu güç | 2018 - Kasım 2026; 2015 - 2025 |
| TEİAŞ, [İSO Enerji Masası bültenlerinden](https://www.iso.org.tr/iso-enerji-masasi/docs/enerji-verileri-temmuz-2025.pdf) | Aylık en yüksek anlık talep ve günlük tüketim | 2025'in bütün ayları, Haziran ve Ağustos 2024 |
| NASA POWER | Sekiz noktada saatlik sıcaklık, rüzgâr, güneş | 2006 - 2025 |

Open Power System Data Türkiye'yi içermez. EPİAŞ üyelik, ENTSO-E API'si kişisel anahtar istediği için kullanılmadı. Güncel saatlik yük bulunmadığından talebin saatlik biçimi 2016-2018'den, düzeyi 2025'ten gelir; zirveler TEİAŞ'ın yayımladığı aylık değerlere göre ayarlanır.

## Hesap

1. **Talep:** Saat, gün türü, bayram, mevsim ve sıcaklıkla doğrusal regresyon. Günün tüketim biçimi mevsimle değişir. Binalar yavaş ısındığı için son iki günün sıcaklığı da hesaba katılır.
   - Isıtma ve soğutma duyarlılığı 2022-2024 aylık talebine göre artırıldı (soğutma x1,13, ısıtma x1,08).
   - Gün içi iniş çıkış 2018'den sonra değiştiği için ölçülen aylık zirvelere göre büyütüldü.
   - Hissedilen sıcaklık (anlık ile son iki günün ortası) 33 °C'yi geçince soğutma talebi artmaz. Bu sınır 2023-2025 zirvelerine bakılarak seçildi; arayüzden kapatılabilir.
2. **Rüzgâr ve güneş:** Hava verisinden kapasite faktörü. 2024-2025'te ölçülen fazla tahmin (rüzgâr %5,6, güneş %14,5) simülasyonda düşülür.
3. **Hidrolik:** 2018-2025'ten rastgele bir su yılı seçilir. Haftalık su, haftanın en zor saatlerine dağıtılır.
4. **Kömür ve gaz:** Rastgele arıza ve onarım, mevsimlik bakım ve sıcakta güç kaybı düşülür.
5. **Denge:** Kalan talep sırayla batarya, kömür, gaz, ithalat ve talep azaltma ile karşılanır. Artan kısım karşılanamayan taleptir. Batarya yalnızca açık varken boşalır.

Bütün senaryolar aynı rastgele arızaları kullanır; aradaki fark şanstan değil senaryodan gelir.

## Eşit bütçe hesabı

`gridshield/costs.py`, yıllık bütçeyi her önleme ayrı ayrı harcar ve kalan açığı bulur. Yatırım, %8 finansman maliyetiyle yıllık taksite çevrilir.

| Önlem | Ucuz | Pahalı | Ömür | 1 GW'ın yıllık maliyeti |
|---|---|---|---|---|
| Güneş | 420 $/kW, bakım dahil (Ember, Türkiye) | 667 $/kW + %2 bakım (IRENA, dünya 2025) | 25 yıl | 39-76 milyon $ |
| Rüzgâr | 976 $/kW + %2 bakım (IRENA, dünya 2025) | 1.400 $/kW + %2 bakım (Ember, Türkiye) | 25 yıl | 111-159 milyon $ |
| Batarya | 125 $/kWh + %2 bakım (Ember, ABD ve Çin dışı) | 140 $/kWh + %2 bakım (IRENA, dünya 2025) | 20 yıl | 61-68 milyon $ (4 saat) |

- **Talep azaltma:** [TEİAŞ'ın 2 Mart 2026 şartnamesi](https://www.teias.gov.tr/haberler/talep-tarafi-katilimi-hizmeti-hakkinda-bkh2). Temmuz-eylül, 18.00-22.00, pazar ve resmî tatil hariç, en çok 35 gün. Kapasite bedeli 7.000 TL/MW/saat, en az 20 gün ödenir. Çağrı ücreti 0 ile 6.750 TL/MWh ([azami fiyat limitinin](https://www.epias.com.tr/tum-duyurular/piyasa-duyurulari/elektrik/dgp/gun-oncesi-piyasasinda-ve-dengeleme-guc-piyasasinda-azami-fiyat-limitinin-4-500-tl-mwh-belirlenmesine-iliskin-kurul-karari/) 1,5 katı) arasındadır. Miktar, 2026 yazında [alınan 873,5 MW](https://www.enerjiuzmanlari.org.tr/dergi/teoriden-pratige-turkiyede-talep-tarafi-esnekliginin-ilk-uygulamasi/) ya da TEİAŞ'ın üst sınırı olan 4.500 MW'tır. En kötü günlerin önceden bilindiği varsayılır.
- **Gaz tasarrufu:** Modelde azalan gaz üretimi x [BOTAŞ santral tarifesi](https://www.botas.gov.tr/uploads/dosyaYoneticisi/139364-4-nisan_2026_tarife.pdf) (1,69 TL/kWh, KDV ve ÖTV hariç) / %50 santral verimi. Bütçeden düşülmez.
- **Kur:** 47,86 TL/$, Temmuz-Eylül 2026 ortalaması.
- **Proje varsayımları:** Güneş ve rüzgârın %2 bakım oranı, %50 gaz santrali verimi.
- Ember'in Türkiye raporundaki girdiler, aynı rapordaki birim maliyetleri tam vermiyor (güneşte 43 yerine 26-31 $/MWh). Bu yüzden tek kaynağa güvenilmedi, aralık kullanıldı.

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
| Saatlik talep, 2019 (modele gösterilmedi) | %4,0 hata; geçen yılı kopyalamak %5,1 |
| Aylık talep dağılımı, 2025 | %1,1 hata |
| Aylık zirve talep, 14 ay (sınanan ay ayarda kullanılmadı) | %2,3 ortalama hata; en kötüsü Haziran 2025, %8,3 fazla |
| Yılın zirvesi, 2023 / 2024 / 2025 | Model 54,7 / 57,1 / 60,0 GW; gerçekleşen 54 / 58 / 59,5 GW |
| 23 Temmuz 2025, en sıcak gün | Model 60,0 GW, gerçekleşen 57,8 GW: hâlâ %3,7 fazla |
| 28 Temmuz 2025, rekor günü | Model 58,8 GW, gerçekleşen 59,5 GW |
| Günlük tüketim, 23 Temmuz 2025 | Model 1.254 GWh, gerçekleşen 1.211 GWh |
| 2025 benzetimi | Kesinti yok; yıllık kömür + gaz üretimi Ember'e %5'ten yakın |

Önceki talep modeli 23 Temmuz'u 63,1 GW buluyor, kış zirvelerini ise %6-8 düşük gösteriyordu. Yenisi iki hatayı da belirgin biçimde azaltır; karşılığında 2019 saatlik hatası %3,8'den %4,0'a çıkar. Yıllık zirveler bağımsız bir sınama değildir: klima sınırı onlara bakılarak seçildi. TEİAŞ'ın aylık zirveleri anlık değerdir, saatlik ortalamadan biraz yüksektir. 2023 zirvesi, Ember'in 2024 değeri ve artış oranından hesaplandı.

2025 benzetimi rüzgâr, güneş ve talep düzeyi için bağımsız bir sınama değildir; bunlar kısmen 2025 verisiyle ayarlandı. Model kömürü gazdan önce çalıştırdığı için kömür payını yüksek bulur; bu, toplam açığı etkilemez.

Rekorların kaynağı: TEİAŞ aylık zirveleri (İSO bültenleri), [Ember 2024](https://ember-energy.org/tr/analizler/gunes-2024-yilindaki-puant-talep-artisinin-ucte-ikisini-karsiladi/), [Ember 2025](https://ember-energy.org/tr/analizler/artan-sogutma-tuketimi-gunes-enerjisi-ve-esneklik-cozumleri-ile-karsilanabilir/turkiyede-sogutma-kaynakli-elektrik-tuketimi-artiy) (saatlik), [NTV](https://www.ntv.com.tr/ekonomi/asir-sicaklar-nedeniyle-gunluk-elektrik-tuketiminde-rekor-kirildi,67jt6AkeZUCNsSGZSUfVdw) (23 Temmuz, TEİAŞ verisi).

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

- 33 °C üstünde talebin nasıl davrandığını gösteren gün azdır. +5 °C gibi senaryolar ölçülen aralığın dışına çıkar; sıcak dalgası sonuçları klima sınırı açık ve kapalı birlikte okunmalıdır.
- Ana modelde Türkiye tek nokta sayılır; hat sınırları yalnızca bölgesel hesapta vardır. Tek tek hat arızası, bölge içi kısıt, frekans ve gerilim sorunları görülmez.
- Bölgesel hesap 2016 hat ve santral dağılımını kullanır; sonradan yapılan hat ve santraller payları değiştirmiş olabilir. Akış yalnızca kapasiteyle sınırlıdır, elektriğin hatlara fiziksel dağılımı hesaplanmaz; bu, açığı küçük gösterebilir. Barajlar ulusal ihtiyaca göre çalışır, bölgesel darboğaza göre yeniden ayarlanmaz; bu ise açığı büyütebilir.
- Hava yılı ile su yılı ayrı seçilir; sıcak ve kurak yılların birlikte gelme eğilimi yalnızca senaryoyla verilir.
- Barajlardan kriz anında fazladan su bırakılması hesaba katılmaz; bu, uzun krizlerde açığı büyütür.
- Su en zor saatlere yayıldığı için açık küçük ama uzun görünebilir. Kesinti saatinden çok GWh değeri anlamlıdır.
- Talep azaltma günün ilk açık saatinden başlar; en kötü saate saklanmaz. Ertelenen tüketimin sonradan geri gelmesi hesaba katılmaz.
- Önlem karşılaştırmaları kurulum süresi, arazi ve şebeke bağlantısı kısıtı içermez. Eşit güç görünümünde talep azaltma yılın her saatinde kullanılabilir; eşit bütçede ihale koşullarıyla sınırlıdır.

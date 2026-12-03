# FX Volatilite ve Gamma Exposure Paneli

Bloomberg'den Excel ile çekilen opsiyon verisini okuyup, günlük bir volatilite
rejimi okuması, hisse/endeks bazında gamma exposure grafiği ve endeks, hisse ve
FX için opsiyon skew monitörü üreten yerel bir Streamlit uygulaması.

Tamamen **çevrimdışı** çalışır: broker bağlantısı yok, emir iletimi yok, hiçbir
ağ çağrısı yok. Sadece okuma ve analiz.

```bash
python -m streamlit run C:\Users\zorbey.caliskan\Desktop\FX_Vol_Dashboard\fx_vol_dashboard.py
```

---

## 0. Nerede duruyor?

| Ne | Yer |
|---|---|
| Uygulama klasörü | `C:\Users\zorbey.caliskan\Desktop\FX_Vol_Dashboard` |
| Başlatıcı | Masaüstünde **START FX Vol Dashboard.bat** — çift tıkla |
| Tarayıcı adresi | http://localhost:**8511** (warrant monitor 8501'de kalır) |
| Excel dosyası | `C:\Users\zorbey.caliskan\Desktop\FX_Vol_Dashboard_Bloomberg.xlsx` |

Başlatıcıya çift tıklamak yeterli: siyah bir pencere açılır ve uygulama
tarayıcıda gelir. O pencereyi kapatmak uygulamayı durdurur.

Bu uygulama **8511** portunu kullanır. Masaüstündeki warrant monitor 8501'de
çalıştığı için ikisi birbirini ezmez; adres çubuğunda 8511 görmüyorsan yanlış
uygulamaya bakıyorsun demektir.

---

## 1. Günlük akış

1. Excel dosyasını aç: `Desktop\FX_Vol_Dashboard_Bloomberg.xlsx`
2. Bloomberg'in hesaplamayı bitirmesini bekle. **Chain** sekmesindeki durum
   hücresi (P sütunu, sağ üst) `READY - safe to export` yazana kadar bekle.
3. **Export** sekmesini CSV olarak kaydet.
4. Uygulamayı çalıştır, sol taraftaki **Daily exports** alanına CSV'yi bırak.

Tek dosya hem FX anlık görüntüsünü hem de bütün opsiyon zincirlerini taşır.

**Skew için ikinci dosya:** `excel\Skew_Bloomberg.xlsx` dosyasını aç, **Skew**
sekmesindeki `E2` hücresi `READY - safe to export` olunca o sekmeyi CSV olarak
kaydet ve aynı yükleme alanına bırak. Uygulama dosyayı kendisi tanır ve
`data\skew.csv` olarak saklar; FX deposuna karışmaz. İki dosya birlikte
bırakılabilir.

---

## 2. Arayüz

### Sekme 1 — Gamma exposure

Her dayanak varlık için ayrı alt sekme. Sırasıyla:

- **Gamma grafiği**: her kullanım fiyatında (strike) dealer gamması. Mavi
  pozitif, kırmızı negatif. Spot, call wall, put wall ve flip çizgileri işaretli.
- **Call wall** = direnç, **Put wall** = destek, **Gamma flip** = rejimin
  değiştiği fiyat, **Net gamma** = toplam.
- **Call side vs put side**: gamma ve açık pozisyonun hangi tarafta ağır
  olduğunu gösteren tilt (−1 ile +1 arası) ve ikinci bir grafik.
- En altta bütün dayanak varlıkların özet tablosu.

Kapsanan varlıklar: **SPX, NDX, SPY, QQQ, NVDA, META, GOOG, MRVL, SMH, VST,
TSM, SOFI, NVO** (ve zincir çekilebilirse EURUSD).

### Sekme 2 — FX pairs

**EURUSD**, **GBPUSD** ve **EURGBP** için ayrı alt sekmeler. Her biri:

- Risk reversal'dan gelen **pozisyon eğilimi** başlığı (yön tahmini değil).
- **Yüzdelik şeridi**: IV, RV ve RR'nin bugünkü yüzdelik dilimi, düşük/orta/
  yüksek bantları üzerinde.
- **Son 10 gün IV ve RV** aynı grafikte, aradaki fark gölgeli.
- Rejim bandı, günün beklenen aralığı ve stop merdiveni, pozisyon büyüklüğü,
  vade yapısı, geçmiş grafikleri.

### Sekme 3 — Skew

Skew'ün kendi geçmişine göre nerede durduğu ve spot hareketinin açıklamadığı
kısmı. Kapsam: **SPX, NDX, SMH, NVDA, META, GOOG, MRVL, VST, TSM, SOFI, NVO**
ve **EURUSD, GBPUSD, EURGBP**.

- **Isı haritası**: her varlık için RR 1M, 1M−3M skew, kanat primi ve ATM vol
  yüzdeliği. Kırmızı RR = aşağı yön korumasının olağandışı pahalı olması.
- **Özet tablo**: RR (call vol − put vol), RR/ATM, yüzdelik, 5 günlük değişim,
  `resid z`, skor ve ilk uyarı.
- **Varlık alt sekmeleri**: başlık, RR/ATM ve spot grafiği (p10/p90
  çizgileriyle), smile karşılaştırması (bugün, bir ay önce, 3M).

**Ölçüler.** Endeks setinde kanatlar %95/%105, hisse setinde %90/%110
moneyness (Setup sayfasından değişir). FX'te 25 delta kanatlar ATM, RR ve
BF'den yeniden kurulur. Hepsi aynı işaret kuralını kullanır: negatif RR =
put'lar daha pahalı.

**`resid z`.** Günlük RR/ATM değişimi günlük getiriye regres edilir; beta'nın
açıklamadığı kısım 5 gün toplanır ve geçmişteki bütün 5 günlük toplamlara
göre z-skoru alınır. Spot düşerken skew'ün dikleşmesi normaldir, bu ölçü onu
ayıklar. −1.5 altı = taze koruma talebi, +1.5 üstü = koruma satılıyor.

**Skor.** %35 seviye (yüzdelik ve z) + %65 `resid z`. FX sekmesindeki skorla
aynı ağırlıklar, ama değişim tarafı ham 5 günlük değişim yerine spot'tan
arındırılmış değişimdir. **Yön tahmini değil, pozisyonlanma okumasıdır.**
Endeks skew'ü yapısal olarak negatiftir; anlamlı olan kendi geçmişine göre uç
değerler ve spot'la uyumsuzluklardır.

60 satırdan az geçmişi olan varlıkta yüzdelik ve skor gösterilmez.

---

## 3. Birimler — en kritik konu

| Birim | Anlamı |
|---|---|
| **Yüzde puanı** | Bütün volatilite değerleri. `6.23` = %6.23, 0.0623 değil. |
| **Vol puanı** | İki volatilite arasındaki *fark*. RR ve BF bu birimdedir. |
| **Yüzdelik (percentile)** | 0–1 arası kesir. |
| **Pip** | EURUSD için 0.0001, JPY paritelerinde 0.01. |
| **Gamma** | %1'lik harekete karşılık nominal tutar. |

---

## 4. Kavramlar

**Gamma exposure (GEX).** Dealer'ların hedge işlemlerinin fiyatı hangi yöne
ittiğini ölçer.

- **Long gamma**: yükselişte satar, düşüşte alırlar → fiyat sakinleşir, bantta
  kalır, kırılımlar zayıf olur.
- **Short gamma**: yükselişte alır, düşüşte satarlar → hareketler büyür,
  trendler uzar, stop'lar daha geniş olmalı.
- **Gamma flip**: ikisi arasındaki sınır fiyat. Üstünde long, altında short.

**Yön değil, davranış.** Gamma fiyatın nereye gideceğini söylemez; hareket
başladığında *nasıl* davranacağını söyler.

**Dealer varsayımı.** Tüm hesap, dealer'ların call'larda long ve put'larda short
olduğu varsayımına dayanır. Bu piyasa standardıdır ama kimse gerçek dealer
pozisyonunu göremez. Varsayım ters dönerse destek ve direnç yer değiştirir.
Endeks ürünlerinde (SPX, NDX, SPY) daha güvenilir, yoğun bireysel call alımı
olan tek hisselerde daha az güvenilir.

**Risk reversal (pozisyon eğilimi).** 25 delta call volatilitesi eksi put
volatilitesi. Negatif = put'lar daha pahalı = piyasa düşüş korumasına para
ödüyor. Bu, **zaten alınmış pozisyonu** gösterir, tahmin değildir. Skor %35
seviye + %65 beş günlük değişimden oluşur; ikisi ters yöne işaret ederse
başlık bunu açıkça yazar.

---

## 5. Excel dosyası

| Sayfa | İçerik |
|---|---|
| **Chain** | 14 dayanak varlık için opsiyon zinciri. Sarı hücreler girdidir. Durum hücresi çekimin bitip bitmediğini söyler. |
| **Pairs** | Üç FX paritesi için canlı veri (spot, bid/ask, vade yapısı, yüzdelikler, türetilmiş alanlar). |
| **PairHist** | Yüzdelik ve z-skor hesabı için pariteye özel BDH geçmişi. |
| **Surface** | Tam volatilite yüzeyi (ATM, 25R, 25B, 10R, 10B × 8 vade). |
| **Export** | CSV olarak kaydedilen sayfa: 5–7. satırlar pariteler, 10. satırdan itibaren zincir. Tek dosya her şeyi taşır. |
| *Skew_Bloomberg.xlsx* → **Skew** | Ayrı çalışma kitabı. Varlık başına BDH geçmişi (~14 ay). CSV olarak kaydedilen sayfa budur. |
| *Skew_Bloomberg.xlsx* → **Setup** | Bloomberg alan adları (INDEX / STOCK seti) ve hızlı kontrol hücreleri. |
| Dashboard / History / Notes | Orijinal tek parite ekranı ve ticker referansı. |

### Chain sekmesi girdileri

- **Bloomberg ticker** — örn. `SPX Index`, `SPY US Equity`
- **Contract multiplier** — hisse/ETF 100, CME EUR future 125000
- **Option expiry** — ayın üçüncü cuması. Her vadeden sonra ileri al.
- **Strikes each side** — **adet**, yüzde değil. SPX 5 puan aralıklı olduğu
  için 160; NVDA 5 dolar aralıklı olduğu için 40 yeterli. Hedef: spotun
  en az %5 altı ve üstü.

### Bloomberg alan notları

- `CHAIN_TICKERS` hem future hem hisse için çalışır. `OPT_CHAIN` sadece
  hissede çalışır, future'da `Field Not Applicable` döner.
- `CHAIN_TICKERS` ticker'ları **sarı tuş olmadan** döndürür; sayfa 10. satırda
  türetip ekler (`Equity`, `Index`, `Curncy`).
- Implied vol boş gelirse `IVOL_MID` yerine `OPT_IMPLIED_VOLATILITY_MID` dene.

---

## 6. CSV sözleşmesi

Parser iki ayrı blok okur; başlık satırlarını kendisi bulur, üstteki ve
alttaki açıklama satırlarını sessizce atar.

**Anlık görüntü bloğu** — `date` ile başlayan başlık, parite başına bir satır.
65 sütun: temel alanlar, bid/ask, türetilmiş sigma ve stop'lar, ve 38 sütunluk
volatilite yüzeyi.

**Zincir bloğu** — `strike` ve `option_type` içeren başlık:

| Sütun | Anlamı |
|---|---|
| `underlying` | Varlık etiketi (SPX, NVDA…) |
| `option_ticker` | Bloomberg ticker |
| `strike` | Kullanım fiyatı |
| `option_type` | C / P |
| `open_interest` | Açık pozisyon |
| `iv` | Implied vol, yüzde puanı |
| `days_to_expiry` | Vadeye kalan gün |
| `underlying_price`, `multiplier` | Dayanak fiyatı ve çarpan |

**Skew bloğu** — `skew_date` ile başlayan gruplar. Grubun bir üst satırı
varlık etiketi, bir alt satırı Bloomberg alanı (okunmaz), veri iki satır
aşağıdan başlar. Hisse grubu: `px, put_1m, atm_1m, call_1m, put_3m, atm_3m,
call_3m`. FX: her seri ayrı grup — `spot, atm_1m, rr25_1m, bf25_1m, atm_3m,
rr25_3m, bf25_3m`. Bu başlık `date` ile başlamadığı ve `strike` içermediği
için mevcut iki parser dosyayı görmez.

### Dil ve ayraç

Her iki Excel biçimi de otomatik tanınır:
- `;` ayraç + `,` ondalık (Türkçe Windows'ta "Farklı Kaydet → CSV")
- `,` ayraç + `.` ondalık (VBA makro çıktısı)

---

## 7. Otomatik kontroller

Uygulama sessizce yanlış sonuç üretmek yerine uyarır:

| Kontrol | Ne zaman uyarır |
|---|---|
| **Eksik çekim** | Bir varlıkta 5'ten az strike varsa — Bloomberg çekimi bitmemiştir. Grafik çizilmez. |
| **Bayat fiyat** | Fiyat, zincirin strike dağılımının dışındaysa. |
| **Dar pencere** | Strike penceresi spotun %5'inden azını kapsıyorsa. Günler arası karşılaştırma güvenilmez olur. |
| **Excel doğrulaması** | Python yeniden hesaplar; Excel'den %1'den fazla saparsa alan adıyla birlikte uyarır. |
| **Eski veri** | Anlık görüntü bir iş gününden eskiyse. |

---

## 8. Kod yapısı

```
fxvol/
  config.py    sütun sözleşmesi, pip kuralları, yollar
  io.py        CSV ayrıştırma, dil tanıma, Parquet deposu
  vol.py       sigma, beklenen hareket, yüzdelik, smile, vade yapısı
  gamma.py     Black-Scholes gamma, GEX, duvarlar, flip, veri kontrolleri
  signals.py   rejim, pozisyon eğilimi, başlık, pozisyon büyüklüğü
  skew.py      skew CSV ayrıştırma, RR/BF/vade ölçüleri, spot'tan arındırılmış değişim, uyarılar
  charts.py    yüzdelik şeridi ve IV/RV grafiği
fx_vol_dashboard.py   sadece arayüz — hesaplama yok
tests/         131 test
data/
  incoming/    günlük CSV'ler buraya
  store/       snapshots.parquet, her çalıştırmada yeniden kurulur
  sample/      test verisi
excel/         Bloomberg çalışma kitabının kopyası ve Skew_Bloomberg.xlsx
```

`fxvol/` paketi **streamlit import etmez**; hesaplama mantığı başka bir araçtan
da kullanılabilir.

```bash
python -m pytest
```

---

## 9. Sık karşılaşılan durumlar

**Bütün grafikler boş, "incomplete pull" yazıyor.** Excel kaydedilirken
Bloomberg çekimi bitmemiş. Chain sekmesinde durum hücresi READY olana kadar
bekleyip tekrar kaydet.

**Gamma rejimi bir günde long'dan short'a döndü.** Önce strike penceresini
kontrol et. Pencere darsa fiyat hareket ettikçe farklı strike'lar görünür ve
okuma pozisyon değişmeden de değişir.

**Bir hissede put duvarı sıfır görünüyor.** Pencere yukarı kaymıştır; put açık
pozisyonu genelde daha aşağıdaki strike'larda olur. O varlık için strike
sayısını artır.

**EURUSD'de gamma yok.** EURUSD spot tezgahüstüdür, listelenmiş zinciri ve açık
pozisyonu yoktur. Gamma okuması için CME EUR future opsiyonu gerekir; ticker'ı
`OMON` ekranından alıp Chain sekmesine yazmak gerekiyor.

---

**Skew sekmesinde bir varlık "no rows with put, ATM and call vols" diyor.**
Alan adı o varlık için çalışmıyor. `Skew_Bloomberg.xlsx` → Setup sayfasındaki
hızlı kontrol hücrelerine bak; `#N/A Invalid Field` görürsen `FLDS <GO>` ile
doğru adı bulup sarı hücreye yaz.

**Skew `E2` hücresi PARTIAL'da kalıyor.** 3. satır her bloğun kaç tarih aldığını
gösterir. Yeni listelenmiş ya da opsiyonu az olan bir hisse 200 satırın altında
kalabilir; o blok ya çıkarılır ya da durum göz ardı edilip kaydedilir.

## 10. Kapsam dışı

Emir iletimi, broker API'si, canlı veri akışı, backtest motoru, kimlik
doğrulama, sunucuya kurulum. Bunlardan biri gerekiyorsa önce konuşalım.

```bash
python -m streamlit run C:\Users\zorbey.caliskan\Desktop\FX_Vol_Dashboard\fx_vol_dashboard.py
```


## 11. Excel dosyasını düzenlerken dikkat

Bloomberg'in `BDS` ve `BDH` formülleri **dinamik dizi** formülleridir: sonucu
kadar aşağı yayılırlar. Dosya Python (openpyxl) ile kaydedilirse bu formüller
o anki boyutlarına **kilitlenir**. Zincir ertesi ay farklı sayıda satır
döndürdüğünde sonuç kilitli aralığa sığmaz ve her yerde `#SPILL!` çıkar.

2026-12-03'te tam olarak bu oldu: 43 pull Kasım boyutlarına kilitlenmişti.
Dosyayı Python ile düzenleyen her betik, kaydettikten sonra hiçbir formülün
diziye dönüşmediğini doğrulamalıdır (`ArrayFormula` sayısı sıfır olmalı).

```bash
python -m streamlit run C:\Users\zorbey.caliskan\Desktop\FX_Vol_Dashboard\fx_vol_dashboard.py
```

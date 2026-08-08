# PerpRadar

Binance USDT-perpetual piyasası için kural tabanlı sinyal ve takip sistemi.
Python + FastAPI ile yazıldı, bir bulut sunucusunda kesintisiz çalışıyor.

Bu depo bir "kâr garantili bot" vaadi değil. Bir sistemin **kurulması, ölçülmesi
ve ölçüm sonucuna göre değiştirilmesi** sürecinin kaydı.

---

## Ne yapıyor

- 120 USDT-perp sözleşmesini periyodik tarar, kural tabanlı sinyal üretir
- Açılan işlemi canlı takip eder: hedefler, stop, başabaşa çekme, zaman stopu
- Her kapanan işlemi **karne**ye yazar (giriş, stop, skor, süre, sonuç, R)
- Web panelden yönetilir; Telegram'a bildirim gönderir
- Geriye dönük test ve hipotez laboratuvarı ayrı betikler olarak gelir

---

## Mimari

| Katman | Teknoloji |
|---|---|
| Sinyal motoru | Python, saf hesaplama (harici indikatör kütüphanesi yok) |
| Web arayüzü | FastAPI + tek dosya HTML/CSS/JS |
| Veri kaynağı | Binance Futures REST API |
| Kalıcılık | JSON (atomik yazma + yedek) |
| Dağıtım | Hetzner Cloud, systemd servisi, otomatik yeniden başlatma |
| Bildirim | Telegram Bot API |

Göstergeler sıfırdan yazıldı: EMA, RSI (Wilder), ATR, MACD, SuperTrend,
Stochastic RSI, Bollinger, VWAP, ADX, RSI uyumsuzluğu, pivot tespiti.

### Dosyalar

```
perpradar_web.py        # bot + web paneli (tek dosya)
perpradar_backtest.py   # geriye dönük test — stratejiyi bot dosyasından OKUR
perpradar_lab.py        # hipotez laboratuvarı (rastgele/ters karşılaştırması)
```

`perpradar_backtest.py` stratejiyi kopyalamaz; `perpradar_web.py` dosyasını AST
ile ayrıştırıp gerçek fonksiyonları çalıştırır. Böylece test edilen mantık ile
canlıda çalışan mantık **her zaman aynıdır**.

---

## Ölçüm süreci — projenin asıl kısmı

Sistem yazıldıktan sonra kârlı olduğu varsayılmadı, ölçüldü. Bulgular sırayla:

### 1. İlk ölçüm: sistem para kaybediyordu

3 aylık geriye dönük test, 15 dakikalık grafik:

```
1.181 işlem · −46.74R · işlem başına −0.040R · isabet %44.5
```

### 2. Skor formülü ters çalışıyordu

Skor `L / (L + S) × 100` ile hesaplanıyordu — yani **oran** ölçüyordu.
Skor 100 "her şey mükemmel" değil, "karşı tarafta hiçbir kanıt yok" demekti;
bu da genelde hiçbir göstergenin konuşmadığı **zayıf** tabloda oluşuyordu.

Dört bağımsız veri kümesinde aynı sonuç çıktı:

| Skor | İşlem başına |
|---|---|
| 95-100 | −0.082R |
| 85-94 | −0.066R |
| 78-84 | +0.001R |
| 78 altı | **+0.272R** |

Formül mutlak güç ölçecek şekilde değiştirildi.

### 3. Asıl katil komisyondu

15 dakikalık grafikte 1.181 işlem × 0.035R = **41R işlem maliyeti**.
Toplam kaybın %87'si buradan geliyordu.

Komisyonun R cinsinden yükü `komisyon% ÷ stop%` olduğundan, daha uzun zaman
diliminde stop mesafesi genişler ve yük düşer:

| Zaman dilimi | Stop mesafesi | Komisyon yükü |
|---|---|---|
| 15 dakika | ~%3 | 0.033R |
| 4 saat | ~%9 | **0.011R** |

Sistem 4 saatlik grafiğe taşındı.

### 4. Sinyal mantığı rastgeleden ayırt edilemiyordu

Hipotez laboratuvarı, aynı çıkış yönetimiyle üç senaryoyu karşılaştırdı:

```
Bot sinyali    −0.045R
Ters çevrilmiş −0.052R
Rastgele giriş −0.066R  (± 0.045 — üç tekrarın sapması)
```

Fark, gürültünün yarısı kadardı. Bu, göstergeleri değiştirmenin işe
yaramayacağını gösterdi: sorun hangi göstergenin kullanıldığı değil,
yaklaşımın kendisiydi.

### 5. Mevcut durum

Filtreler yeniden tasarlandıktan sonra (7 aylık test, 4 saatlik grafik):

```
411 işlem · +34.06R · işlem başına +0.083R · en derin düşüş −16.4R
```

**Ama kanıtlanmış değil.** %95 güven aralığı `−0.033 … +0.198` — sıfırı hâlâ
kapsıyor. Ayrıca kârın tamamı 7 ayın 2'sinden geliyor. Kesinleşmesi için
~800-1000 işlemlik örneklem gerekiyor; şu an canlı ölçüm sürüyor.

### Tekrarlanan tek sağlam bulgu

Altı ayrı veri kümesinde **long tarafı short'u yendi** — üstelik test dönemi
düşüş piyasasıydı (BTC %19 aşağı). Sistem yalnızca long çalışacak şekilde
ayarlandı.

---

## Bu projede öğrendiklerim

- **Mantıklı görünmek yetmiyor.** Skor formülü de, ADX rejim ayrımı da makul
  fikirlerdi; ölçüldüklerinde biri ters çalışıyordu, diğeri fark yaratmadı.
- **Örneklem büyüklüğü olmadan sonuç yok.** Tek bir parametrenin parlaması
  neredeyse her zaman geçmişe uydurmadır; aranan şey komşu değerlerde de
  pozitif kalan bir aralıktır.
- **Kontrol grubu şart.** "Rastgele giriş ne yapardı?" sorusu, aylarca
  gösterge değiştirmekten daha bilgilendiriciydi.
- **Testin kendisi de hatalı olabilir.** Zaman stopu fiyat hareketinden önce
  kontrol edildiği için stoplar hiç tetiklenmiyordu; sonuç sistematik olarak
  iyi çıkıyordu. Hata bulunup sıralama düzeltildi.

---

## Kurulum

```bash
pip install fastapi uvicorn requests
python perpradar_web.py          # panel: http://localhost:8000
```

Geriye dönük test:

```bash
python perpradar_backtest.py --gun 180 --coin 40 --tf 4h \
       --zaman-stop 24 --ust-sure 72

python perpradar_backtest.py --sadece-tara     # parametre taraması
python perpradar_lab.py                        # rastgele/ters karşılaştırması
```

Ayarlar `perpradar_config.json` dosyasında tutulur (depoya dahil değildir).

---

## Uyarı

Bu yazılım bir analiz ve araştırma aracıdır. **Yatırım tavsiyesi değildir.**
Ürettiği sinyallerin kârlı olduğu kanıtlanmamıştır; yukarıdaki ölçümler
sonucun istatistiksel olarak sıfırdan ayırt edilemediğini göstermektedir.
Kaldıraçlı işlem yatırılan sermayenin tamamının kaybedilmesiyle sonuçlanabilir.

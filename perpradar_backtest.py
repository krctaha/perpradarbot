#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PERPRADAR — GERİYE DÖNÜK TEST (BACKTEST)
=========================================

Ne yapar:
  perpradar_web.py içindeki GERÇEK strateji kodunu okur (kopyalamaz — dosyadan
  çeker), geçmiş Binance verisi üzerinde adım adım çalıştırır ve karne üretir.
  Yani test ettiğin şey, sunucuda çalışan mantığın aynısıdır.

Neden önemli:
  Canlı test günde ~20 işlem üretiyor. Anlamlı bir örneklem için haftalar ve
  gerçek para gerekiyor. Bu betik aynı soruyu saatler içinde, sıfır riskle
  cevaplar.

Kurulum:
    python -m pip install requests

Kullanım:
    python perpradar_backtest.py                      # son 90 gün, 40 coin
    python perpradar_backtest.py --gun 180 --coin 60  # daha geniş
    python perpradar_backtest.py --tara                # parametre taraması
    python perpradar_backtest.py --sadece-veri         # sadece veriyi indir

Notlar:
  * Veri diske önbelleklenir (veri_onbellek/), ikinci çalıştırma hızlıdır.
  * Bir mumda hem stop hem hedef görülürse KÖTÜMSER varsayılır (önce stop).
  * Komisyon ve kayma hesaba katılır (varsayılan: toplam %0.10).
  * Bot dosyasına hiç dokunmaz, sadece okur.
"""

import argparse
import ast
import csv
import json
import math
import os
import sys
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

try:
    import requests
except ImportError:
    sys.exit("Kurulum gerekli:  python -m pip install requests")

FAPI = "https://fapi.binance.com"
TR_TZ = timezone(timedelta(hours=3))
ONBELLEK = "veri_onbellek"

# Bir mumda hem stop hem TP görülürse hangisi önce sayılsın?
# True = önce stop (kötümser, gerçekçi). False = önce TP (iyimser, yanıltıcı).
KOTUMSER = True


# ══════════════════════════════════════════════════════════════════════
#  1) STRATEJİYİ BOTUN KENDİ DOSYASINDAN ÇEK
# ══════════════════════════════════════════════════════════════════════

GEREKLI_FONKSIYONLAR = [
    "ema", "sma", "rsi_wilder", "atr_wilder", "macd_hist", "supertrend_dir",
    "fp", "stoch_rsi", "bollinger", "vwap_session", "rsi_divergence",
    "confirmed_pivots", "adx_wilder", "session_klines", "atr_regime", "vwap_bands", "analyze_market",
]


def strateji_yukle(bot_dosyasi):
    """perpradar_web.py'den strateji fonksiyonlarını ve varsayılan ayarları alır.

    Fonksiyonları kopyalamak yerine dosyadan okumak, testin her zaman
    canlı mantıkla aynı kalmasını garanti eder.
    """
    if not os.path.exists(bot_dosyasi):
        sys.exit(f"Bot dosyası bulunamadı: {bot_dosyasi}\n"
                 f"--bot ile yolunu ver, örn: --bot C:\\perpradar\\perpradar_web.py")

    kaynak = open(bot_dosyasi, encoding="utf-8").read()
    agac = ast.parse(kaynak)

    parcalar, defaults = [], None
    for dugum in agac.body:
        if isinstance(dugum, ast.FunctionDef) and dugum.name in GEREKLI_FONKSIYONLAR:
            parcalar.append(ast.get_source_segment(kaynak, dugum))
        elif isinstance(dugum, ast.Assign) and getattr(dugum.targets[0], "id", "") == "DEFAULTS":
            defaults = ast.literal_eval(dugum.value)

    if defaults is None:
        sys.exit("DEFAULTS bulunamadı — bot dosyası beklenenden farklı.")

    eksik = [f for f in GEREKLI_FONKSIYONLAR
             if not any(p.startswith(f"def {f}(") for p in parcalar)]
    if eksik:
        sys.exit(f"Şu fonksiyonlar bulunamadı: {', '.join(eksik)}")

    ns = {"math": math, "datetime": datetime, "timezone": timezone,
          "timedelta": timedelta, "TR_TZ": TR_TZ}
    exec("\n\n".join(parcalar), ns)

    # Sunucudaki GERÇEK ayarlar varsa onları kullan — varsayılanları değil.
    ayar_yolu = os.path.join(os.path.dirname(os.path.abspath(bot_dosyasi)),
                             "perpradar_config.json")
    if os.path.exists(ayar_yolu):
        try:
            canli = json.load(open(ayar_yolu, encoding="utf-8"))
            degisen = {k: (defaults.get(k), v) for k, v in canli.items()
                       if k in defaults and defaults[k] != v
                       and k not in ("bot_token", "chat_id", "panel_key")}
            defaults.update({k: v for k, v in canli.items() if k in defaults})
            if degisen:
                print(f"  Canlı ayarlar okundu: {ayar_yolu}")
                for k, (eski, yeni) in sorted(degisen.items()):
                    print(f"    {k}: {eski} -> {yeni}")
        except Exception as hata:
            print(f"  ! Ayar dosyası okunamadı ({hata}) — varsayılanlar kullanılıyor.")
    else:
        print("  Not: perpradar_config.json bulunamadı, bot varsayılanları kullanılıyor.")
        print("       Sunucudaki gerçek ayarlarla test için o dosyayı da yanına koy.")

    return ns, defaults


# ══════════════════════════════════════════════════════════════════════
#  2) VERİ İNDİRME (önbellekli)
# ══════════════════════════════════════════════════════════════════════

def _onbellek_yolu(sembol, aralik):
    os.makedirs(ONBELLEK, exist_ok=True)
    return os.path.join(ONBELLEK, f"{sembol}_{aralik}.json")


def mum_indir(oturum, sembol, aralik, baslangic_ms, bitis_ms, sessiz=False):
    """Binance'ten mum verisi çeker, diske önbelleğe alır."""
    yol = _onbellek_yolu(sembol, aralik)
    mumlar = []
    if os.path.exists(yol):
        try:
            mumlar = json.load(open(yol))
        except Exception:
            mumlar = []

    if mumlar and mumlar[0][0] <= baslangic_ms and mumlar[-1][0] >= bitis_ms - 2*60*60*1000:
        return [m for m in mumlar if baslangic_ms <= m[0] <= bitis_ms]

    mumlar, imlec, deneme = [], baslangic_ms, 0
    while imlec < bitis_ms:
        try:
            cevap = oturum.get(f"{FAPI}/fapi/v1/klines",
                               params={"symbol": sembol, "interval": aralik,
                                       "startTime": imlec, "limit": 1500},
                               timeout=20)
            if cevap.status_code == 429:
                time.sleep(20); continue
            cevap.raise_for_status()
            parca = cevap.json()
        except Exception as hata:
            deneme += 1
            if deneme > 3:
                if not sessiz:
                    print(f"    ! {sembol}: {hata}")
                break
            time.sleep(2 * deneme)
            continue
        if not parca:
            break
        mumlar.extend(parca)
        imlec = parca[-1][0] + 1
        deneme = 0
        time.sleep(0.12)

    # yalnız kapanmış mumlar, tekrarsız
    gorulen, temiz = set(), []
    for m in mumlar:
        if m[0] not in gorulen:
            gorulen.add(m[0]); temiz.append(m)
    temiz.sort(key=lambda m: m[0])

    try:
        json.dump(temiz, open(yol, "w"))
    except Exception:
        pass
    # Bellek tasarrufu: sadece gerekli 6 alan, metin yerine sayi olarak.
    # (strateji kodu k[0..5] kullanir; float(float) sorunsuz calisir)
    return [[float(x) for x in m[:6]]
            for m in temiz if baslangic_ms <= m[0] <= bitis_ms]


def evren_sec(oturum, adet, min_hacim):
    """En yüksek hacimli geçerli USDT-perp sözleşmelerini seçer."""
    try:
        cevap = oturum.get(f"{FAPI}/fapi/v1/exchangeInfo", timeout=20)
        cevap.raise_for_status()
        bilgi = cevap.json()
    except Exception as hata:
        sys.exit(
            "\n  Binance'e ulaşılamadı.\n"
            f"  Hata: {hata}\n\n"
            "  Olası sebepler:\n"
            "    * İnternet bağlantısı yok\n"
            "    * Bulunduğun ağ Binance'i engelliyor (VPN gerekebilir)\n"
            "    * Binance geçici bakımda\n\n"
            "  Bu betiği botun çalıştığı sunucuda denemek en garantisi:\n"
            "    scp -i ssh-key.key perpradar_backtest.py root@SUNUCU_IP:~/\n"
            "    ssh -i ssh-key.key root@SUNUCU_IP\n"
            "    ~/venv/bin/python perpradar_backtest.py --gun 90\n")
    gecerli = {s["symbol"] for s in bilgi["symbols"]
               if s.get("contractType") == "PERPETUAL"
               and s.get("status") == "TRADING"
               and s.get("quoteAsset") == "USDT"}
    tik = oturum.get(f"{FAPI}/fapi/v1/ticker/24hr", timeout=20).json()
    satirlar = [(t["symbol"], float(t.get("quoteVolume", 0)))
                for t in tik if t["symbol"] in gecerli
                and float(t.get("quoteVolume", 0)) >= min_hacim]
    satirlar.sort(key=lambda x: -x[1])
    return [s for s, _ in satirlar[:adet]]


# ══════════════════════════════════════════════════════════════════════
#  3) SİMÜLASYON
# ══════════════════════════════════════════════════════════════════════

class Islem:
    __slots__ = ("sym", "side", "entry", "sl", "sl0", "tps", "tp_hit", "be",
                 "acilis_ms", "skor", "btc15", "btc1h", "rsi")

    def __init__(self, sym, a, ms, btc15, btc1h):
        self.sym = sym
        self.side = a["side"]
        self.entry = a["entry"]
        self.sl = a["sl"]
        self.sl0 = a["sl"]
        self.tps = list(a["tps"])
        self.tp_hit = [False] * len(a["tps"])
        self.be = False
        self.acilis_ms = ms
        self.skor = a["score"]
        self.btc15 = btc15
        self.btc1h = btc1h
        self.rsi = a.get("rsi")


def gerceklesen_r(islem, cfg, kalan_r):
    """Botun _realized_r mantığı: her hedefte pozisyonun 1/n'i kapanır."""
    mults = cfg["tp_r_mults"]
    n = len(mults)
    vurulan = [j for j, x in enumerate(islem.tp_hit) if x]
    alinan = sum(mults[j] for j in vurulan) / n
    kalan = (n - len(vurulan)) / n
    return round(alinan + kalan * kalan_r, 4)


def btc_yon_15(kapanislar, i, ema_fn):
    if i < 51:
        return 0, 0.0
    dilim = kapanislar[:i+1]
    e50 = ema_fn(dilim, 50)
    if e50[i] is None:
        return 0, 0.0
    return (1 if dilim[i] > e50[i] else -1), 0.0


def btc_yon_1h(kapanislar, i, ema_fn):
    if i < 51:
        return 0
    dilim = kapanislar[:i+1]
    e20, e50 = ema_fn(dilim, 20), ema_fn(dilim, 50)
    if e20[i] is None or e50[i] is None:
        return 0
    f = dilim[i]
    if f > e20[i] > e50[i]:
        return 1
    if f < e20[i] < e50[i]:
        return -1
    return 0


def simule_et(veri, btc15_serisi, cfg, ns, komisyon_pct, ilerleme=True):
    """Zaman çizgisi boyunca yürüyerek botun tarama döngüsünü taklit eder.

    komisyon_pct: gidiş-dönüş komisyon+kayma YÜZDESİ (örn. 0.10).
    Her işlem için R cinsine kendi stop mesafesiyle çevrilir:
        komisyon_R = komisyon% / stop%
    Bu şart: 4 saatlik grafikte stop daha geniştir, dolayısıyla aynı yüzde
    komisyon çok daha az R yer. Sabit R kullanmak zaman dilimi
    karşılaştırmasını yanlış gösterirdi.
    """
    def _kom(t):
        try:
            stop_pct = abs(float(t.entry) - float(t.sl0)) / float(t.entry) * 100
            return komisyon_pct / max(0.05, stop_pct)
        except Exception:
            return 0.0
    analyze = ns["analyze_market"]
    ema_fn = ns["ema"]

    # tüm zaman damgalarını birleştir
    tum_ms = sorted({m[0] for mumlar in veri.values() for m in mumlar})
    if not tum_ms:
        return [], []

    # sembol -> {ms: index}
    indeks = {s: {m[0]: k for k, m in enumerate(mumlar)}
              for s, mumlar in veri.items()}

    acik = {}
    kapanan = []
    cooldown = {}
    gunluk = defaultdict(int)
    kayip_serisi = 0
    fren_bitis = 0
    arastirma_profili = bool(cfg.get("_research_profile"))
    ozdenetim = {"sinyal_aday": 0, "btc_elendi": 0, "giris_sapma_elendi": 0,
                 "limit_elendi": 0, "cooldown_elendi": 0,
                 "fren_elendi": 0, "gunluk_elendi": 0}

    baslangic = 60  # ilk mumlar indikatör ısınması için
    toplam = len(tum_ms)

    for adim, ms in enumerate(tum_ms):
        if ilerleme and adim % max(1, toplam // 20) == 0:
            yuzde = int(adim / toplam * 100)
            print(f"\r    simülasyon %{yuzde:>3} · açık {len(acik):>2} · "
                  f"kapanan {len(kapanan):>4}", end="", flush=True)

        gun = datetime.fromtimestamp(ms/1000, TR_TZ).strftime("%Y-%m-%d")

        # ---------- 1) AÇIK İŞLEMLERİ TAKİP ET ----------
        for sym in list(acik.keys()):
            t = acik[sym]
            k = indeks.get(sym, {}).get(ms)
            if k is None:
                continue
            mum = veri[sym][k]
            yuksek, dusuk = float(mum[2]), float(mum[3])
            kapanis = float(mum[4])
            uzun = t.side == "LONG"
            mults = cfg["tp_r_mults"]
            risk = abs(t.entry - t.sl0)
            if risk <= 0:
                del acik[sym]; continue

            # --- stop / hedef ---
            stop = t.entry if t.be else t.sl
            stop_vurdu = (dusuk <= stop) if uzun else (yuksek >= stop)
            ilk_hedef_vurdu = False
            for j, hedef in enumerate(t.tps):
                if t.tp_hit[j]:
                    continue
                if (yuksek >= hedef) if uzun else (dusuk <= hedef):
                    ilk_hedef_vurdu = True
                    break

            if stop_vurdu and (KOTUMSER or not ilk_hedef_vurdu):
                if t.be:
                    r = gerceklesen_r(t, cfg, 0.0)
                    sonuc = f"BAŞABAŞ (TP{sum(t.tp_hit)})"
                else:
                    r = -1.0
                    sonuc = "STOP"
                kapanan.append(_kayit(t, ms, r - _kom(t), sonuc, cfg))
                kayip_serisi = kayip_serisi + 1 if r < 0 else 0
                del acik[sym]
                continue

            # hedefleri sırayla işaretle
            for j, hedef in enumerate(t.tps):
                if t.tp_hit[j]:
                    continue
                if (yuksek >= hedef) if uzun else (dusuk <= hedef):
                    t.tp_hit[j] = True
                    if j == 0 and not t.be:
                        t.be = True
                        t.sl = t.entry

            # --- ZAMAN STOPU ---
            # KRİTİK SIRA: mum içinde önce fiyat hareket eder, sonra mum kapanır.
            # Bu yüzden stop/hedef kontrolü ÖNCE yapılır, zaman stopu SONRA.
            # (Tersi yapılırsa, zaman stopu fiyatın vurduğu stopu görmezden gelir
            #  ve sonuçlar sistematik olarak iyi çıkar — sahte kâr.)
            yas_sa = (ms - t.acilis_ms) / 3600000
            ts = float(cfg.get("time_stop_hours", 6))
            mh = float(cfg.get("max_hold_hours", 12))
            zaman_doldu = None
            if ts > 0 and yas_sa >= ts and not t.be:
                zaman_doldu = f"ZAMAN STOPU ({ts:.0f}sa)"
            elif mh > 0 and yas_sa >= mh:
                zaman_doldu = f"ÜST SÜRE ({mh:.0f}sa)"
            if zaman_doldu and not all(t.tp_hit):
                fark = (kapanis - t.entry) if uzun else (t.entry - kapanis)
                anlik = fark / risk
                r = gerceklesen_r(t, cfg, anlik) if t.be else round(anlik, 4)
                kapanan.append(_kayit(t, ms, r - _kom(t), zaman_doldu, cfg))
                kayip_serisi = kayip_serisi + 1 if r < 0 else 0
                del acik[sym]
                continue

            if all(t.tp_hit):
                r = gerceklesen_r(t, cfg, mults[-1])
                kapanan.append(_kayit(t, ms, r - _kom(t), "TÜM HEDEFLER", cfg))
                kayip_serisi = 0
                del acik[sym]

        # ---------- 2) YENİ SİNYAL ARA ----------
        if adim < baslangic:
            continue

        bi = btc15_serisi.get(ms)
        if bi is None:
            continue
        btc_dir, btc_htf = bi

        if fren_bitis > ms:
            ozdenetim["fren_elendi"] += 1
            continue
        if cfg["max_signals_per_day"] > 0 and gunluk[gun] >= cfg["max_signals_per_day"]:
            ozdenetim["gunluk_elendi"] += 1
            continue

        bu_turda = 0
        for sym, mumlar in veri.items():
            if bu_turda >= int(cfg.get("max_new_per_cycle", 1)):
                break
            if sym in acik:
                continue
            k = indeks.get(sym, {}).get(ms)
            if k is None or k < 60:
                continue

            # k mumunun açılışındayız; yalnız k-1 kapanmış mumu analiz edilir.
            pencere = mumlar[max(0, k-220):k+1]
            if len(pencere) < 62:
                continue
            try:
                a = analyze(cfg, pencere, None)
            except Exception:
                continue
            if arastirma_profili and a is not None:
                temiz = []
                for engel in a.get("blockers", []):
                    if engel.startswith("RSI aşırı"):
                        r = a.get("rsi")
                        if r is not None and ((a["side"] == "LONG" and r <= 85) or
                                              (a["side"] == "SHORT" and r >= 15)):
                            continue
                    if "divergence" in engel and a.get("score", 0) >= 75:
                        continue
                    if "ATR düşük rejim" in engel and a.get("score", 0) >= 65:
                        continue
                    temiz.append(engel)
                a["blockers"] = temiz
                a["fires"] = not temiz
            if a is None or not a["fires"]:
                continue

            ozdenetim["sinyal_aday"] += 1

            # --- BTC hizası: mevcut profil katı, araştırma profili kademeli ---
            if cfg.get("btc_trend_filter", 1) and btc_dir != 0:
                if (a["side"] == "LONG" and btc_dir == -1) or                    (a["side"] == "SHORT" and btc_dir == 1):
                    if not arastirma_profili or a["score"] < 65:
                        ozdenetim["btc_elendi"] += 1; continue
            if btc_htf != 0:
                if (a["side"] == "LONG" and btc_htf == -1) or                    (a["side"] == "SHORT" and btc_htf == 1):
                    if not arastirma_profili or a["score"] < 75:
                        ozdenetim["btc_elendi"] += 1; continue
            elif cfg.get("btc_trend_filter", 1):
                if arastirma_profili:
                    if a["score"] < 60:
                        ozdenetim["btc_elendi"] += 1; continue
                else:
                    if a["score"] < 78: continue
                    if a.get("rsi") is None: continue
                    if a["side"] == "LONG" and a["rsi"] < 52: continue
                    if a["side"] == "SHORT" and a["rsi"] > 48: continue

            # Canlı r14 ile aynı: sonraki mum açılışı gerçek giriş fiyatıdır.
            canli = float(mumlar[k][1])
            kurulum = float(a["entry"])
            yon = 1 if a["side"] == "LONG" else -1
            sapma = (canli-kurulum)/kurulum*100*yon
            if sapma > float(cfg.get("max_entry_chase_pct", 0.75)) or                sapma < -float(cfg.get("max_entry_pullback_pct", 2.0)):
                ozdenetim["giris_sapma_elendi"] += 1
                continue
            risk = canli*float(a["sl_pct"])/100
            a["entry"] = canli
            a["sl"] = canli-risk if a["side"] == "LONG" else canli+risk
            a["tps"] = [(canli+m*risk) if a["side"] == "LONG" else (canli-m*risk)
                        for m in cfg["tp_r_mults"]]

            izin = str(cfg.get("allowed_sides", "both")).lower()
            if izin == "long" and a["side"] != "LONG": continue
            if izin == "short" and a["side"] != "SHORT": continue

            tavan = int(cfg.get("max_open_total", 4))
            if tavan > 0 and len(acik) >= tavan:
                ozdenetim["limit_elendi"] += 1; continue
            yon_tavan = cfg.get("max_open_per_side", 3)
            if yon_tavan > 0:
                ayni = sum(1 for x in acik.values() if x.side == a["side"])
                if ayni >= yon_tavan:
                    ozdenetim["limit_elendi"] += 1; continue

            cd = cooldown.get(sym)
            if cd and cd[0] == a["side"] and (ms - cd[1]) < cfg["cooldown_min"]*60000:
                ozdenetim["cooldown_elendi"] += 1; continue

            cooldown[sym] = (a["side"], ms)
            yeni = Islem(sym, a, ms, btc_dir, btc_htf)
            acik[sym] = yeni
            gunluk[gun] += 1
            bu_turda += 1

            # Giriş yapılan 4s mumun stop/hedef hareketini atlama.
            yuksek, dusuk = float(mumlar[k][2]), float(mumlar[k][3])
            uzun = yeni.side == "LONG"
            stop_vurdu = (dusuk <= yeni.sl) if uzun else (yuksek >= yeni.sl)
            tp_var = any((yuksek >= x) if uzun else (dusuk <= x) for x in yeni.tps)
            if stop_vurdu and (KOTUMSER or not tp_var):
                kapanan.append(_kayit(yeni, ms, -1.0-_kom(yeni), "STOP", cfg))
                kayip_serisi += 1
                del acik[sym]
            else:
                for j, hedef in enumerate(yeni.tps):
                    if (yuksek >= hedef) if uzun else (dusuk <= hedef):
                        yeni.tp_hit[j] = True
                        if j == 0:
                            yeni.be = True; yeni.sl = yeni.entry
                if all(yeni.tp_hit):
                    r = gerceklesen_r(yeni, cfg, cfg["tp_r_mults"][-1])
                    kapanan.append(_kayit(yeni, ms, r-_kom(yeni), "TÜM HEDEFLER", cfg))
                    kayip_serisi = 0
                    del acik[sym]

        # kayıp serisi freni
        if kayip_serisi >= int(cfg.get("loss_streak_pause", 3)) > 0:
            fren_bitis = ms + int(float(cfg.get("loss_pause_hours", 6)) * 3600000)
            kayip_serisi = 0

    if ilerleme:
        print(f"\r    simülasyon %100 · kapanan {len(kapanan):>4}                    ")
    return kapanan, ozdenetim


def _kayit(t, kapanis_ms, r, sonuc, cfg):
    return {
        "acilis": datetime.fromtimestamp(t.acilis_ms/1000, TR_TZ).strftime("%Y-%m-%d %H:%M"),
        "kapanis": datetime.fromtimestamp(kapanis_ms/1000, TR_TZ).strftime("%Y-%m-%d %H:%M"),
        "sure_dk": int((kapanis_ms - t.acilis_ms)/60000),
        "coin": t.sym, "yon": t.side, "giris": t.entry, "stop": t.sl0,
        "skor": t.skor, "btc15": t.btc15, "btc1h": t.btc1h, "rsi": t.rsi,
        "tp": sum(t.tp_hit), "sonuc": sonuc, "r": round(r, 4),
    }


# ══════════════════════════════════════════════════════════════════════
#  4) RAPOR
# ══════════════════════════════════════════════════════════════════════

def _ozet(g):
    if not g:
        return None
    net = sum(x["r"] for x in g)
    kar = sum(1 for x in g if x["r"] > 0)
    return {"n": len(g), "net": net, "basina": net/len(g),
            "isabet": kar/len(g)*100}


def _satir(ad, g, genislik=30):
    o = _ozet(g)
    if not o:
        print(f"  {ad:<{genislik}}  —")
        return
    print(f"  {ad:<{genislik}} {o['n']:>5} işlem | net {o['net']:>+9.2f}R | "
          f"başına {o['basina']:>+6.3f}R | isabet %{o['isabet']:>4.0f}")


def rapor(kapanan, ozdenetim, cfg, baslik="SONUÇ"):
    print("\n" + "=" * 78)
    print(f"  {baslik}")
    print("=" * 78)

    if not kapanan:
        print("\n  Hiç işlem üretilmedi. Filtreler çok katı olabilir.")
        if ozdenetim:
            print("  Eleme sayaçları:", ozdenetim)
        return

    kapanan.sort(key=lambda x: x["kapanis"])
    net = sum(x["r"] for x in kapanan)
    kar = [x for x in kapanan if x["r"] > 0]
    zarar = [x for x in kapanan if x["r"] < 0]

    # düşüş (drawdown) ve en uzun kayıp serisi
    zirve, dusus, kum = 0.0, 0.0, 0.0
    seri, en_uzun_seri = 0, 0
    for x in kapanan:
        kum += x["r"]
        zirve = max(zirve, kum)
        dusus = min(dusus, kum - zirve)
        if x["r"] < 0:
            seri += 1; en_uzun_seri = max(en_uzun_seri, seri)
        else:
            seri = 0

    ort_kar = sum(x["r"] for x in kar)/len(kar) if kar else 0
    ort_zarar = sum(x["r"] for x in zarar)/len(zarar) if zarar else 0
    beklenti = net/len(kapanan)

    print(f"\n  Toplam işlem     : {len(kapanan)}")
    print(f"  Net sonuç        : {net:+.2f}R")
    print(f"  İşlem başına     : {beklenti:+.3f}R   <<< ASIL RAKAM")
    print(f"  İsabet           : %{len(kar)/len(kapanan)*100:.1f}  "
          f"({len(kar)} kâr · {len(zarar)} zarar)")
    print(f"  Ortalama kâr     : {ort_kar:+.2f}R")
    print(f"  Ortalama zarar   : {ort_zarar:+.2f}R")
    if ort_zarar:
        print(f"  Kâr/zarar oranı  : {abs(ort_kar/ort_zarar):.2f}")
    print(f"  En derin düşüş   : {dusus:.2f}R")
    print(f"  En uzun kayıp    : {en_uzun_seri} işlem üst üste")
    print(f"  Tarih aralığı    : {kapanan[0]['kapanis'][:10]} → {kapanan[-1]['kapanis'][:10]}")

    if beklenti > 0.02:
        yorum = "POZİTİF — bu mantığın ölçülebilir bir üstünlüğü var."
    elif beklenti > -0.02:
        yorum = "NÖTR — komisyon sonrası başabaş. Üstünlük yok."
    else:
        yorum = "NEGATİF — bu mantık uzun vadede para kaybettiriyor."
    print(f"\n  >>> {yorum}")

    print("\n  YÖNE GÖRE")
    for y in ("LONG", "SHORT"):
        _satir(y, [x for x in kapanan if x["yon"] == y])

    print("\n  SKORA GÖRE")
    for lo, hi, ad in [(95, 101, "95-100"), (85, 95, "85-94"),
                       (78, 85, "78-84"), (0, 78, "78 altı")]:
        _satir(ad, [x for x in kapanan
                    if x["skor"] is not None and lo <= x["skor"] < hi])

    print("\n  BTC 1sa TEYİDİ")
    _satir("1sa aynı yön", [x for x in kapanan if x["btc1h"] != 0 and
           ((x["yon"] == "LONG" and x["btc1h"] == 1) or
            (x["yon"] == "SHORT" and x["btc1h"] == -1))])
    _satir("1sa karışık", [x for x in kapanan if x["btc1h"] == 0])

    print("\n  SONUÇ TÜRÜNE GÖRE")
    tur = defaultdict(list)
    for x in kapanan:
        anahtar = ("Stop" if x["sonuc"] == "STOP" else
                   "Başabaş" if "BAŞABAŞ" in x["sonuc"] else
                   "Zaman stopu" if "ZAMAN" in x["sonuc"] or "SÜRE" in x["sonuc"] else
                   "Tüm hedefler")
        tur[anahtar].append(x)
    for ad in ("Stop", "Başabaş", "Zaman stopu", "Tüm hedefler"):
        _satir(ad, tur.get(ad, []))

    print("\n  AYA GÖRE")
    aylar = defaultdict(list)
    for x in kapanan:
        aylar[x["kapanis"][:7]].append(x)
    for ay in sorted(aylar):
        _satir(ay, aylar[ay])

    if ozdenetim:
        print("\n  ELEME SAYAÇLARI (kaç aday hangi filtreye takıldı)")
        for k, v in ozdenetim.items():
            print(f"    {k:<20} {v}")


def csv_yaz(kapanan, yol):
    if not kapanan:
        return
    sutunlar = ["acilis", "kapanis", "sure_dk", "coin", "yon", "giris", "stop",
                "skor", "btc15", "btc1h", "rsi", "tp", "sonuc", "r"]
    with open(yol, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=sutunlar, delimiter=";",
                           extrasaction="ignore")
        w.writeheader()
        w.writerows(kapanan)
    print(f"\n  İşlem listesi yazıldı: {yol}")


# ══════════════════════════════════════════════════════════════════════
#  5) ANA AKIŞ
# ══════════════════════════════════════════════════════════════════════

def main():
    ap = argparse.ArgumentParser(description="PerpRadar geriye dönük test")
    ap.add_argument("--bot", default="perpradar_web.py", help="bot dosyasının yolu")
    ap.add_argument("--gun", type=int, default=90, help="kaç günlük geçmiş")
    ap.add_argument("--coin", type=int, default=40, help="kaç coin taransın")
    ap.add_argument("--tf", default=None,
                    help="zaman dilimi (15m/30m/1h/2h/4h) — botun ayarını geçersiz kılar")
    ap.add_argument("--zaman-stop", type=float, default=None,
                    help="zaman stopu (saat). 4h grafikte 4 saat = 1 mum olur; "
                         "uzun zaman diliminde bunu mutlaka büyüt (örn. 48)")
    ap.add_argument("--ust-sure", type=float, default=None,
                    help="üst tutma süresi (saat)")
    ap.add_argument("--komisyon", type=float, default=0.10,
                    help="gidiş-dönüş komisyon+kayma yüzdesi")
    ap.add_argument("--tara", action="store_true", help="parametre taraması yap")
    ap.add_argument("--sadece-tara", action="store_true",
                    help="ana testi atla, doğrudan parametre taramasını çalıştır")
    ap.add_argument("--tara-cikti", default="tarama_sonuc.txt",
                    help="tarama sonuçlarının yazılacağı dosya")
    ap.add_argument("--sadece-veri", action="store_true", help="sadece veriyi indir")
    ap.add_argument("--csv", default="backtest_islemler.csv")
    ap.add_argument("--profil", choices=("mevcut", "onerilen"), default="mevcut",
                    help="mevcut canlı filtreler veya önerilen araştırma akışı")
    args = ap.parse_args()

    print("=" * 78)
    print("  PERPRADAR — GERİYE DÖNÜK TEST")
    print("=" * 78)

    ns, cfg = strateji_yukle(args.bot)
    if args.profil == "onerilen":
        cfg.update({"vol_confirm": 0.8, "smart_stop_min_score": 65,
                    "smart_stop_min_vol": 0.8, "_research_profile": 1})
        print("  Profil: ÖNERİLEN — RSI/divergence/BTC tekrar vetoları kademeli")
    else:
        cfg["_research_profile"] = 0
        print("  Profil: MEVCUT CANLI")
    if args.tf:
        if args.tf not in ("5m", "15m", "30m", "1h", "2h", "4h", "6h"):
            sys.exit(f"Geçersiz zaman dilimi: {args.tf}")
        print(f"\n  Zaman dilimi geçersiz kılındı: {cfg['timeframe']} -> {args.tf}")
        cfg["timeframe"] = args.tf
    if args.zaman_stop is not None:
        cfg["time_stop_hours"] = args.zaman_stop
    if args.ust_sure is not None:
        cfg["max_hold_hours"] = args.ust_sure

    # Uyarı: zaman stopu mum boyutuna göre çok kısaysa strateji test edilemez.
    _dk = {"5m": 5, "15m": 15, "30m": 30, "1h": 60, "2h": 120,
           "4h": 240, "6h": 360}.get(cfg["timeframe"], 15)
    _bar = cfg.get("time_stop_hours", 0) * 60 / _dk
    if 0 < _bar < 4:
        print(f"\n  !! UYARI: zaman stopu {cfg['time_stop_hours']:.0f} saat = "
              f"sadece {_bar:.1f} mum.")
        print(f"     İşlemler stop/hedefe varamadan kapanır, strateji test edilmiş")
        print(f"     olmaz. --zaman-stop ile büyüt (öneri: en az "
              f"{int(_dk*8/60) or 1} saat).")
    print(f"\n  Strateji okundu: {args.bot}")
    print(f"  Zaman dilimi {cfg['timeframe']} · skor eşiği {cfg['score_threshold']} · "
          f"stop {cfg['sl_atr_mult']}xATR · zaman stopu {cfg.get('time_stop_hours','—')}sa")

    oturum = requests.Session()
    oturum.headers.update({"User-Agent": "PerpRadarBacktest/1.0"})

    dakika = {"5m": 5, "15m": 15, "30m": 30, "1h": 60, "2h": 120,
              "4h": 240, "6h": 360}.get(cfg["timeframe"], 15)
    bitis = int(time.time() * 1000)
    baslangic = bitis - args.gun * 86400000
    isinma = baslangic - 250 * dakika * 60000   # indikatör ısınma payı

    print(f"\n  Evren seçiliyor (en hacimli {args.coin} USDT-perp)…")
    semboller = evren_sec(oturum, args.coin, cfg["min_quote_vol"])
    print(f"  {len(semboller)} coin: {', '.join(semboller[:8])}…")

    print(f"\n  Veri indiriliyor ({args.gun} gün, {cfg['timeframe']})…")
    veri = {}
    for i, s in enumerate(semboller, 1):
        print(f"\r    {i}/{len(semboller)}  {s:<14}", end="", flush=True)
        mumlar = mum_indir(oturum, s, cfg["timeframe"], isinma, bitis, sessiz=True)
        if len(mumlar) > 300:
            veri[s] = mumlar
    print(f"\r    {len(veri)} coin indirildi.                    ")

    print("  BTC referansı indiriliyor…")
    btc15 = mum_indir(oturum, "BTCUSDT", cfg["timeframe"], isinma, bitis)
    btc1h = mum_indir(oturum, "BTCUSDT", "1h", isinma, bitis)

    if args.sadece_veri:
        print("\n  Veri hazır (veri_onbellek/). Testi çalıştırmak için --sadece-veri olmadan çalıştır.")
        return

    # BTC yön serilerini önceden hesapla
    print("  BTC trend serisi hesaplanıyor…")
    ema_fn = ns["ema"]
    k15 = [float(m[4]) for m in btc15]
    k1h = [float(m[4]) for m in btc1h]
    e50_15 = ema_fn(k15, 50)
    e20_1h, e50_1h = ema_fn(k1h, 20), ema_fn(k1h, 50)

    htf_zaman = [m[0] for m in btc1h]
    def htf_yon_ms(ms):
        # o ana kadar KAPANMIŞ son 1s mumu
        lo, hi = 0, len(htf_zaman) - 1
        idx = -1
        while lo <= hi:
            orta = (lo + hi) // 2
            if htf_zaman[orta] + 3600000 <= ms:
                idx = orta; lo = orta + 1
            else:
                hi = orta - 1
        if idx < 51 or e20_1h[idx] is None or e50_1h[idx] is None:
            return 0
        f = k1h[idx]
        if f > e20_1h[idx] > e50_1h[idx]: return 1
        if f < e20_1h[idx] < e50_1h[idx]: return -1
        return 0

    btc_serisi = {}
    # i mumunun açılışında yalnız i-1 kapanışı bilinir.
    for i in range(1, len(btc15)):
        j = i - 1
        if j < 51 or e50_15[j] is None:
            continue
        yon = 1 if k15[j] > e50_15[j] else -1
        giris_ms = btc15[i][0]
        btc_serisi[giris_ms] = (yon, htf_yon_ms(giris_ms))
    print(f"  {len(btc_serisi)} BTC noktası hazır.")

    # Komisyon her işlemde kendi stop mesafesine göre hesaplanır (simule_et içinde).
    komisyon_r = args.komisyon

    if not args.sadece_tara:
        print(f"\n  Simülasyon başlıyor (komisyon+kayma %{args.komisyon} gidiş-dönüş,"
              f" her işlemde kendi stop mesafesine göre)…")
        kapanan, ozdenetim = simule_et(veri, btc_serisi, cfg, ns, komisyon_r)
        rapor(kapanan, ozdenetim, cfg,
              f"MEVCUT AYARLARLA SONUÇ ({args.gun} gün · {len(veri)} coin)")
        csv_yaz(kapanan, args.csv)
    else:
        print("\n  Ana test atlandı (--sadece-tara). Doğrudan taramaya geçiliyor.")
        args.tara = True

    # ---------------- parametre taraması ----------------
    if args.tara:
        baslik = "\n" + "=" * 78 + "\n  PARAMETRE TARAMASI\n" + "=" * 78
        aciklama = ("  Not: en iyi görünen tek değer geçmişe uydurma olabilir.\n"
                    "  Aranan şey, komşu ayarlarda da pozitif kalan bir ARALIK.\n")
        print(baslik); print(aciklama, flush=True)
        dosya = open(args.tara_cikti, "w", encoding="utf-8")
        dosya.write(baslik + "\n" + aciklama + "\n")
        dosya.flush()

        taramalar = [
            ("score_threshold", [70, 75, 80, 85, 90]),
            ("time_stop_hours", [2, 3, 4, 6, 9, 12]),
            ("sl_atr_mult", [1.6, 2.0, 2.6, 3.2]),
            ("max_signals_per_day", [0, 3, 5, 8]),
            ("allowed_sides", ["both", "long", "short"]),
            ("min_abs_score", [30, 40, 50, 60]),
        ]
        toplam = sum(len(v) for _, v in taramalar)
        sayac = 0
        for anahtar, degerler in taramalar:
            basl = f"\n  ── {anahtar} ──"
            print(basl, flush=True); dosya.write(basl + "\n")
            for d in degerler:
                sayac += 1
                print(f"    [{sayac}/{toplam}] {anahtar}={d} çalışıyor…",
                      end="\r", flush=True)
                deneme = dict(cfg); deneme[anahtar] = d
                k, _ = simule_et(veri, btc_serisi, deneme, ns,
                                 komisyon_r, ilerleme=False)
                o = _ozet(k)
                if o:
                    satir = (f"    {anahtar}={str(d):<6} {o['n']:>5} işlem | "
                             f"net {o['net']:>+8.2f}R | başına {o['basina']:>+6.3f}R | "
                             f"isabet %{o['isabet']:>4.0f}")
                else:
                    satir = f"    {anahtar}={str(d):<6}  işlem üretmedi"
                print(" " * 60, end="\r")
                print(satir, flush=True)
                dosya.write(satir + "\n"); dosya.flush()
        dosya.write("\n")
        dosya.close()
        print(f"\n  Tarama sonuçları dosyaya da yazıldı: {args.tara_cikti}", flush=True)

    print("\n" + "=" * 78)
    print("  BİTTİ")
    print("=" * 78)


if __name__ == "__main__":
    main()

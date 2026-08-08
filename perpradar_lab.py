#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PERPRADAR — HİPOTEZ LABORATUVARI
=================================

Neden var:
  Parametre taraması gösterdi ki ayarları değiştirmek sonucu değiştirmiyor
  (skor eşiği 70→90: -0.091 → -0.093). Düz bir parametre yüzeyi, o yaklaşımda
  bilgi olmadığının işaretidir. Bu betik, indikatör değiştirmeden ÖNCE
  cevaplanması gereken soruyu cevaplar:

      "Sinyal mantığımız rastgeleden daha mı iyi?"

Ne yapar:
  Aynı motor, aynı veri, aynı çıkış yönetimi — sadece GİRİŞ kararı değişir:

    1. MEVCUT     : botun kendi sinyali (temel çizgi)
    2. TERS       : aynı sinyal, yönü çevrilmiş
    3. RASTGELE   : sinyal yok, tesadüfen giriş (KONTROL GRUBU)
    4. HEP LONG   : sinyal yok, hep alış
    5. HEP SHORT  : sinyal yok, hep satış

  Rastgele grubu bilim tarafı: bir ilacın işe yarayıp yaramadığını
  plasebo ile karşılaştırarak anlarsın. Burada plasebo = rastgele giriş.

Nasıl okunur:
    MEVCUT ≈ RASTGELE  -> sinyal mantığı hiçbir şey katmıyor
    MEVCUT < RASTGELE  -> mantık aktif olarak zarar veriyor (ters çalışıyor)
    MEVCUT > RASTGELE  -> mantık bilgi taşıyor, komisyonu aşamıyor (düzeltilebilir)
    TERS   > 0         -> mantık doğru ama yönü ters (nadir ama olur)

Kullanım:
    python perpradar_lab.py                      # 90 gün, 40 coin
    python perpradar_lab.py --gun 180 --coin 60
    python perpradar_lab.py --tekrar 5           # rastgeleyi 5 kez çalıştır

Not: veri önbelleği (veri_onbellek/) backtest betiğiyle ortaktır, ikinci
     çalıştırmada indirme yapmaz.
"""

import argparse
import importlib.util
import os
import random
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone

TR_TZ = timezone(timedelta(hours=3))


def bt_yukle(yol="perpradar_backtest.py"):
    """Geriye dönük test betiğini modül olarak yükler (kodu tekrarlamamak için)."""
    if not os.path.exists(yol):
        sys.exit(f"Bulunamadı: {yol}\n"
                 f"perpradar_lab.py, perpradar_backtest.py ile aynı klasörde olmalı.")
    ad = sys.argv
    sys.argv = [yol]
    try:
        spec = importlib.util.spec_from_file_location("bt", yol)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
    finally:
        sys.argv = ad
    return m


# ══════════════════════════════════════════════════════════════════════
#  GİRİŞ KARARINI DEĞİŞTİREN SARMALAYICILAR
# ══════════════════════════════════════════════════════════════════════

def sarmala_onbellek(orijinal):
    """analyze_market sonuçlarını saklar.

    Laboratuvarda 7 deney AYNI veriyle, AYNI ayarlarla çalışıyor — tek fark
    giriş kararı. Yani indikatör hesabı 7 kez tekrarlanıyordu. Bir kez
    hesaplayıp saklamak testi kat kat hızlandırır.

    (Sadece cfg sabit kaldığında geçerlidir. Laboratuvarda tek değişen
    btc_trend_filter, o da analyze_market'in dışında uygulanıyor.)
    """
    kutu = {}

    def onbellekli(cfg, kl, funding):
        son = kl[-1]
        anahtar = (son[0], son[4], son[2])   # zaman + kapanış + yüksek
        if anahtar in kutu:
            a = kutu[anahtar]
            return None if a is None else dict(a)
        a = orijinal(cfg, kl, funding)
        kutu[anahtar] = a
        return None if a is None else dict(a)

    onbellekli.kutu = kutu
    return onbellekli


def sarmala_ters(orijinal):
    """Aynı sinyal, yönü çevrilmiş. Stop ve hedefler girişe göre aynalanır,
    böylece R mesafeleri birebir korunur — tek değişen yön."""
    def ters(cfg, kl, funding):
        a = orijinal(cfg, kl, funding)
        if a is None or not a.get("fires"):
            return a
        b = dict(a)
        b["side"] = "SHORT" if a["side"] == "LONG" else "LONG"
        e = float(a["entry"])
        b["sl"] = 2*e - float(a["sl"])
        b["tps"] = [2*e - float(t) for t in a["tps"]]
        return b
    return ters


def sarmala_rastgele(orijinal, olasilik, yon_secici, tohum=42):
    """Sinyal mantığını yok sayar; rastgele anlarda giriş üretir.

    Stop mesafesi ve hedefler orijinal mantıkla AYNI şekilde hesaplanır —
    böylece tek fark 'ne zaman ve hangi yöne girildiği' olur. Çıkış
    yönetiminin katkısı ile giriş mantığının katkısı bu sayede ayrışır.
    """
    rnd = random.Random(tohum)

    def rastgele(cfg, kl, funding):
        a = orijinal(cfg, kl, funding)
        if a is None:
            return None
        b = dict(a)
        if rnd.random() > olasilik:
            b["fires"] = False
            return b
        istenen = yon_secici(rnd)
        b["fires"] = True
        b["blockers"] = []
        if istenen != a["side"]:
            e = float(a["entry"])
            b["side"] = istenen
            b["sl"] = 2*e - float(a["sl"])
            b["tps"] = [2*e - float(t) for t in a["tps"]]
        return b
    return rastgele


# ══════════════════════════════════════════════════════════════════════
#  RAPOR
# ══════════════════════════════════════════════════════════════════════

def ozet_satiri(bt, ad, kapanan, genislik=26):
    o = bt._ozet(kapanan)
    if not o:
        return f"  {ad:<{genislik}}  işlem üretmedi"
    stop = sum(1 for x in kapanan if x["r"] <= -0.99)
    return (f"  {ad:<{genislik}} {o['n']:>5} işlem | net {o['net']:>+8.2f}R | "
            f"başına {o['basina']:>+6.3f}R | isabet %{o['isabet']:>4.0f} | "
            f"tam stop %{round(stop/o['n']*100):>3}")


def yorumla(mevcut, rastgele_ort, ters):
    """Sonuçları düz Türkçeyle yorumlar."""
    fark = mevcut - rastgele_ort
    satirlar = []
    satirlar.append("")
    satirlar.append("  " + "─" * 74)
    satirlar.append("  NE ANLAMA GELİYOR")
    satirlar.append("  " + "─" * 74)
    satirlar.append(f"    Mevcut sinyal      : {mevcut:+.4f}R / işlem")
    satirlar.append(f"    Rastgele giriş     : {rastgele_ort:+.4f}R / işlem")
    satirlar.append(f"    Fark (mantığın katkısı): {fark:+.4f}R / işlem")
    satirlar.append("")
    if abs(fark) < 0.010:
        satirlar.append("    >>> Sinyal mantığı rastgeleden AYIRT EDİLEMİYOR.")
        satirlar.append("        Yani indikatör seçimi, skor formülü, eşikler —")
        satirlar.append("        hiçbiri sonuca katkı yapmıyor. Bu ailede iyileştirme")
        satirlar.append("        aramak boşa emek; farklı bir öncül gerekiyor.")
    elif fark < -0.010:
        satirlar.append("    >>> Sinyal mantığı rastgeleden DAHA KÖTÜ.")
        satirlar.append("        Mantık bilgi taşıyor ama yanlış yönde kullanıyor.")
        satirlar.append("        TERS sonucuna bak — orada bir şey olabilir.")
    else:
        satirlar.append("    >>> Sinyal mantığı rastgeleden DAHA İYİ.")
        satirlar.append("        Gerçek bir üstünlük var ama komisyonu aşamıyor.")
        satirlar.append("        Çözüm yönü: daha az ama daha seçici işlem,")
        satirlar.append("        ya da daha uzun zaman dilimi (komisyon payı düşer).")
    satirlar.append("")
    if ters is not None and ters > 0.02:
        satirlar.append("    ! DİKKAT: ters sinyal pozitif çıktı. Bu ilginç ama")
        satirlar.append("      tek başına yeterli değil — ayrı bir dönemde teyit ister.")
    return "\n".join(satirlar)


# ══════════════════════════════════════════════════════════════════════
#  ANA AKIŞ
# ══════════════════════════════════════════════════════════════════════

def main():
    ap = argparse.ArgumentParser(description="PerpRadar hipotez laboratuvarı")
    ap.add_argument("--bot", default="perpradar_web.py")
    ap.add_argument("--backtest", default="perpradar_backtest.py")
    ap.add_argument("--gun", type=int, default=90)
    ap.add_argument("--coin", type=int, default=40)
    ap.add_argument("--tf", default=None, help="zaman dilimi (15m/1h/4h)")
    ap.add_argument("--komisyon", type=float, default=0.10)
    ap.add_argument("--tekrar", type=int, default=3,
                    help="rastgele deneyin kaç kez tekrarlanacağı")
    ap.add_argument("--cikti", default="lab_sonuc.txt")
    args = ap.parse_args()

    print("=" * 78)
    print("  PERPRADAR — HİPOTEZ LABORATUVARI")
    print("=" * 78)

    bt = bt_yukle(args.backtest)
    ns, cfg = bt.strateji_yukle(args.bot)
    orijinal = sarmala_onbellek(ns["analyze_market"])

    if args.tf:
        print(f"\n  Zaman dilimi: {cfg['timeframe']} -> {args.tf}")
        cfg["timeframe"] = args.tf

    import requests
    oturum = requests.Session()
    oturum.headers.update({"User-Agent": "PerpRadarLab/1.0"})

    bitis = int(time.time() * 1000)
    baslangic = bitis - args.gun * 86400000
    isinma = baslangic - 250 * 15 * 60000

    print(f"\n  Evren seçiliyor…")
    semboller = bt.evren_sec(oturum, args.coin, cfg["min_quote_vol"])
    print(f"  Veri hazırlanıyor ({args.gun} gün, {cfg['timeframe']})…")
    veri = {}
    for i, s in enumerate(semboller, 1):
        print(f"\r    {i}/{len(semboller)}  {s:<14}", end="", flush=True)
        mumlar = bt.mum_indir(oturum, s, cfg["timeframe"], isinma, bitis, sessiz=True)
        if len(mumlar) > 300:
            veri[s] = mumlar
    print(f"\r    {len(veri)} coin hazır.                         ")

    btc15 = bt.mum_indir(oturum, "BTCUSDT", cfg["timeframe"], isinma, bitis)
    btc1h = bt.mum_indir(oturum, "BTCUSDT", "1h", isinma, bitis)

    ema = ns["ema"]
    k15 = [float(m[4]) for m in btc15]
    k1h = [float(m[4]) for m in btc1h]
    e50_15 = ema(k15, 50)
    e20_1h, e50_1h = ema(k1h, 20), ema(k1h, 50)
    htf_zaman = [m[0] for m in btc1h]

    def htf_yon_ms(ms):
        lo, hi, idx = 0, len(htf_zaman) - 1, -1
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
    for i, m in enumerate(btc15):
        if i < 51 or e50_15[i] is None:
            continue
        btc_serisi[m[0]] = (1 if k15[i] > e50_15[i] else -1, htf_yon_ms(m[0]))

    komisyon_r = args.komisyon   # yüzde; her işlemde kendi stopuna göre çevrilir

    def calistir(analiz_fn, ayar_ek=None):
        """ayar_ek: bu deney için geçici ayar değişikliği."""
        kullanilan = dict(cfg)
        if ayar_ek:
            kullanilan.update(ayar_ek)
        ns["analyze_market"] = analiz_fn
        k, _ = bt.simule_et(veri, btc_serisi, kullanilan, ns, komisyon_r,
                            ilerleme=False)
        ns["analyze_market"] = orijinal
        return k

    # ÖNEMLİ: BTC trend filtresi yönü zorluyor. Ters/rastgele sinyaller o
    # filtreye takılıp hiç açılmaz — bu da karşılaştırmayı geçersiz kılar.
    # Bu yüzden karşılaştırma grubunun TAMAMI filtre kapalı çalıştırılır.
    ADIL = {"btc_trend_filter": 0}

    cikti = []
    def yaz(satir=""):
        print(satir, flush=True)
        cikti.append(satir)

    yaz("\n" + "=" * 78)
    yaz(f"  KARŞILAŞTIRMA ({args.gun} gün · {len(veri)} coin · "
        f"komisyon %{args.komisyon} gidiş-dönüş)")
    yaz("=" * 78 + "\n")

    # --- 0) gerçek sistem (referans, tüm filtreler açık) ---
    print("    çalışıyor: GERÇEK SİSTEM…", end="\r", flush=True)
    k_gercek = calistir(orijinal)
    yaz(ozet_satiri(bt, "0. GERÇEK SİSTEM (referans)", k_gercek))
    yaz("")
    yaz("  ── aşağıdakiler ADİL ZEMİNDE: BTC yön filtresi hepsinde kapalı ──")
    yaz("     (açık olsaydı ters/rastgele sinyaller filtreye takılıp hiç")
    yaz("      açılmazdı; karşılaştırma anlamsız olurdu)")
    yaz("")

    # --- 1) mevcut ---
    print("    çalışıyor: MEVCUT…        ", end="\r", flush=True)
    k_mevcut = calistir(orijinal, ADIL)
    o_mevcut = bt._ozet(k_mevcut)
    yaz(ozet_satiri(bt, "1. MEVCUT (bot sinyali)", k_mevcut))

    # --- 2) ters ---
    print("    çalışıyor: TERS…          ", end="\r", flush=True)
    k_ters = calistir(sarmala_ters(orijinal), ADIL)
    o_ters = bt._ozet(k_ters)
    yaz(ozet_satiri(bt, "2. TERS (yön çevrili)", k_ters))

    # --- 3) rastgele (birkaç tekrar, ortalama alınır) ---
    hedef = o_mevcut["n"] if o_mevcut else 500
    toplam_aday = sum(len(v) for v in veri.values())
    olasilik = min(0.9, max(0.001, hedef / max(1, toplam_aday) * 12))

    rastgele_sonuclar = []
    k_son_rastgele = None
    for t in range(args.tekrar):
        print(f"    çalışıyor: RASTGELE {t+1}/{args.tekrar}…   ", end="\r", flush=True)
        k = calistir(sarmala_rastgele(
            orijinal, olasilik,
            lambda r: "LONG" if r.random() < 0.5 else "SHORT",
            tohum=1000 + t), ADIL)
        o = bt._ozet(k)
        if o:
            rastgele_sonuclar.append(o["basina"])
            k_son_rastgele = k
            yaz(ozet_satiri(bt, f"3.{t+1} RASTGELE giriş", k))
    rastgele_ort = (statistics.mean(rastgele_sonuclar)
                    if rastgele_sonuclar else 0.0)
    if len(rastgele_sonuclar) > 1:
        yaz(f"  {'    → rastgele ortalaması':<26} "
            f"{'':>5}         {'':>8}   başına {rastgele_ort:>+6.3f}R"
            f"  (± {statistics.pstdev(rastgele_sonuclar):.3f})")

    # --- 4/5) tek yönlü kontroller ---
    for ad, yon in [("4. HEP LONG (sinyalsiz)", "LONG"),
                    ("5. HEP SHORT (sinyalsiz)", "SHORT")]:
        print(f"    çalışıyor: {ad}…      ", end="\r", flush=True)
        k = calistir(sarmala_rastgele(orijinal, olasilik,
                                      lambda r, y=yon: y, tohum=777), ADIL)
        yaz(ozet_satiri(bt, ad, k))

    if o_mevcut and rastgele_sonuclar:
        yaz(yorumla(o_mevcut["basina"], rastgele_ort,
                    o_ters["basina"] if o_ters else None))
    else:
        yaz("")
        yaz("  ! Yeterli işlem üretilemedi — karşılaştırma yapılamıyor.")
        yaz("    --gun veya --coin değerini artırıp tekrar dene.")

    # --- çıkış yönetiminin katkısı ---
    yaz("")
    yaz("  " + "─" * 74)
    yaz("  ÇIKIŞ YÖNETİMİNİN KATKISI")
    yaz("  " + "─" * 74)
    for ad, kap in [("Mevcut sinyalle", k_mevcut),
                    ("Rastgele girişle", k_son_rastgele)]:
        if not kap:
            continue
        tur = {}
        for x in kap:
            anahtar = ("Stop" if x["sonuc"] == "STOP" else
                       "Başabaş" if "BAŞABAŞ" in x["sonuc"] else
                       "Zaman/süre" if ("ZAMAN" in x["sonuc"] or "SÜRE" in x["sonuc"])
                       else "Tüm hedefler")
            tur.setdefault(anahtar, []).append(x["r"])
        yaz(f"    {ad}:")
        for a in ("Stop", "Başabaş", "Zaman/süre", "Tüm hedefler"):
            v = tur.get(a, [])
            if v:
                yaz(f"      {a:<14} {len(v):>4} işlem | net {sum(v):>+8.2f}R | "
                    f"başına {sum(v)/len(v):>+6.3f}R")

    yaz("\n" + "=" * 78)
    yaz("  BİTTİ")
    yaz("=" * 78)

    with open(args.cikti, "w", encoding="utf-8") as f:
        f.write("\n".join(cikti) + "\n")
    print(f"\n  Sonuçlar dosyaya yazıldı: {args.cikti}")


if __name__ == "__main__":
    main()

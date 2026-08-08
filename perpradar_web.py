# -*- coding: utf-8 -*-
"""
PERPRADAR TERMINAL — Web Sürümü (v2 Mimari)
============================================================================
Gerçek yazılım katmanı: motor aynı (kanıtlanmış), arayüz artık tarayıcıda.

  • Profesyonel koyu "trading terminal" arayüzü — telefondan da açılır
  • Canlı panel: karne, açık işlemler, sinyal akışı, piyasa, RSI radar, haber
  • Analiz: TradingView sınıfı mum grafiği (lightweight-charts) + seviyeler
  • Tüm Telegram özellikleri aynen: sinyal, TP/SL takibi, haber, rapor,
    RSI mesajı, devre kesici, BTC filtreleri
  • Eski perpradar_config.json + perpradar_state.json ile TAM UYUMLU —
    karnen kaldığı yerden devam eder (dosyaları aynı klasöre koy)

KURULUM (bir kez):
    python -m pip install fastapi uvicorn requests

ÇALIŞTIRMA:
    python perpradar_web.py
    → tarayıcıda http://localhost:8000
    → aynı Wi-Fi'daki telefondan: http://<bilgisayarın-ip'si>:8000

⚠️ Yatırım tavsiyesi değildir. Bot işlem AÇMAZ; analiz üretir ve bildirir.
İnterneti açık sunucuya koyacaksan ayarlardan panel şifresi belirle.
"""

import time, math, json, os, threading, collections, csv, io, uuid, tempfile, shutil
import requests
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

try:
    from fastapi import FastAPI, Request
    from fastapi.responses import HTMLResponse, JSONResponse, Response, PlainTextResponse, FileResponse
    import uvicorn
except ImportError:
    raise SystemExit("Kurulum gerekli:  python -m pip install fastapi uvicorn requests")

# ============================ AYARLAR / SABİTLER ============================
DEFAULTS = {
    "bot_token": "", "chat_id": "",
    "timeframe": "4h", "scan_every_sec": 300,
    "min_quote_vol": 3_000_000, "max_symbols": 120,
    "score_threshold": 57, "score_max_pts": 70,
    "trend_adx_min": 20, "range_adx_max": 17,
    "vol_confirm": 0.8, "cooldown_min": 480,
    "yayin_acik": 1,
    "sl_atr_mult": 2.6, "min_sl_pct": 1.8, "max_sl_pct": 5.0,
    "swing_lookback": 8, "swing_buffer_atr": 0.35,
    "min_abs_score": 36, "oi_filter": 0,
    "smart_stop": 1, "smart_stop_min_score": 65, "smart_stop_min_vol": 0.8,
    "rsi_long_hard": 85, "rsi_short_hard": 15,
    "divergence_veto_below": 75, "low_vol_min_score": 65,
    "btc_15m_override_score": 65, "btc_1h_override_score": 75,
    "btc_mixed_min_score": 60,
    "max_entry_chase_pct": 0.75, "max_entry_pullback_pct": 2.0,
    "time_stop_hours": 24, "max_hold_hours": 72,
    "tp_r_mults": [1.3, 2.0, 3.0, 4.5, 6.0],
    "news_every_sec": 600, "max_news_per_cycle": 3,
    "report_hours": [9, 15, 21], "rsi_auto_min": 15,
    "btc_pause_pct": 1.0, "btc_trend_filter": 1,
    "max_open_per_side": 3, "max_signals_per_day": 5,
    "max_open_total": 4, "max_new_per_cycle": 1,
    "loss_streak_pause": 3, "loss_pause_hours": 6,
    "allowed_sides": "both",
    "candidate_tracking": 1, "shadow_mtf": 1,
    "panel_key": "",
}
CONFIG_FILE, STATE_FILE = "perpradar_config.json", "perpradar_state.json"
APP_VERSION = "2026.08.08-r15.3-market-board"
STRATEGY_VERSION = "pr-4h-v7-research-flow"
SECRET_MASK = "••••••••"
GARET_FONT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts", "Garet-Book.ttf")
WORKSPACE_FILE = "perpradar_workspace.json"
WORKSPACE_LOCK = threading.RLock()
LOGO_MARK = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAANwAAABoCAYAAACaAZ7iAAAQzElEQVR42u2dfYxc1XnGf2dmTQzmw8ZfYLBTiJMYk0D4aBGUNoEkDQVKpYi0TSEqVZUS0jYVSdqqqRo1ShHKH81Hpai0aZWoUZGrNFE/gkXShkQISDBOCBjH4NYYsI292Nj4296dmad/3Pd4jy93dmd2Z3bvnX0f6ejO3rm7e+855znP+773nPcESbcC9wNzcEw3WlaUOzaB0eTcqJ1rJKWZnB+1c6NWRoDjVo4Cx4AjSTls5QhwKPn5cHLNUeBYCKE5mQeTFIAaEPJfJYUQgmZTgwdJvw+cb41bixXRQ9R7+HeHChowRdM6y9wu/mbD7i3kOkWj4G+37LpWwff5e6xbGUrKKVbmAG+w+5wLnJocTwVOSz7PtWv7jUjslKiRkAeBA8BrVvYBe5Oyz87vt+sOd0qkAmIqJeagETIM2ggiaWkIYXgAnuMUI1ok4OnAmcBZwAJgoZXFwCIrC4Gzgfl2fZiAYM1ksImDxFRw1Mj5mhFxDzAM7AJ22nEXsBt4FdgfQmhMgpCVJWOQVB8A4tVMdS4Dvg68rUrc6uWILuk0I+VCYCmwDFhuZQVwHnCOfT80gfK3cgNzaDNo17rsQy1TwleBV4CXge3AS1a2R2KGEA5P8Lz1KpFxIBRO0lAIoSHpd4EvA/NDCCOSQhVHQRvVi9qpXcePnazV4d8/E1hirsQFwEorFxoxl7TpG1EVi4imAj8tfz4kvzcRRoyQO4FtwFZgC/A88CKwM4Swt0MitspCwkEj3J8CnwMWhxD2VJVwPSJrSMqJrycKgkg6w4j4JmA1cDFwkZFx4TiBn26UTkUBlC4Vcy+ww4j4HPAssNl+3lk0+EiqJfGEjgeoXmJowPrbYjsuMP8h9CEIVG4fYWyA0QSkzBNSQCuEcBDYZOXbye+cbSp4CXAFcDmwyvzKWgEBawWEpwMTdSJSRl/zbCtvz/3eYWCbpM3ABuApYCOwNYRwNDGTTwzW00nAQVO4rwJ3ANeGEB6VVJ9sWHu2ooCMkYgquPYcI+A1wC+aD72wwBecjJ/XiUrmyVgfxxTeZsRbDzwOPBVC2F7w7PXxntkV7uTRMCrcuYM0oMyAQqoNEVPSNEMIMer4XbtmEXAl8G4rl+b6WMP+Rq0XtzoOudISSbTCyq9GJZS0Cfgh8DDweAhhG8nrHvMD6Rf5Ku+3SFqnDJ9MzAVHH+tdUl3SkPlH+e8vlnS3pIckHdPJGJXU0vSgJakpqWH/t1lwzSFJj0j6jKRrJc3NB2GsBCdbdpwn6SWrvPuccDNLwILv3izp45Iey3X0RhsCTBcJR+0e8tgi6R8k3WxR3ZNcmKIBZrY0cs2OKyUdt8r6fvqdY+baxjpnyJ3/eUlfkLQj6eDNGSJeSsBGG+XdLukrkt5rExLS56vPtkat2/HGXAWdmiqgo3zkk7RA0ocl/TineC3NPJptzM9NZna+Na/ss6Uhh+z454lv0JR0satcucmX+/k3JK3PEa8saBWQ75ikb0i6LvcctUFvvKhw30oqQpJucz+uEj7fUC4w8RFJu0qmdkXKl+K7kq4viG4ObMDkDZJetIePftzfOeGqN3Da52WS1iTqUjbSpT5fem9rJF2YDB5h0BopBkwuSxommiIbTOLdh6ugi2Cf/ygx45oqL9JI6z5b8sbAuTTRCbd3PUqkPtrcb3E/rrI+XnQVbpB0sAKkU87U/Lqt3Dip/1W9I8YZADfazydmQZDNcHhvMkPCURGEEFohhKakOSGEB8lmhxym/HNj47zMBnA78D1JS0IIrcoP+ok5uUzS4UTZ0gjXf7vCVV7t5tjxxjZ+U1kxYsefSppvllityh0x+mc3k62IbiQKF5/rWkkrBmKEmb1qN2pKtxb4LNm8yFYFbn0OWcqKS4E18XGq3AmjOXl7zpyMnxtk+UA+MCDm82xGw3y6vyZb91arGOneB9wVQmhWMoJnaiWyxZE/pXjpR1yT9QzwDnzGd9VNy7gE63eAr5mfXoX3XXFg2AOsruqoXzPyfMQqvWjNWxwF3wZcZ41W965bWTTNhfh3stQLdaqxuDhybAlwe+UIZ+rWlLTEzEmNM9LFBvm4q1vlfTllh7Af+FFOPSrRdYH3V1Hhorr9IVl2qibtF5pGB/t9kq4EWq5ylUYMlG3KDailHy+sXFQpwpm6tSQtNsKpAzteJut/5So3MEq3v2q3bcd5VVO4miV6+QuyREHjqVte5W6S9E57oeoqV1GYwp1etdu245FahSq6ZlGqi4G7jET1Lh/4C8kLc59jWUG+mcK9tYKEE/BclRQu3uuXyfLzi86TBMVI5mXAxyyTl6tc9ZStJWkecHXSrlUhXAD+oyqVHReZ/sEUFifGaUGHJK1MfEJHtfrAB0u4QLWT3Cl7LLJe+oqOs8ZXSzoyxbl0sZEebZdvw1FOdUuyg21MOrEqNKfy7ipV9KmSnurREo24hOJz9j98X7zy94M4gfneiqlbJNtDpU84lC6/l3R/wXqjXpDut5x0lSHbhypKtg2SFsbVAlWo6M/2mGypP3dM0jWpj+Ao5YB7e2JGtirgs8W++iNJS0sfL0jI9rE+kE0503R3kuHLSVciv90+fyJpr7KTLVXffy5a8V3mUe3Oacjc1EzyWK5y0pWq/edJ+qeKkC3NabJX0oeTZyo12WJE8o+nMU1aHJV2SHqH+3QzSzT7+ZckPV0Bny2fpv1fK5G1K2dC3DMDOQkbyej0nqh0/spg2om2yFKgN/voSvTSR4v4gaRfKerPZaz01IS4fwYTgKaNfGclKq+6RMtnXj7NUuJty70sLlsOykbu3FpJN+aeq1bmSo/zGi+V9GQJRrXUV/h7je1P4GrXI5chZ82cIekuSc+WMMV5u511XpL0RUmXF7lDVTAjPmrTrcpiQqTJZJ+UdJWr3ZRJNpQ7f4GkT0vamiNaqwTtXrR7zrBZX+9Xtgd6Khpd9YkwzQ1wYgtgiwr+DWM5JWMOkrKgQZZnsAHcC9wbQjgaVXkmNmSvAsEY215Y6XbPFiK/HriNLNNaXGLTTH5nWm/X+ly6S2qK54Hvk+1z/nAIYW9u4J3UnuBhmhqhlhBtHnA38GdW6U16v/9zr5AOAhuBT4UQ/nOqlT5gBIttp/x+6snM/luAm4ALcwNabZqIlt+GuOj/HgCeBB4C/gf4SQjhWIF1M6VkVKHPjVEPITSSG74N+BRj65mqsExGjGVyBngAuCeE8MNoVlg9DmRWsMR3TQfF15ErufbNwDXAe4BfBpbnBjD1eYBtt8c3BQTbCDxGtsf3+hDCy22i5z1r29CHBqplFtcJRZsD3Ap8ArgiGd3qVGvT+1bS8QD+Dfh8JF4ScW1VTfXakIqJnkXSImAl2TrDq4ArbTAdytVbqw9qlicW4/yPFvASsAF4Angc2BBC2FkkEtHc7McAGnrUWNFsbOQa4zeBO4G3z7C93kvkVflB4D5gbQhhNBl0amUhX0KokBQ66Vg2yi82pXoT8BbgIjteQJbqoqiONEWSqYBYJP2nXd89CmwDngOeJstb+gywNYRwfLoJ1hPCJWZUSElm311tpuOtwNIBIlpRp0ob/mfA/cA3Qgibc3VV62ejTkCoCf1MZftWLwKWAW80Yq00n2sFcA5wxgQmd6qQYZJkSp9hor5yEHgZ2ApsJsvk9SywBXi5jckbrappI1hXhEvU60QlFhCsRpbZ+Gbg14HLc51y0HevyT/jcfMJvgl8J4TwQkF91Yo6XFEHyJGJbhUq6WgLbAA8z0j1c6ZQK+zcYmBeh1G9vPkZciSigEidqBO5oMpeYBjYDrxgkcPn7fMOYHe7wSRHrjjwzLiPHXKRJjqx3yWdb/b6u4F3kWU3zo94VfPReuHjtXL+y1HzF74D/AB4JoRwqEOlakvCNgqVEmq5keqN9vlcssy/Z3X4DK0CxWk3YE9mQG2QpbrbB7wC7DRSbbPjdmCXEepAB9bW6wawsgawJlK4IWuoC8ny+F9hCraqYDSczjBv2aOascPmo2M7cn7FFuts+4DD4wxwpxlZIqFWJIQ6zwi1CDhzgvpvFKhUrUdRw+Nke7gdsOfZC+y2MmwEGjaC7bFrDhSZfuOoVUdWQZkRJC0ALrGGm1/QqMsozgPYC8d4tpBP4yj+IeukB0wRR+z8ENnuP6cb2eb3+T5HrBwDjlg5ZGV/QqTX7JiW/VYO2sAx0qX/mSd86ZVqKoT7IPCXFnkaz09pJB2n7iTrukM3E2UZmkBRWtbxjxsJjuc+j5Btg5SWkeT7Y0k5auVIcsyXo0k5BhzrhjQTBdbGCZYw27Jhh6SCFpnpuMrMx9UWqVrexplWEjDwbX3b+0NFFsBBc/w3W9li/suwKcYh6/iNSNSZeL1QFDQbJ9rIbCVR10GTdhVktvM5Fs1aTfY+7RKyl5tLu+hgs03J8ubjMLAeeARYB2zKv3SdBBHIRQk78stzBGn72UnTf4XL29LjRSnPMtJdRTZ952rz+1Ly9XsKT9nULL+xyHNkL8XXAutCCK91GAzIkwAnwQASrguT4nVEtCULvwD8Gtkk1ZW5yNigql7+Hdww2YaBa4BH48yTxKfp6wtwR8UJ12FkKb8MYy7wTrLNEm8hC1UXdc5BItoTwD8C3wwhvJrUxZATzDFlwo1HwNx8yuXAh4DfY2xpRpmX43RrOn4P+CLwQCRUP2aYOxzjkq9gKf3ptpR+cwmX0k8mcczDkm7IPbenYXCUgnxpOoV5kj4p6ZUkb0TZN2VI72+zpN9O/TJPu+CoAvHOk/SVglz/ZcNokif+npjPotRJYxyOcYh3Q2JmznQSmaI9vSTpMUlXJvfsRHNUl3iS5kv6WonyEaa+5T3JfbqP5qg88dLAykcTE64xwybkK5JucvPRMehqd10SUGnMENl+orEtiV3VHANLvLhF1SpJW6aZdJFsa5PAiO+i4xh40kWlWy5p0zSRbjTZ+aTugRHHbCXd+ZL+r8+ki2Rbk5i3vszIMTuDKZJWWl539SF6Gcn27bixiJPN4UonXS3peI/f00XFXG9bJbmyORwJ6e7o4YyUuCXVLptcjZPN4RgjXYxe3tcDf66VbEd0fUpqh8PBSasP5kraOEV/LirkZ5xsDsfEQZSrkq1fW5P0256ImwT6S22HY2J/7vOTMC3T3S0vS0nscDjam5Y12xd6e5cTnSM5v+SmpMPRvcrd0YXKtazslnS2v29zOLpXubqkpxNTsZNAyZ+4ujkck1e5D3SgcvGd204zRYMHShyO7klXsyjjRK8Jorp92tXN4Zi6yt01jspF3+2gpHN9+pbDMQVfzo4LJL2aEKxI3f7FrvXXAI4ZRyVH/BCCJNVDCPuAb9npZptn+6r7bQ7H1FWubmbiuwr8uPh5q23Hi5PO4eiNWXmKESslWjQn/zb1+RwONymnZlYO2U6dD9rpVu65/ivy05va4eiBWWnHWwqSye6WdKabkw5H783KpRb+T83JB1JSOhxuUvbGrAwhhGFgg52O0cpH4mXezA4nXO8QFWxdjmDr3H9zOOH6hx/bcQ5wBPiZE87hhOs9YmRyo5ErAC+Q7bdNfj9yh8MJNzVEBXsR2Gef/zeE0PKAicMJ12Mk+2jvBXbY5805f87hcML1TOKkmhFvu53a4k3rcML1/zmiwm3LmZsOhxOuDxjOHR0OJ1wfsdeO+1zhHE64/mO/HQ844RxOuP7jMHCc7MW3w+GE6xOiko0AB410DocTbhoU7kAIoQknvaNzOJxwPUScvrWVsTmUDkfp8P+D7/ce++M6EwAAAABJRU5ErkJggg=="
LOGO_WORD = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAaQAAAAkCAYAAADGi05ZAAAaZUlEQVR42u2debxcVZHHv9XdLyFsQYjDJsuwyKo4ogMiCog4I44ooIggII6yGEAg4hL2VRiRxW0Qh0VFkEUIyIiObBFREBCQzWUQCJEQSQJhiSSvu2v+OFW8Q9N977ndt/u9N3A/n/t5S3ffrvu7dWqvOqKqsxnMUQcWAHOAPwH3AL8VkYf8DapaBZoiop0uoqpVEWmo6ruBHwNNoMLoH3WgBnxbRI5V1ZqI1I3mmojUVfUMYDegAVT7TM8iYB7wGPAAcAdwp4jMb8Uy70IR/R8AvjMg+v8OzAdmAw9G9M8pQn9E+8nAPgOkfR4wqwX7p4pi382hqmK/TgBuBtYAFJBOH7HXFgLvtnUqItIsgRZfrxcAO/QB/0XAM8Bc4BHgIeA+4EERWdAiW+gX5tH3VAzP1wG3AJMTsZ8NbAMsMTq1DD4QEVXVa4G3DID3FXgOeMqexe+B3wJ3i8gLEW9WOj2HGrD6AIX2WsA/ATv6wlXVe4EZwMUi8rg/1ITFMAGYwtg7lst4bcqA8V4feEf09xOq+kvgEuC/TVBUAE1cAMsMmP71gC2AXe3veap6K/AjYIaIvFiA/pVGgfYto7+fVNVbDPtrRWS4IPZFjqop4b1aaMg7VgcOEpHj3TgskaaVB4z/E6r6O+BnwE9F5JFIYVCGsu1wVAz7g4GNC2K/t4h8V1VrZuCWdaw6YOw3MsPGj4dV9XqT8b8EGp0MMtfmgzqbdjbs5yRbMKcC96vqqaq6vIg03aLJ0cZq19IxcA5H95jlRcXvHQTejQij1YDdgauBO1V1ZxFpmhUlCYzWtOvUR4n+KcCHTKjfrap7RvTnecmjjf0qwEeBK4HfqepuBWgv6h01VXUZ4JgCa8TX5uGqurIJjTIjD8N95J1mC94Yr/8b8E3gAVW9XFW3McxT5Eu33lHD8Ds8oiuPfn8+x9hzayaux7GAfR7vA6wL7A/MVNXrVXUrN4Zb77Ni7uKgzoqd1UgZNg2o5YEvArep6tuM4DymkTF4jiV6Heuq/a0Ro7wFuFJVz1fVSQWU0lihf0PgIlW9WFWXNSEj4wT7TYFLVfWiiPayhH/VrP/9LFTXjGjIo7dp6/AI89rKFIqDkivVyGBtmGyZBHwEuFlVr1TVjVy+lCz4xXA7wnBsJspY90bfAOxnz686TrDP430iGd8EtgduUdVj7T4lfgajnXtx4muR9boRcJOqvisKKb12lId3NVoAdWBf4DpVXbaVOcYJ/R8Hfq6qy49x+tvRvifwC1VdIRjYvfG63XtDVScDX8jJXbRVZkbbAaq6hlnqlXHO67VIOTWBnYHfqupnLWRUCs8YTk3D7YDIEChCrwJftOfXGONrsVAY055DJfKajlPV800pveQpFWW2bl241AcyZAQvC1ylqmuVsVB7pL3IPZaZC9A+4+1MsoSQTP2hM8c4o38Y2Aq4qET6B0n7lsBlbl32KISqZqEfZCHCRkE8xATpMsD0PnhJo62cKpF8+Zaqfrudld6jd/Rlw69ZEDunbWXgYLtWdRSw6jfvu7c+DOyrql8xw6DSjULqJYwVu215BNcJSej/LDHhOxZCdoOilyhckYffBGOOnVR1v8RQ6Viif8jo/6Cqfqok+gdN+w7AIfHC7CF/sZLlL7oVaO4l7auq642Cl+S5jiJno6BA9GjMgap6Ya+GTOQdrQd8qgvvqJW2w1R1CuXn8frN+3FYWnO+wws3vhRFw6q1AoQOmzUtXYA8MYrzQn6pds1u6v2WiJzZzzLZEhdSWUcDWNzlZ4fsjBdEHt4uhI5V1YuBF7xktId7eJHuqrTa0Z9nqftCPlZVLwFe7IH+ptE+aOyPNOH4TJe0i+WipgErMtKGkMWr0kFYNGzNHiMiew9YKEoG3SnPLs6Z5UVjhoF9VPVxETm6Bxnj2B9tuGVh38wwXsU+uyIwTUS+PGDs6yZ3pItnNmT3nLpuYwxOJlTlaS2RyBpwNnCmfXGRksSaubBrAe8kxM3XTlio7gb+OzCzSwUhJlz+hdCnUKHcUtZ237cgUirdKKIqoW9l10hYFTkmEBKq6wLvMbxXyGEODxesBuwoIpeVUHq6E6EHp8g9iNG/AvBG4F8JVYETE+lfE3ifiFxtXlKjC+zvBT4YWXxFsV8OWAfYzrBfKZH2KcCHgQujKEFRC31VYGqChS4Ja7YJfFxVTwMeHIBB6PLgUeAsRoqesu5hBePZdQm551UimZLSc+M8fpSq3igiNxW9Ty+PV9VNgD3sPmo5obkUD3Wqqn4DmJPYBtOrIqoBFwFHdiHjxdbo64ANCG09uzGSv5McQ3JrVd1URO5H849h+zm9FKmtOtlKMFVVGxnf6689pqoT7bPi4RhV3T7nGk37ucjCGKPnOgXhjqpe0IJp61G3nzeW+N3rquq9CXgPG2YXxDS30P+RFjqzjo1Lon9zVX3UaEuh/5wWmv3ntxKx/02J2K+lqncUwP5HkZCjoFBEVc9OuMemql6nqjfa7/WcdX9FNzS1oe2aHN7x/8/sQa68V1XPVdVnC/Cpv+dBVZ3QrhQ58f4uT+SvS1X1rhx+9mt8vUfsxX7enoOHf9/ZJfL+Vqo61+6zmaBfPpeirV9mTdjD8odW9Kyq6pCILAQ+Afwlx2Nx2lY37yrFsut0LG001LqkvchZRh6pUgK9VVWdICIPA3tbeCIrtOgu9CY9eHgv8xZ6vAen/y6Ly6fGvt/cI/0SfX+v2D9mvL44x+Py0uCNLVxXxEJ372ht4DM53pFj9GXguJz15F7Szqq6eYm5xdywp/GM/0w5KyKyUESuF5H9CC0NlyR65+6NbgTsXqTkOppCsTmwS4535KHQQ4EzcvjB6f60PddB5fF6lfEx7/8aOIyRQpm8481FFZLaw2p6c1nBs2Hd6UMishi4PHLVs9z4qrnivSikvlXXtbnPUnJJPWLteC+xRXMvcH+OAeDYrmTjdrRH5VoGvzj9NwJ/TKT/H3qlv2Ts/wj8LmdhOp0rAkvF1m1i/kIt1DKJztVdXjBxk4jcQxhrcxcvL8Vtt24qwAmDDCjYyK26iKSeTY+e2LP/i4jsQegHqiQYJ64cDvLG4oI0n5ATYnTsL7PRV1dZaLITPzsNk4CjBljtqGXwPuBTSH5KGOtUzTGEIVQXjkofkguKvxSMzfdyLBERNUGhZZ6Mg8OYY27i26uMjdmArfzyaI6HF/NK9dWAfeQdbWBecJ53BHCiaTG13/OKRZrAjqq69QC9pG6MCF/fdffMReR04BS7j0bOfQJsDmyc0qgceUfvtJxJJ+xdmdSBU8wDXgR8NdFL2ktVN2Sc9YSZYlvESE5dE3i/62qWnum1JFiRpFsv37WqqkK5RQ0CLBaRZ8YDc9g4kxQv80XKnaNVirBR1aUS396gf4UrvWKf5cF7Ac6SYpeXpqoea4q4U3WXJ/hnWuLeBdtPCEOON6NzEYBGimy78SIMLS9RA44mFKm8iexCqoZhtz2hGCdPVsS4kOMd1cw7ut+8uCbwPeBLhOkM7ejyEN8EQrXjHuNJIRmtS5vXnyJ3/j5whRRNeq2bZZF3+AOY37JwUxUGpvh+VbKQcmvoemCXflTBGFbdNOxJ9LNqoaM3E8bVZC1IX1Cz3ULsc2VPCgZV85CWYSS3lbcoF1ho2Ccd94I9JWC/PmGgsCZg/4QPXc3DPqru2oxQ0ZSXv4iFp5gy8ynolyd4Sduq6g4i8otx0ILhRowrpzOAC0irmnx7Cl+ad7SDKeksz9RDhqcYX6nxxguqejqhernTs/Y83m5W7fj7PmMvXcodafndef/9hErIrIpHT388WlQhVcziqHWzyC0+2QCWqOpWhBLXZg6hwsgWCkUVUgzQsn16gMv16bqei+qG8eKH01DVdYDvE0o5Uyy+26OF1ItCqhq/VMwi7AaDhgmAI4HX5zC2507+GAnSepd8WqTzPAv7NYEfEvJCecaAEkb1J2NvQvf46F4rGd7Rr0TkBlN2jciKnUHYrmHTFC/JpjaPi1B1hOHPLXy0dIYM8f+tF+GWoZNUGMmtaUZkpwZcISL3RYrMP38+YcTTahn84Q3Ox4vIh7uUvcmRKOP94R743nn/HYQ2obyJFV5oc1tRhfS8Jxt7sHiXJww5PJ383pKXenJE5Fm3GrtVhiU/uEYPAi/lWMp6SooqBW9Qm0zohdmeUOW1Qo6FHnseV7Us5m6PBb4fVA/8sjahUucQ0nprBLihR7onGPbd9iEtD/yjWc57MdKHlIe9ECaB5/JrJNi2IPR7NRPW8vFtrFmPVnwFuDjHS2oQtgLZyfu8xoGX5Dz8JGF/nk0SFNJKEb6vaFCOXtuJMPapkeAdnRh7HGZI1ETkeVU90+RhM8dD3UlVtxSR2/qI/fLG+0V7ENv1Ie1Ofh+Sr4tnfd2mKCRfSDuq6tJdCMkhE4hrA29lZF+OPG/HBcwPSrDYy65Q6ceoICLG3gL43y6vUeOVRSB5Tci+qG4SkTtLCtcdoapPFhTsYt7EFGPst0VWbV4TtRhj/yTBws3C/i09YO9TSbrB/jbg1tiDSTi8KKGZc+1fi8j1rdf2AgDgCkKuZcMET+542/Bt3BT0mCE7L9E4ncjIpJhO3lHVvKOsa7l3dKWItAu1+fDU7wKfJ1SZZXlJXu34vj7A5HrgE4TwbzfysGayvt26zOL9GnChiMxPHR3kAL3HzjK8i0oCoVXgD4QtEoTe+2LG0+EJwV5xdne/khDWqBNmoJV1fLZkb5ScxT9EmH34tx4tyEFiH7cQHJqyT09koW9LmIGX0jdzQoZhVrG81VcIod1mjpe0GbCbiFwyHrykkpWbY7872YUgHb2jNl7Ss6p6FmFPuE6zDN1L2kFVtxWRm/uEfY3e6woaLV5/njJ6MsKoUNWGD0ft9myQNmcqXhAHWs9SpccS63qfzn4uxl6n7vro/TysXXAeLCL3GKOXUczQKAHblAGhroz+BJzspdDjBHsPtU0TkdsThUyR6q4qcCdwg6pOICSrX9ZUav+bAPyY0IqR1Uzq3u6x9hkd61skRPtkTUmMlixuF65ygWn3fWyO9e/5vOsIo6iysB8CzgOejkJcvTz3sSB38mR8nPLYQ0TmmYxvFlFIlUiDdnOm9Fg0GBkVf0iJlkCt5NPd+hX6uZbo38RxjRZNFThcRM4p2eqqlsAvefcybO+dD+wqIs+59TmOsJ8uImemYO/GglUvbZ3gPdZtHdVFZEmHptJhe20RMI3srQRc2W9A2G677I3kSg/X2a+rEPJ6WQrJ73l+h/yRG2p75YQ2Pby2CPic9UctzsB+2ATy0TmhZvdQt1bVHfu1622fed+dmirwgq3Zl80PrI0FvokssiqhD+NgETnXXNpeCwfqFop4ge4S1Z2ArQAP9dla6RfWriweNoH103EUftHI3R+ysO7HvMdjDN9DK/aPWZhuRgG6fW+wExK+qwr8DdhUVTdNpHGirZNlyU7+K2E6+Q+BxSVMhu9n6LtJGK68NPnlxzCSP3ypaCnaFn4ScBRpifo5hFL595I/JFYN82FemYdpd/0TVPVnjL9qR9/x4TaLft3Tyvu1LhZVmS5hvIsmwM2E7ZPvNELrPX6PmII7RERe6GNYQPsgvFIFqxSwUv29swjJ1G+IyMI+CXIt8ToaLfR4c7tzCaNVninxHvqN/V8tRHO2iCxIpTvKX+xKKPbIEq4vjVEyjLq1lDsJ+QahSOkzIvL1EibD98M7kshLOjwxXAdh0v4rvBMrAPm03Xde7gjCBPLzSr4t95I2B3YRkStKXrtN0sPdFdKnivj77ge+AZznUz9aaa+VxKS9XON54Cbgv0TkmnjxleiCTlHVxZS//YT2ySIvuidMXiWXv/4HQnf4TJ8w0UevQvp0nceBq4FzReQ+Fzol80uZ2Lth9DCh5+RmEVnQBfY+eeA4ivXjFS3frSa+z7fbvoBy9s8qO1RXiRp/30R+eNNzZzfEVn3kHS1naycV+6J9hEWxP05VZxhtZWFfRMmQgIX3IN1E2PPoVqsJ6Lhmiyw8T1J3G/ZqWDjgabPQHzDX7VYReTx6+NIHAVn3EtfRnj6Q+ID/SugsTwlHbEGotsqzmJtmMT9pHsVEwoy/foW4hntU/sPAc8BThB6SuwkTN24XkeddoGODIEvEfq55jynYv5XQc5En7JqEpPp884oKYe+ha1Xdk+wG1nZHP8LyFZMFqwFTReTU0faSfAqMyY+6CerPA9MT8PLqtrsIez/FcsK9o6l2v/VETKWP2DcIPVV7iMj3S8Dejap7gGvJ34WhCXwoUdEDrAE8KCKLbRL4kk5rtsgGfWcBXyd/UGGnhd4wb+i5VmLMonFF1A8rq+JWU587nT2E1+yBMarAoyJydOJCHCJMbt4igzniadI3qOpW3htB/yoFP0jIsXVrwCwhNGM/3y581Qfv9CVjoAD2bv1tk4D9ZODntl3zHanYRxb6ROAYuptW0o/DJzhPU9VzgadLstQlqkBLvZYbJT6BYh3gJODjpG8nLsA3rRzbxzIJoV9oRUYKPsZCEYevqaNV9VLCdO1esHeF9JsCvP8dwlSXrCkTrrzWB26xxt75WY5BEQ0+X0RmlelStzBTP49FPlad8XEM+aLMEeYVmxm1izHHGzKYw72kZYCrVfUdIvJkH73GWSXySzXCotnnwoVavDlhjqU6DHzUPP11ErCfCFxlBsGsROzdQt+XMNYmzyLVPgi/Tv+vm+d3mG0BXoaXNNxN7lhVJxPm0O1GmBKwXKL17u95CPiRyaZGC/aH2X3meUeDwt5pXA/Y1ypky8B+ko+Hy7lWVURmWz7zZkIhRidDKab1ClV9X1aYsVZQSFYoPlbiFQ9swMpBgE1Utd9bmMfHIyKypIfPqy2EXKvH8hBPqOrOwC/JHskUJ6RnqOp29K9KamJkeDR74BUdcOWcpgpEw/4pVf0wcKsp+zzsVweuUdV3Ac9nKaXIO1qGsKlennfUD+8pZQvqg1X1W8DcHgwc/441bffQbrcwb1U0effm3zE12sPKt3po2KT2gxO8o0Fj7wbadFX9AbCohHXcNLlDzhqoWxj5NjOULs5R1l6xuC1wvojsZb1YjVZ6awUXalNVm2M8D9PK4EsBMwchyKLQ5EbAnweRs7JqlZpVJu4DXMZIrb9kMMcWwEUismsn5ihBsDd94jL/D48I+/ssv3NNIvabAZcCH7DQVCdB4hb6/sCaCULWxyfVS1g7SmjoXDbnfXULR35BRA73cFcX3+me5dqE9EC3oScP0aWE1ryp+qTWfhhGiiK+YPeX5x0JYTO6ZknYL0X2xBDP460BHCAiXxtkHs+wGbKJHW8kFNtkYeSVsZ9Q1VkicmQ7emu8dpStAGUUBKMzx+WqehQhfp7CHLuo6lkicqjlooZfe4xdY/8TVZ0GfI3sfhJfhO8njDo6oN3CjPIXkwnVeVnWslczPUJomF1cUvhoOeDX5oV0mifoCmh/G4HzeI+GWDdT7r2gIbVKTCNl9D0LN1ZbpqD7tPb9yc5DeUHEHYQCF+0Re1dIqxJCwctmyBX3Io9Q1fOAhYOsdrSRUzUROd62WdkzR+4M2evTVfWxdr2mryaFpAO4vjBKzWoRc5xsFsveiczxOWOOM0tqRH41KiXH/gzDfv8Eg6BuQnyWiJxiSm24jXd0CGHwZtb1XFn8h22RXdbxtCmZr5I9Tqhh1vx0U7C9bCQnfZZL7mX67MPPthk35RsfTieEYVO8o5NEZH7J2J8HHJrx/R4GXpkwTODEUah29F2EP0UIneZNQPdinnNU9XERuS6WO5VXk9wY0DmahzPHpwk5jRr5WzfXgTNUdVcTgK95zb1hP5XQy5KbGLbXT1bVPV2ptVjorzeBlJW/8EKKR4Hv2fbdFVWVHk+vTD2XMHUgKxfoXtInzVIea9ttu9flns7zhJyRKyPfAyveFn594JOJ3tGdwLW2G6yUcFaNjq8ZrVWyxzkpcKjxS2OQ2PveYZYz3wWYTf48RKfvUlXdzORO9dWmkF4NlrozxzCwK2E8TR5z+OsXqeoWMXO8dhTH3rDcDfhzjkEgkbV4gapuExkEPkx4GqFUv0H2qBoBvioiL9pnm1YM0svZtGs9S9jVVHL4yKsIjzHaR9s4cyVUj7CuEPb7+mcR+XbUPqAt3pESZstNJG2DuZP9nkvA3Yt4RERmE/oRJYePGsYn04yOyoB5v2khzznAzth25BlK1PllOUKBz2o+uaFCsUmuYzEMNxbPMujtlTnmGnMsihig0/coIyXJaxlzVHq8h/HMK11jb0J8AWFH5GcjhZ/1PTXgx6q6voUuGqq6CnBgZIW3+7y/9jhwYR+2afE9e84hzMVzBdqOFg8ffUxVN3EBM6C16sUMjUhpuhKqmYC8AthWRHYRkYc8ZxQro2g808aE0vEs7H1A7j0mVCslh7t9kvrptoYrGXzkrx2oqqtG+1wNkvdfKq4C9oloyqK5TijWmaGqS4lIo5IQghpqcbPGWgiuOsBwXNZZieLfkpE7iDFtPePXKYE57iYkGjWir93pGK4K/I8Jw3ZbC7Te41gOXxbFvloy9g8CH4sEVx72Kxn2a5qQPJGw+2w14/P+2dNsWne1zIS2XasqIgsJ21FnrTefXj4EnNaGd4YK8k7RtVfh5TsKPEGYOnAQsImIfFREZnooslMrgdF9mtGbhb3fx4lmiJTK75FxM4uw1XklgxZ/bXna7wych338ei80v1RcRWhTqObwvn/f2wk9SpNqhDE1mVaSXXjhGBMwS4B55M8SG6QFLlGYoN0xz/DulPTz/88pgaGdOWZY5d1U0rYrWJEwTfrANlbTCzn0tz6fsXTMz6Hd+eiJkrCvicjPrGx4WiL2yxD2GjqKsBnm7DbCpZXfniLkjvq1iaV7SecSdhRdgfxp15sBG5onMmR0zS3AO0WORYRy67mEKsMHCUM8HxCRp2Pvxw2GDoqoYsbERoRdg2eTXdVYsbDs1VbZ1g/s3Sg8k1DBN4H87TO2My9pTjQNZE6i3JlXAs3O+6eq6gaMbCKZt2vylsC0/wMy3jLiLsKmmAAAAABJRU5ErkJggg=="

RSS_FEEDS = [
    ("Investing TR", "https://tr.investing.com/rss/news_301.rss"),
    ("Uzmancoin", "https://uzmancoin.com/feed/"),
    ("Coin Mühendisi · Analiz", "https://coinmuhendisi.com/blog/coin-analizleri/feed/"),
    ("Coin Mühendisi · Altcoin", "https://coinmuhendisi.com/blog/haber/altcoin-haberleri/feed/"),
    ("Coin Mühendisi · Ekonomi", "https://coinmuhendisi.com/blog/ekonomi-haberleri/feed/"),
    ("Coin Mühendisi · Projeler", "https://coinmuhendisi.com/blog/altcoin-projeleri/feed/"),
    ("Coin Mühendisi · Airdrop", "https://coinmuhendisi.com/blog/airdrop-haberleri/feed/"),
    ("BTC Haber", "https://www.btchaber.com/feed/"),
    ("Kriptokoin", "https://kriptokoin.com/feed/"),
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
]
FAPI = "https://fapi.binance.com"
SPOT_API = "https://api.binance.com"
TR_TZ = timezone(timedelta(hours=3))

def atomic_json_write(path, data, indent=None):
    """Aynı klasörde geçici dosyaya fsync edip atomik değiştir; son sürümü .bak tut."""
    target = os.path.abspath(path)
    folder = os.path.dirname(target) or os.getcwd()
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".perpradar-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
            f.flush(); os.fsync(f.fileno())
        if os.path.exists(target):
            try: shutil.copy2(target, target + ".bak")
            except Exception: pass
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp):
            try: os.unlink(tmp)
            except Exception: pass


def load_config():
    cfg = dict(DEFAULTS)
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception:
            backup = CONFIG_FILE + ".bak"
            if os.path.exists(backup):
                try:
                    with open(backup, "r", encoding="utf-8") as f:
                        cfg.update(json.load(f))
                except Exception: pass
    env_map = {"bot_token": "PERPRADAR_BOT_TOKEN",
               "chat_id": "PERPRADAR_CHAT_ID",
               "panel_key": "PERPRADAR_PANEL_KEY"}
    for key, env_name in env_map.items():
        value = os.getenv(env_name, "").strip()
        if value: cfg[key] = value
    return cfg


def save_config(cfg):
    stored = dict(cfg)
    # Ortam değişkeniyle sağlanan secretı diske geri yazma.
    for key, env_name in (("bot_token", "PERPRADAR_BOT_TOKEN"),
                          ("chat_id", "PERPRADAR_CHAT_ID"),
                          ("panel_key", "PERPRADAR_PANEL_KEY")):
        if os.getenv(env_name): stored.pop(key, None)
    atomic_json_write(CONFIG_FILE, stored, indent=2)

def load_workspace():
    base = {"watchlist": [], "alerts": [],
            "xau_tracker": {"side": "LONG", "entry": 4279.49,
                            "qty": 0.16, "leverage": 3}}
    if os.path.exists(WORKSPACE_FILE):
        try:
            with open(WORKSPACE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                base.update(data)
        except Exception: pass
    base["watchlist"] = list(base.get("watchlist") or [])[:40]
    base["alerts"] = list(base.get("alerts") or [])[:40]
    return base

def save_workspace():
    with WORKSPACE_LOCK:
        atomic_json_write(WORKSPACE_FILE, WORKSPACE, indent=2)

WORKSPACE = load_workspace()

# ============================ İNDİKATÖRLER ============================
def ema(arr, p):
    out = [None]*len(arr); k = 2/(p+1); prev = None
    for i, x in enumerate(arr):
        if prev is None:
            if i == p-1: prev = sum(arr[:p])/p; out[i] = prev
        else:
            prev = x*k + prev*(1-k); out[i] = prev
    return out

def sma(arr, p):
    out = [None]*len(arr); s = 0.0
    for i, x in enumerate(arr):
        s += x
        if i >= p: s -= arr[i-p]
        if i >= p-1: out[i] = s/p
    return out

def rsi_wilder(c, p=14):
    out = [None]*len(c); g = l = 0.0
    for i in range(1, len(c)):
        d = c[i]-c[i-1]; up, dn = max(d, 0.0), max(-d, 0.0)
        if i <= p:
            g += up; l += dn
            if i == p:
                g /= p; l /= p
                out[i] = 100.0 if l == 0 else 100-100/(1+g/l)
        else:
            g = (g*(p-1)+up)/p; l = (l*(p-1)+dn)/p
            out[i] = 100.0 if l == 0 else 100-100/(1+g/l)
    return out

def atr_wilder(h, l, c, p=14):
    out = [None]*len(c); prev = None
    for i in range(1, len(c)):
        tr = max(h[i]-l[i], abs(h[i]-c[i-1]), abs(l[i]-c[i-1]))
        if prev is None:
            if i == p:
                s = sum(max(h[j]-l[j], abs(h[j]-c[j-1]), abs(l[j]-c[j-1]))
                        for j in range(1, p+1))
                prev = s/p; out[i] = prev
        else:
            prev = (prev*(p-1)+tr)/p; out[i] = prev
    return out

def macd_hist(c):
    e12, e26 = ema(c, 12), ema(c, 26)
    line = [a-b if a is not None and b is not None else None for a, b in zip(e12, e26)]
    valid = [v for v in line if v is not None]
    sv = ema(valid, 9); sig = [None]*len(line); vi = 0
    for i, v in enumerate(line):
        if v is not None: sig[i] = sv[vi]; vi += 1
    return [a-b if a is not None and b is not None else None for a, b in zip(line, sig)]

def supertrend_dir(h, l, c, p=10, m=3.0):
    atr = atr_wilder(h, l, c, p)
    dirs = [0]*len(c); fu, fl, prev_upper = math.inf, -math.inf, True
    for i in range(len(c)):
        if atr[i] is None: continue
        mid = (h[i]+l[i])/2
        bu, bl = mid+m*atr[i], mid-m*atr[i]
        nfu = bu if (bu < fu or (i > 0 and c[i-1] > fu)) else fu
        nfl = bl if (bl > fl or (i > 0 and c[i-1] < fl)) else fl
        d = (1 if c[i] > nfu else -1) if prev_upper else (-1 if c[i] < nfl else 1)
        dirs[i] = d; prev_upper = (d == -1); fu, fl = nfu, nfl
    return dirs

def fp(x):
    if x >= 100: return f"{x:.2f}"
    if x >= 1: return f"{x:.4f}"
    return f"{x:.6g}"

def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def stoch_rsi(c, p=14, k=3, d=3):
    r = rsi_wilder(c, p)
    out = [None]*len(c)
    for i in range(len(c)):
        if r[i] is None: continue
        window = [x for x in r[max(0, i-p+1):i+1] if x is not None]
        if len(window) < p: continue
        mn, mx = min(window), max(window)
        out[i] = 0.0 if mx == mn else (r[i]-mn)/(mx-mn)*100
    ksm = sma([x if x is not None else 0 for x in out], k) if any(x is not None for x in out) else out
    return out, ksm

def bollinger(c, p=20, mult=2.0):
    m = sma(c, p); upper, lower = [None]*len(c), [None]*len(c)
    for i in range(p-1, len(c)):
        window = c[i-p+1:i+1]; mean = m[i]
        var = sum((x-mean)**2 for x in window)/p; sd = math.sqrt(var)
        upper[i] = mean+mult*sd; lower[i] = mean-mult*sd
    return m, upper, lower

def session_klines(kl, end_index=None):
    """Son kapanmış mumun UTC seansına ait mumları döndürür.

    Eski sürüm son 96 mumu tek bir seans gibi ele alıyordu. Bu, 4 saatlik
    grafikte yaklaşık 16 güne yayılan bir ortalama üretir ve VWAP'in amacını
    bozar. Kripto 7/24 olsa da günlük UTC seansı, tekrar üretilebilir ve net
    bir referanstır.
    """
    if not kl:
        return []
    end = len(kl) - 1 if end_index is None else min(end_index, len(kl) - 1)
    if end < 0:
        return []
    day = datetime.fromtimestamp(int(kl[end][0]) / 1000, timezone.utc).date()
    return [k for k in kl[:end + 1]
            if datetime.fromtimestamp(int(k[0]) / 1000, timezone.utc).date() == day]


def vwap_session(kl):
    """Aynı UTC seansı içindeki hacim ağırlıklı ortalama fiyat."""
    cum_pv = cum_v = 0.0; out = []
    for k in kl:
        h_, l_, c_, v_ = float(k[2]), float(k[3]), float(k[4]), float(k[5])
        tp = (h_ + l_ + c_) / 3
        cum_pv += tp * v_; cum_v += v_
        out.append(cum_pv / cum_v if cum_v else None)
    return out

def confirmed_pivots(values, lookback=60, left=2, right=2, kind="high"):
    """Yalnızca sağında da mum bulunan, yani kapanmış pivotları bulur."""
    start = max(left, len(values) - lookback)
    end = len(values) - right
    pivots = []
    for idx in range(start, end):
        value = values[idx]
        if value is None:
            continue
        window = values[idx-left:idx+right+1]
        if any(x is None for x in window):
            continue
        if kind == "high" and value == max(window) and window.count(value) == 1:
            pivots.append(idx)
        elif kind == "low" and value == min(window) and window.count(value) == 1:
            pivots.append(idx)
    return pivots


def rsi_divergence(closes, rsis, lookback=60):
    """Son iki teyitli fiyat pivotundaki RSI uyumsuzluğunu ölçer.

    Teyitsiz son mumdan divergence üretmez; bu yaklaşım sinyali geciktirir ama
    trend içindeki sahte dönüş uyarılarını ciddi biçimde azaltır.
    """
    if len(closes) < 30 or len(rsis) != len(closes):
        return (None, 0)
    highs = confirmed_pivots(closes, lookback, kind="high")
    lows = confirmed_pivots(closes, lookback, kind="low")
    if len(highs) >= 2:
        old, new = highs[-2], highs[-1]
        if (rsis[old] is not None and rsis[new] is not None and
                closes[new] > closes[old] and rsis[new] < rsis[old] - 3):
            gap = rsis[old] - rsis[new]
            return ("bear", min(100, int(gap * 8)))
    if len(lows) >= 2:
        old, new = lows[-2], lows[-1]
        if (rsis[old] is not None and rsis[new] is not None and
                closes[new] < closes[old] and rsis[new] > rsis[old] + 3):
            gap = rsis[new] - rsis[old]
            return ("bull", min(100, int(gap * 8)))
    return (None, 0)


def adx_wilder(h, l, c, p=14):
    """Wilder ADX; yön değil, trendin gücünü verir."""
    n = len(c); out = [None] * n
    if n <= p * 2:
        return out
    sm_tr = sm_plus = sm_minus = None
    dx_values = []
    for i in range(1, n):
        up = h[i] - h[i-1]; down = l[i-1] - l[i]
        plus = up if up > down and up > 0 else 0.0
        minus = down if down > up and down > 0 else 0.0
        tr = max(h[i]-l[i], abs(h[i]-c[i-1]), abs(l[i]-c[i-1]))
        if i < p:
            continue
        if i == p:
            sm_tr = sum(max(h[j]-l[j], abs(h[j]-c[j-1]), abs(l[j]-c[j-1]))
                        for j in range(1, p+1))
            sm_plus = sum(max(h[j]-h[j-1], 0.0)
                          if h[j]-h[j-1] > l[j-1]-l[j] else 0.0
                          for j in range(1, p+1))
            sm_minus = sum(max(l[j-1]-l[j], 0.0)
                           if l[j-1]-l[j] > h[j]-h[j-1] else 0.0
                           for j in range(1, p+1))
        else:
            sm_tr = sm_tr - sm_tr / p + tr
            sm_plus = sm_plus - sm_plus / p + plus
            sm_minus = sm_minus - sm_minus / p + minus
        if not sm_tr:
            continue
        pdi, mdi = 100 * sm_plus / sm_tr, 100 * sm_minus / sm_tr
        denom = pdi + mdi
        dx = 0.0 if denom == 0 else 100 * abs(pdi - mdi) / denom
        dx_values.append(dx)
        if len(dx_values) == p:
            out[i] = sum(dx_values) / p
        elif len(dx_values) > p:
            prev = out[i-1]
            out[i] = ((prev * (p-1)) + dx) / p if prev is not None else dx
    return out


def atr_regime(atrs, closes, lookback=50):
    """
    ATR'nin son N mumdaki ortalamasına göre volatilite rejimini sınıflar.
      • 'düşük': trend takip zayıf, sahte kırılım çok — cezalandır
      • 'normal': ideal
      • 'yüksek': volatilite üstünde, risk yüksek — cezalandır
      • 'aşırı': tehlike zonu — sinyal iptal
    """
    valid = [(a, c) for a, c in zip(atrs, closes) if a is not None]
    if len(valid) < lookback: return ("normal", 1.0)
    atr_pcts = [a/c*100 for a, c in valid[-lookback:]]
    now = atr_pcts[-1]
    avg = sum(atr_pcts)/len(atr_pcts)
    ratio = now/avg if avg > 0 else 1.0
    if ratio < 0.6: return ("düşük", ratio)
    if ratio > 2.2: return ("aşırı", ratio)
    if ratio > 1.6: return ("yüksek", ratio)
    return ("normal", ratio)


def vwap_bands(kl, mult=(1.0, 2.0)):
    """VWAP + standart sapma bantları. Fiyat 2σ üstündeyse aşırı gerilim."""
    # 4 saatlik grafikte günlük seans yalnızca 6 mum içerir. 5 mum, bantların
    # gösterim için anlamlı olabildiği en düşük pratik eştir; düşük örneklemde
    # sinyal ağırlığı zaten rejim ve hacim filtreleriyle sınırlanır.
    if len(kl) < 5: return None
    pv = []; vv = []; means = []
    cum_pv = cum_v = 0.0
    for k in kl:
        h_, l_, c_, v_ = float(k[2]), float(k[3]), float(k[4]), float(k[5])
        tp = (h_+l_+c_)/3
        cum_pv += tp*v_; cum_v += v_
        pv.append(tp); vv.append(v_)
        means.append(cum_pv/cum_v if cum_v else tp)
    # varyans hacim ağırlıklı
    total_v = sum(vv)
    if total_v <= 0: return None
    mean = means[-1]
    var = sum(vv[i]*(pv[i]-mean)**2 for i in range(len(pv)))/total_v
    sd = math.sqrt(var) if var > 0 else 0
    return {"mid": mean, "sd": sd,
            "u1": mean+mult[0]*sd, "l1": mean-mult[0]*sd,
            "u2": mean+mult[1]*sd, "l2": mean-mult[1]*sd}


def analyze_market(cfg, kl, funding):
    c = [float(k[4]) for k in kl]; h = [float(k[2]) for k in kl]
    l = [float(k[3]) for k in kl]; v = [float(k[5]) for k in kl]
    i = len(c)-2
    if i < 60: return None
    e20, e50, e200 = ema(c, 20), ema(c, 50), ema(c, 200)
    rsi = rsi_wilder(c); atr = atr_wilder(h, l, c)
    hist = macd_hist(c); st = supertrend_dir(h, l, c); vavg = sma(v, 20)
    adx = adx_wilder(h, l, c)
    stk_k, stk_d = stoch_rsi(c)
    bb_m, bb_u, bb_l = bollinger(c)
    active_session = session_klines(kl, i)
    vwap = vwap_session(active_session)
    # ---- yeni komponentler ----
    # Kapanmamış mum mevcut analize dahil edilmez.
    div_side, div_strength = rsi_divergence(c[:i+1], rsi[:i+1])
    regime, atr_ratio = atr_regime(atr, c)
    vwb = vwap_bands(active_session)
    price = c[i]
    vol_ratio = v[i]/vavg[i-1] if vavg[i-1] else 1.0
    hi = max(h[max(0, i-60):i-2]) if i > 3 else price
    lo = min(l[max(0, i-60):i-2]) if i > 3 else price
    d_hi = (hi-price)/price; d_lo = (price-lo)/price
    r = rsi[i]
    adx_now = adx[i]
    bb_width = ((bb_u[i]-bb_l[i]) / bb_m[i] * 100
                if bb_m[i] and bb_u[i] is not None and bb_l[i] is not None else None)
    trend_up = bool(e20[i] is not None and e50[i] is not None and
                    e200[i] is not None and price > e20[i] > e50[i] and price > e200[i] and st[i] == 1)
    trend_down = bool(e20[i] is not None and e50[i] is not None and
                      e200[i] is not None and price < e20[i] < e50[i] and price < e200[i] and st[i] == -1)
    if adx_now is not None and adx_now >= float(cfg.get("trend_adx_min", 20)) and (trend_up or trend_down):
        market_mode = "trend"
    elif adx_now is not None and adx_now <= float(cfg.get("range_adx_max", 17)):
        market_mode = "range"
    else:
        market_mode = "transition"

    # zengin indikatör dökümü (rapor için)
    ind = {}
    ind["trend_main"] = {"name": "EMA200 (Ana Trend)", "cat": "trend",
        "val": (f"Fiyat EMA200'ün {'ÜSTÜNDE' if e200[i] is not None and price > e200[i] else 'ALTINDA'}"
                if e200[i] is not None else "—"),
        "raw": e200[i], "bias": ("long" if e200[i] is not None and price > e200[i]
                                  else "short" if e200[i] is not None else "neutral"),
        "explain": "Uzun vadeli trendin yönü. Fiyat üstündeyse alıcılar hakim; altındaysa satıcılar."}
    if e20[i] is not None and e50[i] is not None:
        ema_bias = "long" if e20[i] > e50[i] and price > e20[i] else \
                   "short" if e20[i] < e50[i] and price < e20[i] else "neutral"
        ind["trend_short"] = {"name": "EMA20 / EMA50 Dizilimi", "cat": "trend",
            "val": f"EMA20 {fp(e20[i])} · EMA50 {fp(e50[i])}", "bias": ema_bias,
            "explain": "Kısa vadeli momentumun yönü. EMA20 EMA50 üstünde ve fiyat ikisinin üstündeyse teyitli yukarı ivme."}
    if st[i] != 0:
        ind["supertrend"] = {"name": "SuperTrend (10, 3.0)", "cat": "trend",
            "val": "YUKARI" if st[i] == 1 else "AŞAĞI",
            "bias": "long" if st[i] == 1 else "short",
            "explain": "Fiyat + ATR bazlı takip stopu. Yön değişimi net sinyaldir."}
    if adx_now is not None:
        adx_note = ("Trend güçlü" if adx_now >= float(cfg.get("trend_adx_min", 20))
                    else "Yatay / zayıf trend" if adx_now <= float(cfg.get("range_adx_max", 17))
                    else "Geçiş rejimi")
        ind["adx"] = {"name": "ADX (14) · Piyasa Rejimi", "cat": "yapı",
            "val": f"{adx_now:.1f} · {market_mode.upper()} · {adx_note}",
            "bias": "neutral",
            "raw": adx_now,
            "explain": "ADX yön vermez; trendin yeterince güçlü olup olmadığını söyler. Trend rejiminde devam, range rejiminde ortalamaya dönüş kuralları kullanılır."}
    if hist[i] is not None and hist[i-1] is not None:
        rising = hist[i] > hist[i-1]
        macd_val = ("Pozitif ve güçleniyor" if hist[i] > 0 and rising
                    else "Pozitif fakat zayıflıyor" if hist[i] > 0
                    else "Negatif ve güçleniyor" if hist[i] < 0 and not rising
                    else "Negatif fakat zayıflıyor")
        macd_bias = ("long" if hist[i] > 0 and rising else "short" if hist[i] < 0 and not rising
                     else "neutral")
        ind["macd"] = {"name": "MACD Histogramı", "cat": "momentum", "val": macd_val,
            "bias": macd_bias, "raw": hist[i],
            "explain": "İki EMA'nın farkı. Sıfır çizgisinin üstü/altı yön; büyüyor/küçülüyor ivmenin gücü."}
    if r is not None:
        rsi_bias = ("long" if 55 <= r <= 70 else "short" if 30 <= r <= 45
                    else "short" if r > 75 else "long" if r < 25 else "neutral")
        rsi_note = ("Yukarı momentum" if 55 <= r <= 70
                    else "AŞIRI ALIM — dönüş riski" if r > 75
                    else "Aşağı momentum" if 30 <= r <= 45
                    else "AŞIRI SATIM — tepki alımı riski" if r < 25 else "Nötr")
        ind["rsi"] = {"name": "RSI (14)", "cat": "momentum", "val": f"{r:.1f} · {rsi_note}",
            "bias": rsi_bias, "raw": r,
            "explain": "0-100 arası momentum. 30-70 sağlıklı, 75+ aşırı alım, 25- aşırı satım — uçlarda geç kalma riski."}
    if stk_k[i] is not None and stk_d[i] is not None:
        sk, sd = stk_k[i], stk_d[i]
        st_bias = ("short" if sk > 80 else "long" if sk < 20
                   else "long" if sk > sd else "short" if sk < sd else "neutral")
        st_note = ("Aşırı alım bölgesinde" if sk > 80
                   else "Aşırı satım bölgesinde" if sk < 20
                   else f"%K {sk:.0f} · %D {sd:.0f}")
        ind["stochrsi"] = {"name": "Stoch RSI", "cat": "momentum",
            "val": st_note, "bias": st_bias,
            "explain": "RSI'ın kendi kendine stokastiği — momentum uçlarına RSI'dan daha hassastır."}
    if bb_m[i] is not None and bb_u[i] is not None and bb_l[i] is not None:
        band_w = bb_u[i]-bb_l[i]
        pos = (price-bb_l[i])/band_w if band_w > 0 else 0.5
        bb_bias = ("short" if pos > 0.95 else "long" if pos < 0.05 else "neutral")
        bb_note = (f"Üst banda yaslı (%{pos*100:.0f}) — aşırı gerilim" if pos > 0.95
                   else f"Alt banda yaslı (%{pos*100:.0f}) — aşırı gerilim" if pos < 0.05
                   else f"Bant içinde (%{pos*100:.0f}) — dengeli")
        ind["bbands"] = {"name": "Bollinger Bantları (20, 2σ)", "cat": "volatilite",
            "val": bb_note, "bias": bb_bias,
            "explain": "Fiyatın standart sapma bantları. Bant dışı hareket istatistiksel uç noktadır — ortalamaya dönüş bekleyebilirsin."}
    if vwap and vwap[-1] is not None:
        vw = vwap[-1]
        vw_bias = "long" if price > vw else "short"
        ind["vwap"] = {"name": "VWAP", "cat": "hacim",
            "val": f"{fp(vw)} — fiyat {'üstünde' if price > vw else 'altında'}",
            "bias": vw_bias,
            "explain": "Hacim ağırlıklı ortalama fiyat. Kurumsal masalar bunun etrafında işlem yapar; üstünde alıcı, altında satıcı avantajlı."}
    vol_bias = ("long" if vol_ratio >= 1.5 else "neutral" if vol_ratio >= 1.0 else "short")
    ind["volume"] = {"name": "Hacim", "cat": "hacim",
        "val": f"x{vol_ratio:.2f} · {'yüksek' if vol_ratio >= 1.5 else 'normal' if vol_ratio >= 1.0 else 'düşük — teyit yok'}",
        "bias": vol_bias, "raw": vol_ratio,
        "explain": "Mum hacminin 20-mum ortalamasına oranı. Yükseliş/düşüş yüksek hacimle gelirse gerçek; düşük hacimde kırılım şüpheli."}
    # hacim divergence: son 5 mum fiyat yönü ile hacim yönü zıt mı
    p_slope = c[i]-c[i-5] if i >= 5 else 0
    v_slope = sum(v[i-4:i+1])/5-sum(v[i-9:i-4])/5 if i >= 9 else 0
    if abs(p_slope) > 0 and abs(v_slope) > 0:
        div = (p_slope > 0 and v_slope < 0) or (p_slope < 0 and v_slope > 0)
        if div:
            ind["vol_div"] = {"name": "Hacim / Fiyat Uyumsuzluğu", "cat": "hacim",
                "val": ("Fiyat yukarı, hacim düşüyor — rallinin yakıtı azalıyor"
                        if p_slope > 0 else "Fiyat aşağı, hacim düşüyor — düşüşün ivmesi zayıflıyor"),
                "bias": "short" if p_slope > 0 else "long",
                "explain": "Fiyat hareketi hacimle desteklenmiyorsa mevcut yön zayıftır — trend değişimi yaklaşıyor olabilir."}
    if e200[i] is not None and atr[i]:
        dist_atr = abs(price-e200[i])/atr[i]
        ind["ema_dist"] = {"name": "EMA200'den Uzaklık", "cat": "yapı",
            "val": f"{dist_atr:.1f} × ATR",
            "bias": "short" if price > e200[i] and dist_atr > 3
                    else "long" if price < e200[i] and dist_atr > 3 else "neutral",
            "explain": "Fiyat ana ortalamadan çok uzaklaştıysa (3× ATR üstü) ortalamaya dönüş riski artar."}
    ind["sr"] = {"name": "Yakın Destek / Direnç", "cat": "yapı",
        "val": f"Direnç {fp(hi)} (%{d_hi*100:.1f}) · Destek {fp(lo)} (%{d_lo*100:.1f})",
        "bias": ("short" if 0 <= d_hi < 0.01 else "long" if 0 <= d_lo < 0.01 else "neutral"),
        "explain": "Son 60 mumun en yüksek/düşük noktası. Fiyat seviyeye çok yakınsa reaksiyon beklenir."}
    if funding is not None:
        fpc = funding*100
        fund_bias = "short" if fpc > 0.03 else "long" if fpc < -0.03 else "neutral"
        fund_note = ("Long tarafı aşırı kalabalık — kısa vadeli düzeltme riski" if fpc > 0.03
                     else "Short tarafı kalabalık — kısa vadeli sıkıştırma riski" if fpc < -0.03
                     else "Dengeli")
        ind["funding"] = {"name": "Funding Rate", "cat": "duyarlılık",
            "val": f"%{fpc:+.4f} · {fund_note}", "bias": fund_bias, "raw": fpc,
            "explain": "Vadeli-spot fark oranı. Pozitif = long ödüyor (aşırıda squeeze riski). Negatif = short ödüyor."}

    # yeni: RSI DIVERGENCE (klasik RSI'ın en güvenilir formasyonu)
    if div_side:
        div_note = ("Fiyat yeni tepe yaptı ama RSI daha düşük — alış tükenmesi (bearish div)"
                    if div_side == "bear"
                    else "Fiyat yeni dip yaptı ama RSI daha yüksek — satış tükenmesi (bullish div)")
        ind["rsi_div"] = {"name": "RSI Divergence", "cat": "momentum",
            "val": f"{div_note} · güç {div_strength}/100",
            "bias": "short" if div_side == "bear" else "long",
            "explain": "Divergence, klasik RSI'ın en güvenilir sinyalidir. "
                       "Fiyat ile momentumun ayrılması, mevcut yönün tükendiğini söyler — "
                       "trendin dönme olasılığı bariz şekilde artar."}

    # yeni: ATR REJİMİ (volatilite kalite süzgeci)
    if regime:
        ind["atr_regime"] = {"name": "ATR Rejimi", "cat": "volatilite",
            "val": f"{regime.upper()} (mevcut ATR ortalamanın %{atr_ratio*100:.0f}'inde)",
            "bias": ("short" if regime == "aşırı" else "neutral"),
            "explain": "Volatilitenin ortalamaya göre konumu. Düşük rejimde trendler zayıf "
                       "ve sahte kırılım çok; aşırı rejimde risk katlanır, geniş fitiller stopları "
                       "vurur. Normal rejim en verimli işlem alanıdır."}

    # yeni: VWAP σ bantları
    if vwb:
        # fiyat kaç σ'de?
        z = (price-vwb["mid"])/vwb["sd"] if vwb["sd"] > 0 else 0
        vwb_bias = ("short" if z > 1.8 else "long" if z < -1.8 else "neutral")
        vwb_note = (f"Fiyat VWAP+{z:.1f}σ üstünde — aşırı gerilim" if z > 1.8
                    else f"Fiyat VWAP{z:.1f}σ altında — aşırı gerilim" if z < -1.8
                    else f"Fiyat VWAP {z:+.1f}σ mesafesinde — dengeli")
        ind["vwap_bands"] = {"name": "VWAP σ Bantları", "cat": "hacim",
            "val": vwb_note, "bias": vwb_bias,
            "explain": "VWAP + hacim ağırlıklı standart sapma. Fiyat ±2σ dışında ise "
                       "istatistiksel uç noktadadır — ortalamaya dönüş baskındır."}

    # skorlama (eski mantık, hep aynı ağırlıklar)
    longF, shortF = [], []
    F = lambda a, t, w: a.append((t, w))
    if e200[i] is not None:
        (F(longF, "Fiyat EMA200 üstünde (ana trend yukarı)", 14) if price > e200[i]
         else F(shortF, "Fiyat EMA200 altında (ana trend aşağı)", 14))
    if e20[i] is not None and e50[i] is not None:
        if e20[i] > e50[i] and price > e20[i]: F(longF, "Kısa EMA dizilimi yukarı", 10)
        elif e20[i] < e50[i] and price < e20[i]: F(shortF, "Kısa EMA dizilimi aşağı", 10)
    if st[i] == 1: F(longF, "SuperTrend yukarı", 12)
    elif st[i] == -1: F(shortF, "SuperTrend aşağı", 12)
    if hist[i] is not None and hist[i-1] is not None:
        rising = hist[i] > hist[i-1]
        if hist[i] > 0 and rising: F(longF, "MACD pozitif ve güçleniyor", 10)
        elif hist[i] > 0: F(longF, "MACD pozitif ama zayıflıyor", 4)
        elif hist[i] < 0 and not rising: F(shortF, "MACD negatif ve güçleniyor", 10)
        elif hist[i] < 0: F(shortF, "MACD negatif ama zayıflıyor", 4)
    if r is not None:
        if 55 <= r <= 70: F(longF, f"RSI {r:.1f} — yukarı momentum", 8)
        elif r > 75: F(shortF, f"RSI {r:.1f} — aşırı alım (long için geç)", 10)
        elif 30 <= r <= 45: F(shortF, f"RSI {r:.1f} — aşağı momentum", 8)
        elif r < 25: F(longF, f"RSI {r:.1f} — aşırı satım (short için geç)", 10)
    if 0 <= d_hi < 0.01: F(shortF, "Yakın direncin dibinde (long için kötü konum)", 8)
    if 0 <= d_lo < 0.01: F(longF, "Yakın desteğin üstünde (short için kötü konum)", 8)
    if funding is not None:
        fpc = funding*100
        if fpc > 0.03: F(shortF, f"Funding +%{fpc:.3f} — long kalabalık", 6)
        elif fpc < -0.03: F(longF, f"Funding %{fpc:.3f} — short kalabalık", 6)
    # YENİ: RSI Divergence - klasik RSI'ın en güvenilir formasyonu, ağır ağırlık
    if div_side == "bull":
        F(longF, f"RSI Divergence (bullish, güç {div_strength}) — momentum döndü", 13)
    elif div_side == "bear":
        F(shortF, f"RSI Divergence (bearish, güç {div_strength}) — momentum döndü", 13)
    # YENİ: VWAP σ bandları
    if vwb:
        z = (price-vwb["mid"])/vwb["sd"] if vwb["sd"] > 0 else 0
        if z > 1.8: F(shortF, f"VWAP +{z:.1f}σ üstünde (aşırı gerilim)", 9)
        elif z < -1.8: F(longF, f"VWAP {z:.1f}σ altında (aşırı gerilim)", 9)
        elif -0.5 < z < 0.5 and vwb["sd"] > 0:
            F(longF if price > vwb["mid"] else shortF,
              f"VWAP {'üstünde' if price > vwb['mid'] else 'altında'} — kurumsal taraf", 5)

    # ------------------------------------------------------------------
    # V3 SKORLAMA: Aynı fiyat bilgisini üç kez puanlamayı bırak.
    # EMA'lar, MACD ve SuperTrend ayrı kanıt değil; tek bir "trend paketi"
    # olarak değerlendirilir. Önce ADX ile rejim seçilir, ardından sadece o
    # rejime uygun setup aranır. Yukarıdaki eski katkılar görsel rapor için
    # kalır; burada sıfırlanıp yeni, grup bazlı skora geçilir.
    # ------------------------------------------------------------------
    longF, shortF = [], []
    def add_group(direction, text, weight):
        F(longF if direction == "long" else shortF, text, weight)

    trend_dir = "long" if trend_up else "short" if trend_down else None
    z = (price-vwb["mid"])/vwb["sd"] if vwb and vwb["sd"] > 0 else None
    pdir = "long" if p_slope > 0 else "short" if p_slope < 0 else None
    macd_long = bool(hist[i] is not None and hist[i-1] is not None and
                     hist[i] > 0 and hist[i] > hist[i-1])
    macd_short = bool(hist[i] is not None and hist[i-1] is not None and
                      hist[i] < 0 and hist[i] < hist[i-1])
    stoch_long = bool(stk_k[i] is not None and stk_d[i] is not None and
                      stk_k[i] > stk_d[i])
    stoch_short = bool(stk_k[i] is not None and stk_d[i] is not None and
                       stk_k[i] < stk_d[i])

    if market_mode == "trend" and trend_dir:
        add_group(trend_dir, "Trend paketi: EMA20/50/200 ve SuperTrend aynı yönde", 28)
        momentum_ok = ((trend_dir == "long" and macd_long and r is not None and 50 <= r <= 70) or
                       (trend_dir == "short" and macd_short and r is not None and 30 <= r <= 50))
        if momentum_ok:
            add_group(trend_dir, "Momentum paketi: MACD ve RSI trend devamını teyit ediyor", 16)
        if pdir == trend_dir and vol_ratio >= cfg["vol_confirm"]:
            add_group(trend_dir, f"Hacim fiyat hareketini teyit ediyor (x{vol_ratio:.2f})", 12)
        if ((trend_dir == "long" and (0 <= d_lo < 0.015 or price > hi)) or
                (trend_dir == "short" and (0 <= d_hi < 0.015 or price < lo))):
            add_group(trend_dir, "Yapı paketi: destek/direnç trend yönünü destekliyor", 8)
        if z is not None and ((trend_dir == "long" and -0.8 <= z <= 1.2) or
                              (trend_dir == "short" and -1.2 <= z <= 0.8)):
            add_group(trend_dir, "VWAP çevresinde sağlıklı trend konumu", 6)
    elif market_mode == "range":
        # Range'de trend takip etme; yalnızca iki bağımsız dönüş koşuluyla çalış.
        if r is not None and z is not None and r <= 32 and z <= -1.2 and stoch_long:
            add_group("long", "Range dönüşü: RSI, Stoch RSI ve VWAP alt bandı birlikte", 22)
        elif r is not None and z is not None and r >= 68 and z >= 1.2 and stoch_short:
            add_group("short", "Range dönüşü: RSI, Stoch RSI ve VWAP üst bandı birlikte", 22)
        if div_side == "bull" and r is not None and r < 45:
            add_group("long", f"Teyitli bullish RSI divergence ({div_strength}/100)", 8)
        elif div_side == "bear" and r is not None and r > 55:
            add_group("short", f"Teyitli bearish RSI divergence ({div_strength}/100)", 8)
        if pdir and vol_ratio >= cfg["vol_confirm"] * 0.9:
            add_group(pdir, f"Dönüş hacmi yeterli (x{vol_ratio:.2f})", 10)
        if r is not None and r < 35 and 0 <= d_lo < 0.015:
            add_group("long", "Yakın destek dönüş setupını destekliyor", 8)
        elif r is not None and r > 65 and 0 <= d_hi < 0.015:
            add_group("short", "Yakın direnç dönüş setupını destekliyor", 8)
    else:
        # Geçiş rejiminde yalnızca yön bilgisi gösterilir; otomatik sinyal yok.
        if trend_dir:
            add_group(trend_dir, "Kısmi trend hizası var; ancak rejim teyitsiz", 18)

    # Funding yön seçen ana sinyal değil, kalabalıklaşma için düşük ağırlıklı
    # karşıt kanıttır. Böylece tek başına trade yönünü tersine çeviremez.
    if funding is not None:
        fpc = funding * 100
        if fpc > 0.05:
            add_group("short", f"Aşırı pozitif funding: long tarafı kalabalık (%{fpc:.3f})", 5)
        elif fpc < -0.05:
            add_group("long", f"Aşırı negatif funding: short tarafı kalabalık (%{fpc:.3f})", 5)
    L = sum(w for _, w in longF); Sw = sum(w for _, w in shortF)
    total = L+Sw
    if total == 0: return None
    side = "LONG" if L >= Sw else "SHORT"
    pros, cons = (longF, shortF) if side == "LONG" else (shortF, longF)
    abs_pts = L if side == "LONG" else Sw
    karsi_pts = Sw if side == "LONG" else L

    # ---------------------------------------------------------------
    # SKOR — 1 Ağustos 2026'da değiştirildi.
    #
    # ESKİ: skor = L / (L+Sw) * 100   → ORAN ölçüyordu.
    #   Sorun: skor 100, "her şey mükemmel" değil "karşı tarafta hiçbir şey
    #   yok" demekti. Bu da genelde hiçbir indikatörün konuşmadığı ZAYIF
    #   tabloda oluyordu. Ölçüm bunu doğruladı: dört ayrı veri kümesinde
    #   skor 95-100 olan işlemler kaybetti, skor 78-84 olanlar kazandı.
    #
    # YENİ: skor = mutlak güç / tavan * 100, karşı kanıt cezalandırılır.
    #   Artık 100 = "bir sürü indikatör aynı yönde ve güçlü".
    #   Az sayıda indikatörün tek yönde konuştuğu tablo düşük skor alır.
    # ---------------------------------------------------------------
    tavan = float(cfg.get("score_max_pts", 70))
    net_guc = abs_pts - karsi_pts*0.5      # karşı kanıt yarım ağırlıkla düşülür
    score = int(round(max(0.0, min(100.0, net_guc / max(1.0, tavan) * 100))))
    netlik = round(abs_pts/total*100)      # eski ölçü — sadece bilgi amaçlı

    blockers = []
    required_score = int(cfg["score_threshold"])
    required_abs = int(cfg.get("min_abs_score", 40))
    if market_mode == "range":
        required_score = max(55, required_score - 10)
        required_abs = max(32, required_abs - 8)
    if market_mode == "transition":
        blockers.append("ADX geçiş rejiminde — trend/range setupı teyitsiz")
    if score < required_score:
        blockers.append(f"skor {score} < rejim eşiği {required_score}")
    if abs_pts < required_abs:
        blockers.append(f"mutlak güç {abs_pts} < {required_abs} — setup zayıf")
    if vol_ratio < cfg["vol_confirm"]: blockers.append(f"hacim x{vol_ratio:.2f} — teyit yok")
    if side == "LONG" and r is not None and r > float(cfg.get("rsi_long_hard", 85)):
        blockers.append(f"RSI {r:.1f} — gerçek uç aşırı alım")
    if side == "SHORT" and r is not None and r < float(cfg.get("rsi_short_hard", 15)):
        blockers.append(f"RSI {r:.1f} — gerçek uç aşırı satım")
    # YENİ FİLTRE 1: aşırı volatilitede sinyal yok (geniş fitiller stopu vurur)
    if regime == "aşırı": blockers.append(f"ATR aşırı rejim (ort x{atr_ratio:.1f}) — geniş fitil riski")
    # YENİ FİLTRE 2: düşük volatilitede sadece güçlü setup'lar (sahte kırılım engeli)
    if regime == "düşük" and score < int(cfg.get("low_vol_min_score", 65)):
        blockers.append(f"ATR düşük rejim + skor yetersiz (sahte kırılım riski)")
    # Teyitli divergence, seçilen yönün tersindeyse kurulum iptal edilir.
    if div_side == "bear" and side == "LONG" and score < int(cfg.get("divergence_veto_below", 75)):
        blockers.append(f"Bearish RSI divergence LONG'a karşı")
    if div_side == "bull" and side == "SHORT" and score < int(cfg.get("divergence_veto_below", 75)):
        blockers.append(f"Bullish RSI divergence SHORT'a karşı")
    a = atr[i] or price*0.01
    entry = price
    # (a) ATR tabanli mesafe
    atr_sl_dist = max(cfg["sl_atr_mult"]*a, price*cfg["min_sl_pct"]/100)
    # (b) YAPI tabanli mesafe — son salinim dibi/tepesinin otesi + tampon
    lb = int(cfg.get("swing_lookback", 24))
    swing_dist = 0.0
    try:
        seg_lo = min(l[max(0, i-lb):i+1]); seg_hi = max(h[max(0, i-lb):i+1])
        buf = float(cfg.get("swing_buffer_atr", 0.5))*a   # fitil tamponu
        swing_dist = ((entry-seg_lo)+buf) if side == "LONG" else ((seg_hi-entry)+buf)
    except Exception:
        swing_dist = 0.0
    # Stop yapının ötesinde olmalı. Eski sürüm bu mesafeyi tavana kırpıyor ve
    # stopu swing'in içine sokabiliyordu; artık bu tür kurulum sinyal vermez.
    cap = price*float(cfg.get("max_sl_pct", 4.5))/100
    raw_sl_dist = max(atr_sl_dist, swing_dist)
    smart_stop_used = False
    smart_stop_ok = (
        int(cfg.get("smart_stop", 1))
        and market_mode == "trend"
        and score >= int(cfg.get("smart_stop_min_score", 77))
        and vol_ratio >= float(cfg.get("smart_stop_min_vol", 1.5))
    )
    if raw_sl_dist > cap and smart_stop_ok:
        # Uzak eski yapı veya geniş ATR güçlü trend adayını tamamen susturmasın.
        # Risk büyütülmez; stop, kullanıcının belirlediği yüzde tavana sabitlenir.
        sl_dist = cap
        smart_stop_used = True
    else:
        sl_dist = raw_sl_dist
        if sl_dist > cap:
            blockers.append(f"yapısal stop %{sl_dist/price*100:.2f}; izin verilen %{cap/price*100:.2f} üstünde")
    sl = entry-sl_dist if side == "LONG" else entry+sl_dist
    tps = [(entry+m*sl_dist) if side == "LONG" else (entry-m*sl_dist)
           for m in cfg["tp_r_mults"]]

    # özet cümle (analiz raporunun başlığı)
    long_count = sum(1 for x in ind.values() if x["bias"] == "long")
    short_count = sum(1 for x in ind.values() if x["bias"] == "short")
    neut_count = sum(1 for x in ind.values() if x["bias"] == "neutral")
    if blockers:
        headline = "İşlem için henüz olgun bir tablo yok — teyit filtresi bekliyor."
    elif score >= 85:
        headline = f"Güçlü {side} {market_mode} kurulumu — bağımsız kanıt grupları hizalı."
    elif score >= required_score:
        headline = f"Geçerli {side} {market_mode} kurulumu — rejime uygun teyitler yeterli."
    else:
        headline = "Çelişkili tablo — {} lehte, {} aleyhte faktör dengeli.".format(long_count, short_count)

    return {"side": side, "score": score, "netlik": netlik,
            "guc_puan": abs_pts, "karsi_puan": karsi_pts,
            "price": price, "entry": entry, "sl": sl,
            "tps": tps, "sl_pct": sl_dist/entry*100, "vol_ratio": vol_ratio,
            "raw_sl_pct": raw_sl_dist/entry*100,
            "stop_basis": ("akıllı risk tavanı" if smart_stop_used else "ATR + yapı"),
            "rsi": r, "funding": funding, "pros": pros, "cons": cons,
            "blockers": blockers, "fires": len(blockers) == 0,
            "candle_open": int(kl[i][0]), "indicators": ind, "headline": headline,
            "counts": {"long": long_count, "short": short_count, "neutral": neut_count},
            "atr": atr[i], "resistance": hi, "support": lo,
            "market_mode": market_mode, "adx": adx_now,
            "required_score": required_score}

def fib_levels(kl, lookback=200):
    """Son N mumun swing high/low aralığında %38.2 / %50 / %61.8 fib seviyeleri."""
    if len(kl) < 30: return None
    seg = kl[-lookback:]
    hi = max(float(k[2]) for k in seg)
    lo = min(float(k[3]) for k in seg)
    if hi <= lo: return None
    rng = hi - lo
    return {"hi": hi, "lo": lo,
            "f382": hi - rng*0.382,
            "f500": hi - rng*0.5,
            "f618": hi - rng*0.618}


def build_pro_analysis_message(sym, mtf, price, price_change_24h=None):
    """
    Çoklu zaman dilimi analiz raporu — TP/SL yok, senaryo bazlı profesyonel format.
    mtf: {"15m": info, "1h": info, "4h": info}  (her biri analyze_market çıktısı)
    """
    now = datetime.now(TR_TZ).strftime("%d %b %Y · %H:%M")
    price_str = fp(price)

    # --- durum özeti (üst zaman diliminde ne var) ---
    a4 = mtf.get("4h"); a1 = mtf.get("1h"); a15 = mtf.get("15m")
    # yön uyumu
    dirs = [(tf, a.get("side") if a else None,
             a["price"] > (a.get("indicators", {})
                           .get("trend_main", {}).get("raw") or a["price"])
             if a and a.get("indicators", {}).get("trend_main", {}).get("raw") else None)
            for tf, a in (("15m", a15), ("1h", a1), ("4h", a4))]

    # --- seviye tablosu ---
    fibs4h = mtf.get("_fibs")
    levels = []
    if a15 and a15.get("resistance"):
        levels.append(("Yakın direnç", fp(a15["resistance"])))
    if a15 and a15.get("support"):
        levels.append(("Yakın destek", fp(a15["support"])))
    if fibs4h:
        levels.append(("4s dip", fp(fibs4h["lo"])))
        levels.append(("4s tepe", fp(fibs4h["hi"])))
        levels.append(("%38.2 fib", fp(fibs4h["f382"])))
        levels.append(("%50 fib", fp(fibs4h["f500"])))
        levels.append(("%61.8 fib", fp(fibs4h["f618"])))

    # --- zaman dilimi karşılaştırma satırları ---
    def tf_line(name, a):
        if a is None: return f"🔹 <b>{name}</b> — veri yok"
        trend = "Yükseliş" if a["side"] == "LONG" else "Düşüş"
        ind = a.get("indicators", {})
        ema200 = ind.get("trend_main", {}).get("val", "—").replace(
            "Fiyat EMA200'ün ", "").replace("ÜSTÜNDE", "Üstünde ✅").replace(
            "ALTINDA", "Altında ❌")
        rsi = f"{a['rsi']:.1f}" if a.get("rsi") is not None else "—"
        vol = ind.get("volume", {}).get("val", "")
        vol_short = ("Yüksek" if "yüksek" in vol.lower()
                     else "Düşük" if "düşük" in vol.lower() else "Normal")
        return (f"🔹 <b>{name}</b> — Trend: {trend} | EMA200: {ema200} | "
                f"RSI: {rsi} | Hacim: {vol_short}")

    tf_block = "\n".join(tf_line(n, a) for n, a in
                        (("15dk", a15), ("1sa", a1), ("4sa", a4)))

    # --- bulgular (motor sinyallerinden otomatik türet) ---
    bulgular = []
    # 1) trend uyumsuzluğu
    sides = [x[1] for x in dirs if x[1]]
    if len(set(sides)) > 1:
        bulgular.append("<b>1️⃣ Zaman dilimleri hizasız.</b>\n"
            "Kısa vade ile uzun vade farklı yön gösteriyor — teyitli bir hareket "
            "için iki tarafın buluşması gerekir. Şu an bir çatışma anındayız.")

    # 2) hacim teyidi
    weak_vol = []
    for name, a in (("15dk", a15), ("1sa", a1)):
        if a and a.get("vol_ratio") is not None and a["vol_ratio"] < 1.0:
            weak_vol.append(name)
    if weak_vol:
        bulgular.append(f"<b>{len(bulgular)+1}️⃣ Kırılım/hareket hacimsiz.</b>\n"
            f"{', '.join(weak_vol)}'te hacim ortalamanın altında. Hacimsiz hareketler "
            "en sık geri çekilen hareketlerdir; alıcı/satıcı ısrarı yok demektir.")

    # 3) RSI uçları
    hot = []
    for name, a in (("15dk", a15), ("1sa", a1), ("4sa", a4)):
        if a and a.get("rsi") is not None:
            if a["rsi"] >= 75: hot.append(f"{name} RSI {a['rsi']:.0f} (aşırı alım)")
            elif a["rsi"] <= 25: hot.append(f"{name} RSI {a['rsi']:.0f} (aşırı satım)")
    if hot:
        bulgular.append(f"<b>{len(bulgular)+1}️⃣ Momentum uçta.</b>\n"
            + " · ".join(hot) + ". Uç bölgelerde giriş, tersine hareketin başladığı "
            "yerdir; teyit görmeden pozisyon açmak riski büyütür.")

    # 4) EMA'dan uzaklık (yapı boşluğu)
    for name, a in (("4sa", a4), ("1sa", a1)):
        if a and a.get("indicators", {}).get("ema_dist", {}).get("val"):
            v = a["indicators"]["ema_dist"]["val"]
            try:
                mult = float(v.split("×")[0].strip())
                if mult >= 3:
                    bulgular.append(f"<b>{len(bulgular)+1}️⃣ Altta yapısal boşluk.</b>\n"
                        f"{name}'te fiyat EMA200'den {mult:.1f}× ATR uzakta. Aradaki "
                        "bölgede kayda değer işlem görmüş bir yapı yoksa, momentum "
                        "kesildiğinde fiyatı yavaşlatacak seviye bulunmaz.")
                    break
            except Exception: pass

    # 5) genel dengeye dair olumlu/negatif kalan tek gözlem
    if a4 and not bulgular:
        bulgular.append(f"<b>1️⃣ Zaman dilimleri hizalı ve teyitli.</b>\n"
            f"{a4['side']} yönünde 4sa da onaylıyor, kısa vadeler de aynı yönde. "
            "Yapısal olarak temiz bir görüntü.")

    bulgular_txt = "\n\n".join(bulgular[:4]) if bulgular else \
        "Belirgin bir teknik uyarı yok — grafik dengeli görünüyor."

    # --- seviye bloğu ---
    lvl_txt = "\n".join(f"📍 {name}: <code>{v}</code>" for name, v in levels)

    # --- senaryolar ---
    green = "🟢 <b>Yukarı teyidi:</b> 1sa veya 4sa mumunun EMA200 üzerinde hacimle " \
            "kapanması. Bu olmadan yükseliş teyitli sayılmaz."
    red = "🔴 <b>Aşağı teyidi:</b> Yakın desteğin altında saatlik kapanış — altında " \
          "kayda değer alım bölgesi olmadığı için hareketin devam etme olasılığı yüksek."
    white = "⚪ <b>Mevcut:</b> "
    if a15 and a1 and a15["side"] == a1["side"]:
        white += f"{a15['side']} eğilimi baskın ama üst zaman dilimi teyidi net değil."
    else:
        white += "İki senaryonun da teyidi yok. Grafik net yön sinyali üretmiyor."

    # --- risk notu (dinamik) ---
    risk_bits = []
    if weak_vol: risk_bits.append("düşük hacim")
    if hot: risk_bits.append("düşük zaman diliminde momentum ucu")
    if len(set(sides)) > 1: risk_bits.append("zaman dilimi çatışması")
    risk_txt = ("Bu grafikte " + " + ".join(risk_bits) + " kombinasyonu var. "
                "Kaldıraçlı işlem için normalden yüksek riskli tablo; pozisyon boyutu "
                "küçük tutulmalı, stop mesafesi geniş planlanmalı."
                if risk_bits else
                "Grafik dengeli görünüyor, ancak her kaldıraçlı işlem risk barındırır.")

    ch = f"  ({price_change_24h:+.2f}% 24s)" if price_change_24h is not None else ""
    return (f"📊 <b>{sym} — ÇOK ZAMANLI ANALİZ</b>\n"
            f"<i>Binance Futures · {now}</i>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>DURUM</b>\n"
            f"Güncel fiyat: <code>{price_str}</code>{ch}. "
            f"Aşağıdaki tablo, üç farklı zaman diliminde grafiğin ne söylediğini "
            f"bir arada gösterir.\n\n"
            f"<b>ZAMAN DİLİMİ KARŞILAŞTIRMASI</b>\n{tf_block}\n\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>ÖNE ÇIKAN BULGULAR</b>\n\n{bulgular_txt}\n\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>SEVİYELER</b>\n{lvl_txt}\n\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>SENARYOLAR</b>\n{green}\n\n{red}\n\n{white}\n\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⚠️ <b>RİSK NOTU</b>\n{risk_txt}\n\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<i>📌 Bu içerik teknik analiz paylaşımıdır, yatırım tavsiyesi değildir. "
            f"Tüm işlem kararları ve sorumluluğu kişinin kendisine aittir.</i>")


def build_analysis_message(sym, tf, a):
    emoji = "🟢" if a["side"] == "LONG" else "🔴"
    parts = []
    if a["pros"]:
        parts.append(f"{a['side']} tezini destekleyenler: "
                     + ", ".join(l.lower() for l, _ in a["pros"][:3]) + ".")
    if a["cons"]:
        parts.append("Karşı tarafta: "
                     + ", ".join(l.lower() for l, _ in a["cons"][:2]) + ".")
    if a["fires"]:
        parts.append(f"Skor {a['score']}/100 ve tüm teyit filtreleri geçildi — "
                     f"kurallara göre geçerli bir {a['side']} kurulumu.")
    else:
        parts.append("Ancak teyit filtresine takıldı (" + "; ".join(a["blockers"])
                     + ") — bu tabloda beklemek kuralın gereği.")
    yorum = esc(" ".join(parts))
    rsi_s = f"{a['rsi']:.1f}" if a["rsi"] is not None else "—"
    fund_s = f"%{a['funding']*100:.3f}" if a["funding"] is not None else "—"
    tp_lines = "\n".join(f"      TP{i+1}  <code>{fp(t)}</code>"
                         for i, t in enumerate(a["tps"]))
    durum = "✅ TEYİTLİ" if a["fires"] else "⏳ BEKLE"
    return (f"🔎 <b>ANALİZ — {sym}</b>  <code>{tf}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"{emoji} Yön: <b>{a['side']}</b> · Skor: <b>{a['score']}/100</b> · {durum}\n"
            f"📊 RSI {rsi_s} · Hacim x{a['vol_ratio']:.2f} · Fund {fund_s}\n\n"
            f"💬 <b>Yorum:</b> {yorum}\n\n"
            f"🎯 Giriş: <code>{fp(a['entry'])}</code>\n"
            f"🛑 Stop: <code>{fp(a['sl'])}</code>  <i>(%{a['sl_pct']:.2f})</i>\n"
            f"🎯 Hedefler:\n{tp_lines}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<i>⚠️ Yatırım tavsiyesi değildir.</i>")

# ============================ MOTOR ============================
class Engine(threading.Thread):
    def __init__(self, cfg):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.stop_flag = threading.Event()
        self.S = requests.Session()
        self.S.headers.update({"User-Agent": "Mozilla/5.0 (PerpRadarTerminal/2.0)"})
        self.state_lock = threading.RLock()
        self.state = self._load_state()
        self.universe = []
        self.cooldown = {}; self.seen_candle = {}
        self.today_signals = 0; self.today_key = ""
        self.btc_paused = False; self.btc_dir = 0; self.btc_chg = 0.0
        self.loss_streak = 0; self.loss_pause_until = 0.0
        self.btc_htf = 0
        self.last_htf_check = 0.0
        self.recent_sls = []; self.pause_until = 0.0
        self.last_rsi = []
        self.last_diagnostics = []
        self.last_filter_summary = {}
        self.last_first_gate_summary = {}
        self.last_near_misses = []
        self.last_diagnostics_at = ""
        self.diagnostic_events = collections.deque(maxlen=300)
        self.market = {}
        self.fear_greed = {}
        self.fear_greed_at = 0.0
        self.market_overview = {}
        self.market_overview_at = 0.0
        self.logbuf = collections.deque(maxlen=300)
        self.sigbuf = collections.deque(maxlen=120)
        self.newsbuf = collections.deque(maxlen=120)
        self.listingbuf = collections.deque(maxlen=80)   # borsa listing/delisting
        self.upbit_markets = set()                       # bilinen Upbit çiftleri
        self.upbit_ready = False
        self.last_upbit_check = 0.0
        self.last_listing_check = 0.0
        self.last_cleanup = time.time()
        self.started_at = time.time()
        self.health = {}
        self.last_scan_started = 0.0
        self.last_scan_finished = 0.0
        self.last_scan_seconds = 0.0

    # ------- ortak -------
    def log(self, txt):
        line = f"[{datetime.now(TR_TZ).strftime('%H:%M:%S')}] {txt}"
        self.logbuf.append(line); print(line)

    def _load_state(self):
        base = {"open": {}, "seen_news": [], "last_daily": "", "journal": [],
                "ambiguous": [], "candidate_watch": [], "shadow_mtf": [],
                "stats": {"total": 0, "sl": 0, "be": 0,
                          "tp_hits": [0]*5, "net_r": 0.0}}
        for candidate in (STATE_FILE, STATE_FILE + ".bak"):
            if not os.path.exists(candidate): continue
            try:
                with open(candidate, "r", encoding="utf-8") as f:
                    st = json.load(f)
                if not isinstance(st, dict): continue
                for key, value in base.items(): st.setdefault(key, value)
                stats = st.setdefault("stats", dict(base["stats"]))
                for key, value in base["stats"].items(): stats.setdefault(key, value)
                return st
            except Exception: continue
        return base

    def save_state(self):
        try:
            with self.state_lock:
                self.state["seen_news"] = self.state.get("seen_news", [])[-400:]
                self.state["journal"] = self.state.get("journal", [])[-1200:]
                self.state["candidate_watch"] = self.state.get("candidate_watch", [])[-1500:]
                self.state["shadow_mtf"] = self.state.get("shadow_mtf", [])[-600:]
                atomic_json_write(STATE_FILE, self.state)
        except Exception as e:
            self.log(f"Durum kaydedilemedi: {e}")
    def health_event(self, source, ok=True, latency_ms=None, error=""):
        now = time.time()
        with self.state_lock:
            item = self.health.setdefault(source, {
                "checks": 0, "successes": 0, "failures": 0,
                "consecutive_failures": 0, "last_check": 0.0,
                "last_ok": 0.0, "last_error": "", "latency_ms": None})
            item["checks"] += 1; item["last_check"] = now
            if latency_ms is not None:
                old = item.get("latency_ms")
                item["latency_ms"] = round(float(latency_ms) if old is None
                                             else old*0.8 + float(latency_ms)*0.2, 1)
            if ok:
                item["successes"] += 1; item["last_ok"] = now
                item["consecutive_failures"] = 0; item["last_error"] = ""
            else:
                item["failures"] += 1; item["consecutive_failures"] += 1
                item["last_error"] = str(error)[:180]

    def health_snapshot(self):
        now = time.time(); sources = {}
        with self.state_lock:
            raw = {k: dict(v) for k, v in self.health.items()}
        for name, item in raw.items():
            age = None if not item.get("last_ok") else max(0, int(now-item["last_ok"]))
            stale_after = 900 if name in {"evren", "telegram"} else 300
            if item.get("consecutive_failures", 0) >= 3: status = "hata"
            elif age is None: status = "bekliyor"
            elif age > stale_after: status = "gecikmiş"
            else: status = "sağlıklı"
            checks = max(1, int(item.get("checks", 0)))
            item.update({"status": status, "age_sec": age,
                         "success_pct": round(item.get("successes", 0)/checks*100, 1)})
            sources[name] = item
        scan_age = None if not self.last_scan_finished else max(0, int(now-self.last_scan_finished))
        return {"app_version": APP_VERSION, "strategy_version": STRATEGY_VERSION,
                "uptime_sec": int(now-self.started_at), "scan_age_sec": scan_age,
                "last_scan_seconds": round(self.last_scan_seconds, 1),
                "last_scan_started": self.last_scan_started,
                "last_scan_finished": self.last_scan_finished,
                "sources": sources}

    def tg_send(self, html):
        # Yayın anahtarı: sistem kanıtlanana kadar sinyalleri susturabilmek için.
        if not int(self.cfg.get("yayin_acik", 1)):
            self.log("[yayın kapalı] mesaj gönderilmedi (karneye yazılmaya devam)")
            return
        token = str(self.cfg.get("bot_token", "")).strip()
        targets = [t.strip() for t in str(self.cfg.get("chat_id", "")).split(",") if t.strip()]
        if not token or not targets:
            self.health_event("telegram", False, error="Telegram kimliği yapılandırılmamış")
            self.log("Telegram gönderilemedi: bot token veya chat ID eksik")
            return
        for cid in targets:
            started = time.perf_counter()
            try:
                r = self.S.post(
                    f"https://api.telegram.org/bot{token}/sendMessage",
                    json={"chat_id": cid, "text": html, "parse_mode": "HTML",
                          "disable_web_page_preview": True}, timeout=15)
                data = r.json()
                if not data.get("ok"):
                    self.health_event("telegram", False,
                                      (time.perf_counter()-started)*1000,
                                      data.get("description", r.text[:100]))
                    self.log(f"Telegram hata ({cid}): "+r.text[:100])
                else:
                    self.health_event("telegram", True, (time.perf_counter()-started)*1000)
            except Exception as e:
                self.health_event("telegram", False, (time.perf_counter()-started)*1000, e)
                self.log(f"Telegram gönderilemedi ({cid}): {e}")
    def fire_workspace_alerts(self, sym, a):
        """Kullanıcının kurduğu sinyal kurallarını yalnızca yeni işlem açıldığında tetikler.
        Aynı mumda tekrar üretmez; Telegram seçeneği kapalıysa sadece terminal kaydına düşer."""
        changed = False
        with WORKSPACE_LOCK:
            rules = [dict(x) for x in WORKSPACE.get("alerts", [])]
        now = int(time.time())
        for rule in rules:
            if not rule.get("enabled", True): continue
            rsym = str(rule.get("symbol", "")).upper().strip()
            if rsym and rsym != sym: continue
            side = str(rule.get("side", "BOTH")).upper()
            if side in ("LONG", "SHORT") and side != a.get("side"): continue
            if int(a.get("score", 0)) < int(rule.get("min_score", 70)): continue
            if now - int(rule.get("last_fire", 0)) < 60: continue
            rule["last_fire"] = now; changed = True
            msg = (f"🔔 <b>PerpRadar Alarmı</b>\n"
                   f"<b>{sym} · {a.get('side')}</b>\n"
                   f"Skor: <b>{a.get('score')}/100</b> · Rejim: {str(a.get('market_mode','')).upper()}\n"
                   f"Giriş: <code>{fp(a.get('entry'))}</code> · Stop: <code>{fp(a.get('sl'))}</code>")
            if rule.get("telegram"):
                self.tg_send(msg)
            self.log(f"ALARM {sym} {a.get('side')} skor={a.get('score')} · {rule.get('name','kural')}")
        if changed:
            with WORKSPACE_LOCK:
                for saved in WORKSPACE.get("alerts", []):
                    for fired in rules:
                        if saved.get("id") == fired.get("id"):
                            saved["last_fire"] = fired.get("last_fire", saved.get("last_fire", 0))
                save_workspace()

    def register_candidate_watch(self, row, checked_at):
        if not int(self.cfg.get("candidate_tracking", 1)) or row.get("entry") is None:
            return False
        reasons = list(row.get("reasons", []))
        threshold = int(self.cfg.get("score_threshold", 68))
        meaningful = bool(row.get("primary_pass")) or (
            len(reasons) <= 2 and int(row.get("score") or 0) >= max(55, threshold - 10))
        if not meaningful:
            return False
        candidate_id = f"{row.get('sym')}:{row.get('candle_open')}:{row.get('side')}:{STRATEGY_VERSION}"
        watched = self.state.setdefault("candidate_watch", [])
        if any(x.get("id") == candidate_id for x in watched):
            return False
        watched.append({
            "id": candidate_id, "sym": row.get("sym"), "side": row.get("side"),
            "entry": float(row.get("entry")), "score": row.get("score"),
            "mode": row.get("mode"), "status": row.get("status"),
            "first_gate": row.get("first_gate", ""), "reasons": reasons,
            "observed_at": int(time.time()), "observed_text": checked_at,
            "candle_open": row.get("candle_open"), "sl_pct": row.get("sl_pct"),
            "strategy_version": STRATEGY_VERSION, "horizons": {}})
        return True

    def update_candidate_outcomes(self):
        if not int(self.cfg.get("candidate_tracking", 1)):
            return False
        now = int(time.time()); watched = self.state.setdefault("candidate_watch", [])
        due = [x for x in watched for h in (6, 12, 24)
               if str(h) not in x.setdefault("horizons", {})
               and now - int(x.get("observed_at", now)) >= h*3600]
        if not due:
            return False
        try:
            started = time.perf_counter()
            payload = self.S.get(f"{FAPI}/fapi/v1/ticker/price", timeout=15).json()
            self.health_event("aday sonuçları", True, (time.perf_counter()-started)*1000)
            prices = {x.get("symbol"): float(x.get("price", 0)) for x in payload
                      if isinstance(x, dict) and x.get("symbol")}
        except Exception as e:
            self.health_event("aday sonuçları", False, error=e)
            self.log(f"Aday sonuç fiyatları alınamadı: {e}")
            return False
        changed = False
        for item in watched:
            price = prices.get(item.get("sym")); entry = float(item.get("entry") or 0)
            if not price or not entry: continue
            for h in (6, 12, 24):
                key = str(h)
                if key in item["horizons"]: continue
                if now - int(item.get("observed_at", now)) < h*3600: continue
                raw = (price-entry)/entry*100
                directional = raw if item.get("side") == "LONG" else -raw
                item["horizons"][key] = {"price": price,
                                          "move_pct": round(directional, 3),
                                          "measured_at": now}
                changed = True
        if changed: self.save_state()
        return changed

    def candidate_effectiveness(self):
        watched = list(self.state.get("candidate_watch", []))
        result = {}
        for horizon in (6, 12, 24):
            key = str(horizon); groups = {}
            for item in watched:
                outcome = item.get("horizons", {}).get(key)
                if not outcome: continue
                gate = item.get("first_gate") or ("geçti" if item.get("status") == "açıldı" else "diğer")
                groups.setdefault(gate, []).append(float(outcome.get("move_pct", 0)))
            result[key] = [{"gate": gate, "count": len(vals),
                            "avg_move": round(sum(vals)/len(vals), 3),
                            "positive_pct": round(sum(v > 0 for v in vals)/len(vals)*100, 1)}
                           for gate, vals in sorted(groups.items(), key=lambda kv: -len(kv[1]))]
        return result
    def register_shadow_mtf(self, sym, context):
        """4s bağlam adayını 1s kurulum ve 15dk tetikte ölçer; canlı kararı değiştirmez."""
        if not int(self.cfg.get("shadow_mtf", 1)) or not context:
            return None
        shadow_id = f"{sym}:{context.get('candle_open')}:{context.get('side')}:{STRATEGY_VERSION}"
        with self.state_lock:
            if any(x.get("id") == shadow_id for x in self.state.setdefault("shadow_mtf", [])):
                return None
        started = time.perf_counter()
        try:
            one_h = analyze_market(self.cfg, self.get_klines(sym, "1h", 220), None)
            fifteen = analyze_market(self.cfg, self.get_klines(sym, "15m", 220), None)
            side = context.get("side")
            aligned_1h = bool(one_h and one_h.get("side") == side)
            aligned_15m = bool(fifteen and fifteen.get("side") == side)
            fire_1h = bool(aligned_1h and one_h.get("fires"))
            fire_15m = bool(aligned_15m and fifteen.get("fires"))
            if fire_1h and fire_15m: verdict = "hazır"
            elif aligned_1h and aligned_15m: verdict = "izle"
            else: verdict = "uyumsuz"
            def compact(a):
                if not a: return {"side": "—", "score": None, "fires": False,
                                  "blockers": ["Yön oluşmadı"]}
                return {"side": a.get("side", "—"), "score": a.get("score"),
                        "fires": bool(a.get("fires")),
                        "blockers": list(a.get("blockers", []))[:3]}
            record = {"id": shadow_id, "sym": sym, "side": side,
                      "context_score": context.get("score"), "verdict": verdict,
                      "checked_at": datetime.now(TR_TZ).strftime("%d.%m.%Y %H:%M:%S"),
                      "observed_at": int(time.time()), "one_h": compact(one_h),
                      "fifteen_m": compact(fifteen),
                      "strategy_version": STRATEGY_VERSION}
            with self.state_lock:
                self.state.setdefault("shadow_mtf", []).append(record)
            self.save_state()
            self.health_event("gölge MTF", True, (time.perf_counter()-started)*1000)
            return record
        except Exception as e:
            self.health_event("gölge MTF", False, (time.perf_counter()-started)*1000, e)
            self.log(f"{sym}: gölge MTF ölçümü alınamadı: {e}")
            return None

    def shadow_mtf_summary(self):
        rows = list(self.state.get("shadow_mtf", []))
        counts = collections.Counter(x.get("verdict", "bilinmiyor") for x in rows)
        return {"total": len(rows), "counts": dict(counts),
                "recent": list(reversed(rows[-30:]))}
    def scorecard(self):
        s = self.state["stats"]
        if s["total"] == 0: return "📒 Karne: henüz kapanan işlem yok"
        return (f"📒 <b>Karne</b> — {s['total']} kapanan işlem\n"
                f"TP1-5 ulaşan: {'/'.join(str(x) for x in s['tp_hits'])} · "
                f"SL: {s['sl']} · Başabaş: {s['be']}\n"
                f"Net sonuç: <b>{s['net_r']:+.1f}R</b>")

    # ------- veri -------
    def get_universe(self):
        started = time.perf_counter()
        try:
            info = self.S.get(f"{FAPI}/fapi/v1/exchangeInfo", timeout=15).json()
            perps = {s["symbol"] for s in info["symbols"]
                     if s.get("contractType") == "PERPETUAL"
                     and s.get("quoteAsset") == "USDT" and s.get("status") == "TRADING"}
            tick = self.S.get(f"{FAPI}/fapi/v1/ticker/24hr", timeout=15).json()
            rows = [(t["symbol"], float(t.get("quoteVolume", 0))) for t in tick
                    if t["symbol"] in perps
                    and float(t.get("quoteVolume", 0)) >= self.cfg["min_quote_vol"]]
            rows.sort(key=lambda x: -x[1])
            result = [s for s, _ in rows[:self.cfg["max_symbols"]]]
            self.health_event("evren", True, (time.perf_counter()-started)*1000)
            return result
        except Exception as e:
            self.health_event("evren", False, (time.perf_counter()-started)*1000, e)
            raise
    def get_klines(self, sym, interval=None, limit=220):
        started = time.perf_counter()
        try:
            r = self.S.get(f"{FAPI}/fapi/v1/klines",
                           params={"symbol": sym, "interval": interval or self.cfg["timeframe"],
                                   "limit": limit}, timeout=15)
            r.raise_for_status(); data = r.json()
            self.health_event("mum verisi", True, (time.perf_counter()-started)*1000)
            return data
        except Exception as e:
            self.health_event("mum verisi", False, (time.perf_counter()-started)*1000, e)
            raise
    def get_oi(self, sym, interval=None, limit=12):
        """Binance açık pozisyon geçmişi; hata canlı sinyali durdurmaz."""
        started = time.perf_counter()
        try:
            per = interval or self.cfg.get("timeframe", "15m")
            if per not in ("5m", "15m", "30m", "1h", "2h", "4h", "6h", "12h", "1d"):
                per = "15m"
            r = self.S.get(f"{FAPI}/futures/data/openInterestHist",
                           params={"symbol": sym, "period": per, "limit": limit}, timeout=10)
            d = r.json()
            if not isinstance(d, list) or len(d) < 3:
                self.health_event("açık pozisyon", False,
                                  (time.perf_counter()-started)*1000, "Yetersiz OI verisi")
                return None, None
            first = float(d[0]["sumOpenInterest"]); last = float(d[-1]["sumOpenInterest"])
            self.health_event("açık pozisyon", True, (time.perf_counter()-started)*1000)
            if first <= 0: return None, last
            return round((last-first)/first*100, 2), last
        except Exception as e:
            self.health_event("açık pozisyon", False, (time.perf_counter()-started)*1000, e)
            return None, None
    @staticmethod
    def oi_read(side, price_chg, oi_chg):
        """Fiyat yonu ile OI yonunu birlestirip ne anlama geldigini soyler."""
        if oi_chg is None or price_chg is None:
            return "bilinmiyor", "neutral", "Açık pozisyon verisi alınamadı."
        up = price_chg > 0
        oi_up = oi_chg > 0.5
        oi_dn = oi_chg < -0.5
        if up and oi_up:
            return ("yeni para giriyor", "long",
                    "Fiyat yukarı, açık pozisyon artıyor — yükselişe taze para geliyor, "
                    "trend teyitli.")
        if up and oi_dn:
            return ("short kapanıyor", "short",
                    "Fiyat yukarı ama açık pozisyon azalıyor — yükseliş yeni alımla değil, "
                    "short kapanışıyla oluyor. Yakıt bitince durur.")
        if (not up) and oi_up:
            return ("yeni short açılıyor", "short",
                    "Fiyat aşağı, açık pozisyon artıyor — düşüşe yeni satıcı giriyor, "
                    "hareket teyitli.")
        if (not up) and oi_dn:
            return ("long tasfiyesi bitiyor", "long",
                    "Fiyat aşağı, açık pozisyon azalıyor — düşüş yeni satışla değil, "
                    "long kapanışıyla oluyor. Tükenme işareti olabilir.")
        return ("yatay", "neutral", "Açık pozisyon belirgin değişmiyor — yönsüz.")

    def get_funding(self, sym):
        started = time.perf_counter()
        try:
            p = self.S.get(f"{FAPI}/fapi/v1/premiumIndex",
                           params={"symbol": sym}, timeout=10).json()
            v = p.get("lastFundingRate")
            self.health_event("funding", True, (time.perf_counter()-started)*1000)
            return float(v) if v is not None else None
        except Exception as e:
            self.health_event("funding", False, (time.perf_counter()-started)*1000, e)
            return None
    def refresh_live_entry(self, sym, a):
        """Sinyal planını gönderim anındaki gerçek Binance fiyatına sabitler."""
        started = time.perf_counter()
        try:
            payload = self.S.get(f"{FAPI}/fapi/v1/ticker/price",
                                 params={"symbol": sym}, timeout=8).json()
            live = float(payload.get("price", 0) or 0)
            if live <= 0:
                raise ValueError("canlı fiyat boş")
            self.health_event("canlı giriş", True, (time.perf_counter()-started)*1000)
        except Exception as e:
            self.health_event("canlı giriş", False, (time.perf_counter()-started)*1000, e)
            return False, "Canlı giriş fiyatı doğrulanamadı"

        setup = float(a["entry"])
        direction = 1 if a["side"] == "LONG" else -1
        directional_drift = (live-setup)/setup*100*direction
        chase_cap = float(self.cfg.get("max_entry_chase_pct", 0.75))
        pullback_cap = float(self.cfg.get("max_entry_pullback_pct", 2.0))
        if directional_drift > chase_cap:
            return False, f"Fiyat girişten %{directional_drift:.2f} kaçtı; kovalamaca sınırı %{chase_cap:.2f}"
        if directional_drift < -pullback_cap:
            return False, f"Fiyat girişe karşı %{abs(directional_drift):.2f} sarktı; kurulum sınırı %{pullback_cap:.2f}"

        risk_dist = live*float(a["sl_pct"])/100
        a["setup_entry"] = setup
        a["entry_drift_pct"] = directional_drift
        a["entry"] = live
        a["price"] = live
        a["sl"] = live-risk_dist if a["side"] == "LONG" else live+risk_dist
        a["tps"] = [(live+m*risk_dist) if a["side"] == "LONG" else (live-m*risk_dist)
                    for m in self.cfg["tp_r_mults"]]
        return True, None
    def btc_state(self):
        try:
            kl = self.get_klines("BTCUSDT", limit=120)
            closes = [float(k[4]) for k in kl]
            i = len(closes)-2
            o, c = float(kl[i][1]), float(kl[i][4])
            chg = abs(c-o)/o*100
            e50 = ema(closes, 50)
            d = 0
            if e50[i] is not None: d = 1 if c > e50[i] else -1
            return chg >= self.cfg["btc_pause_pct"], chg, d
        except Exception:
            return False, 0.0, 0

    def btc_htf_dir(self):
        """1 saatlik BTC yönü: EMA20-50 dizilimi + fiyat konumu (daha katı)."""
        try:
            kl = self.get_klines("BTCUSDT", interval="1h", limit=120)
            closes = [float(k[4]) for k in kl]
            i = len(closes)-2
            e20, e50 = ema(closes, 20), ema(closes, 50)
            if e20[i] is None or e50[i] is None: return 0
            price = closes[i]
            # katı long: fiyat > EMA20 > EMA50; katı short: tersine
            if price > e20[i] > e50[i]: return 1
            if price < e20[i] < e50[i]: return -1
            return 0   # karışık - yön izni yok
        except Exception:
            return 0

    # ------- mesajlar -------
    def signal_message(self, sym, a):
        cfg = self.cfg
        emoji = "🟢" if a["side"] == "LONG" else "🔴"
        tp_lines = "\n".join(
            f"      {i+1}. hedef  <code>{fp(t)}</code>  "
            f"<i>(%{self._pct_move(a['entry'], t, a['side']):.2f} · {m}R)</i>"
            for i, (t, m) in enumerate(zip(a["tps"], cfg["tp_r_mults"])))
        pros = "\n".join(f"  ✓ {t}" for t, _ in a["pros"][:4])
        cons = "\n".join(f"  ✗ {t}" for t, _ in a["cons"][:2]) or "  ✗ (yok)"
        fund = f"%{a['funding']*100:.3f}" if a["funding"] is not None else "—"
        tp_bits = []
        for i, (target, mult) in enumerate(zip(a["tps"][:3], cfg["tp_r_mults"][:3]), 1):
            try: rtxt = f"{float(mult):g}R"
            except Exception: rtxt = f"{mult}R"
            tp_bits.append(f"TP{i} <code>{fp(target)}</code> ({rtxt})")
        extra = f" · +{len(a['tps'])-3} hedef" if len(a["tps"]) > 3 else ""
        oi = (f" · OI %{a['oi_chg']:+.2f} ({a['oi_label']})"
              if a.get("oi_chg") is not None else "")
        why = " · ".join(t for t, _ in a.get("pros", [])[:2]) or "Teyitli teknik kurulum"
        return (f"{emoji} <b>{a['side']} · {sym}</b> <code>{cfg['timeframe']}</code> · <b>{a['score']}/100</b>\n"
                f"Canlı giriş <code>{fp(a['entry'])}</code>  |  Stop <code>{fp(a['sl'])}</code> (%{a['sl_pct']:.2f})\n"
                f"{'  ·  '.join(tp_bits)}{extra}\n"
                f"RSI {a['rsi']:.1f} · Hacim x{a['vol_ratio']:.2f} · Fund {fund}{oi}\n"
                f"✓ {esc(why)}\n<i>Araştırma amaçlıdır · yatırım tavsiyesi değildir.</i>")
        return (f"{emoji} <b>{a['side']} — {sym}</b>  <code>{cfg['timeframe']}</code>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"📊 Skor: <b>{a['score']}/100</b> · RSI {a['rsi']:.1f} · "
                f"Hacim x{a['vol_ratio']:.2f} · Fund {fund}\n"
                f"🧭 Rejim: <b>{str(a.get('market_mode', 'transition')).upper()}</b>"
                + (f" · ADX {a['adx']:.1f}" if a.get('adx') is not None else "") + "\n"
                + (f"🔓 Açık pozisyon: %{a['oi_chg']:+.2f} — <b>{a['oi_label']}</b>\n"
                   if a.get("oi_chg") is not None else "")
                + "\n"
                f"🎯 Giriş: <code>{fp(a['entry'])}</code>\n"
                f"🛑 Stop: <code>{fp(a['sl'])}</code>  "
                f"<i>(girişten %{a['sl_pct']:.2f} uzakta · −1R)</i>\n"
                f"🎯 Hedefler:\n{tp_lines}\n\n"
                f"📐 <b>Plan:</b> her hedefte pozisyonun "
                f"<b>1/{len(a['tps'])}</b>'i kapatılır. 1. hedef gelince stop girişe "
                f"çekilir — o andan sonra işlem zarar yazamaz.\n"
                f"      Stop yenilirse: planlanan riskin tamamı kaybedilir (−1R).\n"
                f"      <i>R = giriş ile stop arası mesafe; 2R = riskin 2 katı.</i>\n\n"
                f"⚠️ <b>Bu sistem henüz kanıtlanmadı.</b> 7 aylık geriye dönük testte "
                f"(508 işlem) sonuç istatistiksel olarak sıfırdan ayırt edilemedi. "
                f"Paylaşımlar araştırma amaçlıdır.\n\n"
                f"<b>Lehte:</b>\n{pros}\n<b>Aleyhte:</b>\n{cons}\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"<i>⚠️ Yatırım tavsiyesi değildir. Sinyal = olasılık, garanti değil.</i>")

    # ------- takip -------
    def open_trade(self, sym, a):
        self.state["open"][sym] = {"side": a["side"], "entry": a["entry"],
                                   "sl": a["sl"], "tps": a["tps"],
                                   "tp_hit": [False]*len(a["tps"]), "be": False,
                                   "score": a.get("score"),
                                   "setup_entry": a.get("setup_entry"),
                                   "entry_drift_pct": a.get("entry_drift_pct"),
                                   "oi_chg": a.get("oi_chg"),
                                   "oi_label": a.get("oi_label", ""),
                                   "oi_bias": a.get("oi_bias", ""),
                                   "tf": self.cfg.get("timeframe", ""),
                                   "btc15": self.btc_dir, "btc1h": self.btc_htf,
                                   # Sadece yeni kapanmış 1dk mumları işlenir. Bu
                                   # işaretçi geçmiş mumların tekrar oynatılmasını önler.
                                   "last_track_candle": int(time.time() // 60) * 60_000,
                                   "opened": int(time.time()),
                                   "strategy_version": STRATEGY_VERSION}
        self.save_state()
        self.sigbuf.appendleft({"time": datetime.now(TR_TZ).strftime("%d.%m %H:%M"),
                                "sym": sym, "side": a["side"], "score": a["score"],
                                "entry": fp(a["entry"]), "sl": fp(a["sl"]),
                                "status": "AÇIK"})

    def _sig_status(self, sym, status):
        for s in self.sigbuf:
            if s["sym"] == sym and s["status"] not in ("STOP", "TP5 🏁") \
               and "BAŞABAŞ" not in s["status"]:
                s["status"] = status; break

    @staticmethod
    def _pct_move(entry, price, side):
        """Giristen bu fiyata kadar yuzde kac hareket — yon dahil."""
        try:
            e = float(entry); p = float(price)
            d = (p-e)/e*100 if side == "LONG" else (e-p)/e*100
            return d
        except Exception:
            return 0.0

    @staticmethod
    def _kat(r):
        """R'yi 'riskin X kati' diye Turkcelestirir."""
        try:
            v = float(r)
            if abs(v) < 0.05: return "başabaş (0R)"
            return (f"riskin {abs(v):.1f} katı "
                    + ("kazanç" if v > 0 else "kayıp")
                    + f" (<b>{v:+.1f}R</b>)")
        except Exception:
            return ""

    def _realized_r(self, tr, exit_r_for_rest):
        """Kismi cikis modeline gore gercek R.
        Her TP'de pozisyonun 1/n'i kapanir; kalan kisim exit_r_for_rest ile cikar."""
        mults = self.cfg["tp_r_mults"]
        n = len(mults)
        hit = [j for j, x in enumerate(tr.get("tp_hit", [])) if x]
        taken = sum(mults[j] for j in hit) / n
        rest = (n - len(hit)) / n
        return round(taken + rest*exit_r_for_rest, 2)

    def _journal(self, sym, result_r, tp_idx, status_txt):
        """Kapanan islemi karneye kaydeder — sonradan analiz edilebilsin diye."""
        try:
            tr = self.state["open"].get(sym)
            if not tr: return
            opened = tr.get("opened", 0)
            mins = int((time.time() - opened) / 60) if opened else 0
            row = {
                "acilis": (datetime.fromtimestamp(opened, TR_TZ).strftime("%Y-%m-%d %H:%M")
                           if opened else ""),
                "kapanis": datetime.now(TR_TZ).strftime("%Y-%m-%d %H:%M"),
                "sure_dk": mins,
                "coin": sym, "yon": tr.get("side", ""),
                "kaynak": ("MANUEL" if tr.get("manual") else "SİSTEM"),
                "giris": tr.get("entry"), "stop": tr.get("sl"),
                "skor": tr.get("score"), "tf": tr.get("tf", ""),
                "strategy_version": tr.get("strategy_version", "legacy"),
                "tp1_dk": tr.get("tp1_dk"),
                "oi": tr.get("oi_chg"), "oi_durum": tr.get("oi_label", ""),
                "oi_uyum": ("uyumlu" if (tr.get("oi_bias") and tr.get("oi_bias") ==
                            ("long" if tr.get("side") == "LONG" else "short"))
                            else ("ters" if tr.get("oi_bias") in ("long", "short")
                                  else "")),
                "btc15": tr.get("btc15", ""), "btc1h": tr.get("btc1h", ""),
                "sonuc": status_txt,
                "tp_sayisi": tp_idx + 1 if tp_idx >= 0 else 0,
                "r": round(float(result_r), 2),
            }
            j = self.state.setdefault("journal", [])
            j.append(row)
            if len(j) > 800: del j[:len(j)-800]
        except Exception as e:
            self.log(f"karne yazilamadi: {e}")

    def close_trade(self, sym, result_r, reason_html, tp_idx, status_txt):
        self._journal(sym, result_r, tp_idx, status_txt)
        # kayip serisi takibi — ust uste stoplarda motoru dinlendir
        try:
            if float(result_r) < 0:
                self.loss_streak += 1
                lim = int(self.cfg.get("loss_streak_pause", 3))
                if lim > 0 and self.loss_streak >= lim:
                    saat = float(self.cfg.get("loss_pause_hours", 6))
                    self.loss_pause_until = time.time() + saat*3600
                    self.loss_streak = 0
                    self.log(f"KAYIP SERİSİ FRENİ — {lim} ardışık stop, "
                             f"{saat:.0f} saat yeni sinyal alınmayacak.")
                    self.tg_send(f"⏸️ <b>Sistem molada</b>\n{lim} ardışık stop sonrası "
                                 f"{saat:.0f} saat yeni işlem alınmayacak. "
                                 f"Açık işlemlerin takibi sürüyor.")
            else:
                self.loss_streak = 0
        except Exception:
            pass
        st = self.state["stats"]
        st["total"] += 1
        st["net_r"] = round(st["net_r"]+result_r, 2)
        if tp_idx >= 0:
            for j in range(tp_idx+1): st["tp_hits"][j] += 1
        if reason_html.startswith("❌"):
            st["sl"] += 1
            now = time.time()
            self.recent_sls = [t for t in self.recent_sls if now-t < 3600]
            self.recent_sls.append(now)
            if len(self.recent_sls) >= 3 and now > self.pause_until:
                self.pause_until = now+45*60
                self.tg_send("⛔ <b>Devre kesici devrede:</b> son 1 saatte 3 stop. "
                             "Yeni sinyaller 45 dk duraklatıldı — açık işlemlerin "
                             "takibi sürüyor.")
                self.log("DEVRE KESİCİ: 45 dk yeni sinyal yok")
        if reason_html.startswith("⚪"): st["be"] += 1
        del self.state["open"][sym]
        self.save_state()
        self.tg_send(f"{reason_html}\n\n{self.scorecard()}")
        self._sig_status(sym, status_txt)

    def mark_ambiguous_trade(self, sym, candle, hit_count):
        """Aynı 1dk mumda hem stop hem hedef varsa sonucu karneye yazma.

        OHLC verisi mum içindeki sırayı söylemez. Eski davranış önce stopu
        kontrol ettiği için TP'ye gitmiş bir işlemi yanlışlıkla -1R yazabiliyordu.
        Bu işlem performans istatistiğinden çıkarılır ve açıkça işaretlenir.
        """
        tr = self.state["open"].get(sym)
        if not tr:
            return
        row = {"time": datetime.now(TR_TZ).strftime("%Y-%m-%d %H:%M"),
               "sym": sym, "side": tr.get("side"), "entry": tr.get("entry"),
               "sl": tr.get("sl"), "high": float(candle[2]), "low": float(candle[3]),
               "targets": hit_count, "note": "1dk mumda stop ve hedef birlikte görüldü"}
        ambiguous = self.state.setdefault("ambiguous", [])
        ambiguous.append(row)
        if len(ambiguous) > 200:
            del ambiguous[:-200]
        del self.state["open"][sym]
        self.save_state()
        self._sig_status(sym, "MUM-İÇİ BELİRSİZ")
        self.log(f"{sym}: mum-içi belirsizlik — karneye yazılmadı")
        self.tg_send(
            f"❔ <b>{sym} {tr['side']}</b> — aynı 1dk mumda hem stop hem hedef görüldü.\n"
            f"OHLC sıralamayı söylemediği için sonuç <b>karneye eklenmedi</b>; "
            "yanlış TP/SL istatistiği üretmemek adına takip kapatıldı.")

    def force_close(self, sym):
        """Kullanıcı elle bir işlemi kapatır — sonucu karneye 'manuel' olarak yazılır,
        canlı takip durur. R hesaplanmaz (nötr), sadece listeden düşülür."""
        if sym not in self.state["open"]: return False
        tr = self.state["open"][sym]
        # eğer TP alınmışsa o kadarını kar say, yoksa 0R (nötr manuel kapama)
        r = 0.0; note = "manuel kapatıldı"
        hit = [j for j, h in enumerate(tr["tp_hit"]) if h]
        if hit:
            idx = max(hit); r = self._realized_r(tr, 0.0)
            note = f"manuel kapatıldı (TP{idx+1}'e kadar alınmıştı, {r:+.2f}R)"
        st = self.state["stats"]; st["total"] += 1; st["net_r"] = round(st["net_r"]+r, 2)
        del self.state["open"][sym]; self.save_state()
        self._sig_status(sym, "KAPANDI")
        self.log(f"Manuel kapatma: {sym} ({note})")
        self.tg_send(f"✖️ <b>{sym} {tr['side']}</b> — {note}\n\n{self.scorecard()}")
        return True

    def cleanup_stale(self, max_age_hours=4):
        """Otomatik bayat-işlem temizliği. SADECE şu koşulu sağlayanı kapatır:
        işlem 'max_age_hours'tan uzun süredir açık VE fiyat çoktan stop ya da son TP'yi
        geçmiş (yani zaten sonuçlanmış ama takip kaçırmış). Canlı, gidişatı süren işlemi
        ASLA kesmez — mevcut fiyat hâlâ giriş ile hedef arasındaysa dokunmaz."""
        now = time.time()
        removed = []
        for sym in list(self.state["open"].keys()):
            tr = self.state["open"][sym]
            age_h = (now - tr.get("opened", now)) / 3600
            if age_h < max_age_hours:
                continue  # daha taze, dokunma
            # şu anki fiyatı çek
            try:
                t = self.S.get(f"{FAPI}/fapi/v1/ticker/price",
                               params={"symbol": sym}, timeout=8).json()
                price = float(t.get("price", 0))
            except Exception:
                continue
            if not price:
                continue
            long = tr["side"] == "LONG"
            stop = tr["entry"] if tr.get("be") else tr["sl"]
            last_tp = tr["tps"][-1]
            # işlem ZATEN sonuçlanmış mı? (fiyat stop'u ya da son TP'yi geçmiş)
            resolved = False
            reason = ""
            if long:
                if price <= stop: resolved, reason = True, "stop çoktan geçilmiş"
                elif price >= last_tp: resolved, reason = True, "son TP çoktan geçilmiş"
            else:
                if price >= stop: resolved, reason = True, "stop çoktan geçilmiş"
                elif price <= last_tp: resolved, reason = True, "son TP çoktan geçilmiş"
            # bayat AMA hâlâ giriş-hedef arasında canlı ise → sadece çok yaşlıysa (24s+) düşür
            if not resolved and age_h < 24:
                continue  # canlı işlem, kesme
            r = 0.0
            hit = [j for j, h in enumerate(tr["tp_hit"]) if h]
            if hit:
                r = self._realized_r(tr, 0.0)
            elif resolved and "stop" in reason:
                r = -1.0  # stop geçilmişse zarar say
            st = self.state["stats"]; st["total"] += 1
            st["net_r"] = round(st["net_r"]+r, 2)
            if r < 0: st["sl"] += 1
            del self.state["open"][sym]
            removed.append((sym, tr["side"], reason or f"{age_h:.0f}s açıkta kaldı", r))
            self._sig_status(sym, "OTO-KAPANDI")
        if removed:
            self.save_state()
            lines = "\n".join(f"• {s} {sd} — {rs} ({r:+.1f}R)"
                              for s, sd, rs, r in removed)
            self.log(f"Bayat temizlik: {len(removed)} işlem kapatıldı")
            self.tg_send(f"🧹 <b>Otomatik temizlik</b> — takipte kalmış "
                         f"{len(removed)} işlem kapatıldı:\n{lines}\n\n{self.scorecard()}")
        return len(removed)

    def track_trades(self):
        mults = self.cfg["tp_r_mults"]
        for sym in list(self.state["open"].keys()):
            if self.stop_flag.is_set(): return
            tr = self.state["open"][sym]
            try:
                kl = self.get_klines(sym, interval="1m", limit=120)
            except Exception as e:
                self.log(f"takip {sym}: {e}"); continue
            # Son açık mumun high/low değeri sürekli değişir; yalnızca kapanmış
            # mumlar gerçek TP/SL değerlendirmesine girer.
            closed_kl = kl[:-1]
            long = tr["side"] == "LONG"
            if kl:
                try: tr["last"] = float(kl[-1][4])
                except Exception: pass
            last_seen = tr.get("last_track_candle")
            if last_seen is None:
                # Eski state dosyaları için ölçümü bu andan itibaren başlat.
                # Geçmişi yeniden oynatmak, mum içi sırayı bilmediğimiz için
                # yanlış karne sonucundan daha risklidir.
                if closed_kl:
                    tr["last_track_candle"] = int(closed_kl[-1][0])
                    self.save_state()
                self.log(f"{sym}: eski takip kaydı yeni mum işaretçisine geçirildi")
                continue
            closed_kl = [k for k in closed_kl if int(k[0]) > int(last_seen)]
            # --- canli acik pozisyon (OI) tazeleme: sembol basina 15 dk'da bir ---
            try:
                if time.time() - float(tr.get("oi_ts", 0)) > 900:
                    ch, _v = self.get_oi(sym)
                    tr["oi_ts"] = time.time()
                    if ch is not None:
                        e0 = float(tr["entry"]); cur = float(tr.get("last") or e0)
                        pc = ((cur-e0)/e0*100) if tr["side"] == "LONG" else ((e0-cur)/e0*100)
                        lbl, bias, _n = self.oi_read(tr["side"], pc, ch)
                        tr["oi_live"] = ch; tr["oi_live_label"] = lbl
                        tr["oi_live_bias"] = bias
                        changed = True
            except Exception:
                pass
            # --- ZAMAN STOPU ---
            # Kurulum belli bir surede calismadiysa tez curumus demektir; parayi
            # olu islemde tutmak yerine oldugu yerden cikar.
            time_stop_due = None
            try:
                yas_sa = (time.time()-tr.get("opened", time.time()))/3600
                ts = float(self.cfg.get("time_stop_hours", 4))
                mh = float(self.cfg.get("max_hold_hours", 12))
                cur = float(tr.get("last") or tr["entry"])
                e0 = float(tr["entry"]); s0 = float(tr["sl"])
                risk = abs(e0-s0)
                gerceklesen = 0.0
                if risk > 0:
                    fark = (cur-e0) if tr["side"] == "LONG" else (e0-cur)
                    gerceklesen = round(fark/risk, 2)
                sebep = None
                if ts > 0 and yas_sa >= ts and not tr["be"]:
                    sebep = (f"⏱ <b>{sym} {tr['side']}</b> — zaman stopu: "
                             f"{ts:.0f} saatte ilk hedef gelmedi, kurulum çalışmadı. "
                             f"Pozisyon kapatıldı.")
                elif mh > 0 and yas_sa >= mh:
                    sebep = (f"⏱ <b>{sym} {tr['side']}</b> — {mh:.0f} saatlik üst "
                             f"süre doldu, pozisyon kapatıldı.")
                if sebep:
                    # Önce geçmiş 1dk mumlarında TP/SL olup olmadığını işle.
                    # Eski sırada zaman stopu, yeni vurulmuş bir TP'yi atlayabiliyordu.
                    time_stop_due = (yas_sa, sebep)
            except Exception as e:
                self.log(f"zaman stopu {sym}: {e}")
            for k in closed_kl:
                tr["last_track_candle"] = int(k[0])
                hi, lo = float(k[2]), float(k[3])
                stop = tr["entry"] if tr["be"] else tr["sl"]
                stop_hit = (lo <= stop) if long else (hi >= stop)
                target_hits = [j for j, tp in enumerate(tr["tps"])
                               if not tr["tp_hit"][j] and
                               ((hi >= tp) if long else (lo <= tp))]
                if stop_hit and target_hits:
                    self.mark_ambiguous_trade(sym, k, len(target_hits))
                    break
                if stop_hit:
                    if tr["be"]:
                        idx = max(j for j, hh in enumerate(tr["tp_hit"]) if hh)
                        r = self._realized_r(tr, 0.0)
                        self.close_trade(sym, r,
                            f"⚪ <b>{sym} {tr['side']}</b> — fiyat girişe döndü, "
                            f"başabaş kapandı (TP{idx+1} alınmıştı, ≈{r:+.1f}R)",
                            idx, f"BAŞABAŞ (TP{idx+1})")
                    else:
                        self.close_trade(sym, -1.0,
                            f"❌ <b>{sym} {tr['side']}</b> — STOP yendi (−1R)",
                            -1, "STOP")
                    break
                changed = False
                for j, tp in enumerate(tr["tps"]):
                    if tr["tp_hit"][j]: continue
                    if (hi >= tp) if long else (lo <= tp):
                        tr["tp_hit"][j] = True; changed = True
                        if j == 0 and not tr["be"]:
                            tr["be"] = True
                            try:
                                tr["tp1_dk"] = int((time.time()-tr.get("opened",
                                                    time.time()))/60)
                            except Exception: pass
                            pc = self._pct_move(tr["entry"], tp, tr["side"])
                            self.tg_send(
                                f"✅ <b>{sym} {tr['side']}</b> — 1. hedef vuruldu 🎯\n"
                                f"Girişten <b>%{pc:.2f}</b> hareket · {self._kat(mults[0])}\n"
                                f"🛡 Stop <b>girişe çekildi</b> — bu işlem artık zarar yazamaz.")
                            self._sig_status(sym, "TP1 ✓ (BE)")
                        elif j < len(tr["tps"])-1:
                            pc = self._pct_move(tr["entry"], tp, tr["side"])
                            self.tg_send(
                                f"✅ <b>{sym} {tr['side']}</b> — {j+1}. hedef vuruldu 🎯\n"
                                f"Girişten <b>%{pc:.2f}</b> hareket · {self._kat(mults[j])}")
                            self._sig_status(sym, f"TP{j+1} ✓")
                if changed: self.save_state()
                if tr["tp_hit"][-1]:
                    self.close_trade(sym, self._realized_r(tr, mults[-1]),
                        f"🏁 <b>{sym} {tr['side']}</b> — TÜM HEDEFLER TAMAM! 🔥\n"
                        f"Girişten <b>%{self._pct_move(tr['entry'], tr['tps'][-1], tr['side']):.2f}</b> "
                        f"hareket · son hedef {self._kat(mults[-1])}",
                        len(mults)-1, "TP5 🏁")
                    break
            if time_stop_due and sym in self.state["open"]:
                yas_sa, sebep = time_stop_due
                tr = self.state["open"][sym]
                cur = float(tr.get("last") or tr["entry"])
                risk = abs(float(tr["entry"]) - float(tr["sl"]))
                raw_r = 0.0 if risk <= 0 else (
                    ((cur-float(tr["entry"])) if tr["side"] == "LONG"
                     else (float(tr["entry"])-cur)) / risk)
                result_r = self._realized_r(tr, raw_r) if tr.get("be") else round(raw_r, 2)
                self.close_trade(sym, result_r, sebep,
                                 max([j for j, x in enumerate(tr["tp_hit"]) if x], default=-1),
                                 f"ZAMAN STOPU ({yas_sa:.0f}sa)")
            elif closed_kl and sym in self.state["open"]:
                # Mum işaretçisi TP vurmasa dahi kalıcı olmalı; aksi hâlde
                # uygulama yeniden açıldığında eski mumlar tekrar işlenir.
                self.save_state()
            time.sleep(0.1)

    # ------- haber -------
    def _rss(self, name, url):
        out = []
        try:
            r = self.S.get(url, timeout=15); r.raise_for_status()
            root = ET.fromstring(r.content)
            for item in root.iter("item"):
                t = item.findtext("title") or ""; lk = item.findtext("link") or ""
                if t and lk: out.append((name, t.strip(), lk.strip()))
        except Exception as e:
            self.log(f"RSS {name}: {e}")
        return out[:10]

    def _binance_ann(self):
        out = []
        try:
            url = ("https://www.binance.com/bapi/composite/v1/public/cms/article/"
                   "list/query?type=1&pageNo=1&pageSize=10&catalogId=48")
            r = self.S.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; "
                           "Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
                           "clienttype": "web", "lang": "en"}, timeout=15)
            if not r.text.strip().startswith("{"):
                return out  # bot koruması / HTML döndü, sessizce geç
            data = r.json()
            arts = (data.get("data", {}).get("catalogs", [{}])[0].get("articles", [])
                    or data.get("data", {}).get("articles", []))
            for a in arts:
                t = a.get("title", ""); code = a.get("code", "")
                if t and code:
                    out.append(("Binance Duyuru", t.strip(),
                                f"https://www.binance.com/en/support/announcement/{code}"))
        except Exception:
            pass  # sessizce geç
        return out

    # ---------- UPBIT YENİ LİSTİNG YAKALAYICI ----------
    def check_upbit(self, first_run=False):
        """Upbit market listesini tarar; yeni eklenen çifti anında yakalar."""
        try:
            r = self.S.get("https://api.upbit.com/v1/market/all",
                           params={"isDetails": "false"}, timeout=15)
            data = r.json()
            if not isinstance(data, list): return
            current = set()
            meta = {}
            for m in data:
                mk = m.get("market", "")
                current.add(mk)
                meta[mk] = m.get("english_name", "") or m.get("korean_name", "")
            if first_run or not self.upbit_ready:
                self.upbit_markets = current
                self.upbit_ready = True
                self.log(f"Upbit takibi başladı ({len(current)} çift izleniyor)")
                return
            new_ones = current - self.upbit_markets
            for mk in new_ones:
                base = mk.split("-")[-1] if "-" in mk else mk
                quote = mk.split("-")[0] if "-" in mk else ""
                name = meta.get(mk, base)
                self.log(f"🚨 UPBIT YENİ LİSTİNG: {mk} ({name})")
                row = {"time": datetime.now(TR_TZ).strftime("%H:%M"),
                       "exchange": "Upbit", "action": "LISTING",
                       "symbol": base, "pair": mk, "name": name}
                self.listingbuf.appendleft(row)
                # Binance'te de var mı? varsa vurgula
                binance_hint = ""
                if f"{base}USDT" in set(self.universe):
                    binance_hint = (f"\n💡 <b>{base}USDT Binance Futures'ta da var</b> — "
                                    f"panelden analiz edebilirsin.")
                self.tg_send(f"🚨 <b>UPBIT YENİ LİSTİNG</b>\n"
                             f"<b>{name}</b> ({base}) · çift: <code>{mk}</code>\n"
                             f"Kore borsası listeleme = sık görülen pump katalizörü."
                             f"{binance_hint}\n"
                             f"<i>⚠️ Yatırım tavsiyesi değildir. Listing pump'ları "
                             f"çok hızlı ve yüksek risklidir.</i>")
            self.upbit_markets = current
        except Exception as e:
            self.log(f"Upbit takip: {e}")

    # ---------- BORSA LİSTİNG / DELİSTİNG DUYURU İZLEME ----------
    def check_listings(self, first_run=False):
        """Binance + diğer borsaların listeleme/delisting duyurularını yakalar."""
        found = []
        # Binance listing (catalog 48) + delisting (catalog 161)
        bhead = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                "AppleWebKit/537.36 (KHTML, like Gecko) "
                                "Chrome/120.0 Safari/537.36",
                 "Accept": "application/json", "clienttype": "web",
                 "lang": "en"}
        for catalog, action in [(48, "LISTING"), (161, "DELISTING")]:
            try:
                url = ("https://www.binance.com/bapi/composite/v1/public/cms/article/"
                       f"list/query?type=1&pageNo=1&pageSize=8&catalogId={catalog}")
                r = self.S.get(url, headers=bhead, timeout=15)
                if not r.text.strip().startswith("{"):
                    continue  # HTML/boş döndüyse sessizce geç (bot koruması)
                data = r.json()
                arts = (data.get("data", {}).get("catalogs", [{}])[0].get("articles", [])
                        or data.get("data", {}).get("articles", []))
                for a in arts:
                    t = a.get("title", ""); code = a.get("code", "")
                    if t and code:
                        found.append(("Binance", action, t.strip(),
                                      f"https://www.binance.com/en/support/announcement/{code}"))
            except Exception:
                pass  # sessizce geç — log'u kirletme
        # OKX duyuruları (listing/delisting başlıklarını süz)
        try:
            r = self.S.get("https://www.okx.com/api/v5/support/announcements",
                           params={"annType": "announcements-new-listings"},
                           timeout=12).json()
            for it in (r.get("data", [{}])[0].get("details", []) or [])[:6]:
                t = it.get("title", ""); u = it.get("url", "")
                if t: found.append(("OKX", "LISTING", t.strip(), u))
        except Exception: pass

        # anahtar = başlık; ilk turda sessiz doldur
        seen_titles = {r.get("_key") for r in self.listingbuf}
        for exch, action, title, link in found:
            key = f"{exch}:{title[:60]}"
            if key in seen_titles: continue
            seen_titles.add(key)
            # coin sembolü çek (başlıktan kaba tahmin)
            import re as _re
            syms = _re.findall(r'\b([A-Z]{2,10})\b', title)
            sym = next((x for x in syms if x not in
                        ("WILL", "LIST", "USDT", "BINANCE", "OKX", "THE", "AND",
                         "FOR", "NEW", "TRADING", "SPOT", "PERPETUAL", "FUTURES",
                         "USD", "DELIST", "REMOVE")), "")
            row = {"time": datetime.now(TR_TZ).strftime("%d.%m %H:%M"),
                   "exchange": exch, "action": action, "symbol": sym,
                   "title": title, "link": link, "_key": key}
            if first_run:
                self.listingbuf.append(row)
                continue
            self.listingbuf.appendleft(row)
            icon = "🟢" if action == "LISTING" else "🔴"
            self.tg_send(f"{icon} <b>{exch} {action}</b>"
                         f"{(' · '+sym) if sym else ''}\n{esc(title)}\n{link}\n"
                         f"<i>⚠️ Yatırım tavsiyesi değildir.</i>")
            self.log(f"{exch} {action}: {title[:50]}")
        if first_run:
            self.log(f"Listing/delisting takibi başladı ({len(self.listingbuf)} duyuru)")

    def check_news(self, first_run=False):
        items = []
        for name, url in RSS_FEEDS: items += self._rss(name, url)
        items += self._binance_ann()
        fresh = [(n, t, lk) for (n, t, lk) in items
                 if lk not in self.state["seen_news"]]
        if first_run:
            for _, _, lk in fresh: self.state["seen_news"].append(lk)
            self.save_state()
            for name, title, link in items[:30]:
                self.newsbuf.append(self._news_row(name, title, link))
            self.log(f"Haber takibi başladı ({len(items)} başlık yüklendi)")
            return
        posted = 0
        for name, title, link in fresh:
            self.newsbuf.appendleft(self._news_row(name, title, link))
            if posted >= self.cfg["max_news_per_cycle"]:
                self.state["seen_news"].append(link); continue
            row = self._news_row(name, title, link)
            icon = "🚀" if row["listing"] else "📰"
            tag = " <b>· LISTING</b>" if row["listing"] else ""
            self.tg_send(f"{icon} <b>{esc(name)}</b>{tag}\n{esc(title)}\n{link}")
            self.log(f"Haber: {title[:60]}")
            self.state["seen_news"].append(link); posted += 1
        if fresh: self.save_state()

    @staticmethod
    def _news_row(name, title, link):
        listing = any(w in title.lower() for w in
                      ("will list", "listing", "listeleme", "listelenecek", "launchpool"))
        return {"time": datetime.now(TR_TZ).strftime("%H:%M"), "src": name,
                "title": title, "link": link, "listing": listing}

    # ------- rapor / rsi / piyasa -------
    def rsi_report(self):
        rows = self.last_rsi
        if not rows: return
        top = rows[:5]; bot = rows[-5:][::-1] if len(rows) > 5 else []
        mark = lambda r: " 🔥" if r >= 70 else (" 🧊" if r <= 30 else "")
        t_l = "\n".join(f"   {s} — <b>{r:.1f}</b>{mark(r)}  (<code>{fp(p)}</code>)"
                        for s, r, p in top)
        b_l = "\n".join(f"   {s} — <b>{r:.1f}</b>{mark(r)}  (<code>{fp(p)}</code>)"
                        for s, r, p in bot)
        self.tg_send(f"📡 <b>RSI RADAR</b> · {self.cfg['timeframe']} · "
                     f"{datetime.now(TR_TZ).strftime('%H:%M')}\n"
                     f"━━━━━━━━━━━━━━━━━━━━\n"
                     f"🔺 <b>En yüksek RSI:</b>\n{t_l}\n\n"
                     f"🔻 <b>En düşük RSI:</b>\n{b_l}\n"
                     f"━━━━━━━━━━━━━━━━━━━━\n"
                     f"<i>🔥 aşırı alım (≥70) · 🧊 aşırı satım (≤30) · "
                     f"yatırım tavsiyesi değildir</i>")
        self.log("RSI Radar mesajı gönderildi")

    def get_macro_snapshot(self):
        """Dolar/TL, Euro/TL ve gram altın için 24/7 işlem gören spot vekilleri.
        USD için USDTTRY, EUR için EURUSDT×USDTTRY, altın için
        PAXGUSDT×USDTTRY/troy-ons kullanılır ve panelde kaynak açıkça etiketlenir."""
        started = time.perf_counter()
        try:
            raw = {}
            for symbol in ("USDTTRY", "EURUSDT", "PAXGUSDT"):
                r = self.S.get(f"{SPOT_API}/api/v3/ticker/24hr",
                               params={"symbol": symbol}, timeout=12)
                r.raise_for_status(); raw[symbol] = r.json()
            def val(symbol, key): return float(raw[symbol].get(key, 0) or 0)
            usd = val("USDTTRY", "lastPrice")
            eur_usd = val("EURUSDT", "lastPrice")
            gold_oz = val("PAXGUSDT", "lastPrice")
            usd_chg = val("USDTTRY", "priceChangePercent")
            eur_chg = ((1+val("EURUSDT", "priceChangePercent")/100)
                       *(1+usd_chg/100)-1)*100
            gold_chg = ((1+val("PAXGUSDT", "priceChangePercent")/100)
                        *(1+usd_chg/100)-1)*100
            oz_to_gram = 31.1034768
            assets = [
                {"key": "USDTRY", "name": "Dolar / TL", "mark": "$",
                 "price": usd, "change": usd_chg,
                 "high": val("USDTTRY", "highPrice"), "low": val("USDTTRY", "lowPrice"),
                 "bid": val("USDTTRY", "bidPrice"), "ask": val("USDTTRY", "askPrice"),
                 "source": "Binance Spot · USDT/TRY piyasa vekili"},
                {"key": "EURTRY", "name": "Euro / TL", "mark": "€",
                 "price": eur_usd*usd, "change": eur_chg,
                 "high": val("EURUSDT", "highPrice")*val("USDTTRY", "highPrice"),
                 "low": val("EURUSDT", "lowPrice")*val("USDTTRY", "lowPrice"),
                 "bid": val("EURUSDT", "bidPrice")*val("USDTTRY", "bidPrice"),
                 "ask": val("EURUSDT", "askPrice")*val("USDTTRY", "askPrice"),
                 "source": "Binance Spot · EUR/USDT × USDT/TRY"},
                {"key": "XAUTRY", "name": "Gram Altın", "mark": "Au",
                 "price": gold_oz*usd/oz_to_gram, "change": gold_chg,
                 "high": val("PAXGUSDT", "highPrice")*val("USDTTRY", "highPrice")/oz_to_gram,
                 "low": val("PAXGUSDT", "lowPrice")*val("USDTTRY", "lowPrice")/oz_to_gram,
                 "bid": val("PAXGUSDT", "bidPrice")*val("USDTTRY", "bidPrice")/oz_to_gram,
                 "ask": val("PAXGUSDT", "askPrice")*val("USDTTRY", "askPrice")/oz_to_gram,
                 "ounce_usd": gold_oz,
                 "source": "Binance Spot · PAXG altın vekili / gram"},
            ]
            self.health_event("altın & döviz", True, (time.perf_counter()-started)*1000)
            return {"time": datetime.now(TR_TZ).strftime("%H:%M:%S"),
                    "source": "Binance Spot · 24/7 piyasa vekilleri", "assets": assets}
        except Exception as e:
            self.health_event("altın & döviz", False, (time.perf_counter()-started)*1000, e)
            self.log(f"Altın/döviz verisi alınamadı: {e}")
            return self.market.get("macro", {}) if isinstance(self.market, dict) else {}
    def get_market_overview(self):
        """Global crypto market cap, volume and dominance; cached for 10 minutes."""
        if self.market_overview and time.time() - self.market_overview_at < 600:
            return self.market_overview
        started = time.perf_counter()
        try:
            res = self.S.get("https://api.coingecko.com/api/v3/global", timeout=15)
            res.raise_for_status()
            data = res.json().get("data") or {}
            cap = float((data.get("total_market_cap") or {}).get("usd") or 0)
            dom = data.get("market_cap_percentage") or {}
            self.market_overview = {
                "market_cap_usd": cap,
                "volume_24h_usd": float((data.get("total_volume") or {}).get("usd") or 0),
                "market_cap_change_24h": float(data.get("market_cap_change_percentage_24h_usd") or 0),
                "btc_dominance": float(dom.get("btc") or 0),
                "eth_dominance": float(dom.get("eth") or 0),
                "btc_market_cap": cap * float(dom.get("btc") or 0) / 100,
                "eth_market_cap": cap * float(dom.get("eth") or 0) / 100,
                "active_cryptocurrencies": int(data.get("active_cryptocurrencies") or 0),
                "source": "CoinGecko",
                "updated_at": data.get("updated_at"),
            }
            self.market_overview_at = time.time()
            self.health_event("global piyasa", True,
                              (time.perf_counter()-started)*1000)
        except Exception as e:
            self.health_event("global piyasa", False,
                              (time.perf_counter()-started)*1000, e)
            self.log(f"Global piyasa verisi alınamadı: {e}")
        return self.market_overview

    def get_fear_greed_snapshot(self):
        """Return the latest BTC Fear & Greed value with a short local cache."""
        if self.fear_greed and time.time() - self.fear_greed_at < 1800:
            return self.fear_greed
        started = time.perf_counter()
        try:
            res = self.S.get("https://api.alternative.me/fng/?limit=1&format=json",
                             timeout=12)
            res.raise_for_status()
            row = (res.json().get("data") or [])[0]
            value = max(0, min(100, int(row.get("value", 0))))
            labels = {"Extreme Fear": "Aşırı korku", "Fear": "Korku",
                      "Neutral": "Nötr", "Greed": "Açgözlülük",
                      "Extreme Greed": "Aşırı açgözlülük"}
            raw_label = str(row.get("value_classification") or "")
            self.fear_greed = {
                "value": value,
                "label": labels.get(raw_label, raw_label or "—"),
                "source": "Alternative.me",
                "timestamp": row.get("timestamp"),
            }
            self.fear_greed_at = time.time()
            self.health_event("korku endeksi", True,
                              (time.perf_counter()-started)*1000)
        except Exception as e:
            self.health_event("korku endeksi", False,
                              (time.perf_counter()-started)*1000, e)
            self.log(f"Korku endeksi alınamadı: {e}")
        return self.fear_greed

    def market_snapshot(self):
        started = time.perf_counter()
        macro = self.get_macro_snapshot()
        fear_greed = self.get_fear_greed_snapshot()
        overview = self.get_market_overview()
        try:
            tick = self.S.get(f"{FAPI}/fapi/v1/ticker/24hr", timeout=15).json()
            tmap = {t["symbol"]: t for t in tick}
            def line(sym):
                t = tmap.get(sym)
                return ([float(t["lastPrice"]), float(t["priceChangePercent"])]
                        if t else None)
            uni = [(s, float(tmap[s]["priceChangePercent"]))
                   for s in self.universe if s in tmap]
            fund = []
            try:
                prem = self.S.get(f"{FAPI}/fapi/v1/premiumIndex", timeout=15).json()
                fr = [(p["symbol"], float(p["lastFundingRate"])*100) for p in prem
                      if p.get("symbol") in set(self.universe)
                      and p.get("lastFundingRate")]
                fund = [e for e in sorted(fr, key=lambda x: -abs(x[1]))[:6]
                        if abs(e[1]) >= 0.03]
            except Exception: pass
            prices = {s: float(tmap[s]["lastPrice"]) for s in self.universe if s in tmap}
            def week_card(sym):
                try:
                    rows = self.S.get(f"{FAPI}/fapi/v1/klines",
                                      params={"symbol": sym, "interval": "4h", "limit": 43},
                                      timeout=12).json()
                    closes = [float(row[4]) for row in rows if len(row) > 4]
                    if len(closes) < 2: return {}
                    return {"change_7d": round((closes[-1] / closes[0] - 1) * 100, 2),
                            "sparkline": closes}
                except Exception:
                    return {}
            crypto_cards = {"BTCUSDT": week_card("BTCUSDT"),
                            "ETHUSDT": week_card("ETHUSDT")}
            self.market = {"time": datetime.now(TR_TZ).strftime("%H:%M:%S"),
                           "btc": line("BTCUSDT"), "eth": line("ETHUSDT"),
                           "gainers": sorted(uni, key=lambda x: -x[1])[:8],
                           "losers": sorted(uni, key=lambda x: x[1])[:8],
                           "funding": fund, "prices": prices, "macro": macro,
                           "fear_greed": fear_greed, "overview": overview,
                           "crypto_cards": crypto_cards}
            self.health_event("piyasa özeti", True, (time.perf_counter()-started)*1000)
        except Exception as e:
            self.health_event("piyasa özeti", False, (time.perf_counter()-started)*1000, e)
            self.log(f"Piyasa özeti alınamadı: {e}")

    def daily_report(self):
        m = self.market
        if not m: self.market_snapshot(); m = self.market
        if not m: return
        g = "\n".join(f"   🟢 {s}  %{p:+.1f}" for s, p in m.get("gainers", [])[:4])
        lo = "\n".join(f"   🔴 {s}  %{p:+.1f}" for s, p in m.get("losers", [])[:4])
        btc = m.get("btc"); eth = m.get("eth")
        btc_s = f"BTC <code>{fp(btc[0])}</code> (%{btc[1]:+.1f})" if btc else "BTC —"
        eth_s = f"ETH <code>{fp(eth[0])}</code> (%{eth[1]:+.1f})" if eth else "ETH —"
        fund_lines = ""
        if m.get("funding"):
            fund_lines = ("\n⚡ <b>Aşırı funding (sıkışma adayları):</b>\n"
                          + "\n".join(f"   {s}: %{f:+.3f} "
                                      f"({'long' if f > 0 else 'short'} kalabalık)"
                                      for s, f in m["funding"]))
        rsi_lines = ""
        if self.last_rsi:
            ob = [(s, r) for s, r, _ in self.last_rsi if r >= 70][:3]
            osz = sorted([(s, r) for s, r, _ in self.last_rsi if r <= 30],
                         key=lambda x: x[1])[:3]
            parts = []
            if ob: parts.append("🔥 <b>RSI Radar — Aşırı alım (≥70):</b>\n"
                                + "\n".join(f"   {s}: {r:.1f}" for s, r in ob))
            if osz: parts.append("🧊 <b>RSI Radar — Aşırı satım (≤30):</b>\n"
                                 + "\n".join(f"   {s}: {r:.1f}" for s, r in osz))
            if parts: rsi_lines = "\n\n"+"\n\n".join(parts)
        now = datetime.now(TR_TZ)
        title = ("☀️ GÜNAYDIN — PİYASA RAPORU" if now.hour < 12
                 else "📊 GÜN ORTASI RAPORU" if now.hour < 18 else "🌙 AKŞAM RAPORU")
        self.tg_send(f"<b>{title}</b> · {now.strftime('%d.%m.%Y %H:%M')}\n"
                     f"━━━━━━━━━━━━━━━━━━━━\n{btc_s}  ·  {eth_s}\n\n"
                     f"📈 <b>Günün yükselenleri:</b>\n{g}\n\n"
                     f"📉 <b>Günün düşenleri:</b>\n{lo}{fund_lines}{rsi_lines}\n\n"
                     f"{self.scorecard()}\n━━━━━━━━━━━━━━━━━━━━\n"
                     f"<i>Otomatik rapor · yatırım tavsiyesi değildir</i>")
        self.log("Piyasa raporu basıldı")

    def maybe_daily(self):
        now = datetime.now(TR_TZ)
        due = [h for h in sorted(self.cfg["report_hours"]) if now.hour >= h]
        if not due: return
        slot = f"{now.strftime('%Y-%m-%d')}-{due[-1]:02d}"
        if self.state.get("last_daily") != slot:
            self.daily_report()
            self.state["last_daily"] = slot; self.save_state()

    # ------- ana döngü -------
    def run(self):
        try:
            self.log("Motor başlıyor — evren çekiliyor…")
            self.universe = self.get_universe()
        except Exception as e:
            self.log(f"Binance'e ulaşılamadı: {e}"); return
        self.check_news(first_run=True)
        self.check_upbit(first_run=True)
        self.check_listings(first_run=True)
        self.market_snapshot()
        self.tg_send(f"🛰 <b>PerpRadar TERMINAL aktif</b>\n"
                     f"{len(self.universe)} sözleşme · {self.cfg['timeframe']} · "
                     f"raporlar: {', '.join(f'{h:02d}:00' for h in sorted(self.cfg['report_hours']))}\n"
                     f"Açık takipte: {len(self.state['open'])} işlem\n"
                     f"📡 Upbit + borsa listing/delisting takibi aktif\n"
                     f"{self.scorecard()}\n<i>Yatırım tavsiyesi değildir.</i>")
        self.log(f"Aktif — {len(self.universe)} sözleşme takipte")
        last_uni = time.time(); last_track = 0.0; last_news = time.time()
        last_market = time.time(); last_rsi_auto = time.time()

        def housekeeping():
            nonlocal last_track, last_news, last_market, last_rsi_auto
            if time.time()-last_track >= 15:
                self.track_trades(); last_track = time.time()
            if time.time()-last_news >= self.cfg["news_every_sec"]:
                self.check_news(); last_news = time.time()
            # Upbit her dakika (yeni listing hızlı yakalanmalı)
            if time.time()-self.last_upbit_check >= 60:
                self.check_upbit(); self.last_upbit_check = time.time()
            # borsa listing/delisting her 5 dakika
            if time.time()-self.last_listing_check >= 300:
                self.check_listings(); self.last_listing_check = time.time()
            # bayat işlem temizliği — 4 saatte bir
            if time.time()-self.last_cleanup >= 4*3600:
                self.cleanup_stale(max_age_hours=4); self.last_cleanup = time.time()
            if time.time()-last_market >= 60:
                self.market_snapshot(); last_market = time.time()
            if self.last_rsi and time.time()-last_rsi_auto >= \
                    max(15, self.cfg["rsi_auto_min"])*60:
                self.rsi_report(); last_rsi_auto = time.time()
            self.maybe_daily()

        while not self.stop_flag.is_set():
            t0 = time.time()
            self.last_scan_started = t0
            tkey = datetime.now(TR_TZ).strftime("%Y-%m-%d")
            if tkey != self.today_key:
                self.today_key = tkey; self.today_signals = 0
            if time.time()-last_uni > 3600:
                try:
                    self.universe = self.get_universe(); last_uni = time.time()
                    self.log(f"Evren tazelendi: {len(self.universe)} sembol")
                except Exception as e:
                    self.log(f"Evren tazelenemedi: {e}")
            housekeeping()
            turb, chg, self.btc_dir = self.btc_state()
            self.btc_chg = chg
            if time.time()-self.last_htf_check > 900:
                self.btc_htf = self.btc_htf_dir()
                self.last_htf_check = time.time()
                self.log(f"BTC 1h yön: "
                         + ("YUKARI" if self.btc_htf == 1
                            else "AŞAĞI" if self.btc_htf == -1 else "KARIŞIK"))
            if turb != self.btc_paused:
                self.btc_paused = turb
                self.log("BTC filtresi "+("DEVREDE" if turb else "kalktı"))

            fired = 0; rsi_rows = []
            reject_stats = collections.Counter()
            scan_rows = []
            for sym in self.universe:
                if self.stop_flag.is_set(): break
                if time.time()-last_track >= 15:
                    self.track_trades(); last_track = time.time()
                try:
                    kl = self.get_klines(sym)
                    a = analyze_market(self.cfg, kl, None)
                    if a is None:
                        reject_stats["veri/yön yok"] += 1
                        scan_rows.append({"sym": sym, "side": "—", "score": None,
                                          "mode": "—", "vol": None, "status": "elendi",
                                          "reasons": ["Yeterli veri veya yön sinyali oluşmadı"]})
                        continue
                    row = {"sym": sym, "side": a.get("side", "—"),
                           "score": a.get("score"), "mode": a.get("market_mode", "—"),
                           "vol": round(a.get("vol_ratio", 0), 2),
                           "entry": a.get("entry"), "sl_pct": round(a.get("sl_pct", 0), 2),
                           "candle_open": a.get("candle_open"),
                           "status": ("aday" if a.get("fires") else "elendi"),
                           "primary_pass": bool(a.get("fires")),
                           "reasons": list(a.get("blockers", []))}
                    scan_rows.append(row)
                    for blocker in a.get("blockers", []):
                        if "ADX" in blocker: reject_stats["ADX geçiş"] += 1
                        elif "skor " in blocker: reject_stats["skor"] += 1
                        elif "mutlak" in blocker: reject_stats["güç"] += 1
                        elif "hacim" in blocker: reject_stats["hacim"] += 1
                        elif "ATR" in blocker: reject_stats["volatilite"] += 1
                        elif "RSI" in blocker: reject_stats["RSI"] += 1
                        elif "stop" in blocker: reject_stats["stop mesafesi"] += 1
                        elif "divergence" in blocker: reject_stats["divergence"] += 1
                        else: reject_stats["diğer"] += 1
                    if a.get("rsi") is not None:
                        rsi_rows.append((sym, a["rsi"], a["price"]))
                    if sym in self.state["open"]:
                        row["status"] = "açık"; row["reasons"].append("Zaten açık işlemlerde")
                        continue
                    if self.btc_paused:
                        row["status"] = "elendi"; row["reasons"].append("BTC türbülans filtresi aktif")
                        continue
                    if time.time() < self.pause_until:
                        row["status"] = "elendi"; row["reasons"].append("Devre kesici aktif")
                        continue
                    if self.cfg["max_signals_per_day"] > 0 and \
                       self.today_signals >= self.cfg["max_signals_per_day"]:
                        row["status"] = "elendi"; row["reasons"].append("Günlük sinyal tavanına ulaşıldı")
                        continue
                    if a["fires"]:
                        # Araştırma modu: alt zaman dilimleri yalnızca ölçülür, canlı sinyali etkilemez.
                        self.register_shadow_mtf(sym, a)
                        a2 = analyze_market(self.cfg, kl, self.get_funding(sym))
                        if a2 is None or not a2["fires"]:
                            row["status"] = "elendi"
                            row["reasons"] = (["Funding teyidi sonrası yön oluşmadı"] if a2 is None else list(a2.get("blockers", [])))
                            continue
                        a = a2
                        if self.cfg.get("btc_trend_filter", 1) and self.btc_dir != 0:
                            if (a["side"] == "LONG" and self.btc_dir == -1) or                                (a["side"] == "SHORT" and self.btc_dir == 1):
                                if a["score"] < int(self.cfg.get("btc_15m_override_score", 65)):
                                    row["status"]="elendi"; row["reasons"].append("BTC 15dk yönüyle ters")
                                    continue
                        # BTC bağlamı mutlak veto değil; güçlü setup ters yönü aşabilir.
                        if self.btc_htf != 0:
                            if (a["side"] == "LONG" and self.btc_htf == -1) or                                (a["side"] == "SHORT" and self.btc_htf == 1):
                                if a["score"] < int(self.cfg.get("btc_1h_override_score", 75)):
                                    row["status"]="elendi"; row["reasons"].append("BTC 1 saat yönüyle ters")
                                    continue
                        elif self.cfg.get("btc_trend_filter", 1):
                            if a["score"] < int(self.cfg.get("btc_mixed_min_score", 60)):
                                row["status"]="elendi"; row["reasons"].append("BTC 1 saat karışıkken araştırma skoru yetersiz")
                                continue
                        # yon secimi (veri bir tarafi bozuk gosterirse kapatilabilir)
                        allow = str(self.cfg.get("allowed_sides", "both")).lower()
                        if allow == "long" and a["side"] != "LONG":
                            row["status"]="elendi"; row["reasons"].append("Yalnızca LONG yönüne izin veriliyor")
                            continue
                        if allow == "short" and a["side"] != "SHORT":
                            row["status"]="elendi"; row["reasons"].append("Yalnızca SHORT yönüne izin veriliyor")
                            continue
                        # kayip serisi freni
                        if self.loss_pause_until > time.time():
                            row["status"]="elendi"; row["reasons"].append("Kayıp serisi molası aktif")
                            continue
                        # ayni turda coklu giris yok — korelasyon kumesini onler
                        if fired >= int(self.cfg.get("max_new_per_cycle", 1)):
                            row["status"]="bekliyor"; row["reasons"].append("Bu turun yeni işlem limiti doldu")
                            continue
                        # toplam acik islem tavani (yonden bagimsiz)
                        tot_cap = int(self.cfg.get("max_open_total", 4))
                        if tot_cap > 0 and len(self.state["open"]) >= tot_cap:
                            row["status"]="elendi"; row["reasons"].append("Toplam açık işlem limiti doldu")
                            continue
                        cap = self.cfg.get("max_open_per_side", 4)
                        if cap > 0:
                            side_open = sum(1 for t in self.state["open"].values()
                                            if t["side"] == a["side"])
                            if side_open >= cap:
                                row["status"]="elendi"; row["reasons"].append(f"{a['side']} yön limiti doldu")
                                continue
                        # --- acik pozisyon (OI) okumasi ---
                        # Sadece aday sinyal icin cekilir; tur basina birkac istek eder.
                        oi_chg, _oi_val = self.get_oi(sym)
                        pchg = a.get("chg_pct")
                        if pchg is None:
                            try: pchg = (a["price"]-float(kl[-3][4]))/float(kl[-3][4])*100
                            except Exception: pchg = 0.0
                        oi_label, oi_bias, oi_note = self.oi_read(a["side"], pchg, oi_chg)
                        a["oi_chg"] = oi_chg; a["oi_label"] = oi_label
                        a["oi_bias"] = oi_bias; a["oi_note"] = oi_note
                        # Filtre — varsayilan KAPALI. Acilirsa OI ters olan sinyali eler.
                        if int(self.cfg.get("oi_filter", 0)) == 1 and oi_bias != "neutral":
                            want = "long" if a["side"] == "LONG" else "short"
                            if oi_bias != want:
                                row["status"]="elendi"; row["reasons"].append(f"OI uyumsuz: {oi_label} (OI %{oi_chg})")
                                self.log(f"{sym}: OI süzgeci elendi — {oi_label} "
                                         f"(OI %{oi_chg})")
                                continue
                        live_ok, live_reason = self.refresh_live_entry(sym, a)
                        if not live_ok:
                            row["status"] = "elendi"; row["reasons"].append(live_reason)
                            self.log(f"{sym}: canlı giriş elendi — {live_reason}")
                            continue
                        row["entry"] = a["entry"]
                        if self.seen_candle.get(sym) == a["candle_open"]:
                            row["status"] = "bekliyor"; row["reasons"].append("Bu mum daha önce değerlendirildi")
                            continue
                        cd = self.cooldown.get(sym)
                        if cd and cd[0] == a["side"] and \
                           time.time()-cd[1] < self.cfg["cooldown_min"]*60:
                            row["status"] = "bekliyor"; row["reasons"].append("Coin cooldown süresinde")
                            continue
                        self.cooldown[sym] = (a["side"], time.time())
                        self.seen_candle[sym] = a["candle_open"]
                        self.tg_send(self.signal_message(sym, a))
                        self.open_trade(sym, a)
                        self.fire_workspace_alerts(sym, a)
                        self.today_signals += 1; fired += 1
                        row["status"] = "açıldı"; row["reasons"] = ["Tüm filtreler geçti; sinyal açıldı"]
                        self.log(f"SİNYAL {a['side']} {sym} skor={a['score']}")
                    time.sleep(0.12)
                except Exception as e:
                    self.log(f"{sym}: {e}"); time.sleep(0.3)
            rsi_rows.sort(key=lambda x: -x[1])
            self.last_rsi = rsi_rows
            checked_at = datetime.now(TR_TZ).strftime("%d.%m.%Y %H:%M:%S")
            for diag_row in scan_rows:
                diag_row["checked_at"] = checked_at
                if diag_row.get("primary_pass") and diag_row.get("status") != "aday":
                    event = dict(diag_row)
                    event["event_at"] = checked_at
                    event_key = (event.get("sym"), event.get("status"),
                                 tuple(event.get("reasons", [])))
                    latest_key = None
                    if self.diagnostic_events:
                        latest = self.diagnostic_events[0]
                        latest_key = (latest.get("sym"), latest.get("status"),
                                      tuple(latest.get("reasons", [])))
                    if event_key != latest_key:
                        self.diagnostic_events.appendleft(event)
            first_gates = collections.Counter()
            for diag_row in scan_rows:
                reasons = diag_row.get("reasons", [])
                reason = reasons[0] if reasons else "Tüm ilk filtreler geçti"
                low_reason = reason.lower()
                if "tüm filtreler geçti" in low_reason: gate = "açıldı"
                elif "fiyat giriş" in low_reason or "kovalamaca" in low_reason or "kurulum sınırı" in low_reason: gate = "canlı giriş"
                elif "btc" in low_reason: gate = "BTC yönü"
                elif "yeterli veri" in low_reason or "yön sinyali" in low_reason: gate = "veri/yön yok"
                elif "adx" in low_reason: gate = "ADX geçiş"
                elif "skor" in low_reason: gate = "skor"
                elif "mutlak" in low_reason or "güç" in low_reason: gate = "güç"
                elif "hacim" in low_reason: gate = "hacim"
                elif "rsi" in low_reason: gate = "RSI"
                elif "atr" in low_reason: gate = "volatilite"
                elif "stop" in low_reason: gate = "stop mesafesi"
                elif "divergence" in low_reason: gate = "divergence"
                else: gate = "sonraki kapı"
                diag_row["first_gate"] = gate
                first_gates[gate] += 1
            candidate_changed = False
            for diag_row in scan_rows:
                candidate_changed = self.register_candidate_watch(diag_row, checked_at) or candidate_changed
            if candidate_changed: self.save_state()
            self.update_candidate_outcomes()
            near_misses = [r for r in scan_rows
                           if r.get("score") is not None and r.get("status") == "elendi"]
            near_misses.sort(key=lambda r: (len(r.get("reasons", [])),
                                             -(r.get("score") or 0)))
            self.last_diagnostics = scan_rows
            self.last_filter_summary = dict(reject_stats)
            self.last_first_gate_summary = dict(first_gates)
            self.last_near_misses = near_misses[:15]
            self.last_diagnostics_at = checked_at
            dt = time.time()-t0
            self.last_scan_seconds = dt; self.last_scan_finished = time.time()
            self.health_event("tarama", True, dt*1000)
            self.log(f"Tur bitti: {len(self.universe)} coin · {fired} sinyal · "
                     f"{len(self.state['open'])} açık · {dt:.0f} sn")
            if reject_stats:
                diag = ", ".join(f"{k}:{v}" for k, v in reject_stats.most_common())
                self.log(f"Filtre özeti: {diag}")
            wait = max(5, self.cfg["scan_every_sec"]-dt)
            for _ in range(int(wait)):
                if self.stop_flag.is_set(): break
                housekeeping(); time.sleep(1)
        self.log("Motor durduruldu.")

# ============================ API ============================
app = FastAPI(title="PerpRadar Terminal")

@app.get("/assets/fonts/Garet-Book.ttf", include_in_schema=False)
def garet_font():
    return FileResponse(GARET_FONT_FILE, media_type="font/ttf")
ENGINE = None
CFG = load_config()
TERMINAL_MARKET_CACHE = {"at": 0.0, "data": {}}
TERMINAL_MARKET_LOCK = threading.Lock()
ECON_CALENDAR_CACHE = {"at": 0.0, "data": {}}
ECON_CALENDAR_LOCK = threading.Lock()
XAU_PRICE_CACHE = {"at": 0.0, "data": {}}
XAU_PRICE_LOCK = threading.Lock()

def _tp_progress(t):
    """Giristen son TP'ye kadar olan yolun yuzde kaci alinmis (0-100)."""
    try:
        last = t.get("last")
        if not last or not t.get("tps"): return 0
        entry = float(t["entry"]); final = float(t["tps"][-1]); cur = float(last)
        span = abs(final - entry)
        if span <= 0: return 0
        done = (cur - entry) if t["side"] == "LONG" else (entry - cur)
        return max(0, min(100, round(done / span * 100)))
    except Exception:
        return 0


def _age_str(t):
    """Islem ne kadar suredir acik — 3sa 12dk gibi."""
    try:
        mins = int((time.time() - t.get("opened", time.time())) / 60)
        if mins < 60: return f"{mins}dk"
        return f"{mins//60}sa {mins%60}dk"
    except Exception:
        return "—"


def _live_r(t):
    """Islem su an kapansa kac R olurdu. Risk = giris ile ilk stop arasi mesafe."""
    try:
        last = t.get("last")
        if not last: return None
        risk = abs(float(t["entry"]) - float(t["sl"]))
        if risk <= 0: return None
        diff = (float(last) - float(t["entry"])) if t["side"] == "LONG" \
               else (float(t["entry"]) - float(last))
        return round(diff / risk, 2)
    except Exception:
        return None


def _auth(req: Request):
    key = CFG.get("panel_key", "")
    if key and req.headers.get("x-panel-key", "") != key:
        return False
    return True

@app.get("/api/summary")
def summary(request: Request):
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    e = ENGINE
    running = bool(e and e.is_alive() and not e.stop_flag.is_set())
    if e:
        # canlı filtre durumu — hangi kapılar şu an açık/kapalı
        htf_txt = ("↑ YUKARI" if e.btc_htf == 1
                   else "↓ AŞAĞI" if e.btc_htf == -1 else "≈ KARIŞIK")
        gates = {
            "BTC 15dk": ("YUKARI" if e.btc_dir == 1
                         else "AŞAĞI" if e.btc_dir == -1 else "—"),
            "BTC 1sa": htf_txt,
            "Türbülans": ("AKTİF" if e.btc_paused else "temiz"),
            "Devre kesici": ("AKTİF" if time.time() < e.pause_until else "temiz"),
            "Skor eşiği": CFG["score_threshold"],
            "Hacim teyidi": f"x{CFG['vol_confirm']}",
            "Günlük tavan": f"{e.today_signals}/{CFG['max_signals_per_day'] or '∞'}",
        }
        st = e.state["stats"]
        today_iso = datetime.now(TR_TZ).strftime("%Y-%m-%d")
        daily_rows = [row for row in e.state.get("journal", [])
                      if str(row.get("kapanis", "")).startswith(today_iso)]
        daily_r = round(sum(float(row.get("r") or 0) for row in daily_rows), 2)
        valid_rsi = [float(row[1]) for row in e.last_rsi if len(row) > 1]
        average_rsi = round(sum(valid_rsi) / len(valid_rsi), 2) if valid_rsi else None
        lim = CFG["max_signals_per_day"]
        return {"running": running,
                "cards": {"universe": len(e.universe),
                          "open": len(e.state["open"]),
                          "closed": st["total"], "net_r": st["net_r"],
                          "daily_r": daily_r, "daily_closed": len(daily_rows),
                          "average_rsi": average_rsi, "rsi_count": len(valid_rsi),
                          "pause_left": max(0, int((e.loss_pause_until-time.time())/60)),
                          "today": e.today_signals,
                          "limit": ("∞" if lim <= 0 else lim),
                          "sl": st["sl"], "be": st["be"],
                          "tp_hits": st["tp_hits"],
                          "btc_paused": e.btc_paused,
                          "btc_dir": e.btc_dir,
                          "btc_htf": e.btc_htf,
                          "gates": gates,
                          "breaker": time.time() < e.pause_until},
                "open_trades": [
                    {"sym": s, "side": t["side"], "entry": fp(t["entry"]),
                     "sl": fp(t["entry"] if t["be"] else t["sl"]),
                     "be": t["be"],
                     "last": (fp(t["last"]) if t.get("last") else "—"),
                     "r": _live_r(t),
                     "tps": [fp(x) for x in t.get("tps", [])],
                     "tpinfo": [
                         {"p": fp(x),
                          "pct": round(((float(x)-float(t["entry"]))/float(t["entry"])*100)
                                       if t["side"] == "LONG" else
                                       ((float(t["entry"])-float(x))/float(t["entry"])*100), 2),
                          "r": (CFG["tp_r_mults"][k] if k < len(CFG["tp_r_mults"]) else None)}
                         for k, x in enumerate(t.get("tps", []))],
                     "slpct": round(abs(float(t["sl"])-float(t["entry"]))
                                    / float(t["entry"])*100, 2),
                     "pctnow": (round(((float(t["last"])-float(t["entry"]))/float(t["entry"])*100)
                                      if t["side"] == "LONG" else
                                      ((float(t["entry"])-float(t["last"]))/float(t["entry"])*100), 2)
                                if t.get("last") else None),
                     "hits": list(t.get("tp_hit", [])),
                     "prog": _tp_progress(t),
                     "age": _age_str(t),
                     "skor": t.get("score"), "tf": t.get("tf", ""),
                     "manual": bool(t.get("manual")),
                     "oi": (t.get("oi_live") if t.get("oi_live") is not None
                            else t.get("oi_chg")),
                     "oilabel": (t.get("oi_live_label") or t.get("oi_label") or ""),
                     "oibias": (t.get("oi_live_bias") or t.get("oi_bias") or ""),
                     "oilive": t.get("oi_live") is not None,
                     "btc15": t.get("btc15", ""), "btc1h": t.get("btc1h", ""),
                     "sl0": fp(t["sl"]),
                     "acilis": (datetime.fromtimestamp(t["opened"], TR_TZ)
                                .strftime("%d.%m.%Y %H:%M") if t.get("opened") else "—"),
                     "tp": sum(1 for x in t["tp_hit"] if x)}
                    for s, t in e.state["open"].items()],
                "signals": list(e.sigbuf)[:40],
                "news": list(e.newsbuf)[:40],
                "listings": list(e.listingbuf)[:40],
                "market": e.market,
                "rsi": [{"sym": s, "rsi": round(r, 1), "price": fp(p)}
                        for s, r, p in e.last_rsi],
                "log": list(e.logbuf)[-60:],
                "diagnostics": {"time": e.last_diagnostics_at,
                                "counts": e.last_filter_summary,
                                "first_counts": e.last_first_gate_summary,
                                "near_misses": e.last_near_misses,
                                "events": list(e.diagnostic_events),
                                "rows": e.last_diagnostics},
                "research": {"candidate_effectiveness": e.candidate_effectiveness(),
                             "candidate_watch": list(reversed(e.state.get("candidate_watch", [])[-30:])),
                             "shadow_mtf": e.shadow_mtf_summary()},
                "health": e.health_snapshot()}
    return {"running": False, "cards": None, "open_trades": [], "signals": [],
            "news": [], "market": {}, "rsi": [], "log": [],
            "diagnostics": {"time": "", "counts": {}, "first_counts": {}, "near_misses": [], "events": [], "rows": []},
            "research": {"candidate_effectiveness": {}, "candidate_watch": [],
                         "shadow_mtf": {"total": 0, "counts": {}, "recent": []}},
            "health": {"sources": {}, "scan_age_sec": None, "last_scan_seconds": 0}}

@app.get("/api/workspace")
def get_workspace(request: Request):
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    with WORKSPACE_LOCK:
        return {"ok": True, "watchlist": list(WORKSPACE.get("watchlist", [])),
                "alerts": list(WORKSPACE.get("alerts", []))}

@app.post("/api/watchlist")
async def add_watchlist(request: Request):
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    body = await request.json()
    sym = str(body.get("symbol", "")).upper().strip()
    if not sym or len(sym) > 24 or not sym.endswith("USDT"):
        return {"ok": False, "msg": "USDT paritesini tam yaz (örn. BTCUSDT)."}
    tf = str(body.get("tf", "15m"))
    if tf not in {"5m", "15m", "1h", "4h"}: tf = "15m"
    with WORKSPACE_LOCK:
        rows = WORKSPACE.setdefault("watchlist", [])
        found = next((x for x in rows if x.get("symbol") == sym), None)
        if found:
            found.update({"tf": tf, "note": str(body.get("note", ""))[:90],
                          "updated": int(time.time())})
        else:
            if len(rows) >= 40: return {"ok": False, "msg": "Watchlist en fazla 40 coin tutar."}
            rows.insert(0, {"id": uuid.uuid4().hex[:10], "symbol": sym, "tf": tf,
                            "note": str(body.get("note", ""))[:90], "created": int(time.time())})
        save_workspace()
    return {"ok": True, "msg": f"{sym} watchlist'e eklendi."}

@app.delete("/api/watchlist/{item_id}")
def delete_watchlist(item_id: str, request: Request):
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    with WORKSPACE_LOCK:
        before = len(WORKSPACE.get("watchlist", []))
        WORKSPACE["watchlist"] = [x for x in WORKSPACE.get("watchlist", []) if x.get("id") != item_id]
        save_workspace()
    return {"ok": True, "msg": "Watchlist kaydı kaldırıldı.", "changed": before != len(WORKSPACE["watchlist"])}

@app.post("/api/alerts")
async def add_alert(request: Request):
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    body = await request.json()
    sym = str(body.get("symbol", "")).upper().strip()
    if sym and (len(sym) > 24 or not sym.endswith("USDT")):
        return {"ok": False, "msg": "Coin boş bırakılabilir ya da USDT paritesi olmalı."}
    side = str(body.get("side", "BOTH")).upper()
    if side not in {"BOTH", "LONG", "SHORT"}: side = "BOTH"
    try: min_score = max(40, min(100, int(float(body.get("min_score", 70)))))
    except Exception: min_score = 70
    with WORKSPACE_LOCK:
        rows = WORKSPACE.setdefault("alerts", [])
        if len(rows) >= 40: return {"ok": False, "msg": "En fazla 40 alarm kuralı tutabilirsin."}
        rows.insert(0, {"id": uuid.uuid4().hex[:10], "name": str(body.get("name") or (sym or "Tüm piyasa"))[:36],
                        "symbol": sym, "side": side, "min_score": min_score,
                        "telegram": bool(body.get("telegram", False)), "enabled": True,
                        "created": int(time.time()), "last_fire": 0})
        save_workspace()
    return {"ok": True, "msg": "Alarm kuralı kaydedildi."}

@app.post("/api/alerts/{item_id}/toggle")
def toggle_alert(item_id: str, request: Request):
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    with WORKSPACE_LOCK:
        row = next((x for x in WORKSPACE.get("alerts", []) if x.get("id") == item_id), None)
        if not row: return {"ok": False, "msg": "Alarm bulunamadı."}
        row["enabled"] = not bool(row.get("enabled", True)); save_workspace()
    return {"ok": True, "enabled": row["enabled"]}

@app.delete("/api/alerts/{item_id}")
def delete_alert(item_id: str, request: Request):
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    with WORKSPACE_LOCK:
        WORKSPACE["alerts"] = [x for x in WORKSPACE.get("alerts", []) if x.get("id") != item_id]
        save_workspace()
    return {"ok": True, "msg": "Alarm kaldırıldı."}

@app.post("/api/start")
def start(request: Request):
    global ENGINE
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    if not CFG["bot_token"] or not CFG["chat_id"]:
        return {"ok": False, "msg": "Ayarlar'dan Bot Token ve Chat ID gir."}
    if ENGINE and ENGINE.is_alive() and not ENGINE.stop_flag.is_set():
        return {"ok": True, "msg": "Zaten çalışıyor."}
    ENGINE = Engine(dict(CFG)); ENGINE.start()
    return {"ok": True, "msg": "Motor başlatıldı."}

@app.post("/api/stop")
def stop(request: Request):
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    if ENGINE: ENGINE.stop_flag.set()
    return {"ok": True, "msg": "Durduruluyor."}

@app.post("/api/refresh")
def refresh(request: Request):
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    if ENGINE and ENGINE.is_alive() and not ENGINE.stop_flag.is_set():
        threading.Thread(target=ENGINE.market_snapshot, daemon=True).start()
        return {"ok": True, "msg": "Veriler tazeleniyor…"}
    return {"ok": False, "msg": "Motor çalışmıyor — önce Başlat'a bas."}

def _xau_live_price():
    now = time.time()
    with XAU_PRICE_LOCK:
        cached = dict(XAU_PRICE_CACHE.get("data") or {})
        if cached and now - float(XAU_PRICE_CACHE.get("at", 0)) < 4:
            return cached
    try:
        session = requests.Session()
        session.headers.update({"User-Agent": "Mozilla/5.0 (PerpRadarTerminal/4.0; xau-desk)"})
        premium = session.get(f"{FAPI}/fapi/v1/premiumIndex",
                              params={"symbol": "XAUUSDT"}, timeout=12)
        premium.raise_for_status(); premium = premium.json()
        ticker = session.get(f"{FAPI}/fapi/v1/ticker/24hr",
                             params={"symbol": "XAUUSDT"}, timeout=12)
        ticker.raise_for_status(); ticker = ticker.json()
        data = {
            "price": float(premium.get("markPrice") or ticker.get("lastPrice") or 0),
            "index_price": float(premium.get("indexPrice") or 0),
            "change_24h": float(ticker.get("priceChangePercent") or 0),
            "high_24h": float(ticker.get("highPrice") or 0),
            "low_24h": float(ticker.get("lowPrice") or 0),
            "updated": datetime.now(TR_TZ).strftime("%d.%m.%Y %H:%M:%S"),
        }
        with XAU_PRICE_LOCK:
            XAU_PRICE_CACHE.update({"at": now, "data": data})
        return data
    except Exception:
        if cached:
            cached["stale"] = True
            return cached
        raise


def _xau_tracker_payload():
    with WORKSPACE_LOCK:
        saved = dict(WORKSPACE.get("xau_tracker") or {})
    side = str(saved.get("side", "LONG")).upper()
    if side not in {"LONG", "SHORT"}: side = "LONG"
    entry = max(0.01, float(saved.get("entry", 4279.49) or 4279.49))
    qty = max(0.001, float(saved.get("qty", 0.16) or 0.16))
    leverage = max(1.0, min(10.0, float(saved.get("leverage", 3) or 3)))
    amount_unit = str(saved.get("amount_unit", "XAU")).upper()
    if amount_unit not in {"XAU", "USDT"}: amount_unit = "XAU"
    amount = qty if amount_unit == "XAU" else float(saved.get("amount") or entry * qty)
    market = _xau_live_price()
    price = float(market.get("price") or 0)
    direction = 1 if side == "LONG" else -1
    pnl = (price - entry) * qty * direction
    margin = entry * qty / leverage
    roe = pnl / margin * 100 if margin else 0
    return {"ok": True, "symbol": "XAUUSDT", "side": side,
            "entry": entry, "qty": qty, "leverage": leverage,
            "amount_unit": amount_unit, "amount": round(amount, 6 if amount_unit == "XAU" else 2),
            "price": price, "index_price": market.get("index_price"),
            "change_24h": market.get("change_24h"),
            "high_24h": market.get("high_24h"), "low_24h": market.get("low_24h"),
            "pnl": round(pnl, 4), "roe": round(roe, 3),
            "margin": round(margin, 4), "notional": round(price * qty, 4),
            "price_diff": round((price - entry) * direction, 4),
            "updated": market.get("updated"), "stale": bool(market.get("stale")),
            "source": "Binance XAUUSDT TradFi Perpetual · Mark Price"}


@app.get("/api/xau-tracker")
def get_xau_tracker(request: Request):
    """Yalnızca XAUUSDT için sunucuda saklanan manuel pozisyon ve canlı PnL."""
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    try:
        return _xau_tracker_payload()
    except Exception as exc:
        with WORKSPACE_LOCK:
            saved = dict(WORKSPACE.get("xau_tracker") or {})
        return {"ok": False, "msg": f"XAU fiyatı alınamadı: {str(exc)[:100]}", **saved}


@app.post("/api/xau-tracker")
async def save_xau_tracker(request: Request):
    """XAUUSDT takip değerlerini kaydeder; borsaya emir göndermez."""
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    body = await request.json()
    try:
        side = str(body.get("side", "LONG")).upper().strip()
        if side not in {"LONG", "SHORT"}: raise ValueError("Yön LONG veya SHORT olmalı")
        entry = float(body.get("entry")); leverage = float(body.get("leverage"))
        amount_unit = str(body.get("amount_unit", "XAU")).upper().strip()
        if amount_unit not in {"XAU", "USDT"}: raise ValueError("Miktar birimi XAU veya USDT olmalı")
        amount = float(body.get("amount", body.get("qty")))
        if not 100 <= entry <= 100000: raise ValueError("Giriş fiyatı geçersiz")
        if amount_unit == "XAU":
            if not 0.001 <= amount <= 100: raise ValueError("XAU miktarı geçersiz")
            qty = amount
        else:
            if not 1 <= amount <= 10000000: raise ValueError("USDT miktarı geçersiz")
            qty = amount / entry
        if not 0.001 <= qty <= 100: raise ValueError("Pozisyon miktarı geçersiz")
        if not 1 <= leverage <= 10: raise ValueError("Kaldıraç 1x–10x arasında olmalı")
    except Exception as exc:
        return {"ok": False, "msg": str(exc)[:100]}
    with WORKSPACE_LOCK:
        WORKSPACE["xau_tracker"] = {"side": side, "entry": round(entry, 4),
                                    "qty": round(qty, 8), "amount_unit": amount_unit,
                                    "amount": round(amount, 6 if amount_unit == "XAU" else 2),
                                    "leverage": round(leverage, 2),
                                    "updated": int(time.time())}
        save_workspace()
    try:
        data = _xau_tracker_payload()
    except Exception:
        data = {"ok": True, **WORKSPACE["xau_tracker"]}
    data["msg"] = "XAUUSDT pozisyon takibi kaydedildi."
    return data


@app.post("/api/xau-tracker/broadcast")
async def broadcast_xau_tracker(request: Request):
    """Kayıtlı XAUUSDT pozisyonunun o anki durumunu Telegram hedeflerine gönderir."""
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    if not CFG.get("bot_token") or not CFG.get("chat_id"):
        return {"ok": False, "msg": "Bot Token / Chat ID boş."}
    try:
        data = _xau_tracker_payload()
    except Exception as exc:
        return {"ok": False, "msg": f"XAU fiyatı alınamadı: {str(exc)[:100]}"}
    pnl = float(data.get("pnl") or 0)
    roe = float(data.get("roe") or 0)
    status_icon = "🟢" if pnl >= 0 else "🔴"
    side_icon = "🟢" if data["side"] == "LONG" else "🔴"
    sign = "+" if pnl >= 0 else ""
    roe_sign = "+" if roe >= 0 else ""
    now = datetime.now(TR_TZ).strftime("%d.%m.%Y · %H:%M:%S")
    html = (
        f"🥇 <b>PERPRADAR · XAUUSDT CANLI POZİSYON</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"{side_icon} Yön: <b>{data['side']} · {data['leverage']:g}x</b>\n"
        f"📍 Giriş: <code>{data['entry']:,.2f}</code>\n"
        f"⚡ Anlık: <code>{data['price']:,.2f}</code>\n"
        f"📦 Miktar: <b>{data['qty']:.6f} XAU</b>\n"
        f"💵 Pozisyon değeri: <b>{data['notional']:,.2f} USDT</b>\n"
        f"🧾 Tahmini marjin: <b>{data['margin']:,.2f} USDT</b>\n\n"
        f"{status_icon} Kâr / Zarar: <b>{sign}{pnl:,.2f} USDT</b>\n"
        f"📈 ROE: <b>{roe_sign}{roe:,.2f}%</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>{now} TSİ · Binance mark fiyatı · Yatırım tavsiyesi değildir.</i>"
    )
    session = requests.Session()
    targets = [x.strip() for x in str(CFG.get("chat_id", "")).split(",") if x.strip()]
    sent, fails = 0, []
    for chat_id in targets:
        try:
            response = session.post(
                f"https://api.telegram.org/bot{CFG['bot_token']}/sendMessage",
                json={"chat_id": chat_id, "text": html, "parse_mode": "HTML",
                      "disable_web_page_preview": True}, timeout=15)
            result = response.json()
            if result.get("ok"): sent += 1
            else: fails.append(str(result.get("description", "?"))[:60])
        except Exception as exc:
            fails.append(str(exc)[:60])
    if sent == 0:
        return {"ok": False, "msg": "Gönderilemedi: " + "; ".join(fails)}
    return {"ok": True, "msg": f"Canlı XAU pozisyonu {sent} Telegram hedefine gönderildi."}

ECON_CALENDAR_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"


def _economic_category(title):
    text = str(title or "").lower()
    if any(k in text for k in ("federal funds rate", "fomc", "interest rate", "rate statement", "monetary policy")):
        return "FAİZ / MERKEZ BANKASI", "rate", 600
    if any(k in text for k in ("cpi", "consumer price", "pce price", "ppi", "producer price", "inflation")):
        return "ENFLASYON", "inflation", 500
    if any(k in text for k in ("non-farm", "nonfarm", "unemployment", "employment", "jobless", "adp", "jolts", "average hourly earnings")):
        return "İSTİHDAM", "jobs", 450
    if any(k in text for k in ("gdp", "retail sales", "ism", "pmi", "consumer confidence", "durable goods", "trade balance")):
        return "BÜYÜME / AKTİVİTE", "growth", 350
    if any(k in text for k in ("crude oil", "natural gas", "eia", "opec")):
        return "ENERJİ", "energy", 250
    if any(k in text for k in ("usda", "wasde", "crop", "grain", "farm", "agricultural")):
        return "TARIM", "agriculture", 100
    return "DİĞER ABD VERİSİ", "other", 200


def _economic_tr_title(title):
    raw = str(title or "").strip()
    low = raw.lower()
    names = (
        ("federal funds rate", "FED Faiz Kararı"),
        ("fomc statement", "FOMC Karar Metni"),
        ("fomc press conference", "FOMC Basın Toplantısı"),
        ("fomc meeting minutes", "FOMC Toplantı Tutanakları"),
        ("non-farm employment change", "Tarım Dışı İstihdam"),
        ("nonfarm payrolls", "Tarım Dışı İstihdam"),
        ("unemployment rate", "İşsizlik Oranı"),
        ("unemployment claims", "İşsizlik Maaşı Başvuruları"),
        ("core cpi", "Çekirdek TÜFE"),
        ("cpi", "TÜFE"),
        ("core pce price index", "Çekirdek PCE Enflasyonu"),
        ("pce price index", "PCE Enflasyonu"),
        ("core ppi", "Çekirdek ÜFE"),
        ("ppi", "ÜFE"),
        ("advance gdp", "Öncü GSYH"),
        ("prelim gdp", "İkinci Tahmin GSYH"),
        ("final gdp", "Nihai GSYH"),
        ("retail sales", "Perakende Satışlar"),
        ("ism manufacturing pmi", "ISM İmalat PMI"),
        ("ism services pmi", "ISM Hizmet PMI"),
        ("jolts job openings", "JOLTS Açık İş Sayısı"),
        ("adp non-farm employment change", "ADP Özel Sektör İstihdamı"),
        ("consumer confidence", "Tüketici Güveni"),
        ("crude oil inventories", "Ham Petrol Stokları"),
        ("natural gas storage", "Doğal Gaz Stokları"),
        ("wasde report", "USDA WASDE Tarım Raporu"),
    )
    for needle, tr_name in names:
        if needle in low:
            suffix = ""
            if " m/m" in low: suffix = " · aylık"
            elif " y/y" in low: suffix = " · yıllık"
            return tr_name + suffix
    return raw


@app.get("/api/economic-calendar")
def economic_calendar(request: Request, force: int = 0):
    """USD odaklı haftalık ekonomik takvim; faiz kararları küresel olarak dahil edilir."""
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    now = time.time()
    with ECON_CALENDAR_LOCK:
        cached = dict(ECON_CALENDAR_CACHE.get("data") or {})
        if not force and cached and now - float(ECON_CALENDAR_CACHE.get("at", 0)) < 900:
            return cached
    try:
        r = requests.get(ECON_CALENDAR_URL, timeout=20, headers={
            "User-Agent": "Mozilla/5.0 (PerpRadarTerminal/4.0; economic-calendar)",
            "Accept": "application/json,text/plain,*/*",
        })
        r.raise_for_status()
        payload = r.json()
        if not isinstance(payload, list):
            raise ValueError("Takvim biçimi geçersiz")
        weekdays = ["PAZARTESİ", "SALI", "ÇARŞAMBA", "PERŞEMBE", "CUMA", "CUMARTESİ", "PAZAR"]
        months = ["", "OCAK", "ŞUBAT", "MART", "NİSAN", "MAYIS", "HAZİRAN", "TEMMUZ", "AĞUSTOS", "EYLÜL", "EKİM", "KASIM", "ARALIK"]
        impact_score = {"High": 30, "Medium": 20, "Low": 10, "Holiday": 0}
        impact_tr = {"High": "YÜKSEK", "Medium": "ORTA", "Low": "DÜŞÜK", "Holiday": "TATİL"}
        rows = []
        for item in payload:
            title = str(item.get("title") or "").strip()
            country = str(item.get("country") or "").upper().strip()
            impact = str(item.get("impact") or "Low").title()
            category, category_key, base_priority = _economic_category(title)
            global_rate = category_key == "rate" and impact in {"High", "Medium"}
            if country != "USD" and not global_rate:
                continue
            if impact == "Holiday" or not item.get("date"):
                continue
            try:
                event_dt = datetime.fromisoformat(str(item["date"]).replace("Z", "+00:00")).astimezone(TR_TZ)
            except Exception:
                continue
            ts = int(event_dt.timestamp())
            rows.append({
                "id": f"{country}-{ts}-{abs(hash(title)) % 100000}",
                "title": _economic_tr_title(title), "original_title": title,
                "country": country, "category": category, "category_key": category_key,
                "impact": impact_tr.get(impact, impact.upper()), "impact_key": impact.lower(),
                "priority": base_priority + impact_score.get(impact, 0),
                "ts": ts, "iso": event_dt.isoformat(), "time": event_dt.strftime("%H:%M"),
                "day_key": event_dt.strftime("%Y-%m-%d"),
                "day": f"{weekdays[event_dt.weekday()]}, {event_dt.day} {months[event_dt.month]}",
                "actual": str(item.get("actual") or ""),
                "forecast": str(item.get("forecast") or ""),
                "previous": str(item.get("previous") or ""),
                "is_past": ts < int(now),
            })
        rows.sort(key=lambda x: (x["ts"], -x["priority"]))
        future = [x for x in rows if x["ts"] >= int(now)]
        future_critical = [x for x in future if x["impact_key"] == "high"]
        future_rates = [x for x in future if x["category_key"] == "rate"]
        data = {
            "ok": True, "events": rows,
            "next": (future_critical or future or [None])[0],
            "next_rate": (future_rates or [None])[0],
            "updated_at": datetime.now(TR_TZ).strftime("%d.%m.%Y %H:%M"),
            "timezone": "Europe/Istanbul (UTC+3)",
            "source": "Fair Economy haftalık takvim akışı",
            "counts": {
                "all": len(rows), "high": sum(x["impact_key"] == "high" for x in rows),
                "rate": sum(x["category_key"] == "rate" for x in rows),
                "agriculture": sum(x["category_key"] == "agriculture" for x in rows),
            },
        }
        with ECON_CALENDAR_LOCK:
            ECON_CALENDAR_CACHE.update({"at": now, "data": data})
        return data
    except Exception as e:
        if cached:
            cached.update({"ok": True, "stale": True, "msg": str(e)[:120]})
            return cached
        return {"ok": False, "events": [], "msg": f"Ekonomik takvim alınamadı: {str(e)[:140]}",
                "timezone": "Europe/Istanbul (UTC+3)"}

@app.post("/api/economic-calendar/broadcast")
async def economic_calendar_broadcast(request: Request):
    """Panelde seçilen tek ekonomik olayı Telegram hedeflerine gönderir."""
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    if not CFG.get("bot_token") or not CFG.get("chat_id"):
        return {"ok": False, "msg": "Bot Token / Chat ID boş."}
    body = await request.json()
    event_id = str(body.get("id") or "").strip()
    if not event_id:
        return {"ok": False, "msg": "Gönderilecek veri seçilmedi."}
    with ECON_CALENDAR_LOCK:
        calendar_data = dict(ECON_CALENDAR_CACHE.get("data") or {})
    if not calendar_data.get("events"):
        loaded = economic_calendar(request)
        if isinstance(loaded, dict):
            calendar_data = loaded
    event = next((x for x in calendar_data.get("events", []) if str(x.get("id")) == event_id), None)
    if not event:
        return {"ok": False, "msg": "Takvim kaydı yenilendi; sayfayı tazeleyip tekrar dene."}
    icon = "🏦" if event.get("category_key") == "rate" else ("🔥" if event.get("impact_key") == "high" else "📊")
    actual = event.get("actual") or "—"
    forecast = event.get("forecast") or "—"
    previous = event.get("previous") or "—"
    html = (f"📅 <b>PERPRADAR EKONOMİK TAKVİM</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"{icon} <b>{esc(event.get('title', 'Ekonomik veri'))}</b>\n"
            f"🗓 <b>{esc(event.get('day', '—'))} · {esc(event.get('time', '—'))}</b> TSİ\n"
            f"⚠️ Önem: <b>{esc(event.get('impact', '—'))}</b>\n"
            f"🏷 {esc(event.get('category', 'ABD VERİSİ'))}\n\n"
            f"Gerçek: <b>{esc(actual)}</b>\n"
            f"Beklenti: <b>{esc(forecast)}</b>\n"
            f"Önceki: <b>{esc(previous)}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<i>Saat Türkiye saatidir (UTC+3). Yatırım tavsiyesi değildir.</i>")
    session = requests.Session()
    targets = [x.strip() for x in str(CFG.get("chat_id", "")).split(",") if x.strip()]
    sent, fails = 0, []
    for chat_id in targets:
        try:
            response = session.post(
                f"https://api.telegram.org/bot{CFG['bot_token']}/sendMessage",
                json={"chat_id": chat_id, "text": html, "parse_mode": "HTML",
                      "disable_web_page_preview": True}, timeout=15)
            result = response.json()
            if result.get("ok"): sent += 1
            else: fails.append(str(result.get("description", "?"))[:60])
        except Exception as exc:
            fails.append(str(exc)[:60])
    if sent == 0:
        return {"ok": False, "msg": "Gönderilemedi: " + "; ".join(fails)}
    return {"ok": True, "msg": f"Takvim verisi {sent} Telegram hedefine gönderildi."}

@app.get("/api/terminal/markets")
def terminal_markets(request: Request):
    """Sinyal motorundan bağımsız Altın/FX + BTC/ETH terminal fiyat akışı."""
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    now = time.time()
    with TERMINAL_MARKET_LOCK:
        if now - float(TERMINAL_MARKET_CACHE.get("at", 0)) < 25 and TERMINAL_MARKET_CACHE.get("data"):
            return TERMINAL_MARKET_CACHE["data"]
    try:
        active = bool(ENGINE and ENGINE.is_alive() and not ENGINE.stop_flag.is_set())
        macro = ((ENGINE.market or {}).get("macro", {}) if active else {})
        if not macro.get("assets"):
            macro = Engine(dict(CFG)).get_macro_snapshot()
        s = requests.Session(); s.headers.update({"User-Agent": "Mozilla/5.0 (PerpRadarTerminal/3.0)"})
        crypto = {}
        for symbol, key in (("BTCUSDT", "btc"), ("ETHUSDT", "eth")):
            t = s.get(f"{FAPI}/fapi/v1/ticker/24hr", params={"symbol": symbol}, timeout=12).json()
            crypto[key] = [float(t.get("lastPrice", 0) or 0),
                           float(t.get("priceChangePercent", 0) or 0)]
        data = {"ok": True, "time": datetime.now(TR_TZ).strftime("%H:%M:%S"),
                "macro": macro, **crypto}
        with TERMINAL_MARKET_LOCK:
            TERMINAL_MARKET_CACHE.update({"at": now, "data": data})
        return data
    except Exception as e:
        with TERMINAL_MARKET_LOCK:
            stale = dict(TERMINAL_MARKET_CACHE.get("data") or {})
        if stale:
            stale.update({"ok": True, "stale": True, "msg": str(e)[:100]}); return stale
        return {"ok": False, "msg": f"Terminal piyasa verisi alınamadı: {str(e)[:120]}"}
@app.get("/api/terminal/chart")
def terminal_chart(request: Request, asset: str = "BTCUSDT", tf: str = "1h"):
    """Terminal ana grafiği: kripto vadeli mumları veya altın/döviz bileşik spot mumları."""
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    asset = str(asset).upper().strip(); tf = str(tf).lower().strip()
    if tf not in {"5m", "15m", "1h", "4h", "1d"}:
        return {"ok": False, "msg": "Geçersiz grafik periyodu."}
    if len(asset) > 24 or not asset.replace("_", "").isalnum():
        return {"ok": False, "msg": "Geçersiz varlık."}
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (PerpRadarTerminal/3.0)"})
    def fetch(base, symbol):
        url = (f"{SPOT_API}/api/v3/klines" if base == "spot"
               else f"{FAPI}/fapi/v1/klines")
        r = session.get(url, params={"symbol": symbol, "interval": tf, "limit": 260}, timeout=15)
        r.raise_for_status(); data = r.json()
        if not isinstance(data, list) or len(data) < 5:
            raise ValueError("Yetersiz mum verisi")
        return data
    try:
        source = "Binance USDⓈ-M Futures"; label = asset.replace("USDT", " / USDT")
        if asset == "USDTRY":
            rows = fetch("spot", "USDTTRY"); source = "Binance Spot · USDT/TRY piyasa vekili"; label = "Dolar / TL"
            candles = [{"time": int(k[0])//1000, "open": float(k[1]), "high": float(k[2]),
                        "low": float(k[3]), "close": float(k[4]), "volume": float(k[5])} for k in rows]
        elif asset in {"EURTRY", "XAUTRY"}:
            first_symbol = "EURUSDT" if asset == "EURTRY" else "PAXGUSDT"
            left = fetch("spot", first_symbol); right = fetch("spot", "USDTTRY")
            rmap = {int(k[0]): k for k in right}; scale = 1.0 if asset == "EURTRY" else 31.1034768
            candles = []
            for a in left:
                b = rmap.get(int(a[0]))
                if not b: continue
                candles.append({"time": int(a[0])//1000,
                    "open": float(a[1])*float(b[1])/scale,
                    "high": float(a[2])*float(b[2])/scale,
                    "low": float(a[3])*float(b[3])/scale,
                    "close": float(a[4])*float(b[4])/scale,
                    "volume": float(a[5])})
            if asset == "EURTRY":
                source = "Binance Spot · EUR/USDT × USDT/TRY"; label = "Euro / TL"
            else:
                source = "Binance Spot · PAXG altın vekili / gram"; label = "Gram Altın"
        else:
            if not asset.endswith("USDT"):
                return {"ok": False, "msg": "Kripto grafiği için USDT paritesi gerekli."}
            rows = fetch("futures", asset)
            candles = [{"time": int(k[0])//1000, "open": float(k[1]), "high": float(k[2]),
                        "low": float(k[3]), "close": float(k[4]), "volume": float(k[5])} for k in rows]
        if len(candles) < 5: raise ValueError("Eşleşen mum verisi yetersiz")
        first = candles[0]["close"]; last = candles[-1]["close"]
        return {"ok": True, "asset": asset, "label": label, "tf": tf,
                "source": source, "candles": candles,
                "stats": {"last": last, "change": round((last-first)/first*100, 3),
                          "high": max(x["high"] for x in candles[-24:]),
                          "low": min(x["low"] for x in candles[-24:]),
                          "volume": sum(x["volume"] for x in candles[-24:])}}
    except Exception as e:
        return {"ok": False, "msg": f"Grafik verisi alınamadı: {str(e)[:120]}"}
@app.get("/api/analyze")
def analyze_ep(request: Request, symbol: str, tf: str = "15m"):
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    tf = str(tf).lower().strip()
    if tf not in {"5m", "15m", "1h", "4h"}:
        return {"ok": False, "msg": "Geçersiz periyot. 5dk, 15dk, 1s veya 4s seç."}
    try:
        s = requests.Session()
        r = s.get(f"{FAPI}/fapi/v1/klines",
                  params={"symbol": symbol.upper(), "interval": tf, "limit": 300},
                  timeout=15)
        r.raise_for_status(); kl = r.json()
        funding = None
        try:
            p = s.get(f"{FAPI}/fapi/v1/premiumIndex",
                      params={"symbol": symbol.upper()}, timeout=10).json()
            if p.get("lastFundingRate") is not None:
                funding = float(p["lastFundingRate"])
        except Exception: pass
        a = analyze_market(CFG, kl, funding)
        if a is None: return {"ok": False, "msg": "Yeterli mum verisi yok."}
        candles = [{"time": int(k[0])//1000, "open": float(k[1]), "high": float(k[2]),
                    "low": float(k[3]), "close": float(k[4])} for k in kl]
        closes = [float(k[4]) for k in kl]
        def eline(p_):
            arr = ema(closes, p_)
            return [{"time": int(kl[i][0])//1000, "value": v}
                    for i, v in enumerate(arr) if v is not None]
        return {"ok": True, "sym": symbol.upper(), "tf": tf, "candles": candles,
                "ema20": eline(20), "ema50": eline(50), "ema200": eline(200),
                "levels": {"entry": a["entry"], "sl": a["sl"], "tps": a["tps"]},
                "info": {"side": a["side"], "score": a["score"],
                         "price": fp(a["price"]),
                         "rsi": (round(a["rsi"], 1) if a["rsi"] is not None else None),
                         "vol": round(a["vol_ratio"], 2),
                         "fund": (round(a["funding"]*100, 4)
                                  if a["funding"] is not None else None),
                         "fires": a["fires"], "blockers": a["blockers"],
                         "sl_pct": round(a["sl_pct"], 2),
                         "headline": a["headline"], "counts": a["counts"],
                         "resistance": fp(a["resistance"]), "support": fp(a["support"]),
                         "market_mode": a.get("market_mode", "transition"),
                         "adx": (round(a["adx"], 1) if a.get("adx") is not None else None),
                         "required_score": a.get("required_score", CFG["score_threshold"]),
                         "indicators": a["indicators"],
                         "pros": [{"t": t, "w": w} for t, w in a["pros"]],
                         "cons": [{"t": t, "w": w} for t, w in a["cons"]]}}
    except Exception as e:
        return {"ok": False, "msg": str(e)[:120]}

@app.get("/api/symbols")
def list_symbols(request: Request):
    """Otomatik tamamlama için geçerli USDT-margin PERPETUAL sözleşme listesi (hacimle).
    Sadece bizim botun taradığı türü döndürür — coin-margin, delivery, USDC vb. hariç.
    Böylece kullanıcı yanlış kontrat seçemez."""
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    try:
        info = requests.get(f"{FAPI}/fapi/v1/exchangeInfo", timeout=15).json()
        perps = {s["symbol"] for s in info.get("symbols", [])
                 if s.get("contractType") == "PERPETUAL"
                 and s.get("quoteAsset") == "USDT" and s.get("status") == "TRADING"}
        tick = requests.get(f"{FAPI}/fapi/v1/ticker/24hr", timeout=15).json()
        rows = []
        for t in tick:
            if t["symbol"] in perps:
                rows.append({"sym": t["symbol"],
                             "vol": float(t.get("quoteVolume", 0)),
                             "chg": float(t.get("priceChangePercent", 0))})
        rows.sort(key=lambda x: -x["vol"])
        return {"ok": True, "symbols": rows}
    except Exception as e:
        return {"ok": False, "msg": str(e)[:100], "symbols": []}

@app.get("/api/verify")
def verify_symbol(request: Request, symbol: str):
    """Sembol Binance Futures'ta gerçekten var mı, TRADING durumunda mı doğrular.
    Sahte/kopya coin koruması: aynı isimle açılan farklı kontratları eler çünkü
    Binance Futures'ta sembol adı benzersizdir ve resmi listedir."""
    sym = symbol.upper().strip()
    try:
        info = requests.get(f"{FAPI}/fapi/v1/exchangeInfo", timeout=15).json()
        match = None
        for s in info.get("symbols", []):
            if s["symbol"] == sym:
                match = s; break
        if not match:
            return {"ok": True, "valid": False,
                    "msg": f"'{sym}' Binance Futures'ta bulunamadı. "
                           f"Sembol adını kontrol et (örn. BTCUSDT)."}
        status = match.get("status")
        ctype = match.get("contractType")
        if status != "TRADING":
            return {"ok": True, "valid": False,
                    "msg": f"'{sym}' mevcut ama şu an işleme kapalı (durum: {status}). "
                           f"Delisting sürecinde olabilir — dikkat."}
        if ctype != "PERPETUAL":
            return {"ok": True, "valid": False,
                    "msg": f"'{sym}' bir PERPETUAL sözleşme değil ({ctype})."}
        # ek güven: hacim bilgisi
        vol = None
        try:
            t = requests.get(f"{FAPI}/fapi/v1/ticker/24hr",
                             params={"symbol": sym}, timeout=10).json()
            vol = float(t.get("quoteVolume", 0))
        except Exception: pass
        return {"ok": True, "valid": True,
                "base": match.get("baseAsset"), "quote": match.get("quoteAsset"),
                "onboard": match.get("onboardDate"),
                "volume_24h": vol,
                "low_volume": (vol is not None and vol < 1_000_000),
                "msg": "Geçerli Binance Futures sözleşmesi."}
    except Exception as e:
        return {"ok": False, "valid": None, "msg": f"Doğrulama hatası: {str(e)[:80]}"}

@app.post("/api/trade/close")
async def trade_close(request: Request):
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    if not ENGINE: return {"ok": False, "msg": "Motor kapalı."}
    body = await request.json()
    sym = str(body.get("symbol") or body.get("sym") or "").upper()
    if ENGINE.force_close(sym):
        return {"ok": True, "msg": f"{sym} kapatıldı."}
    return {"ok": False, "msg": f"{sym} açık işlemlerde yok."}

@app.post("/api/trade/cleanup")
def trade_cleanup(request: Request):
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    if not ENGINE: return {"ok": False, "msg": "Motor kapalı."}
    n = ENGINE.cleanup_stale(max_age_hours=4)
    if n: return {"ok": True, "msg": f"{n} bayat işlem temizlendi."}
    return {"ok": True, "msg": "Temizlenecek bayat işlem yok — hepsi ya taze ya canlı."}

@app.post("/api/signal/manual")
async def signal_manual(request: Request):
    """Elle seçilen coin için tek-TF işlem sinyali üretip gruba gönderir.
    Kaldırılamaz uyarı damgası içerir."""
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    if not CFG["bot_token"] or not CFG["chat_id"]:
        return {"ok": False, "msg": "Bot Token / Chat ID boş — Ayarlardan gir."}
    body = await request.json()
    sym = str(body.get("symbol") or body.get("sym") or "").upper()
    tf = body.get("tf", "15m")
    if not sym:
        return {"ok": False, "msg": "Coin belirtilmedi."}
    # sahte/kopya coin koruması — Binance Futures'ta gerçek mi?
    try:
        info = requests.get(f"{FAPI}/fapi/v1/exchangeInfo", timeout=15).json()
        valid = any(s["symbol"] == sym and s.get("status") == "TRADING"
                    and s.get("contractType") == "PERPETUAL"
                    for s in info.get("symbols", []))
        if not valid:
            return {"ok": False,
                    "msg": f"'{sym}' Binance Futures'ta geçerli bir işlem çifti değil. "
                           f"Sahte/kopya coin olabilir — sinyal üretilmedi."}
    except Exception:
        pass  # doğrulama yapılamazsa yine de dene (ağ hatası engel olmasın)
    try:
        s = requests.Session()
        s.headers.update({"User-Agent": "Mozilla/5.0 (PerpRadarTerminal/2.0)"})
        kl = s.get(f"{FAPI}/fapi/v1/klines",
                   params={"symbol": sym, "interval": tf, "limit": 220},
                   timeout=15).json()
        if not isinstance(kl, list) or len(kl) < 60:
            return {"ok": False, "msg": f"{sym} için veri alınamadı — coin adı doğru mu?"}
        funding = None
        try:
            p = s.get(f"{FAPI}/fapi/v1/premiumIndex",
                      params={"symbol": sym}, timeout=10).json()
            if p.get("lastFundingRate") is not None:
                funding = float(p["lastFundingRate"])
        except Exception: pass
        a = analyze_market(CFG, kl, funding)
        if a is None:
            return {"ok": False, "msg": "Analiz üretilemedi."}
        emo = "🟢" if a["side"] == "LONG" else "🔴"
        tf_label = {"15m": "15dk", "1h": "1sa", "4h": "4sa"}.get(tf, tf)
        # gerekçe: en güçlü 3 lehte faktör
        pros = a["pros"][:4]
        gerekce = "\n".join(f"   • {t}" for t, w in pros)
        tps = "\n".join(f"   TP{i+1}: <code>{fp(t)}</code>"
                        for i, t in enumerate(a["tps"][:5]))
        now = datetime.now(TR_TZ).strftime("%d %b %Y · %H:%M")
        html = (f"{emo} <b>{sym} · {a['side']}</b> ({tf_label})\n"
                f"<i>{now}</i>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"📊 Skor: <b>{a['score']}/100</b>\n"
                f"Giriş: <code>{fp(a['entry'])}</code>\n"
                f"Stop: <code>{fp(a['sl'])}</code> (%{a['sl_pct']:.2f})\n"
                f"{tps}\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"<b>Neden bu sinyal?</b>\n{gerekce}\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"⚠️ <b>Bu bir işlem emri DEĞİLDİR.</b> Otomatik sistem çıktısıdır ve "
                f"sistem test aşamasındadır. Sinyaller olasılıktır — çoğu stop olabilir. "
                f"Kaldıraçlı işlem yüksek risklidir; kararın ve sorumluluğun tamamen sana aittir. "
                f"Sonuçlar (kâr/zarar) kanalda şeffafça paylaşılır. Yatırım tavsiyesi değildir.")
        html = build_analysis_message(sym, tf_label, a)
        targets = [t.strip() for t in str(CFG["chat_id"]).split(",") if t.strip()]
        sent, fails = 0, []
        for cid in targets:
            try:
                rr = s.post(f"https://api.telegram.org/bot{CFG['bot_token']}/sendMessage",
                            json={"chat_id": cid, "text": html, "parse_mode": "HTML",
                                  "disable_web_page_preview": True}, timeout=15)
                if rr.json().get("ok"): sent += 1
                else: fails.append(str(rr.json().get("description", "?"))[:50])
            except Exception as e2:
                fails.append(str(e2)[:50])
        if sent == 0:
            return {"ok": False, "msg": "Gönderilemedi: " + "; ".join(fails)}
        # Manuel sinyal de takibe girsin — sistemin actigi islemler gibi izlenir
        try:
            if ENGINE:
                if sym in ENGINE.state["open"]:
                    ENGINE.log(f"{sym}: manuel sinyal gonderildi, zaten acik islem var.")
                else:
                    oi_chg, _ = ENGINE.get_oi(sym)
                    lbl, bias, _n = ENGINE.oi_read(a["side"], 0.0, oi_chg)
                    a["oi_chg"] = oi_chg; a["oi_label"] = lbl; a["oi_bias"] = bias
                    ENGINE.open_trade(sym, a)
                    ENGINE.state["open"][sym]["manual"] = True
                    ENGINE.save_state()
                    ENGINE.log(f"MANUEL SİNYAL {a['side']} {sym} skor={a['score']} — takibe alındı")
        except Exception as e:
            try: ENGINE.log(f"manuel takip hatasi: {e}")
            except Exception: pass
        return {"ok": True, "msg": f"{sym} {a['side']} sinyali {sent} hedefe gönderildi."}
    except Exception as e:
        return {"ok": False, "msg": str(e)[:120]}

@app.post("/api/analyze/send")
async def analyze_send(request: Request):
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    if not CFG["bot_token"] or not CFG["chat_id"]:
        return {"ok": False,
                "msg": "Bot Token / Chat ID boş — Ayarlar sekmesinden girip kaydet."}
    body = await request.json()
    sym = str(body.get("symbol") or body.get("sym") or "").upper()
    if not sym:
        return {"ok": False, "msg": "Coin belirtilmedi."}
    try:
        s = requests.Session()
        s.headers.update({"User-Agent": "Mozilla/5.0 (PerpRadarTerminal/2.0)"})

        # üç zaman dilimini paralel çek
        mtf = {}
        price = None; ch24 = None
        for tf_key, tf_val in [("15m", "15m"), ("1h", "1h"), ("4h", "4h")]:
            try:
                kl = s.get(f"{FAPI}/fapi/v1/klines",
                           params={"symbol": sym, "interval": tf_val, "limit": 220},
                           timeout=15).json()
                if isinstance(kl, list) and len(kl) >= 60:
                    a = analyze_market(CFG, kl, None)
                    if a:
                        mtf[tf_key] = a
                        if price is None:
                            price = float(kl[-1][4])
                    # 4s fib
                    if tf_key == "4h":
                        mtf["_fibs"] = fib_levels(kl, 200)
            except Exception as e:
                print(f"MTF {tf_key} hata: {e}")

        if not mtf:
            return {"ok": False, "msg": f"{sym} için veri alınamadı — coin adı doğru mu?"}

        # 24s değişim
        try:
            t = s.get(f"{FAPI}/fapi/v1/ticker/24hr",
                      params={"symbol": sym}, timeout=10).json()
            ch24 = float(t.get("priceChangePercent", 0)) or None
            if price is None:
                price = float(t.get("lastPrice", 0))
        except Exception: pass

        html = build_pro_analysis_message(sym, mtf, price, ch24)
        targets = [t.strip() for t in str(CFG["chat_id"]).split(",") if t.strip()]
        sent, fails = 0, []
        for cid in targets:
            try:
                rr = s.post(f"https://api.telegram.org/bot{CFG['bot_token']}/sendMessage",
                            json={"chat_id": cid, "text": html, "parse_mode": "HTML",
                                  "disable_web_page_preview": True}, timeout=15)
                jj = rr.json()
                if jj.get("ok"): sent += 1
                else: fails.append(f"{cid}: {str(jj.get('description', '?'))[:60]}")
            except Exception as e2:
                fails.append(f"{cid}: {str(e2)[:60]}")
        if sent == 0:
            return {"ok": False,
                    "msg": "Gönderilemedi — " + ("; ".join(fails) or "hedef yok")}
        msg = f"{sym} çoklu zaman analizi {sent} hedefe gönderildi."
        if fails: msg += " (başarısız: " + "; ".join(fails) + ")"
        return {"ok": True, "msg": msg}
    except Exception as e:
        return {"ok": False, "msg": str(e)[:120]}

@app.post("/api/signals/broadcast")
async def signals_broadcast(request: Request):
    """Seçilen sinyalleri tek profesyonel mesaj olarak gruba yayınlar."""
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    if not CFG["bot_token"] or not CFG["chat_id"]:
        return {"ok": False, "msg": "Bot Token / Chat ID boş."}
    if not ENGINE:
        return {"ok": False, "msg": "Motor kapalı."}
    body = await request.json()
    picks = body.get("symbols", [])
    if not picks:
        return {"ok": False, "msg": "Sinyal seçilmedi."}
    # sigbuf'tan eşleşenleri al (son 40)
    matched = []
    for s in list(ENGINE.sigbuf):
        if s["sym"] in picks and s not in matched:
            matched.append(s)
    if not matched:
        return {"ok": False, "msg": "Seçilen sinyaller bulunamadı."}
    now = datetime.now(TR_TZ).strftime("%d %b %Y · %H:%M")
    lines = [f"📡 <b>PerpRadar — Sinyal Bülteni</b>",
             f"<i>{now}</i>", "━━━━━━━━━━━━━━━━━━━━"]
    for i, s in enumerate(matched, 1):
        emo = "🟢" if s["side"] == "LONG" else "🔴"
        lines.append(f"\n<b>{i}. {emo} {s['sym']} · {s['side']}</b>")
        lines.append(f"   Skor: <b>{s['score']}/100</b> · "
                     f"Giriş: <code>{s['entry']}</code> · Stop: <code>{s['sl']}</code>")
        lines.append(f"   Durum: {s['status']} · Zaman: {s['time']}")
    lines.append("\n━━━━━━━━━━━━━━━━━━━━")
    lines.append(f"<b>{len(matched)}</b> sinyal · <i>Araştırma amaçlıdır, yatırım tavsiyesi değildir.</i>")
    html = "\n".join(lines)
    s = requests.Session()
    targets = [t.strip() for t in str(CFG["chat_id"]).split(",") if t.strip()]
    sent, fails = 0, []
    for cid in targets:
        try:
            rr = s.post(f"https://api.telegram.org/bot{CFG['bot_token']}/sendMessage",
                        json={"chat_id": cid, "text": html, "parse_mode": "HTML",
                              "disable_web_page_preview": True}, timeout=15)
            if rr.json().get("ok"): sent += 1
            else: fails.append(rr.json().get("description", "?")[:50])
        except Exception as e:
            fails.append(str(e)[:50])
    if sent == 0:
        return {"ok": False, "msg": "Gönderilemedi: "+"; ".join(fails)}
    return {"ok": True, "msg": f"{len(matched)} sinyal, {sent} hedefe gönderildi."}

@app.post("/api/journal/reset")
def journal_reset(request: Request):
    """Karneyi ARŞİVLER ve sıfırlar — silmez.

    Neden var: sistem temelden değiştiğinde (skor formülü, zaman dilimi,
    stop mantığı) eski işlemleri yenilerle aynı torbada saymak ölçümü bozar.
    Yeni bir dönem başlatmak metodolojik olarak doğrudur.

    Neden SİLMEZ: kaybettiğin kaydı yok etmek bu işte kendini kandırmanın
    ilk adımıdır. Eski karne diske yazılır, istendiğinde okunabilir.
    """
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    if not ENGINE:
        return {"ok": False, "msg": "Motor kapalı."}
    j = list(ENGINE.state.get("journal", []))
    st = dict(ENGINE.state.get("stats", {}))
    if not j:
        return {"ok": False, "msg": "Karne zaten boş."}

    damga = datetime.now(TR_TZ).strftime("%Y%m%d_%H%M")
    dosya = f"karne_arsiv_{damga}.json"
    try:
        with open(dosya, "w", encoding="utf-8") as f:
            json.dump({"arsivlendi": datetime.now(TR_TZ).isoformat(),
                       "islem_sayisi": len(j), "stats": st, "journal": j},
                      f, ensure_ascii=False, indent=1)
    except Exception as e:
        return {"ok": False, "msg": f"Arşivlenemedi, sıfırlama yapılmadı: {e}"}

    ENGINE.state["journal"] = []
    ENGINE.state["stats"] = {"total": 0, "sl": 0, "be": 0,
                             "tp_hits": [0]*5, "net_r": 0.0}
    ENGINE.state["donem_basi"] = datetime.now(TR_TZ).strftime("%d.%m.%Y %H:%M")
    ENGINE.save_state()
    ENGINE.log(f"KARNE SIFIRLANDI — {len(j)} işlem {dosya} dosyasına arşivlendi.")
    return {"ok": True,
            "msg": f"{len(j)} işlem arşivlendi ({dosya}). Yeni dönem başladı."}


@app.get("/api/journal")
def journal(request: Request):
    """Kapanan islemlerin ham kaydi (karne)."""
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    rows = (ENGINE.state.get("journal", []) if ENGINE else [])
    return {"ok": True, "count": len(rows), "rows": rows[::-1],
            "donem_basi": (ENGINE.state.get("donem_basi", "") if ENGINE else "")}


@app.get("/api/journal.txt", response_class=PlainTextResponse)
def journal_txt(request: Request):
    """Karneyi duz metin olarak dondurur — not defterinde acilir."""
    if not _auth(request):
        return PlainTextResponse("Yetki yok — panel şifresi gerekli.", status_code=401)
    rows = (ENGINE.state.get("journal", []) if ENGINE else [])
    if not rows:
        return "PERPRADAR KARNE\n\nHenüz kapanan işlem kaydı yok."
    net = sum(float(r.get("r", 0)) for r in rows)
    win = sum(1 for r in rows if float(r.get("r", 0)) > 0)
    loss = sum(1 for r in rows if float(r.get("r", 0)) < 0)
    be = len(rows) - win - loss
    avg = net/len(rows) if rows else 0
    L = []
    L.append("=" * 92)
    L.append("PERPRADAR — KARNE")
    L.append(datetime.now(TR_TZ).strftime("Çıktı tarihi: %d.%m.%Y %H:%M"))
    L.append("=" * 92)
    L.append("")
    L.append(f"Kapanan işlem : {len(rows)}")
    L.append(f"Net sonuç     : {net:+.2f}R")
    L.append(f"İşlem başına  : {avg:+.2f}R")
    L.append(f"Dağılım       : {win} kâr · {loss} zarar · {be} başabaş "
             f"(isabet %{round(win/len(rows)*100) if rows else 0})")
    sysr = [r for r in rows if r.get("kaynak") != "MANUEL"]
    manr = [r for r in rows if r.get("kaynak") == "MANUEL"]
    if manr:
        L.append("")
        L.append(f"  Sistem sinyali : {len(sysr):>3} işlem · "
                 f"{sum(float(r.get('r',0)) for r in sysr):+.2f}R")
        L.append(f"  Manuel seçim   : {len(manr):>3} işlem · "
                 f"{sum(float(r.get('r',0)) for r in manr):+.2f}R")
    L.append("")
    L.append("-" * 92)
    hdr = (f"{'KAPANIŞ':<17}{'COIN':<13}{'YÖN':<7}{'KAYNAK':<8}{'SKOR':>5}{'BTC':>5}"
           f"{'OI':>8}{'SÜRE':>9}{'R':>8}  SONUÇ")
    L.append(hdr)
    L.append("-" * 92)
    for r in rows:
        sd = int(r.get("sure_dk") or 0)
        sure = f"{sd//60}s{sd%60:02d}d" if sd >= 60 else f"{sd}dk"
        b = r.get("btc15", "")
        btc = "YUK" if b == 1 else ("ASG" if b == -1 else "—")
        oiu = r.get("oi_uyum") or ""
        oit = ("uyum" if oiu == "uyumlu" else ("TERS" if oiu == "ters" else "—"))
        L.append(f"{str(r.get('kapanis','')):<17}{str(r.get('coin','')):<13}"
                 f"{str(r.get('yon','')):<7}{str(r.get('kaynak','SİSTEM')):<8}"
                 f"{str(r.get('skor') or '—'):>5}{btc:>5}"
                 f"{oit:>8}{sure:>9}{float(r.get('r',0)):>+8.2f}  {r.get('sonuc','')}")
    L.append("-" * 92)
    L.append("")
    L.append("R = tek işlemde riske edilen birim (giriş ile ilk stop arası mesafe).")
    L.append("Her hedefte pozisyonun 1/5'i kapanır; TP1 sonrası stop girişe çekilir.")
    return "\n".join(L)


@app.get("/api/journal.csv")
def journal_csv(request: Request):
    """Karneyi CSV olarak indir — Excel'de acilir, analiz edilebilir."""
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    rows = (ENGINE.state.get("journal", []) if ENGINE else [])
    cols = ["acilis", "kapanis", "sure_dk", "coin", "yon", "kaynak", "giris", "stop",
            "skor", "tf", "btc15", "btc1h", "oi", "oi_durum", "oi_uyum",
            "sonuc", "tp_sayisi", "r"]
    baslik = ["Acilis", "Kapanis", "Sure(dk)", "Coin", "Yon", "Kaynak", "Giris", "Stop",
              "Skor", "TF", "BTC15dk", "BTC1sa", "OI%", "OI durum", "OI uyum",
              "Sonuc", "TP", "R"]
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow(baslik)
    for r in rows[::-1]:
        w.writerow([r.get(c, "") for c in cols])
    data = "\ufeff" + out.getvalue()
    fname = f"perpradar_karne_{datetime.now(TR_TZ).strftime('%Y%m%d')}.csv"
    return Response(content=data, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@app.post("/api/news/broadcast")
async def news_broadcast(request: Request):
    """Panelden secilen tek bir haber basligini gruba yayinlar."""
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    if not CFG["bot_token"] or not CFG["chat_id"]:
        return {"ok": False, "msg": "Bot Token / Chat ID boş."}
    body = await request.json()
    link = (body.get("link") or "").strip()
    if not link:
        return {"ok": False, "msg": "Haber seçilmedi."}
    row = None
    if ENGINE:
        for n in list(ENGINE.newsbuf):
            if n.get("link") == link:
                row = n; break
    if row is None:
        row = {"src": body.get("src", "Kaynak"), "title": body.get("title", ""),
               "link": link, "listing": False}
    if not row.get("title"):
        return {"ok": False, "msg": "Haber bulunamadı."}
    icon = "🚀" if row.get("listing") else "📰"
    tag = " <b>· LISTELEME</b>" if row.get("listing") else ""
    html = (f"{icon} <b>{esc(row['src'])}</b>{tag}\n"
            f"{esc(row['title'])}\n{row['link']}")
    s = requests.Session()
    targets = [t.strip() for t in str(CFG["chat_id"]).split(",") if t.strip()]
    sent, fails = 0, []
    for cid in targets:
        try:
            rr = s.post(f"https://api.telegram.org/bot{CFG['bot_token']}/sendMessage",
                        json={"chat_id": cid, "text": html, "parse_mode": "HTML",
                              "disable_web_page_preview": False}, timeout=15)
            if rr.json().get("ok"): sent += 1
            else: fails.append(str(rr.json().get("description", "?"))[:50])
        except Exception as e:
            fails.append(str(e)[:50])
    if sent == 0:
        return {"ok": False, "msg": "Gönderilemedi: " + "; ".join(fails)}
    return {"ok": True, "msg": f"Haber {sent} hedefe gönderildi."}


@app.post("/api/trades/broadcast")
async def trades_broadcast(request: Request):
    """Su an acik olan islemlerin durumunu tek mesaj halinde gruba yayinlar."""
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    if not CFG["bot_token"] or not CFG["chat_id"]:
        return {"ok": False, "msg": "Bot Token / Chat ID boş."}
    if not ENGINE:
        return {"ok": False, "msg": "Motor kapalı."}
    opens = dict(ENGINE.state["open"])
    if not opens:
        return {"ok": False, "msg": "Açık işlem yok."}
    now = datetime.now(TR_TZ).strftime("%d %b %Y · %H:%M")
    lines = ["📊 <b>PerpRadar — Açık İşlem Durumu</b>",
             f"<i>{now}</i>", "━━━━━━━━━━━━━━━━━━━━"]
    for i, (sym, t) in enumerate(opens.items(), 1):
        emo = "🟢" if t["side"] == "LONG" else "🔴"
        hit = sum(1 for x in t.get("tp_hit", []) if x)
        durum = (f"TP{hit} alındı · stop girişte (risksiz)" if t.get("be")
                 else "takipte")
        r = _live_r(t)
        rtxt = ("—" if r is None else (("+" if r > 0 else "") + f"{r}R"))
        lines.append(f"\n<b>{i}. {emo} {sym} · {t['side']}</b>")
        lines.append(f"   Giriş: <code>{fp(t['entry'])}</code> · "
                     f"Stop: <code>{fp(t['entry'] if t.get('be') else t['sl'])}</code>")
        if t.get("last"):
            lines.append(f"   Anlık: <code>{fp(t['last'])}</code> · Durum: {rtxt}")
        lines.append(f"   {durum} · Süre: {_age_str(t)}")
    lines.append("\n━━━━━━━━━━━━━━━━━━━━")
    lines.append(f"<b>{len(opens)}</b> açık işlem · <i>Araştırma amaçlıdır, yatırım tavsiyesi değildir.</i>")
    html = "\n".join(lines)
    s = requests.Session()
    targets = [t.strip() for t in str(CFG["chat_id"]).split(",") if t.strip()]
    sent, fails = 0, []
    for cid in targets:
        try:
            rr = s.post(f"https://api.telegram.org/bot{CFG['bot_token']}/sendMessage",
                        json={"chat_id": cid, "text": html, "parse_mode": "HTML",
                              "disable_web_page_preview": True}, timeout=15)
            if rr.json().get("ok"): sent += 1
            else: fails.append(rr.json().get("description", "?")[:50])
        except Exception as e:
            fails.append(str(e)[:50])
    if sent == 0:
        return {"ok": False, "msg": "Gönderilemedi: " + "; ".join(fails)}
    return {"ok": True, "msg": f"{len(opens)} açık işlem, {sent} hedefe gönderildi."}


@app.post("/api/listings/broadcast")
async def listings_broadcast(request: Request):
    """Seçilen listeleme/delisting duyurularını tek mesaj olarak gruba yayınlar."""
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    if not CFG["bot_token"] or not CFG["chat_id"]:
        return {"ok": False, "msg": "Bot Token / Chat ID boş."}
    if not ENGINE:
        return {"ok": False, "msg": "Motor kapalı."}
    body = await request.json()
    keys = body.get("keys", [])
    if not keys:
        return {"ok": False, "msg": "Duyuru seçilmedi."}
    matched = []
    for x in list(ENGINE.listingbuf):
        xk = x.get("_key") or x.get("pair") or (x.get("exchange", "")+x.get("title", ""))
        if xk in keys and x not in matched:
            matched.append(x)
    if not matched:
        return {"ok": False, "msg": "Seçilen duyurular bulunamadı."}
    now = datetime.now(TR_TZ).strftime("%d %b %Y · %H:%M")
    lines = ["📡 <b>PerpRadar — Listeleme Bülteni</b>", f"<i>{now}</i>",
             "━━━━━━━━━━━━━━━━━━━━"]
    for i, x in enumerate(matched, 1):
        isUp = x.get("exchange") == "Upbit"
        isDel = x.get("action") == "DELISTING"
        icon = "🔴" if isDel else "🚨" if isUp else "🟢"
        title = x.get("title") or f"{x.get('name', x.get('symbol', ''))} — {x.get('pair', '')}"
        lines.append(f"\n<b>{i}. {icon} {x.get('exchange', '')} · "
                     f"{x.get('action', '')}</b>"
                     f"{(' · '+x['symbol']) if x.get('symbol') else ''}")
        lines.append(f"   {esc(title)}")
        if x.get("link"): lines.append(f"   {x['link']}")
    lines.append("\n━━━━━━━━━━━━━━━━━━━━")
    lines.append("<i>⚠️ Yatırım tavsiyesi değildir. Listeleme pump'ları "
                 "çok hızlı ve yüksek risklidir.</i>")
    html = "\n".join(lines)
    s = requests.Session()
    targets = [t.strip() for t in str(CFG["chat_id"]).split(",") if t.strip()]
    sent, fails = 0, []
    for cid in targets:
        try:
            rr = s.post(f"https://api.telegram.org/bot{CFG['bot_token']}/sendMessage",
                        json={"chat_id": cid, "text": html, "parse_mode": "HTML",
                              "disable_web_page_preview": True}, timeout=15)
            if rr.json().get("ok"): sent += 1
            else: fails.append(rr.json().get("description", "?")[:50])
        except Exception as e:
            fails.append(str(e)[:50])
    if sent == 0:
        return {"ok": False, "msg": "Gönderilemedi: "+"; ".join(fails)}
    return {"ok": True, "msg": f"{len(matched)} duyuru, {sent} hedefe gönderildi."}

@app.post("/api/rsi/send")
def rsi_send(request: Request):
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    if not (ENGINE and ENGINE.last_rsi):
        return {"ok": False, "msg": "Henüz RSI verisi yok — motoru başlat, ilk turu bekle."}
    threading.Thread(target=ENGINE.rsi_report, daemon=True).start()
    return {"ok": True, "msg": "RSI Radar gönderiliyor."}

@app.get("/api/coininfo")
def coin_info(request: Request, symbol: str):
    """Coin'in Binance kontratı, CoinGecko market datası ve o coine özel haberler."""
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    sym = symbol.upper()
    base = sym.replace("USDT", "").replace("BUSD", "").replace("USDC", "")
    if base.startswith("1000"): base = base[4:]
    result = {"symbol": sym, "base": base}
    s = requests.Session()
    s.headers.update({"User-Agent": "Mozilla/5.0 (PerpRadar/2.0)"})

    # Binance kontrat bilgisi
    try:
        info = s.get(f"{FAPI}/fapi/v1/exchangeInfo", timeout=15).json()
        for x in info.get("symbols", []):
            if x["symbol"] == sym:
                result["contract"] = {
                    "status": x.get("status"),
                    "contract_type": x.get("contractType"),
                    "base_asset": x.get("baseAsset"),
                    "quote_asset": x.get("quoteAsset"),
                    "onboard_ts": x.get("onboardDate"),
                    "delivery_ts": x.get("deliveryDate"),
                    "max_lev": None}
                for flt in x.get("filters", []):
                    if flt.get("filterType") == "MAX_NUM_ORDERS": pass
                break
    except Exception as e:
        result["contract_err"] = str(e)[:80]

    # 24s market özeti
    try:
        t = s.get(f"{FAPI}/fapi/v1/ticker/24hr", params={"symbol": sym}, timeout=10).json()
        if isinstance(t, dict):
            result["ticker"] = {
                "last": float(t.get("lastPrice", 0) or 0),
                "change_pct": float(t.get("priceChangePercent", 0) or 0),
                "high_24h": float(t.get("highPrice", 0) or 0),
                "low_24h": float(t.get("lowPrice", 0) or 0),
                "volume_24h": float(t.get("volume", 0) or 0),
                "quote_volume_24h": float(t.get("quoteVolume", 0) or 0),
                "trades_24h": int(t.get("count", 0) or 0)}
    except Exception: pass

    # funding + open interest
    try:
        p = s.get(f"{FAPI}/fapi/v1/premiumIndex", params={"symbol": sym}, timeout=10).json()
        if isinstance(p, dict):
            fr = p.get("lastFundingRate")
            result["funding_pct"] = float(fr)*100 if fr is not None else None
            result["mark_price"] = float(p.get("markPrice", 0) or 0)
    except Exception: pass
    try:
        oi = s.get(f"{FAPI}/fapi/v1/openInterest", params={"symbol": sym}, timeout=10).json()
        if isinstance(oi, dict) and oi.get("openInterest"):
            result["open_interest"] = float(oi["openInterest"])
    except Exception: pass

    # CoinGecko market datası (proje bilgisi + market cap)
    try:
        # önce id ara
        srch = s.get("https://api.coingecko.com/api/v3/search",
                     params={"query": base}, timeout=15).json()
        coin_id = None
        for c in srch.get("coins", [])[:5]:
            if c.get("symbol", "").upper() == base:
                coin_id = c.get("id"); break
        if not coin_id and srch.get("coins"):
            coin_id = srch["coins"][0].get("id")
        if coin_id:
            g = s.get(f"https://api.coingecko.com/api/v3/coins/{coin_id}",
                      params={"localization": "false", "tickers": "false",
                              "market_data": "true", "community_data": "false",
                              "developer_data": "false"}, timeout=15).json()
            md = g.get("market_data", {})
            result["gecko"] = {
                "name": g.get("name"),
                "categories": [c for c in g.get("categories", []) if c][:4],
                "genesis_date": g.get("genesis_date"),
                "market_cap_rank": g.get("market_cap_rank"),
                "market_cap": (md.get("market_cap") or {}).get("usd"),
                "circulating": md.get("circulating_supply"),
                "total_supply": md.get("total_supply"),
                "max_supply": md.get("max_supply"),
                "change_7d": (md.get("price_change_percentage_7d")),
                "change_30d": (md.get("price_change_percentage_30d")),
                "ath": (md.get("ath") or {}).get("usd"),
                "ath_change": (md.get("ath_change_percentage") or {}).get("usd"),
                "atl": (md.get("atl") or {}).get("usd"),
                "homepage": ((g.get("links") or {}).get("homepage") or [""])[0],
                "twitter": (g.get("links") or {}).get("twitter_screen_name"),
                "explorers": [x for x in ((g.get("links") or {}).get("blockchain_site") or [])
                              if x][:2]}
    except Exception as e:
        result["gecko_err"] = str(e)[:80]

    # o coine özel haberler — RSS başlıklarını filtrele
    news = []
    keywords = [base.lower(), (result.get("gecko", {}) or {}).get("name", "").lower()]
    keywords = [k for k in keywords if k and len(k) >= 3]
    if keywords:
        for name, url in RSS_FEEDS[:4]:  # ilk 4 kaynak yeter
            try:
                r = s.get(url, timeout=12)
                root = ET.fromstring(r.content)
                for item in root.iter("item"):
                    t = (item.findtext("title") or "").strip()
                    lk = (item.findtext("link") or "").strip()
                    pub = (item.findtext("pubDate") or "").strip()
                    if not t or not lk: continue
                    tl = t.lower()
                    if any(k in tl for k in keywords):
                        news.append({"src": name, "title": t, "link": lk, "pub": pub[:16]})
                        if len(news) >= 6: break
                if len(news) >= 6: break
            except Exception: continue
    result["news"] = news
    return result

@app.get("/api/config")
def get_config(request: Request):
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    c = dict(CFG)
    for secret_key in ("bot_token", "panel_key"):
        c[secret_key] = SECRET_MASK if c.get(secret_key) else ""
    c["report_hours"] = ",".join(str(x) for x in c["report_hours"])
    c["tp_r_mults"] = ",".join(str(x) for x in c["tp_r_mults"])
    return c

@app.post("/api/config")
async def set_config(request: Request):
    if not _auth(request): return JSONResponse({"err": "auth"}, status_code=401)
    global CFG
    body = await request.json()
    c = dict(CFG)
    try:
        for k, v in body.items():
            if k not in DEFAULTS: continue
            if k in ("bot_token", "chat_id", "timeframe", "panel_key", "allowed_sides"):
                incoming = str(v).strip()
                if k in ("bot_token", "panel_key") and incoming == SECRET_MASK:
                    continue
                c[k] = incoming
            elif k == "report_hours":
                c[k] = [int(x) for x in str(v).replace(" ", "").split(",") if x != ""]
            elif k == "tp_r_mults":
                c[k] = [float(x) for x in str(v).replace(" ", "").split(",") if x != ""]
            elif k in ("sl_atr_mult", "min_sl_pct", "max_sl_pct", "btc_pause_pct",
                       "vol_confirm", "swing_buffer_atr", "smart_stop_min_vol",
                       "max_entry_chase_pct", "max_entry_pullback_pct"):
                c[k] = float(str(v).replace(",", "."))
            else:
                c[k] = int(float(str(v).replace(",", ".")))
        c["sl_atr_mult"] = min(6.0, max(1.0, c["sl_atr_mult"]))
        c["min_sl_pct"] = min(6.0, max(0.3, c["min_sl_pct"]))
        c["max_sl_pct"] = min(12.0, max(c["min_sl_pct"], c["max_sl_pct"]))
        CFG = c; save_config(c)
        return {"ok": True, "msg": "Kaydedildi. Motor yeniden başlatılınca uygulanır."}
    except Exception as e:
        return {"ok": False, "msg": f"Ayar okunamadı: {e}"}

# ============================ ARAYÜZ ============================
PAGE = """<!DOCTYPE html>
<html lang="tr"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" href="__LOGO_MARK__">
<title>PerpRadar Terminal</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<script src="https://s3.tradingview.com/tv.js"></script>
<link href="https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700&family=Space+Grotesk:wght@500;700&family=JetBrains+Mono:wght@400;600;700&display=swap" rel="stylesheet">
<script src="https://unpkg.com/lightweight-charts@4.1.3/dist/lightweight-charts.standalone.production.js"></script>
<style>
@font-face{
  font-family:'Garet';
  src:url('/assets/fonts/Garet-Book.ttf') format('truetype');
  font-weight:400;
  font-style:normal;
  font-display:swap;
}
:root{
  --bg:#101010;--panel:#181818;--panel2:#202020;--line:#303030;
  --text:#FFFFFF;--mut:#B8B8B8;--long:#FFFFFF;--short:#888888;
  --warn:#FFFFFF;--blue:#FFFFFF;--radius:14px;
  --accent:#D0D0D0;
}
*{box-sizing:border-box;margin:0;padding:0}
body{background:radial-gradient(900px 420px at 18% -10%,rgba(232,232,232,.09),transparent 52%),var(--bg);color:var(--text);font-family:'Garet',Poppins,system-ui,sans-serif;font-size:14px;overflow-x:hidden}
.mono{font-family:'JetBrains Mono',monospace}
.disp{font-family:'Space Grotesk',sans-serif}
#shell{display:flex;min-height:100vh;background:radial-gradient(600px 420px at 0 100%,rgba(140,140,140,.17),transparent 60%),var(--bg)}
/* ---- terminal rayı ---- */
#topnav{display:flex;align-items:center;flex-direction:column;gap:16px;width:86px;height:100vh;padding:14px 10px;
  background:rgba(14,14,14,.92);border-right:1px solid rgba(255,255,255,.075);backdrop-filter:blur(18px);
  position:sticky;top:0;align-self:flex-start;z-index:50}
#brand{display:flex;align-items:center;justify-content:center;width:54px;height:54px;flex:none;padding:0;
  background:linear-gradient(145deg,rgba(232,232,232,.2),rgba(232,232,232,.04));border:1px solid rgba(232,232,232,.34);
  border-radius:17px;box-shadow:0 8px 22px rgba(0,0,0,.28),inset 0 1px 0 rgba(255,255,255,.09)}
#brand:before{content:'P';font-family:'Space Grotesk';font-weight:700;font-size:24px;color:var(--long);letter-spacing:-2px}
#lmark,.brand-kicker{display:none}
#navbar{display:flex;align-items:center;flex-direction:column;gap:7px;overflow:visible;flex:none;width:100%;padding:0;
  background:transparent;border:0;border-radius:0;scrollbar-width:none}
#navbar::-webkit-scrollbar{display:none}
.nav{display:flex;align-items:center;justify-content:center;gap:0;width:54px;height:48px;padding:0;
  color:var(--mut);cursor:pointer;font-weight:600;user-select:none;white-space:nowrap;
  border:0;border-radius:14px;flex:none;font-size:12.5px;position:relative;
  transition:color .16s ease,background .16s ease,box-shadow .16s ease,transform .16s ease}
.nav svg{width:17px;height:17px;flex:none;fill:none;stroke:currentColor;
  stroke-width:1.55;stroke-linecap:round;stroke-linejoin:round;opacity:.9}
.nav.on svg{opacity:1}
.nav span{position:absolute;left:66px;top:50%;transform:translateY(-50%) translateX(-4px);z-index:2;padding:7px 10px;
  background:#242424;border:1px solid #3A3A3A;border-radius:8px;color:var(--text);font-size:11px;opacity:0;pointer-events:none;
  box-shadow:0 8px 22px rgba(0,0,0,.3);transition:opacity .14s ease,transform .14s ease}
.nav:hover{color:var(--text);background:rgba(255,255,255,.06);transform:translateX(1px)}
.nav:hover span{opacity:1;transform:translateY(-50%) translateX(0)}
.nav.on{color:#121212;background:var(--long);box-shadow:0 7px 20px rgba(232,232,232,.18)}
/* ---- topbar ---- */
#main{flex:1;display:flex;flex-direction:column;min-width:0;max-width:calc(100vw - 86px)}
#top{display:flex;align-items:center;gap:10px;margin:12px 16px 0;padding:9px 12px;
  border:1px solid rgba(255,255,255,.075);border-radius:16px;background:rgba(27,27,27,.88);box-shadow:inset 0 1px 0 rgba(255,255,255,.025);flex-wrap:wrap}
#status{display:flex;align-items:center;gap:8px;font-weight:600;font-size:14px}
#dot{width:9px;height:9px;border-radius:50%;background:var(--short)}
#dot.on{background:var(--long);box-shadow:0 0 8px var(--long)}
.quick-search{position:relative;display:flex;align-items:center;gap:8px;min-width:200px;max-width:340px;flex:1;padding:0 11px;height:36px;
  background:#171717;border:1px solid #2F2F2F;border-radius:10px}.quick-search svg{width:15px;height:15px;color:var(--mut);fill:none;stroke:currentColor;stroke-width:1.7}
.quick-search input{width:100%;padding:0;border:0;background:transparent;color:var(--text);font-family:Poppins;font-size:11.5px}.quick-search input:focus{outline:0}
.pill{font-size:12px;padding:3px 10px;border-radius:20px;border:1px solid var(--line);
  color:var(--mut);white-space:nowrap}
.pill.warn{color:var(--warn);border-color:rgba(232,232,232,.4)}
#top .sp{flex:1}
button{font-family:Poppins,sans-serif;font-weight:600;font-size:13px;border:0;border-radius:10px;
  padding:9px 18px;cursor:pointer;color:#101010;background:var(--blue)}
button.go{background:rgba(232,232,232,.15);color:var(--long);
  border:1px solid rgba(232,232,232,.35)}
button.halt{background:rgba(128,128,128,.12);color:var(--short);
  border:1px solid rgba(128,128,128,.3)}
button:disabled{opacity:.4;cursor:default}
button.ghost{background:transparent;color:var(--mut);border:1px solid var(--line)}
button.ghost:hover{color:var(--text);border-color:var(--blue)}
button.ghost.spin{color:var(--long);border-color:rgba(232,232,232,.4)}
@media(max-width:900px){
  #shell{display:flex;flex-direction:column}
  #topnav{flex-direction:row;width:100%;height:auto;min-height:62px;padding:7px 10px;gap:9px;border-right:0;border-bottom:1px solid rgba(255,255,255,.075);overflow:hidden}
  #brand{width:42px;height:42px;border-radius:13px}#brand:before{font-size:20px}
  #navbar{flex-direction:row;gap:4px;width:auto;overflow-x:auto;flex:1}.nav{width:auto;height:40px;padding:0 9px;border-radius:10px}.nav span{position:static;transform:none;opacity:1;pointer-events:auto;padding:0;background:transparent;border:0;box-shadow:none;color:inherit;font-size:11px}.nav:hover span{transform:none}
  #main{max-width:none;width:100%}
  #top{margin:9px 10px 0;padding:9px 10px;gap:8px}
  .quick-search{order:5;min-width:100%;max-width:none}
  #top button{padding:8px 13px;font-size:12px}
  .cards{grid-template-columns:repeat(auto-fit,minmax(130px,1fr))}
  table{font-size:12px}
  .box{overflow-x:auto}
  #chartwrap{width:100%;max-width:100%}
  .grid2{grid-template-columns:1fr}
}
/* ---- content ---- */
#content{padding:20px 22px;overflow-y:auto;flex:1}
.page{display:none}.page.on{display:block}
.dashboard-head{display:flex;align-items:flex-end;justify-content:space-between;gap:18px;
  padding:20px 22px;margin-bottom:18px;border:1px solid var(--line);border-radius:14px;
  background:linear-gradient(118deg,rgba(232,232,232,.10),rgba(232,232,232,.035) 48%,rgba(24,24,24,.9) 78%);
  position:relative;overflow:hidden}
.dashboard-head:after{content:'';position:absolute;width:260px;height:260px;right:-105px;top:-145px;
  border:1px solid rgba(232,232,232,.20);border-radius:50%;box-shadow:0 0 0 26px rgba(232,232,232,.035),0 0 0 52px rgba(232,232,232,.025)}
.eyebrow{font-family:'JetBrains Mono';font-size:10px;letter-spacing:1.4px;color:var(--long);font-weight:700}
.dashboard-head h1{font-family:'Space Grotesk';font-size:25px;line-height:1.1;letter-spacing:-.5px;margin-top:6px}
.dashboard-head p{max-width:580px;color:var(--mut);font-size:12.5px;line-height:1.6;margin-top:7px}
.hero-legend{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end;position:relative;z-index:1}
.hero-legend span{font-family:'JetBrains Mono';font-size:10px;padding:6px 9px;border:1px solid var(--line);
  color:var(--mut);border-radius:999px;background:rgba(18,18,18,.55)}
.hero-legend b{color:var(--text);font-weight:600}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));
  gap:12px;margin-bottom:18px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);
  padding:14px 16px;box-shadow:0 8px 20px rgba(0,0,0,.08);transition:transform .16s ease,border-color .16s ease}
.card:hover{transform:translateY(-2px);border-color:#3a3a3a}
.card .k{font-size:12px;color:var(--mut);letter-spacing:.6px;text-transform:uppercase}
.card .v{font-family:'JetBrains Mono';font-size:27px;font-weight:700;margin-top:5px}
.v.pos{color:var(--long)}.v.neg{color:var(--short)}
.gate{font-family:'JetBrains Mono';font-size:12px;padding:5px 10px;border-radius:6px;
  background:var(--panel2);color:var(--text);border:1px solid var(--line)}
.gate b{color:var(--mut);font-weight:500;margin-right:6px}
.gate.g-ok{border-color:rgba(232,232,232,.3);color:var(--long)}
.gate.g-bad{border-color:rgba(128,128,128,.35);color:var(--short)}
.gate.g-warn{border-color:rgba(232,232,232,.35);color:var(--warn)}
.grid2{display:grid;grid-template-columns:1.4fr 1fr;gap:14px}
@media(max-width:900px){#content{padding:14px 12px}}

.box{background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);
  overflow:hidden}
.box h3{font-family:'Space Grotesk';font-size:14px;letter-spacing:.4px;
  padding:12px 16px;border-bottom:1px solid var(--line);color:var(--mut)}
table{width:100%;border-collapse:collapse;font-size:14px}
th{font-size:12px;color:var(--mut);text-align:left;padding:9px 14px;font-weight:500;
  border-bottom:1px solid var(--line)}
td{padding:10px 14px;border-bottom:1px solid rgba(43,43,43,.55)}
tr:last-child td{border-bottom:0}
.L{color:var(--long);font-weight:600}.S{color:var(--short);font-weight:600}
.W{color:var(--warn)}
.feed{max-height:420px;overflow-y:auto}

/* ---- işlem detay penceresi ---- */
#tmodal{position:fixed;inset:0;z-index:60;display:none;align-items:center;
  justify-content:center;padding:18px;background:rgba(0,0,0,.72)}
#tmodal.on{display:flex}
.tmbox{background:var(--panel);border:1px solid var(--line);border-radius:16px;
  width:100%;max-width:560px;max-height:88vh;overflow-y:auto}
.tmhead{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;
  padding:18px 20px;border-bottom:1px solid var(--line);position:sticky;top:0;
  background:var(--panel);z-index:2}
.tmhead h4{font-family:'JetBrains Mono';font-size:18px;font-weight:600;letter-spacing:.4px}
.tmhead .sub{font-size:11px;color:var(--mut);margin-top:5px}
.tmclose{background:transparent;border:1px solid var(--line);color:var(--mut);
  font-size:15px;width:30px;height:30px;border-radius:8px;cursor:pointer;flex:none}
.tmclose:hover{color:var(--text);border-color:var(--short)}
.tmbody{padding:18px 20px;display:flex;flex-direction:column;gap:18px}
.tmgrid{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}
.tmi{background:var(--panel2);border:1px solid var(--line);border-radius:10px;padding:11px 13px}
.tmi b{display:block;font-size:10px;color:var(--mut);letter-spacing:.6px;font-weight:500;
  text-transform:uppercase;margin-bottom:5px}
.tmi span{font-family:'JetBrains Mono';font-size:14px}
.tmtp{display:flex;align-items:center;justify-content:space-between;gap:10px;
  padding:9px 12px;border-radius:8px;border:1px solid var(--line);margin-bottom:7px}
.tmtp.hit{border-color:rgba(232,232,232,.35);background:rgba(232,232,232,.07)}
.tmtp em{font-style:normal;font-size:11px;color:var(--mut)}
.tmtp.hit em{color:var(--long)}
.tmtp span{font-family:'JetBrains Mono';font-size:13px}
.tmsec h5{font-family:'Space Grotesk';font-size:11px;letter-spacing:.6px;color:var(--mut);
  text-transform:uppercase;margin-bottom:10px;font-weight:600}
.tmfoot{display:flex;gap:9px;padding:16px 20px;border-top:1px solid var(--line);
  position:sticky;bottom:0;background:var(--panel)}
.tmfoot button{flex:1;font-size:12px;padding:9px}
@media(max-width:600px){.tmgrid{grid-template-columns:1fr 1fr}.tmbox{max-height:92vh}}

/* ---- performans ızgarası ---- */
.perfgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(104px,1fr));gap:9px;
  padding:14px}
.pcell{border-radius:9px;padding:12px 10px;text-align:center;border:1px solid var(--line);
  background:var(--panel2)}
.pcell .pv{font-family:'JetBrains Mono';font-size:19px;font-weight:700;line-height:1}
.pcell .pk{font-size:11px;color:var(--mut);margin-top:6px;letter-spacing:.3px}
.pcell .pn{font-size:10px;color:var(--mut);margin-top:3px;opacity:.75}
.pcell.up{background:rgba(232,232,232,.10);border-color:rgba(232,232,232,.3)}
.pcell.up .pv{color:var(--long)}
.pcell.dn{background:rgba(128,128,128,.10);border-color:rgba(128,128,128,.3)}
.pcell.dn .pv{color:var(--short)}
.pcell.zero .pv{color:var(--mut)}

/* ---- karne sayfası ---- */
.kstats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;
  margin-bottom:14px}
.kcard{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.kcard b{display:block;font-size:11px;color:var(--mut);letter-spacing:.7px;font-weight:500;
  text-transform:uppercase;margin-bottom:6px}
.kcard span{font-family:'JetBrains Mono';font-size:25px;font-weight:600;line-height:1}
.kcard em{display:block;font-style:normal;font-size:11px;color:var(--mut);margin-top:5px}
.kbreak{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px;
  padding:14px;border-bottom:1px solid var(--line)}
.kb{background:var(--panel2);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.kb h4{font-family:'Space Grotesk';font-size:11px;letter-spacing:.6px;color:var(--mut);
  font-weight:600;margin-bottom:9px;text-transform:uppercase}
.kb .kbrow{display:flex;justify-content:space-between;gap:10px;font-size:13px;padding:3px 0}
.kb .kbrow span{font-family:'JetBrains Mono'}
@media(max-width:900px){.kstats{grid-template-columns:1fr 1fr}.kcard span{font-size:19px}}

/* ---- açık işlemler: liste ---- */
.tlist{width:100%}
.thead{display:grid;grid-template-columns:3px minmax(118px,1.3fr) 66px minmax(88px,1fr)
  minmax(88px,1fr) minmax(88px,1fr) minmax(126px,1.2fr) 102px 66px;gap:10px;
  padding:11px 16px 11px 13px;border-bottom:1px solid var(--line);
  font-size:11px;letter-spacing:.9px;color:var(--mut);text-transform:uppercase}
.trow{display:grid;grid-template-columns:3px minmax(118px,1.3fr) 66px minmax(88px,1fr)
  minmax(88px,1fr) minmax(88px,1fr) minmax(126px,1.2fr) 102px 66px;gap:10px;
  align-items:center;padding:12px 16px 12px 13px;
  border-bottom:1px solid rgba(43,43,43,.55);cursor:pointer;
  transition:background .13s ease}
.trow:hover{background:var(--panel2)}
.trow:last-child{border-bottom:0}
.tbar{width:3px;height:34px;border-radius:2px;background:var(--line)}
.tbar.up{background:var(--long)}
.tbar.dn{background:var(--short)}
.t-sym{font-family:'JetBrains Mono';font-size:14.5px;font-weight:700;letter-spacing:.2px;
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.t-age{font-size:11px;color:var(--mut);margin-top:3px}
.t-man{font-size:9px;font-weight:700;letter-spacing:.6px;color:var(--blue);margin-left:6px}
.t-side{font-size:11px;font-weight:700;letter-spacing:.8px;padding:3px 0;border-radius:4px;
  text-align:center;display:block}
.t-side.LONG{color:var(--long);background:rgba(232,232,232,.12)}
.t-side.SHORT{color:var(--short);background:rgba(128,128,128,.12)}
.t-num{font-family:'JetBrains Mono';font-size:14px;overflow:hidden;text-overflow:ellipsis}
.t-sub{font-size:11px;color:var(--mut);margin-top:3px;letter-spacing:.2px}
.t-sub.be{color:var(--long)}
.t-sub.ok{color:var(--long)}
.t-sub.bad{color:var(--short)}
.t-prog{display:flex;flex-direction:column;gap:6px;min-width:0}
.t-rail{height:5px;background:var(--line);border-radius:3px;position:relative;overflow:hidden}
.t-rail i{position:absolute;left:0;top:0;bottom:0;border-radius:3px;background:var(--long)}
.t-rail span{position:absolute;top:0;bottom:0;width:1px;background:var(--bg);opacity:.85}
.t-tp{font-size:11.5px;color:var(--mut);white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis}
.t-tp b{color:var(--long);font-weight:700}
.t-res{text-align:right}
.t-pct{font-family:'JetBrains Mono';font-size:17px;font-weight:700;line-height:1}
.t-r{font-family:'JetBrains Mono';font-size:12px;color:var(--mut);margin-top:4px}
.closetr{background:transparent;border:1px solid var(--line);color:var(--short);
  font-size:11px;padding:5px 10px;border-radius:6px;cursor:pointer;font-weight:600}
.closetr:hover{border-color:var(--short);background:rgba(128,128,128,.08)}
.tr-empty{padding:28px 18px;color:var(--mut);font-size:13px;text-align:center}
@media(max-width:1050px){
  .thead{display:none}
  .trow{grid-template-columns:3px 1fr auto;gap:8px 12px;padding:14px 14px 14px 11px;
    align-items:start}
  .trow>.t-prog,.trow>.tcell{grid-column:2 / -1}
  .tbar{grid-row:1 / span 6}
  .t-res{text-align:left}
  .tcell-row{display:flex;gap:16px;flex-wrap:wrap}
}
.srcbar{display:flex;gap:7px;padding:11px 14px;overflow-x:auto;position:sticky;top:0;
  z-index:3;background:var(--panel);border-bottom:1px solid var(--line);
  scrollbar-width:none}
.srcbar::-webkit-scrollbar{display:none}
.srcchip{flex:none;font-size:11px;padding:5px 11px;border-radius:20px;cursor:pointer;
  border:1px solid var(--line);color:var(--mut);white-space:nowrap;user-select:none;
  transition:border-color .15s,color .15s}
.srcchip:hover{color:var(--text);border-color:var(--blue)}
.srcchip.on{color:var(--bg);background:var(--text);border-color:var(--text);font-weight:600}
.srcchip i{font-family:'JetBrains Mono';font-style:normal;opacity:.65;margin-left:3px}
.catbar{display:flex;gap:6px;padding:9px 14px;overflow-x:auto;background:var(--panel2);
  border-bottom:1px solid var(--line);scrollbar-width:none}
.catbar::-webkit-scrollbar{display:none}
.catchip{flex:none;font-size:11px;padding:4px 10px;border-radius:6px;cursor:pointer;
  border:1px solid transparent;color:var(--mut);white-space:nowrap;user-select:none}
.catchip:hover{color:var(--text)}
.catchip.on{color:var(--long);border-color:rgba(232,232,232,.35);
  background:rgba(232,232,232,.08)}
.catchip i{font-family:'JetBrains Mono';font-style:normal;opacity:.6;margin-left:2px}
.newsrow{display:flex;align-items:flex-start;gap:8px}
.nwmain{flex:1;min-width:0;cursor:pointer}
.nwsend{flex:none;background:transparent;border:1px solid var(--line);color:var(--mut);
  font-size:12px;padding:4px 8px;border-radius:6px;cursor:pointer;line-height:1}
.nwsend:hover{border-color:var(--blue);color:var(--text)}
.newsrow{padding:10px 14px;border-bottom:1px solid rgba(43,43,43,.55);cursor:pointer}
.newsrow:hover{background:var(--panel2)}
.newsrow .src{font-size:12px;color:var(--mut)}
.newsrow .src.hot{color:var(--warn)}
.diag-head{display:flex;gap:8px;align-items:center;justify-content:space-between;padding:12px 14px;border-bottom:1px solid var(--line);flex-wrap:wrap}
.diag-section-title{padding:8px 14px;background:rgba(255,255,255,.025);border-bottom:1px solid var(--line);color:var(--mut);font:700 9px 'JetBrains Mono';letter-spacing:.7px}.diag-events{max-height:280px;overflow:auto;border-bottom:1px solid var(--line)}
.diag-summary{display:flex;gap:6px;flex-wrap:wrap}.diag-chip{padding:5px 8px;border:1px solid rgba(255,255,255,.09);border-radius:8px;background:rgba(255,255,255,.035);color:var(--mut);font:10px 'JetBrains Mono'}.diag-chip b{color:var(--text)}
.diag-search{width:230px!important;padding:7px 10px!important;font-size:11px!important}.diag-list{max-height:520px;overflow:auto}.diag-row{display:grid;grid-template-columns:110px 70px 58px 78px 70px minmax(260px,1fr);gap:10px;align-items:start;padding:10px 14px;border-bottom:1px solid rgba(255,255,255,.055);font-size:11px}.diag-row:hover{background:rgba(255,255,255,.025)}
.diag-sym{font:700 11px 'JetBrains Mono';color:var(--text)}.diag-val{font-family:'JetBrains Mono';color:var(--mut)}.diag-side.long{color:var(--long)}.diag-side.short{color:var(--short)}.diag-reasons{display:flex;gap:5px;flex-wrap:wrap}.diag-reason{padding:3px 6px;border-radius:6px;background:rgba(128,128,128,.09);border:1px solid rgba(128,128,128,.16);color:#C2C2C2;font-size:9.5px;line-height:1.35}.diag-reason.ok{background:rgba(232,232,232,.08);border-color:rgba(232,232,232,.2);color:var(--long)}
@media(max-width:800px){.diag-row{grid-template-columns:90px 55px 48px 1fr}.diag-row .diag-mode,.diag-row .diag-vol{display:none}.diag-reasons{grid-column:1/-1}.diag-search{width:100%!important}}
.obs-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin-bottom:14px}.obs-body{max-height:340px;overflow:auto}.obs-row{padding:9px 12px;border-bottom:1px solid rgba(255,255,255,.055);font-size:10.5px}.obs-row:last-child{border-bottom:0}.obs-top{display:flex;justify-content:space-between;gap:8px;align-items:center}.obs-name{font:700 10.5px 'JetBrains Mono';color:var(--text)}.obs-meta{color:var(--mut);margin-top:4px;line-height:1.45}.obs-badge{padding:3px 6px;border-radius:7px;border:1px solid var(--line);font:9px 'JetBrains Mono';white-space:nowrap}.obs-ok{color:var(--long);border-color:rgba(232,232,232,.28);background:rgba(232,232,232,.07)}.obs-warn{color:var(--warn);border-color:rgba(199,199,199,.28);background:rgba(199,199,199,.07)}.obs-bad{color:var(--short);border-color:rgba(128,128,128,.28);background:rgba(128,128,128,.07)}.obs-table{width:100%;border-collapse:collapse;font:10px 'JetBrains Mono'}.obs-table th,.obs-table td{padding:7px 9px;border-bottom:1px solid rgba(255,255,255,.055);text-align:right}.obs-table th:first-child,.obs-table td:first-child{text-align:left}.obs-table th{color:var(--mut);font-size:9px}@media(max-width:1000px){.obs-grid{grid-template-columns:1fr}}@media(min-width:1001px) and (max-width:1300px){.obs-grid{grid-template-columns:1fr 1fr}.obs-grid>.box:last-child{grid-column:1/-1}}.logbox{font-family:'JetBrains Mono';font-size:12.5px;color:var(--mut);
  padding:12px 16px;max-height:520px;overflow-y:auto;line-height:1.8;white-space:pre-wrap}
/* analiz */
.anbar{display:flex;gap:10px;margin-bottom:14px;flex-wrap:wrap;align-items:center}
.analysis-hero{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;margin-bottom:14px;
  padding:22px 24px;background:linear-gradient(118deg,rgba(232,232,232,.12),rgba(232,232,232,.035) 48%,var(--panel) 78%);
  border:1px solid rgba(232,232,232,.22);border-radius:18px;overflow:hidden}
.analysis-hero h2{font-family:'Space Grotesk';font-size:24px;letter-spacing:-.5px;margin:4px 0 7px}
.analysis-hero p{max-width:680px;color:var(--mut);font-size:12.5px;line-height:1.65;margin:0}
.tf-guide{display:flex;gap:7px;flex:none}.tf-guide span{display:flex;flex-direction:column;gap:2px;min-width:66px;
  padding:9px 11px;background:rgba(16,16,16,.48);border:1px solid var(--line);border-radius:10px;
  color:var(--mut);font-family:'JetBrains Mono';font-size:10px}.tf-guide b{color:var(--long);font-size:12px}
.analysis-controls{margin-bottom:14px;background:var(--panel);border:1px solid var(--line);border-radius:15px;
  padding:13px 15px;gap:12px;box-shadow:inset 0 1px 0 rgba(255,255,255,.025)}
.tf-switch{display:flex;gap:4px;padding:4px;background:var(--panel2);border:1px solid var(--line);border-radius:10px}
.tf-chip{height:30px;padding:0 9px;border:0;border-radius:7px;background:transparent;color:var(--mut);
  font-family:'JetBrains Mono';font-size:10.5px;font-weight:700;letter-spacing:.2px;box-shadow:none}
.tf-chip:hover{background:rgba(255,255,255,.06);color:var(--text)}
.tf-chip.on{background:var(--long);color:#111;box-shadow:0 3px 12px rgba(232,232,232,.15)}
.analysis-report h3{display:flex;align-items:center;justify-content:space-between}
.analysis-report h3 span{padding:4px 7px;border-radius:6px;background:rgba(232,232,232,.12);color:var(--long);
  font-family:'JetBrains Mono';font-size:10px;letter-spacing:.4px}
.analysis-empty{display:flex;flex-direction:column;gap:7px;padding:18px 3px;color:var(--mut);font-size:12px;line-height:1.6}
.analysis-empty b{font-family:'Space Grotesk';font-size:14px;color:var(--text)}
input,select{background:var(--panel);border:1px solid var(--line);color:var(--text);
  border-radius:8px;padding:9px 12px;font-family:'JetBrains Mono';font-size:13px;outline:0}
input:focus,select:focus{border-color:var(--blue)}
.acwrap{position:relative;display:inline-block}
.acbox{position:absolute;top:calc(100% + 4px);left:0;z-index:80;width:280px;max-height:300px;
  overflow-y:auto;background:var(--panel);border:1px solid var(--line);border-radius:8px;
  box-shadow:0 8px 24px rgba(0,0,0,.6);display:none}
.acbox.on{display:block}
.quick-search .acbox{top:calc(100% + 7px);left:0;width:100%;min-width:280px}
.acitem{display:flex;justify-content:space-between;align-items:center;padding:8px 12px;
  cursor:pointer;border-bottom:1px solid var(--line);font-family:'JetBrains Mono';font-size:12px}
.acitem:last-child{border-bottom:none}
.acitem:hover,.acitem.sel{background:var(--panel2)}
.acitem .sym{font-weight:600;color:var(--text)}
.acitem .meta{font-size:10px;color:var(--mut);text-align:right}
.acitem .meta .up{color:var(--long)}.acitem .meta .dn{color:var(--short)}
#chartbox{display:flex;flex-direction:column;gap:0}
#chtabs{display:flex;gap:6px;margin-bottom:10px}
.chtab{background:transparent;border:1px solid var(--line);color:var(--mut);
  font-size:12.5px;padding:7px 14px;border-radius:8px;font-weight:500}
.chtab:hover{color:var(--text)}
.chtab.on{color:var(--text);border-color:var(--blue);background:rgba(232,232,232,.10)}
#tvwrap{display:none;height:680px;background:var(--panel);border:1px solid var(--line);
  border-radius:var(--radius);overflow:hidden}
#tvwrap.on{display:block}
#tvchart{width:100%;height:100%}
@media(max-width:1000px){#tvwrap{height:440px}}
#chartwrap{height:680px;background:var(--panel);border:1px solid var(--line);
  border-radius:var(--radius);overflow:hidden;box-shadow:inset 0 1px 0 rgba(255,255,255,.025)}
.angrid{display:grid;grid-template-columns:1fr 360px;gap:14px}
@media(max-width:1000px){.angrid{grid-template-columns:1fr}#chartwrap{height:440px}}
.angrid #aninfo{max-height:680px}
#aninfo{padding:16px;overflow-y:auto;max-height:520px}
#aninfo .headline{font-family:'Space Grotesk';font-size:14px;line-height:1.5;
  padding:12px 14px;background:var(--panel2);border-radius:8px;margin-bottom:14px;
  border-left:3px solid var(--blue)}
#aninfo .verdict{display:flex;align-items:baseline;gap:12px;margin-bottom:4px}
#aninfo .verdict .side{font-family:'Space Grotesk';font-size:20px;font-weight:700}
#aninfo .verdict .score{font-family:'JetBrains Mono';font-size:26px;font-weight:700}
#aninfo .verdict .of{color:var(--mut);font-size:13px}
#aninfo .status{display:inline-block;padding:3px 10px;border-radius:20px;font-size:11px;
  font-weight:600;letter-spacing:.5px;margin-bottom:14px}
#aninfo .status.ok{background:rgba(232,232,232,.15);color:var(--long)}
#aninfo .status.wait{background:rgba(232,232,232,.15);color:var(--warn)}
#aninfo .tally{display:flex;gap:14px;font-family:'JetBrains Mono';font-size:12px;
  margin-bottom:16px;color:var(--mut)}
#aninfo .tally b{color:var(--text);font-weight:700}
#aninfo h4{font-family:'Space Grotesk';font-size:11px;letter-spacing:.8px;
  color:var(--mut);text-transform:uppercase;margin:18px 0 8px;padding-bottom:6px;
  border-bottom:1px solid var(--line)}
#aninfo .plan-grid{display:grid;grid-template-columns:70px 1fr;gap:6px 12px;
  font-family:'JetBrains Mono';font-size:12.5px}
#aninfo .plan-grid .lbl{color:var(--mut)}
#aninfo .ind{margin-bottom:10px;padding:10px 12px;background:var(--panel2);
  border-radius:6px;border-left:3px solid var(--line)}
#aninfo .ind.long{border-left-color:var(--long)}
#aninfo .ind.short{border-left-color:var(--short)}
#aninfo .ind.neutral{border-left-color:var(--mut)}
#aninfo .ind .row1{display:flex;justify-content:space-between;align-items:baseline;
  margin-bottom:3px}
#aninfo .ind .nm{font-weight:600;font-size:12.5px}
#aninfo .ind .cat{font-size:10px;color:var(--mut);text-transform:uppercase;letter-spacing:.5px}
#aninfo .ind .vl{font-family:'JetBrains Mono';font-size:12px;color:var(--text)}
#aninfo .ind .ex{font-size:11px;color:var(--mut);margin-top:4px;line-height:1.5}
/* görsel analiz bileşenleri */
.score-gauge{display:flex;align-items:center;gap:16px;margin-bottom:14px;
  padding:14px;background:var(--panel2);border-radius:10px}
.gauge-ring{position:relative;width:88px;height:88px;flex-shrink:0}
.gauge-ring svg{transform:rotate(-90deg)}
.gauge-ring .gnum{position:absolute;inset:0;display:flex;flex-direction:column;
  align-items:center;justify-content:center;font-family:'JetBrains Mono'}
.gauge-ring .gnum b{font-size:24px;font-weight:700;line-height:1}
.gauge-ring .gnum span{font-size:9px;color:var(--mut)}
.gauge-side{flex:1}
.gauge-side .gside{font-family:'Space Grotesk';font-size:22px;font-weight:700;line-height:1.1}
.gauge-side .gstat{display:inline-block;padding:3px 10px;border-radius:20px;
  font-size:10px;font-weight:600;letter-spacing:.5px;margin-top:6px}
.bal-bar{height:8px;border-radius:5px;overflow:hidden;display:flex;margin:10px 0 6px;
  background:var(--line)}
.bal-bar .bl{background:var(--long)}.bal-bar .bs{background:var(--short)}
.bal-bar .bn{background:var(--mut);opacity:.4}
.bal-legend{display:flex;justify-content:space-between;font-size:10px;
  font-family:'JetBrains Mono';color:var(--mut);margin-bottom:14px}
.ind .dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px}
.ind .dot.long{background:var(--long)}.ind .dot.short{background:var(--short)}
.ind .dot.neutral{background:var(--mut)}
@media(max-width:760px){.analysis-hero{padding:17px;align-items:flex-start;flex-direction:column;gap:14px}.analysis-hero h2{font-size:20px}.tf-guide{width:100%}.tf-guide span{flex:1}.analysis-controls{gap:9px}.analysis-controls .sp{display:none}.tf-switch{order:4;width:100%;justify-content:space-between}.tf-chip{flex:1}.analysis-controls #an-status{order:5;width:100%}.analysis-controls #btn-ansend{order:6;width:100%}}
.lvl-visual{position:relative;margin:14px 0;padding:16px 0}
.lvl-visual .lvl-row{display:flex;align-items:center;gap:10px;padding:4px 0;
  font-family:'JetBrains Mono';font-size:12px}
.lvl-visual .lvl-tag{width:60px;font-size:10px;color:var(--mut);text-align:right}
.lvl-visual .lvl-bar{flex:1;height:2px;background:var(--line);position:relative}
.lvl-visual .lvl-dot{width:10px;height:10px;border-radius:50%;flex-shrink:0}
.lvl-visual .lvl-price{width:90px;font-size:12px}
/* ---- dashboard trading desk ---- */
/* ---- portfolio lounge: referanstaki geniş, yumuşak terminal dili ---- */
body{background:radial-gradient(720px 500px at 15% 92%,rgba(76,76,76,.38),transparent 63%),radial-gradient(800px 580px at 78% 0%,rgba(66,66,66,.34),transparent 66%),#090909}
#shell{width:100%;min-height:100vh;margin:0;border:0;border-radius:0;overflow:hidden;background:linear-gradient(118deg,#262626 0%,#191919 42%,#202020 100%);box-shadow:none}
#topnav{width:250px;height:auto;min-height:100%;padding:16px 14px;background:rgba(10,10,10,.92);border-right:1px solid rgba(255,255,255,.08);gap:20px}
#brand{width:100%;height:62px;justify-content:center;gap:0;padding:0 12px;background:linear-gradient(115deg,rgba(164,164,164,.18),rgba(164,164,164,.035));border-color:rgba(164,164,164,.3);border-radius:15px}
#brand:before{display:none}#lmark{display:block;width:172px;height:40px;object-fit:contain}.brand-kicker{display:none}
#navbar{align-items:stretch;gap:6px;flex:1;width:100%}.nav{justify-content:flex-start;gap:11px;width:100%;height:48px;padding:0 14px;border-radius:12px;color:#D5D5D5;font-size:13px;transform:none!important}.nav svg{width:17px;height:17px}.nav span{position:static;transform:none;opacity:1;pointer-events:auto;padding:0;background:transparent;border:0;box-shadow:none;color:inherit;font-size:13px}.nav:hover span{transform:none}.nav:hover{background:rgba(255,255,255,.055)}.nav.on{background:linear-gradient(105deg,rgba(164,164,164,.68),rgba(164,164,164,.22));color:#fff;box-shadow:inset 0 1px 0 rgba(255,255,255,.18),0 7px 20px rgba(50,50,50,.23)}.nav[data-p=set]{margin-top:auto}
#main{max-width:calc(100% - 250px);background:linear-gradient(125deg,rgba(44,44,44,.58),rgba(17,17,17,.08) 45%,rgba(32,32,32,.3))}
#top{margin:0;padding:17px 24px;border:0;border-bottom:1px solid rgba(255,255,255,.07);border-radius:0;background:transparent;box-shadow:none}.quick-search{height:42px;max-width:390px;background:rgba(8,8,8,.54);border-color:rgba(255,255,255,.09);border-radius:22px;padding:0 15px}.quick-search:focus-within{border-color:rgba(164,164,164,.7);box-shadow:0 0 0 3px rgba(164,164,164,.1)}.quick-search input{font-size:12px}.pill{background:rgba(9,9,9,.55);border-color:rgba(255,255,255,.09);border-radius:18px;padding:7px 10px}.go{background:var(--accent);color:#1B1B1B;box-shadow:0 5px 16px rgba(164,164,164,.18)}
#content{padding:20px 24px 26px}.dashboard-head{padding:8px 0 18px;margin-bottom:12px;border:0;border-radius:0;background:transparent}.dashboard-head:after{display:none}.dashboard-head h1{font-size:27px;font-weight:500;letter-spacing:-.75px}.dashboard-head h1 em{color:var(--accent);font-style:normal}.dashboard-head p{max-width:560px}.hero-legend{gap:7px}.hero-legend span{background:rgba(9,9,9,.55);border:1px solid rgba(255,255,255,.09);padding:9px 12px;border-radius:16px;color:var(--mut);font-size:10px}.hero-legend b{color:var(--accent)}
.cards{grid-template-columns:repeat(5,minmax(0,1fr));gap:11px;margin-bottom:13px}.card{min-height:104px;padding:15px;border-radius:15px;background:linear-gradient(145deg,rgba(15,15,15,.94),rgba(29,29,29,.92));border-color:rgba(255,255,255,.11);box-shadow:inset 0 1px 0 rgba(255,255,255,.055),0 10px 22px rgba(0,0,0,.14)}.card:hover{border-color:rgba(164,164,164,.55);transform:translateY(-2px)}.card .k{font-size:10px;color:#B0B0B0;letter-spacing:.45px}.card .v{font-size:24px;margin-top:11px}.v.pos{color:var(--long)}
.box{background:linear-gradient(145deg,rgba(13,13,13,.94),rgba(23,23,23,.9));border-color:rgba(255,255,255,.11);border-radius:17px;box-shadow:inset 0 1px 0 rgba(255,255,255,.045),0 12px 25px rgba(0,0,0,.12)}.box h3{padding:15px 17px;border-bottom-color:rgba(255,255,255,.075);color:#DEDEDE;font-size:11px}.desk-grid{grid-template-columns:minmax(0,1.25fr) minmax(290px,.75fr);gap:13px}.radar-item,.position-card{border-radius:13px;background:linear-gradient(135deg,rgba(37,37,37,.86),rgba(17,17,17,.8));border-color:rgba(255,255,255,.09)}.radar-item:hover,.position-card:hover{border-color:rgba(164,164,164,.6);background:linear-gradient(135deg,rgba(56,56,56,.54),rgba(18,18,18,.9))}.market-pulse{padding:8px 13px}.pulse-row{border-bottom-color:rgba(255,255,255,.07)}.heatmap{padding:14px}.heat{border-radius:11px}.position-deck{padding:12px}.desk-empty{color:#A3A3A3}
#pg-dash .box:last-child{background:linear-gradient(145deg,rgba(15,15,15,.96),rgba(42,42,42,.48));border-color:rgba(164,164,164,.24)}
/* ---- trade desk ---- */
.workspace-head{display:flex;justify-content:space-between;align-items:flex-end;gap:18px;padding:10px 2px 20px}.workspace-head h1{font-family:'Space Grotesk';font-size:28px;letter-spacing:-.8px;margin:4px 0 7px}.workspace-head p{max-width:630px;color:var(--mut);font-size:12.5px;line-height:1.65}.workspace-badges{display:flex;gap:6px}.workspace-badges span{padding:8px 10px;border:1px solid rgba(164,164,164,.25);border-radius:14px;background:rgba(164,164,164,.08);font-family:'JetBrains Mono';font-size:9px;color:var(--accent)}
.workspace-grid{display:grid;grid-template-columns:1.05fr .95fr;gap:13px;margin-bottom:13px}.workspace-grid.lower{grid-template-columns:1.35fr .65fr}.workspace-grid h3 span,.command-box h3 span{float:right;font-family:'JetBrains Mono';font-size:9px;font-weight:500;color:var(--mut);letter-spacing:0;text-transform:none}.risk-form{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px;padding:14px 15px 8px}.risk-form label{position:relative;display:flex;flex-direction:column;gap:5px;color:var(--mut);font-size:10px;font-family:'JetBrains Mono'}.risk-form input,.risk-form select{width:100%;padding:9px 38px 9px 10px;background:rgba(5,5,5,.55);border-color:rgba(255,255,255,.1);font-size:12px}.risk-form small{position:absolute;right:10px;bottom:10px;color:var(--accent);font-size:9px}.risk-output{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;padding:8px 15px 14px}.risk-output div{padding:11px 10px;border-radius:10px;background:rgba(164,164,164,.07);border:1px solid rgba(164,164,164,.14)}.risk-output span{display:block;color:var(--mut);font-size:9px;margin-bottom:5px}.risk-output b{font-family:'JetBrains Mono';font-size:13px;color:var(--text)}.risk-note{padding:0 15px 14px;color:var(--mut);font-size:10px;line-height:1.45}
.watch-add{display:flex;gap:7px;padding:13px 14px;border-bottom:1px solid rgba(255,255,255,.07)}.watch-add input{min-width:0;flex:1}.watch-add select{width:72px}.watch-add button{padding:0 13px}.watch-list,.alert-list{padding:9px 13px;max-height:300px;overflow:auto}.watch-row,.alert-row{display:flex;align-items:center;gap:9px;padding:10px 2px;border-bottom:1px solid rgba(255,255,255,.07)}.watch-row:last-child,.alert-row:last-child{border-bottom:0}.watch-row .wsym{font-family:'JetBrains Mono';font-weight:700;font-size:12px}.watch-row .wnote{font-size:10px;color:var(--mut);margin-top:2px}.watch-row .wtf,.alert-tag{padding:4px 6px;border-radius:6px;background:rgba(164,164,164,.13);color:var(--accent);font-family:'JetBrains Mono';font-size:9px}.watch-row button,.alert-row button{margin-left:auto;padding:5px 7px;font-size:10px}.watch-row button:first-of-type{margin-left:auto}
.alert-form{display:grid;grid-template-columns:1.15fr 1fr .85fr .75fr auto auto;gap:7px;padding:13px 14px;border-bottom:1px solid rgba(255,255,255,.07)}.alert-form input,.alert-form select{min-width:0;padding:9px 10px;font-size:11px}.score-input{display:flex;align-items:center;gap:5px;color:var(--mut);font-size:9px;white-space:nowrap}.score-input input{width:50px}.checkline{display:flex;align-items:center;gap:5px;color:var(--mut);font-size:10px;white-space:nowrap}.checkline input{width:auto}.alert-row{font-size:11px}.alert-meta{font-family:'JetBrains Mono';font-size:9px;color:var(--mut);margin-top:3px}.alert-tag.off{background:rgba(128,128,128,.11);color:var(--short)}.lab-callout{background:radial-gradient(280px 130px at 20% 110%,rgba(164,164,164,.48),transparent 70%),linear-gradient(145deg,#111111,#232323)}.lab-copy{padding:20px 17px}.lab-copy b{font-family:'Space Grotesk';font-size:16px}.lab-copy p{font-size:11px;line-height:1.7;color:var(--mut);margin:8px 0 17px}.command-positions{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:10px;padding:13px}.command-card{padding:13px;border:1px solid rgba(255,255,255,.1);border-radius:12px;background:rgba(6,6,6,.35);cursor:pointer}.command-card:hover{border-color:rgba(164,164,164,.55)}.command-card .ctop,.command-card .cfoot{display:flex;justify-content:space-between;align-items:center}.command-card .csym{font-family:'JetBrains Mono';font-weight:700}.command-card .cside{font-size:9px;padding:4px 7px;border-radius:6px}.command-card .cvals{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:12px 0}.command-card .cvals span{display:block;color:var(--mut);font-size:9px}.command-card .cvals b{font-family:'JetBrains Mono';font-size:11px}.command-card .cfoot{font-family:'JetBrains Mono';font-size:10px}.command-card .riskrail{height:4px;flex:1;margin-right:10px;border-radius:4px;background:#2C2C2C;overflow:hidden}.command-card .riskrail i{display:block;height:100%;background:var(--accent)}
.command-card .riskrail em{display:block;height:100%;background:var(--accent);border-radius:inherit}.watch-open{display:flex;align-items:center;justify-content:space-between;gap:10px;flex:1;margin-left:0!important;padding:2px 0!important;border:0!important;background:transparent!important;text-align:left}.watch-open b{font-family:'JetBrains Mono';font-size:12px;color:var(--text)}.watch-open span{font-size:10px;color:var(--mut)}.watch-del{flex:0 0 auto!important;margin-left:0!important}.alert-row>div:first-child{min-width:0;flex:1}.alert-row b{display:block;font-family:'JetBrains Mono';font-size:11px}.alert-row span{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:9px;color:var(--mut);margin-top:3px}.alert-row>div:last-child{display:flex;gap:5px;align-items:center}.alert-row.off{opacity:.48}
.guide-hero,.news-hero{display:flex;align-items:flex-end;justify-content:space-between;gap:20px;padding:10px 2px 20px}.guide-hero h1,.news-hero h1{font-family:'Space Grotesk';font-size:28px;letter-spacing:-.8px;margin:4px 0 7px;font-weight:500}.guide-hero p,.news-hero p{max-width:650px;color:var(--mut);font-size:12.5px;line-height:1.7}.guide-mark{min-width:92px;padding:12px 14px;border:1px solid rgba(164,164,164,.28);border-radius:17px;background:radial-gradient(circle at 50% 110%,rgba(164,164,164,.42),transparent 65%),rgba(9,9,9,.45);font:600 29px 'Space Grotesk';color:var(--accent);text-align:center}.guide-mark span{display:block;margin-top:2px;color:var(--mut);font:9px 'JetBrains Mono';letter-spacing:1px}.guide-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:13px}.guide-card h3 span,.news-shell h3 span{float:right;font:9px 'JetBrains Mono';font-weight:500;letter-spacing:0;text-transform:none;color:var(--mut)}.guide-card ol{padding:15px 20px 17px 34px;display:grid;gap:11px;color:var(--mut);font-size:12px;line-height:1.5}.guide-card li::marker{color:var(--accent);font-weight:700}.guide-card li b{color:var(--text)}.guide-score{display:grid;grid-template-columns:72px 1fr;gap:9px 12px;padding:16px}.guide-score b{font:700 15px 'JetBrains Mono';color:var(--accent)}.guide-score span,.guide-card p{color:var(--mut);font-size:11px;line-height:1.55}.guide-card p{padding:0 16px 16px}.guide-rule{padding:16px;display:grid;gap:11px}.guide-rule b{display:inline-block;width:64px;color:var(--accent);font:700 12px 'JetBrains Mono'}.guide-rule span{color:var(--mut);font-size:11px}.guide-tabs{padding:14px;display:grid;gap:7px}.guide-tabs span{display:flex;gap:9px;padding:9px 10px;border:1px solid rgba(255,255,255,.07);border-radius:10px;color:var(--mut);font-size:11px}.guide-tabs b{min-width:110px;color:var(--text);font:600 11px 'JetBrains Mono'}.guide-note{margin-top:13px;padding:13px 15px;border:1px solid rgba(164,164,164,.22);border-radius:13px;background:rgba(164,164,164,.07);color:#CDCDCD;font-size:11px;line-height:1.6}.news-hero{padding-bottom:18px}.news-badges{display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end}.news-badges span{padding:8px 10px;border:1px solid rgba(164,164,164,.22);border-radius:14px;background:rgba(164,164,164,.07);font:9px 'JetBrains Mono';letter-spacing:.4px;color:var(--accent)}.news-shell{background:linear-gradient(145deg,rgba(13,13,13,.95),rgba(27,27,27,.88))}.news-shell .feed{background:linear-gradient(180deg,rgba(255,255,255,.012),transparent)}.news-shell .newsrow{padding:13px 17px}.news-shell .newsrow:hover{background:rgba(164,164,164,.08)}
@media(max-width:1050px){.workspace-grid,.workspace-grid.lower{grid-template-columns:1fr}.alert-form{grid-template-columns:repeat(3,1fr)}.alert-form button,.checkline{min-height:35px}.risk-output{grid-template-columns:repeat(2,1fr)}}
@media(max-width:650px){.workspace-head,.guide-hero,.news-hero{display:block}.workspace-badges,.news-badges{margin-top:12px}.news-badges{justify-content:flex-start}.guide-mark{display:none}.guide-grid{grid-template-columns:1fr}.risk-form{grid-template-columns:repeat(2,1fr)}.alert-form{grid-template-columns:1fr 1fr}.alert-form input:first-child{grid-column:span 2}.alert-form button{grid-column:span 2}.workspace-grid h3 span,.command-box h3 span,.guide-card h3 span,.news-shell h3 span{display:none}.guide-tabs b{min-width:95px}}
@media(max-width:1100px){#topnav{width:210px}#main{max-width:calc(100% - 210px)}.cards{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:900px){#shell{width:100%;margin:0;border:0;border-radius:0;min-height:100vh}#topnav{width:100%;min-height:62px;height:auto;padding:7px 10px}#brand{width:108px;height:43px;padding:0;justify-content:center}#lmark{width:94px;height:31px}#navbar{align-items:center}.nav{width:auto;height:40px;padding:0 9px;gap:6px}.nav span{font-size:11px}.nav[data-p=set]{margin-top:0}#main{max-width:none}.cards{grid-template-columns:repeat(2,minmax(0,1fr))}.dashboard-head{display:block}.hero-legend{margin-top:14px}}
/* mobil: içerik ana çerçevenin altında kesilmesin, ekran altı güvenli kalsın */
@media(max-width:900px){
  html,body{width:100%;min-height:100%;overflow-x:hidden}
  #shell{display:block;min-height:100dvh;overflow:visible}
  #topnav{position:sticky;top:0;align-self:auto;overflow:visible}
  #navbar{overflow-x:auto;-webkit-overflow-scrolling:touch}
  #main{display:block;width:100%;min-width:0}
  #content{overflow:visible;min-height:0;padding:14px 12px calc(30px + env(safe-area-inset-bottom))}
  .page,.box,.grid2,.desk-grid,.angrid{min-width:0}
  #toast{right:12px;bottom:calc(14px + env(safe-area-inset-bottom));max-width:calc(100vw - 24px)}
  #tmodal{padding:12px 10px calc(12px + env(safe-area-inset-bottom))}
  .tmbox{max-height:calc(100dvh - 24px - env(safe-area-inset-bottom))}
  /* iOS'ta grid ölçümü bozulsa dahi açık işlem kartı tam genişlikte kalır */
  #pg-dash #position-cards{display:flex!important;flex-direction:column!important;width:100%!important;min-width:0!important;gap:12px;padding:12px}
  #pg-dash #position-cards .position-card{display:block!important;width:100%!important;min-width:0!important;max-width:none!important;padding:15px}
  #pg-dash .box h3{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
  #pg-dash .box h3>span{float:none!important;width:100%;justify-content:flex-start!important;margin-top:2px}
}
.box,.card{border-radius:var(--radius)}.box h3{font-family:Poppins,sans-serif;font-size:12px;font-weight:600;letter-spacing:.7px}.card .k{font-family:Poppins,sans-serif}.card{background:linear-gradient(145deg,#1b1b1b,#171717);border-color:#323232}.card:hover{border-color:rgba(232,232,232,.45)}
#pg-dash .tlist{display:none}
.desk-grid{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(290px,.75fr);gap:14px;margin-bottom:14px}
.radar-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;padding:12px}
.radar-item{display:flex;align-items:center;gap:10px;padding:12px 13px;border:1px solid var(--line);border-radius:12px;background:linear-gradient(135deg,var(--panel2),rgba(31,31,31,.45));color:var(--text);cursor:pointer;transition:transform .14s ease,border-color .14s ease,background .14s ease;min-width:0}
.radar-item:hover{transform:translateY(-2px);border-color:rgba(232,232,232,.5);background:#242424}
.radar-dot{width:8px;height:8px;border-radius:50%;box-shadow:0 0 10px currentColor;flex:none}.radar-dot.long{background:var(--long);color:var(--long)}.radar-dot.short{background:var(--short);color:var(--short)}
.radar-copy{min-width:0;flex:1}.radar-sym{font:700 13px 'JetBrains Mono';white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.radar-meta{font-size:10px;color:var(--mut);margin-top:4px}.radar-score{text-align:right;font:700 18px 'JetBrains Mono'}.radar-score small{display:block;font:10px Inter;color:var(--mut);font-weight:500;margin-top:2px}
.desk-empty{padding:24px 16px;color:var(--mut);font-size:12px;line-height:1.6;text-align:center}
.market-pulse{padding:12px;display:grid;gap:9px}.pulse-row{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:11px 12px;border:1px solid var(--line);border-radius:12px;background:var(--panel2)}.pulse-label{display:flex;align-items:center;gap:8px;font:600 12px 'JetBrains Mono'}.pulse-mark{width:24px;height:24px;border-radius:8px;display:grid;place-items:center;background:var(--bg);font-size:12px}.pulse-price{font:700 13px 'JetBrains Mono';text-align:right}.pulse-change{font:11px 'JetBrains Mono';margin-top:3px}
.heatmap{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px;padding:12px}.heat{min-height:64px;padding:10px;border-radius:12px;border:1px solid var(--line);color:var(--text);cursor:pointer;transition:transform .14s ease}.heat:hover{transform:translateY(-2px)}.heat b{display:block;font:700 11px 'JetBrains Mono';white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.heat span{display:block;font:700 14px 'JetBrains Mono';margin-top:7px}
.position-deck{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:12px;padding:14px}.position-card{position:relative;overflow:hidden;border:1px solid #343434;border-radius:14px;padding:15px;background:linear-gradient(145deg,#202020,#181818);color:var(--text);text-align:left}.position-card:hover{border-color:rgba(232,232,232,.48);transform:translateY(-2px)}.position-card:before{content:'';position:absolute;inset:0 auto 0 0;width:3px;background:var(--mut)}.position-card.long:before{background:var(--long)}.position-card.short:before{background:var(--short)}.position-top{display:flex;align-items:flex-start;justify-content:space-between;gap:10px}.position-sym{font:700 14px 'JetBrains Mono'}.position-side{font:700 10px 'JetBrains Mono';letter-spacing:.8px;padding:4px 8px;border-radius:7px}.position-side.long{color:#101010;background:var(--long)}.position-side.short{color:#fff;background:var(--short)}.position-values{display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin:15px 0 11px}.position-values span{display:block;color:var(--mut);font-size:9px;letter-spacing:.5px;text-transform:uppercase}.position-values b{display:block;font:600 11px 'JetBrains Mono';margin-top:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.position-foot{display:flex;align-items:center;justify-content:space-between;gap:10px}.position-foot .t-rail{flex:1}.position-r{font:700 16px 'JetBrains Mono'}
@media(max-width:1050px){.desk-grid{grid-template-columns:1fr}.heatmap{grid-template-columns:repeat(4,minmax(0,1fr))}}@media(max-width:600px){.radar-list{grid-template-columns:1fr}.heatmap{grid-template-columns:repeat(3,minmax(0,1fr))}.position-deck{grid-template-columns:1fr}}
/* ayarlar */
.setgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}
.set label{display:block;font-size:11px;color:var(--mut);margin-bottom:5px;
  letter-spacing:.4px}
.set input{width:100%}
#toast{position:fixed;bottom:22px;right:22px;background:var(--panel2);
  border:1px solid var(--line);border-left:3px solid var(--long);padding:12px 18px;
  border-radius:8px;display:none;font-size:13px;z-index:9}
.disc{font-size:11px;color:var(--mut);margin-top:16px}
@media(max-width:700px){
  .dashboard-head{padding:17px 16px;display:block}
  .dashboard-head h1{font-size:21px}
  .hero-legend{justify-content:flex-start;margin-top:14px}
}
/* ===== PRIME TERMINAL / 2026-08 ===== */
#topnav{width:78px;padding:13px 10px;background:#090909;border-right:1px solid #262626;gap:14px}
#brand{width:54px;height:54px;padding:0;border-radius:12px;background:#101010;border-color:#353535}#brand:before{display:block;content:'P';font-family:'Space Grotesk';font-size:23px;font-weight:700;color:var(--long);letter-spacing:-2px}#lmark{display:none}
#navbar{gap:5px}.nav{width:54px;height:44px;padding:0;justify-content:center;border-radius:9px}.nav span{position:absolute;left:63px;top:50%;transform:translateY(-50%) translateX(-3px);opacity:0;pointer-events:none;padding:6px 9px;background:#181818;border:1px solid #363636;border-radius:6px;font-size:10px;white-space:nowrap}.nav:hover span{opacity:1;transform:translateY(-50%)}.nav.on{background:#FFFFFF;color:#0C0C0C;box-shadow:none}.nav[data-p=set]{margin-top:auto}
#main{max-width:calc(100% - 78px);background:#0C0C0C}#top{padding:10px 14px;background:#0E0E0E;border-bottom-color:#282828}.quick-search{max-width:360px;height:36px;border-radius:5px;background:#111111}.pill{padding:5px 9px;border-radius:5px;background:#111111}#content{padding:12px 14px 24px}
#pg-dash>.dashboard-head,#pg-dash>.cards,#pg-dash>.desk-grid,.legacy-market-map,.legacy-gates{display:none}
.prime-terminal{overflow:hidden;border:1px solid #2F2F2F;border-radius:8px;background:#0A0A0A;box-shadow:0 24px 70px rgba(0,0,0,.28);margin-bottom:18px}
.prime-head{min-height:74px;display:flex;align-items:center;gap:12px;padding:10px 13px;border-bottom:1px solid #2A2A2A;background:linear-gradient(180deg,#121212,#0C0C0C)}.prime-asset-mark{width:38px;height:38px;display:grid;place-items:center;border:1px solid #3A3A3A;border-radius:50%;background:#181818;color:#D8D8D8;font:700 16px 'JetBrains Mono'}.prime-identity{min-width:135px}.prime-identity span{font:700 8px 'JetBrains Mono';letter-spacing:.9px;color:#7B7B7B}.prime-identity h2{font:700 16px 'Space Grotesk';margin-top:3px;letter-spacing:-.25px}.prime-live-quote{display:flex;align-items:baseline;gap:8px;min-width:170px}.prime-live-quote b{font:700 19px 'JetBrains Mono';white-space:nowrap}.prime-live-quote span{font:700 10px 'JetBrains Mono';color:var(--long)}.prime-session{display:flex;align-items:center;gap:18px;flex:1}.prime-session span{display:flex;flex-direction:column;gap:3px;color:#777777;font:8px 'JetBrains Mono';letter-spacing:.4px}.prime-session b{color:#CFCFCF;font-size:10px;font-weight:600;white-space:nowrap}.prime-tfs{display:flex;gap:3px}.prime-tfs button,.prime-filter-tabs button,.prime-flow-tabs button{padding:6px 8px;border:1px solid transparent;border-radius:4px;background:transparent;color:#878787;font:700 8px 'JetBrains Mono'}.prime-tfs button:hover,.prime-filter-tabs button:hover,.prime-flow-tabs button:hover{color:#fff}.prime-tfs button.on,.prime-filter-tabs button.on,.prime-flow-tabs button.on{color:#121212;background:#FFFFFF;border-color:#FFFFFF}
.macro-tape{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border-bottom:1px solid #2A2A2A;background:#0F0F0F}.macro-placeholder{grid-column:1/-1;padding:10px 13px;color:#797979;font-size:10px}.macro-card{display:flex;align-items:center;gap:9px;padding:9px 12px;border-right:1px solid #2A2A2A;cursor:pointer;transition:background .15s}.macro-card:last-child{border-right:0}.macro-card:hover,.macro-card.on{background:#171717}.macro-mark{width:28px;height:28px;display:grid;place-items:center;border-radius:50%;background:#1E1E1E;border:1px solid #3A3A3A;color:#D8D8D8;font:700 10px 'JetBrains Mono'}.macro-copy{min-width:0;flex:1}.macro-copy b{display:block;font:700 10px 'JetBrains Mono'}.macro-copy span{display:block;margin-top:2px;color:#777777;font-size:8px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.macro-value{text-align:right}.macro-value b{display:block;font:700 12px 'JetBrains Mono'}.macro-value span{font:700 9px 'JetBrains Mono'}
.prime-grid{display:grid;grid-template-columns:220px minmax(420px,1fr) 265px;min-height:492px}.prime-markets-pane,.prime-chart-pane,.prime-console-pane{min-width:0;border-right:1px solid #2A2A2A}.prime-console-pane{border-right:0}.prime-pane-head{height:39px;display:flex;align-items:center;justify-content:space-between;gap:8px;padding:0 11px;border-bottom:1px solid #2A2A2A;color:#858585;font:8px 'JetBrains Mono';letter-spacing:.45px}.prime-pane-head b{color:#DBDBDB;font-size:9px}.prime-filter-tabs{height:39px;display:flex;align-items:center;gap:3px;padding:0 8px;border-bottom:1px solid #2A2A2A}.prime-filter-tabs button{padding:5px 6px}.prime-market-search{height:37px;display:flex;align-items:center;gap:6px;padding:0 10px;border-bottom:1px solid #2A2A2A;color:#6E6E6E}.prime-market-search input{min-width:0;width:100%;padding:0;border:0;background:transparent;color:#E8E8E8;font:9px 'JetBrains Mono'}.prime-market-search input:focus{outline:0}.prime-market-head,.prime-market-row{display:grid;grid-template-columns:minmax(0,1fr) 70px 45px;gap:5px;align-items:center}.prime-market-head{height:29px;padding:0 10px;border-bottom:1px solid #2A2A2A;color:#616161;font:7px 'JetBrains Mono'}.prime-market-head span:nth-child(n+2){text-align:right}.prime-market-list{height:348px;overflow:auto}.prime-market-row{width:100%;padding:7px 10px;border:0;border-bottom:1px solid rgba(51,51,51,.55);border-radius:0;background:transparent;color:#DBDBDB;text-align:left}.prime-market-row:hover,.prime-market-row.on{background:#181818}.prime-market-row b{font:700 9px 'JetBrains Mono'}.prime-market-row small{display:block;margin-top:2px;color:#686868;font:7px 'JetBrains Mono'}.prime-market-row .pprice,.prime-market-row .pchg{text-align:right;font:600 8.5px 'JetBrains Mono'}.prime-market-row .up{color:#FFFFFF}.prime-market-row .dn{color:#888888}
.prime-chart-pane{background:#0B0B0B}.prime-chart-stats{height:34px;display:flex;align-items:center;gap:15px;padding:0 11px;border-bottom:1px solid #242424;color:#6E6E6E;font:7px 'JetBrains Mono'}.prime-chart-stats b{margin-left:3px;color:#B4B4B4;font-size:8px}.prime-chart-stats b.up{color:#FFFFFF}.prime-chart-stats b.dn{color:#888888}#prime-chart{height:382px;width:100%;position:relative}.prime-chart-foot{height:37px;display:flex;align-items:center;gap:7px;padding:0 11px;border-top:1px solid #252525;color:#717171;font:8px 'JetBrains Mono'}.prime-chart-foot b{margin-left:auto;color:#B0B0B0}.live-dot{width:6px;height:6px;border-radius:50%;background:#FFFFFF;box-shadow:0 0 8px rgba(173,173,173,.65)}
#prime-console{height:453px;overflow:auto}.console-score{padding:16px 14px;border-bottom:1px solid #2A2A2A}.console-score-top{display:flex;align-items:flex-start;justify-content:space-between;gap:10px}.console-symbol{font:700 14px 'JetBrains Mono'}.console-sub{margin-top:4px;color:#767676;font-size:9px}.console-ring{width:52px;height:52px;display:grid;place-items:center;border-radius:50%;background:conic-gradient(#FFFFFF var(--score),#2A2A2A 0);position:relative}.console-ring:after{content:'';position:absolute;inset:5px;border-radius:50%;background:#0E0E0E}.console-ring b{position:relative;z-index:1;font:700 12px 'JetBrains Mono'}.console-badge{display:inline-flex;margin-top:12px;padding:5px 7px;border:1px solid #414141;border-radius:4px;color:#B1B1B1;font:700 8px 'JetBrains Mono'}.console-badge.long{color:#FFFFFF;border-color:rgba(173,173,173,.35)}.console-badge.short{color:#888888;border-color:rgba(128,128,128,.35)}.console-metrics{display:grid;grid-template-columns:1fr 1fr;border-bottom:1px solid #2A2A2A}.console-metrics div{padding:11px 12px;border-right:1px solid #2A2A2A;border-bottom:1px solid #2A2A2A}.console-metrics div:nth-child(2n){border-right:0}.console-metrics span{display:block;color:#717171;font:7px 'JetBrains Mono'}.console-metrics b{display:block;margin-top:5px;font:700 9px 'JetBrains Mono'}.console-section{padding:12px;border-bottom:1px solid #2A2A2A}.console-section h4{margin-bottom:7px;color:#727272;font:700 8px 'JetBrains Mono';letter-spacing:.4px}.console-reason{display:block;padding:6px 7px;margin-top:5px;border-left:2px solid #888888;background:rgba(128,128,128,.06);color:#C1C1C1;font-size:8.5px;line-height:1.4}.console-reason.ok{border-left-color:#FFFFFF;background:rgba(173,173,173,.06)}.console-action{display:block;width:calc(100% - 24px);margin:12px;padding:9px;border-radius:4px;background:#FFFFFF;color:#121212;font:700 9px 'JetBrains Mono'}
.prime-flow-pane{border-top:1px solid #2A2A2A}.prime-flow-head{height:42px;display:flex;align-items:center;justify-content:space-between;gap:12px;padding:0 11px;border-bottom:1px solid #2A2A2A;color:#6F6F6F;font:8px 'JetBrains Mono'}.prime-flow-tabs{display:flex;align-items:center;gap:4px}.prime-flow-tabs button{display:flex;align-items:center;gap:6px}.prime-flow-tabs i{font-style:normal;opacity:.65}.prime-flow-table{overflow:auto}.prime-flow-row{min-width:800px;display:grid;grid-template-columns:110px 70px 55px 75px 65px minmax(220px,1fr) 130px;gap:9px;align-items:center;padding:8px 12px;border-bottom:1px solid rgba(47,47,47,.72);font:8.5px 'JetBrains Mono'}.prime-flow-row:not(.head){cursor:pointer}.prime-flow-row:not(.head):hover{background:#161616}.prime-flow-row.head{padding-top:7px;padding-bottom:7px;color:#616161;font-size:7px}.prime-flow-row .long{color:#FFFFFF}.prime-flow-row .short{color:#888888}.flow-status{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#B1B1B1}.terminal-deep-title{display:flex;align-items:center;gap:10px;margin:24px 2px 12px;color:#7B7B7B;font-size:10px}.terminal-deep-title:after{content:'';height:1px;flex:1;background:#2A2A2A}.terminal-deep-title span{padding:5px 7px;border:1px solid #373737;border-radius:4px;font:700 8px 'JetBrains Mono';color:#FFFFFF}.terminal-deep-title b{font-weight:500}
@media(max-width:1200px){.prime-grid{grid-template-columns:195px minmax(390px,1fr)}.prime-console-pane{grid-column:1/-1;border-top:1px solid #2A2A2A}.prime-console-pane #prime-console{height:auto;display:grid;grid-template-columns:1fr 1fr 1fr}.console-score{border-right:1px solid #2A2A2A}.prime-session{display:none}}
@media(max-width:900px){#topnav{width:100%;min-height:58px;height:auto;padding:7px 8px;flex-direction:row;position:sticky}#brand{width:42px;height:42px;flex:none}#navbar{flex-direction:row;overflow-x:auto}.nav{width:40px;height:40px;flex:none}.nav span{display:none}.nav[data-p=set]{margin-top:0}#main{max-width:none}.prime-head{flex-wrap:wrap}.prime-live-quote{min-width:120px}.prime-tfs{margin-left:auto}.prime-grid{grid-template-columns:180px minmax(390px,1fr);overflow-x:auto}.macro-tape{grid-template-columns:1fr}.macro-card{border-right:0;border-bottom:1px solid #2A2A2A}}
@media(max-width:650px){#content{padding:8px}.prime-grid{display:flex;flex-direction:column;overflow:visible}.prime-markets-pane,.prime-chart-pane,.prime-console-pane{border-right:0;border-bottom:1px solid #2A2A2A}.prime-market-list{height:230px}#prime-chart{height:330px}.prime-console-pane #prime-console{display:block;height:auto}.prime-head{align-items:flex-start}.prime-session{display:none}.prime-identity{min-width:110px}.prime-live-quote{order:4;width:100%}.prime-tfs{position:absolute;right:20px}.prime-flow-head>span{display:none}}/* ===== SEMANTIC SIGNAL COLORS + RESTORED BRAND ===== */
:root{--sig-long:#00F58A;--sig-short:#FF365D}
#brand:before{display:none!important}#lmark{display:block!important;width:46px!important;height:46px!important;object-fit:contain;filter:grayscale(1) brightness(1.45) contrast(1.15)}
#radar-list,#position-cards,#command-positions,#t-open,#tmodal,#diag-list,#diag-events,#diag-near,#prime-console,#prime-flow,#aninfo,#ms-result{--long:var(--sig-long);--short:var(--sig-short)}
.radar-dot.long{background:var(--sig-long)!important;color:var(--sig-long)!important}.radar-dot.short{background:var(--sig-short)!important;color:var(--sig-short)!important}
.position-card.long:before{background:var(--sig-long)!important}.position-card.short:before{background:var(--sig-short)!important}
.position-side.long{color:#050505!important;background:var(--sig-long)!important}.position-side.short{color:#fff!important;background:var(--sig-short)!important}
.diag-side.long,.prime-flow-row .long,.console-badge.long{color:var(--sig-long)!important}.diag-side.short,.prime-flow-row .short,.console-badge.short{color:var(--sig-short)!important}
.console-badge.long{border-color:rgba(0,245,138,.45)!important}.console-badge.short{border-color:rgba(255,54,93,.45)!important}
.tbar.up{background:var(--sig-long)!important}.tbar.dn{background:var(--sig-short)!important}.t-side.LONG{color:var(--sig-long)!important;background:rgba(0,245,138,.12)!important}.t-side.SHORT{color:var(--sig-short)!important;background:rgba(255,54,93,.12)!important}
#aninfo .ind.long{border-left-color:var(--sig-long)!important}#aninfo .ind.short{border-left-color:var(--sig-short)!important}.bal-bar .bl,.ind .dot.long{background:var(--sig-long)!important}.bal-bar .bs,.ind .dot.short{background:var(--sig-short)!important}
@media(max-width:900px){#lmark{width:38px!important;height:38px!important}}
/* ===== SPHERE DARK PALETTE + ASSET ICONS ===== */
:root{--bg:#121117;--panel:#1B1922;--panel2:#23212C;--line:#373342;--text:#F8F7FA;--mut:#9893A2;--long:#C8FF3D;--short:#FF496F;--warn:#C8FF3D;--blue:#8B5CF6;--accent:#8B5CF6;--sig-long:#20E69B;--sig-short:#FF496F}
html,body,#shell{background:#121117;color:var(--text)}
#topnav{background:#15141B;border-right-color:#302D39}
#main{background:#121117}#top{background:#17161D;border-bottom-color:#302D39}.quick-search,.pill{background:#201E28;border-color:#373342}
#content{background:radial-gradient(circle at 72% -10%,rgba(139,92,246,.10),transparent 31%),#121117}
#brand{width:58px;height:58px;background:linear-gradient(145deg,rgba(139,92,246,.24),rgba(200,255,61,.06));border-color:rgba(139,92,246,.62);box-shadow:0 0 28px rgba(139,92,246,.16)}
#brand:before{display:none!important}#lmark{display:block!important;width:50px!important;height:50px!important;object-fit:contain;filter:none!important}
.nav{color:#96919F}.nav:hover{color:#F8F7FA;background:#211F29}.nav.on{color:#C8FF3D;background:rgba(200,255,61,.10);border:1px solid rgba(200,255,61,.26);box-shadow:inset 3px 0 0 #C8FF3D}.nav span{background:#23212C;border-color:#3A3644}
.box,.prime-terminal{background:#191820;border-color:#373342;box-shadow:0 24px 70px rgba(0,0,0,.36)}
.prime-head{background:linear-gradient(180deg,#201E28,#18171E);border-bottom-color:#383442}.prime-identity span,.eyebrow{color:#C8FF3D}.prime-session span{color:#827D8B}.prime-session b{color:#E6E2EA}
.prime-asset-mark{overflow:visible;background:transparent;border-color:transparent}.prime-asset-mark>.coin-logo{width:40px;height:40px}
.prime-tfs button,.prime-filter-tabs button,.prime-flow-tabs button{color:#918C9B}.prime-tfs button:hover,.prime-filter-tabs button:hover,.prime-flow-tabs button:hover{color:#fff;background:#292632}.prime-tfs button.on,.prime-filter-tabs button.on,.prime-flow-tabs button.on{color:#fff;background:#7C3AED;border-color:#9667F2;box-shadow:0 0 16px rgba(124,58,237,.20)}
.macro-tape{background:#18171E;border-bottom-color:#35313F}.macro-card{border-right-color:#35313F}.macro-card:hover,.macro-card.on{background:rgba(139,92,246,.12)}.macro-card.on{box-shadow:inset 0 -2px 0 #8B5CF6}.macro-mark{background:#25222E;border-color:#454050;color:#C8FF3D}
.prime-markets-pane,.prime-chart-pane,.prime-console-pane,.prime-pane-head,.prime-filter-tabs,.prime-market-search,.prime-market-head{border-color:#35313F}.prime-chart-pane{background:#15141B}.prime-market-row{border-bottom-color:rgba(55,51,66,.58)}.prime-market-row:hover{background:#211F29}.prime-market-row.on{background:linear-gradient(90deg,rgba(139,92,246,.22),rgba(139,92,246,.05));box-shadow:inset 2px 0 0 #8B5CF6}.prime-market-row .up,.prime-chart-stats b.up{color:#C8FF3D}.prime-market-row .dn,.prime-chart-stats b.dn{color:#FF496F}
.prime-chart-stats,.prime-chart-foot{border-color:#302D39}.live-dot{background:#C8FF3D;box-shadow:0 0 10px rgba(200,255,61,.72)}
.console-ring{background:conic-gradient(#8B5CF6 var(--score),#302D39 0)}.console-ring:after{background:#1B1922}.console-reason{border-left-color:#FF496F;background:rgba(255,73,111,.06)}.console-reason.ok{border-left-color:#C8FF3D;background:rgba(200,255,61,.06)}.console-action{background:#8B5CF6;color:#fff}.console-action:hover{background:#9667F2}
.prime-flow-pane,.prime-flow-head,.prime-flow-row{border-color:#35313F}.prime-flow-row:not(.head):hover{background:#211F29}.terminal-deep-title:after{background:#373342}.terminal-deep-title span{color:#C8FF3D;border-color:rgba(200,255,61,.34)}
.radar-item,.position-card,.pulse-row,.heat,.diag-row{background:linear-gradient(145deg,#23212C,#1B1922);border-color:#393543}.radar-item:hover,.position-card:hover{border-color:rgba(139,92,246,.62)}
.coin-logo{position:relative;display:inline-grid;place-items:center;flex:0 0 auto;width:25px;height:25px;border-radius:50%;overflow:hidden;background:linear-gradient(145deg,#332B4B,#24212D);border:1px solid rgba(255,255,255,.12);box-shadow:0 3px 10px rgba(0,0,0,.28);vertical-align:middle}
.coin-logo b{font:700 7px 'JetBrains Mono';color:#C8FF3D;letter-spacing:-.3px}.coin-logo img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;border-radius:50%;background:#24212D}
.coin-logo.sm{width:20px;height:20px}.coin-logo.md{width:30px;height:30px}.coin-logo.hero{width:40px;height:40px}.asset-name-line{display:flex;align-items:center;gap:8px;min-width:0}.asset-name-line>span:last-child{min-width:0}.radar-item .coin-logo{margin-left:1px}.position-symbol-wrap,.diag-symbol-wrap{display:flex;align-items:center;gap:9px;min-width:0}.prime-flow-row .asset-name-line{gap:7px}
@media(max-width:900px){#lmark{width:40px!important;height:40px!important}.coin-logo.md{width:27px;height:27px}}
/* ===== ECONOMIC CALENDAR UI ===== */
.econ-strip{min-height:44px;display:flex;align-items:center;gap:10px;padding:8px 12px;border-bottom:1px solid #35313F;background:linear-gradient(90deg,rgba(139,92,246,.15),rgba(200,255,61,.035));font:9px 'JetBrains Mono';cursor:pointer}.econ-strip:hover{background:linear-gradient(90deg,rgba(139,92,246,.22),rgba(200,255,61,.055))}.econ-strip-tag{flex:none;padding:5px 7px;border-radius:5px;background:#7C3AED;color:#fff;font-weight:700;letter-spacing:.5px}.econ-strip-main{min-width:0;display:flex;align-items:center;gap:8px;flex:1}.econ-strip-main b{color:#F8F7FA;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.econ-strip-main span{color:#9893A2;white-space:nowrap}.econ-strip-count{color:#C8FF3D;font-weight:700;white-space:nowrap}.econ-strip-arrow{color:#8B5CF6;font-size:14px}
.calendar-hero{display:flex;align-items:flex-end;justify-content:space-between;gap:18px;margin-bottom:14px}.calendar-hero h1{margin:5px 0 7px;font:500 29px 'Space Grotesk';letter-spacing:-.8px}.calendar-hero p{max-width:690px;color:var(--mut);font-size:12px;line-height:1.65}.calendar-zone{padding:8px 10px;border:1px solid rgba(200,255,61,.24);border-radius:8px;color:#C8FF3D;background:rgba(200,255,61,.06);font:9px 'JetBrains Mono';white-space:nowrap}
.calendar-spotlights{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr) repeat(3,minmax(110px,.42fr));gap:10px;margin-bottom:12px}.calendar-spot{position:relative;overflow:hidden;min-height:116px;padding:15px;border:1px solid #3A3547;border-radius:11px;background:linear-gradient(145deg,#24212D,#1A1921)}.calendar-spot.primary{border-color:rgba(139,92,246,.58);background:radial-gradient(circle at 100% 0,rgba(139,92,246,.24),transparent 45%),linear-gradient(145deg,#24212D,#1A1921)}.calendar-spot.rate{border-color:rgba(200,255,61,.28)}.calendar-spot-label{color:#918C9B;font:700 8px 'JetBrains Mono';letter-spacing:.8px}.calendar-spot h3{margin:9px 0 6px;font:600 15px 'Space Grotesk';line-height:1.25}.calendar-spot-time{color:#C8FF3D;font:700 12px 'JetBrains Mono'}.calendar-spot-sub{margin-top:6px;color:#8F8A98;font-size:9px;line-height:1.4}.calendar-stat{display:flex;flex-direction:column;justify-content:center;align-items:flex-start}.calendar-stat b{font:700 26px 'JetBrains Mono';color:#F8F7FA}.calendar-stat.rate b{color:#C8FF3D}.calendar-stat.high b{color:#FF496F}.calendar-stat span{margin-top:7px;color:#8F8A98;font:8px 'JetBrains Mono';letter-spacing:.5px}
.calendar-shell{overflow:hidden}.calendar-toolbar{display:flex;align-items:center;gap:6px;padding:11px 12px;border-bottom:1px solid #35313F;overflow-x:auto}.calendar-toolbar button{flex:none;padding:6px 9px;border:1px solid #3A3644;border-radius:6px;background:#211F29;color:#918C9B;font:700 8px 'JetBrains Mono'}.calendar-toolbar button:hover{color:#fff;border-color:#5B536B}.calendar-toolbar button.on{color:#fff;background:#7C3AED;border-color:#9667F2}.calendar-toolbar .calendar-refresh{margin-left:auto;color:#C8FF3D}.calendar-meta{padding:8px 12px;border-bottom:1px solid #302D39;color:#777280;font:8px 'JetBrains Mono'}
.calendar-list{max-height:65vh;overflow:auto}.calendar-day{border-bottom:1px solid #35313F}.calendar-day-head{position:sticky;top:0;z-index:2;padding:8px 12px;background:#18171E;color:#C8FF3D;font:700 9px 'JetBrains Mono';letter-spacing:.65px}.calendar-event{display:grid;grid-template-columns:62px 52px minmax(190px,1fr) 120px 72px 72px 72px 80px;gap:10px;align-items:center;padding:10px 12px;border-top:1px solid rgba(55,51,66,.55);background:#1B1922}.calendar-event:hover{background:#211F29}.calendar-event.past{opacity:.52}.calendar-event.featured{box-shadow:inset 3px 0 0 #8B5CF6;background:linear-gradient(90deg,rgba(139,92,246,.13),#1B1922 38%)}.calendar-time{font:700 13px 'JetBrains Mono';color:#F8F7FA}.calendar-country{font:700 8px 'JetBrains Mono';color:#9893A2}.impact{width:max-content;padding:4px 6px;border-radius:5px;font:700 7px 'JetBrains Mono';letter-spacing:.35px}.impact.high{color:#fff;background:#FF496F}.impact.medium{color:#111;background:#C8FF3D}.impact.low{color:#B7B1C0;background:#302D39}.calendar-event-title b{display:block;font:600 11px 'Space Grotesk';color:#F4F1F7}.calendar-event-title span{display:block;margin-top:4px;color:#817B89;font:7.5px 'JetBrains Mono'}.calendar-val{text-align:right}.calendar-val span{display:block;color:#706B78;font:7px 'JetBrains Mono'}.calendar-val b{display:block;margin-top:4px;color:#D8D4DC;font:600 9px 'JetBrains Mono'}.calendar-val.actual b{color:#C8FF3D}.calendar-empty{padding:38px 16px;text-align:center;color:#918C9B;font-size:12px;line-height:1.7}
.calendar-send{justify-self:end;padding:6px 7px;border:1px solid rgba(139,92,246,.48);border-radius:6px;background:rgba(139,92,246,.10);color:#C9B5FF;font:700 7px 'JetBrains Mono';white-space:nowrap}.calendar-send:hover{background:#7C3AED;border-color:#9667F2;color:#fff}.calendar-send:disabled{opacity:.55;cursor:wait}@media(max-width:1100px){.calendar-spotlights{grid-template-columns:1fr 1fr repeat(3,minmax(90px,.35fr))}.calendar-event{grid-template-columns:58px 48px minmax(180px,1fr) 105px 65px 65px 78px}.calendar-event .calendar-val.previous{display:none}}
@media(max-width:760px){.calendar-hero{display:block}.calendar-zone{display:inline-block;margin-top:10px}.calendar-spotlights{grid-template-columns:1fr 1fr}.calendar-spot.primary,.calendar-spot.rate{grid-column:1/-1}.calendar-stat{min-height:82px}.calendar-event{grid-template-columns:52px 44px 1fr;padding:10px 9px}.calendar-event .calendar-category{display:none}.calendar-event .calendar-val{grid-column:3;display:flex!important;gap:10px;text-align:left}.calendar-event .calendar-val span,.calendar-event .calendar-val b{display:inline}.calendar-event .calendar-send{grid-column:3;justify-self:start}.econ-strip-count{display:none}}/* ===== XAU GOLD DESK UI ===== */
.nav-au{width:20px;height:20px;display:grid;place-items:center;border:1px solid currentColor;border-radius:50%;font:700 8px 'JetBrains Mono';letter-spacing:-.5px}
.xau-hero{position:relative;overflow:hidden;display:flex;align-items:flex-end;justify-content:space-between;gap:18px;margin-bottom:14px;padding:20px;border:1px solid rgba(245,190,74,.22);border-radius:14px;background:radial-gradient(circle at 92% 0,rgba(245,190,74,.17),transparent 34%),linear-gradient(145deg,#24212D,#191820)}.xau-hero:after{content:'Au';position:absolute;right:25px;top:-20px;color:rgba(245,190,74,.07);font:700 120px 'Space Grotesk';pointer-events:none}.xau-hero h1{margin:5px 0 7px;font:500 29px 'Space Grotesk';letter-spacing:-.8px}.xau-hero p{max-width:670px;color:var(--mut);font-size:12px;line-height:1.65}.xau-live-state{position:relative;z-index:1;display:flex;align-items:center;gap:7px;padding:8px 10px;border:1px solid rgba(32,230,155,.28);border-radius:8px;background:rgba(32,230,155,.07);color:#20E69B;font:700 8px 'JetBrains Mono';white-space:nowrap}.xau-live-state i{width:7px;height:7px;border-radius:50%;background:#20E69B;box-shadow:0 0 10px rgba(32,230,155,.7)}
.xau-desk-grid{display:grid;grid-template-columns:minmax(300px,.72fr) minmax(430px,1.28fr);gap:14px}.xau-setup{overflow:hidden}.xau-setup-body{padding:15px}.xau-symbol{display:flex;align-items:center;gap:11px;margin-bottom:16px}.xau-symbol-mark{width:44px;height:44px;display:grid;place-items:center;border-radius:50%;border:1px solid rgba(245,190,74,.34);background:rgba(245,190,74,.08);color:#F5BE4A;font:700 13px 'JetBrains Mono'}.xau-symbol b{display:block;font:700 14px 'JetBrains Mono'}.xau-symbol span{display:block;margin-top:3px;color:var(--mut);font-size:9px}.xau-form{display:grid;grid-template-columns:1fr 1fr;gap:10px}.xau-form label{display:grid;gap:6px;color:var(--mut);font:8px 'JetBrains Mono';letter-spacing:.45px}.xau-form input,.xau-form select{width:100%;padding:10px;border:1px solid #3A3644;border-radius:7px;background:#201E28;color:#F8F7FA;font:600 11px 'JetBrains Mono'}.xau-form input:focus,.xau-form select:focus{outline:0;border-color:#8B5CF6}.xau-amount-control{display:grid;grid-template-columns:minmax(0,1fr) 76px}.xau-amount-control input{border-radius:7px 0 0 7px}.xau-amount-control select{border-left:0;border-radius:0 7px 7px 0;color:#F5BE4A}.xau-actions{grid-column:1/-1;display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:4px}.xau-actions button{padding:10px;border-radius:7px;font:700 9px 'JetBrains Mono'}.xau-save{background:#7C3AED;color:#fff}.xau-broadcast{border:1px solid rgba(245,190,74,.5);background:rgba(245,190,74,.08);color:#F5BE4A}.xau-broadcast:hover{background:#F5BE4A;color:#17151C}.xau-actions button:disabled{opacity:.55;cursor:wait}.xau-note{margin-top:12px;padding:10px;border-left:2px solid #F5BE4A;background:rgba(245,190,74,.05);color:#9893A2;font-size:9px;line-height:1.55}
.xau-monitor{overflow:hidden;background:radial-gradient(circle at 100% 0,rgba(139,92,246,.15),transparent 35%),#191820}.xau-price-head{display:flex;align-items:flex-start;justify-content:space-between;gap:16px;padding:20px;border-bottom:1px solid #35313F}.xau-price-head span{display:block;color:#918C9B;font:700 8px 'JetBrains Mono';letter-spacing:.65px}.xau-price-head h2{margin:7px 0 0;font:700 32px 'JetBrains Mono';letter-spacing:-1px}.xau-price-change{padding:6px 8px;border-radius:6px;background:rgba(32,230,155,.08);color:#20E69B!important;font-size:10px!important}.xau-price-change.neg{background:rgba(255,73,111,.08);color:#FF496F!important}.xau-pnl-main{display:grid;grid-template-columns:1fr 1fr;border-bottom:1px solid #35313F}.xau-pnl-cell{padding:18px 20px;border-right:1px solid #35313F}.xau-pnl-cell:last-child{border-right:0}.xau-pnl-cell span{display:block;color:#918C9B;font:700 8px 'JetBrains Mono';letter-spacing:.6px}.xau-pnl-cell b{display:block;margin-top:8px;font:700 25px 'JetBrains Mono'}.xau-pnl-cell b.pos{color:#20E69B}.xau-pnl-cell b.neg{color:#FF496F}.xau-metrics{display:grid;grid-template-columns:repeat(3,1fr)}.xau-metric{padding:14px 16px;border-right:1px solid #35313F;border-bottom:1px solid #35313F}.xau-metric:nth-child(3n){border-right:0}.xau-metric span{display:block;color:#77717F;font:7px 'JetBrains Mono';letter-spacing:.5px}.xau-metric b{display:block;margin-top:6px;color:#DDD8E2;font:600 10px 'JetBrains Mono'}.xau-foot{display:flex;justify-content:space-between;gap:10px;padding:10px 14px;color:#77717F;font:8px 'JetBrains Mono'}.xau-foot b{color:#AFA9B6;font-weight:500}
@media(max-width:900px){.xau-desk-grid{grid-template-columns:1fr}.xau-hero{display:block}.xau-live-state{display:inline-flex;margin-top:12px}.xau-hero:after{font-size:90px}}@media(max-width:560px){.xau-form{grid-template-columns:1fr}.xau-actions{grid-column:1;grid-template-columns:1fr}.xau-metrics{grid-template-columns:1fr 1fr}.xau-metric:nth-child(3n){border-right:1px solid #35313F}.xau-metric:nth-child(2n){border-right:0}.xau-price-head h2{font-size:26px}}/* ===== MARKET BOARD / r15.3 ===== */
.terminal-command-bar{display:grid;grid-template-columns:190px 225px minmax(420px,1fr);min-height:76px;border-bottom:1px solid #34313B;background:#111015;color:#F8F7FA}
.command-metric{min-width:0;min-height:76px;display:flex;flex-direction:column;justify-content:center;align-items:flex-start;padding:10px 14px;border:0;border-right:1px solid #302D36;background:#111015;text-align:left}.command-metric>span,.command-open-head span{color:#77727E;font:700 7px 'JetBrains Mono';letter-spacing:.72px;white-space:nowrap}.command-metric>b{display:block;max-width:100%;margin-top:6px;color:#F7F5F8;font:700 17px 'JetBrains Mono';white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.command-metric>small{display:block;max-width:100%;margin-top:5px;color:#817C87;font:7.5px 'JetBrains Mono';white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.command-daily b.pos,.command-gold small.pos{color:var(--sig-long)}.command-daily b.neg,.command-gold small.neg{color:var(--sig-short)}.command-gold{cursor:pointer}.command-gold:hover{background:#19181E}.command-gold:focus-visible{outline:1px solid #F8F7FA;outline-offset:-2px}
.command-open{min-width:0;padding:8px 10px;background:#151419}.command-open-head{height:16px;display:flex;align-items:center;justify-content:space-between;padding:0 2px}.command-open-head b{min-width:17px;height:17px;display:grid;place-items:center;border:1px solid #3A3740;border-radius:50%;color:#C8C4CC;font:700 7px 'JetBrains Mono'}.command-open-list{height:43px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}.command-open-list>small{align-self:center;color:#77727E;font:8px 'JetBrains Mono'}.command-trade{min-width:0;display:grid;grid-template-columns:25px minmax(0,1fr) auto;align-items:center;gap:7px;padding:5px 7px;border:1px solid #302D36;border-radius:5px;background:#1B1A20;color:#F7F5F8;text-align:left}.command-trade:hover{border-color:#55515C;background:#201F25}.command-trade .coin-logo{width:23px;height:23px}.command-trade-copy{min-width:0}.command-trade-copy b{display:block;overflow:hidden;text-overflow:ellipsis;color:#EAE7EC;font:700 8.5px 'JetBrains Mono';white-space:nowrap}.command-trade-copy span{display:block;margin-top:3px;font:700 7px 'JetBrains Mono'}.command-trade-copy span.long{color:var(--sig-long)}.command-trade-copy span.short{color:var(--sig-short)}.command-trade-result{text-align:right}.command-trade-result b{display:block;font:700 9px 'JetBrains Mono'}.command-trade-result small{display:block;margin-top:3px;color:#77727E;font:7px 'JetBrains Mono'}.command-trade-result.pos b{color:var(--sig-long)}.command-trade-result.neg b{color:var(--sig-short)}
.market-board{display:grid;grid-template-columns:minmax(600px,1fr) 300px;border-bottom:1px solid #34313B;background:#131217}.market-board-main{padding:10px}.global-glance{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px}.global-stat{min-width:0;padding:11px 13px;border:1px solid #34313B;border-radius:8px;background:#19181E}.global-stat>span{display:block;color:#918C9B;font:700 7px 'JetBrains Mono';letter-spacing:.65px}.global-stat>b{display:block;margin-top:7px;color:#F8F7FA;font:700 18px 'JetBrains Mono'}.global-stat>small{display:block;margin-top:4px;color:#77727E;font:7.5px 'JetBrains Mono'}.global-stat>small.pos{color:var(--sig-long)}.global-stat>small.neg{color:var(--sig-short)}
.market-assets{display:grid;grid-template-columns:1fr 1fr;gap:8px}.market-asset-card{min-width:0;padding:11px 12px 8px;border:1px solid #34313B;border-radius:8px;background:#19181E;color:#F8F7FA;text-align:left}.market-asset-card:hover{border-color:#5A5660;background:#1E1D23}.market-asset-head{display:flex;align-items:center;justify-content:space-between;gap:10px}.market-asset-head>b{font:700 14px 'JetBrains Mono';white-space:nowrap}.market-asset-name{display:flex;align-items:center;gap:8px;min-width:0}.market-asset-name i{width:27px;height:27px;display:grid;place-items:center}.market-asset-name i .coin-logo{width:27px;height:27px}.market-asset-name strong{font:600 11px 'Space Grotesk'}.market-asset-name small{display:block;margin-top:2px;color:#79747F;font:6.5px 'JetBrains Mono';font-weight:500;white-space:nowrap}.market-asset-metrics{display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-top:11px}.market-asset-metrics span{color:#706B76;font:700 6.5px 'JetBrains Mono';letter-spacing:.35px}.market-asset-metrics b{display:block;margin-top:5px;color:#EDEAEF;font-size:8px;letter-spacing:0;white-space:nowrap}.market-asset-metrics b.pos{color:var(--sig-long)}.market-asset-metrics b.neg{color:var(--sig-short)}.market-spark{display:block;width:100%;height:36px;margin-top:6px;overflow:visible}.market-spark polyline{fill:none;stroke:#F0B429;stroke-width:1.7;vector-effect:non-scaling-stroke;stroke-linecap:round;stroke-linejoin:round}.market-board-foot{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 3px 0;color:#77727E;font:7px 'JetBrains Mono';letter-spacing:.45px}.market-board-foot b{margin-left:5px;color:#D9D5DC}
.sentiment-board{padding:10px;border-left:1px solid #34313B;background:#111015}.sentiment-title{margin:1px 2px 6px;color:#F0B429;font:700 7px 'JetBrains Mono';letter-spacing:1px}.sentiment-title.rsi{margin-top:9px}.sentiment-card{padding:10px 11px 9px;border:1px solid #34313B;border-radius:8px;background:#19181E}.sentiment-head{display:flex;align-items:center;justify-content:space-between;gap:8px}.sentiment-head>b{font:600 10px 'Space Grotesk'}.sentiment-head>span{padding:3px 7px;border:1px solid #4A4650;border-radius:999px;color:#C6C1CA;font:700 6.5px 'JetBrains Mono'}.sentiment-value{display:flex;align-items:baseline;gap:4px;margin-top:6px}.sentiment-value>b{color:#F0B429;font:700 22px 'JetBrains Mono'}.sentiment-value>span{color:#837E88;font:700 9px 'JetBrains Mono'}.sentiment-rail{position:relative;height:6px;margin-top:8px;border-radius:999px}.sentiment-rail.fear{background:linear-gradient(90deg,#FF365D,#FF8A00,#F4D03F,#7BCC35,#20E69B)}.sentiment-rail.rsi{background:linear-gradient(90deg,#20E69B 0,#E8E8E8 36%,#2E2C33 50%,#E8E8E8 64%,#FF365D 100%)}.sentiment-rail i{display:block;width:0;height:100%}.sentiment-rail em{position:absolute;top:50%;left:0;width:13px;height:13px;transform:translate(-50%,-50%);border:2px solid #F0B429;border-radius:50%;background:#F8F7FA;box-shadow:0 1px 8px rgba(0,0,0,.45);transition:left .35s ease}.sentiment-scale{display:grid;grid-template-columns:repeat(5,1fr);gap:2px;margin-top:7px;color:#69646F;font:6px 'JetBrains Mono';text-align:center}.sentiment-scale.compact{grid-template-columns:1fr 1fr 1fr}.sentiment-scale.compact span:first-child{text-align:left}.sentiment-scale.compact span:last-child{text-align:right}.sentiment-card>small{display:block;margin-top:6px;color:#68636E;font:6.5px 'JetBrains Mono'}
.prime-chart-head{height:43px}.prime-chart-head>div{display:flex;align-items:center;gap:8px}.prime-chart-head #prime-chart-status{color:#77727E}.prime-chart-head .prime-tfs{display:flex;gap:2px}.prime-chart-head .prime-tfs button{padding:4px 6px}
@media(max-width:1050px){.terminal-command-bar{grid-template-columns:190px 225px 1fr}.market-board{grid-template-columns:1fr}.sentiment-board{display:grid;grid-template-columns:1fr 1fr;gap:8px;border-left:0;border-top:1px solid #34313B}.sentiment-title{display:none}.sentiment-card{min-width:0}}
@media(max-width:700px){.terminal-command-bar{grid-template-columns:1fr 1fr}.command-open{grid-column:1/-1;border-top:1px solid #302D36}.command-open-list{height:auto;grid-template-columns:1fr}.global-glance,.market-assets{grid-template-columns:1fr}.sentiment-board{grid-template-columns:1fr}.market-board-foot{align-items:flex-start;flex-direction:column}.prime-chart-head{height:auto;min-height:45px}.prime-chart-head>div{gap:4px}.prime-chart-head #prime-chart-status{display:none}.prime-chart-head .prime-tfs{position:static;right:auto}}</style></head><body>
<div id="shell">
<header id="topnav">
  <div id="brand"><img id="lmark" src="__LOGO_MARK__" alt="PerpRadar"><span class="brand-kicker"><b>PERPRADAR</b><small>FUTURES TERMINAL</small></span></div>
  <nav id="navbar">
    <div class="nav on" data-p="dash"><svg viewBox="0 0 16 16"><rect x="1.5" y="1.5" width="5.5" height="5.5" rx="1"/><rect x="9" y="1.5" width="5.5" height="5.5" rx="1"/><rect x="1.5" y="9" width="5.5" height="5.5" rx="1"/><rect x="9" y="9" width="5.5" height="5.5" rx="1"/></svg><span>Terminal</span></div>
    <div class="nav" data-p="desk"><svg viewBox="0 0 16 16"><path d="M2 13V9M6 13V5M10 13V7M14 13V3"/><path d="M1.5 13.5h13"/></svg><span>Trade Desk</span></div>
    <div class="nav" data-p="guide"><svg viewBox="0 0 16 16"><circle cx="8" cy="8" r="5.8"/><path d="M8 7v3.5M8 4.8h.01"/></svg><span>Rehber</span></div>
    <div class="nav" data-p="mkt"><svg viewBox="0 0 16 16"><path d="M2 13V9M6 13V5M10 13V7M14 13V3"/></svg><span>Piyasa</span></div>
    <div class="nav" data-p="xau"><b class="nav-au">Au</b><span>Altın Masası</span></div>
    <div class="nav" data-p="rsi"><svg viewBox="0 0 16 16"><path d="M1 9c2-6 3.5 4 5.5-1S10 4 11 8s2 1 3-1"/></svg><span>RSI Radar</span></div>
    <div class="nav" data-p="calendar"><svg viewBox="0 0 16 16"><rect x="2" y="3" width="12" height="11" rx="1.5"/><path d="M5 1.5v3M11 1.5v3M2 6.5h12M5 9h2M9 9h2M5 11.5h2"/></svg><span>Ekonomik Takvim</span></div>
    <div class="nav" data-p="news"><svg viewBox="0 0 16 16"><rect x="1.5" y="2.5" width="13" height="11" rx="1.5"/><path d="M4.5 6h7M4.5 9h7M4.5 11.5h4"/></svg><span>Haberler</span></div>
    <div class="nav" data-p="list"><svg viewBox="0 0 16 16"><path d="M8 1.8v2M13.2 8h-2M4.8 8h-2M11.7 4.3l-1.4 1.4M4.3 4.3l1.4 1.4"/><circle cx="8" cy="9.5" r="3.2"/></svg><span>Listeleme</span></div>
    <div class="nav" data-p="an"><svg viewBox="0 0 16 16"><circle cx="7" cy="7" r="4.8"/><path d="M10.6 10.6L14.5 14.5"/></svg><span>Analiz</span></div>
    <div class="nav" data-p="karne"><svg viewBox="0 0 16 16"><rect x="3" y="2" width="10" height="12.5" rx="1.5"/><path d="M6 5.5h4M6 8.3h4M6 11h2.5"/></svg><span>Performans Lab</span></div>
    <div class="nav" data-p="log"><svg viewBox="0 0 16 16"><path d="M2 4h12M2 8h12M2 12h8"/></svg><span>Log</span></div>
    <div class="nav" data-p="set"><svg viewBox="0 0 16 16"><path d="M2 4.5h5M11 4.5h3M2 11.5h3M9 11.5h5"/><circle cx="9" cy="4.5" r="2"/><circle cx="6" cy="11.5" r="2"/></svg><span>Ayarlar</span></div>
  </nav>
</header>
<div id="main">
<div id="top">
  <div id="status"><div id="dot"></div><span id="stxt">DURDU</span></div>
  <span class="pill" id="p-btc">BTC —</span>
  <span class="pill" id="p-htf">1h —</span>
  <span class="pill warn" id="p-flag" style="display:none"></span>
  <label class="quick-search" title="Coin yazıp Enter'a basarak analiz aç">
    <svg viewBox="0 0 16 16"><circle cx="7" cy="7" r="4.8"/><path d="M10.6 10.6L14.5 14.5"/></svg><input id="quick-symbol" placeholder="Coin ara · örn. BTCUSDT" autocomplete="off"><div class="acbox" id="quick-ac"></div>
  </label>
  <div class="sp"></div>
  <button id="btn-ref" class="ghost" title="Verileri şimdi yenile">⟳ Yenile</button>
  <button class="go" id="btn-start">▶ Başlat</button>
  <button class="halt" id="btn-stop" disabled>■ Durdur</button>
</div>
<div id="content">

<div class="page on" id="pg-dash">
  <section class="prime-terminal" aria-label="PerpRadar piyasa terminali">
    <header class="terminal-command-bar" aria-label="Canlı terminal özeti">
      <section class="command-metric command-daily">
        <span>BUGÜN · GERÇEKLEŞEN</span><b id="command-daily-r">—</b><small id="command-daily-meta">kapanan işlem bekleniyor</small>
      </section>
      <button class="command-metric command-gold" id="command-gold" type="button" aria-label="XAUUSDT altın masasını aç">
        <span>XAUUSDT · MARK FİYATI</span><b id="command-gold-price">—</b><small id="command-gold-change">Binance TradFi Perpetual</small>
      </button>
      <section class="command-open">
        <div class="command-open-head"><span>AÇIK İŞLEMLER</span><b id="command-open-count">0</b></div>
        <div class="command-open-list" id="command-open-list"><small>Açık işlem yok</small></div>
      </section>
    </header>
    <section class="market-board" aria-label="Kripto piyasa özeti">
      <div class="market-board-main">
        <div class="global-glance">
          <div class="global-stat"><span>◫ PİYASA HACMİ · 24S</span><b id="market-volume">—</b><small id="market-cap-change">global kripto piyasası</small></div>
          <div class="global-stat"><span>₿ BITCOIN DOMİNANSYONU</span><b id="market-btc-dominance">—</b><small id="market-total-cap">toplam piyasa değeri</small></div>
        </div>
        <div class="market-assets">
          <button class="market-asset-card" type="button" data-market-card="BTCUSDT">
            <div class="market-asset-head"> <span class="market-asset-name"><i id="market-btc-logo"></i><strong>Bitcoin<small>BTC · Binance Futures</small></strong></span><b id="market-btc-price">—</b></div>
            <div class="market-asset-metrics"><span>24 SAAT<b id="market-btc-24h">—</b></span><span>7 GÜNLÜK<b id="market-btc-7d">—</b></span><span>PİYASA DEĞERİ<b id="market-btc-cap">—</b></span></div>
            <svg class="market-spark" viewBox="0 0 260 48" preserveAspectRatio="none"><polyline id="market-btc-spark" points=""></polyline></svg>
          </button>
          <button class="market-asset-card" type="button" data-market-card="ETHUSDT">
            <div class="market-asset-head"><span class="market-asset-name"><i id="market-eth-logo"></i><strong>Ethereum<small>ETH · Binance Futures</small></strong></span><b id="market-eth-price">—</b></div>
            <div class="market-asset-metrics"><span>24 SAAT<b id="market-eth-24h">—</b></span><span>7 GÜNLÜK<b id="market-eth-7d">—</b></span><span>PİYASA DEĞERİ<b id="market-eth-cap">—</b></span></div>
            <svg class="market-spark" viewBox="0 0 260 48" preserveAspectRatio="none"><polyline id="market-eth-spark" points=""></polyline></svg>
          </button>
        </div>
        <div class="market-board-foot"><span>TOPLAM KRİPTO PARA <b id="market-active-coins">—</b></span><span>ETH DOMİNANSI <b id="market-eth-dominance">—</b></span></div>
      </div>
      <aside class="sentiment-board">
        <div class="sentiment-title">— KORKU & HIRS</div>
        <section class="sentiment-card"><div class="sentiment-head"><b>Korku & Hırs Endeksi</b><span id="command-fear-badge">—</span></div><div class="sentiment-value"><b id="command-fear-value">—</b><span>/ 100</span></div><div class="sentiment-rail fear"><i id="command-fear-bar"></i><em id="command-fear-dot"></em></div><div class="sentiment-scale"><span>Aşırı Korku</span><span>Korku</span><span>Nötr</span><span>Hırs</span><span>Aşırı Hırs</span></div><small id="command-fear-label">Alternative.me</small></section>
        <div class="sentiment-title rsi">— ORTALAMA KRİPTO RSI</div>
        <section class="sentiment-card"><div class="sentiment-head"><b>Ortalama Kripto RSI</b><span id="command-rsi-badge">—</span></div><div class="sentiment-value"><b id="command-rsi-value">—</b></div><div class="sentiment-rail rsi"><i id="command-rsi-bar"></i><em id="command-rsi-dot"></em></div><div class="sentiment-scale compact"><span>Aşırı Satım</span><span>Nötr</span><span>Aşırı Alım</span></div><small id="command-rsi-meta">tarama verisi bekleniyor</small></section>
      </aside>
    </section>
    <button class="econ-strip" id="econ-strip" type="button" aria-label="Ekonomik takvimi aç"><span class="econ-strip-tag">TAKVİM</span><span class="econ-strip-main"><b id="econ-strip-title">Kritik ABD verileri yükleniyor…</b><span id="econ-strip-time">Türkiye saati</span></span><span class="econ-strip-count" id="econ-strip-count">—</span><span class="econ-strip-arrow">→</span></button>
    <div class="prime-grid">
      <aside class="prime-markets-pane">
        <div class="prime-pane-head"><b>PİYASALAR</b><span id="prime-market-time">—</span></div>
        <div class="prime-filter-tabs"><button class="on" data-prime-filter="all">TÜMÜ</button><button data-prime-filter="macro">ALTIN & FX</button><button data-prime-filter="crypto">KRİPTO</button></div>
        <label class="prime-market-search"><span>⌕</span><input id="prime-market-search" placeholder="Varlık ara…" autocomplete="off"></label>
        <div class="prime-market-head"><span>VARLIK</span><span>FİYAT</span><span>24S</span></div>
        <div class="prime-market-list" id="prime-market-list"><div class="desk-empty">Piyasa akışı bekleniyor…</div></div>
      </aside>
      <section class="prime-chart-pane">
        <div class="prime-pane-head prime-chart-head"><b>CANLI GRAFİK</b><div><span id="prime-chart-status">hazırlanıyor</span><nav class="prime-tfs" aria-label="Grafik periyodu"><button data-prime-tf="15m">15D</button><button class="on" data-prime-tf="1h">1S</button><button data-prime-tf="4h">4S</button><button data-prime-tf="1d">1G</button></nav></div></div>
        <div class="prime-chart-stats"><span>AÇILIŞ <b id="prime-chart-open">—</b></span><span>YÜKSEK <b id="prime-chart-high">—</b></span><span>DÜŞÜK <b id="prime-chart-low">—</b></span><span>SON <b id="prime-chart-last">—</b></span></div>
        <div id="prime-chart"></div>
        <div class="prime-chart-foot"><span class="live-dot"></span><span id="prime-chart-source">Binance piyasa verisi</span><b id="prime-chart-tf">1 SAAT</b></div>
      </section>
      <aside class="prime-console-pane">
        <div class="prime-pane-head"><b>FIRSAT KONSOLU</b><span>EMİR YOK · ANALİZ</span></div>
        <div id="prime-console"><div class="desk-empty">Seçilen varlığın bağlamı burada görünür.</div></div>
      </aside>
    </div>
    <section class="prime-flow-pane">
      <div class="prime-flow-head"><div class="prime-flow-tabs"><button class="on" data-flow="candidates">ADAYLAR <i id="flow-candidate-count">0</i></button><button data-flow="open">AÇIK TAKİP <i id="flow-open-count">0</i></button><button data-flow="rejected">SON ELENENLER <i id="flow-reject-count">0</i></button></div><span>Canlı tarama akışı · satıra tıkla ve grafiğe taşı</span></div>
      <div class="prime-flow-table"><div class="prime-flow-row head"><span>VARLIK</span><span>YÖN</span><span>SKOR</span><span>REJİM</span><span>HACİM</span><span>DURUM / İLK KAPI</span><span>ZAMAN</span></div><div id="prime-flow"><div class="desk-empty">Tarama verisi bekleniyor…</div></div></div>
    </section>
  </section>
  <div class="terminal-deep-title"><span>DERİN ANALİZ</span><b>Filtre teşhisi, araştırma ve manuel araçlar</b></div>  <section class="dashboard-head">
    <div>
      <div class="eyebrow">PERPRADAR / PORTFÖY GENEL BAKIŞ</div>
      <h1>Hoş geldin, <em>Trader.</em></h1>
      <p>Piyasa bağlamı, seçilen fırsatlar ve aktif risk aynı masa üzerinde. Önce rejim, sonra işlem planı.</p>
    </div>
    <div class="hero-legend"><span><b>Piyasa</b> görünümü</span><span><b>Radar</b> fırsat seçimi</span><span><b>Plan</b> risk disiplini</span></div>
  </section>
  <div class="cards">
    <div class="card"><div class="k">Net R</div><div class="v mono" id="c-netr">—</div></div>
    <div class="card"><div class="k">Kapanan İşlem</div><div class="v mono" id="c-closed">—</div></div>
    <div class="card"><div class="k">Açık Takip</div><div class="v mono" id="c-open">—</div></div>
    <div class="card"><div class="k">Bugün Sinyal</div><div class="v mono" id="c-today">—</div></div>
    <div class="card"><div class="k">Taranan Coin</div><div class="v mono" id="c-uni">—</div></div>
  </div>
  <div class="desk-grid">
    <section class="box"><h3>✦ FIRSAT RADARI <span style="float:right;font-size:10px;font-family:Inter;font-weight:500;color:var(--mut)">son sinyaller · analize açmak için tıkla</span></h3>
      <div class="radar-list" id="radar-list"><div class="desk-empty">Motor ilk sinyalleri ürettiğinde fırsatlar burada sıralanır.</div></div>
    </section>
    <section class="box"><h3>◉ PİYASA NABZI <span id="pulse-time" style="float:right;font-size:10px;font-family:JetBrains Mono;font-weight:500"></span></h3>
      <div class="market-pulse" id="market-pulse"><div class="desk-empty">Piyasa verisi bekleniyor…</div></div>
    </section>
  </div>
  <div class="box legacy-market-map" style="margin-bottom:14px"><h3>▦ HAREKET HARİTASI <span style="float:right;font-size:10px;font-family:Inter;font-weight:500;color:var(--mut)">24 saatlik en güçlü hareketler</span></h3>
    <div class="heatmap" id="heatmap"><div class="desk-empty">İlk piyasa özeti bekleniyor…</div></div>
  </div>
  <div class="box legacy-gates" style="margin-bottom:14px"><h3>AKTİF FİLTRELER — sinyal üretmek için hepsi izin vermeli</h3>
    <div id="gates" style="padding:10px 14px;display:flex;flex-wrap:wrap;gap:8px"></div>
  </div>
  <div class="box" style="margin-bottom:14px"><h3>FİLTRE TEŞHİSİ <span id="diag-time" style="float:right;font:10px 'JetBrains Mono';color:var(--mut)">ilk tur bekleniyor</span></h3>
    <div class="diag-head"><div class="diag-summary" id="diag-summary"></div><input class="diag-search" id="diag-search" placeholder="Coin veya ret sebebi ara…"></div>
    <div class="diag-section-title">İLK DÜŞÜLEN KAPI — çakışmasız gerçek darboğaz</div>
    <div class="diag-summary" id="diag-first-summary" style="padding:10px 14px;border-bottom:1px solid var(--line)"></div>
    <div class="diag-section-title">SİNYALE EN YAKINLAR — en az engeli kalan coinler</div>
    <div class="diag-events" id="diag-near"><div class="desk-empty">İlk tarama bekleniyor.</div></div>
    <div class="diag-section-title">ADAY AKIŞI — ilk filtreleri geçip sonraki kapıda dönenler</div>
    <div class="diag-events" id="diag-events"><div class="desk-empty">Henüz sonraki kapıda dönen aday yok.</div></div>
    <div class="diag-section-title">SON TARAMA — tüm coinlerin güncel durumu</div>
    <div class="diag-list" id="diag-list"><div class="desk-empty">İlk tarama turunun teşhis verisi bekleniyor…</div></div>
  </div>
  <div class="obs-grid">
    <div class="box"><h3>ADAY PERFORMANSI <span style="float:right;color:var(--mut);font-size:9px">6 / 12 / 24 saat</span></h3><div class="obs-body" id="candidate-effect"><div class="desk-empty">İleri sonuçlar biriktiriliyor…</div></div></div>
    <div class="box"><h3>GÖLGE MTF <span style="float:right;color:var(--mut);font-size:9px">4s → 1s → 15dk</span></h3><div class="obs-body" id="shadow-mtf"><div class="desk-empty">İlk bağlam adayı bekleniyor…</div></div></div>
    <div class="box"><h3>SİSTEM SAĞLIĞI <span id="health-scan" style="float:right;color:var(--mut);font-size:9px">tur bekleniyor</span></h3><div class="obs-body" id="health-sources"><div class="desk-empty">Kaynak ölçümleri bekleniyor…</div></div></div>
  </div>  <div class="box" style="margin-bottom:14px"><h3>🎯 MANUEL SİNYAL — coin ara, üret, gruba gönder ve takibe al</h3>
    <div style="padding:14px">
      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:14px">
        <div class="acwrap"><input id="ms-sym" value="" style="width:190px" placeholder="COIN (örn. BTCUSDT)" autocomplete="off"><div class="acbox" id="ms-ac"></div></div>
        <select id="ms-tf"><option value="15m" selected>15 dakika</option><option value="1h">1 saat</option><option value="4h">4 saat</option></select>
        <button id="btn-ms" class="go">⚡ Sinyal Üret</button>
        <span id="ms-status" style="color:var(--mut);font-size:12px"></span>
      </div>
      <div id="ms-result"></div>
    </div>
  </div>

  <div>
    <div class="box"><h3>AÇIK İŞLEMLER
        <span style="float:right;display:flex;gap:8px">
          <button id="btn-tgtrades" class="ghost" style="font-size:11px;padding:4px 10px">📤 Gruba Gönder</button>
          <button id="btn-cleanup" class="ghost" style="font-size:11px;padding:4px 10px">🧹 Bayatları Temizle</button>
        </span></h3>
      <div class="position-deck" id="position-cards"></div>
      <div class="tlist">
        <div class="thead"><span></span><span>Coin</span><span>Yön</span><span>Giriş</span>
          <span>Stop</span><span>Anlık</span><span>Hedefler</span>
          <span style="text-align:right">Sonuç</span><span></span></div>
        <div id="t-open"><div class="tr-empty">Açık işlem yok — motor sinyal ürettiğinde burada takip edilir.</div></div>
      </div>
    </div>
  </div>
  <div class="disc">⚠️ Bu panel bir analiz aracıdır; alım-satım kararı ve riski kullanıcıya aittir.</div>
</div>

<div class="page" id="pg-desk">
  <section class="workspace-head"><div><div class="eyebrow">PERPRADAR / TRADE DESK</div><h1>Planla, izle, uygula.</h1><p>Tek işlem riskini hesapla; izleyeceğin setup'ları kuyruğa al; alarmı yalnızca senin tanımladığın koşulda çalıştır.</p></div><div class="workspace-badges"><span>1 · PLAN</span><span>2 · İZLE</span><span>3 · TETİKLE</span></div></section>
  <div class="workspace-grid">
    <section class="box risk-box"><h3>RİSK & İŞLEM PLANI <span>hesap makinesi</span></h3><div class="risk-form">
      <label>Sermaye <input id="rp-capital" type="number" min="0" value="1000"><small>USDT</small></label>
      <label>İşlem başı risk <input id="rp-risk" type="number" min="0.1" max="10" step="0.1" value="1"><small>%</small></label>
      <label>Giriş <input id="rp-entry" type="number" min="0" step="any" placeholder="0.0000"><small>USDT</small></label>
      <label>Stop <input id="rp-stop" type="number" min="0" step="any" placeholder="0.0000"><small>USDT</small></label>
      <label>Kaldıraç <input id="rp-lev" type="number" min="1" max="125" value="5"><small>x</small></label>
      <label>Yön <select id="rp-side"><option value="LONG">LONG</option><option value="SHORT">SHORT</option></select></label>
    </div><div class="risk-output" id="risk-output"><div><span>Maks zarar</span><b>—</b></div><div><span>Pozisyon boyutu</span><b>—</b></div><div><span>Gerekli marjin</span><b>—</b></div><div><span>Stop mesafesi</span><b>—</b></div></div><div class="risk-note">Hesap yalnızca plan içindir; borsa komisyonu, slipaj ve likidasyon fiyatı dahil değildir.</div></section>
    <section class="box watch-box"><h3>WATCHLIST / SETUP KUYRUĞU <span id="wl-count">0 coin</span></h3><div class="watch-add"><input id="wl-sym" placeholder="BTCUSDT" autocomplete="off"><select id="wl-tf"><option value="15m">15dk</option><option value="1h">1s</option><option value="4h">4s</option></select><button id="wl-add" class="go">İzle</button></div><div id="watch-list" class="watch-list"><div class="desk-empty">İzlemek istediğin coinleri ekle. Karttan analize geçebilirsin.</div></div></section>
  </div>
  <div class="workspace-grid lower">
    <section class="box alert-box"><h3>AKILLI ALARM KURUCUSU <span>yeni teyitli sinyalde çalışır</span></h3><div class="alert-form"><input id="al-name" placeholder="Kural adı (opsiyonel)"><input id="al-sym" placeholder="Coin veya tüm piyasa"><select id="al-side"><option value="BOTH">Her yön</option><option value="LONG">Sadece LONG</option><option value="SHORT">Sadece SHORT</option></select><label class="score-input">Min skor <input id="al-score" type="number" min="40" max="100" value="75"></label><label class="checkline"><input id="al-tg" type="checkbox"> Telegram'a gönder</label><button id="al-add" class="go">Alarm Kur</button></div><div id="alert-list" class="alert-list"><div class="desk-empty">Alarm yok. Yalnızca işine yarayan setup için kural ekle.</div></div></section>
    <section class="box lab-callout"><h3>PERFORMANS LAB <span>ölçmeden optimize etme</span></h3><div class="lab-copy"><b>Karne artık sadece sonuç listesi değil.</b><p>Skor aralığı, yön, BTC uyumu, OI uyumu ve hedefe ulaşma süresine göre edge’i gör.</p><button id="go-lab" class="ghost">Performans Lab'ı Aç →</button></div></section>
  </div>
  <section class="box command-box"><h3>POZİSYON KOMUTA MERKEZİ <span>canlı risk ve hedef ilerlemesi</span></h3><div id="command-positions" class="command-positions"><div class="desk-empty">Açık pozisyonlar burada canlı risk kartı olarak görünür.</div></div></section>
</div>

<div class="page" id="pg-mkt">
  <div class="cards">
    <div class="card"><div class="k">BTC</div><div class="v mono" id="m-btc">—</div></div>
    <div class="card"><div class="k">ETH</div><div class="v mono" id="m-eth">—</div></div>
    <div class="card"><div class="k">Son Güncelleme</div><div class="v mono" id="m-time" style="font-size:16px">—</div></div>
  </div>
  <div class="grid2">
    <div class="box"><h3>📈 GÜNÜN YÜKSELENLERİ</h3><table><tbody id="t-gain"></tbody></table></div>
    <div class="box"><h3>📉 GÜNÜN DÜŞENLERİ</h3><table><tbody id="t-lose"></tbody></table></div>
  </div>
  <div class="box" style="margin-top:14px"><h3>⚡ AŞIRI FUNDING — SIKIŞMA ADAYLARI</h3>
  <table><tbody id="t-fund"></tbody></table></div>
</div>

<div class="page" id="pg-xau">
  <section class="xau-hero"><div><div class="eyebrow">PERPRADAR / ALTIN MASASI</div><h1>XAU pozisyonun tek ekranda.</h1><p>Yalnızca XAUUSDT işlemini izler. Giriş, pozisyon miktarı ve kaldıraç sunucuda saklanır; bilgisayar kapalıyken telefondan aynı canlı kâr/zararı görebilirsin.</p></div><div class="xau-live-state"><i></i><span id="xau-live-state">CANLI FİYAT BAĞLI</span></div></section>
  <div class="xau-desk-grid">
    <section class="box xau-setup"><h3>POZİSYON BİLGİLERİ <span style="float:right;color:#F5BE4A;font-size:9px">SADECE XAUUSDT</span></h3><div class="xau-setup-body">
      <div class="xau-symbol"><div class="xau-symbol-mark">Au</div><div><b>XAUUSDT</b><span>Binance TradFi Perpetual · emir göndermez</span></div></div>
      <div class="xau-form">
        <label>YÖN<select id="xau-side"><option value="LONG">LONG</option><option value="SHORT">SHORT</option></select></label>
        <label>GİRİŞ FİYATI<input id="xau-entry-in" type="number" step="0.01" value="4279.49"></label>
        <label><span id="xau-amount-label">POZİSYON MİKTARI</span><div class="xau-amount-control"><input id="xau-qty-in" type="number" step="0.001" value="0.16"><select id="xau-unit" aria-label="Pozisyon miktarı birimi"><option value="XAU">XAU</option><option value="USDT">USDT</option></select></div></label>
        <label>KALDIRAÇ<input id="xau-lev-in" type="number" min="1" max="10" step="1" value="3"></label>
        <div class="xau-actions"><button type="button" class="xau-save" id="xau-save">KAYDET VE TAKİBE AL</button><button type="button" class="xau-broadcast" id="xau-broadcast">📤 ANLIK İŞLEMİ GRUBA GÖNDER</button></div>
      </div>
      <div class="xau-note">USDT seçeneği marjini değil, pozisyonun toplam değerini ifade eder ve giriş fiyatından XAU miktarına çevrilir. Bu ekran Binance hesabına bağlanmaz veya pozisyonu kapatmaz.</div>
    </div></section>
    <section class="box xau-monitor">
      <div class="xau-price-head"><div><span>ANLIK MARK FİYATI</span><h2 id="xau-live-price">—</h2></div><span class="xau-price-change" id="xau-change">—</span></div>
      <div class="xau-pnl-main"><div class="xau-pnl-cell"><span>CANLI KÂR / ZARAR</span><b id="xau-pnl">—</b></div><div class="xau-pnl-cell"><span>ROE</span><b id="xau-roe">—</b></div></div>
      <div class="xau-metrics">
        <div class="xau-metric"><span>GİRİŞ</span><b id="xau-entry-view">—</b></div>
        <div class="xau-metric"><span>POZİSYON MİKTARI</span><b id="xau-qty-view">—</b></div>
        <div class="xau-metric"><span>KALDIRAÇ</span><b id="xau-lev-view">—</b></div>
        <div class="xau-metric"><span>TAHMİNİ MARJİN</span><b id="xau-margin">—</b></div>
        <div class="xau-metric"><span>POZİSYON DEĞERİ</span><b id="xau-notional">—</b></div>
        <div class="xau-metric"><span>24S ARALIK</span><b id="xau-range">—</b></div>
      </div>
      <div class="xau-foot"><span id="xau-source">Binance XAUUSDT verisi</span><b id="xau-updated">—</b></div>
    </section>
  </div>
</div>
<div class="page" id="pg-rsi">
  <div class="anbar">
    <span style="color:var(--mut);font-size:12px">Her taramada güncellenir · satıra tıkla → analiz</span>
    <div class="sp" style="flex:1"></div>
    <button id="btn-rsisend">📤 Telegram'a Gönder</button>
  </div>
  <div class="box"><table><thead><tr><th>Coin</th><th>Fiyat</th><th>RSI (14)</th><th>Bölge</th></tr></thead>
  <tbody id="t-rsi"></tbody></table></div>
</div>

<div class="page" id="pg-guide">
  <section class="guide-hero"><div><div class="eyebrow">PERPRADAR / KULLANIM REHBERİ</div><h1>Önce bağlam, sonra plan.</h1><p>Terminal sana emir vermez; piyasa bağlamını, seçilen setup'ı ve planlanan riski görünür kılar. Kararı sen verirsin.</p></div><div class="guide-mark">01<br><span>RUTİN</span></div></section>
  <div class="guide-grid">
    <section class="box guide-card"><h3>GÜNLÜK AKIŞ <span>5 dakikalık rutin</span></h3><ol><li><b>Panel:</b> BTC yönü, aktif filtreler ve Fırsat Radarı'na bak.</li><li><b>Analiz:</b> Coini önce 4s bağlamda, sonra 1s teyitte, en son 15dk tetikte incele.</li><li><b>Trade Desk:</b> Giriş ve stopu yaz; maksimum zararı sermayene göre hesapla.</li><li><b>Takip:</b> Açık işlemi Komuta Merkezi'nden izle; plan dışı müdahale etme.</li></ol></section>
    <section class="box guide-card"><h3>SKORU NASIL OKURSUN? <span>kalite filtresi</span></h3><div class="guide-score"><b>80+</b><span>Güçlü setup</span><b>70–79</b><span>İzlemeye değer</span><b>69↓</b><span>Seçici ol / bekle</span></div><p>Skor tek başına işlem sebebi değildir. BTC bağlamı, zaman dilimi uyumu ve stop mesafesi ile birlikte anlamlıdır.</p></section>
    <section class="box guide-card"><h3>RİSK KURALI <span>terminalin kalbi</span></h3><div class="guide-rule"><b>1R</b><span>Giriş–stop arasındaki planlı zarar.</span><b>TP1</b><span>İlk hedefte parça al, stopu girişe çek.</span><b>Karne</b><span>Setup'ın gerçekten edge üretip üretmediğini ölç.</span></div></section>
    <section class="box guide-card"><h3>SEKMELER <span>ne nerede?</span></h3><div class="guide-tabs"><span><b>Panel</b> canlı piyasa ve pozisyon özeti</span><span><b>Trade Desk</b> risk, watchlist ve alarmlar</span><span><b>Analiz</b> çoklu zaman dilimi karar masası</span><span><b>Performans Lab</b> geçmiş sonuçların kırılımı</span><span><b>Haberler</b> kaynak bazlı akış ve katalizörler</span></div></section>
  </div>
  <div class="guide-note">⚠️ En iyi kullanım: az işlem, net plan, düzenli kayıt. Sinyal olasılıktır; risk yönetimi zorunluluktur.</div>
</div>

<div class="page" id="pg-news">
  <section class="news-hero"><div><div class="eyebrow">PERPRADAR / HABER MASASI</div><h1>Katalizörü gör, gürültüyü ayıkla.</h1><p>Kaynağı seçerek akışı daralt; listeleme etiketi taşıyan başlıkları özellikle kontrol et. Başlığa dokununca orijinal kaynağa geçersin.</p></div><div class="news-badges"><span>CANLI RSS</span><span>KAYNAK FİLTRESİ</span><span>LİSTİNG ETİKETİ</span></div></section>
  <div class="box news-shell"><h3>HABER AKIŞI <span>başlığa tıkla · kaynakta aç</span></h3>
  <div class="feed" id="t-news" style="max-height:70vh"></div></div>
</div>

<div class="page" id="pg-calendar">
  <section class="calendar-hero"><div><div class="eyebrow">PERPRADAR / MAKRO TAKVİM</div><h1>Piyasa hareket etmeden saati bil.</h1><p>Faiz kararları ve FOMC en yüksek öncelikte; ardından enflasyon, istihdam ve büyüme verileri gelir. Tarım verileri ayrı kategoride ve daha düşük öncelikte gösterilir.</p></div><div class="calendar-zone">TÜRKİYE SAATİ · UTC+3</div></section>
  <section class="calendar-spotlights">
    <div class="calendar-spot primary" id="calendar-next"><span class="calendar-spot-label">SIRADAKİ KRİTİK VERİ</span><h3>Takvim yükleniyor…</h3><div class="calendar-spot-time">—</div></div>
    <div class="calendar-spot rate" id="calendar-rate"><span class="calendar-spot-label">FAİZ / FOMC</span><h3>Kontrol ediliyor…</h3><div class="calendar-spot-time">—</div></div>
    <div class="calendar-spot calendar-stat high"><b id="calendar-high-count">—</b><span>YÜKSEK ÖNEM</span></div>
    <div class="calendar-spot calendar-stat rate"><b id="calendar-rate-count">—</b><span>FAİZ / FOMC</span></div>
    <div class="calendar-spot calendar-stat"><b id="calendar-all-count">—</b><span>HAFTALIK OLAY</span></div>
  </section>
  <section class="box calendar-shell">
    <div class="calendar-toolbar" id="calendar-toolbar"><button class="on" data-cal-filter="priority">ÖNCELİKLİ</button><button data-cal-filter="all">TÜM ABD</button><button data-cal-filter="rate">FAİZ / FOMC</button><button data-cal-filter="inflation">ENFLASYON</button><button data-cal-filter="jobs">İSTİHDAM</button><button data-cal-filter="growth">BÜYÜME</button><button data-cal-filter="agriculture">TARIM</button><button class="calendar-refresh" id="calendar-refresh">↻ YENİLE</button></div>
    <div class="calendar-meta" id="calendar-meta">Canlı haftalık takvim hazırlanıyor…</div>
    <div class="calendar-list" id="calendar-list"><div class="calendar-empty">Ekonomik veriler yükleniyor…</div></div>
  </section>
</div>

<div class="page" id="pg-list">
  <div class="cards">
    <div class="card"><div class="k">🟢 Listelemeler</div><div class="v mono" id="l-list" style="color:var(--long)">—</div></div>
    <div class="card"><div class="k">🔴 Delistingler</div><div class="v mono" id="l-delist" style="color:var(--short)">—</div></div>
    <div class="card"><div class="k">🚨 Upbit Yeni</div><div class="v mono" id="l-upbit" style="color:var(--warn)">—</div></div>
  </div>
  <div class="anbar">
    <span style="color:var(--mut);font-size:12px">✔ ile seç · Bültenle gruba gönder</span>
    <div class="sp" style="flex:1"></div>
    <span id="list-count" style="color:var(--mut);font-size:12px;margin-right:10px">0 seçili</span>
    <button id="btn-listall" class="ghost">Tümünü Seç</button>
    <button id="btn-listsend" class="go" disabled>📤 Bülten Gönder</button>
  </div>
  <div class="box"><h3>🚨 LİSTELEME RADARI — Upbit + Binance + OKX listeleme & delisting</h3>
  <div class="feed" id="t-list" style="max-height:65vh"></div></div>
  <div class="disc">⚠️ Listeleme pump'ları çok hızlı ve yüksek risklidir. Upbit (Kore) listelemeleri sık pump katalizörüdür ama çakılış da aynı hızda gelir. Bu panel bilgi amaçlıdır, yatırım tavsiyesi değildir.</div>
</div>

<div class="page" id="pg-an">
  <section class="analysis-hero">
    <div><div class="eyebrow">PERPRADAR / KARAR MASASI</div><h2>Analiz, bağlam ve işlem planı</h2>
      <p>15dk tetik için, 1s teyit için, 4s ise ana piyasa bağlamı için kullanılır. Aynı coin üzerinde periyot değiştirdiğinde grafik ve rapor birlikte yenilenir.</p></div>
    <div class="tf-guide"><span><b>15DK</b>Tetik</span><span><b>1S</b>Teyit</span><span><b>4S</b>Bağlam</span></div>
  </section>
  <div class="anbar analysis-controls">
    <span style="font-family:'Space Grotesk';font-weight:600;color:var(--mut);font-size:12px;letter-spacing:.5px">COIN</span>
    <div class="acwrap"><input id="an-sym" value="BTCUSDT" style="width:180px;font-family:'JetBrains Mono';font-weight:600" placeholder="BTCUSDT" autocomplete="off"><div class="acbox" id="an-ac"></div></div>
    <span style="font-family:'Space Grotesk';font-weight:600;color:var(--mut);font-size:12px;letter-spacing:.5px">PERİYOT</span>
    <select id="an-tf"><option value="5m">5 dakika</option><option value="15m" selected>15 dakika</option><option value="1h">1 saat</option><option value="4h">4 saat</option></select>
    <div class="tf-switch" aria-label="Hızlı zaman dilimi seçimi"><button type="button" class="tf-chip" data-tf="5m">5DK</button><button type="button" class="tf-chip on" data-tf="15m">15DK</button><button type="button" class="tf-chip" data-tf="1h">1S</button><button type="button" class="tf-chip" data-tf="4h">4S</button></div>
    <button id="btn-an">🔎 Analiz Et</button>
    <div class="sp" style="flex:1"></div>
    <span id="an-status" style="color:var(--mut);font-size:12px"></span>
    <button id="btn-ansend" class="go" disabled>📤 Gruba Gönder (Çoklu TF)</button>
  </div>
  <div class="angrid">
    <div id="chartbox">
      <div id="chtabs">
        <button class="chtab on" data-ch="bot">Bot grafiği · plan çizili</button>
        <button class="chtab" data-ch="tv">TradingView</button>
      </div>
      <div id="chartwrap"></div>
      <div id="tvwrap"><div id="tvchart"></div></div>
    </div>
    <div class="box analysis-report"><h3>ANALİZ RAPORU <span id="analysis-tf-label">15DK</span></h3><div id="aninfo"><div class="analysis-empty"><b>Bir coin seç, sonra analiz et.</b><span>Skor, piyasa rejimi, fiyat planı ve indikatörlerin gerekçesi burada tek ekranda oluşur.</span></div></div></div>
  </div>
  <div class="grid2" style="margin-top:14px">
    <div class="box"><h3>📋 COIN BİLGİSİ</h3>
      <div id="coininfo" style="padding:14px;font-family:'JetBrains Mono';font-size:12.5px;line-height:1.9;color:var(--mut)">Analiz yapıldığında bu coine dair kontrat, market cap, tedavül, dolaşım, kategori, ATH bilgileri buraya gelir.</div>
    </div>
    <div class="box"><h3>📰 COİNE ÖZEL HABERLER</h3>
      <div id="coinnews" style="max-height:380px;overflow-y:auto"><div style="padding:14px;color:var(--mut);font-size:12px">Analiz yapıldığında bu coinle ilgili son haberler buraya gelir.</div></div>
    </div>
  </div>
</div>

<div id="tmodal"><div class="tmbox">
  <div class="tmhead"><div><h4 id="tm-sym">—</h4><div class="sub" id="tm-sub"></div></div>
    <button class="tmclose" id="tm-x">✕</button></div>
  <div class="tmbody" id="tm-body"></div>
  <div class="tmfoot">
    <button class="ghost" id="tm-chart">📈 Grafikte aç</button>
    <button class="ghost" id="tm-close" style="color:var(--short)">✕ İşlemi kapat</button>
  </div>
</div></div>

<div class="page" id="pg-karne">
  <div class="box" style="margin-bottom:14px"><h3>PERFORMANS LAB <span>sonuÃ§larÄ± edge'e dÃ¶nÃ¼ÅŸtÃ¼r</span></h3>
    <div class="perfgrid" id="k-perf"></div>
  </div>
  <div id="k-donem" style="font-size:11px;color:var(--mut);margin-bottom:10px"></div>
  <div class="kstats" id="k-stats"></div>
  <div class="box"><h3>KAPANAN İŞLEMLER
      <span style="float:right;display:flex;gap:8px">
        <button id="btn-ktxt" class="ghost" style="font-size:11px;padding:4px 10px">📄 TXT</button>
        <button id="btn-karne" class="ghost" style="font-size:11px;padding:4px 10px">📥 CSV</button>
        <button id="btn-krefresh" class="ghost" style="font-size:11px;padding:4px 10px">↻ Yenile</button>
        <button id="btn-kreset" class="ghost" style="font-size:11px;padding:4px 10px;color:var(--warn)">🗂 Yeni dönem</button>
      </span></h3>
    <div id="k-break" class="kbreak"></div>
    <div style="overflow-x:auto">
    <table><thead><tr><th>Kapanış</th><th>Coin</th><th>Yön</th><th>Kaynak</th><th>Giriş</th><th>Stop</th>
      <th>Skor</th><th>BTC</th><th>Süre</th><th>Sonuç</th><th>R</th></tr></thead>
    <tbody id="k-rows"><tr><td colspan="11" style="color:var(--mut);padding:16px">Henüz kapanan işlem kaydı yok.</td></tr></tbody></table>
    </div>
  </div>
</div>

<div class="page" id="pg-log">
  <div class="box"><h3>CANLI LOG</h3><div class="logbox" id="t-log"></div></div>
</div>

<div class="page" id="pg-set">
  <div class="setgrid" id="setform"></div>
  <div style="margin-top:18px"><button id="btn-save">💾 Ayarları Kaydet</button>
  <span style="color:var(--mut);font-size:12px;margin-left:10px">
  Değişiklikler motor yeniden başlatılınca uygulanır. Risk %3, kaldıraç 25 ile sınırlıdır.</span></div>
</div>

</div></div></div>
<div id="toast"></div>
<script>
const $=q=>document.querySelector(q);
const KEY=localStorage.getItem('pk')||'';
const H={'Content-Type':'application/json','x-panel-key':KEY};
function toast(m,bad){const t=$('#toast');t.textContent=m;
  t.style.borderLeftColor=bad?'var(--short)':'var(--long)';
  t.style.display='block';clearTimeout(t._h);t._h=setTimeout(()=>t.style.display='none',3200)}
async function api(p,opt){const r=await fetch(p,Object.assign({headers:H},opt||{}));
  if(r.status===401){const k=prompt('Panel şifresi:');if(k){localStorage.setItem('pk',k);location.reload()}throw 0}
  return r.json()}
/* nav */
document.querySelectorAll('.nav').forEach(n=>n.onclick=()=>{
  document.querySelectorAll('.nav').forEach(x=>x.classList.remove('on'));
  document.querySelectorAll('.page').forEach(x=>x.classList.remove('on'));
  n.classList.add('on');$('#pg-'+n.dataset.p).classList.add('on');
  n.scrollIntoView({behavior:'smooth',block:'nearest',inline:'center'});
  if(n.dataset.p==='set')loadCfg();
  if(n.dataset.p==='desk')loadWorkspace();
  if(n.dataset.p==='karne')loadKarne();
  if(n.dataset.p==='calendar')loadEconomicCalendar(false);
  if(n.dataset.p==='xau')loadXauTracker(false);
  if(n.dataset.p==='an'&&window._chart)setTimeout(()=>window._chart.applyOptions({}),50);
});
/* XAUUSDT Altın Masası — genel coin sisteminden bağımsız */
window._xauDesk={loaded:false,busy:false,dirty:false,unit:'XAU'};
function xauNumber(v,d){const n=Number(v);return Number.isFinite(n)?n.toLocaleString('tr-TR',{minimumFractionDigits:d,maximumFractionDigits:d}):'—'}
function xauSigned(v,d,suffix){const n=Number(v);if(!Number.isFinite(n))return '—';return (n>=0?'+':'')+xauNumber(n,d)+(suffix||'')}
function configureXauUnit(next,convert){const st=window._xauDesk,input=$('#xau-qty-in'),entry=Number($('#xau-entry-in').value),old=st.unit||'XAU';if(convert&&old!==next&&Number.isFinite(Number(input.value))&&entry>0){input.value=next==='USDT'?(Number(input.value)*entry).toFixed(2):(Number(input.value)/entry).toFixed(6)}input.step=next==='USDT'?'0.01':'0.001';input.min=next==='USDT'?'1':'0.001';$('#xau-amount-label').textContent='POZİSYON MİKTARI ('+next+')';st.unit=next}
function renderXauTracker(d,fillForm){if(!d||!d.ok)return;const topPrice=$("#command-gold-price"),topChange=$("#command-gold-change"),topCh=Number(d.change_24h);if(topPrice)topPrice.textContent=primeFmt(d.price,"XAUUSDT");if(topChange){topChange.textContent=(topCh>=0?"+":"")+topCh.toFixed(2)+"% · Binance XAUUSDT";topChange.className=topCh>0?"pos":topCh<0?"neg":""}const pos=Number(d.pnl)>=0;$('#xau-live-price').textContent=xauNumber(d.price,2)+' USDT';const ch=$('#xau-change');ch.textContent=xauSigned(d.change_24h,2,'% · 24S');ch.classList.toggle('neg',Number(d.change_24h)<0);const pnl=$('#xau-pnl'),roe=$('#xau-roe');pnl.textContent=xauSigned(d.pnl,2,' USDT');roe.textContent=xauSigned(d.roe,2,'%');[pnl,roe].forEach(x=>{x.classList.toggle('pos',pos);x.classList.toggle('neg',!pos)});$('#xau-entry-view').textContent=xauNumber(d.entry,2);$('#xau-qty-view').textContent=xauNumber(d.qty,6)+' XAU';$('#xau-lev-view').textContent=xauNumber(d.leverage,0)+'x '+d.side;$('#xau-margin').textContent=xauNumber(d.margin,2)+' USDT';$('#xau-notional').textContent=xauNumber(d.notional,2)+' USDT';$('#xau-range').textContent=xauNumber(d.low_24h,2)+' – '+xauNumber(d.high_24h,2);$('#xau-source').textContent=d.source||'Binance XAUUSDT';$('#xau-updated').textContent=(d.stale?'ÖNBELLEK · ':'')+(d.updated||'—');$('#xau-live-state').textContent=d.stale?'SON FİYAT / BAĞLANTI BEKLENİYOR':'CANLI FİYAT BAĞLI';if(fillForm&&!window._xauDesk.dirty){const unit=d.amount_unit||'XAU';$('#xau-side').value=d.side;$('#xau-entry-in').value=d.entry;$('#xau-unit').value=unit;$('#xau-qty-in').value=d.amount??d.qty;$('#xau-lev-in').value=d.leverage;window._xauDesk.unit=unit;configureXauUnit(unit,false)}window._xauDesk.loaded=true}
async function loadXauTracker(fillForm){const st=window._xauDesk;if(st.busy)return;st.busy=true;try{const d=await api('/api/xau-tracker');if(!d.ok)throw new Error(d.msg||'XAU fiyatı alınamadı');renderXauTracker(d,fillForm||!st.loaded)}catch(e){$('#xau-live-state').textContent='FİYAT BAĞLANTISI BEKLENİYOR'}finally{st.busy=false}}
['#xau-side','#xau-entry-in','#xau-qty-in','#xau-lev-in'].forEach(id=>{const el=$(id);if(el)el.oninput=()=>window._xauDesk.dirty=true});
if($('#xau-unit'))$('#xau-unit').onchange=e=>{configureXauUnit(e.target.value,true);window._xauDesk.dirty=true};
if($('#xau-save'))$('#xau-save').onclick=async()=>{const b=$('#xau-save'),body={side:$('#xau-side').value,entry:Number($('#xau-entry-in').value),amount:Number($('#xau-qty-in').value),amount_unit:$('#xau-unit').value,leverage:Number($('#xau-lev-in').value)};b.disabled=true;b.textContent='KAYDEDİLİYOR…';try{const d=await api('/api/xau-tracker',{method:'POST',body:JSON.stringify(body)});toast(d.msg,!d.ok);if(d.ok){window._xauDesk.dirty=false;renderXauTracker(d,true);b.textContent='✓ TAKİP AKTİF'}}catch(e){toast('XAU pozisyonu kaydedilemedi',true);b.textContent='KAYDET VE TAKİBE AL'}finally{setTimeout(()=>{b.disabled=false;b.textContent='KAYDET VE TAKİBE AL'},1500)}};
if($('#xau-broadcast'))$('#xau-broadcast').onclick=async()=>{const b=$('#xau-broadcast');b.disabled=true;b.textContent='GÖNDERİLİYOR…';try{if(window._xauDesk.dirty){const body={side:$('#xau-side').value,entry:Number($('#xau-entry-in').value),amount:Number($('#xau-qty-in').value),amount_unit:$('#xau-unit').value,leverage:Number($('#xau-lev-in').value)},saved=await api('/api/xau-tracker',{method:'POST',body:JSON.stringify(body)});if(!saved.ok)throw new Error(saved.msg||'Pozisyon kaydedilemedi');window._xauDesk.dirty=false;renderXauTracker(saved,true)}const d=await api('/api/xau-tracker/broadcast',{method:'POST'});toast(d.msg,!d.ok);b.textContent=d.ok?'✓ GRUBA GÖNDERİLDİ':'TEKRAR DENE'}catch(e){toast(e.message||'XAU işlemi gruba gönderilemedi',true);b.textContent='TEKRAR DENE'}finally{setTimeout(()=>{b.disabled=false;b.textContent='📤 ANLIK İŞLEMİ GRUBA GÖNDER'},1800)}};
setInterval(()=>loadXauTracker(false),10000);loadXauTracker(false);
/* start/stop */
$('#btn-start').onclick=async()=>{const r=await api('/api/start',{method:'POST'});toast(r.msg,!r.ok)};
$('#btn-stop').onclick=async()=>{const r=await api('/api/stop',{method:'POST'});toast(r.msg)};
$('#btn-rsisend').onclick=async()=>{const r=await api('/api/rsi/send',{method:'POST'});toast(r.msg,!r.ok)};
/* trade desk: kalıcı watchlist, alarm ve işlem planı */
window._workspace={watchlist:[],alerts:[]};
function wsNum(v){return Number(v)||0}
function wsPrice(v){
  if(!isFinite(v))return '—';
  return v>=1000?v.toLocaleString('en-US',{maximumFractionDigits:2}):v.toLocaleString('en-US',{maximumFractionDigits:6});
}
function calcRiskPlan(){
  const capital=wsNum($('#rp-capital').value), risk=wsNum($('#rp-risk').value);
  const entry=wsNum($('#rp-entry').value), stop=wsNum($('#rp-stop').value), lev=Math.max(1,wsNum($('#rp-lev').value));
  const out=$('#risk-output');
  if(!capital||!risk||!entry||!stop||entry===stop){
    out.innerHTML='<div><span>Maks zarar</span><b>—</b></div><div><span>Pozisyon boyutu</span><b>—</b></div><div><span>Gerekli marjin</span><b>—</b></div><div><span>Stop mesafesi</span><b>—</b></div>';
    return;
  }
  const maxLoss=capital*risk/100, distance=Math.abs(entry-stop), qty=maxLoss/distance;
  const notional=qty*entry, margin=notional/lev, distPct=distance/entry*100;
  const marginColor=margin>capital?'var(--short)':'var(--long)';
  out.innerHTML='<div><span>Maks zarar</span><b style="color:var(--short)">-'+wsPrice(maxLoss)+' USDT</b></div>'
    +'<div><span>Pozisyon boyutu</span><b>'+wsPrice(qty)+' adet</b><small>'+wsPrice(notional)+' USDT nominal</small></div>'
    +'<div><span>Gerekli marjin</span><b style="color:'+marginColor+'">'+wsPrice(margin)+' USDT</b><small>'+lev+'x kaldıraç</small></div>'
    +'<div><span>Stop mesafesi</span><b>'+distPct.toFixed(2)+'%</b><small>'+wsPrice(distance)+' USDT fark</small></div>';
}
function renderWorkspace(){
  const d=window._workspace||{}, watch=d.watchlist||[], alerts=d.alerts||[];
  $('#wl-count').textContent=watch.length+' coin';
  $('#watch-list').innerHTML=watch.length?watch.map(x=>
    '<div class="watch-row"><button type="button" class="watch-open" data-watch="'+eh(x.id)+'"><b>'+eh(x.symbol)+'</b><span>'+eh(x.tf||'15m')+' analizini aç</span></button><button class="watch-del ghost" title="Listeden kaldır" data-wdel="'+eh(x.id)+'">×</button></div>'
  ).join(''):'<div class="desk-empty">İzlemek istediğin coinleri ekle. Karttan analize geçebilirsin.</div>';
  $('#alert-list').innerHTML=alerts.length?alerts.map(x=>{
    const state=x.enabled!==false, target=x.symbol||'Tüm piyasa', side=x.side==='BOTH'?'her yön':x.side;
    return '<div class="alert-row '+(state?'':'off')+'"><div><b>'+eh(x.name||target)+'</b><span>'+eh(target)+' · '+eh(side)+' · '+eh(x.min_score)+'+ skor'+(x.telegram?' · Telegram':'')+'</span></div><div><button class="alert-toggle ghost" data-atoggle="'+eh(x.id)+'">'+(state?'Açık':'Kapalı')+'</button><button class="alert-del ghost" data-adel="'+eh(x.id)+'">×</button></div></div>';
  }).join(''):'<div class="desk-empty">Alarm yok. Yalnızca işine yarayan setup için kural ekle.</div>';
  document.querySelectorAll('[data-watch]').forEach(b=>b.onclick=()=>{
    const x=watch.find(v=>v.id===b.dataset.watch);if(!x)return;
    $('#an-tf').value=x.tf||'15m'; if(window.setAnalysisTf) setAnalysisTf(x.tf||'15m',false); window.goAn(x.symbol);
  });
  document.querySelectorAll('[data-wdel]').forEach(b=>b.onclick=async()=>{
    const r=await api('/api/watchlist/'+encodeURIComponent(b.dataset.wdel),{method:'DELETE'});toast(r.msg,!r.ok);if(r.ok)loadWorkspace();
  });
  document.querySelectorAll('[data-atoggle]').forEach(b=>b.onclick=async()=>{
    const r=await api('/api/alerts/'+encodeURIComponent(b.dataset.atoggle)+'/toggle',{method:'POST'});if(r.ok)loadWorkspace();else toast(r.msg,true);
  });
  document.querySelectorAll('[data-adel]').forEach(b=>b.onclick=async()=>{
    const r=await api('/api/alerts/'+encodeURIComponent(b.dataset.adel),{method:'DELETE'});toast(r.msg,!r.ok);if(r.ok)loadWorkspace();
  });
}
async function loadWorkspace(){
  try{const r=await api('/api/workspace');if(r.ok){window._workspace=r;renderWorkspace();}}
  catch(e){}
}
function renderCommandPositions(trades){
  const box=$('#command-positions'); if(!box)return;
  box.innerHTML=trades.length?trades.map(t=>{
    const r=t.r==null?null:+t.r, side=String(t.side||'LONG').toLowerCase();
    const col=r==null?'var(--mut)':r>=0?'var(--long)':'var(--short)';
    return '<button type="button" class="command-card '+side+'" data-command="'+eh(t.sym)+'"><div class="ctop"><b class="csym">'+eh(t.sym)+'</b><span class="cside position-side '+side+'">'+eh(t.side)+'</span></div><div class="cvals"><span>Giriş <b>'+eh(t.entry)+'</b></span><span>Stop <b>'+eh(t.sl)+'</b></span><span>Anlık <b>'+eh(t.last)+'</b></span></div><div class="cfoot"><i class="riskrail"><em style="width:'+Math.max(0,Math.min(100,+t.prog||0))+'%"></em></i><b style="color:'+col+'">'+(r==null?'—':(r>0?'+':'')+r.toFixed(2)+'R')+'</b></div></button>';
  }).join(''):'<div class="desk-empty">Açık pozisyonlar burada canlı risk kartı olarak görünür.</div>';
  box.querySelectorAll('[data-command]').forEach(b=>b.onclick=()=>openTrade(b.dataset.command));
}
['#rp-capital','#rp-risk','#rp-entry','#rp-stop','#rp-lev','#rp-side'].forEach(q=>$(q).addEventListener('input',calcRiskPlan));
$('#wl-add').onclick=async()=>{
  const symbol=$('#wl-sym').value.trim().toUpperCase();if(!symbol){toast('Önce coin yaz.',true);return;}
  const r=await api('/api/watchlist',{method:'POST',body:JSON.stringify({symbol:symbol,tf:$('#wl-tf').value})});
  toast(r.msg,!r.ok);if(r.ok){$('#wl-sym').value='';loadWorkspace();}
};
$('#wl-sym').onkeydown=e=>{if(e.key==='Enter')$('#wl-add').click()};
$('#al-add').onclick=async()=>{
  const r=await api('/api/alerts',{method:'POST',body:JSON.stringify({name:$('#al-name').value.trim(),symbol:$('#al-sym').value.trim().toUpperCase(),side:$('#al-side').value,min_score:wsNum($('#al-score').value),telegram:$('#al-tg').checked})});
  toast(r.msg,!r.ok);if(r.ok){$('#al-name').value='';$('#al-sym').value='';loadWorkspace();}
};
$('#go-lab').onclick=()=>document.querySelector('[data-p=karne]').click();
calcRiskPlan();loadWorkspace();
// ---- haber akışı: üstte kaynak şeridi, altında o kaynağın başlıkları ----
window._newsData = window._newsData || [];
window._newsSrc = null;
function renderNews(){
  var data = window._newsData || [], sites = {}, order = [];
  data.forEach(function(n){
    var p = String(n.src).split(' · ');
    n._site = p[0]; n._cat = p[1] || null;
    if(!sites[n._site]){ sites[n._site] = {items:[], cats:{}, catOrder:[]}; order.push(n._site); }
    var S = sites[n._site];
    S.items.push(n);
    if(n._cat){
      if(!S.cats[n._cat]){ S.cats[n._cat] = []; S.catOrder.push(n._cat); }
      S.cats[n._cat].push(n);
    }
  });
  if(window._newsSite && !sites[window._newsSite]){ window._newsSite = null; window._newsCat = null; }
  var cur = window._newsSite ? sites[window._newsSite] : null;
  if(window._newsCat && (!cur || !cur.cats[window._newsCat])) window._newsCat = null;

  var bar = '<div class="srcbar"><span class="srcchip' + (window._newsSite===null?' on':'')
    + '" data-site="">Tümü <i>' + data.length + '</i></span>'
    + order.map(function(site){
        return '<span class="srcchip' + (window._newsSite===site?' on':'')
          + '" data-site="' + site + '">' + site
          + ' <i>' + sites[site].items.length + '</i></span>';
      }).join('') + '</div>';

  var catbar = '';
  if(cur && cur.catOrder.length){
    catbar = '<div class="catbar"><span class="catchip' + (window._newsCat===null?' on':'')
      + '" data-cat="">Hepsi</span>'
      + cur.catOrder.map(function(c){
          return '<span class="catchip' + (window._newsCat===c?' on':'') + '" data-cat="' + c
            + '">' + c + ' <i>' + cur.cats[c].length + '</i></span>';
        }).join('') + '</div>';
  }

  var list = data;
  if(cur) list = window._newsCat ? cur.cats[window._newsCat] : cur.items;
  var rows = list.map(function(n){
    var label = window._newsSite ? (n._cat ? n._cat + ' · ' : '') : (n.src + ' · ');
    return '<div class="newsrow"><div class="nwmain" data-l="' + n.link
      + '" onclick="window.open(this.dataset.l)">'
      + '<div class="src' + (n.listing?' hot':'') + '">' + (n.listing?'🚀 ':'')
      + label + n.time + '</div><div>' + n.title + '</div></div>'
      + '<button class="nwsend" data-l="' + n.link + '" title="Gruba gönder">📤</button></div>';
  }).join('');

  $('#t-news').innerHTML = bar + catbar + (rows ||
    '<div style="padding:16px;color:var(--mut)">Motor başlatılınca haber akışı başlar.</div>');
}
window._newsSite = null; window._newsCat = null;
document.addEventListener('click', async function(ev){
  if(!ev.target.closest) return;
  var site = ev.target.closest('.srcchip');
  if(site){ window._newsSite = site.dataset.site || null; window._newsCat = null; renderNews(); return; }
  var cat = ev.target.closest('.catchip');
  if(cat){ window._newsCat = cat.dataset.cat || null; renderNews(); return; }
  var snd = ev.target.closest('.nwsend');
  if(snd){
    ev.stopPropagation();
    if(!confirm('Bu haber Telegram grubuna gönderilsin mi?')) return;
    snd.disabled = true; snd.textContent = '⏳';
    var r = await api('/api/news/broadcast',{method:'POST',
      body:JSON.stringify({link: snd.dataset.l})});
    toast(r.msg, !r.ok);
    snd.disabled = false; snd.textContent = r.ok ? '✅' : '📤';
  }
});
// ---- işlem detay penceresi ----
window._tradeMap = {};
function btcTxt(v){ return v===1?'YUKARI':(v===-1?'AŞAĞI':'kararsız'); }
function openTrade(sym){
  var t = window._tradeMap[sym];
  if(!t) return;
  var rtxt = t.r===null?'—':((t.r>0?'+':'')+t.r+'R');
  var rcol = t.r===null?'var(--mut)':(t.r>=0?'var(--long)':'var(--short)');
  $('#tm-sym').textContent = t.sym;
  $('#tm-sub').innerHTML = t.side + ' · ' + t.age + ' açık · başladı ' + (t.acilis||'—');
  var tps = (t.tpinfo||[]).map(function(o,i){
    var hit = t.hits && t.hits[i];
    return '<div class="tmtp'+(hit?' hit':'')+'">'
      + '<em>'+(i+1)+'. hedef'+(hit?' ✓ alındı':'')+'</em>'
      + '<span>'+o.p+' <i style="font-style:normal;color:var(--mut);font-size:11px">%'
      + o.pct+(o.r!=null?(' · '+o.r+'R'):'')+'</i></span></div>';
  }).join('');
  $('#tm-body').innerHTML =
      '<div class="tmgrid">'
    +   '<div class="tmi"><b>Anlık sonuç</b><span style="color:'+rcol+';font-weight:700">'
    +     (t.pctnow===null||t.pctnow===undefined?'—':((t.pctnow>0?'+':'')+'%'+t.pctnow))
    +     ' <i style="font-style:normal;font-size:11px;opacity:.75">'+rtxt+'</i></span></div>'
    +   '<div class="tmi"><b>Anlık fiyat</b><span>'+t.last+'</span></div>'
    +   '<div class="tmi"><b>Giriş</b><span>'+t.entry+'</span></div>'
    +   '<div class="tmi"><b>Geçerli stop</b><span>'+t.sl+(t.be?' <i style="color:var(--long);font-size:10px;font-style:normal">giriş</i>':'')+'</span></div>'
    +   '<div class="tmi"><b>İlk stop</b><span style="color:var(--mut)">'+(t.sl0||'—')+'</span></div>'
    +   '<div class="tmi"><b>Hedefe ilerleme</b><span>%'+(t.prog||0)+'</span></div>'
    +   '<div class="tmi"><b>Giriş skoru</b><span>'+(t.skor==null?'—':t.skor)+'</span></div>'
    +   '<div class="tmi"><b>Zaman dilimi</b><span>'+(t.tf||'—')+'</span></div>'
    +   '<div class="tmi"><b>Açılışta BTC 15dk</b><span style="font-size:12px">'+btcTxt(t.btc15)+'</span></div>'
    +   '<div class="tmi"><b>Açılışta BTC 1sa</b><span style="font-size:12px">'+btcTxt(t.btc1h)+'</span></div>'
    +   (t.oi==null?'':('<div class="tmi" style="grid-column:1/-1"><b>Açık pozisyon (OI)</b>'
        + '<span style="font-size:12px;color:'+(t.oibias&&t.oibias!=='neutral'
            ?(t.oibias===(t.side==='LONG'?'long':'short')?'var(--long)':'var(--short)')
            :'var(--text)')+'">%'+(t.oi>0?'+':'')+t.oi+' · '+t.oilabel+'</span></div>'))
    + '</div>'
    + '<div class="tmsec"><h5>Hedefler</h5>'+tps+'</div>'
    + '<div class="tmsec"><h5>Durum</h5><div style="font-size:12px;color:'
    + (t.be?'var(--long)':'var(--mut)')+'">'
    + (t.be?(t.tp+'. hedef alındı — stop girişe çekildi. Bu işlem artık zarar yazamaz; fiyat girişe dönerse başabaş kapanır.')
           :'Henüz hedef alınmadı. Stop yenilirse riskin tamamı kaybedilir (−1R).')
    + '</div></div>';
  $('#tm-chart').onclick = function(){ closeTM(); window.goAn(t.sym); };
  $('#tm-close').onclick = async function(){
    if(!confirm(t.sym+' işlemini kapatmak istiyor musun?')) return;
    var r = await api('/api/trade/close',{method:'POST',body:JSON.stringify({symbol:t.sym})});
    toast(r.msg,!r.ok); if(r.ok) closeTM();
  };
  document.getElementById('tmodal').classList.add('on');
}
function closeTM(){ document.getElementById('tmodal').classList.remove('on'); }
document.addEventListener('click', function(ev){
  if(!ev.target.closest) return;
  if(ev.target.id==='tm-x' || ev.target.id==='tmodal'){ closeTM(); return; }
  if(ev.target.closest('.closetr')) return;
  var card = ev.target.closest('.trow');
  if(card && card.dataset.sym) openTrade(card.dataset.sym);
});
document.addEventListener('keydown', function(e){ if(e.key==='Escape') closeTM(); });
// ---- karne ----
function kfmt(v){ return (v>0?'+':'')+v.toFixed(2)+'R'; }
function kcol(v){ return v>0?'var(--long)':(v<0?'var(--short)':'var(--mut)'); }
function kgroup(rows, keyfn){
  var g={}; rows.forEach(function(r){ var k=keyfn(r); if(k===null)return;
    if(!g[k])g[k]={n:0,r:0,w:0}; g[k].n++; g[k].r+=r.r; if(r.r>0)g[k].w++; });
  return g;
}
function kblock(title, g){
  var keys=Object.keys(g); if(!keys.length) return '';
  return '<div class="kb"><h4>'+title+'</h4>'+keys.map(function(k){
    var d=g[k], wr=d.n?Math.round(d.w/d.n*100):0;
    return '<div class="kbrow"><span style="color:var(--mut)">'+k+'</span>'
      + '<span>'+d.n+' işlem · %'+wr+' · <b style="color:'+kcol(d.r)+'">'+kfmt(d.r)+'</b></span></div>';
  }).join('')+'</div>';
}
async function loadKarne(){
  var d = await api('/api/journal');
  var rows = (d && d.rows) || [];
  if(!rows.length){
    $('#k-stats').innerHTML='<div class="kcard"><b>Kayıt</b><span>0</span><em>İşlem kapandıkça burada birikir</em></div>';
    $('#k-break').innerHTML='';
    $('#k-perf').innerHTML='<div class="pcell zero"><div class="pv">—</div><div class="pk">Kayıt yok</div><div class="pn">işlem kapandıkça dolar</div></div>';
    $('#k-rows').innerHTML='<tr><td colspan="10" style="color:var(--mut);padding:16px">Henüz kapanan işlem kaydı yok.</td></tr>';
    return;
  }
  var n=rows.length, net=0, win=0, loss=0, be=0, dur=0, best=rows[0], worst=rows[0];
  rows.forEach(function(r){
    net+=r.r; dur+=(r.sure_dk||0);
    if(r.r>0)win++; else if(r.r<0)loss++; else be++;
    if(r.r>best.r)best=r; if(r.r<worst.r)worst=r;
  });
  var wr=Math.round(win/n*100), avg=net/n, avgd=Math.round(dur/n);
  if(d.donem_basi){
    var dv=document.getElementById('k-donem');
    if(dv) dv.textContent='Bu dönem '+d.donem_basi+' tarihinde başladı';
  }
  $('#k-stats').innerHTML=
     '<div class="kcard"><b>Net sonuç</b><span style="color:'+kcol(net)+'">'+kfmt(net)+'</span><em>'+n+' kapanan işlem</em></div>'
   + '<div class="kcard"><b>İsabet</b><span>%'+wr+'</span><em>'+win+' kâr · '+loss+' zarar · '+be+' başabaş</em></div>'
   + '<div class="kcard"><b>İşlem başına</b><span style="color:'+kcol(avg)+'">'+kfmt(avg)+'</span><em>ortalama sonuç</em></div>'
   + '<div class="kcard"><b>Ortalama süre</b><span>'+(avgd>=60?(Math.floor(avgd/60)+'s '+(avgd%60)+'d'):(avgd+'dk'))+'</span><em>açılıştan kapanışa</em></div>'
   + '<div class="kcard"><b>En iyi</b><span style="color:var(--long)">'+kfmt(best.r)+'</span><em>'+best.coin+' '+best.yon+'</em></div>'
   + '<div class="kcard"><b>En kötü</b><span style="color:var(--short)">'+kfmt(worst.r)+'</span><em>'+worst.coin+' '+worst.yon+'</em></div>';

  (function(){
    var simdi=Date.now();
    function don(gun){
      var g = rows.filter(function(r){
        if(gun===null) return true;
        if(!r.kapanis) return false;
        var t=Date.parse(String(r.kapanis).replace(' ','T'));
        return isFinite(t) && (simdi - t) <= gun*86400000;
      });
      return {n:g.length, r:g.reduce(function(a,x){return a+(+x.r||0);},0)};
    }
    var donemler=[['Bugün',1],['7 gün',7],['30 gün',30],['Tümü',null]];
    $('#k-perf').innerHTML = donemler.map(function(d){
      var v=don(d[1]);
      var cls = (v.n===0||Math.abs(v.r)<0.005)?'zero':(v.r>0?'up':'dn');
      return '<div class="pcell '+cls+'"><div class="pv">'
        + (v.n===0?'—':((v.r>0?'+':'')+v.r.toFixed(2)+'R'))
        + '</div><div class="pk">'+d[0]+'</div>'
        + '<div class="pn">'+v.n+' işlem</div></div>';
    }).join('');
  })();
  $('#k-break').innerHTML =
      kblock('Kaynağa göre', kgroup(rows, function(r){
        return r.kaynak==='MANUEL'?'Manuel seçimlerim':'Sistem sinyalleri'; }))
    + kblock('Yöne göre', kgroup(rows, function(r){ return r.yon||null; }))
    + kblock('Skora göre', kgroup(rows, function(r){
        if(r.skor===null||r.skor===undefined||r.skor==='')return null;
        var v=+r.skor; return v>=85?'85+':(v>=80?'80-84':'80 altı'); }))
    + kblock('Açık pozisyon (OI) uyumu', kgroup(rows, function(r){
        if(!r.oi_uyum) return null;
        return r.oi_uyum==='uyumlu'?'OI sinyali destekliyor':'OI sinyale ters'; }))
    + kblock('BTC yönüyle uyum', kgroup(rows, function(r){
        if(r.btc15===''||r.btc15===null||r.btc15===undefined)return null;
        var b=+r.btc15; if(b===0)return 'BTC kararsız';
        var uyum=(b===1&&r.yon==='LONG')||(b===-1&&r.yon==='SHORT');
        return uyum?'BTC ile aynı yön':'BTC ile ters yön'; }))
    + kblock('İlk hedefe ulaşma süresi', kgroup(rows, function(r){
        if(r.tp1_dk==null) return 'Hiç hedef görmedi';
        var m=+r.tp1_dk; return m<60?'1 saatten kısa':(m<180?'1-3 saat':'3 saatten uzun'); }))
    + kblock('Sonuç türüne göre', kgroup(rows, function(r){
        var t=String(r.sonuc||''); 
        if(t.indexOf('STOP')>=0)return 'Stop';
        if(t.indexOf('BAŞABAŞ')>=0)return 'Başabaş';
        return 'Hedef'; }));

  $('#k-rows').innerHTML = rows.map(function(r){
    var btc = r.btc15===1?'↑':(r.btc15===-1?'↓':'≈');
    var sd = r.sure_dk||0, st = sd>=60?(Math.floor(sd/60)+'s '+(sd%60)+'d'):(sd+'dk');
    return '<tr><td class="mono" style="color:var(--mut)">'+(r.kapanis||'')+'</td>'
      + '<td class="mono">'+r.coin+'</td><td>'+badge(r.yon)+'</td>'
      + '<td style="font-size:10px;color:'+(r.kaynak==='MANUEL'?'var(--blue)':'var(--mut)')+'">'
        + (r.kaynak||'SİSTEM')+'</td>'
      + '<td class="mono">'+r.giris+'</td><td class="mono">'+r.stop+'</td>'
      + '<td class="mono">'+(r.skor==null?'—':r.skor)+'</td>'
      + '<td class="mono" style="color:var(--mut)">'+btc+'</td>'
      + '<td class="mono" style="color:var(--mut)">'+st+'</td>'
      + '<td style="font-size:12px">'+(r.sonuc||'')+'</td>'
      + '<td class="mono" style="color:'+kcol(r.r)+';font-weight:700">'+kfmt(r.r)+'</td></tr>';
  }).join('');
}
async function dlKarne(url, name){
  try{
    const r = await fetch(url, {headers:H});
    if(r.status===401){ toast('Panel şifresi gerekli — sayfayı yenile',true); return; }
    const txt = await r.text();
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([txt],{type:'text/plain;charset=utf-8'}));
    a.download = name; document.body.appendChild(a); a.click();
    setTimeout(()=>{URL.revokeObjectURL(a.href); a.remove();}, 500);
    toast('İndirildi: '+name);
  }catch(e){ toast('İndirilemedi: '+e, true); }
}
function kstamp(){ const d=new Date(); return d.getFullYear()+String(d.getMonth()+1).padStart(2,'0')+String(d.getDate()).padStart(2,'0'); }
$('#btn-karne').onclick=()=>dlKarne('/api/journal.csv','perpradar_karne_'+kstamp()+'.csv');
$('#btn-ktxt').onclick=()=>dlKarne('/api/journal.txt','perpradar_karne_'+kstamp()+'.txt');
$('#btn-krefresh').onclick=loadKarne;
$('#btn-kreset').onclick=async()=>{
  if(!confirm('Karne ARŞİVLENİP sıfırlanacak — eski kayıtlar silinmez, sunucuda dosyaya yazılır. Yeni bir ölçüm dönemi başlayacak. Devam edilsin mi?'))return;
  const b=$('#btn-kreset'); b.disabled=true; b.textContent='Arşivleniyor…';
  const r=await api('/api/journal/reset',{method:'POST'});
  toast(r.msg,!r.ok);
  b.disabled=false; b.textContent='🗂 Yeni dönem';
  loadKarne();
};
$('#btn-tgtrades').onclick=async()=>{
  if(!confirm('Şu an açık olan tüm işlemlerin durumu (giriş, stop, anlık fiyat, R) Telegram grubuna gönderilecek. Devam edilsin mi?'))return;
  const b=$('#btn-tgtrades'); b.disabled=true; b.textContent='Gönderiliyor…';
  const r=await api('/api/trades/broadcast',{method:'POST'});
  toast(r.msg,!r.ok);
  b.disabled=false; b.textContent='📤 Gruba Gönder';
};
$('#btn-cleanup').onclick=async()=>{
  if(!confirm('Takipte kalmış bayat işlemleri temizlemek istiyor musun? Sadece çoktan sonuçlanmış (stop/TP geçmiş) ya da 24 saatten uzun süredir açık işlemler kapatılır — canlı işlemlere dokunulmaz.'))return;
  $('#btn-cleanup').disabled=true;
  const r=await api('/api/trade/cleanup',{method:'POST'});
  toast(r.msg,!r.ok);
  $('#btn-cleanup').disabled=false;
};
// ---- coin otomatik tamamlama (sadece geçerli USDT-perp) ----
let _symCache=null,_symTime=0;
async function loadSymbols(){
  if(_symCache&&Date.now()-_symTime<300000)return _symCache;
  try{const d=await api('/api/symbols');if(d.ok){_symCache=d.symbols;_symTime=Date.now();}}catch(e){}
  return _symCache||[];
}
function fmtVol(v){
  if(v>=1e9)return(v/1e9).toFixed(1)+'B';
  if(v>=1e6)return(v/1e6).toFixed(1)+'M';
  if(v>=1e3)return(v/1e3).toFixed(0)+'K';
  return v.toFixed(0);
}
function attachAutocomplete(inputId,boxId,onPick){
  const inp=$('#'+inputId),box=$('#'+boxId);let sel=-1,items=[];
  async function render(){
    const q=inp.value.trim().toUpperCase();
    const syms=await loadSymbols();
    items=syms.filter(s=>s.sym.includes(q)).slice(0,30);
    if(!items.length||!q){box.classList.remove('on');return}
    box.innerHTML=items.map((s,i)=>{
      const cls=s.chg>=0?'up':'dn',sign=s.chg>=0?'+':'';
      const lowvol=s.vol<1e6?' ⚠️':'';
      return '<div class="acitem'+(i===sel?' sel':'')+'" data-sym="'+s.sym+'"><span class="sym">'+s.sym+lowvol+'</span><span class="meta">'+fmtVol(s.vol)+'$<br><span class="'+cls+'">'+sign+s.chg.toFixed(1)+'%</span></span></div>';
    }).join('');
    box.classList.add('on');
    box.querySelectorAll('.acitem').forEach(el=>el.onclick=()=>{
      inp.value=el.dataset.sym;box.classList.remove('on');sel=-1;
      if(onPick)onPick(inp.value);
    });
  }
  inp.addEventListener('input',()=>{sel=-1;render()});
  inp.addEventListener('focus',render);
  inp.addEventListener('keydown',e=>{
    if(!box.classList.contains('on'))return;
    if(e.key==='ArrowDown'){e.preventDefault();sel=Math.min(sel+1,items.length-1);render()}
    else if(e.key==='ArrowUp'){e.preventDefault();sel=Math.max(sel-1,0);render()}
    else if(e.key==='Enter'&&sel>=0){e.preventDefault();inp.value=items[sel].sym;box.classList.remove('on');sel=-1;if(onPick)onPick(inp.value)}
    else if(e.key==='Escape'){box.classList.remove('on');sel=-1}
  });
  document.addEventListener('click',e=>{if(!inp.contains(e.target)&&!box.contains(e.target))box.classList.remove('on')});
}
attachAutocomplete('an-sym','an-ac');
attachAutocomplete('ms-sym','ms-ac');
attachAutocomplete('quick-symbol','quick-ac',sym=>{ $('#quick-symbol').value='';window.goAn(sym); });
let _msData=null;
$('#btn-ms').onclick=async()=>{
  const sym=$('#ms-sym').value.trim().toUpperCase(),tf=$('#ms-tf').value;
  if(!sym){$('#ms-status').textContent='Coin yaz.';return}
  $('#ms-status').textContent=sym+' doğrulanıyor…';$('#btn-ms').disabled=true;
  try{
    // önce sahte/kopya coin kontrolü
    const v=await api('/api/verify?symbol='+sym);
    if(v.ok&&v.valid===false){
      $('#ms-status').innerHTML='<span style="color:var(--short)">⚠️ '+v.msg+'</span>';
      $('#ms-result').innerHTML='';return;
    }
    if(v.ok&&v.valid&&v.low_volume){
      $('#ms-status').innerHTML='<span style="color:var(--warn)">⚠️ Bu coinin 24s hacmi çok düşük (&lt;1M$) — likidite ince, stop avı riski yüksek. Yine de analiz ediliyor…</span>';
    }else{
      $('#ms-status').textContent=sym+' analiz ediliyor…';
    }
    const d=await api('/api/analyze?symbol='+sym+'&tf='+tf);
    if(!d.ok){$('#ms-status').textContent=d.msg||'Analiz üretilemedi.';$('#ms-result').innerHTML='';return}
    _msData={symbol:sym,tf:tf};
    const i=d.info,dc=i.side==='LONG'?'var(--long)':'var(--short)';
    const tfL={'15m':'15dk','1h':'1sa','4h':'4sa'}[tf]||tf;
    let h='<div class="box" style="border-color:'+dc+'44">';
    h+='<div style="padding:14px">';
    h+='<div style="display:flex;align-items:center;gap:14px;margin-bottom:12px">';
    h+='<span style="font-family:Space Grotesk;font-size:22px;font-weight:600;color:'+dc+'">'+i.side+'</span>';
    h+='<span style="font-family:JetBrains Mono;font-size:20px;font-weight:700;color:'+dc+'">'+i.score+'<span style="color:var(--mut);font-size:12px">/100</span></span>';
    h+='<span style="color:var(--mut);font-size:12px">'+sym+' · '+tfL+'</span>';
    h+=i.fires?'<span style="background:rgba(232,232,232,.15);color:var(--long);padding:3px 10px;border-radius:20px;font-size:11px">✅ TEYİTLİ</span>':'<span style="background:rgba(232,232,232,.15);color:var(--warn);padding:3px 10px;border-radius:20px;font-size:11px">⏳ ZAYIF</span>';
    h+='</div>';
    h+='<div style="font-family:JetBrains Mono;font-size:13px;line-height:2">';
    h+='Giriş: <b>'+d.levels.entry.toPrecision(6)+'</b><br>';
    h+='<span style="color:var(--short)">Stop: '+d.levels.sl.toPrecision(6)+' (%'+i.sl_pct+')</span><br>';
    d.levels.tps.slice(0,5).forEach((t,j)=>h+='<span style="color:var(--long)">TP'+(j+1)+': '+t.toPrecision(6)+'</span><br>');
    h+='</div>';
    h+='<div style="margin-top:10px;font-size:12px;color:var(--mut)">Neden: '+i.pros.slice(0,3).map(p=>p.t).join(' · ')+'</div>';
    h+='<button id="btn-mssend" class="go" style="margin-top:14px">📤 İşlem Sinyali Olarak Gruba Gönder</button>';
    h+='<div style="margin-top:10px;font-size:11px;color:var(--warn);line-height:1.5">⚠️ Gönderilen mesaj otomatik olarak "işlem emri değildir, sistem test aşamasında, sonuçlar şeffaf paylaşılır" uyarısını içerir.</div>';
    h+='</div></div>';
    $('#ms-result').innerHTML=h;
    $('#ms-status').textContent='';
    $('#btn-mssend').onclick=async()=>{
      $('#btn-mssend').disabled=true;$('#btn-mssend').textContent='Gönderiliyor…';
      const r=await api('/api/signal/manual',{method:'POST',body:JSON.stringify(_msData)});
      toast(r.msg,!r.ok);
      $('#btn-mssend').textContent=r.ok?'✅ Gönderildi':'📤 İşlem Sinyali Olarak Gruba Gönder';
      if(!r.ok)$('#btn-mssend').disabled=false;
    };
  }catch(e){$('#ms-status').textContent='Hata oluştu.';}
  finally{$('#btn-ms').disabled=false}
};
function updateListCount(){
  const n=document.querySelectorAll('.listck:checked').length;
  $('#list-count').textContent=n+' seçili';
  $('#btn-listsend').disabled=n===0;
}
$('#btn-listall').onclick=()=>{
  const cbs=document.querySelectorAll('.listck');
  const anyOff=Array.from(cbs).some(c=>!c.checked);
  cbs.forEach(c=>c.checked=anyOff);updateListCount();
};
$('#btn-listsend').onclick=async()=>{
  const keys=Array.from(document.querySelectorAll('.listck:checked')).map(c=>c.dataset.key);
  if(!keys.length)return;
  $('#btn-listsend').disabled=true;
  const r=await api('/api/listings/broadcast',{method:'POST',body:JSON.stringify({keys:keys})});
  toast(r.msg,!r.ok);
  if(r.ok)document.querySelectorAll('.listck').forEach(c=>c.checked=false);
  updateListCount();
};
$('#btn-ref').onclick=async()=>{
  const b=$('#btn-ref');b.disabled=true;b.classList.add('spin');b.textContent='⟳ Yenileniyor…';
  try{
    const r=await api('/api/refresh',{method:'POST'});
    if(!r.ok){toast(r.msg,true)}
    await new Promise(res=>setTimeout(res,1200));
    await tick();
    if(r.ok)toast('Panel yenilendi');
  }catch(e){}
  b.disabled=false;b.classList.remove('spin');b.textContent='⟳ Yenile';
};
/* summary poll */
function badge(s){return s==='LONG'?'<span class="L">LONG</span>':'<span class="S">SHORT</span>'}
function eh(v){return String(v==null?'':v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;')}
function coinBase(sym){const raw=String(sym||'').toUpperCase().replace(/(USDT|BUSD|USDC|USD)$/,'').replace(/^1000/,'');const aliases={XBT:'BTC',RENDER:'RNDR',LUNA2:'LUNA',BTTC:'BTT'};return String(aliases[raw]||raw).toLowerCase()}
function coinLogo(sym,size){const base=coinBase(sym),initial=(base||'?').slice(0,2).toUpperCase();return '<span class="coin-logo '+eh(size||'')+'"><b>'+eh(initial)+'</b><img loading="lazy" src="https://assets.coincap.io/assets/icons/'+encodeURIComponent(base)+'@2x.png" alt="'+eh(base)+'" onerror="this.remove()"></span>'}
function calendarCountdown(ts){const diff=Math.max(0,Number(ts)*1000-Date.now());if(diff<=0)return 'veri saati geldi';const mins=Math.floor(diff/60000),days=Math.floor(mins/1440),hours=Math.floor((mins%1440)/60),m=mins%60;return (days?days+'g ':'')+(hours?hours+'sa ':'')+m+'dk kaldı'}
window._econCalendar={events:[],filter:'priority',data:null,busy:false};
function calendarSpot(id,event,emptyText){const el=$(id);if(!el)return;if(!event){el.querySelector('h3').textContent=emptyText;el.querySelector('.calendar-spot-time').textContent='—';return}el.querySelector('h3').textContent=event.title;el.querySelector('.calendar-spot-time').textContent=event.day+' · '+event.time;let sub=el.querySelector('.calendar-spot-sub');if(!sub){sub=document.createElement('div');sub.className='calendar-spot-sub';el.appendChild(sub)}sub.dataset.countdownTs=event.ts;sub.textContent=calendarCountdown(event.ts)+' · '+event.category}
function updateCalendarCountdowns(){document.querySelectorAll('[data-countdown-ts]').forEach(el=>el.textContent=calendarCountdown(el.dataset.countdownTs)+(el.dataset.countdownSuffix||''))}
function renderEconomicCalendar(){const state=window._econCalendar,d=state.data||{},all=state.events||[];let rows=all;if(state.filter==='priority')rows=all.filter(x=>x.category_key==='rate'||(x.impact_key==='high'&&x.category_key!=='agriculture'));else if(state.filter!=='all')rows=all.filter(x=>x.category_key===state.filter);const box=$('#calendar-list');if(!box)return;if(!rows.length){box.innerHTML='<div class="calendar-empty">Bu filtrede bu haftaya ait planlı veri yok.<br>Diğer kategorileri kontrol edebilirsin.</div>';return}const groups={};rows.forEach(x=>(groups[x.day]||(groups[x.day]=[])).push(x));box.innerHTML=Object.entries(groups).map(([day,events])=>'<section class="calendar-day"><div class="calendar-day-head">'+eh(day)+'</div>'+events.map(x=>'<div class="calendar-event '+(x.is_past?'past ':'')+(x.category_key==='rate'?'featured':'')+'"><div class="calendar-time">'+eh(x.time)+'</div><div class="calendar-country">'+eh(x.country)+'<span class="impact '+eh(x.impact_key)+'">'+eh(x.impact)+'</span></div><div class="calendar-event-title"><b>'+eh(x.title)+'</b><span>'+eh(x.original_title)+'</span></div><div class="calendar-category"><span class="diag-chip">'+eh(x.category)+'</span></div><div class="calendar-val actual"><span>GERÇEK</span><b>'+(eh(x.actual)||'—')+'</b></div><div class="calendar-val"><span>BEKLENTİ</span><b>'+(eh(x.forecast)||'—')+'</b></div><div class="calendar-val previous"><span>ÖNCEKİ</span><b>'+(eh(x.previous)||'—')+'</b></div><button type="button" class="calendar-send" data-cal-send="'+eh(x.id)+'">📤 GRUBA</button></div>').join('')+'</section>').join('')}
function applyEconomicCalendar(d){window._econCalendar.data=d;window._econCalendar.events=d.events||[];const c=d.counts||{};$('#calendar-high-count').textContent=c.high==null?'—':c.high;$('#calendar-rate-count').textContent=c.rate==null?'—':c.rate;$('#calendar-all-count').textContent=c.all==null?'—':c.all;calendarSpot('#calendar-next',d.next,'Bu haftanın kritik verileri tamamlandı');calendarSpot('#calendar-rate',d.next_rate,'Bu hafta planlı faiz kararı yok');$('#calendar-meta').textContent=(d.updated_at?'Güncelleme '+d.updated_at+' · ':'')+(d.timezone||'Türkiye saati')+' · '+(d.source||'haftalık ekonomik takvim')+(d.stale?' · önbellekten':'');const stripTitle=$('#econ-strip-title'),stripTime=$('#econ-strip-time'),stripCount=$('#econ-strip-count');if(d.next){stripTitle.textContent=d.next.title;stripTime.textContent=d.next.day+' '+d.next.time+' · '+calendarCountdown(d.next.ts);stripCount.textContent=(c.high||0)+' kritik veri'}else{stripTitle.textContent='Bu haftanın kritik verileri tamamlandı';stripTime.textContent='Yeni hafta takvimi bekleniyor';stripCount.textContent=(c.all||0)+' olay'}renderEconomicCalendar();updateCalendarCountdowns()}
async function loadEconomicCalendar(force){const state=window._econCalendar;if(state.busy)return;state.busy=true;const meta=$('#calendar-meta');if(meta&&force)meta.textContent='Takvim yenileniyor…';try{const d=await api('/api/economic-calendar'+(force?'?force=1':''));if(!d.ok)throw new Error(d.msg||'Takvim alınamadı');applyEconomicCalendar(d)}catch(e){if(meta)meta.textContent=e.message||'Ekonomik takvim şu an alınamadı';const box=$('#calendar-list');if(box&&!state.events.length)box.innerHTML='<div class="calendar-empty">Takvim kaynağına ulaşılamadı. Birkaç dakika sonra yeniden denenecek.</div>'}finally{state.busy=false}}
if($('#calendar-toolbar'))$('#calendar-toolbar').onclick=e=>{const b=e.target.closest('[data-cal-filter]');if(!b)return;document.querySelectorAll('[data-cal-filter]').forEach(x=>x.classList.remove('on'));b.classList.add('on');window._econCalendar.filter=b.dataset.calFilter;renderEconomicCalendar()};
if($('#calendar-refresh'))$('#calendar-refresh').onclick=e=>{e.stopPropagation();loadEconomicCalendar(true)};
if($('#econ-strip'))$('#econ-strip').onclick=()=>{const n=document.querySelector('.nav[data-p="calendar"]');if(n)n.click()};
if($('#calendar-list'))$('#calendar-list').onclick=async e=>{const b=e.target.closest('[data-cal-send]');if(!b)return;e.stopPropagation();const event=(window._econCalendar.events||[]).find(x=>String(x.id)===String(b.dataset.calSend));if(!event)return;if(!confirm(event.title+' verisi Telegram grubuna gönderilsin mi?'))return;const old=b.textContent;b.disabled=true;b.textContent='⏳';try{const r=await api('/api/economic-calendar/broadcast',{method:'POST',body:JSON.stringify({id:event.id})});toast(r.msg,!r.ok);b.textContent=r.ok?'✅ GİTTİ':'📤 GRUBA'}catch(err){toast('Takvim verisi gönderilemedi',true);b.textContent=old}finally{setTimeout(()=>{b.disabled=false;if(b.textContent==='✅ GİTTİ')b.textContent='📤 GRUBA'},1800)}};
setInterval(updateCalendarCountdowns,30000);setInterval(()=>loadEconomicCalendar(false),300000);loadEconomicCalendar(false);
var primeAsset='BTCUSDT',primeTf='1h',primeFilter='all',primeFlowTab='candidates';
var primeChartObj=null,primeCandleSeries=null,primeVolumeSeries=null,primeResizeBound=false,primeChartBusy=false;
function primeFmt(value,asset){const n=Number(value);if(!Number.isFinite(n))return '—';if(['USDTRY','EURTRY','XAUTRY'].includes(asset))return '₺'+n.toLocaleString('tr-TR',{minimumFractionDigits:2,maximumFractionDigits:2});if(n>=1000)return '$'+n.toLocaleString('en-US',{maximumFractionDigits:2});if(n>=1)return '$'+n.toLocaleString('en-US',{maximumFractionDigits:4});return '$'+n.toLocaleString('en-US',{maximumFractionDigits:7})}
function primeMacro(d){return (((d||{}).market||{}).macro||{}).assets||[]}
function primeAssetMeta(d,asset){
  const macro=primeMacro(d).find(x=>x.key===asset);if(macro)return Object.assign({kind:'macro'},macro);
  const m=(d||{}).market||{}, found=[...(m.gainers||[]),...(m.losers||[])].find(x=>x[0]===asset);
  if(asset==='BTCUSDT'&&m.btc)return {key:asset,name:'Bitcoin',mark:'₿',price:+m.btc[0],change:+m.btc[1],kind:'crypto',source:'Binance USDⓈ-M Futures'};
  if(asset==='ETHUSDT'&&m.eth)return {key:asset,name:'Ethereum',mark:'Ξ',price:+m.eth[0],change:+m.eth[1],kind:'crypto',source:'Binance USDⓈ-M Futures'};
  return {key:asset,name:asset.replace('USDT',''),mark:'◇',price:null,change:found?+found[1]:null,kind:'crypto',source:'Binance USDⓈ-M Futures'};
}
function renderMacroTape(d){
  const box=$('#macro-tape'),macro=primeMacro(d);if(!box)return;
  box.innerHTML=macro.length?macro.map(x=>'<button type="button" class="macro-card '+(primeAsset===x.key?'on':'')+'" data-macro="'+eh(x.key)+'"><span class="macro-mark">'+eh(x.mark)+'</span><span class="macro-copy"><b>'+eh(x.name)+'</b><span>'+eh(x.source)+'</span></span><span class="macro-value"><b>'+primeFmt(x.price,x.key)+'</b><span style="color:'+(+x.change>=0?'#C8FF3D':'#FF496F')+'">'+(+x.change>=0?'+':'')+Number(x.change).toFixed(2)+'%</span></span></button>').join(''):'<div class="macro-placeholder">Altın ve döviz kaynağı bağlanıyor…</div>';
  box.querySelectorAll('[data-macro]').forEach(el=>el.onclick=()=>selectPrimeAsset(el.dataset.macro));
}
function primeMarketData(d){
  const m=(d||{}).market||{}, macro=primeMacro(d).map(x=>Object.assign({kind:'macro'},x)), rows=[];
  if(m.btc)rows.push({key:'BTCUSDT',name:'Bitcoin',mark:'₿',price:+m.btc[0],change:+m.btc[1],kind:'crypto'});
  if(m.eth)rows.push({key:'ETHUSDT',name:'Ethereum',mark:'Ξ',price:+m.eth[0],change:+m.eth[1],kind:'crypto'});
  const seen=new Set(rows.map(x=>x.key));[...(m.gainers||[]),...(m.losers||[])].sort((a,b)=>Math.abs(+b[1])-Math.abs(+a[1])).forEach(x=>{if(!seen.has(x[0])&&rows.length<16){seen.add(x[0]);rows.push({key:x[0],name:x[0].replace('USDT',''),mark:'◇',price:(m.prices||{})[x[0]],change:+x[1],kind:'crypto'})}});
  return macro.concat(rows);
}
function renderPrimeMarkets(d){
  const list=$('#prime-market-list');if(!list)return;let rows=primeMarketData(d);const q=String(($('#prime-market-search')||{}).value||'').trim().toLocaleUpperCase('tr');
  if(primeFilter!=='all')rows=rows.filter(x=>x.kind===primeFilter);if(q)rows=rows.filter(x=>(x.key+' '+x.name).toLocaleUpperCase('tr').includes(q));
  list.innerHTML=rows.length?rows.map(x=>'<button class="prime-market-row '+(x.key===primeAsset?'on':'')+'" type="button" data-prime-asset="'+eh(x.key)+'"><span class="asset-name-line">'+(x.kind==='crypto'?coinLogo(x.key,'sm'):'<i class="macro-mark">'+eh(x.mark||'◇')+'</i>')+'<span><b>'+eh(x.key)+'</b><small>'+eh(x.name)+'</small></span></span><span class="pprice">'+primeFmt(x.price,x.key)+'</span><span class="pchg '+(+x.change>=0?'up':'dn')+'">'+(x.change==null?'—':((+x.change>=0?'+':'')+Number(x.change).toFixed(2)+'%'))+'</span></button>').join(''):'<div class="desk-empty">Bu görünümde eşleşen varlık yok.</div>';
  list.querySelectorAll('[data-prime-asset]').forEach(el=>el.onclick=()=>selectPrimeAsset(el.dataset.primeAsset));
  const mt=$('#prime-market-time'),macro=((d.market||{}).macro||{});if(mt)mt.textContent=macro.time||d.market.time||'—';
}
function marketMoney(v){const n=Number(v);if(!Number.isFinite(n)||!n)return '—';if(n>=1e12)return '$'+(n/1e12).toLocaleString('tr-TR',{minimumFractionDigits:2,maximumFractionDigits:2})+'T';if(n>=1e9)return '$'+(n/1e9).toLocaleString('tr-TR',{minimumFractionDigits:2,maximumFractionDigits:2})+'B';if(n>=1e6)return '$'+(n/1e6).toLocaleString('tr-TR',{maximumFractionDigits:1})+'M';return '$'+n.toLocaleString('tr-TR',{maximumFractionDigits:0})}
function sparkPoints(values){const a=(values||[]).map(Number).filter(Number.isFinite);if(a.length<2)return '';const lo=Math.min(...a),hi=Math.max(...a),span=hi-lo||1;return a.map((v,i)=>((i/(a.length-1))*260).toFixed(1)+','+(46-((v-lo)/span)*42).toFixed(1)).join(' ')}
function setMarketMove(id,value){const el=$(id),n=Number(value);if(!el)return;el.textContent=Number.isFinite(n)?((n>=0?'▲ +':'▼ ')+Math.abs(n).toFixed(2)+'%'):'—';el.className=Number.isFinite(n)?(n>=0?'pos':'neg'):''}
function renderMarketBoard(d){
  const m=d.market||{},o=m.overview||{},cards=m.crypto_cards||{},btc=m.btc,eth=m.eth;
  $('#market-volume').textContent=marketMoney(o.volume_24h_usd);setMarketMove('#market-cap-change',o.market_cap_change_24h);$('#market-btc-dominance').textContent=o.btc_dominance==null?'—':'%'+Number(o.btc_dominance).toFixed(2);$('#market-total-cap').textContent=marketMoney(o.market_cap_usd)+' toplam piyasa';$('#market-active-coins').textContent=Number(o.active_cryptocurrencies||0).toLocaleString('tr-TR');$('#market-eth-dominance').textContent=o.eth_dominance==null?'—':'%'+Number(o.eth_dominance).toFixed(2);
  $('#market-btc-logo').innerHTML=coinLogo('BTCUSDT','sm');$('#market-eth-logo').innerHTML=coinLogo('ETHUSDT','sm');
  if(btc){$('#market-btc-price').textContent=primeFmt(btc[0],'BTCUSDT');setMarketMove('#market-btc-24h',btc[1])}if(eth){$('#market-eth-price').textContent=primeFmt(eth[0],'ETHUSDT');setMarketMove('#market-eth-24h',eth[1])}
  const bc=cards.BTCUSDT||{},ec=cards.ETHUSDT||{};setMarketMove('#market-btc-7d',bc.change_7d);setMarketMove('#market-eth-7d',ec.change_7d);$('#market-btc-cap').textContent=marketMoney(o.btc_market_cap);$('#market-eth-cap').textContent=marketMoney(o.eth_market_cap);$('#market-btc-spark').setAttribute('points',sparkPoints(bc.sparkline));$('#market-eth-spark').setAttribute('points',sparkPoints(ec.sparkline));
  document.querySelectorAll('[data-market-card]').forEach(el=>el.onclick=()=>selectPrimeAsset(el.dataset.marketCard));
}
function renderCommandBar(d){
  const cards=d.cards||{},daily=Number(cards.daily_r||0),dailyEl=$('#command-daily-r'),dailyMeta=$('#command-daily-meta');
  if(dailyEl){dailyEl.textContent=(daily>=0?'+':'')+daily.toFixed(2)+'R';dailyEl.className=daily>0?'pos':daily<0?'neg':''}if(dailyMeta)dailyMeta.textContent=(cards.daily_closed||0)+' kapanan işlem · yalnız gerçekleşen';
  const goldBtn=$('#command-gold');if(goldBtn)goldBtn.onclick=()=>{const nav=document.querySelector('.nav[data-p="xau"]');if(nav)nav.click()};
  const fear=((d.market||{}).fear_greed||{}),fv=Number(fear.value),fearValue=$('#command-fear-value'),fearLabel=$('#command-fear-label'),fearDot=$('#command-fear-dot'),fearBadge=$('#command-fear-badge');if(fearValue)fearValue.textContent=Number.isFinite(fv)?Math.round(fv):'—';if(fearDot)fearDot.style.left=(Number.isFinite(fv)?Math.max(1,Math.min(99,fv)):1)+'%';if(fearLabel)fearLabel.textContent=(fear.source||'Alternative.me')+' · günlük BTC duyarlılığı';if(fearBadge)fearBadge.textContent=(fear.label||'bekleniyor').toLocaleUpperCase('tr');
  const rv=Number(cards.average_rsi),rsiValue=$('#command-rsi-value'),rsiDot=$('#command-rsi-dot'),rsiBadge=$('#command-rsi-badge'),rsiMeta=$('#command-rsi-meta'),rsiLabel=!Number.isFinite(rv)?'BEKLENİYOR':rv<30?'AŞIRI SATIM':rv<45?'ZAYIF':rv<=55?'NÖTR':rv<70?'GÜÇLÜ':'AŞIRI ALIM';if(rsiValue)rsiValue.textContent=Number.isFinite(rv)?rv.toFixed(2):'—';if(rsiDot)rsiDot.style.left=(Number.isFinite(rv)?Math.max(1,Math.min(99,rv)):50)+'%';if(rsiBadge)rsiBadge.textContent=rsiLabel;if(rsiMeta)rsiMeta.textContent=(cards.rsi_count||0)+' coin · son tarama ortalaması';
  const trades=d.open_trades||[],count=$('#command-open-count'),box=$('#command-open-list');if(count)count.textContent=trades.length;if(!box)return;box.innerHTML=trades.length?trades.slice(0,2).map(t=>{window._tradeMap[t.sym]=t;const r=t.r==null?null:Number(t.r),pct=t.pctnow==null?null:Number(t.pctnow),positive=(r!=null?r:pct)>=0,result=pct==null?'—':((pct>=0?'+':'')+pct.toFixed(2)+'%');return '<button type="button" class="command-trade" data-command-trade="'+eh(t.sym)+'">'+coinLogo(t.sym,'sm')+'<span class="command-trade-copy"><b>'+eh(t.sym)+'</b><span class="'+String(t.side||'').toLowerCase()+'">'+eh(t.side||'—')+' · '+eh(t.age||'takipte')+'</span></span><span class="command-trade-result '+(positive?'pos':'neg')+'"><b>'+result+'</b><small>'+(r==null?'—':((r>=0?'+':'')+r.toFixed(2)+'R'))+'</small></span></button>'}).join(''):'<small>Açık işlem yok · yeni sinyal bekleniyor</small>';box.querySelectorAll('[data-command-trade]').forEach(el=>el.onclick=()=>openTrade(el.dataset.commandTrade));renderMarketBoard(d);
}function renderPrimeConsole(d){
  const box=$('#prime-console');if(!box)return;const meta=primeAssetMeta(d,primeAsset),diag=(d.diagnostics||{}),row=(diag.rows||[]).find(x=>x.sym===primeAsset);
  if(meta.kind==='macro'){
    const spread=(meta.ask&&meta.bid)?meta.ask-meta.bid:null;
    box.innerHTML='<div class="console-score"><div class="console-score-top"><div><div class="console-symbol">'+eh(meta.name)+'</div><div class="console-sub">24/7 piyasa görünümü · sinyal motorundan bağımsız</div></div><div class="console-ring plain"><b>'+eh(meta.mark)+'</b></div></div><span class="console-badge">ALTIN & FX</span></div><div class="console-metrics"><div><span>ANLIK</span><b>'+primeFmt(meta.price,primeAsset)+'</b></div><div><span>24S DEĞİŞİM</span><b style="color:'+(+meta.change>=0?'#FFFFFF':'#888888')+'">'+(+meta.change>=0?'+':'')+Number(meta.change).toFixed(2)+'%</b></div><div><span>ALIŞ VEKİLİ</span><b>'+primeFmt(meta.bid,primeAsset)+'</b></div><div><span>SATIŞ VEKİLİ</span><b>'+primeFmt(meta.ask,primeAsset)+'</b></div></div><div class="console-section"><h4>VERİ TANIMI</h4><span class="console-reason ok">'+eh(meta.source)+'</span><span class="console-reason">Bu değer banka döviz kuru veya kuyumcu makası değildir; 24/7 işlem gören piyasa vekilidir.</span>'+(spread!=null?'<span class="console-reason ok">Anlık vekil makas: '+primeFmt(spread,primeAsset)+'</span>':'')+'</div>';
    return;
  }
  const score=row&&row.score!=null?+row.score:0,side=row&&row.side||'—',status=row&&row.status||'veri bekleniyor',reasons=row&&row.reasons&&row.reasons.length?row.reasons:['Son tarama sonucu henüz oluşmadı'];
  box.innerHTML='<div class="console-score"><div class="console-score-top"><div><div class="console-symbol">'+eh(primeAsset)+'</div><div class="console-sub">'+eh(status)+' · '+eh(row&&row.checked_at||'son tarama bekleniyor')+'</div></div><div class="console-ring" style="--score:'+Math.max(0,Math.min(100,score))+'%"><b>'+score+'</b></div></div><span class="console-badge '+String(side).toLowerCase()+'">'+eh(side)+' · '+eh(row&&row.mode||'—')+'</span></div><div class="console-metrics"><div><span>SKOR</span><b>'+score+'/100</b></div><div><span>HACİM</span><b>'+(row&&row.vol!=null?'x'+Number(row.vol).toFixed(2):'—')+'</b></div><div><span>STOP MESAFESİ</span><b>'+(row&&row.sl_pct!=null?'%'+Number(row.sl_pct).toFixed(2):'—')+'</b></div><div><span>BTC 1S BAĞLAMI</span><b>'+eh((d.cards||{}).btc_htf===1?'YUKARI':(d.cards||{}).btc_htf===-1?'AŞAĞI':'KARIŞIK')+'</b></div></div><div class="console-section"><h4>FİLTRE KARARI</h4>'+reasons.slice(0,6).map(x=>'<span class="console-reason '+(status==='açıldı'?'ok':'')+'">'+eh(x)+'</span>').join('')+'</div><button class="console-action" type="button" id="prime-open-analysis">DETAYLI ANALİZE AÇ →</button>';
  const btn=$('#prime-open-analysis');if(btn)btn.onclick=()=>window.goAn&&window.goAn(primeAsset);
}
function renderPrimeFlow(d){
  const diag=d.diagnostics||{},open=d.open_trades||[];$('#flow-candidate-count').textContent=(diag.near_misses||[]).length;$('#flow-open-count').textContent=open.length;$('#flow-reject-count').textContent=(diag.rows||[]).filter(x=>x.status==='elendi').length;
  let rows=[];if(primeFlowTab==='open')rows=open.map(x=>({sym:x.sym,side:x.side,score:x.skor,mode:x.tf,vol:null,status:(x.r==null?'takipte':((+x.r>=0?'+':'')+x.r+'R')),time:x.acilis}));else if(primeFlowTab==='rejected')rows=(diag.rows||[]).filter(x=>x.status==='elendi').slice(0,35);else rows=(diag.near_misses||[]).slice(0,25);
  const box=$('#prime-flow');if(!box)return;box.innerHTML=rows.length?rows.map(x=>'<div class="prime-flow-row" data-flow-asset="'+eh(x.sym)+'"><span class="asset-name-line">'+coinLogo(x.sym,'sm')+'<b>'+eh(x.sym)+'</b></span><span class="'+String(x.side||'').toLowerCase()+'">'+eh(x.side||'—')+'</span><span>'+eh(x.score==null?'—':x.score)+'</span><span>'+eh(x.mode||'—')+'</span><span>'+(x.vol==null?'—':'x'+Number(x.vol).toFixed(2))+'</span><span class="flow-status">'+eh((x.first_gate)||((x.reasons||[])[0])||x.status||'—')+'</span><span>'+eh(x.checked_at||x.time||'—')+'</span></div>').join(''):'<div class="desk-empty">Bu akışta kayıt yok.</div>';
  box.querySelectorAll('[data-flow-asset]').forEach(el=>el.onclick=()=>selectPrimeAsset(el.dataset.flowAsset));
}
function renderPrime(d){if(window._primeStandalone){d=Object.assign({},d,{market:Object.assign({},d.market||{},window._primeStandalone)})}window._primeSummary=d;renderCommandBar(d);renderPrimeMarkets(d);renderPrimeConsole(d);renderPrimeFlow(d);if(!window._primeInitialChart){window._primeInitialChart=true;loadPrimeChart()}}
async function pollPrimeStandalone(){try{const x=await api('/api/terminal/markets');if(x&&x.ok){window._primeStandalone={macro:x.macro,btc:x.btc,eth:x.eth};if(window._primeSummary)renderPrime(window._primeSummary)}}catch(e){}}
async function loadPrimeChart(){
  if(primeChartBusy)return;primeChartBusy=true;const st=$('#prime-chart-status');if(st)st.textContent='yükleniyor…';
  try{const d=await api('/api/terminal/chart?asset='+encodeURIComponent(primeAsset)+'&tf='+encodeURIComponent(primeTf));if(!d.ok)throw new Error(d.msg||'Grafik alınamadı');const wrap=$('#prime-chart');
    if(!primeChartObj){primeChartObj=LightweightCharts.createChart(wrap,{width:wrap.clientWidth,height:wrap.clientHeight,layout:{background:{type:'solid',color:'#15141B'},textColor:'#918C9B',fontFamily:'JetBrains Mono'},grid:{vertLines:{color:'#24212D'},horzLines:{color:'#24212D'}},rightPriceScale:{borderColor:'#393543'},timeScale:{borderColor:'#393543',timeVisible:true,secondsVisible:false},crosshair:{mode:1,vertLine:{color:'#8B5CF6'},horzLine:{color:'#8B5CF6'}}});primeCandleSeries=primeChartObj.addCandlestickSeries({upColor:'#20E69B',downColor:'#FF496F',borderUpColor:'#20E69B',borderDownColor:'#FF496F',wickUpColor:'#20E69B',wickDownColor:'#FF496F',priceLineVisible:true});primeVolumeSeries=primeChartObj.addHistogramSeries({priceFormat:{type:'volume'},priceScaleId:'',scaleMargins:{top:.82,bottom:0}});if(!primeResizeBound){primeResizeBound=true;new ResizeObserver(()=>{if(primeChartObj&&wrap.clientWidth>0)primeChartObj.applyOptions({width:wrap.clientWidth,height:wrap.clientHeight})}).observe(wrap)}}
    primeCandleSeries.setData(d.candles.map(x=>({time:x.time,open:x.open,high:x.high,low:x.low,close:x.close})));primeVolumeSeries.setData(d.candles.map(x=>({time:x.time,value:x.volume,color:x.close>=x.open?'rgba(32,230,155,.34)':'rgba(255,73,111,.30)'})));primeChartObj.timeScale().fitContent();const last=d.candles[d.candles.length-1];$('#prime-chart-open').textContent=primeFmt(last.open,primeAsset);$('#prime-chart-high').textContent=primeFmt(d.stats.high,primeAsset);$('#prime-chart-low').textContent=primeFmt(d.stats.low,primeAsset);$('#prime-chart-last').textContent=primeFmt(d.stats.last,primeAsset);$('#prime-chart-source').textContent=d.source;$('#prime-chart-tf').textContent=primeTf.toUpperCase();if(st)st.textContent=d.candles.length+' mum · canlı';
  }catch(e){if(st)st.textContent='hata';const src=$('#prime-chart-source');if(src)src.textContent=e.message||String(e)}finally{primeChartBusy=false}
}
function selectPrimeAsset(asset){primeAsset=String(asset||'BTCUSDT').toUpperCase();if(window._primeSummary)renderPrime(window._primeSummary);loadPrimeChart()}
document.querySelectorAll('[data-prime-tf]').forEach(b=>b.onclick=()=>{document.querySelectorAll('[data-prime-tf]').forEach(x=>x.classList.remove('on'));b.classList.add('on');primeTf=b.dataset.primeTf;loadPrimeChart()});
document.querySelectorAll('[data-prime-filter]').forEach(b=>b.onclick=()=>{document.querySelectorAll('[data-prime-filter]').forEach(x=>x.classList.remove('on'));b.classList.add('on');primeFilter=b.dataset.primeFilter;if(window._primeSummary)renderPrimeMarkets(window._primeSummary)});
document.querySelectorAll('[data-flow]').forEach(b=>b.onclick=()=>{document.querySelectorAll('[data-flow]').forEach(x=>x.classList.remove('on'));b.classList.add('on');primeFlowTab=b.dataset.flow;if(window._primeSummary)renderPrimeFlow(window._primeSummary)});
if($('#prime-market-search'))$('#prime-market-search').oninput=()=>window._primeSummary&&renderPrimeMarkets(window._primeSummary);
pollPrimeStandalone();setInterval(pollPrimeStandalone,30000);
function renderDesk(d){
  const radar=$('#radar-list'), pulse=$('#market-pulse'), heat=$('#heatmap'), pos=$('#position-cards');
  const sigs=(d.signals||[]).filter(s=>s&&s.sym).slice().sort((a,b)=>(+b.score||0)-(+a.score||0)).slice(0,6);
  radar.innerHTML=sigs.length?sigs.map(s=>{
    const side=String(s.side||'LONG').toLowerCase(), score=+s.score||0;
    const col=side==='long'?'var(--long)':'var(--short)';
    return '<button class="radar-item" type="button" data-radar="'+eh(s.sym)+'">'
      +coinLogo(s.sym,'md')+'<i class="radar-dot '+side+'"></i><div class="radar-copy"><div class="radar-sym">'+eh(s.sym)+'</div>'
      +'<div class="radar-meta">'+eh(s.side||'—')+' · '+eh(s.status||'takipte')+' · '+eh(s.time||'')+'</div></div>'
      +'<div class="radar-score" style="color:'+col+'">'+score+'<small>SKOR</small></div></button>';
  }).join(''):'<div class="desk-empty">Tarama devam ediyor. Yeterli kaliteye ulaşan setup’lar burada görünür.</div>';
  radar.querySelectorAll('[data-radar]').forEach(x=>x.onclick=()=>window.goAn&&window.goAn(x.dataset.radar));

  const m=d.market||{}, btc=m.btc, eth=m.eth, c=d.cards||{};
  if(btc){
    const line=(sym,name,p)=>'<div class="pulse-row"><div class="pulse-label">'+coinLogo(sym,'md')+name+'</div><div class="pulse-price">$'+Number(p[0]).toLocaleString('en-US',{maximumFractionDigits:p[0]>1000?0:3})+'<div class="pulse-change" style="color:'+(p[1]>=0?'var(--long)':'var(--short)')+'">'+(p[1]>=0?'+':'')+Number(p[1]).toFixed(2)+'%</div></div></div>';
    pulse.innerHTML=line('BTCUSDT','BTC',btc)+(eth?line('ETHUSDT','ETH',eth):'')
      +'<div class="pulse-row"><div class="pulse-label"><i class="pulse-mark">◈</i>BTC yönü</div><div class="pulse-price" style="color:'+(c.btc_htf===1?'var(--long)':c.btc_htf===-1?'var(--short)':'var(--warn)')+'">'+(c.btc_htf===1?'YUKARI':c.btc_htf===-1?'AŞAĞI':'KARIŞIK')+'<div class="pulse-change">1 saat filtre</div></div></div>';
    $('#pulse-time').textContent=m.time||'';
  }else pulse.innerHTML='<div class="desk-empty">Piyasa özeti hazırlanıyor…</div>';

  const moves=[...(m.gainers||[]),...(m.losers||[])].sort((a,b)=>Math.abs(+b[1])-Math.abs(+a[1])).slice(0,12);
  const max=Math.max(1,...moves.map(x=>Math.abs(+x[1])));
  heat.innerHTML=moves.length?moves.map(x=>{
    const v=+x[1], alpha=(.10+Math.abs(v)/max*.30).toFixed(2), up=v>=0;
    return '<button type="button" class="heat" data-heat="'+eh(x[0])+'" style="background:rgba('+(up?'200,255,61':'255,73,111')+','+alpha+');border-color:rgba('+(up?'200,255,61':'255,73,111')+','+(+alpha+.10)+')"><div class="asset-name-line">'+coinLogo(x[0],'sm')+'<b>'+eh(x[0])+'</b></div><span style="color:'+(up?'var(--long)':'var(--short)')+'">'+(up?'+':'')+v.toFixed(1)+'%</span></button>';
  }).join(''):'<div class="desk-empty">Hareket haritası için piyasa verisi bekleniyor…</div>';
  heat.querySelectorAll('[data-heat]').forEach(x=>x.onclick=()=>window.goAn&&window.goAn(x.dataset.heat));

  const trades=d.open_trades||[];
  pos.innerHTML=trades.length?trades.map(t=>{
    const side=String(t.side||'LONG').toLowerCase(), r=t.r==null?null:+t.r, col=r==null?'var(--mut)':r>=0?'var(--long)':'var(--short)';
    const pct=t.pctnow==null?'—':((+t.pctnow>=0?'+':'')+(+t.pctnow).toFixed(2)+'%');
    return '<button type="button" class="position-card '+side+'" data-position="'+eh(t.sym)+'"><div class="position-top"><div class="position-symbol-wrap">'+coinLogo(t.sym,'md')+'<div><div class="position-sym">'+eh(t.sym)+'</div><div class="radar-meta">'+eh(t.age)+' · '+(t.be?'stop girişte':'risk %'+eh(t.slpct))+'</div></div></div><span class="position-side '+side+'">'+eh(t.side)+'</span></div><div class="position-values"><div><span>Giriş</span><b>'+eh(t.entry)+'</b></div><div><span>Anlık</span><b>'+eh(t.last)+'</b></div><div><span>Sonuç</span><b style="color:'+col+'">'+pct+'</b></div></div><div class="position-foot"><div class="t-rail"><i style="width:'+Math.max(0,Math.min(100,+t.prog||0))+'%"></i></div><div class="position-r" style="color:'+col+'">'+(r==null?'—':(r>0?'+':'')+r.toFixed(2)+'R')+'</div></div></button>';
  }).join(''):'<div class="desk-empty">Açık pozisyon yok. Yeni bir sinyal oluştuğunda risk kartı burada görünür.</div>';
  pos.querySelectorAll('[data-position]').forEach(x=>x.onclick=()=>openTrade(x.dataset.position));
}
function diagRowsMarkup(rows,empty){
  return rows.length?rows.map(r=>{const side=String(r.side||'').toLowerCase(),ok=['açıldı','aday','açık'].includes(r.status);const reasons=(r.reasons&&r.reasons.length?r.reasons:[r.status==='aday'?'İlk filtreleri geçti; sonraki teyit bekleniyor':'Sebep kaydı yok']);const stamp=r.event_at||r.checked_at||'—';return '<div class="diag-row"><div class="diag-symbol-wrap">'+coinLogo(r.sym,'md')+'<div><span class="diag-sym">'+eh(r.sym)+'</span><div style="margin-top:3px;color:var(--mut);font-size:9px">'+eh(r.status)+' · '+eh(stamp)+'</div></div></div><div class="diag-val diag-side '+side+'">'+eh(r.side)+'</div><div class="diag-val">'+(r.score==null?'—':eh(r.score))+'</div><div class="diag-val diag-mode">'+eh(r.mode)+'</div><div class="diag-val diag-vol">'+(r.vol==null?'—':('x'+eh(r.vol)))+'</div><div class="diag-reasons">'+reasons.map(x=>'<span class="diag-reason '+(ok?'ok':'')+'">'+eh(x)+'</span>').join('')+'</div></div>';}).join(''):'<div class="desk-empty">'+eh(empty)+'</div>';
}
function renderDiagnostics(diag){
  diag=diag||{};window._diagRows=diag.rows||[];window._diagEvents=diag.events||[];window._diagNear=diag.near_misses||[];
  const tm=$('#diag-time');if(tm)tm.textContent=diag.time?('son tur '+diag.time):'ilk tur bekleniyor';
  const sum=$('#diag-summary');if(sum){const counts=diag.counts||{};sum.innerHTML=Object.entries(counts).sort((a,b)=>b[1]-a[1]).map(([k,v])=>'<span class="diag-chip">'+eh(k)+' <b>'+eh(v)+'</b></span>').join('')||'<span class="diag-chip">Teşhis verisi bekleniyor</span>';}
  const first=$('#diag-first-summary');if(first){const counts=diag.first_counts||{};first.innerHTML=Object.entries(counts).sort((a,b)=>b[1]-a[1]).map(([k,v])=>'<span class="diag-chip">'+eh(k)+' <b>'+eh(v)+'</b></span>').join('')||'<span class="diag-chip">İlk tur bekleniyor</span>';}
  const input=$('#diag-search');if(input&&!input.dataset.bound){input.dataset.bound='1';input.oninput=()=>renderDiagRows(input.value);}
  renderDiagRows(input?input.value:'');
}
function renderDiagRows(query){
  const q=String(query||'').trim().toLocaleLowerCase('tr');const match=r=>!q||([r.sym,r.side,r.mode,r.status,r.event_at,r.checked_at].concat(r.reasons||[]).join(' ').toLocaleLowerCase('tr').includes(q));
  const rows=(window._diagRows||[]).filter(match),events=(window._diagEvents||[]).filter(match),near=(window._diagNear||[]).filter(match);
  const list=$('#diag-list'),ev=$('#diag-events'),nearBox=$('#diag-near');if(list)list.innerHTML=diagRowsMarkup(rows,'Aramana uyan son tarama kaydı yok.');if(ev)ev.innerHTML=diagRowsMarkup(events,'Henüz sonraki kapıda dönen aday yok.');if(nearBox)nearBox.innerHTML=diagRowsMarkup(near,'Sinyale yaklaşan aday yok.');
}
function obsAge(sec){if(sec==null)return 'henüz yok';sec=Number(sec)||0;if(sec<60)return Math.round(sec)+' sn';if(sec<3600)return Math.floor(sec/60)+' dk';return Math.floor(sec/3600)+' sa '+Math.floor((sec%3600)/60)+' dk'}
function renderObservability(research,health){
  research=research||{};health=health||{};
  const watch=research.candidate_watch||[],eff=research.candidate_effectiveness||{},ce=$('#candidate-effect');
  if(ce){
    const stats=[];Object.entries(eff).forEach(([h,rows])=>(rows||[]).slice(0,4).forEach(x=>stats.push('<tr><td>'+eh(h)+'s · '+eh(x.gate)+'</td><td>'+eh(x.count)+'</td><td style="color:'+(+x.avg_move>=0?'var(--long)':'var(--short)')+'">'+(+x.avg_move>=0?'+':'')+Number(x.avg_move).toFixed(2)+'%</td><td>'+Number(x.positive_pct).toFixed(0)+'%</td></tr>')));
    const table=stats.length?'<table class="obs-table"><thead><tr><th>Kapı</th><th>N</th><th>Ort.</th><th>Pozitif</th></tr></thead><tbody>'+stats.join('')+'</tbody></table>':'<div class="desk-empty">6 saatlik ilk sonuçlar henüz oluşmadı; '+watch.length+' aday takipte.</div>';
    const recent=watch.slice(0,10).map(x=>{const hs=x.horizons||{},vals=['6','12','24'].map(h=>h+'s '+(hs[h]?((+hs[h].move_pct>=0?'+':'')+Number(hs[h].move_pct).toFixed(2)+'%'):'bekliyor')).join(' · ');return '<div class="obs-row"><div class="obs-top"><span class="obs-name">'+eh(x.sym)+' · '+eh(x.side)+'</span><span class="obs-badge obs-warn">'+eh(x.first_gate||x.status)+'</span></div><div class="obs-meta">'+eh(x.observed_text||'')+' · skor '+eh(x.score)+'<br>'+eh(vals)+'</div></div>'}).join('');
    ce.innerHTML=table+recent;
  }
  const sm=research.shadow_mtf||{},shadow=$('#shadow-mtf'),sr=sm.recent||[];
  if(shadow){shadow.innerHTML=sr.length?sr.slice(0,12).map(x=>{const v=x.verdict||'—',cls=v==='hazır'?'obs-ok':v==='izle'?'obs-warn':'obs-bad',a=x.one_h||{},b=x.fifteen_m||{};return '<div class="obs-row"><div class="obs-top"><span class="obs-name">'+eh(x.sym)+' · '+eh(x.side)+'</span><span class="obs-badge '+cls+'">'+eh(v)+'</span></div><div class="obs-meta">'+eh(x.checked_at||'')+' · 4s skor '+eh(x.context_score)+'<br>1s '+eh(a.side)+'/'+eh(a.score==null?'—':a.score)+' · 15dk '+eh(b.side)+'/'+eh(b.score==null?'—':b.score)+'</div></div>'}).join(''):'<div class="desk-empty">İlk 4 saatlik bağlam adayı bekleniyor. Bu alan canlı kararı değiştirmez.</div>'}
  const sources=health.sources||{},hb=$('#health-sources'),scan=$('#health-scan');if(scan)scan.textContent=health.scan_age_sec==null?'tur bekleniyor':('son tur '+obsAge(health.scan_age_sec)+' önce · '+Number(health.last_scan_seconds||0).toFixed(0)+' sn');
  if(hb){const rows=Object.entries(sources);hb.innerHTML=rows.length?rows.map(([name,x])=>{const st=x.status||'bekliyor',cls=st==='sağlıklı'?'obs-ok':st==='hata'?'obs-bad':'obs-warn';return '<div class="obs-row"><div class="obs-top"><span class="obs-name">'+eh(name)+'</span><span class="obs-badge '+cls+'">'+eh(st)+'</span></div><div class="obs-meta">başarı %'+Number(x.success_pct||0).toFixed(1)+' · '+(x.latency_ms==null?'gecikme yok':Number(x.latency_ms).toFixed(0)+' ms')+' · son başarı '+obsAge(x.age_sec)+'</div>'+(x.last_error?'<div class="obs-meta" style="color:var(--short)">'+eh(x.last_error)+'</div>':'')+'</div>'}).join(''):'<div class="desk-empty">Kaynak ölçümleri ilk isteklerle oluşacak.</div>'}
}
async function tick(){try{
  const d=await api('/api/summary');
  $('#dot').classList.toggle('on',d.running);
  $('#stxt').textContent=d.running?'ÇALIŞIYOR':'DURDU';
  $('#btn-start').disabled=d.running;$('#btn-stop').disabled=!d.running;
  if(d.cards){const c=d.cards;
    const nr=$('#c-netr');nr.textContent=(c.net_r>=0?'+':'')+c.net_r.toFixed(1)+'R';
    nr.className='v mono '+(c.net_r>=0?'pos':'neg');
    $('#c-closed').textContent=c.closed;$('#c-open').textContent=c.open;
    $('#c-today').textContent=c.today+' / '+c.limit;$('#c-uni').textContent=c.universe;
    if(c.gates){
      const g=$('#gates');g.innerHTML='';
      Object.entries(c.gates).forEach(([k,v])=>{
        const s=String(v).toUpperCase();
        let cls='gate';
        if(s.includes('AKTİF')||s.includes('AŞAĞI')||s.includes('KARIŞIK'))cls+=' g-warn';
        else if(s.includes('YUKARI')||s==='TEMİZ')cls+=' g-ok';
        g.insertAdjacentHTML('beforeend','<div class="'+cls+'"><b>'+k+':</b> '+v+'</div>');
      });
    }
    const f=$('#p-flag');
    if(c.breaker){f.style.display='';f.textContent='⛔ Devre kesici aktif'}
    else if(c.pause_left>0){f.style.display='';
      f.textContent='⏸️ Kayıp serisi molası — '+(c.pause_left>=60?(Math.floor(c.pause_left/60)+'sa '+(c.pause_left%60)+'dk'):(c.pause_left+'dk'))+' kaldı'}
    else if(c.btc_paused){f.style.display='';f.textContent='⚠ BTC türbülansı — sinyal durduruldu'}
    else f.style.display='none';
    const hp=$('#p-htf');
    if(c.btc_htf===1){hp.textContent='1h ↑ YUKARI';hp.style.color='var(--sig-long)';hp.style.borderColor='rgba(232,232,232,.4)'}
    else if(c.btc_htf===-1){hp.textContent='1h ↓ AŞAĞI';hp.style.color='var(--sig-short)';hp.style.borderColor='rgba(128,128,128,.4)'}
    else{hp.textContent='1h ≈ KARIŞIK';hp.style.color='var(--warn)';hp.style.borderColor='rgba(232,232,232,.4)'}
  }
  renderDiagnostics(d.diagnostics||{});
  renderObservability(d.research||{},d.health||{});
  if(d.market&&d.market.btc){
    const b=d.market.btc,e=d.market.eth;
    $('#p-btc').textContent='BTC '+b[0].toFixed(0)+' ('+(b[1]>=0?'+':'')+b[1].toFixed(1)+'%)';
    const set=(id,p)=>{const el=$(id);el.textContent=p[0].toFixed(2)+'  '+(p[1]>=0?'+':'')+p[1].toFixed(1)+'%';
      el.classList.toggle('pos',p[1]>=0);el.classList.toggle('neg',p[1]<0)};
    set('#m-btc',b);if(e)set('#m-eth',e);
    $('#m-time').textContent=d.market.time;
    $('#t-gain').innerHTML=d.market.gainers.map(g=>'<tr><td>'+g[0]+'</td><td class="L mono">+'+g[1].toFixed(1)+'%</td></tr>').join('');
    $('#t-lose').innerHTML=d.market.losers.map(g=>'<tr><td>'+g[0]+'</td><td class="S mono">'+g[1].toFixed(1)+'%</td></tr>').join('');
    $('#t-fund').innerHTML=d.market.funding.length?d.market.funding.map(f=>'<tr><td>'+f[0]+'</td><td class="mono W">'+(f[1]>0?'+':'')+f[1].toFixed(3)+'%</td><td style="color:var(--mut)">'+(f[1]>0?'long kalabalık':'short kalabalık')+'</td></tr>').join(''):'<tr><td style="color:var(--mut)">Şu an aşırı funding yok — piyasa dengeli.</td></tr>';
  }
  $('#t-open').innerHTML=d.open_trades.length?d.open_trades.map(function(t){
    window._tradeMap[t.sym]=t;
    var rtxt = t.r===null?'—':((t.r>0?'+':'')+t.r+'R');
    var pct  = (t.pctnow==null)?'—':((t.pctnow>0?'+':'')+'%'+t.pctnow);
    var yon  = (t.r===null)?0:(t.r>0?1:(t.r<0?-1:0));
    var rcol = yon>0?'var(--long)':(yon<0?'var(--short)':'var(--mut)');
    var bar  = yon>0?' up':(yon<0?' dn':'');
    var n    = (t.tpinfo||[]).length;
    var vur  = (t.hits||[]).filter(Boolean).length;
    var ceng = '';
    for(var k=1;k<n;k++){ ceng += '<span style="left:'+(k*100/n).toFixed(1)+'%"></span>'; }
    var oitxt = 'OI verisi yok', oicls = '';
    if(t.oi!=null){
      var uyumlu = t.oibias && t.oibias!=='neutral'
                   && t.oibias===(t.side==='LONG'?'long':'short');
      oicls = (!t.oibias||t.oibias==='neutral')?'':(uyumlu?' ok':' bad');
      oitxt = 'OI %'+(t.oi>0?'+':'')+t.oi;
    }
    return '<div class="trow" data-sym="'+t.sym+'">'
      + '<div class="tbar'+bar+'"></div>'
      + '<div class="tcell"><div class="t-sym">'+t.sym
        + (t.manual?'<span class="t-man">MANUEL</span>':'')+'</div>'
        + '<div class="t-age">'+t.age+'</div></div>'
      + '<div><span class="t-side '+t.side+'">'+t.side+'</span></div>'
      + '<div class="tcell"><div class="t-num">'+t.entry+'</div>'
        + '<div class="t-sub">giriş</div></div>'
      + '<div class="tcell"><div class="t-num">'+t.sl+'</div>'
        + '<div class="t-sub'+(t.be?' be':'')+'">'
        + (t.be?'girişte · korumalı':('%'+t.slpct+' uzakta'))+'</div></div>'
      + '<div class="tcell"><div class="t-num">'+t.last+'</div>'
        + '<div class="t-sub'+oicls+'">'+oitxt+'</div></div>'
      + '<div class="t-prog"><div class="t-rail"><i style="width:'+(t.prog||0)+'%"></i>'
        + ceng+'</div>'
        + '<div class="t-tp">'+(vur?('<b>'+vur+'</b> / '+n+' hedef alındı')
                                   :('0 / '+n+' · takipte'))+'</div></div>'
      + '<div class="t-res"><div class="t-pct" style="color:'+rcol+'">'+pct+'</div>'
        + '<div class="t-r">'+rtxt+'</div></div>'
      + '<div style="text-align:right"><button class="closetr" data-sym="'+t.sym+'">Kapat</button></div>'
      + '</div>';
  }).join(''):'<div class="tr-empty">Açık işlem yok.</div>';
  renderDesk(d);
  renderPrime(d);
  renderCommandPositions(d.open_trades||[]);
  document.querySelectorAll('.closetr').forEach(b=>b.onclick=async()=>{
    if(!confirm(b.dataset.sym+' işlemini kapatmak istediğine emin misin? (TP alınmışsa o kâr korunur)'))return;
    const r=await api('/api/trade/close',{method:'POST',body:JSON.stringify({symbol:b.dataset.sym})});
    toast(r.msg,!r.ok);
  });
  $('#t-rsi').innerHTML=d.rsi.map(r=>{let z='Nötr',cl='';
    if(r.rsi>=70){z='AŞIRI ALIM 🔥';cl='S'}else if(r.rsi>=60){z='Yukarı momentum';cl='W'}
    else if(r.rsi<=30){z='AŞIRI SATIM 🧊';cl='L'}else if(r.rsi<=40){z='Aşağı momentum';cl='W'}
    return '<tr style="cursor:pointer" onclick="goAn(\\''+r.sym+'\\')"><td class="mono">'+r.sym+'</td><td class="mono">'+r.price+'</td><td class="mono '+cl+'">'+r.rsi.toFixed(1)+'</td><td class="'+cl+'">'+z+'</td></tr>'}).join('')||'<tr><td colspan="4" style="color:var(--mut);padding:14px">İlk tarama turu tamamlanınca dolar.</td></tr>';
  window._newsData = d.news || [];
  renderNews();
  if(d.listings){
    let nl=0,nd=0,nu=0;
    const rows=d.listings.map(x=>{
      const isUp=x.exchange==='Upbit';
      const isDel=x.action==='DELISTING';
      if(isUp)nu++; else if(isDel)nd++; else nl++;
      const col=isDel?'var(--short)':isUp?'var(--warn)':'var(--long)';
      const icon=isDel?'🔴':isUp?'🚨':'🟢';
      const title=x.title||((x.name||x.symbol||'')+' — '+(x.pair||''));
      const key=x._key||x.pair||(x.exchange+title);
      const openLink=x.link?'window.open(\\''+x.link+'\\')':'';
      return '<div class="newsrow" style="display:flex;gap:10px;align-items:flex-start"><input type="checkbox" class="listck" data-key="'+key.replace(/"/g,'')+'" style="margin-top:4px"><div style="flex:1'+(x.link?';cursor:pointer':'')+'" '+(x.link?'onclick="'+openLink+'"':'')+'><div class="src" style="color:'+col+'">'+icon+' '+x.exchange+' · '+x.action+(x.symbol?' · '+x.symbol:'')+' · '+x.time+'</div><div>'+title+'</div></div></div>';
    }).join('');
    $('#t-list').innerHTML=rows||'<div style="padding:16px;color:var(--mut)">Motor başlatılınca listeleme radarı aktif olur. Yeni listing/delisting duyuruları burada anlık görünür.</div>';
    document.querySelectorAll('.listck').forEach(cb=>cb.onchange=updateListCount);
    $('#l-list').textContent=nl;$('#l-delist').textContent=nd;$('#l-upbit').textContent=nu;
  }
  const lg=$('#t-log');const atBottom=lg.scrollTop+lg.clientHeight>=lg.scrollHeight-30;
  lg.textContent=d.log.join('\\n');if(atBottom)lg.scrollTop=lg.scrollHeight;
}catch(e){}}
setInterval(tick,4000);tick();
/* analiz */
// ---- TradingView grafigi ----
window._tv=null; window._tvSym=null; window._tvTf=null;
function tvSembol(sym){ return 'BINANCE:'+String(sym||'BTCUSDT').toUpperCase()+'.P'; }
function tvAralik(tf){ return ({'5m':'5','15m':'15','1h':'60','4h':'240'})[tf]||'15'; }
function tvKur(sym, tf){
  var hedef=tvSembol(sym);
  if(typeof TradingView==='undefined'){
    document.getElementById('tvchart').innerHTML=
      '<div style="padding:24px;color:var(--mut);font-size:13px">'
      +'TradingView yüklenemedi — internet bağlantısını kontrol et.</div>';
    return;
  }
  if(window._tv && window._tvSym===hedef && window._tvTf===tf) return;
  document.getElementById('tvchart').innerHTML='';
  window._tv=null; window._tvSym=hedef; window._tvTf=tf;
  try{
    window._tv=new TradingView.widget({
      autosize:true, symbol:hedef, interval:tvAralik(tf),
      timezone:'Europe/Istanbul', theme:'dark', style:'1', locale:'tr',
      enable_publishing:false, backgroundColor:'#181818', gridColor:'#2B2B2B',
      hide_top_toolbar:false, hide_legend:false, save_image:false,
      allow_symbol_change:true, container_id:'tvchart',
      studies:['Volume@tv-basicstudies','RSI@tv-basicstudies']
    });
  }catch(e){
    document.getElementById('tvchart').innerHTML=
      '<div style="padding:24px;color:var(--short);font-size:13px">Grafik açılamadı: '+e+'</div>';
  }
}
function chSec(hangi){
  document.querySelectorAll('.chtab').forEach(function(b){
    b.classList.toggle('on', b.dataset.ch===hangi);
  });
  var bot=document.getElementById('chartwrap'), tv=document.getElementById('tvwrap');
  if(hangi==='tv'){
    bot.style.display='none'; tv.classList.add('on');
    tvKur($('#an-sym').value.trim()||'BTCUSDT', $('#an-tf').value);
  }else{
    tv.classList.remove('on'); bot.style.display='';
    if(window._chart) setTimeout(function(){ window._chart.applyOptions({}); },50);
  }
}
document.addEventListener('click', function(ev){
  if(!ev.target.closest) return;
  var b=ev.target.closest('.chtab');
  if(b) chSec(b.dataset.ch);
});
function setAnalysisTf(tf, rerun){
  $('#an-tf').value=tf;
  document.querySelectorAll('.tf-chip').forEach(function(b){b.classList.toggle('on',b.dataset.tf===tf)});
  var lab=document.getElementById('analysis-tf-label'); if(lab) lab.textContent=({"5m":"5DK","15m":"15DK","1h":"1S","4h":"4S"})[tf]||tf;
  if(rerun) $('#btn-an').click();
}
document.querySelectorAll('.tf-chip').forEach(function(b){b.onclick=function(){setAnalysisTf(b.dataset.tf,!!window._an)}});
$('#an-tf').onchange=function(){setAnalysisTf(this.value,!!window._an)};
window.goAn=s=>{$('#an-sym').value=s;
  document.querySelector('[data-p=an]').click();$('#btn-an').click()};
$('#quick-symbol').onkeydown=e=>{
  if(e.key!=='Enter')return;
  const sym=e.currentTarget.value.trim().toUpperCase();
  if(!sym)return;
  e.currentTarget.value='';window.goAn(sym);
};
let chart,candleSeries,e20,e50,e200,lines=[];
function ensureChart(){
  if(chart)return;
  chart=LightweightCharts.createChart($('#chartwrap'),{
    layout:{background:{color:'#181818'},textColor:'#969696',
      fontFamily:'JetBrains Mono'},
    grid:{vertLines:{color:'#1F1F1F'},horzLines:{color:'#1F1F1F'}},
    rightPriceScale:{borderColor:'#242424'},timeScale:{borderColor:'#242424',timeVisible:true},
    autoSize:true});
  window._chart=chart;
  candleSeries=chart.addCandlestickSeries({upColor:'#00F58A',downColor:'#FF365D',
    wickUpColor:'#00F58A',wickDownColor:'#FF365D',borderVisible:false});
  e20=chart.addLineSeries({color:'#D8D8D8',lineWidth:1,priceLineVisible:false,lastValueVisible:false});
  e50=chart.addLineSeries({color:'#BDBDBD',lineWidth:1,priceLineVisible:false,lastValueVisible:false});
  e200=chart.addLineSeries({color:'#C4C4C4',lineWidth:2,priceLineVisible:false,lastValueVisible:false});
}
$('#btn-an').onclick=async()=>{
  const sym=$('#an-sym').value.trim().toUpperCase(),tf=$('#an-tf').value;
  if(!sym)return;
  if(document.getElementById('tvwrap').classList.contains('on')){ tvKur(sym,tf); }
  $('#an-status').textContent=sym+' verisi çekiliyor…';$('#btn-an').disabled=true;
  try{
    const d=await api('/api/analyze?symbol='+encodeURIComponent(sym)+'&tf='+encodeURIComponent(tf));
    if(!d.ok){$('#an-status').textContent=d.msg;return}
    ensureChart();
    candleSeries.setData(d.candles);e20.setData(d.ema20);e50.setData(d.ema50);e200.setData(d.ema200);
    lines.forEach(l=>candleSeries.removePriceLine(l));lines=[];
    const mk=(p,c,t)=>lines.push(candleSeries.createPriceLine({price:p,color:c,lineWidth:1,lineStyle:2,title:t}));
    mk(d.levels.entry,'#BDBDBD','Giriş');mk(d.levels.sl,'#888888','SL');
    d.levels.tps.slice(0,3).forEach((t,i)=>mk(t,'#FFFFFF','TP'+(i+1)));
    chart.timeScale().fitContent();
    const i=d.info,dc=i.side==='LONG'?'var(--long)':'var(--short)';
    const CATS={trend:'Trend',momentum:'Momentum',volatilite:'Volatilite',
      hacim:'Hacim',duyarlılık:'Duyarlılık',yapı:'Yapı'};
    const tot=i.counts.long+i.counts.short+i.counts.neutral||1;
    const pl=(i.counts.long/tot*100).toFixed(0),ps=(i.counts.short/tot*100).toFixed(0),pn=(i.counts.neutral/tot*100).toFixed(0);
    // skor halkası (dairesel gösterge)
    const circ=2*Math.PI*38,off=circ*(1-i.score/100);
    let h='';
    h+='<div class="score-gauge">';
    h+='<div class="gauge-ring"><svg width="88" height="88">';
    h+='<circle cx="44" cy="44" r="38" fill="none" stroke="var(--line)" stroke-width="7"/>';
    h+='<circle cx="44" cy="44" r="38" fill="none" stroke="'+dc+'" stroke-width="7" stroke-linecap="round" stroke-dasharray="'+circ+'" stroke-dashoffset="'+off+'"/>';
    h+='</svg><div class="gnum"><b style="color:'+dc+'">'+i.score+'</b><span>SKOR/100</span></div></div>';
    const modeLabel={trend:'TREND',range:'RANGE',transition:'GEÇİŞ'}[i.market_mode]||'GEÇİŞ';
    const modeColor=i.market_mode==='trend'?'var(--long)':(i.market_mode==='range'?'var(--blue)':'var(--warn)');
    h+='<div class="gauge-side"><div class="gside" style="color:'+dc+'">'+i.side+'</div>';
    h+='<div style="margin-top:5px;font-family:JetBrains Mono;font-size:10px;color:'+modeColor+'">'+modeLabel+' REJİMİ'+(i.adx===null?'':' · ADX '+i.adx)+'</div>';
    h+=i.fires?'<div class="gstat" style="background:rgba(232,232,232,.15);color:var(--long)">✅ TEYİTLİ SİNYAL</div>'
      :'<div class="gstat" style="background:rgba(232,232,232,.15);color:var(--warn)">⏳ BEKLE</div>';
    h+='<div class="bal-bar"><div class="bl" style="width:'+pl+'%"></div><div class="bn" style="width:'+pn+'%"></div><div class="bs" style="width:'+ps+'%"></div></div>';
    h+='<div class="bal-legend"><span style="color:var(--long)">▲ '+i.counts.long+' lehte</span><span>● '+i.counts.neutral+' nötr</span><span style="color:var(--short)">▼ '+i.counts.short+' aleyhte</span></div>';
    h+='</div></div>';
    h+='<div class="headline">'+i.headline+'</div>';
    if(!i.fires)h+='<div style="color:var(--warn);font-size:12px;margin-bottom:12px">⏳ Teyit filtresi: '+i.blockers.join(' · ')+'</div>';

    h+='<h4>Fiyat & Seviyeler</h4>';
    h+='<div class="plan-grid">';
    h+='<span class="lbl">Fiyat</span><b>'+i.price+' USDT</b>';
    h+='<span class="lbl">Giriş</span><span>'+d.levels.entry.toPrecision(6)+'</span>';
    h+='<span class="lbl">Stop</span><span style="color:var(--short)">'+d.levels.sl.toPrecision(6)+' <span style="color:var(--mut)">(%'+i.sl_pct+')</span></span>';
    d.levels.tps.forEach((t,j)=>{
      h+='<span class="lbl">TP'+(j+1)+'</span><span style="color:var(--long)">'+t.toPrecision(6)+'</span>';
    });
    h+='<span class="lbl">Direnç</span><span>'+i.resistance+'</span>';
    h+='<span class="lbl">Destek</span><span>'+i.support+'</span>';
    h+='</div>';

    /* indikatörleri kategoriye göre grupla */
    h+='<h4>İndikatör Raporu</h4>';
    const groups={};
    Object.values(i.indicators).forEach(x=>{(groups[x.cat]=groups[x.cat]||[]).push(x)});
    const order=['trend','momentum','volatilite','hacim','duyarlılık','yapı'];
    order.forEach(cat=>{
      if(!groups[cat])return;
      groups[cat].forEach(ind=>{
        h+='<div class="ind '+(ind.bias||'neutral')+'">';
        h+='<div class="row1"><span class="nm"><span class="dot '+(ind.bias||'neutral')+'"></span>'+ind.name+'</span>';
        h+='<span class="cat">'+(CATS[cat]||cat)+'</span></div>';
        h+='<div class="vl">'+ind.val+'</div>';
        h+='<div class="ex">'+ind.explain+'</div>';
        h+='</div>';
      });
    });

    h+='<h4>Puana Katkılar</h4>';
    i.pros.forEach(p=>h+='<div style="color:var(--long);font-family:JetBrains Mono;font-size:12px;line-height:1.9">✓ '+p.t+' <span style="color:var(--mut)">(+'+p.w+')</span></div>');
    i.cons.forEach(p=>h+='<div style="color:var(--short);font-family:JetBrains Mono;font-size:12px;line-height:1.9">✗ '+p.t+' <span style="color:var(--mut)">(−'+p.w+')</span></div>');
    h+='<div style="color:var(--mut);font-size:10px;margin-top:16px;line-height:1.6">Bu rapor otomatik oluşturulmuştur. Yatırım tavsiyesi değildir; kararı ve riski siz üstlenirsiniz.</div>';
    $('#aninfo').innerHTML=h;
    $('#btn-ansend').disabled=false;window._an={symbol:sym,tf:tf}; setAnalysisTf(tf,false);
    $('#an-status').textContent='son analiz '+new Date().toLocaleTimeString('tr-TR');
    /* coin info + news paralel çek */
    loadCoinInfo(sym);
  }catch(e){
    $('#an-status').textContent='Analiz yüklenemedi — bağlantıyı ve coin kodunu kontrol et.';
    toast('Analiz yüklenemedi: '+(e&&e.message?e.message:'bilinmeyen hata'),true);
  }finally{$('#btn-an').disabled=false}
};
async function loadCoinInfo(sym){
  try{
    const d=await api('/api/coininfo?symbol='+sym);
    let h='';
    const g=d.gecko||{},t=d.ticker||{},c=d.contract||{};
    if(g.name){
      h+='<div style="color:var(--text);font-size:15px;font-weight:600;margin-bottom:8px">'+g.name+' <span style="color:var(--mut);font-size:11px">('+d.base+')</span></div>';
    }
    const num=(x,d_)=>x==null?'—':(typeof x==='number'?(x>1000?x.toLocaleString('en-US',{maximumFractionDigits:0}):x.toFixed(d_||2)):x);
    const row=(k,v)=>'<div style="display:flex;justify-content:space-between;padding:3px 0"><span style="color:var(--mut)">'+k+'</span><span style="color:var(--text)">'+v+'</span></div>';
    if(g.market_cap_rank)h+=row('Rank',	'#'+g.market_cap_rank);
    if(g.market_cap)h+=row('Market Cap','$'+num(g.market_cap));
    if(t.quote_volume_24h)h+=row('Hacim 24s','$'+num(t.quote_volume_24h));
    if(d.open_interest)h+=row('Open Interest',num(d.open_interest)+' '+d.base);
    if(d.funding_pct!=null)h+=row('Funding',(d.funding_pct>=0?'+':'')+d.funding_pct.toFixed(4)+'%');
    if(g.circulating)h+=row('Dolaşımda',num(g.circulating)+' '+d.base);
    if(g.max_supply)h+=row('Max Arz',num(g.max_supply)+' '+d.base);
    if(g.change_7d!=null)h+=row('7g değişim',(g.change_7d>=0?'+':'')+g.change_7d.toFixed(1)+'%');
    if(g.change_30d!=null)h+=row('30g değişim',(g.change_30d>=0?'+':'')+g.change_30d.toFixed(1)+'%');
    if(g.ath){
      const chg=g.ath_change!=null?' ('+g.ath_change.toFixed(1)+'% aşağı)':'';
      h+=row('ATH','$'+num(g.ath,4)+chg);
    }
    if(g.genesis_date)h+=row('Kuruluş',g.genesis_date);
    if(c.onboard_ts){
      const dt=new Date(c.onboard_ts).toLocaleDateString('tr-TR');
      h+=row('Perp listeleme',dt);
    }
    if(g.categories&&g.categories.length){
      h+='<div style="margin-top:8px"><span style="color:var(--mut)">Kategoriler:</span> ';
      h+=g.categories.map(x=>'<span style="background:var(--panel2);padding:2px 8px;border-radius:12px;font-size:11px;margin:2px 4px 2px 0;display:inline-block">'+x+'</span>').join('');
      h+='</div>';
    }
    if(g.homepage||g.twitter||(g.explorers&&g.explorers.length)){
      h+='<div style="margin-top:10px;padding-top:8px;border-top:1px solid var(--line);font-size:11px">';
      if(g.homepage)h+='<a href="'+g.homepage+'" target="_blank" style="color:var(--blue);margin-right:12px">🌐 Site</a>';
      if(g.twitter)h+='<a href="https://twitter.com/'+g.twitter+'" target="_blank" style="color:var(--blue);margin-right:12px">🐦 @'+g.twitter+'</a>';
      if(g.explorers&&g.explorers[0])h+='<a href="'+g.explorers[0]+'" target="_blank" style="color:var(--blue)">🔗 Explorer</a>';
      h+='</div>';
    }
    if(!h)h='<div style="color:var(--mut)">Coin metadatası bulunamadı.</div>';
    $('#coininfo').innerHTML=h;
    /* haber */
    const nb=$('#coinnews');
    if(d.news&&d.news.length){
      nb.innerHTML=d.news.map(n=>'<div class="newsrow" onclick="window.open(\\''+n.link+'\\')"><div class="src">'+n.src+'</div><div>'+n.title+'</div></div>').join('');
    }else{
      nb.innerHTML='<div style="padding:14px;color:var(--mut);font-size:12px">Bu coine dair son haber bulunamadı. Haberler RSS kaynaklarından başlığında coin adı geçenlere göre süzülür.</div>';
    }
  }catch(e){}
}
$('#btn-ansend').onclick=async()=>{
  if(!window._an)return;
  const b=$('#btn-ansend');b.disabled=true;
  try{
    const r=await api('/api/analyze/send',{method:'POST',body:JSON.stringify(window._an)});
    toast(r.msg,!r.ok);
  }catch(e){toast('Sunucuya ulaşılamadı — perpradar_web.py çalışıyor mu?',true)}
  b.disabled=false;
};
/* ayarlar */
const LBL={bot_token:'Telegram Bot Token',chat_id:'Chat ID(ler) — virgülle çoklu',
timeframe:'Zaman dilimi (5m/15m/1h/4h)',scan_every_sec:'Tarama aralığı (sn)',
min_quote_vol:'Min 24s hacim (USDT)',max_symbols:'Maks coin sayısı',
score_threshold:'Sinyal skor eşiği',vol_confirm:'Hacim teyidi (örn. 1.1)',
trend_adx_min:'Trend rejimi için min ADX',range_adx_max:'Range rejimi için maks ADX',
cooldown_min:'Cooldown (dk)',
sl_atr_mult:'Stop ATR çarpanı',min_sl_pct:'Min stop mesafesi %',
max_sl_pct:'Maks stop mesafesi %',swing_lookback:'Salınım bakış (mum)',
swing_buffer_atr:'Fitil tamponu (ATR)',min_abs_score:'Min mutlak güç puanı',score_max_pts:'Skor tavanı (puan=100)',
yayin_acik:'Telegram yayını (1=açık, 0=kapalı)',oi_filter:'OI süzgeci (1=açık, 0=kapalı)',
smart_stop:'Akıllı stop (1=açık, 0=kapalı)',smart_stop_min_score:'Akıllı stop min skor',
smart_stop_min_vol:'Akıllı stop min hacim x',
rsi_long_hard:'LONG RSI kesin veto',rsi_short_hard:'SHORT RSI kesin veto',
divergence_veto_below:'Divergence veto skor altı',low_vol_min_score:'Düşük volatilite min skor',
btc_15m_override_score:'BTC 15dk aşma skoru',btc_1h_override_score:'BTC 1s aşma skoru',
btc_mixed_min_score:'BTC karışık min skor',
max_entry_chase_pct:'Maks giriş kovalama %',max_entry_pullback_pct:'Maks girişe karşı sarkma %',
time_stop_hours:'Zaman stopu — kaç saatte hedef gelmezse kapat',
max_hold_hours:'Üst tutma süresi (saat)',
tp_r_mults:'TP çarpanları (R, virgülle)',news_every_sec:'Haber kontrol aralığı (sn)',
max_news_per_cycle:'Tur başına maks haber',report_hours:'Rapor saatleri (örn. 9,15,21)',
rsi_auto_min:'Oto RSI mesaj aralığı (dk, min 15)',btc_pause_pct:'BTC türbülans eşiği %',
btc_trend_filter:'BTC trend filtresi (1/0)',max_open_per_side:'Aynı yönde maks açık işlem',
max_open_total:'Toplam maks açık işlem',max_new_per_cycle:'Tur başına maks yeni işlem',
loss_streak_pause:'Kaç ardışık stopta mola',loss_pause_hours:'Mola süresi (saat)',
allowed_sides:'İzinli yön (both/long/short)',
max_signals_per_day:'Günlük maks sinyal (0=sınırsız)',panel_key:'Panel şifresi (boş=şifresiz)'};
async function loadCfg(){
  const c=await api('/api/config');const f=$('#setform');f.innerHTML='';
  Object.keys(LBL).forEach(k=>{
    f.insertAdjacentHTML('beforeend','<div class="set"><label>'+LBL[k]+'</label><input data-k="'+k+'" value="'+(c[k]??'')+'"></div>')});
}
$('#btn-save').onclick=async()=>{
  const body={};document.querySelectorAll('#setform input').forEach(i=>body[i.dataset.k]=i.value);
  const r=await api('/api/config',{method:'POST',body:JSON.stringify(body)});
  toast(r.msg,!r.ok);
};
</script></body></html>"""

@app.get("/", response_class=HTMLResponse)
def index():
    return (PAGE.replace("__LOGO_MARK__", LOGO_MARK)
                .replace("__LOGO_WORD__", LOGO_WORD))

def _autostart_engine():
    """Uygulama acilinca tarama motorunu otomatik baslatir.
    Bot Token ve Chat ID doluysa calisir; sunucu yeniden baslasa bile
    panelden Baslat'a basmaya gerek kalmaz."""
    global ENGINE
    try:
        if not CFG.get("bot_token") or not CFG.get("chat_id"):
            print("[otomatik baslatma] Bot Token / Chat ID bos - motor beklemede.")
            return
        if ENGINE and ENGINE.is_alive() and not ENGINE.stop_flag.is_set():
            return
        ENGINE = Engine(dict(CFG))
        ENGINE.start()
        print("[otomatik baslatma] Tarama motoru basladi.")
    except Exception as e:
        print("[otomatik baslatma] Hata:", e)


if __name__ == "__main__":
    print("="*60)
    print("  PERPRADAR TERMINAL")
    print("  Tarayıcıda aç:  http://localhost:8000")
    print("  Telefondan (aynı Wi-Fi):  http://<bilgisayar-ip>:8000")
    print("="*60)
    _autostart_engine()
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="warning")

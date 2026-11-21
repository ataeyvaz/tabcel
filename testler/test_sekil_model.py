"""T11 / S1: şekil modeli ve geometri (`model/sekil.py`, Qt yok)."""
import pytest

from tabcel.model.grafik import Konum
from tabcel.model.sayfa import CalismaKitabi
from tabcel.model.sekil import (MetinParcasi, Paragraf, Sekil, belirtme_ucu, geometri, tasma, uc_ayarlari)


def emsal(ayarlar=(("adj1", -88473), ("adj2", -205965)), boyut=(43, 29)):
    """GABİM 'Emsal Krokisi' E:1 kutusu (Excel'de 32,5 × 21,9 pt ≈ 43 × 29 px)."""
    return Sekil(tur="wedgeRectCallout", ayarlar=ayarlar, boyut=boyut, dolgu="FFFFFF", dolgu_opaklik=0.5,
                 cizgi="FF0000", cizgi_kalinlik=1.75,
                 paragraflar=(Paragraf((MetinParcasi("E:1", kalin=True, renk="FF0000", boyut=11),)),))


def test_degismez_ve_dogrulama():
    s = emsal()
    assert s.metin == "E:1" and s.belirtme_mi and s.ayar("adj1") == -88473
    with pytest.raises(Exception):
        s.tur = "rect"
    with pytest.raises(ValueError):
        Sekil(boyut=(0, 5))
    with pytest.raises(ValueError):
        Sekil(dikey="yan")
    with pytest.raises(ValueError):
        Sekil(dolgu_opaklik=1.5)
    with pytest.raises(ValueError):
        Paragraf(hizalama="iki yana")
    assert Sekil(tur="wedgeRectCallout").ayar("adj2") == 62500   # avLst yoksa ECMA-376 varsayılanı


def test_belirtme_ucu_ve_tersi():
    w, h = 43, 29
    ux, uy = belirtme_ucu("wedgeRectCallout", (("adj1", -88473), ("adj2", -205965)), w, h)
    assert ux == pytest.approx(21.5 - 0.88473 * 43) and uy == pytest.approx(14.5 - 2.05965 * 29)
    a1, a2 = uc_ayarlari(w, h, ux, uy)
    assert a1 == ("adj1", -88473) and a2 == ("adj2", -205965)


def test_kutu_belirtme_ucu_ust_kenardan():
    """E:1: uç çok yukarıda (|dy| > |dx·h/w|) → ok üst kenardan çıkar (x1 = w·2/12, x2 = w·5/12: dxPos < 0)."""
    (tur, nok), = geometri("wedgeRectCallout", (("adj1", -88473), ("adj2", -205965)), 120, 60)
    assert tur == "cokgen" and len(nok) == 16
    ux, uy = belirtme_ucu("wedgeRectCallout", (("adj1", -88473), ("adj2", -205965)), 120, 60)
    assert nok[1] == (20, 0) and nok[2] == pytest.approx((ux, uy)) and nok[3] == (50, 0)
    # öbür kenarlar düz: uç noktaları kenar üstüne çöker (y1 = h·2/12 = 10, dyPos < 0)
    assert nok[6] == (120, 10) and nok[10] == (20, 60) and nok[14] == (0, 10)


def test_kutu_belirtme_ucu_sol_kenardan():
    """Uç solda ve az aşağıda: sol kenardan çıkar (y1 = h·7/12, y2 = h·10/12: dyPos > 0)."""
    ayar = (("adj1", -150000), ("adj2", 20000))
    (_, nok), = geometri("wedgeRectCallout", ayar, 120, 60)
    ux, uy = belirtme_ucu("wedgeRectCallout", ayar, 120, 60)
    assert nok[14] == pytest.approx((ux, uy)) and nok[13] == (0, 50) and nok[15] == (0, 35)
    assert nok[2] == (20, 0)    # üst kenar düz: xt = x1 = w·2/12 (dxPos < 0)


def test_tasma_ve_diger_turler():
    assert tasma(Sekil(tur="rect", boyut=(50, 20))) == (0, 0, 0, 0)
    s = emsal()
    sol, ust, sag, alt = tasma(s)
    assert sol == 17 and ust == 46 and sag == 0 and alt == 0    # uç (-16,5; -45,2)
    assert geometri("ellipse", (), 40, 20) == [("elips", (0.0, 0.0, 40, 20))]
    (_, yk), = geometri("roundRect", (), 60, 30)
    assert len(yk) == 4 * 9 and min(p[0] for p in yk) == pytest.approx(0) and max(p[1] for p in yk) == pytest.approx(30)
    (_, el), = geometri("wedgeEllipseCallout", (("adj1", 0), ("adj2", 100000)), 40, 20)
    assert el[-1] == (20, 30)                                  # uç: merkezin bir yükseklik altı (10 + 20)
    (_, bil), = geometri("cloud", (), 30, 10)                   # bilinmeyen: dikdörtgen
    assert bil == [(0.0, 0.0), (30, 0.0), (30, 10), (0.0, 10)]


def test_metin_ata_bicimi_korur():
    s = emsal().metin_ata("E:5\nikinci")
    assert s.metin == "E:5\nikinci" and len(s.paragraflar) == 2
    p = s.paragraflar[0].parcalar[0]
    assert p.kalin and p.renk == "FF0000" and p.boyut == 11
    assert s.metin_ata("").paragraflar == ()


def test_sayfada_nesne_olarak():
    k = CalismaKitabi()
    s = k.sayfalar[0]
    r = s.nesne_ekle(emsal().degistir(konum=Konum(21, 7, 5, 3)))
    assert r.kimlik == 1 and s.nesne(1).metin == "E:1"
    eski = s.nesne_degistir(r.degistir(konum=Konum(10, 2)))
    assert eski.konum == Konum(21, 7, 5, 3) and s.nesne(1).konum == Konum(10, 2)

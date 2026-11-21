"""T11 / S6: panodan resim yapıştırma (Ctrl+V) ve Resmi Değiştir (dosyadan/panodan) — kroki şablonu senaryosu:
resmin üstündeki belirtme çizgileri değiştirmeden sonra da üstte kalır."""
import io
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PIL import Image
from PySide6.QtCore import QMimeData
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from tabcel.model.grafik import Konum, Resim
from tabcel.model.sayfa import CalismaKitabi
from tabcel.model.sekil import Sekil
from tabcel.ui import grid_nesne_etkilesim as gne
from tabcel.ui.grid import Izgara
from tabcel.ui.window import Pencere


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def pencere(app, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: QMessageBox.Ok)   # modal ileti testi kilitlemesin
    p = Pencere(CalismaKitabi())
    p.resize(1000, 700)
    p.show()
    QApplication.processEvents()
    yield p
    p.degisti_mi = lambda: False
    p.close()


def _qimg(w, h, renk="#00A000"):
    img = QImage(w, h, QImage.Format_RGB32)
    img.fill(QColor(renk))
    return img


def _png(w, h, renk=(200, 0, 0)):
    b = io.BytesIO()
    Image.new("RGB", (w, h), renk).save(b, "PNG")
    return b.getvalue()


def test_ekran_alintisi_etkin_hucreye_resim_olarak_yapisir(pencere):
    g = pencere.izgara()
    g._aktif = (5, 3)                                                   # etkin hücre C5
    QApplication.clipboard().setImage(_qimg(300, 150))
    assert g.yapistirilabilir()
    g.yapistir()
    r = [n for n in g.sayfa.nesneler if isinstance(n, Resim)]
    assert len(r) == 1 and r[0].konum == Konum(5, 3) and r[0].boyut == (300, 150)
    assert r[0].veri[:4] == b"\x89PNG" and g._secili_nesne == r[0].kimlik
    g.yigin.geri_al()
    assert not g.sayfa.nesneler                                        # tek geri al adımı


def test_metin_ve_resim_varsa_hucre_yapistirilir(pencere):
    """Excel'den hücre kopyalanınca panoda resim de olur: hücre yapıştırması öncelikli."""
    g = pencere.izgara()
    md = QMimeData()
    md.setText("12\t13")
    md.setImageData(_qimg(50, 20))
    QApplication.clipboard().setMimeData(md)
    assert gne.pano_resmi() is None
    g.yapistir()
    assert not g.sayfa.nesneler and g.sayfa.deger(1, 1) == 12


def test_dis_pano_ic_nesne_kopyasini_gecersiz_kilar(pencere):
    g = pencere.izgara()
    k = g.nesne_ekle(Resim(veri=_png(60, 40), konum=Konum(2, 2), boyut=(60, 40)))
    g.nesne_sec(k)
    g.nesne_kopyala(False)
    assert Izgara._nesne_panosu is not None
    QApplication.clipboard().setImage(_qimg(120, 80))                  # kullanıcı başka yerde ekran alıntısı aldı
    QApplication.processEvents()
    assert Izgara._nesne_panosu is None
    g.nesne_sec(None)
    g.yapistir()
    assert sorted(n.boyut for n in g.sayfa.nesneler) == [(60, 40), (120, 80)]


def _kroki(g):
    """Resim (altta) + üstünde belirtme çizgisi — GABİM 'Emsal Krokisi' düzeni."""
    rk = g.nesne_ekle(Resim(veri=_png(400, 200), ad="Resim 1", konum=Konum(8, 1, 8, 17), boyut=(400, 200)))
    sk = g.nesne_ekle(Sekil(tur="wedgeRectCallout", konum=Konum(12, 4), boyut=(45, 30)))
    return rk, sk


def test_resmi_degistir_panodan_konum_genislik_z_sirasi_korunur(pencere):
    g = pencere.izgara()
    rk, sk = _kroki(g)
    QApplication.clipboard().setImage(_qimg(1000, 300))                # farklı oranlı yeni kroki
    assert g.resim_degistir_panodan(rk)
    r = g.sayfa.nesne(rk)
    assert r.konum == Konum(8, 1, 8, 17) and r.boyut == (400, 120) and r.ad == "Resim 1"
    assert [n.kimlik for n in g.sayfa.nesneler] == [rk, sk]           # şekil hâlâ üstte
    assert Image.open(io.BytesIO(r.veri)).size == (1000, 300)
    g.yigin.geri_al()
    assert g.sayfa.nesne(rk).boyut == (400, 200) and Image.open(io.BytesIO(g.sayfa.nesne(rk).veri)).size == (400, 200)


def test_resmi_degistir_dosyadan_ve_hatalar(pencere, tmp_path, monkeypatch):
    g = pencere.izgara()
    rk, sk = _kroki(g)
    yol = tmp_path / "yeni.png"
    yol.write_bytes(_png(200, 200, (0, 0, 255)))
    monkeypatch.setattr(type(g), "_resim_dosyasi_sor", lambda self: str(yol))
    assert g.resim_degistir_dosyadan(rk) and g.sayfa.nesne(rk).boyut == (400, 400)
    uyarilar = []
    g.uyari.connect(uyarilar.append)
    bozuk = tmp_path / "bozuk.png"
    bozuk.write_bytes(b"resim degil")
    monkeypatch.setattr(type(g), "_resim_dosyasi_sor", lambda self: str(bozuk))
    assert not g.resim_degistir_dosyadan(rk) and uyarilar
    assert not g.resim_degistir(sk, _png(10, 10))                     # şeklin resmi değiştirilemez
    QApplication.clipboard().setText("yalnız metin")
    assert not g.resim_degistir_panodan(rk) and "Panoda resim yok" in uyarilar[-1]


def test_sag_tik_menusunde_resmi_degistir(pencere):
    g = pencere.izgara()
    rk, sk = _kroki(g)
    from PySide6.QtCore import QPoint
    nokta = g.nesne_dikdortgeni(rk).topLeft() + QPoint(5, 5)            # resmin sol üstü (şeklin dışında)
    QApplication.clipboard().setImage(_qimg(30, 30))
    m = g.nesne_menusu(nokta)
    alt = next(a.menu() for a in m.actions() if a.text() == "Resmi Değiştir")
    metinler = {a.text(): a.isEnabled() for a in alt.actions()}
    assert metinler == {"Dosyadan…": True, "Panodan": True}
    QApplication.clipboard().setText("metin")
    m = g.nesne_menusu(nokta)
    alt = next(a.menu() for a in m.actions() if a.text() == "Resmi Değiştir")
    assert {a.text(): a.isEnabled() for a in alt.actions()}["Panodan"] is False


# ------------------------------------------------------------------ T11 S4/S7: şekil metni, ok ucu, yeni şekil
def test_sekil_metni_duzenle_bicim_korunur(pencere, monkeypatch):
    from tabcel.model.sekil import MetinParcasi, Paragraf
    g = pencere.izgara()
    k = g.nesne_ekle(Sekil(tur="wedgeRectCallout", konum=Konum(5, 3), boyut=(45, 30), paragraflar=(
        Paragraf((MetinParcasi("E:1", kalin=True, renk="FF0000"),)),)))
    monkeypatch.setattr(type(g), "_sekil_metni_sor", lambda self, m: "E:5")
    assert g.sekil_metni_duzenle(k)
    n = g.sayfa.nesne(k)
    assert n.metin == "E:5" and n.paragraflar[0].parcalar[0].kalin and n.paragraflar[0].parcalar[0].renk == "FF0000"
    g.yigin.geri_al()
    assert g.sayfa.nesne(k).metin == "E:1"
    monkeypatch.setattr(type(g), "_sekil_metni_sor", lambda self, m: None)   # iptal
    assert not g.sekil_metni_duzenle(k)


def test_ok_ucu_tutamaci_surukleme(pencere):
    from PySide6.QtCore import QPoint
    g = pencere.izgara()
    k = g.nesne_ekle(Sekil(tur="wedgeRectCallout", konum=Konum(8, 5), boyut=(60, 30),
                           ayarlar=(("adj1", -20833), ("adj2", 62500))))
    g.nesne_sec(k)
    dik = g.nesne_dikdortgeni(k)
    uc = g._uc_noktasi(g.sayfa.nesne(k), dik)
    assert g._nesne_isabet(uc) == (k, "uc")
    assert g._nesne_fare_bas(uc)
    hedef = QPoint(dik.left() - 40, dik.top() - 50)
    g._nesne_fare_hareket(hedef, False)
    g._nesne_fare_birak()
    n = g.sayfa.nesne(k)
    assert n.konum == Konum(8, 5) and n.boyut == (60, 30)           # kutu yerinde, yalnız uç değişti
    yeni_uc = g._uc_noktasi(n, g.nesne_dikdortgeni(k))
    assert abs(yeni_uc.x() - hedef.x()) <= 1 and abs(yeni_uc.y() - hedef.y()) <= 1
    g.yigin.geri_al()
    assert dict(g.sayfa.nesne(k).ayarlar)["adj1"] == -20833


def test_ekle_sekmesinden_sekil(pencere):
    for tur in ("wedgeRectCallout", "rect", "roundRect", "ellipse"):
        pencere.eylemler[f"sekil_ekle.{tur}"].trigger()
    g = pencere.izgara()
    turler = [n.tur for n in g.sayfa.nesneler]
    assert turler == ["wedgeRectCallout", "rect", "roundRect", "ellipse"]
    s = g.sayfa.nesneler[0]
    assert s.dolgu == "4472C4" and s.yazi_rengi == "FFFFFF" and g._secili_nesne == g.sayfa.nesneler[-1].kimlik


def test_kucuk_sekil_boyutlandirilabilir(pencere):
    from PySide6.QtCore import QPoint
    g = pencere.izgara()
    k = g.nesne_ekle(Sekil(tur="rect", konum=Konum(5, 3), boyut=(45, 30)))
    g.nesne_sec(k)
    dik = g.nesne_dikdortgeni(k)
    se = g._tutamac_dikdortgenleri(dik)["se"].center()
    g._nesne_fare_bas(se)
    g._nesne_fare_hareket(se - QPoint(25, 15), False)
    g._nesne_fare_birak()
    w, h = g.sayfa.nesne(k).boyut
    assert w < 40 and h < 30                                         # resim/grafik alt sınırı (40×30) şekle uygulanmaz

"""Eagle köprüsü (Tabcel tarafı): K1 EagleViewer'da Düzenle + geri getir, K2 gelen resmi ekleme, K3 PDF'i EaglePDF'te aç,
K4 seçimi Sözcük'e gönder, K5 komut çubuğu."""
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QBuffer, QByteArray, QEventLoop, QIODevice
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QMessageBox

from tabcel.model.grafik import Konum
from tabcel.model.resim_yukle import resim_olustur
from tabcel.model.sayfa import CalismaKitabi
from tabcel.ui import eagle_kopru as kopru
from tabcel.ui import kopru_baglanti as kb
from tabcel.ui.window import Pencere


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _ortam(app, monkeypatch, tmp_path):
    for ad in ("critical", "warning", "information"):
        monkeypatch.setattr(QMessageBox, ad, lambda *a, **k: QMessageBox.Ok)
    monkeypatch.setattr(kopru, "gecici_kok", lambda: tmp_path / "EagleKopru")
    monkeypatch.setattr(kopru, "kurulu_mu", lambda ad: True)
    acilan = []
    monkeypatch.setattr(kopru, "ac", lambda ad, yol: acilan.append((ad, str(yol))) or True)
    return acilan


def png(en=40, boy=20, renk="red") -> bytes:
    im = QImage(en, boy, QImage.Format_RGB32)
    im.fill(QColor(renk))
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    im.save(buf, "PNG")
    return bytes(ba)


def bekle(kosul, sure=6.0):
    son = time.monotonic() + sure
    while time.monotonic() < son:
        QApplication.processEvents(QEventLoop.AllEvents, 50)
        if kosul():
            return True
        time.sleep(0.02)
    return False


def pencere_resimli():
    p = Pencere(CalismaKitabi())
    p.show()
    g = p.izgara()
    kimlik = g.nesne_ekle(resim_olustur(png(), ad="Kroki", konum=Konum(2, 3)))
    return p, g, kimlik


def test_k1_duzenle_ve_geri_getir(_ortam):
    p, g, kimlik = pencere_resimli()
    once = g.sayfa.nesne(kimlik)
    assert g.resim_eagleviewer_duzenle(kimlik)
    (ad, yol), = _ortam
    assert ad == kopru.EAGLEVIEWER and yol.endswith("Kroki.png") and open(yol, "rb").read() == once.veri
    assert kopru.kopru_dosyasi_mi(yol)
    yeni = png(80, 80, "blue")                                   # EagleViewer'da kırpıldı/değişti ve kaydedildi
    with open(yol + ".tmp", "wb") as f:
        f.write(yeni)
    os.replace(yol + ".tmp", yol)
    assert bekle(lambda: g.sayfa.nesne(kimlik).veri == yeni)
    sonra = g.sayfa.nesne(kimlik)
    assert sonra.konum == once.konum and sonra.boyut[0] == once.boyut[0] and sonra.boyut[1] == once.boyut[0]   # 1:1 oran
    assert [n.kimlik for n in g.sayfa.nesneler] == [kimlik]     # z sırası/kimlik korunur
    g.geri_al()                                                  # TEK geri al adımı
    assert g.sayfa.nesne(kimlik).veri == once.veri
    p.degisti_mi = lambda: False
    p.close()
    assert not os.path.exists(os.path.dirname(yol))             # kapanınca geçici klasör silindi


def test_k1_silinen_resim_izlemeyi_birakir(_ortam):
    p, g, kimlik = pencere_resimli()
    g.resim_eagleviewer_duzenle(kimlik)
    yol = _ortam[0][1]
    g.nesne_sec(kimlik)
    g.nesne_sil()
    with open(yol, "wb") as f:
        f.write(png(10, 10, "green"))
    assert bekle(lambda: kimlik not in g.__dict__.get("_kopru_duzenlemeleri", {}))
    assert g.sayfa.nesneler == [] or all(n.kimlik != kimlik for n in g.sayfa.nesneler)


def test_k1_kamera_resmi_ve_kurulu_degil(_ortam, monkeypatch):
    p, g, kimlik = pencere_resimli()
    g.nesne_uygula(g.sayfa.nesne(kimlik).degistir(kaynak="$A$1:$B$2"))
    assert not g.resim_eagleviewer_duzenle(kimlik) and not _ortam
    p2, g2, k2 = pencere_resimli()
    monkeypatch.setattr(kopru, "kurulu_mu", lambda ad: False)
    uyarilar = []
    g2.uyari.connect(uyarilar.append)
    assert not g2.resim_eagleviewer_duzenle(k2) and "bulunamadı" in uyarilar[0]


def test_k1_menude(_ortam):
    p, g, kimlik = pencere_resimli()
    from PySide6.QtCore import QPoint
    n = g.sayfa.nesne(kimlik)
    dik = g._nesne_dikdortgeni(n)[0]
    m = g.nesne_menusu(dik.center())
    assert any(a.text() == "EagleViewer'da Düzenle…" and a.isEnabled() for a in m.actions())


def test_k2_gelen_resim_etkin_hucreye(tmp_path):
    p = Pencere(CalismaKitabi())
    p.show()
    p.activateWindow()
    kb._son_pencere = None
    g = p.izgara()
    g.hucre_sec(4, 2) if hasattr(g, "hucre_sec") else None
    aktif = tuple(g._aktif)
    f = tmp_path / "foto 1.png"
    f.write_bytes(png(30, 30))
    tamam, ileti = kb.isle({"komut": "ekle", "tur": "resim", "dosya": str(f), "kaynak": "EagleViewer", "dosya_adi": "foto 1.png"})
    assert tamam, ileti
    hedef = kb.hedef_pencere(olustur=False)
    n = hedef.izgara().sayfa.nesneler[-1]
    assert n.veri == f.read_bytes() and n.ad == "foto 1"
    if hedef is p:
        assert (n.konum.satir, n.konum.sutun) == aktif
    hedef.izgara().geri_al()
    assert n.kimlik not in [x.kimlik for x in hedef.izgara().sayfa.nesneler]
    bozuk = tmp_path / "b.png"
    bozuk.write_bytes(b"degil")
    assert not kb.isle({"komut": "ekle", "tur": "resim", "dosya": str(bozuk)})[0]
    assert not kb.isle({"komut": "ekle", "tur": "html", "dosya": str(bozuk)})[0]


def test_k3_pdf_eaglepdfte(_ortam):
    p = Pencere(CalismaKitabi())
    p.show()
    p.izgara().hucre_gir(1, 1, "Rapor")
    assert kb.pdf_eaglepdf_ac(p)
    (ad, yol), = _ortam
    assert ad == kopru.EAGLEPDF and yol.endswith(".pdf") and os.path.getsize(yol) > 0


def test_k4_secim_html_ve_gonderme(monkeypatch):
    p = Pencere(CalismaKitabi())
    p.show()
    g = p.izgara()
    g.hucre_gir(1, 1, "Ad")
    g.hucre_gir(1, 2, "Değer")
    g.hucre_gir(2, 1, "Işık <&>")
    g.hucre_gir(2, 2, "12")
    g.sec((1, 1), (2, 2))
    html = kb.secim_html(g)
    assert "<table border=\"1\"" in html and "Işık &lt;&amp;&gt;" in html and "Değer" in html
    giden = []
    monkeypatch.setattr(kopru, "ekle_gonder", lambda ad, tur, yol, kaynak, geri=None: giden.append((ad, tur, str(yol))))
    assert kb.secimi_sozcuke_gonder(p)
    (ad, tur, yol), = giden
    assert ad == kopru.SOZCUK and tur == "html" and open(yol, encoding="utf-8").read() == html


def test_k5_komut_cubugu(_ortam):
    p = Pencere(CalismaKitabi())
    p.show()
    p.izgara().hucre_gir(1, 1, "Rapor")
    assert p.komut_cubugu_kisayolu.key().toString() == "Ctrl+Shift+P"
    assert "dosya.eagle_pdf" in p.eylemler and p.eylemler["dosya.eagle_pdf"].shortcut().isEmpty()
    d = kopru.komut_cubugu_ac(p, kb.paket_komutlari(p))
    metinler = [d.liste.item(i).text() for i in range(d.liste.count())]
    assert "Eagle Office › PDF Olarak EaglePDF'te Aç" in metinler
    assert any("Otomatik Toplam" in t for t in metinler)        # pencerenin kendi komutları da var
    d.kutu.setText("eaglepdf")
    d.calistir()
    assert bekle(lambda: _ortam and _ortam[0][0] == kopru.EAGLEPDF, 3)


def test_k5_kisayol_izgara_odaktayken(_ortam):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QDialog
    p = Pencere(CalismaKitabi())
    p.show()
    QApplication.setActiveWindow(p)
    g = p.izgara()
    g.setFocus()
    bekle(lambda: g.hasFocus(), 1)
    QTest.keyClick(g, Qt.Key_P, Qt.ControlModifier | Qt.ShiftModifier)
    assert bekle(lambda: any(d.objectName() == "eagleKomutCubugu" and d.isVisible()
                             for d in p.findChildren(QDialog)), 2)
    assert g.sayfa.hucre(0, 0) is None if hasattr(g.sayfa, "hucre") else True   # hücreye "P" yazılmadı

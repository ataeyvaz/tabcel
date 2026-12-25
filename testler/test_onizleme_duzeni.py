"""Yazdırma önizlemesinde Sayfa Yapısı çubuğu: yön, kâğıt, kenar, ölçekleme, taşma uyarısı, geri al."""

from PySide6.QtWidgets import QApplication

from tabcel.model.sayfa import Hucre


def _onizleme(w):
    from tabcel.ui import yazdir as yz
    from tabcel.ui.baski_onizleme import OnizlemePenceresi
    from tabcel.ui.onizleme_duzeni import TabcelDuzeni
    d = OnizlemePenceresi(w, lambda pr: yz.yazdir(pr, w._yazdirilacak(), "deneme"), yazdir=lambda: None,
                          duzen=TabcelDuzeni(w))
    d.show()
    QApplication.processEvents()
    return d


def test_onizlemeden_sayfa_yapisi_ve_tasma():
    QApplication.instance() or QApplication([])
    from tabcel.ui.window import Pencere
    w = Pencere()
    g = w.izgara()
    g.sayfa.toplu_yaz({(r, c): Hucre(f"uzun bir metin {r}-{c}") for r in range(1, 6) for c in range(1, 31)})
    d = _onizleme(w)
    c = d.duzen_cubugu
    assert set(c.kutular) == {"yon", "kagit", "kenar", "olcek"}
    assert c.kutular["yon"].currentData() == "dikey" and c.kutular["olcek"].currentData() == "yok"
    assert c.tasma() and "taşıyor" in c.tasma()
    assert "⚠" in d.bilgi.text()
    once = d.sayfa_sayisi()

    c.sec("yon", "yatay")
    QApplication.processEvents()
    assert g.sayfa.sayfa_yapisi.yon == "yatay"
    assert "yatay" in d.bilgi.text()

    c.sec("olcek", "sutun")
    QApplication.processEvents()
    y = g.sayfa.sayfa_yapisi
    assert y.sigdir_genislik and not y.sigdir_yukseklik
    assert c.tasma() is None and d.sayfa_sayisi() < once and d.hata is None

    c.sec("kenar", "dar")
    c.sec("kagit", "A3")
    y = g.sayfa.sayfa_yapisi
    assert (y.sol, y.sag, y.kagit) == (0.64, 0.64, "A3")

    c.sec("olcek", "o75")
    y = g.sayfa.sayfa_yapisi
    assert y.olcek == 75 and not y.sigdir_genislik
    d.close()
    for _ in range(5):                       # her değişiklik ayrı geri al
        g.geri_al()
    y = g.sayfa.sayfa_yapisi
    assert (y.yon, y.kagit, y.olcek, y.sigdir_genislik, y.sol) == ("dikey", "A4", 100, False, 1.78)


def test_ozel_deger_ozel_gorunur():
    QApplication.instance() or QApplication([])
    from tabcel.ui.window import Pencere
    w = Pencere()
    w.sayfa_yapisi_degistir(ust=3.0, olcek=63)
    w.izgara().sayfa.toplu_yaz({(1, 1): Hucre("a")})
    c = _onizleme(w).duzen_cubugu
    assert c.kutular["kenar"].currentText() == "Özel"
    assert c.kutular["olcek"].currentText() == "Özel"

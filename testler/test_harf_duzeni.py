"""Büyük/küçük harf düzeni (hücreler, zengin metin, geri al), cümle başı denetimi ve Türkçe baskı önizleme."""

from tabcel import harf_kurallari as hk
from tabcel.model import harf_duzeni as hd
from tabcel.model.adres import Aralik
from tabcel.model.komutlar import GeriAlYigini
from tabcel.model.sayfa import Hucre, Sayfa
from tabcel.model.sekil import MetinParcasi


def _yaz(s, r, c, deger=None, formul=None):
    s.toplu_yaz({(r, c): Hucre(deger, formul)})


def test_metin_hucreleri_donusur_digerleri_kalir():
    s = Sayfa("Sayfa1")
    _yaz(s, 1, 1, "ığdır iğne")
    _yaz(s, 2, 1, 42.0)
    _yaz(s, 3, 1, formul='=UPPER("a")')
    _yaz(s, 4, 1, "Dışarıda")
    k = hd.harf_plani(s, [Aralik(1, 1, 3, 1)], hk.BUYUK)
    y = GeriAlYigini()
    y.calistir(k)
    assert s.hucre(1, 1).deger == "IĞDIR İĞNE"
    assert s.hucre(2, 1).deger == 42.0
    assert s.hucre(3, 1).formul == '=UPPER("a")'
    assert s.hucre(4, 1).deger == "Dışarıda"                 # seçim dışı
    y.geri_al()
    assert s.hucre(1, 1).deger == "ığdır iğne"


def test_tum_sayfa_ve_ters():
    s = Sayfa("Sayfa1")
    _yaz(s, 1, 1, "cAPS lOCK")
    _yaz(s, 9, 9, "İyi Işıklar")
    GeriAlYigini().calistir(hd.harf_plani(s, None, hk.TERS))
    assert s.hucre(1, 1).deger == "Caps Lock"
    assert s.hucre(9, 9).deger == "iYİ ıŞIKLAR"


def test_zengin_metin_parcalari_korunur_ve_geri_alinir():
    s = Sayfa("Sayfa1")
    _yaz(s, 1, 1, "kırmızı yazı")
    parcalar = (MetinParcasi("kırmızı", kalin=True, renk="FF0000"), MetinParcasi(" yazı"))
    s.zengin[(1, 1)] = parcalar
    y = GeriAlYigini()
    y.calistir(hd.harf_plani(s, [Aralik(1, 1, 1, 1)], hk.BASLIK))
    z = s.zengin_metin(1, 1)
    assert s.hucre(1, 1).deger == "Kırmızı Yazı"
    assert [p.metin for p in z] == ["Kırmızı", " Yazı"] and z[0].kalin and z[0].renk == "FF0000"
    y.geri_al()
    assert s.zengin_metin(1, 1) == parcalar


def test_dongu_kipi():
    s = Sayfa("Sayfa1")
    _yaz(s, 1, 1, "merhaba dünya")
    assert hd.dongu_kipi(s, None) == hk.BUYUK
    _yaz(s, 1, 1, "MERHABA DÜNYA")
    assert hd.dongu_kipi(s, None) == hk.BASLIK


def test_cumle_baslari_bulunur_ve_duzeltilir():
    s = Sayfa("Sayfa1")
    _yaz(s, 1, 1, "adet")                                     # tek sözcük: bakılmaz
    _yaz(s, 2, 1, "teslim edildi. fatura bekleniyor! vb. notlar")
    _yaz(s, 3, 1, "Tamam. sonra bakılır... belki")
    bulunan = hd.cumle_baslari(s, None)
    ozet = [(a, b, t) for a, b, _, t in bulunan]
    assert ozet == [((2, 1), 0, "belirsiz"), ((2, 1), 15, "kesin"), ((2, 1), 34, "kesin"),
                    ((3, 1), 7, "kesin"), ((3, 1), 24, "belirsiz")]
    y = GeriAlYigini()
    y.calistir(hd.cumle_baslari_plani(s, [(a, b) for a, b, t in ozet if t == "kesin"]))
    assert s.hucre(2, 1).deger == "teslim edildi. Fatura bekleniyor! Vb. notlar"
    assert s.hucre(3, 1).deger == "Tamam. Sonra bakılır... belki"
    y.geri_al()
    assert s.hucre(2, 1).deger == "teslim edildi. fatura bekleniyor! vb. notlar"


def test_arayuz_eylemleri_ve_onizleme():
    from PySide6.QtWidgets import QApplication
    from tabcel.ui.window import Pencere
    from tabcel.ui.baski_onizleme import OnizlemePenceresi
    from tabcel.ui import harf_islemleri as hi
    QApplication.instance() or QApplication([])
    w = Pencere()
    for k in ("harf_cumle", "harf_ters", "harf_dongu", "harf_pencere", "cumle_baslari"):
        assert k in w.eylemler
    assert w.bicim_cubugu.harf.menu() is not None
    g = w.izgara()
    g.sayfa.toplu_yaz({(1, 1): Hucre("bir iki")})
    g.sec((1, 1), (1, 1))
    assert hi.uygula(w, hk.BUYUK) == 1
    assert g.sayfa.hucre(1, 1).deger == "BİR İKİ"
    g.geri_al()
    assert g.sayfa.hucre(1, 1).deger == "bir iki"
    # önizleme: yazdırmayla aynı çizim, Türkçe pencere
    from tabcel.ui import yazdir as yz
    d = OnizlemePenceresi(w, lambda pr: yz.yazdir(pr, w._yazdirilacak(), "deneme"), yazdir=lambda: None)
    d.show()
    QApplication.processEvents()
    d.onizleme.updatePreview()
    QApplication.processEvents()
    assert d.sayfa_sayisi() >= 1 and d.hata is None
    assert "sayfa" in d.bilgi.text()
    d.close()

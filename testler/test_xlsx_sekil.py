"""T11 / S2–S3: .xlsx'ten şekil (belirtme çizgisi) ve alternatif içerik (kamera) resmi okuma, z sırası, çizim.
Örnek dosya sentetiktir: openpyxl ile resimli kitap yazılır, çizim parçası Excel'in ürettiği biçimde değiştirilir
(GABİM 'Emsal Krokisi' sayfasındaki yapı: resim + üstünde `wedgeRectCallout`)."""
import io
import os
import sys
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from openpyxl import Workbook
from openpyxl.drawing.image import Image as XlImage
from PIL import Image

from tabcel.io import xlsx_io, xlsx_sekil
from tabcel.model.grafik import Konum, Resim
from tabcel.model.sekil import Sekil

_CAPA = ('<xdr:twoCellAnchor{ek}><xdr:from><xdr:col>{c}</xdr:col><xdr:colOff>{co}</xdr:colOff><xdr:row>{r}</xdr:row>'
         '<xdr:rowOff>{ro}</xdr:rowOff></xdr:from><xdr:to><xdr:col>{c2}</xdr:col><xdr:colOff>0</xdr:colOff>'
         '<xdr:row>{r2}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>{govde}<xdr:clientData/></xdr:twoCellAnchor>')
_PIC = ('<xdr:pic><xdr:nvPicPr><xdr:cNvPr id="{id}" name="{ad}"/><xdr:cNvPicPr/></xdr:nvPicPr><xdr:blipFill>'
        '<a:blip xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:embed="rId1"/>'
        '<a:stretch><a:fillRect/></a:stretch></xdr:blipFill><xdr:spPr><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        '</xdr:spPr></xdr:pic>')
_SP = ('<xdr:sp macro="" textlink=""><xdr:nvSpPr><xdr:cNvPr id="3" name="Dikdörtgen Belirtme Çizgisi 7"/><xdr:cNvSpPr/>'
       '</xdr:nvSpPr><xdr:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="412233" cy="277570"/></a:xfrm>'
       '<a:prstGeom prst="wedgeRectCallout"><a:avLst><a:gd name="adj1" fmla="val -88473"/>'
       '<a:gd name="adj2" fmla="val -205965"/></a:avLst></a:prstGeom>'
       '<a:solidFill><a:schemeClr val="bg1"><a:alpha val="50000"/></a:schemeClr></a:solidFill>'
       '<a:ln w="22225"><a:solidFill><a:srgbClr val="FF0000"/></a:solidFill></a:ln></xdr:spPr>'
       '<xdr:style><a:lnRef idx="2"><a:schemeClr val="accent1"><a:shade val="50000"/></a:schemeClr></a:lnRef>'
       '<a:fillRef idx="1"><a:schemeClr val="accent1"/></a:fillRef><a:effectRef idx="0"><a:schemeClr val="accent1"/>'
       '</a:effectRef><a:fontRef idx="minor"><a:schemeClr val="lt1"/></a:fontRef></xdr:style>'
       '<xdr:txBody><a:bodyPr vertOverflow="clip" anchor="t"/><a:lstStyle/><a:p><a:pPr algn="l"/>'
       '<a:r><a:rPr lang="tr-TR" sz="1100" b="1"><a:solidFill><a:srgbClr val="FF0000"/></a:solidFill></a:rPr>'
       '<a:t>E:1</a:t></a:r></a:p></xdr:txBody></xdr:sp>')
_SP_STIL = ('<xdr:sp macro="" textlink=""><xdr:nvSpPr><xdr:cNvPr id="5" name="Elips 4"/><xdr:cNvSpPr/></xdr:nvSpPr>'
            '<xdr:spPr><a:prstGeom prst="ellipse"><a:avLst/></a:prstGeom></xdr:spPr>'
            '<xdr:style><a:lnRef idx="2"><a:schemeClr val="accent1"><a:shade val="50000"/></a:schemeClr></a:lnRef>'
            '<a:fillRef idx="1"><a:schemeClr val="accent1"/></a:fillRef><a:effectRef idx="0">'
            '<a:schemeClr val="accent1"/></a:effectRef><a:fontRef idx="minor"><a:schemeClr val="lt1"/></a:fontRef>'
            '</xdr:style><xdr:txBody><a:bodyPr anchor="ctr"/><a:p><a:pPr algn="ctr"/><a:r><a:rPr lang="tr-TR"/>'
            '<a:t>Not</a:t></a:r></a:p></xdr:txBody></xdr:sp>')
_GRUP = ('<xdr:grpSp><xdr:nvGrpSpPr><xdr:cNvPr id="9" name="Grup 8"/><xdr:cNvGrpSpPr/></xdr:nvGrpSpPr>'
         '<xdr:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="9525" cy="9525"/><a:chOff x="0" y="0"/>'
         '<a:chExt cx="9525" cy="9525"/></a:xfrm></xdr:grpSpPr></xdr:grpSp>')


def _cizim(ogeler: str) -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">' + ogeler + '</xdr:wsDr>')


def kroki_dosyasi(yol, alternatif=True, grup=True, stil_sekli=False):
    """Sayfa 'Emsal Krokisi': resim (A8) + belirtme çizgisi (G21) [+ AlternateContent resmi (B13)] [+ grup]."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Emsal Krokisi"
    tampon = io.BytesIO()
    Image.new("RGB", (40, 20), (0, 128, 0)).save(tampon, "PNG")
    im = XlImage(io.BytesIO(tampon.getvalue()))
    im.anchor = "A8"
    ws.add_image(im)
    wb.save(yol)
    ogeler = _CAPA.format(ek=' editAs="oneCell"', c=0, co=76200, r=7, ro=165613, c2=12, r2=24,
                          govde=_PIC.format(id=2, ad="Resim 1"))
    ogeler += _CAPA.format(ek="", c=6, co=424847, r=20, ro=32498, c2=7, r2=22, govde=_SP)
    if stil_sekli:
        ogeler += _CAPA.format(ek="", c=2, co=0, r=2, ro=0, c2=4, r2=5, govde=_SP_STIL)
    if alternatif:
        ogeler += ('<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">'
                   '<mc:Choice xmlns:a14="http://schemas.microsoft.com/office/drawing/2010/main" Requires="a14">'
                   + _CAPA.format(ek=' editAs="oneCell"', c=1, co=0, r=12, ro=0, c2=4, r2=15,
                                  govde=_PIC.format(id=4, ad="Kamera 1"))
                   + '</mc:Choice><mc:Fallback/></mc:AlternateContent>')
    if grup:
        ogeler += _CAPA.format(ek="", c=14, co=0, r=1, ro=0, c2=16, r2=3, govde=_GRUP)
    gecici = str(yol) + ".z"
    with zipfile.ZipFile(yol) as z, zipfile.ZipFile(gecici, "w", zipfile.ZIP_DEFLATED) as o:
        for ad in z.namelist():
            o.writestr(ad, _cizim(ogeler).encode("utf-8") if ad == "xl/drawings/drawing1.xml" else z.read(ad))
    os.replace(gecici, yol)
    return str(yol)


def test_sekil_ve_alternatif_resim_okunur(tmp_path):
    kitap, rapor = xlsx_io.ac(kroki_dosyasi(tmp_path / "k.xlsx"))
    s = kitap.sayfalar[0]
    turler = [type(n).__name__ for n in s.nesneler]
    assert turler == ["Resim", "Sekil", "Resim"]                   # belge sırası = z sırası (şekil resmin üstünde)
    sk = s.nesneler[1]
    assert sk.tur == "wedgeRectCallout" and dict(sk.ayarlar) == {"adj1": -88473, "adj2": -205965}
    assert sk.metin == "E:1" and sk.ad == "Dikdörtgen Belirtme Çizgisi 7"
    assert sk.dolgu == "FFFFFF" and sk.dolgu_opaklik == pytest.approx(0.5)
    assert sk.cizgi == "FF0000" and sk.cizgi_kalinlik == pytest.approx(1.75)
    p = sk.paragraflar[0].parcalar[0]
    assert p.kalin and p.renk == "FF0000" and p.boyut == 11
    assert sk.yazi_rengi == "FFFFFF"                                # fontRef lt1 (parça rengi baskın)
    assert sk.konum == Konum(21, 7, round(424847 / 9525), round(32498 / 9525))
    kamera = s.nesneler[2]
    assert kamera.konum == Konum(13, 2) and kamera.veri[:4] == b"\x89PNG"
    assert not any("resim okunamadı" in u for u in rapor.uyarilar)
    assert any("SmartArt" in u for u in rapor.uyarilar)             # grup şekli: kaydedince kaybolur uyarısı sürer


def test_stil_basvurusundan_renkler(tmp_path):
    """spPr'de dolgu/çizgi yoksa xdr:style: dolgu accent1, çizgi accent1 %50 koyu, 1 pt; yazı lt1; ortalı.
    Renkler dosyanın kendi temasından (openpyxl'in yazdığı Office 2007 teması: accent1 = 4F81BD)."""
    kitap, _ = xlsx_io.ac(kroki_dosyasi(tmp_path / "k.xlsx", alternatif=False, grup=False, stil_sekli=True))
    el = next(n for n in kitap.sayfalar[0].nesneler if isinstance(n, Sekil) and n.tur == "ellipse")
    assert el.dolgu == "4F81BD" and el.cizgi == "28405E" and el.cizgi_kalinlik == pytest.approx(1.0)
    assert el.yazi_rengi == "FFFFFF" and el.dikey == "orta" and el.paragraflar[0].hizalama == "orta"
    assert el.paragraflar[0].parcalar[0].renk is None


def test_renk_degistiricileri():
    from xml.etree import ElementTree as ET
    tema = list(xlsx_io._TEMA)

    def oku(xml):
        return xlsx_sekil.renk_oku(ET.fromstring(
            f'<a:solidFill xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">{xml}</a:solidFill>'), tema)
    assert oku('<a:srgbClr val="ff0000"/>') == ("FF0000", 1.0)
    assert oku('<a:schemeClr val="tx1"/>') == ("000000", 1.0)
    assert oku('<a:schemeClr val="bg1"><a:lumMod val="50000"/></a:schemeClr>') == ("808080", 1.0)
    assert oku('<a:srgbClr val="000000"><a:tint val="25000"/></a:srgbClr>')[0] == "BFBFBF"
    assert oku('<a:sysClr val="windowText" lastClr="000000"/>') == ("000000", 1.0)
    assert oku('<a:srgbClr val="00FF00"><a:alpha val="25000"/></a:srgbClr>') == ("00FF00", 0.25)


def test_bozuk_cizim_dosyayi_acmayi_engellemez(tmp_path):
    yol = kroki_dosyasi(tmp_path / "k.xlsx")
    gecici = yol + ".z"
    with zipfile.ZipFile(yol) as z, zipfile.ZipFile(gecici, "w") as o:
        for ad in z.namelist():
            o.writestr(ad, b"<bozuk" if ad == "xl/drawings/drawing1.xml" else z.read(ad))
    os.replace(gecici, yol)
    try:
        kitap, _ = xlsx_io.ac(yol)
    except xlsx_io.XlsxHatasi:
        pytest.skip("openpyxl bozuk çizimi zaten reddediyor")
    assert all(not isinstance(n, Sekil) for n in kitap.sayfalar[0].nesneler)


@pytest.mark.skipif(sys.platform != "win32", reason="EMF yalnız Windows'ta (GDI) çizilir")
def test_emf_png_ye_cevrilir():
    import ctypes
    from ctypes import wintypes
    gdi = ctypes.windll.gdi32
    gdi.CreateEnhMetaFileW.restype = wintypes.HDC
    gdi.CloseEnhMetaFile.restype = wintypes.HANDLE
    gdi.CloseEnhMetaFile.argtypes = [wintypes.HDC]
    gdi.GetEnhMetaFileBits.argtypes = [wintypes.HANDLE, wintypes.UINT, ctypes.c_void_p]
    gdi.DeleteEnhMetaFile.argtypes = [wintypes.HANDLE]
    gdi.Rectangle.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    hdc = gdi.CreateEnhMetaFileW(None, None, None, None)
    gdi.Rectangle(hdc, 10, 10, 200, 80)
    h = gdi.CloseEnhMetaFile(hdc)
    n = gdi.GetEnhMetaFileBits(h, 0, None)
    tampon = ctypes.create_string_buffer(n)
    gdi.GetEnhMetaFileBits(h, n, tampon)
    gdi.DeleteEnhMetaFile(h)
    png = xlsx_sekil.resim_baytlari(tampon.raw)
    assert png is not None and png[:4] == b"\x89PNG"
    assert xlsx_sekil.resim_baytlari(b"cop") is None


# ------------------------------------------------------------------ S3: çizim
@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_belirtme_cizgisi_cizimi(app):
    from PySide6.QtGui import QColor, QImage, QPainter
    from tabcel.ui.sekil_boyayici import sekil_ciz
    from tabcel.model.sekil import tasma
    from testler.test_sekil_model import emsal
    s = emsal(boyut=(60, 30))
    sol, ust, sag, alt = tasma(s)
    img = QImage(60 + sol + 10, 30 + ust + 10, QImage.Format_ARGB32)
    img.fill(QColor("#0000FF"))
    p = QPainter(img)
    sekil_ciz(p, s, sol + 5, ust + 5, 60, 30, 1.0)
    p.end()
    ox, oy = sol + 5, ust + 5
    kenar = img.pixelColor(ox + 30, oy + 30)                         # alt kenar: kırmızı çizgi
    assert kenar.red() > 200 and kenar.blue() < 80
    ic = img.pixelColor(ox + 50, oy + 25)                            # iç: mavi zemin üstünde %50 beyaz
    assert 100 < ic.red() < 160 and ic.blue() > 200
    ux, uy = ox + 30 - 0.88473 * 60, oy + 15 - 2.05965 * 30          # ok ucu kutunun dışında, çizilmiş
    uc = img.pixelColor(round(ux) + 2, round(uy) + 3)
    assert uc.red() > 150 and uc.blue() < 150
    yazi = [img.pixelColor(x, y) for x in range(ox + 9, ox + 40) for y in range(oy + 5, oy + 22)]
    assert any(c.red() > 200 and c.green() < 60 and c.blue() < 60 for c in yazi)   # kırmızı "E:1" yazısı


def test_izgarada_ve_yazdirmada(app, tmp_path):
    from PySide6.QtGui import QImage
    from tabcel.ui.window import Pencere
    kitap, _ = xlsx_io.ac(kroki_dosyasi(tmp_path / "k.xlsx", grup=False))
    p = Pencere(kitap)
    p.resize(1200, 800)
    p.show()
    app.processEvents()
    g = p.izgara()
    sk = next(n for n in g.sayfa.nesneler if isinstance(n, Sekil))
    dik = g.nesne_dikdortgeni(sk.kimlik)
    assert dik is not None and dik.width() == sk.boyut[0]
    goruntu = g.viewport().grab().toImage()
    kenar = goruntu.pixelColor(dik.center().x(), dik.bottom())
    assert kenar.red() > 200 and kenar.green() < 80                  # şeklin kırmızı alt kenarı ekranda
    p.degisti_mi = lambda: False
    p.close()


def test_yazdirmada_sekil(app):
    """Yazdırma/PDF yolu (`SayfaCizici`) şekli çizer; ok ucu kutu dışına taşsa da kırpılmaz."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QImage, QPainter
    from tabcel.model.sayfa import CalismaKitabi, Hucre
    from tabcel.ui import yazdir as yz
    from tabcel.ui.window import Pencere
    from testler.test_sekil_model import emsal
    k = CalismaKitabi()
    k.sayfalar[0].ata(1, 1, Hucre("x"))                              # alan A1'den başlasın: ok ucu sayfada kalsın
    p = Pencere(k)
    p.show()
    g = p.izgara()
    sk = g.sayfa.nesne_ekle(emsal(boyut=(60, 30)).degistir(konum=Konum(8, 3)))
    c = yz.SayfaCizici(g.sayfa, g.yazdirma_yuksekligi, g.font())
    img = QImage(900, 700, QImage.Format_RGB32)
    img.fill(QColor("white"))
    pt = QPainter(img)
    c.ciz(pt, c.dilimler()[0], QRectF(0, 0, 900, 700), 96.0)
    pt.end()
    kirmizi = [(x, y) for y in range(0, 700, 1) for x in range(0, 900, 1)
               if (lambda r: r.red() > 200 and r.green() < 60 and r.blue() < 60)(img.pixelColor(x, y))]
    assert len(kirmizi) > 150                                        # çerçeve + ok + "E:1"
    kutu_ust = min(y for _, y in kirmizi if True)
    x0 = sum(g.sayfa.genislik(i) for i in range(1, 3))
    y0 = sum(g.yazdirma_yuksekligi(i) for i in range(1, 8))
    assert kutu_ust < y0 - 30                                        # ok ucu kutunun ~60 px üstünde: kırpılmadı
    assert any(abs(x - (x0 + 30)) < 3 and abs(y - (y0 + 30)) < 3 for x, y in kirmizi)   # alt kenar yerinde
    p.degisti_mi = lambda: False
    p.close()
    assert sk.kimlik == 1

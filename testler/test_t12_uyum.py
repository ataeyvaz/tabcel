"""T12: Excel uyumu (GABİM ikinci karşılaştırması) — döndürülmüş metin (a), varsayılan yazı tipi ve satır yüksekliği (b),
sayfa yakınlaştırması ve görünüm (c), zengin metin (d), üst/alt bilgi ve dizili açıklamalar (e)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment

from tabcel.io import xlsx_io
from tabcel.model.sayfa import CalismaKitabi, Hucre
from tabcel.model.stil import Stil, stil_sozluk, stil_sozlukten


@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


# ------------------------------------------------------------------ T12a döndürülmüş metin
def test_aci_modeli():
    assert Stil(aci=90).aci == 90 and Stil(aci=255).aci == 255 and Stil(aci=180).aci == 180
    for yanlis in (-1, 181, 254, 256, 45.5):
        with pytest.raises(ValueError):
            Stil(aci=yanlis)
    assert stil_sozlukten(stil_sozluk(Stil(aci=90, kaydir=True))) == Stil(aci=90, kaydir=True)


def test_aci_xlsx_gidis_donus(tmp_path):
    wb = Workbook()
    ws = wb.active
    for i, aci in enumerate((90, 180, 45, 255), start=1):
        ws.cell(1, i, f"başlık {aci}").alignment = Alignment(textRotation=aci, wrap_text=True, vertical="center")
    yol = str(tmp_path / "a.xlsx")
    wb.save(yol)
    k, _ = xlsx_io.ac(yol)
    s = k.sayfalar[0]
    assert [s.stil(1, c).aci for c in range(1, 5)] == [90, 180, 45, 255]
    assert s.stil(1, 1).kaydir and s.stil(1, 1).dikey == "orta"
    xlsx_io.kaydet(k, str(tmp_path / "b.xlsx"))
    ws2 = load_workbook(str(tmp_path / "b.xlsx")).active
    assert [ws2.cell(1, c).alignment.textRotation for c in range(1, 5)] == [90, 180, 45, 255]


def test_dikey_metin_cizimi(app):
    """90°: metin dikey çizilir (mürekkep yüksekliği genişliğinden büyük); 0°: yatay."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QFont, QImage, QPainter
    from tabcel.ui.doner_metin import doner_metin_ciz

    def murekkep(stil):
        img = QImage(60, 200, QImage.Format_RGB32)
        img.fill(QColor("white"))
        p = QPainter(img)
        p.setFont(QFont("Arial", 10))
        p.setPen(QColor("black"))
        if stil.aci:
            doner_metin_ciz(p, QRectF(0, 0, 60, 200), "DİKEY BAŞLIK", stil)
        else:
            p.drawText(QRectF(0, 0, 60, 200), 0, "DİKEY BAŞLIK")
        p.end()
        xs = [x for x in range(60) for y in range(200) if img.pixelColor(x, y).red() < 128]
        ys = [y for x in range(60) for y in range(200) if img.pixelColor(x, y).red() < 128]
        return max(xs) - min(xs), max(ys) - min(ys), (min(ys), max(ys))
    gen, yuk, (ust, alt) = murekkep(Stil(aci=90))
    assert yuk > 3 * gen and alt > 150                                 # alt hiza (varsayılan): alttan başlar
    gen, yuk, (ust, _) = murekkep(Stil(aci=180, dikey="ust"))
    assert yuk > 3 * gen and ust < 20                                  # 180°, üst hiza: yukarıdan başlar
    gen, yuk, _ = murekkep(Stil(aci=255))
    assert yuk > gen                                                    # harfler alt alta


# ------------------------------------------------------------------ T12b yazı tipi ve satır yüksekliği
def test_hucre_yazi_tipi_windowsta_calibri_11():
    """Gerçek Windows platformunda (ayrı süreç; testler ekransız çalışır): Calibri 11, rakam 7 px (Excel'in sütun
    genişliği formülündeki en geniş rakam), satır 18 px."""
    import subprocess
    import sys
    if sys.platform != "win32":
        pytest.skip("yalnız Windows")
    kod = ("from PySide6.QtWidgets import QApplication; from PySide6.QtGui import QFontMetrics; a=QApplication([]);"
           "from tabcel.ui.grid import hucre_yazi_tipi as h; f=h(); m=QFontMetrics(f);"
           "print(f.family(), f.pointSizeF(), m.horizontalAdvance('0'), m.height())")
    ortam = dict(os.environ, QT_QPA_PLATFORM="windows")
    cikti = subprocess.run([sys.executable, "-c", kod], capture_output=True, text=True, env=ortam,
                           cwd=os.path.dirname(os.path.dirname(__file__)), timeout=60).stdout.split()
    if not cikti or cikti[0] != "Calibri":
        pytest.skip(f"Calibri yok: {cikti}")
    assert cikti[1:] == ["11.0", "7", "18"]


def test_dosyadaki_satir_yuksekligi_otomatik_hesaptan_once(app):
    from tabcel.model.stil import Stil
    from tabcel.ui.window import Pencere
    k = CalismaKitabi()
    s = k.sayfalar[0]
    uzun = "çok uzun bir başlık metni " * 6
    for r in (2, 3):
        s.ata(r, 1, Hucre(uzun))
    kim = s.havuz.kimlik(Stil(kaydir=True))
    s.bicim_yaz({(2, 1): kim, (3, 1): kim}, {}, {})
    s.dosya_yukseklik[2] = 40                                       # Excel'in dosyaya yazdığı (customHeight'siz)
    p = Pencere(k)
    p.show()
    g = p.izgara()
    assert g._yuk(2) == g._z(40)                                    # dosyadaki korunur (Excel açılışta yeniden hesaplamaz)
    assert g._yuk(3) > g._z(40)                                     # dosyada yoksa içerik kadar uzar
    p.degisti_mi = lambda: False
    p.close()


# ------------------------------------------------------------------ T12c yakınlaştırma ve görünüm
def test_sayfa_yakinlastirma_ve_gorunum_gidis_donus(app, tmp_path):
    from tabcel.ui.window import Pencere
    wb = Workbook()
    ws = wb.active
    ws["A1"] = 1
    ws.sheet_view.zoomScale = 115
    ws.sheet_view.view = "pageBreakPreview"
    ws2 = wb.create_sheet("İki")
    ws2.sheet_view.zoomScale = 154
    yol = str(tmp_path / "z.xlsx")
    wb.save(yol)
    k, _ = xlsx_io.ac(yol)
    s1, s2 = k.sayfalar
    assert (s1.yakinlastirma, s1.gorunum_turu, s1.sayfa_sonlari) == (115, "pageBreakPreview", True)
    assert (s2.yakinlastirma, s2.gorunum_turu) == (154, "normal")
    p = Pencere(k)
    p.show()
    assert abs(p.izgara().yakinlastirma - 1.15) < 1e-9                # ızgara dosyadaki yakınlaştırmayla açılır
    p.izgara().yakinlastir(1.3)                                        # kullanıcı değiştirir → kaydedilir
    p.degisti_mi = lambda: False
    p.close()
    xlsx_io.kaydet(k, str(tmp_path / "z2.xlsx"))
    wb2 = load_workbook(str(tmp_path / "z2.xlsx"))
    assert wb2.worksheets[0].sheet_view.zoomScale == 130 and wb2.worksheets[0].sheet_view.view == "pageBreakPreview"
    assert wb2.worksheets[1].sheet_view.zoomScale == 154 and wb2.worksheets[1].sheet_view.view in (None, "normal")


# ------------------------------------------------------------------ T12d zengin metin
def _zengin_dosya(yol):
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    wb = Workbook()
    ws = wb.active
    ws["A1"] = CellRichText(['buraya "', TextBlock(InlineFont(b=True, color="FF0000", sz=14), "0"), '" yazın'])
    ws["A2"] = "düz"
    ws.column_dimensions["A"].width = 40
    wb.save(yol)
    return yol


def test_zengin_metin_okunur_yazilir(tmp_path):
    k, _ = xlsx_io.ac(_zengin_dosya(str(tmp_path / "z.xlsx")))
    s = k.sayfalar[0]
    assert s.deger(1, 1) == 'buraya "0" yazın' and s.zengin_metin(2, 1) is None
    z = s.zengin_metin(1, 1)
    assert [p.metin for p in z] == ['buraya "', "0", '" yazın'] and z[1].kalin and z[1].renk == "FF0000"
    assert z[1].boyut == 14
    xlsx_io.kaydet(k, str(tmp_path / "z2.xlsx"))
    v = load_workbook(str(tmp_path / "z2.xlsx"), rich_text=True).active["A1"].value
    assert type(v).__name__ == "CellRichText" and v[1].font.b and v[1].text == "0"
    s.ata(1, 1, Hucre("yeni metin"))                                # değer değişince parçalar geçersiz
    assert s.zengin_metin(1, 1) is None
    xlsx_io.kaydet(k, str(tmp_path / "z3.xlsx"))
    assert load_workbook(str(tmp_path / "z3.xlsx"), rich_text=True).active["A1"].value == "yeni metin"


def test_zengin_metin_satir_eklemede_kayar(tmp_path):
    k, _ = xlsx_io.ac(_zengin_dosya(str(tmp_path / "z.xlsx")))
    s = k.sayfalar[0]
    s.satir_ekle(1)
    assert s.zengin_metin(2, 1) is not None and s.zengin_metin(1, 1) is None


def test_zengin_metin_izgarada_kirmizi_kalin_parca(app, tmp_path):
    from tabcel.ui.window import Pencere
    k, _ = xlsx_io.ac(_zengin_dosya(str(tmp_path / "z.xlsx")))
    p = Pencere(k)
    p.resize(900, 500)
    p.show()
    from PySide6.QtWidgets import QApplication
    QApplication.processEvents()
    g = p.izgara()
    r = g.hucre_dikdortgeni(1, 1)
    img = g.viewport().grab().toImage()
    kirmizi = sum(1 for x in range(r.left(), r.right()) for y in range(r.top(), r.bottom())
                  if (lambda c: c.red() > 200 and c.green() < 80 and c.blue() < 80)(img.pixelColor(x, y)))
    assert kirmizi > 5                                               # yalnız "0" parçası kırmızı çizildi
    p.degisti_mi = lambda: False
    p.close()


# ------------------------------------------------------------------ T12e üst/alt bilgi ve resmi, dizili açıklamalar
def _ust_bilgili_dosya(yol, resimli=True, yanitli=False):
    """Excel'in yazdığı biçim: `&C&G` üst bilgi + legacyDrawingHF (VML + logo PNG); isteğe bağlı dizili açıklama."""
    import io
    import zipfile
    from PIL import Image
    wb = Workbook()
    ws = wb.active
    ws["A1"] = "rapor"
    ws.oddFooter.right.text = "Sayfa &P"
    wb.save(yol)
    png = io.BytesIO()
    Image.new("RGB", (30, 10), (200, 0, 0)).save(png, "PNG")
    vml = (b'<xml xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office">'
           b'<v:shape id="CH" o:spid="_x0000_s1025" type="#_x0000_t75" style="width:30pt;height:10pt">'
           b'<v:imagedata o:relid="rId1" o:title="logo"/></v:shape></xml>')
    gecici = yol + ".z"
    with zipfile.ZipFile(yol) as z, zipfile.ZipFile(gecici, "w") as o:
        for ad in z.namelist():
            v = z.read(ad)
            if ad == "xl/worksheets/sheet1.xml":
                v = v.replace(b"<oddFooter>", b"<oddHeader>&amp;C&amp;G</oddHeader><oddFooter>")
                if resimli:
                    v = v.replace(b"</worksheet>", b'<legacyDrawingHF xmlns:r="http://schemas.openxmlformats.org/'
                                  b'officeDocument/2006/relationships" r:id="rIdHF"/></worksheet>')
            if ad == "[Content_Types].xml" and resimli:
                v = v.replace(b"<Override", b'<Default Extension="vml" ContentType="application/vnd.'
                              b'openxmlformats-officedocument.vmlDrawing"/><Default Extension="png" '
                              b'ContentType="image/png"/><Override', 1)
            o.writestr(ad, v)
        if resimli:
            o.writestr("xl/worksheets/_rels/sheet1.xml.rels",
                       '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       '<Relationship Id="rIdHF" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                       'relationships/vmlDrawing" Target="../drawings/vmlDrawing9.vml"/></Relationships>')
            o.writestr("xl/drawings/vmlDrawing9.vml", vml)
            o.writestr("xl/drawings/_rels/vmlDrawing9.vml.rels",
                       '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                       'relationships/image" Target="../media/logo9.png"/></Relationships>')
            o.writestr("xl/media/logo9.png", png.getvalue())
        if yanitli:
            o.writestr("xl/threadedComments/threadedComment1.xml",
                       '<ThreadedComments><threadedComment ref="A1" id="{1}"><text>soru</text></threadedComment>'
                       '<threadedComment ref="A1" id="{2}" parentId="{1}"><text>yanıt</text></threadedComment>'
                       '</ThreadedComments>')
    os.replace(gecici, yol)
    return yol


def test_ust_alt_bilgi_ve_logosu_korunur(tmp_path):
    import zipfile
    k, rapor = xlsx_io.ac(_ust_bilgili_dosya(str(tmp_path / "u.xlsx")))
    assert not any("üst/alt" in u for u in rapor.uyarilar) and k.sayfalar[0].ham_ust_alt
    yol2 = str(tmp_path / "u2.xlsx")
    xlsx_io.kaydet(k, yol2)
    ws = load_workbook(yol2).active
    assert ws.oddHeader.center.text == "&G" and "&P" in ws.oddFooter.right.text
    with zipfile.ZipFile(yol2) as z:
        assert z.testzip() is None
        sx = z.read("xl/worksheets/sheet1.xml")
        assert sx.index(b"<headerFooter") < sx.index(b"<legacyDrawingHF")
        vml = [a for a in z.namelist() if a.startswith("xl/drawings/tabcelUstAlt") and a.endswith(".vml")]
        assert vml and b'o:relid="rId1"' in z.read(vml[0])
        assert any(a.startswith("xl/media/tabcelUstAlt") for a in z.namelist())
    k3, _ = xlsx_io.ac(yol2)                                           # ikinci gidiş-dönüş de korur
    assert k3.sayfalar[0].ham_ust_alt and k3.sayfalar[0].ham_ust_alt["medya"]


def test_dizili_aciklama_uyarisi_yalniz_yanit_varsa(tmp_path):
    _, r = xlsx_io.ac(_ust_bilgili_dosya(str(tmp_path / "a.xlsx"), resimli=False))
    assert not any("dizili" in u for u in r.uyarilar)
    _, r = xlsx_io.ac(_ust_bilgili_dosya(str(tmp_path / "b.xlsx"), resimli=False, yanitli=True))
    assert any("yanıt" in u for u in r.uyarilar)


def test_kvkk_temizleyici_sekil_metnini_ve_ust_bilgiyi_temizler(tmp_path):
    """Şekil metnindeki kişisel veri taranır ve temiz kopyada maskelenir; ham üst/alt bilgi temiz kopyaya taşınmaz."""
    from tabcel.io import temiz_dosya
    from tabcel.model import temizle
    from tabcel.model.grafik import Konum
    from tabcel.model.sekil import MetinParcasi, Paragraf, Sekil
    eposta = "ornek.kisi@ornek-alan.com"                       # sentetik (kural 19)
    yol = _ust_bilgili_dosya(str(tmp_path / "k.xlsx"))
    k, _ = xlsx_io.ac(yol)
    k.sayfalar[0].nesne_ekle(Sekil(konum=Konum(3, 2), paragraflar=(Paragraf((MetinParcasi(
        f"İletişim: {eposta}", kalin=True),)),)))
    kayitlar = temizle.Tarayici(k).tara()
    assert [x for x in kayitlar if x.yer.ayrinti == "Şekil metni"]   # şekil metnindeki e-posta bulundu
    tk = temizle.temiz_kopya(k, kayitlar, temizle.Plan(), motor_kur=False)
    sk = next(n for n in tk.kitap.sayfalar[0].nesneler if isinstance(n, Sekil))
    assert eposta not in sk.metin and sk.paragraflar[0].parcalar[0].kalin
    assert all(s.ham_ust_alt is None for s in tk.kitap.sayfalar)
    hedef = str(tmp_path / "k_temiz.xlsx")
    temiz_dosya.temiz_yaz(tk, hedef, yol)
    assert load_workbook(hedef).active.oddHeader.center.text in (None, "")


# ------------------------------------------------------------------ T12f otomatik yüzde girişi (kullanıcı ekran görüntüsü)
def test_otomatik_yuzde_kurali():
    from tabcel.model.girdi import otomatik_yuzde, yuzde_bicimi_mi
    assert otomatik_yuzde(2.0) == 0.02 and otomatik_yuzde(10.0) == 0.1 and otomatik_yuzde(-5.0) == -0.05
    assert otomatik_yuzde(0.1) == 0.1 and otomatik_yuzde(0.0) == 0.0          # 1'den küçük olduğu gibi (→ %10)
    assert otomatik_yuzde(12.5) == 0.125 and otomatik_yuzde(1.0) == 0.01
    assert yuzde_bicimi_mi("0%") and yuzde_bicimi_mi("0.00%") and not yuzde_bicimi_mi("General")
    assert not yuzde_bicimi_mi("0.00E+00") and not yuzde_bicimi_mi("0%;-0%")


def test_yuzde_bicimli_hucreye_sayi_girisi(app):
    """GABİM 'Emsal Uyumlaştırma' F5: %'li hücreye 2 yazınca Excel %2 (0,02) saklar; Tabcel %200 saklıyordu."""
    from tabcel.ui.window import Pencere
    k = CalismaKitabi()
    s = k.sayfalar[0]
    kim = s.havuz.kimlik(Stil(sayi_bicimi="0%"))
    s.bicim_yaz({(1, 1): kim, (2, 1): kim, (3, 1): kim, (4, 1): kim}, {}, {})
    p = Pencere(k)
    p.show()
    g = p.izgara()
    for r, metin in ((1, "2"), (2, "0,1"), (3, "5%"), (4, "=1+1")):
        g.hucre_gir(r, 1, metin)
    g.hucre_gir(1, 2, "2")                                            # Genel hücre: değişmez
    assert s.deger(1, 1) == 0.02 and s.deger(2, 1) == 0.1 and s.deger(3, 1) == 0.05
    assert s.hucre(4, 1).formul is not None and s.deger(1, 2) == 2
    from tabcel.io.csv_io import hucre_metni
    assert hucre_metni(s, 1, 1) == "%2" or hucre_metni(s, 1, 1) == "2%"
    p.degisti_mi = lambda: False
    p.close()


# ------------------------------------------------------------------ T12g canlı kamera resmi
def _png_bayt():
    import io as _io
    from PIL import Image
    b = _io.BytesIO()
    Image.new("RGB", (60, 30), (0, 0, 255)).save(b, "PNG")
    return b.getvalue()


def test_kamera_kaynagi_coz():
    from tabcel.model.adres import Aralik
    from tabcel.ui.kamera import kaynak_coz
    k = CalismaKitabi()
    s1 = k.sayfalar[0]
    s2 = k.sayfa_ekle("Diğer Sayfa")
    assert kaynak_coz(k, s1, "$B$3:$O$9") == (s1, Aralik(3, 2, 9, 15))
    assert kaynak_coz(k, s1, "'Diğer Sayfa'!$A$1:$B$2") == (s2, Aralik(1, 1, 2, 2))
    assert kaynak_coz(k, s1, "Yok!A1:B2") is None and kaynak_coz(k, s1, "bozuk::") is None


def test_kamera_canli_cizilir_ve_kayitta_bag_korunur(app, tmp_path):
    import zipfile
    from PySide6.QtGui import QColor
    from tabcel.model.grafik import Konum, Resim
    from tabcel.model.stil import Stil
    from tabcel.ui.kamera import kamera_goruntusu
    from tabcel.ui.window import Pencere
    k = CalismaKitabi()
    s = k.sayfalar[0]
    s.ata(1, 1, Hucre("x"))
    kim = s.havuz.kimlik(Stil(dolgu="#FF0000"))
    s.bicim_yaz({(1, 1): kim}, {}, {})
    s.nesne_ekle(Resim(veri=_png_bayt(), konum=Konum(5, 1), boyut=(128, 40), kaynak="$A$1:$B$2"))
    p = Pencere(k)
    p.show()
    g = p.izgara()
    img = kamera_goruntusu(k, s, "$A$1:$B$2", g.yazdirma_yuksekligi, g.font(), olcek=1.0)
    assert img is not None and img.width() == s.genislik(1) + s.genislik(2)
    assert img.pixelColor(5, 5) == QColor("#FF0000")                  # A1 dolgusu kamera görüntüsünde
    s.bicim_yaz({(1, 1): s.havuz.kimlik(Stil(dolgu="#00FF00"))}, {}, {})
    img2 = kamera_goruntusu(k, s, "$A$1:$B$2", g.yazdirma_yuksekligi, g.font(), olcek=1.0)
    assert img2.pixelColor(5, 5) == QColor("#00FF00")                 # canlı: kaynak değişince görüntü değişir
    p.degisti_mi = lambda: False
    p.close()
    yol = str(tmp_path / "k.xlsx")
    xlsx_io.kaydet(k, yol)
    with zipfile.ZipFile(yol) as z:
        cizim = next(z.read(a) for a in z.namelist() if a.startswith("xl/drawings/drawing"))
        assert b'Requires="a14"' in cizim and b'cellRange="$A$1:$B$2"' in cizim
    k2, _ = xlsx_io.ac(yol)
    assert [n.kaynak for n in k2.sayfalar[0].nesneler] == ["$A$1:$B$2"]

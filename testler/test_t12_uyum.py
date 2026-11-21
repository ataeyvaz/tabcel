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

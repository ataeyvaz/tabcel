"""T11 / S5: şekillerin .xlsx'e yazılması (openpyxl sonrası paket son işlemi), z sırası, çizimsiz sayfa, notlu sayfa,
parolalı kayıt; sütun genişliği Excel dönüşümü ve sayfa varsayılan genişliği; açılış uyarıları.
Gerçek Excel doğrulaması (COM) elle yapıldı: `surec.md` T11 S5 (GABİM dosyası, konumlar ±0,5 pt)."""
import io
import os
import zipfile

import pytest
from openpyxl import Workbook, load_workbook
from PIL import Image

from tabcel.io import xlsx_io
from tabcel.model import olcu
from tabcel.model.grafik import Grafik, Konum, Referans, Resim, Seri
from tabcel.model.adres import Aralik
from tabcel.model.notlar import Not
from tabcel.model.sayfa import CalismaKitabi, Hucre
from tabcel.model.sekil import MetinParcasi, Paragraf, Sekil
from testler.test_xlsx_sekil import kroki_dosyasi


def _png(renk=(0, 128, 0)):
    b = io.BytesIO()
    Image.new("RGB", (40, 20), renk).save(b, "PNG")
    return b.getvalue()


def _sekil(metin="E:1", konum=Konum(21, 7, 45, 3), **ek):
    v = dict(tur="wedgeRectCallout", ayarlar=(("adj1", -88473), ("adj2", -205965)), boyut=(43, 29),
             dolgu="FFFFFF", dolgu_opaklik=0.5, cizgi="FF0000", cizgi_kalinlik=1.75, ad="Belirtme 1",
             paragraflar=(Paragraf((MetinParcasi(metin, kalin=True, renk="FF0000", boyut=11),)),), konum=konum)
    v.update(ek)
    return Sekil(**v)


def _ozet(n):
    """Karşılaştırma için kimliksiz özet."""
    if isinstance(n, Sekil):                          # parça rengi/boyutu yoksa şeklin varsayılanı (kayıt açık yazar)
        parcalar = tuple((p.hizalama, tuple((pr.metin, pr.kalin, pr.italik, pr.alti_cizili, pr.renk or n.yazi_rengi,
                                             float(pr.boyut or 11)) for pr in p.parcalar)) for p in n.paragraflar)
        return ("Sekil", n.tur, n.ayarlar, n.metin, n.dolgu, n.dolgu_opaklik, n.cizgi, n.cizgi_kalinlik, n.konum,
                n.boyut, n.dikey, parcalar)
    return (type(n).__name__, n.konum, n.boyut)


def _gidis_donus(k, tmp_path, ad="k.xlsx", **kw):
    yol = str(tmp_path / ad)
    rapor = xlsx_io.kaydet(k, yol, **kw)
    return xlsx_io.ac(yol, **kw) + (rapor, yol)


def test_gidis_donus_ve_z_sirasi(tmp_path):
    """Resim, şekil, grafik, resim, şekil karışık sırası korunur (openpyxl önce grafik sonra resim yazar)."""
    k = CalismaKitabi()
    s = k.sayfalar[0]
    for r in range(1, 6):
        s.ata(r, 1, Hucre(f"K{r}"))
        s.ata(r, 2, Hucre(float(r)))
    s.nesne_ekle(Resim(veri=_png(), konum=Konum(8, 1, 8, 17), boyut=(300, 120)))
    s.nesne_ekle(_sekil())
    s.nesne_ekle(Grafik(seriler=(Seri(deger=Referans(s.kimlik, Aralik(1, 2, 5, 2))),), konum=Konum(3, 5),
                        boyut=(200, 120)))
    s.nesne_ekle(Resim(veri=_png((255, 0, 0)), konum=Konum(2, 2), boyut=(60, 40)))   # ≥ EN_KUCUK_BOYUT (40×30)
    s.nesne_ekle(Sekil(tur="ellipse", dolgu=None, cizgi="0000FF", dikey="orta", konum=Konum(30, 3),
                       paragraflar=(Paragraf((MetinParcasi("bir"), MetinParcasi("\n"), MetinParcasi("iki & <üç>")),
                                             "orta"), Paragraf((), "sag"))))
    k2, rapor, kayit_rapor, _ = _gidis_donus(k, tmp_path)
    s2 = k2.sayfalar[0]
    assert [_ozet(n) for n in s2.nesneler] == [_ozet(n) for n in s.nesneler]
    assert not any("çıkarılır" in u for u in rapor.uyarilar)
    el = s2.nesneler[4]
    assert el.metin == "bir\niki & <üç>\n" and el.dolgu is None and el.paragraflar[0].hizalama == "orta"


def test_cizimsiz_ve_notlu_sayfa(tmp_path):
    """Resmi/grafiği olmayan sayfaya çizim parçası kurulur; notlu sayfada `<drawing>`, `<legacyDrawing>`'den önce."""
    k = CalismaKitabi()
    s1 = k.sayfalar[0]
    s1.nesne_ekle(_sekil("yalnız şekil"))
    s2 = k.sayfa_ekle("Notlu")
    s2.ata(1, 1, Hucre("x"))
    s2.notlar[(1, 1)] = Not("açıklama", "Ata")
    s2.nesne_ekle(_sekil("notlu", konum=Konum(4, 2)))
    k.sayfa_ekle("Boş")
    k2, rapor, _, yol = _gidis_donus(k, tmp_path)
    assert [n.metin for n in k2.sayfalar[0].nesneler] == ["yalnız şekil"]
    assert [n.metin for n in k2.sayfalar[1].nesneler] == ["notlu"]
    assert (1, 1) in k2.sayfalar[1].notlar and not k2.sayfalar[2].nesneler
    with zipfile.ZipFile(yol) as z:
        sayfa2 = z.read("xl/worksheets/sheet2.xml")
        assert sayfa2.index(b"<drawing") < sayfa2.index(b"legacyDrawing")
        ct = z.read("[Content_Types].xml")
        assert ct.count(b"drawing+xml") == 2 and z.testzip() is None
    wb = load_workbook(yol)                                          # openpyxl de (Excel'in kuralına yakın) okur
    assert wb.sheetnames == ["Sayfa1", "Notlu", "Boş"]


def test_parolali_kayit_sekli_korur(tmp_path):
    k = CalismaKitabi()
    k.sayfalar[0].nesne_ekle(_sekil())
    k2, _, _, _ = _gidis_donus(k, tmp_path, parola="gizli-1")
    assert [n.metin for n in k2.sayfalar[0].nesneler] == ["E:1"]


def test_excel_dosyasi_gidis_donus(tmp_path):
    """Excel biçimli dosya (style başvurulu şekil, alternatif içerik resmi) → Tabcel kaydı → aynı nesneler."""
    k, _ = xlsx_io.ac(kroki_dosyasi(tmp_path / "e.xlsx", grup=False, stil_sekli=True))
    k2, rapor, _, _ = _gidis_donus(k, tmp_path, "t.xlsx")
    assert [_ozet(n) for n in k2.sayfalar[0].nesneler] == [_ozet(n) for n in k.sayfalar[0].nesneler]
    assert rapor.uyarilar == [] or all("çıkarılır" not in u for u in rapor.uyarilar)


def test_acilis_uyarilari(tmp_path):
    """Okunan şekil uyarı vermez; grup şekli ve gölge/döndürme 'kaydederseniz çıkarılır' uyarısı verir."""
    _, r = xlsx_io.ac(kroki_dosyasi(tmp_path / "a.xlsx", grup=False))
    assert not any("çıkarılır" in u and ("şekil" in u or "SmartArt" in u) for u in r.uyarilar)
    _, r = xlsx_io.ac(kroki_dosyasi(tmp_path / "b.xlsx", grup=True))
    assert any("SmartArt" in u for u in r.uyarilar)
    yol = kroki_dosyasi(tmp_path / "c.xlsx", grup=False)
    gecici = yol + ".z"
    with zipfile.ZipFile(yol) as z, zipfile.ZipFile(gecici, "w") as o:
        for ad in z.namelist():
            veri = z.read(ad)
            if ad == "xl/drawings/drawing1.xml":
                veri = veri.replace(b'<a:xfrm><a:off x="0" y="0"/>', b'<a:xfrm rot="5400000"><a:off x="0" y="0"/>')
            o.writestr(ad, veri)
    os.replace(gecici, yol)
    _, r = xlsx_io.ac(yol)
    assert any("döndürme" in u for u in r.uyarilar)


# ------------------------------------------------------------------ sütun genişliği (Excel dönüşümü)
def test_dosya_genisligi_excel_formulu():
    assert olcu.dosya_genisligi_px(9.140625) == 64                    # Excel'in 64 px'lik varsayılan sütunu
    assert olcu.dosya_genisligi_px(8.85546875) == 62                  # GABİM defaultColWidth (Excel'de 62 px ölçüldü)
    assert olcu.dosya_genisligi_px(20) == 140
    for px in range(3, 1790):
        assert olcu.dosya_genisligi_px(olcu.px_dosya_genisligi(px)) == px
    assert olcu.karakter_px(8.43) == 64                               # arayüz (dolgu hariç) dönüşümü değişmedi


def test_varsayilan_sutun_genisligi_gidis_donus(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.sheet_format.defaultColWidth = 8.85546875
    ws.column_dimensions["C"].width = 9.140625
    ws["A1"] = 1
    yol = str(tmp_path / "g.xlsx")
    wb.save(yol)
    k, _ = xlsx_io.ac(yol)
    s = k.sayfalar[0]
    assert s.genislik(1) == 62 and s.genislik(3) == 64 and s.varsayilan_genislik == 62
    k2, _, _, _ = _gidis_donus(k, tmp_path, "g2.xlsx")
    assert k2.sayfalar[0].genislik(1) == 62 and k2.sayfalar[0].genislik(3) == 64
    wb2 = load_workbook(str(tmp_path / "g2.xlsx"))
    assert wb2.active.sheet_format.defaultColWidth == pytest.approx(8.85546875)
    assert wb2.active.column_dimensions["C"].width == pytest.approx(9.140625)


# ------------------------------------------------------------------ satır yüksekliği (customHeight'siz ht)
def test_excelin_hesapladigi_satir_yuksekligi(tmp_path):
    """`ht` var, `customHeight` yok: elle sayılmaz (Opus Faz 4 #15) ama gösterilir; satır eklemede kayar,
    otomatik sığdır kaldırır; kayıtta yazılır (Excel işaretsiz `ht`'yi openpyxl dosyasında yeniden sığdırıyor)."""
    import re
    wb = Workbook()
    ws = wb.active
    ws["A1"], ws["A4"] = "x", "dikey başlık"
    ws.row_dimensions[4].height = 120
    yol = str(tmp_path / "h.xlsx")
    wb.save(yol)
    gecici = yol + ".z"
    with zipfile.ZipFile(yol) as z, zipfile.ZipFile(gecici, "w") as o:
        for ad in z.namelist():
            v = z.read(ad)
            o.writestr(ad, re.sub(rb' customHeight="1"', b"", v) if ad == "xl/worksheets/sheet1.xml" else v)
    os.replace(gecici, yol)
    k, _ = xlsx_io.ac(yol)
    s = k.sayfalar[0]
    assert 4 not in s.satir_yukseklik and s.dosya_yukseklik[4] == 160 and s.yukseklik(4) == 160
    s.satir_ekle(2)
    assert s.dosya_yukseklik == {5: 160} and s.yukseklik(5) == 160
    durum = s.boyut_durumu()
    s.dosya_yukseklik.clear()
    s.boyut_durumu_yukle(durum)
    assert s.yukseklik(5) == 160                                    # geri alma anlık görüntüsüne girer
    k2, _, _, yol2 = _gidis_donus(k, tmp_path, "h2.xlsx")
    assert k2.sayfalar[0].yukseklik(5) == 160
    assert load_workbook(yol2).active.row_dimensions[5].height == 120

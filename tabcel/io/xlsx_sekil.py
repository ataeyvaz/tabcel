"""`.xlsx` şekil ve kamera resmi okuma (T11 / S2; `t11_sekil_tasarim.md` §2). Qt yok.

openpyxl çizim parçasındaki `xdr:sp` (şekil) öğelerini ve `mc:AlternateContent` içindeki resimleri (Excel'in kamera
aracı / bağlantılı resim) okumaz. Burada çizim parçaları zip'ten ElementTree ile **belge sırasıyla** okunur:
- `xdr:sp` → `Sekil` (çapa, hazır geometri + ayarlar, dolgu/çizgi — `spPr` yoksa `xdr:style` başvurusu —, metin),
- `mc:AlternateContent` içindeki `xdr:pic` → `Resim` (EMF/WMF ise Pillow ile PNG'ye çevrilir; canlı bağ korunmaz),
- her öğenin çapa anahtarı: sayfadaki nesneler (openpyxl'in okudukları dahil) bu sıraya göre dizilir (z sırası).
"""
import io
import posixpath
import re
import zipfile
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from xml.etree import ElementTree as ET

from ..model.grafik import EN_KUCUK_BOYUT, Konum, Resim
from ..model.sekil import MetinParcasi, Paragraf, Sekil

EMU = 9525                                     # piksel (96 dpi) başına EMU
PT_EMU = 12700

NS = {
    "xdr": "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}
_X = "{%s}" % NS["xdr"]
_A = "{%s}" % NS["a"]
_MC = "{%s}" % NS["mc"]
_R_EMBED = "{%s}embed" % NS["r"]
_R_ID = "{%s}id" % NS["r"]

# schemeClr adı → tema dizini (`xlsx_io._TEMA_SIRA`: lt1, dk1, lt2, dk2, accent1…6, hlink, folHlink)
_SEMA = {"bg1": 0, "lt1": 0, "tx1": 1, "dk1": 1, "bg2": 2, "lt2": 2, "tx2": 3, "dk2": 3,
         "accent1": 4, "accent2": 5, "accent3": 6, "accent4": 7, "accent5": 8, "accent6": 9,
         "hlink": 10, "folHlink": 11}
_HIZA = {"l": "sol", "ctr": "orta", "r": "sag", "just": "sol", "dist": "orta"}
_DIKEY = {"t": "ust", "ctr": "orta", "b": "alt"}
_CAPALAR = ("twoCellAnchor", "oneCellAnchor", "absoluteAnchor")
_TEMA_CIZGI_EMU = (6350, 12700, 19050)        # Office teması lnStyleLst (idx 1..3)


@dataclass
class CizimOgesi:
    tur: str                                   # "sekil" | "resim" | "diger" (grafik, openpyxl'in okuduğu resim, grup…)
    anahtar: Optional[tuple]                   # çapa anahtarı (satir, sutun, dx, dy) — sıralama eşlemesi için
    nesne: object = None                       # Sekil | Resim (yalnız bu modülün okudukları)
    alternatif: bool = False                   # mc:AlternateContent içinde (openpyxl görmez)
    desteklenmeyen: bool = False               # grup/bağlayıcı/SmartArt/okunamayan şekil


@dataclass
class SayfaCizimi:
    ogeler: List[CizimOgesi] = field(default_factory=list)

    @property
    def sekil_sayisi(self) -> int:
        return sum(1 for o in self.ogeler if o.tur == "sekil" and o.nesne is not None)

    @property
    def desteklenmeyen(self) -> int:
        return sum(1 for o in self.ogeler if o.desteklenmeyen)


# ------------------------------------------------------------------ renk
def _hex_rgb(h: str) -> Tuple[int, int, int]:
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _rgb_hex(r, g, b) -> str:
    return "%02X%02X%02X" % tuple(max(0, min(255, round(v))) for v in (r, g, b))


def _rgb_hsl(r, g, b):
    import colorsys
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return h, s, l


def _hsl_rgb(h, s, l):
    import colorsys
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return r * 255, g * 255, b * 255


def _renk_degistir(renk: str, el) -> Tuple[str, float]:
    """lumMod/lumOff/shade/tint/alpha uygulanmış (RRGGBB, opaklık)."""
    opak = 1.0
    r, g, b = _hex_rgb(renk)
    for m in el:
        ad = m.tag.replace(_A, "")
        try:
            v = int(m.get("val", "0")) / 100000
        except ValueError:
            continue
        if ad == "alpha":
            opak = max(0.0, min(1.0, v))
        elif ad in ("lumMod", "lumOff"):
            h, s, l = _rgb_hsl(r, g, b)
            l = l * v if ad == "lumMod" else l + v
            r, g, b = _hsl_rgb(h, s, max(0.0, min(1.0, l)))
        elif ad == "shade":
            r, g, b = r * v, g * v, b * v
        elif ad == "tint":
            r, g, b = (255 - (255 - r) * v, 255 - (255 - g) * v, 255 - (255 - b) * v)
    return _rgb_hex(r, g, b), opak


def renk_oku(el, tema: List[str], yer_tutucu: Optional[str] = None) -> Optional[Tuple[str, float]]:
    """`a:solidFill`/`a:lnRef`… içindeki ilk renk öğesi → (RRGGBB, opaklık); `phClr` stil başvurusunun rengidir."""
    if el is None:
        return None
    for c in el:
        ad = c.tag.replace(_A, "")
        temel = None
        if ad == "srgbClr":
            temel = (c.get("val") or "000000").upper()
        elif ad == "sysClr":
            temel = (c.get("lastClr") or ("FFFFFF" if c.get("val") == "window" else "000000")).upper()
        elif ad == "schemeClr":
            val = c.get("val", "")
            if val == "phClr":
                temel = yer_tutucu or "000000"
            elif val in _SEMA:
                temel = tema[_SEMA[val]]
        elif ad == "prstClr":
            temel = {"black": "000000", "white": "FFFFFF", "red": "FF0000", "green": "008000",
                     "blue": "0000FF", "yellow": "FFFF00"}.get(c.get("val", ""), "000000")
        if temel is not None and re.fullmatch(r"[0-9A-F]{6}", temel):
            return _renk_degistir(temel, c)
    return None


# ------------------------------------------------------------------ çapa
def _sayi(el, ad: str) -> int:
    x = el.find(_X + ad)
    try:
        return int(x.text) if x is not None and x.text else 0
    except ValueError:
        return 0


def _isaret(el) -> Tuple[int, int, int, int]:
    """xdr:from/to → (sutun, sutun kayması EMU, satir, satir kayması EMU), 0 tabanlı."""
    return _sayi(el, "col"), _sayi(el, "colOff"), _sayi(el, "row"), _sayi(el, "rowOff")


def capa_anahtari(capa) -> Optional[tuple]:
    """(satir, sutun, dx, dy) — `xlsx_grafik._ankraj_oku`nun `Konum`uyla aynı yuvarlama (eşleme anahtarı)."""
    ad = capa.tag.replace(_X, "")
    if ad in ("twoCellAnchor", "oneCellAnchor"):
        f = capa.find(_X + "from")
        if f is None:
            return None
        c, co, r, ro = _isaret(f)
        return r + 1, c + 1, max(0, round(co / EMU)), max(0, round(ro / EMU))
    if ad == "absoluteAnchor":
        p = capa.find(_X + "pos")
        if p is None:
            return None
        return ("mutlak", int(p.get("x", 0)), int(p.get("y", 0)))
    return None


def capa_oku(s, capa, varsayilan=(120, 60), en_kucuk=(1, 1)) -> Optional[Tuple[Konum, Tuple[int, int]]]:
    """Çapa öğesi → (`Konum`, boyut px). `s`: satır/sütun ölçüleri için `Sayfa`. Şekiller küçük olabilir (ok, işaret):
    alt sınır 1 px; resimler için `EN_KUCUK_BOYUT` (openpyxl yolundaki resimlerle aynı)."""
    ad = capa.tag.replace(_X, "")
    try:
        if ad in ("twoCellAnchor", "oneCellAnchor"):
            c, co, r, ro = _isaret(capa.find(_X + "from"))
            konum = Konum(r + 1, c + 1, max(0, round(co / EMU)), max(0, round(ro / EMU)))
            if ad == "oneCellAnchor":
                e = capa.find(_X + "ext")
                boyut = (round(int(e.get("cx", 0)) / EMU), round(int(e.get("cy", 0)) / EMU))
            else:
                c2, co2, r2, ro2 = _isaret(capa.find(_X + "to"))
                w = sum(s.genislik(i) for i in range(c + 1, c2 + 1)) - round(co / EMU) + round(co2 / EMU)
                h = sum(s.yukseklik(i) for i in range(r + 1, r2 + 1)) - round(ro / EMU) + round(ro2 / EMU)
                boyut = (w, h)
        elif ad == "absoluteAnchor":
            p, e = capa.find(_X + "pos"), capa.find(_X + "ext")
            x, y = round(int(p.get("x", 0)) / EMU), round(int(p.get("y", 0)) / EMU)
            sutun, kx = 1, x
            while kx >= max(1, s.genislik(sutun)) and sutun < 16384:
                kx -= max(1, s.genislik(sutun))
                sutun += 1
            satir, ky = 1, y
            while ky >= max(1, s.yukseklik(satir)) and satir < 1048576:
                ky -= max(1, s.yukseklik(satir))
                satir += 1
            konum = Konum(satir, sutun, kx, ky)
            boyut = (round(int(e.get("cx", 0)) / EMU), round(int(e.get("cy", 0)) / EMU))
        else:
            return None
    except (AttributeError, ValueError, TypeError):
        return None
    g, y = boyut if boyut[0] > 0 and boyut[1] > 0 else varsayilan
    return konum, (max(en_kucuk[0], g), max(en_kucuk[1], y))


# ------------------------------------------------------------------ şekil
def _metin_oku(tx, varsayilan_renk: Optional[str], tema) -> Tuple[Tuple[Paragraf, ...], str]:
    paragraflar = []
    dikey = "ust"
    if tx is None:
        return (), dikey
    bp = tx.find(_A + "bodyPr")
    if bp is not None:
        dikey = _DIKEY.get(bp.get("anchor", "t"), "ust")
    for p in tx.findall(_A + "p"):
        ppr = p.find(_A + "pPr")
        hiza = _HIZA.get(ppr.get("algn", "l") if ppr is not None else "l", "sol")
        parcalar = []
        for r in p:
            ad = r.tag.replace(_A, "")
            if ad not in ("r", "fld"):
                if ad == "br":
                    parcalar.append(MetinParcasi("\n"))
                continue
            t = r.find(_A + "t")
            metin = t.text if t is not None and t.text else ""
            rpr = r.find(_A + "rPr")
            kalin = italik = alti = False
            renk, boyut = None, None
            if rpr is not None:
                kalin = rpr.get("b") in ("1", "true")
                italik = rpr.get("i") in ("1", "true")
                alti = rpr.get("u", "none") not in ("none", "")
                if rpr.get("sz"):
                    try:
                        boyut = int(rpr.get("sz")) / 100
                    except ValueError:
                        pass
                rk = renk_oku(rpr.find(_A + "solidFill"), tema)
                renk = rk[0] if rk else None
            parcalar.append(MetinParcasi(metin, kalin, italik, alti, renk or varsayilan_renk, boyut))
        paragraflar.append(Paragraf(tuple(parcalar), hiza))
    if len(paragraflar) == 1 and not paragraflar[0].metin:        # tek boş paragraf = metinsiz şekil
        paragraflar = []
    return tuple(paragraflar), dikey


def sekil_oku(sp, capa, s, tema: List[str]) -> Optional[Sekil]:
    """`xdr:sp` → `Sekil`; hazır geometrisi olmayan (serbest çizim, `custGeom`) şekil → None."""
    sppr = sp.find(_X + "spPr")
    if sppr is None:
        return None
    geo = sppr.find(_A + "prstGeom")
    if geo is None:
        return None
    tur = geo.get("prst", "rect")
    ayarlar = []
    av = geo.find(_A + "avLst")
    if av is not None:
        for gd in av.findall(_A + "gd"):
            m = re.fullmatch(r"\s*val\s+(-?\d+)\s*", gd.get("fmla", ""))
            if m and gd.get("name"):
                ayarlar.append((gd.get("name"), int(m.group(1))))
    stil = sp.find(_X + "style")

    def stil_rengi(ad):
        ref = stil.find(_A + ad) if stil is not None else None
        if ref is None or ref.get("idx", "0") == "0":
            return None, ref
        return renk_oku(ref, tema), ref

    # dolgu
    dolgu, opak = None, 1.0
    if sppr.find(_A + "noFill") is not None:
        dolgu = None
    elif sppr.find(_A + "solidFill") is not None:
        rk = renk_oku(sppr.find(_A + "solidFill"), tema)
        dolgu, opak = rk if rk else ("FFFFFF", 1.0)
    elif sppr.find(_A + "gradFill") is not None:                  # gradyan: ilk durak (yaklaşık)
        gs = sppr.find(f"{_A}gradFill/{_A}gsLst/{_A}gs")
        rk = renk_oku(gs, tema) if gs is not None else None
        dolgu, opak = rk if rk else ("FFFFFF", 1.0)
    else:
        rk, _ = stil_rengi("fillRef")
        if rk:
            dolgu, opak = rk
    # çizgi
    cizgi, kalinlik = None, 0.75
    ln = sppr.find(_A + "ln")
    lnref_renk, lnref = stil_rengi("lnRef")
    if lnref is not None and lnref.get("idx", "0") != "0":
        i = int(lnref.get("idx")) - 1
        kalinlik = _TEMA_CIZGI_EMU[max(0, min(i, 2))] / PT_EMU
    if ln is not None and ln.get("w"):
        try:
            kalinlik = int(ln.get("w")) / PT_EMU
        except ValueError:
            pass
    if ln is not None and ln.find(_A + "noFill") is not None:
        cizgi = None
    elif ln is not None and ln.find(_A + "solidFill") is not None:
        rk = renk_oku(ln.find(_A + "solidFill"), tema)
        cizgi = rk[0] if rk else "000000"
    elif lnref_renk:
        cizgi = lnref_renk[0]
    # yazı
    fr = stil.find(_A + "fontRef") if stil is not None else None    # idx = "minor"/"major" (sayı değil)
    font_renk = renk_oku(fr, tema) if fr is not None else None
    yazi_rengi = font_renk[0] if font_renk else "000000"
    paragraflar, dikey = _metin_oku(sp.find(_X + "txBody"), None, tema)
    yer = capa_oku(s, capa)
    if yer is None:
        return None
    nv = sp.find(f"{_X}nvSpPr/{_X}cNvPr")
    return Sekil(tur=tur, ayarlar=tuple(ayarlar), paragraflar=paragraflar, dikey=dikey, dolgu=dolgu,
                 dolgu_opaklik=opak, cizgi=cizgi, cizgi_kalinlik=round(kalinlik, 2), yazi_rengi=yazi_rengi,
                 ad=nv.get("name", "") if nv is not None else "", konum=yer[0], boyut=yer[1])


# ------------------------------------------------------------------ resim (kamera / alternatif içerik)
def resim_baytlari(veri: bytes) -> Optional[bytes]:
    """Qt'nin çizebileceği baytlar: PNG/JPEG/GIF/BMP aynen; EMF/WMF Pillow (Windows) ile PNG'ye çevrilir."""
    from PIL import Image
    try:
        with Image.open(io.BytesIO(veri)) as im:
            bicim = im.format
            if bicim in ("PNG", "JPEG", "GIF", "BMP"):
                return veri
            if bicim == "WMF":                                     # EMF de "WMF" olarak tanınır
                im.load(dpi=144)                                   # keskin görünsün (ekranda küçültülür)
                cikti = io.BytesIO()
                im.convert("RGB").save(cikti, "PNG")
                return cikti.getvalue()
    except Exception:                                              # Windows dışı (EMF çizilemez), bozuk dosya
        return None
    return None


def _resim_oku(pic, capa, s, medya: Dict[str, bytes]) -> Optional[Resim]:
    blip = pic.find(f"{_X}blipFill/{_A}blip")
    if blip is None or blip.get(_R_EMBED) not in medya:
        return None
    veri = resim_baytlari(medya[blip.get(_R_EMBED)])
    if veri is None:
        return None
    yer = capa_oku(s, capa, en_kucuk=EN_KUCUK_BOYUT)
    if yer is None:
        return None
    nv = pic.find(f"{_X}nvPicPr/{_X}cNvPr")
    kamera = next((e for e in pic.iter() if e.tag.endswith("}cameraTool")), None)   # Excel kamera aracı (canlı aralık)
    kaynak = kamera.get("cellRange") if kamera is not None and kamera.get("cellRange") else None
    return Resim(veri=veri, ad=nv.get("name", "") if nv is not None else "", konum=yer[0], boyut=yer[1],
                 kaynak=kaynak)


# ------------------------------------------------------------------ zip → sayfa çizimleri
def _iliskiler(z: zipfile.ZipFile, parca: str) -> Dict[str, Tuple[str, str]]:
    """`parca`nın ilişkileri: kimlik → (tür sonu, mutlak hedef yolu)."""
    klasor, ad = posixpath.split(parca)
    rels = posixpath.join(klasor, "_rels", ad + ".rels")
    try:
        kok = ET.fromstring(z.read(rels))
    except (KeyError, ET.ParseError):
        return {}
    sonuc = {}
    for r in kok.findall("pr:Relationship", NS):
        hedef = r.get("Target", "")
        if r.get("TargetMode") == "External":
            continue
        tam = hedef.lstrip("/") if hedef.startswith("/") else posixpath.normpath(posixpath.join(klasor, hedef))
        sonuc[r.get("Id")] = (r.get("Type", "").rsplit("/", 1)[-1], tam)
    return sonuc


def sayfa_cizim_yollari(z: zipfile.ZipFile) -> Dict[str, str]:
    """Sayfa adı → çizim parçası yolu (`xl/drawings/drawingN.xml`); çizimi olmayan sayfa listede yok."""
    try:
        wb = ET.fromstring(z.read("xl/workbook.xml"))
    except (KeyError, ET.ParseError):
        return {}
    wb_rels = _iliskiler(z, "xl/workbook.xml")
    sonuc = {}
    for sh in wb.findall("m:sheets/m:sheet", NS):
        hedef = wb_rels.get(sh.get(_R_ID))
        if not hedef:
            continue
        for tur, yol in _iliskiler(z, hedef[1]).values():
            if tur == "drawing":
                sonuc[sh.get("name")] = yol
    return sonuc


def _capa_ogesi(capa, s, tema, medya, alternatif: bool) -> CizimOgesi:
    anahtar = capa_anahtari(capa)
    for cocuk in capa:
        ad = cocuk.tag.replace(_X, "")
        if ad == "sp":
            n = sekil_oku(cocuk, capa, s, tema)
            return CizimOgesi("sekil", anahtar, n, alternatif, desteklenmeyen=n is None)
        if ad == "pic":
            if not alternatif:
                return CizimOgesi("diger", anahtar)                # openpyxl okur
            n = _resim_oku(cocuk, capa, s, medya)
            return CizimOgesi("resim", anahtar, n, True, desteklenmeyen=n is None)
        if ad == "graphicFrame":
            return CizimOgesi("diger", anahtar, alternatif=alternatif,
                              desteklenmeyen=alternatif)            # grafik (openpyxl) / alternatifte SmartArt vb.
        if ad in ("grpSp", "cxnSp", "contentPart"):
            return CizimOgesi("diger", anahtar, alternatif=alternatif, desteklenmeyen=True)
    return CizimOgesi("diger", anahtar)


def cizimleri_oku(kaynak, sayfalar: Dict[str, object], tema: List[str]) -> Dict[str, SayfaCizimi]:
    """`sayfalar`: sayfa adı → `Sayfa` (ölçüler için). Döner: sayfa adı → belge sırasıyla çizim öğeleri.
    Okunamayan paket/parça sessizce atlanır (dosya yine açılır)."""
    sonuc: Dict[str, SayfaCizimi] = {}
    try:
        if hasattr(kaynak, "seek"):
            kaynak.seek(0)
        with zipfile.ZipFile(kaynak) as z:
            for ad, yol in sayfa_cizim_yollari(z).items():
                s = sayfalar.get(ad)
                if s is None:
                    continue
                try:
                    kok = ET.fromstring(z.read(yol))
                except (KeyError, ET.ParseError):
                    continue
                medya = {}
                for kimlik, (tur, hedef) in _iliskiler(z, yol).items():
                    if tur == "image":
                        try:
                            medya[kimlik] = z.read(hedef)
                        except KeyError:
                            pass
                cizim = SayfaCizimi()
                for el in kok:
                    ad_el = el.tag.split("}")[-1]
                    if ad_el in _CAPALAR:
                        cizim.ogeler.append(_capa_ogesi(el, s, tema, medya, False))
                    elif el.tag == _MC + "AlternateContent":
                        secim = el.find(_MC + "Choice")
                        capa = next((c for c in (secim if secim is not None else []) if
                                     c.tag.split("}")[-1] in _CAPALAR), None)
                        if capa is None:                           # Choice boş: Fallback
                            yedek = el.find(_MC + "Fallback")
                            capa = next((c for c in (yedek if yedek is not None else []) if
                                         c.tag.split("}")[-1] in _CAPALAR), None)
                        if capa is not None:
                            cizim.ogeler.append(_capa_ogesi(capa, s, tema, medya, True))
                sonuc[ad] = cizim
    except (zipfile.BadZipFile, OSError, KeyError, ET.ParseError):
        return sonuc
    return sonuc


def sayfaya_ekle(cizim: SayfaCizimi, s) -> Tuple[int, int]:
    """Okunan şekil ve alternatif resimleri sayfaya ekler, sonra tüm nesneleri çizimdeki belge sırasına dizer (z sırası).
    Döner: (eklenen şekil, eklenen resim)."""
    sekil = resim = 0
    sira: List[Tuple[tuple, int]] = []                             # (anahtar, sıra) — openpyxl nesneleri eşleşsin
    eklenen: Dict[int, int] = {}                                    # kimlik → sıra
    for i, o in enumerate(cizim.ogeler):
        if o.nesne is not None:
            n = s.nesne_ekle(o.nesne)
            eklenen[n.kimlik] = i
            if o.tur == "sekil":
                sekil += 1
            else:
                resim += 1
        elif o.tur == "diger" and o.anahtar is not None and not o.desteklenmeyen:
            sira.append((o.anahtar, i))

    def anahtar(n):
        k = n.konum
        return k.satir, k.sutun, k.dx, k.dy

    if not eklenen:
        return sekil, resim
    kullanilan = set()
    anahtarlar = {}                                                 # kimlik → sıra (sort sırasında liste boş görünür)
    for j, n in enumerate(s.nesneler):
        if n.kimlik in eklenen:
            anahtarlar[n.kimlik] = (eklenen[n.kimlik], 0)
            continue
        a = anahtar(n)
        bulunan = next((i for kk, i in sira if i not in kullanilan and kk == a), None)   # aynı çapalı ilk öğe
        if bulunan is not None:
            kullanilan.add(bulunan)
            anahtarlar[n.kimlik] = (bulunan, 0)
        else:
            anahtarlar[n.kimlik] = (len(cizim.ogeler), j)          # eşleşmedi: sona, eski sırasıyla
    s.nesneler.sort(key=lambda n: anahtarlar[n.kimlik])
    return sekil, resim


# ================================================================== yazma (T11 / S5)
# openpyxl şekil yazamaz: kitap yazıldıktan sonra paket (zip) son işlemden geçer. Şekli olan her sayfanın çizim
# parçasında openpyxl'in çapaları (önce grafikler, sonra resimler) `Sayfa.nesneler` sırasına (z sırası) dizilir ve
# şekil çapaları araya girer; çizimi olmayan sayfaya çizim parçası, ilişki, `<drawing>` öğesi ve içerik türü eklenir.
from xml.sax.saxutils import escape as _kacis, quoteattr as _oznitelik   # noqa: E402

_CIZIM_TURU = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing"
_CIZIM_ICERIK = "application/vnd.openxmlformats-officedocument.drawing+xml"
_HIZA_YAZ = {"sol": "l", "orta": "ctr", "sag": "r"}
_DIKEY_YAZ = {"ust": "t", "orta": "ctr", "alt": "b"}
# CT_Worksheet'te <drawing>'den SONRA gelen öğeler: <drawing> bunlardan önce eklenir
_DRAWING_SONRASI = re.compile(rb"<(?:\w+:)?(?:legacyDrawing|legacyDrawingHF|drawingHF|picture|oleObjects|controls|"
                              rb"webPublishItems|tableParts|extLst)[\s>/]|</(?:\w+:)?worksheet>")


def _renk_xml(renk: str, opak: float = 1.0) -> str:
    if opak < 1:
        return f'<a:srgbClr val="{renk}"><a:alpha val="{round(opak * 100000)}"/></a:srgbClr>'
    return f'<a:srgbClr val="{renk}"/>'


def sekil_xml(n: Sekil, s, kimlik: int) -> str:
    """Bir `Sekil` → `xdr:oneCellAnchor` (Tabcel'in resim/grafik çapasıyla aynı tür). Biçimler açık yazılır
    (`xdr:style` yok): Excel ve Tabcel aynı görünümü verir."""
    k = n.konum
    cx, cy = n.boyut[0] * EMU, n.boyut[1] * EMU
    x = (sum(s.genislik(c) for c in range(1, k.sutun)) + k.dx) * EMU
    y = (sum(s.yukseklik(r) for r in range(1, k.satir)) + k.dy) * EMU
    ayarlar = "".join(f'<a:gd name={_oznitelik(a)} fmla="val {d}"/>' for a, d in n.ayarlar)
    dolgu = (f"<a:solidFill>{_renk_xml(n.dolgu, n.dolgu_opaklik)}</a:solidFill>" if n.dolgu is not None
             else "<a:noFill/>")
    cizgi = (f'<a:ln w="{round(n.cizgi_kalinlik * PT_EMU)}"><a:solidFill>{_renk_xml(n.cizgi)}</a:solidFill></a:ln>'
             if n.cizgi is not None else "<a:ln><a:noFill/></a:ln>")
    paragraflar = []
    for p in n.paragraflar:
        parcalar = []
        for pr in p.parcalar:
            if pr.metin == "\n":
                parcalar.append("<a:br/>")
                continue
            oz = f'lang="tr-TR" sz="{round((pr.boyut or 11) * 100)}"'
            oz += ' b="1"' if pr.kalin else ""
            oz += ' i="1"' if pr.italik else ""
            oz += ' u="sng"' if pr.alti_cizili else ""
            parcalar.append(f'<a:r><a:rPr {oz}><a:solidFill>{_renk_xml(pr.renk or n.yazi_rengi)}</a:solidFill>'
                            f'</a:rPr><a:t>{_kacis(pr.metin)}</a:t></a:r>')
        if not parcalar:
            parcalar.append('<a:endParaRPr lang="tr-TR" sz="1100"/>')
        paragraflar.append(f'<a:p><a:pPr algn="{_HIZA_YAZ[p.hizalama]}"/>{"".join(parcalar)}</a:p>')
    if not paragraflar:
        paragraflar.append('<a:p><a:endParaRPr lang="tr-TR" sz="1100"/></a:p>')
    ad = n.ad or f"Şekil {kimlik}"
    return (f'<xdr:oneCellAnchor><xdr:from><xdr:col>{k.sutun - 1}</xdr:col><xdr:colOff>{k.dx * EMU}</xdr:colOff>'
            f'<xdr:row>{k.satir - 1}</xdr:row><xdr:rowOff>{k.dy * EMU}</xdr:rowOff></xdr:from>'
            f'<xdr:ext cx="{cx}" cy="{cy}"/>'
            f'<xdr:sp macro="" textlink=""><xdr:nvSpPr><xdr:cNvPr id="{kimlik}" name={_oznitelik(ad)}/>'
            f'<xdr:cNvSpPr/></xdr:nvSpPr><xdr:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/>'
            f'</a:xfrm><a:prstGeom prst={_oznitelik(n.tur)}><a:avLst>{ayarlar}</a:avLst></a:prstGeom>'
            f'{dolgu}{cizgi}</xdr:spPr>'
            f'<xdr:txBody><a:bodyPr vertOverflow="clip" horzOverflow="clip" rtlCol="0" '
            f'anchor="{_DIKEY_YAZ[n.dikey]}"/><a:lstStyle/>{"".join(paragraflar)}</xdr:txBody>'
            f'</xdr:sp><xdr:clientData/></xdr:oneCellAnchor>')


def _ogeye(xml: str):
    return ET.fromstring(f'<kap xmlns:xdr="{NS["xdr"]}" xmlns:a="{NS["a"]}">{xml}</kap>')[0]


def _sayfa_yollari(z: zipfile.ZipFile) -> Dict[str, str]:
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = _iliskiler(z, "xl/workbook.xml")
    return {sh.get("name"): rels[sh.get(_R_ID)][1] for sh in wb.findall("m:sheets/m:sheet", NS)
            if sh.get(_R_ID) in rels}


def _rels_yolu(parca: str) -> str:
    klasor, ad = posixpath.split(parca)
    return posixpath.join(klasor, "_rels", ad + ".rels")


def _yeni_cizim_parcasi(dosyalar: Dict[str, bytes], sayfa_yolu: str) -> str:
    """Çizimi olmayan sayfaya boş çizim parçası bağlar (ilişki, `<drawing>`, içerik türü); yolunu döndürür."""
    nolar = [int(m.group(1)) for a in dosyalar for m in [re.fullmatch(r"xl/drawings/drawing(\d+)\.xml", a)] if m]
    yol = f"xl/drawings/drawing{1 + max(nolar or [0])}.xml"
    dosyalar[yol] = f'<xdr:wsDr xmlns:xdr="{NS["xdr"]}" xmlns:a="{NS["a"]}"/>'.encode("utf-8")
    rels_yolu = _rels_yolu(sayfa_yolu)
    kok = ET.fromstring(dosyalar.get(rels_yolu) or f'<Relationships xmlns="{NS["pr"]}"/>'.encode())
    kimlikler = {r.get("Id") for r in kok}
    i = 1
    while f"rId{i}" in kimlikler:
        i += 1
    rid = f"rId{i}"
    ET.SubElement(kok, "{%s}Relationship" % NS["pr"], Id=rid, Type=_CIZIM_TURU, Target="/" + yol)
    dosyalar[rels_yolu] = ET.tostring(kok, encoding="UTF-8", xml_declaration=True)
    sayfa = dosyalar[sayfa_yolu]
    m = _DRAWING_SONRASI.search(sayfa)
    konum = m.start() if m else len(sayfa)
    dosyalar[sayfa_yolu] = sayfa[:konum] + f'<drawing xmlns:r="{NS["r"]}" r:id="{rid}"/>'.encode() + sayfa[konum:]
    dosyalar["[Content_Types].xml"] = dosyalar["[Content_Types].xml"].replace(
        b"</Types>", f'<Override PartName="/{yol}" ContentType="{_CIZIM_ICERIK}"/></Types>'.encode())
    return yol


_MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"
_A14_NS = "http://schemas.microsoft.com/office/drawing/2010/main"
_KAMERA_URI = "{84589F7E-364E-4C9E-8A38-B11213B215E9}"


def _kamera_capasi(capa, kaynak: str):
    """openpyxl'in resim çapasına Excel kamera aracı uzantısını ekler (`a14:cameraTool cellRange`) ve Excel'in yazdığı
    gibi `mc:AlternateContent/mc:Choice Requires="a14"` içine sarar (a14 bilmeyen okuyucu atlar)."""
    cnv = next((e for e in capa.iter() if e.tag == _X + "cNvPicPr"), None)
    if cnv is None:
        return capa
    ext_lst = ET.SubElement(cnv, _A + "extLst")
    ext = ET.SubElement(ext_lst, _A + "ext", uri=_KAMERA_URI)
    ET.SubElement(ext, "{%s}cameraTool" % _A14_NS, cellRange=kaynak)
    ac = ET.Element("{%s}AlternateContent" % _MC_NS)
    secim = ET.SubElement(ac, "{%s}Choice" % _MC_NS, Requires="a14")
    secim.append(capa)
    ET.SubElement(ac, "{%s}Fallback" % _MC_NS)
    return ac


def sekilleri_yaz(paket: bytes, sayfalar) -> bytes:
    """`sayfalar`: [(sayfa adı, `Sayfa`, (yazılan grafik kimlikleri, yazılan resim kimlikleri))] — yalnız şekli olan
    sayfalar. openpyxl paketine şekilleri z sırasıyla ekler; yeni paket baytlarını döndürür."""
    from ..model.grafik import Grafik
    for onek, uri in (("xdr", NS["xdr"]), ("a", NS["a"]), ("r", NS["r"]), ("mc", _MC_NS), ("a14", _A14_NS)):
        ET.register_namespace(onek, uri)
    with zipfile.ZipFile(io.BytesIO(paket)) as z:
        adlar = z.namelist()
        dosyalar = {a: z.read(a) for a in adlar}
        yollar = _sayfa_yollari(z)
    for ad, s, (grafikler, resimler) in sayfalar:
        sayfa_yolu = yollar.get(ad)
        if sayfa_yolu is None or sayfa_yolu not in dosyalar:
            continue
        cizim_yolu = None
        rels = dosyalar.get(_rels_yolu(sayfa_yolu))
        if rels:
            klasor = posixpath.dirname(sayfa_yolu)
            for r in ET.fromstring(rels).findall("pr:Relationship", NS):
                if r.get("Type", "").endswith("/drawing"):
                    h = r.get("Target", "")
                    cizim_yolu = h.lstrip("/") if h.startswith("/") else posixpath.normpath(posixpath.join(klasor, h))
        if cizim_yolu is None or cizim_yolu not in dosyalar:
            cizim_yolu = _yeni_cizim_parcasi(dosyalar, sayfa_yolu)
            for a in (cizim_yolu, _rels_yolu(sayfa_yolu)):
                if a not in adlar:
                    adlar.append(a)
        kok = ET.fromstring(dosyalar[cizim_yolu])
        capalar = list(kok)
        ng, nr = len(grafikler), len(resimler)
        g_capa = dict(zip(grafikler, capalar[:ng]))
        r_capa = dict(zip(resimler, capalar[ng:ng + nr]))
        artan = capalar[ng + nr:]
        kimlik = 1 + max([int(c.get("id")) for c in kok.iter() if c.tag.endswith("}cNvPr") and
                          (c.get("id") or "").isdigit()] or [0])
        yeni = []
        for n in s.nesneler:
            if isinstance(n, Sekil):
                yeni.append(_ogeye(sekil_xml(n, s, kimlik)))
                kimlik += 1
            elif isinstance(n, Grafik) and n.kimlik in g_capa:
                yeni.append(g_capa[n.kimlik])
            elif not isinstance(n, Grafik) and n.kimlik in r_capa:
                capa = r_capa[n.kimlik]
                if getattr(n, "kaynak", None):              # Excel kamera aracı: bağlantı korunur (canlı kalsın)
                    capa = _kamera_capasi(capa, n.kaynak)
                yeni.append(capa)
        for c in capalar:
            kok.remove(c)
        for c in yeni + artan:
            kok.append(c)
        dosyalar[cizim_yolu] = ET.tostring(kok, encoding="UTF-8", xml_declaration=True)
    cikti = io.BytesIO()
    with zipfile.ZipFile(cikti, "w", zipfile.ZIP_DEFLATED) as zo:
        for a in adlar:
            zo.writestr(a, dosyalar[a])
    return cikti.getvalue()

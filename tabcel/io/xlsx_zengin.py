"""`.xlsx` zengin metin (hücre içinde parça parça biçim; T12d). Qt yok.

openpyxl `rich_text=True` olmadan zengin metni düz metne indirir; tüm okuyucuyu o kipe almak her hücre değerini
`CellRichText` yapacağı için riskli. Burada yalnız zengin metinli hücreler zip'ten ayrıca bulunur:
paylaşılan dizelerde (`sharedStrings.xml`) ya da satır içi dizede (`<is>`) birden çok `<r>` parçası olanlar →
`MetinParcasi` demeti (kalın, italik, altı çizili, renk, punto, yazı tipi). Yazarken openpyxl `CellRichText` kullanılır.
"""
import re
import zipfile
from typing import Dict, List, Optional, Tuple
from xml.etree import ElementTree as ET

from ..model.sekil import MetinParcasi

_M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_HUCRE_RE = re.compile(rb'<c\s+r="([A-Z]+)(\d+)"([^>]*?)(?:/>|>(.*?)</c>)', re.S)


def _sutun(harf: bytes) -> int:
    n = 0
    for ch in harf.decode():
        n = n * 26 + ord(ch) - 64
    return n


def _renk(el, tema: List[str]) -> Optional[str]:
    if el is None:
        return None
    rgb = el.get("rgb")
    if rgb and len(rgb) >= 6:
        return rgb[-6:].upper()
    tm = el.get("theme")
    if tm is not None and tm.isdigit() and int(tm) < len(tema):
        renk = "#" + tema[int(tm)]
        try:
            ton = float(el.get("tint") or 0)
        except ValueError:
            ton = 0.0
        if ton:
            from .xlsx_io import _renk_ton
            renk = _renk_ton(renk, ton)
        return renk.lstrip("#").upper()
    if el.get("indexed") == "10":
        return "FF0000"
    return None


def parcalar_oku(si, tema: List[str]) -> Optional[Tuple[MetinParcasi, ...]]:
    """`<si>` / `<is>` → parçalar; tek parçalı/düz metin → None (zengin değil)."""
    runs = si.findall(_M + "r")
    if len(runs) < 2 and not (runs and runs[0].find(_M + "rPr") is not None):
        return None
    sonuc = []
    for r in runs:
        t = r.find(_M + "t")
        metin = t.text if t is not None and t.text else ""
        p = r.find(_M + "rPr")
        if p is None:
            sonuc.append(MetinParcasi(metin))
            continue

        def var(ad):
            e = p.find(_M + ad)
            return e is not None and e.get("val", "1") not in ("0", "false")
        sz = p.find(_M + "sz")
        try:
            boyut = float(sz.get("val")) if sz is not None else None
        except (TypeError, ValueError):
            boyut = None
        font = p.find(_M + "rFont")
        u = p.find(_M + "u")
        sonuc.append(MetinParcasi(metin, kalin=var("b"), italik=var("i"),
                                  alti_cizili=u is not None and u.get("val", "single") != "none",
                                  renk=_renk(p.find(_M + "color"), tema), boyut=boyut,
                                  yazi_tipi=font.get("val") if font is not None else None))
    return tuple(sonuc)


def zengin_hucreler(kaynak, tema: List[str]) -> Dict[str, Dict[Tuple[int, int], tuple]]:
    """Sayfa adı → {(satır, sütun): parçalar}. Okunamayan paket/parça atlanır (dosya yine açılır)."""
    from .xlsx_sekil import _iliskiler, NS, _R_ID
    sonuc: Dict[str, Dict[Tuple[int, int], tuple]] = {}
    try:
        if hasattr(kaynak, "seek"):
            kaynak.seek(0)
        with zipfile.ZipFile(kaynak) as z:
            zengin_ss: Dict[int, tuple] = {}
            if "xl/sharedStrings.xml" in z.namelist():
                ham = z.read("xl/sharedStrings.xml")
                if b"<r>" in ham or b"<r " in ham:
                    for i, si in enumerate(ET.fromstring(ham).findall(_M + "si")):
                        p = parcalar_oku(si, tema)
                        if p:
                            zengin_ss[i] = p
            wb = ET.fromstring(z.read("xl/workbook.xml"))
            rels = _iliskiler(z, "xl/workbook.xml")
            for sh in wb.findall("m:sheets/m:sheet", NS):
                hedef = rels.get(sh.get(_R_ID))
                if not hedef:
                    continue
                xml = z.read(hedef[1])
                if not zengin_ss and b"inlineStr" not in xml:
                    continue
                hucreler = {}
                for m in _HUCRE_RE.finditer(xml):
                    oz, govde = m.group(3), m.group(4) or b""
                    if b't="s"' in oz and zengin_ss:
                        v = re.search(rb"<v>(\d+)</v>", govde)
                        if v and int(v.group(1)) in zengin_ss:
                            hucreler[(int(m.group(2)), _sutun(m.group(1)))] = zengin_ss[int(v.group(1))]
                    elif b'inlineStr' in oz and b"<r>" in govde:
                        try:
                            el = ET.fromstring(b'<c xmlns="%s">' % _M[1:-1].encode() + govde + b"</c>")
                        except ET.ParseError:
                            continue
                        p = parcalar_oku(el.find(_M + "is"), tema) if el.find(_M + "is") is not None else None
                        if p:
                            hucreler[(int(m.group(2)), _sutun(m.group(1)))] = p
                if hucreler:
                    sonuc[sh.get("name")] = hucreler
    except (zipfile.BadZipFile, OSError, KeyError, ET.ParseError):
        return sonuc
    return sonuc


def openpyxl_degeri(parcalar):
    """Yazma: parçalar → openpyxl `CellRichText` (biçimsiz parça düz dize olarak)."""
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    bloklar = []
    for p in parcalar:
        if not (p.kalin or p.italik or p.alti_cizili or p.renk or p.boyut or p.yazi_tipi):
            bloklar.append(p.metin)
            continue
        bloklar.append(TextBlock(InlineFont(rFont=p.yazi_tipi, b=p.kalin or None, i=p.italik or None,
                                            u="single" if p.alti_cizili else None, sz=p.boyut,
                                            color=p.renk), p.metin))
    return CellRichText(bloklar)

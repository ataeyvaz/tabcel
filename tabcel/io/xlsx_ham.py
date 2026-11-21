"""`.xlsx` ham aktarım (T12e): Tabcel'in modellemediği ama kaybolmaması gereken sayfa öğeleri. Qt yok.

Şimdilik: **üst/alt bilgi** (`<headerFooter>`) ve üst/alt bilgi **resmi** (`legacyDrawingHF` → VML parçası, ilişkileri,
medya; ör. raporun her sayfasındaki logo `&C&G`). Okurken ham baytlar `Sayfa.ham_ust_alt`a alınır; kaydederken
openpyxl paketine geri konur (CT_Worksheet öğe sırası korunarak; parça adları çakışmasın diye yeniden adlandırılır).
"""
import io
import posixpath
import re
import zipfile
from typing import Dict, Optional
from xml.etree import ElementTree as ET

_HF_RE = re.compile(rb"<(?:\w+:)?headerFooter\b.*?</(?:\w+:)?headerFooter>|<(?:\w+:)?headerFooter\b[^>]*/>", re.S)
_HF_ID_RE = re.compile(rb'<(?:\w+:)?legacyDrawingHF\b[^>]*\br:id="([^"]+)"')
# CT_Worksheet sırası: headerFooter'dan / legacyDrawingHF'den SONRA gelebilen öğeler
_HF_SONRASI = re.compile(rb"<(?:\w+:)?(?:rowBreaks|colBreaks|customProperties|cellWatches|ignoredErrors|smartTags|"
                         rb"drawing|legacyDrawing|legacyDrawingHF|drawingHF|picture|oleObjects|controls|"
                         rb"webPublishItems|tableParts|extLst)[\s>/]|</(?:\w+:)?worksheet>")
_LDHF_SONRASI = re.compile(rb"<(?:\w+:)?(?:drawingHF|picture|oleObjects|controls|webPublishItems|tableParts|"
                           rb"extLst)[\s>/]|</(?:\w+:)?worksheet>")
_VML_TURU = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/vmlDrawing"
_VML_ICERIK = "application/vnd.openxmlformats-officedocument.vmlDrawing"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_ICERIK = {"png": "image/png", "jpeg": "image/jpeg", "jpg": "image/jpeg", "gif": "image/gif", "bmp": "image/bmp",
           "emf": "image/x-emf", "wmf": "image/x-wmf"}


def ust_alt_oku(kaynak) -> Dict[str, dict]:
    """Sayfa adı → {"xml": headerFooter baytları, "vml": baytlar|None, "vml_rels": baytlar|None,
    "medya": {rels'teki hedef: baytlar}}. Hatalı paket/parça atlanır."""
    from .xlsx_sekil import NS, _R_ID, _iliskiler, _rels_yolu
    sonuc: Dict[str, dict] = {}
    try:
        if hasattr(kaynak, "seek"):
            kaynak.seek(0)
        with zipfile.ZipFile(kaynak) as z:
            wb = ET.fromstring(z.read("xl/workbook.xml"))
            rels = _iliskiler(z, "xl/workbook.xml")
            for sh in wb.findall("m:sheets/m:sheet", NS):
                hedef = rels.get(sh.get(_R_ID))
                if not hedef:
                    continue
                xml = z.read(hedef[1])
                m = _HF_RE.search(xml)
                if not m:
                    continue
                ham = {"xml": m.group(0), "vml": None, "vml_rels": None, "medya": {}}
                hid = _HF_ID_RE.search(xml)
                if hid:
                    yol = _iliskiler(z, hedef[1]).get(hid.group(1).decode())
                    if yol and yol[1] in z.namelist():
                        ham["vml"] = z.read(yol[1])
                        rels_yolu = _rels_yolu(yol[1])
                        if rels_yolu in z.namelist():
                            ham["vml_rels"] = z.read(rels_yolu)
                            for _, (tur, tam) in _iliskiler(z, yol[1]).items():
                                if tur == "image" and tam in z.namelist():
                                    ham["medya"][tam] = z.read(tam)
                sonuc[sh.get("name")] = ham
    except (zipfile.BadZipFile, OSError, KeyError, ET.ParseError):
        return sonuc
    return sonuc


def _ekle(sayfa_xml: bytes, desen, oge: bytes) -> bytes:
    m = desen.search(sayfa_xml)
    konum = m.start() if m else len(sayfa_xml)
    return sayfa_xml[:konum] + oge + sayfa_xml[konum:]


def ust_alt_yaz(paket: bytes, sayfalar) -> bytes:
    """`sayfalar`: [(sayfa adı, ham_ust_alt sözlüğü)]. openpyxl paketine üst/alt bilgiyi ve resmini geri koyar."""
    from .xlsx_sekil import NS, _rels_yolu, _sayfa_yollari
    with zipfile.ZipFile(io.BytesIO(paket)) as z:
        adlar = z.namelist()
        dosyalar = {a: z.read(a) for a in adlar}
        yollar = _sayfa_yollari(z)
    ct = dosyalar["[Content_Types].xml"]
    for i, (ad, ham) in enumerate(sayfalar, start=1):
        sayfa_yolu = yollar.get(ad)
        if sayfa_yolu is None or sayfa_yolu not in dosyalar:
            continue
        sx = dosyalar[sayfa_yolu]
        if _HF_RE.search(sx):                             # openpyxl boş/kendi üst bilgisini yazdıysa: özgünüyle değiştir
            sx = _HF_RE.sub(lambda _m: ham["xml"], sx, count=1)
        else:
            sx = _ekle(sx, _HF_SONRASI, ham["xml"])
        if ham.get("vml"):
            vml_yolu = f"xl/drawings/tabcelUstAlt{i}.vml"
            dosyalar[vml_yolu] = ham["vml"]
            adlar.append(vml_yolu)
            if ham.get("vml_rels"):
                kok = ET.fromstring(ham["vml_rels"])
                for j, r in enumerate(kok.findall("pr:Relationship", NS), start=1):
                    eski = r.get("Target", "")
                    tam = posixpath.normpath(posixpath.join("xl/drawings", eski)) if not eski.startswith("/") \
                        else eski.lstrip("/")
                    if tam in ham["medya"]:
                        uzanti = tam.rsplit(".", 1)[-1].lower()
                        yeni = f"xl/media/tabcelUstAlt{i}_{j}.{uzanti}"
                        dosyalar[yeni] = ham["medya"][tam]
                        adlar.append(yeni)
                        r.set("Target", "/" + yeni)
                        if f'Extension="{uzanti}"'.encode() not in ct and uzanti in _ICERIK:
                            ct = ct.replace(b"<Override", f'<Default Extension="{uzanti}" ContentType="'
                                            f'{_ICERIK[uzanti]}"/><Override'.encode(), 1)
                rels_yolu = _rels_yolu(vml_yolu)
                dosyalar[rels_yolu] = ET.tostring(kok, encoding="UTF-8", xml_declaration=True)
                adlar.append(rels_yolu)
            sr_yolu = _rels_yolu(sayfa_yolu)
            srk = ET.fromstring(dosyalar.get(sr_yolu) or f'<Relationships xmlns="{NS["pr"]}"/>'.encode())
            var = {r.get("Id") for r in srk}
            n = 1
            while f"rId{n}" in var:
                n += 1
            ET.SubElement(srk, "{%s}Relationship" % NS["pr"], Id=f"rId{n}", Type=_VML_TURU, Target="/" + vml_yolu)
            if sr_yolu not in dosyalar:
                adlar.append(sr_yolu)
            dosyalar[sr_yolu] = ET.tostring(srk, encoding="UTF-8", xml_declaration=True)
            sx = _ekle(sx, _LDHF_SONRASI, f'<legacyDrawingHF xmlns:r="{_R}" r:id="rId{n}"/>'.encode())
            if b'Extension="vml"' not in ct:
                ct = ct.replace(b"<Override", f'<Default Extension="vml" ContentType="{_VML_ICERIK}"/>'
                                f'<Override'.encode(), 1)
        dosyalar[sayfa_yolu] = sx
    dosyalar["[Content_Types].xml"] = ct
    cikti = io.BytesIO()
    with zipfile.ZipFile(cikti, "w", zipfile.ZIP_DEFLATED) as zo:
        for a in adlar:
            zo.writestr(a, dosyalar[a])
    return cikti.getvalue()

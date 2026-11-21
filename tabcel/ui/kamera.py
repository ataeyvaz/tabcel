"""Canlı kamera resmi (Excel kamera aracı / bağlantılı resim): kaynak aralığın o anki hücreleri yazdırma çizicisiyle
(kenarlık, dolgu, sayı biçimi, dikey ve zengin metin dahil; nesneler hariç) bir görüntüye çizilir. Izgara ve
yazdırma aynı işlevi kullanır; resim nesnesinin kutusuna gerilerek yerleştirilir (Excel de öyle yapar)."""
import re
from typing import Optional, Tuple

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from ..model.adres import AdresHatasi, aralik_coz
from ..model.sayfalama import SayfaDilimi


def kaynak_coz(kitap, sayfa, kaynak: str) -> Optional[Tuple[object, object]]:
    """"$B$3:$O$9" / "'Sayfa 2'!$B$3:$O$9" → (kaynak sayfa, Aralik); çözülemezse None."""
    if not kaynak:
        return None
    m = re.fullmatch(r"\s*(?:(?:'((?:[^']|'')+)'|([^!']+))!)?\s*([^!]+)\s*", kaynak)
    if not m:
        return None
    ad = (m.group(1) or "").replace("''", "'") or m.group(2)
    hedef = sayfa
    if ad:
        hedef = next((s for s in getattr(kitap, "sayfalar", ()) if s.ad == ad), None)
        if hedef is None:
            return None
    try:
        return hedef, aralik_coz(m.group(3).replace("$", ""))
    except (AdresHatasi, ValueError):
        return None


def kamera_goruntusu(kitap, sayfa, kaynak: str, yukseklik, taban_yazi_tipi, olcek: float = 2.0) -> Optional[QImage]:
    """Kaynak aralığın görüntüsü (`olcek` kat çözünürlükte; keskin olsun). `yukseklik`: satır → 100% px."""
    from .yazdir import SayfaCizici
    cozum = kaynak_coz(kitap, sayfa, kaynak)
    if cozum is None:
        return None
    s, a = cozum
    if (a.son_satir - a.ilk_satir) * (a.son_sutun - a.ilk_sutun) > 20000:   # çok büyük aralık: canlı çizme
        return None
    cizici = SayfaCizici(s, yukseklik, taban_yazi_tipi)
    cizici.nesneleri_atla = True
    satirlar = tuple(r for r in range(a.ilk_satir, a.son_satir + 1) if yukseklik(r))
    sutunlar = tuple(c for c in range(a.ilk_sutun, a.son_sutun + 1) if s.genislik(c))
    if not satirlar or not sutunlar:
        return None
    w = sum(s.genislik(c) for c in sutunlar)
    h = sum(yukseklik(r) for r in satirlar)
    img = QImage(max(1, round(w * olcek)), max(1, round(h * olcek)), QImage.Format_ARGB32)
    img.fill(QColor("white"))
    p = QPainter(img)
    try:
        p.setRenderHint(QPainter.Antialiasing, False)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        cizici.ciz(p, SayfaDilimi(satirlar, sutunlar, 1.0, 1, 1), QRectF(0, 0, w * olcek, h * olcek), 96.0 * olcek)
    finally:
        p.end()
    return img

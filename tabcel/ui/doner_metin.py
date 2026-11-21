"""Döndürülmüş hücre metni (T12a; Excel `textRotation`): ızgara ve yazdırma/PDF ortak çizimi.

Açı Excel'deki gibi: 1–90 saat yönünün tersine (90 = alttan yukarı okunur), 91–180 saat yönünde (90 + derece;
180 = yukarıdan aşağı), 255 = dikey (harfler alt alta). Metin hücre merkezinde döndürülmüş bir çerçeveye yazılır.
Hiza eşlemesi (Excel): 90°'de hücrenin **dikey** hizası metnin başladığı yeri (alt → alttan başlar), **yatay** hizası
dikey sütunun konumunu (sol/genel → solda) belirler; 180°'de tersi. Metni kaydır açıksa döndürülmüş çerçevede sarılır.
"""
import math

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter


def _bayraklar(aci: int, yatay: str, dikey: str):
    if aci <= 90:                                   # çerçevenin x ekseni yukarı bakar: sol = hücrenin altı
        h = {"alt": Qt.AlignLeft, "orta": Qt.AlignHCenter, "ust": Qt.AlignRight}.get(dikey, Qt.AlignLeft)
        v = {"orta": Qt.AlignVCenter, "sag": Qt.AlignBottom}.get(yatay, Qt.AlignTop)
    else:                                           # çerçevenin x ekseni aşağı bakar: sol = hücrenin üstü
        h = {"ust": Qt.AlignLeft, "orta": Qt.AlignHCenter, "alt": Qt.AlignRight}.get(dikey, Qt.AlignRight)
        v = {"orta": Qt.AlignVCenter, "sag": Qt.AlignTop}.get(yatay, Qt.AlignBottom)
    return h, v


def doner_metin_ciz(p: QPainter, kutu: QRectF, metin: str, stil, pay: float = 2.0) -> None:
    """`kutu`: hücre dikdörtgeni (kırpma çağıranda). Yazı tipi ve kalem önceden ayarlanmış olmalı."""
    if not metin:
        return
    aci = stil.aci
    sar = Qt.TextWordWrap if stil.kaydir else 0
    p.save()
    try:
        merkez = kutu.center()
        p.translate(merkez)
        w, h = kutu.width(), kutu.height()
        if aci == 255:                              # harfler alt alta, ortalı
            v = {"ust": Qt.AlignTop, "orta": Qt.AlignVCenter}.get(stil.dikey, Qt.AlignBottom)
            p.drawText(QRectF(-w / 2, -h / 2 + pay, w, h - 2 * pay), Qt.AlignHCenter | v, "\n".join(metin))
            return
        derece = -aci if aci <= 90 else aci - 90
        p.rotate(derece)
        if aci in (90, 180):
            fw, fh = h, w
        else:                                       # eğik: çerçeve hücrenin köşegeni boyunca
            r = math.radians(abs(derece))
            fw = min(w / max(math.cos(r), 1e-3), h / max(math.sin(r), 1e-3))
            fh = max(h, w)
        hb, vb = _bayraklar(aci, stil.yatay, stil.dikey)
        p.drawText(QRectF(-fw / 2 + pay, -fh / 2 + pay, fw - 2 * pay, fh - 2 * pay), hb | vb | sar, metin)
    finally:
        p.restore()

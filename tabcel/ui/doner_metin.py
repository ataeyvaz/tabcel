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


def zengin_metin_ciz(p: QPainter, kutu: QRectF, parcalar, temel_yazi, stil, bayrak, olcek: float = 1.0,
                     varsayilan_renk=None) -> None:
    """T12d: parça biçimli hücre metni. `temel_yazi`: hücrenin (yakınlaştırılmış) yazı tipi; parçada olmayan biçim
    hücreden gelir. Metni kaydır açıksa `kutu` genişliğinde sarılır; yatay hiza `bayrak`, dikey hiza `stil.dikey`."""
    from html import escape
    from PySide6.QtGui import QAbstractTextDocumentLayout, QColor, QPalette, QTextDocument, QTextOption
    if not parcalar:
        return
    belge = QTextDocument()
    belge.setDocumentMargin(0)
    belge.setDefaultFont(temel_yazi)
    secenek = QTextOption()
    secenek.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere if stil.kaydir else QTextOption.NoWrap)
    belge.setDefaultTextOption(secenek)
    hiza = {Qt.AlignRight: "right", Qt.AlignHCenter: "center"}.get(bayrak, "left")
    span = []
    for pr in parcalar:
        css = []
        if pr.kalin:
            css.append("font-weight:bold")
        if pr.italik:
            css.append("font-style:italic")
        if pr.alti_cizili:
            css.append("text-decoration:underline")
        if pr.renk:
            css.append(f"color:#{pr.renk}")
        if pr.boyut:
            css.append(f"font-size:{pr.boyut * olcek:.2f}pt")
        if pr.yazi_tipi:
            css.append(f"font-family:'{pr.yazi_tipi}'")
        metin = escape(pr.metin).replace("\n", "<br/>" if stil.kaydir else " ")
        span.append(f'<span style="{";".join(css)}">{metin}</span>' if css else metin)
    belge.setHtml(f'<p align="{hiza}" style="margin:0">{"".join(span)}</p>')
    if stil.kaydir:
        belge.setTextWidth(kutu.width())
    yuk, gen = belge.size().height(), belge.size().width()
    dy = {"ust": 0.0, "orta": (kutu.height() - yuk) / 2}.get(stil.dikey, kutu.height() - yuk - 1)
    dx = 0.0
    if not stil.kaydir:                                   # sarılmıyor: hiza kutu içinde elle
        dx = {"right": kutu.width() - gen, "center": (kutu.width() - gen) / 2}.get(hiza, 0.0)
    p.save()
    try:
        p.translate(kutu.left() + dx, kutu.top() + dy)
        baglam = QAbstractTextDocumentLayout.PaintContext()
        baglam.palette.setColor(QPalette.Text, QColor(varsayilan_renk) if varsayilan_renk else p.pen().color())
        belge.documentLayout().draw(p, baglam)
    finally:
        p.restore()

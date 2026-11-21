"""Şekil boyayıcı (T11 / S3; `t11_sekil_tasarim.md` §3): `model.sekil.geometri` yolunu QPainterPath'e çevirir,
dolgu (opaklıkla), çizgi ve metni çizer. Izgara katmanı ve yazdırma/PDF aynı işlevi kullanır.

Birimler: `w, h` kutu boyutu (çizim pikseli); `olcek` yakınlaştırma (pt → px ve iç boşluklar bununla ölçeklenir).
Metin: Excel varsayılan iç boşlukları (sol/sağ 0,1", üst/alt 0,05"), paragraf hizası, dikey yaslama, kutuya kırpılır.
"""
from html import escape

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QAbstractTextDocumentLayout, QBrush, QColor, QPainter, QPainterPath, QPalette, QPen,
                           QPolygonF, QTextDocument, QTextOption)

from ..model.sekil import Sekil, geometri

PT_PX = 96 / 72
IC_YATAY = 0.1 * 96                     # 0,1" = 9,6 px
IC_DIKEY = 0.05 * 96                    # 0,05" = 4,8 px
VARSAYILAN_PT = 11.0
YAZI_AILESI = "Calibri"                 # Office teması ikincil yazı tipi (şekil metni varsayılanı)
_HIZA = {"sol": "left", "orta": "center", "sag": "right"}


def sekil_yolu(s: Sekil, w: float, h: float, x: float = 0.0, y: float = 0.0) -> QPainterPath:
    yol = QPainterPath()
    for tur, veri in geometri(s.tur, s.ayarlar, w, h):
        if tur == "elips":
            ex, ey, ew, eh = veri
            yol.addEllipse(QRectF(x + ex, y + ey, ew, eh))
        else:
            yol.addPolygon(QPolygonF([QPointF(x + px, y + py) for px, py in veri]))
            yol.closeSubpath()
    return yol


def metin_html(s: Sekil, olcek: float = 1.0) -> str:
    """Paragraflar → HTML (parça başına kalın/italik/altı çizili/renk/boyut; boyut piksel, yakınlaştırmayla)."""
    satirlar = []
    for p in s.paragraflar:
        parcalar = []
        for pr in p.parcalar:
            if pr.metin == "\n":
                parcalar.append("<br/>")
                continue
            stil = [f"font-size:{(pr.boyut or VARSAYILAN_PT) * PT_PX * olcek:.2f}px",
                    f"color:#{pr.renk or s.yazi_rengi}"]
            if pr.kalin:
                stil.append("font-weight:bold")
            if pr.italik:
                stil.append("font-style:italic")
            if pr.alti_cizili:
                stil.append("text-decoration:underline")
            parcalar.append(f'<span style="{";".join(stil)}">{escape(pr.metin)}</span>')
        if not parcalar:                                           # boş paragraf: satır yüksekliği korunsun
            parcalar.append(f'<span style="font-size:{VARSAYILAN_PT * PT_PX * olcek:.2f}px">&nbsp;</span>')
        satirlar.append(f'<p align="{_HIZA[p.hizalama]}" style="margin:0">{"".join(parcalar)}</p>')
    return "".join(satirlar)


def sekil_ciz(p: QPainter, s: Sekil, x: float, y: float, w: float, h: float, olcek: float = 1.0) -> None:
    """Şekli (x, y, w, h) kutusuna çizer; belirtme çizgisinin ucu kutu dışına taşabilir (çağıran kırpmayı ayarlar)."""
    p.save()
    try:
        p.setRenderHint(QPainter.Antialiasing)
        yol = sekil_yolu(s, w, h, x, y)
        if s.dolgu is not None and s.dolgu_opaklik > 0:
            renk = QColor("#" + s.dolgu)
            renk.setAlphaF(s.dolgu_opaklik)
            p.fillPath(yol, QBrush(renk))
        if s.cizgi is not None and s.cizgi_kalinlik > 0:
            kalem = QPen(QColor("#" + s.cizgi), max(0.5, s.cizgi_kalinlik * PT_PX * olcek))
            kalem.setJoinStyle(Qt.MiterJoin)
            p.setPen(kalem)
            p.setBrush(Qt.NoBrush)
            p.drawPath(yol)
        if s.paragraflar:
            _metin_ciz(p, s, x, y, w, h, olcek)
    finally:
        p.restore()


def _metin_ciz(p: QPainter, s: Sekil, x: float, y: float, w: float, h: float, olcek: float) -> None:
    ix, iy = IC_YATAY * olcek, IC_DIKEY * olcek
    alan = QRectF(x + ix, y + iy, max(1.0, w - 2 * ix), max(1.0, h - 2 * iy))
    belge = QTextDocument()
    belge.setDocumentMargin(0)
    yazi = belge.defaultFont()
    yazi.setFamily(YAZI_AILESI)
    yazi.setPixelSize(max(1, round(VARSAYILAN_PT * PT_PX * olcek)))
    belge.setDefaultFont(yazi)
    secenek = QTextOption()
    secenek.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
    belge.setDefaultTextOption(secenek)
    belge.setHtml(metin_html(s, olcek))
    belge.setTextWidth(alan.width())
    yuk = belge.size().height()
    dy = 0.0
    if s.dikey == "orta":
        dy = (alan.height() - yuk) / 2
    elif s.dikey == "alt":
        dy = alan.height() - yuk
    p.save()
    try:
        p.setClipRect(QRectF(x, y, w, h), Qt.IntersectClip)        # vertOverflow="clip": kutu dışına taşmaz
        p.translate(alan.left(), alan.top() + dy)                  # taşan metin de ortalanır/alta yaslanır (Excel)
        baglam = QAbstractTextDocumentLayout.PaintContext()
        baglam.palette.setColor(QPalette.Text, QColor("#" + s.yazi_rengi))
        belge.documentLayout().draw(p, baglam)
    finally:
        p.restore()

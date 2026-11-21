"""Yüzen şekiller (T11, `t11_sekil_tasarim.md`): dikdörtgen, elips, belirtme çizgisi… Qt yok.

`Sekil` de `Resim`/`Grafik` gibi değişmezdir ve `Sayfa.nesneler` listesinde durur (liste sırası = z sırası).
Geometri ECMA-376 `presetShapeDefinitions.xml` formülleriyle hesaplanır; sonuç Qt'siz bir yol listesidir
(`("cokgen", [(x, y), …])` ya da `("elips", (x, y, w, h))`), boyayıcı bunu QPainterPath'e çevirir.
"""
from dataclasses import dataclass, field, replace
from typing import List, Optional, Tuple

from .grafik import Konum, _boyut_dogrula

# İlk sürümde çizilebilen hazır geometriler; başka `prst` dikdörtgen çizilir ama adı/ayarları aynen yazılır.
TURLER = ("rect", "roundRect", "ellipse", "wedgeRectCallout", "wedgeRoundRectCallout", "wedgeEllipseCallout")
BELIRTME_TURLERI = ("wedgeRectCallout", "wedgeRoundRectCallout", "wedgeEllipseCallout")
HIZALAR = ("sol", "orta", "sag")
DIKEYLER = ("ust", "orta", "alt")

# Hazır geometrilerin varsayılan ayarları (avLst yoksa); ECMA-376'daki değerler
VARSAYILAN_AYARLAR = {
    "roundRect": {"adj": 16667},
    "wedgeRectCallout": {"adj1": -20833, "adj2": 62500},
    "wedgeRoundRectCallout": {"adj1": -20833, "adj2": 62500, "adj3": 16667},
    "wedgeEllipseCallout": {"adj1": -20833, "adj2": 62500},
}


@dataclass(frozen=True)
class MetinParcasi:
    metin: str = ""
    kalin: bool = False
    italik: bool = False
    alti_cizili: bool = False
    renk: Optional[str] = None          # RRGGBB; None = şeklin varsayılan yazı rengi
    boyut: Optional[float] = None       # pt; None = 11
    yazi_tipi: Optional[str] = None     # T12d (hücre zengin metni): parçanın yazı tipi; None = hücrenin


@dataclass(frozen=True)
class Paragraf:
    parcalar: Tuple[MetinParcasi, ...] = ()
    hizalama: str = "sol"

    def __post_init__(self):
        if self.hizalama not in HIZALAR:
            raise ValueError(f"hizalama şunlardan biri olmalı: {HIZALAR}")
        object.__setattr__(self, "parcalar", tuple(self.parcalar))

    @property
    def metin(self) -> str:
        return "".join(p.metin for p in self.parcalar)


@dataclass(frozen=True)
class Sekil:
    kimlik: int = 0
    tur: str = "rect"                                   # DrawingML hazır geometri adı (prst)
    ayarlar: Tuple[Tuple[str, int], ...] = ()           # avLst: (("adj1", -88473), …); boş = varsayılanlar
    paragraflar: Tuple[Paragraf, ...] = ()
    dikey: str = "ust"
    dolgu: Optional[str] = "FFFFFF"                     # None = dolgusuz
    dolgu_opaklik: float = 1.0
    cizgi: Optional[str] = "000000"                     # None = çizgisiz
    cizgi_kalinlik: float = 0.75                        # pt
    yazi_rengi: str = "000000"                          # parçada renk yoksa
    ad: str = ""
    konum: Konum = field(default_factory=Konum)
    boyut: Tuple[int, int] = (120, 60)

    def __post_init__(self):
        _boyut_dogrula(self.boyut)
        if self.dikey not in DIKEYLER:
            raise ValueError(f"dikey hiza şunlardan biri olmalı: {DIKEYLER}")
        if not 0.0 <= self.dolgu_opaklik <= 1.0:
            raise ValueError("dolgu opaklığı 0..1 olmalı")
        object.__setattr__(self, "ayarlar", tuple((str(a), int(d)) for a, d in self.ayarlar))
        object.__setattr__(self, "paragraflar", tuple(self.paragraflar))

    def degistir(self, **alanlar) -> "Sekil":
        return replace(self, **alanlar)

    @property
    def etiket(self) -> str:
        return f"Şekil {self.kimlik}"

    @property
    def metin(self) -> str:
        return "\n".join(p.metin for p in self.paragraflar)

    def ayar(self, ad: str) -> int:
        for a, d in self.ayarlar:
            if a == ad:
                return d
        return VARSAYILAN_AYARLAR.get(self.tur, {}).get(ad, 0)

    @property
    def belirtme_mi(self) -> bool:
        return self.tur in BELIRTME_TURLERI

    def metin_ata(self, metin: str) -> "Sekil":
        """Düz metinle değiştirir; her satır bir paragraf, ilk parçanın biçimi ve hizası korunur."""
        ornek = next((pr for p in self.paragraflar for pr in p.parcalar), MetinParcasi())
        hiza = self.paragraflar[0].hizalama if self.paragraflar else "sol"
        paragraflar = tuple(Paragraf((replace(ornek, metin=s),) if s else (), hiza) for s in metin.split("\n"))
        return self.degistir(paragraflar=paragraflar if metin else ())


# ------------------------------------------------------------------ geometri
def _ayar(sekil_ayarlari: dict, tur: str, ad: str) -> int:
    return sekil_ayarlari.get(ad, VARSAYILAN_AYARLAR.get(tur, {}).get(ad, 0))


def belirtme_ucu(tur: str, ayarlar, w: float, h: float) -> Tuple[float, float]:
    """Belirtme çizgisinin ucu (kutunun sol üstüne göre): xPos = hc + w·adj1/100000, yPos = vc + h·adj2/100000."""
    a = dict(ayarlar)
    return w / 2 + w * _ayar(a, tur, "adj1") / 100000, h / 2 + h * _ayar(a, tur, "adj2") / 100000


def uc_ayarlari(w: float, h: float, x: float, y: float) -> Tuple[Tuple[str, int], Tuple[str, int]]:
    """`belirtme_ucu`nun tersi: ucu (x, y)'ye götüren adj1/adj2 (uç tutamacı sürüklenince)."""
    return ("adj1", round((x - w / 2) * 100000 / max(1.0, w))), ("adj2", round((y - h / 2) * 100000 / max(1.0, h)))


def _kutu_belirtme(tur: str, a: dict, w: float, h: float) -> List[Tuple[float, float]]:
    """wedgeRectCallout yolu (ECMA-376): uç, |dy| > |dx·h/w| ise üst/alt kenardan, değilse sol/sağ kenardan çıkar."""
    dx_pos = w * _ayar(a, tur, "adj1") / 100000
    dy_pos = h * _ayar(a, tur, "adj2") / 100000
    x_pos, y_pos = w / 2 + dx_pos, h / 2 + dy_pos
    dq = dx_pos * h / w if w else 0.0
    dz = abs(dy_pos) - abs(dq)

    def sec(kosul, evet, hayir):          # DrawingML `?:` → koşul > 0 ise evet
        return evet if kosul > 0 else hayir

    x1, x2 = w * sec(dx_pos, 7, 2) / 12, w * sec(dx_pos, 10, 5) / 12
    y1, y2 = h * sec(dy_pos, 7, 2) / 12, h * sec(dy_pos, 10, 5) / 12
    xl = sec(dz, 0.0, sec(dx_pos, 0.0, x_pos))
    yl = sec(dz, y1, sec(dx_pos, y1, y_pos))
    xt = sec(dz, sec(dy_pos, x1, x_pos), x1)
    yt = sec(dz, sec(dy_pos, 0.0, y_pos), 0.0)
    xr = sec(dz, w, sec(dx_pos, x_pos, w))
    yr = sec(dz, y1, sec(dx_pos, y_pos, y1))
    xb = sec(dz, sec(dy_pos, x_pos, x1), x1)
    yb = sec(dz, sec(dy_pos, y_pos, h), h)
    return [(0, 0), (x1, 0), (xt, yt), (x2, 0), (w, 0), (w, y1), (xr, yr), (w, y2), (w, h), (x2, h), (xb, yb),
            (x1, h), (0, h), (0, y2), (xl, yl), (0, y1)]


def _yuvarla_kose(noktalar, r: float, kose_say: int = 8) -> List[Tuple[float, float]]:
    """Dikdörtgen köşelerini r yarıçaplı yayla yaklaşıklar (yuvarlak köşeli türler için; köşe başına 8 nokta)."""
    import math
    if r <= 0:
        return list(noktalar)
    xs = [p[0] for p in noktalar]
    ys = [p[1] for p in noktalar]
    w, h = max(xs), max(ys)
    sonuc = []
    for x, y in noktalar:
        kose = (x in (0, w)) and (y in (0, h))
        if not kose:
            sonuc.append((x, y))
            continue
        cx = r if x == 0 else w - r
        cy = r if y == 0 else h - r
        bas = {(0, 0): 180, (w, 0): 270, (w, h): 0, (0, h): 90}[(x, y)]
        for i in range(kose_say + 1):
            t = math.radians(bas + 90 * i / kose_say)
            sonuc.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    return sonuc


def geometri(tur: str, ayarlar, w: float, h: float):
    """Şeklin yolu (kutunun sol üstüne göre, piksel): `[("cokgen", noktalar) | ("elips", (x, y, w, h)), …]`."""
    a = dict(ayarlar)
    if tur == "ellipse":
        return [("elips", (0.0, 0.0, w, h))]
    if tur in ("wedgeRectCallout", "wedgeRoundRectCallout"):
        noktalar = _kutu_belirtme(tur, a, w, h)
        if tur == "wedgeRoundRectCallout":
            noktalar = _yuvarla_kose(noktalar, min(w, h) * _ayar(a, tur, "adj3") / 100000)
        return [("cokgen", noktalar)]
    if tur == "wedgeEllipseCallout":
        import math
        ux, uy = belirtme_ucu(tur, ayarlar, w, h)
        aci = math.atan2((uy - h / 2) / max(h, 1), (ux - w / 2) / max(w, 1))
        noktalar = []
        yarim = math.radians(11)                       # ok tabanı elipste ±11°
        for i in range(73):
            t = aci + yarim + (2 * math.pi - 2 * yarim) * i / 72
            noktalar.append((w / 2 + w / 2 * math.cos(t), h / 2 + h / 2 * math.sin(t)))
        noktalar.append((ux, uy))
        return [("cokgen", noktalar)]
    kutu = [(0.0, 0.0), (w, 0.0), (w, h), (0.0, h)]
    if tur == "roundRect":
        return [("cokgen", _yuvarla_kose(kutu, min(w, h) * _ayar(a, tur, "adj") / 100000))]
    return [("cokgen", kutu)]


def tasma(sekil: "Sekil", w: Optional[float] = None, h: Optional[float] = None) -> Tuple[int, int, int, int]:
    """Yolun kutu dışına taşması (sol, üst, sağ, alt; piksel, ≥ 0): belirtme çizgisinin ucu kutunun dışındadır."""
    w = sekil.boyut[0] if w is None else w
    h = sekil.boyut[1] if h is None else h
    xs, ys = [0.0, w], [0.0, h]
    for tur, veri in geometri(sekil.tur, sekil.ayarlar, w, h):
        if tur == "cokgen":
            xs += [p[0] for p in veri]
            ys += [p[1] for p in veri]
    import math
    return (math.ceil(max(0.0, -min(xs))), math.ceil(max(0.0, -min(ys))),
            math.ceil(max(0.0, max(xs) - w)), math.ceil(max(0.0, max(ys) - h)))

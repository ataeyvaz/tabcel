"""Excel ölçü birimleri ⇄ piksel (100% yakınlaştırma). Qt yok.

Sütun genişliği Excel'de "karakter" (Calibri 11'de bir rakamın genişliği ≈ 7 px, +5 px dolgu):
8,43 karakter ≈ 64 px. Satır yüksekliği punto: 15 pt = 20 px (96 dpi → 1 pt = 4/3 px).
Birebir değil, yaklaşık dönüşümdür; .xlsx G/Ç'de (Faz 4) kesin değerler sınanacak.
"""

SUTUN_PX_KARAKTER = 7
SUTUN_DOLGU_PX = 5
MIN_GENISLIK_PX = 3
MAX_GENISLIK_PX = 1790       # ≈ 255 karakter
MIN_YUKSEKLIK_PX = 3
MAX_YUKSEKLIK_PX = 545       # ≈ 409 pt


def karakter_px(karakter: float) -> int:
    return round(karakter * SUTUN_PX_KARAKTER + SUTUN_DOLGU_PX)


def px_karakter(px: float) -> float:
    return round((px - SUTUN_DOLGU_PX) / SUTUN_PX_KARAKTER, 2)


def dosya_genisligi_px(genislik: float) -> int:
    """Dosyadaki sütun genişliği (`<col width>`, `defaultColWidth`, .xls COLINFO/256; 5 px dolgu DAHİL karakter) → px,
    Excel'in formülüyle (ECMA-376 §18.3.1.13, en geniş rakam 7 px): px = ⌊(256·w + ⌊128/7⌋) / 256 · 7⌋.
    Ör. 9,140625 → 64, 8,85546875 → 62. (`karakter_px` arayüzdeki dolgu HARİÇ karakterdir: 8,43 → 64.)"""
    return int((256 * genislik + 128 // SUTUN_PX_KARAKTER) / 256 * SUTUN_PX_KARAKTER)


def px_dosya_genisligi(px: float) -> float:
    """`dosya_genisligi_px`in tersi: Excel'de tam `px` piksel görünen `<col width>` değeri; Excel'in yazdığı gibi
    1/256 karaktere aşağı kırpılır (64 px → 9,140625)."""
    return int(px * 256 / SUTUN_PX_KARAKTER) / 256


def punto_px(punto: float) -> int:
    return round(punto * 4 / 3)


def px_punto(px: float) -> float:
    return round(px * 3 / 4, 2)


def genislik_sinirla(px: float) -> int:
    return int(min(max(round(px), MIN_GENISLIK_PX), MAX_GENISLIK_PX))


def yukseklik_sinirla(px: float) -> int:
    return int(min(max(round(px), MIN_YUKSEKLIK_PX), MAX_YUKSEKLIK_PX))

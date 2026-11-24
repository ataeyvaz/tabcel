"""Pencere açmadan çalışma kitabını PDF'e çevirme (Eagle Office içi kullanım: EaglePDF "Excel → PDF" bunu çağırır).

    Tabcel.exe --pdf-yap <kaynak.xlsx|.xlsm|.xls|.ods> <hedef.pdf>

Tüm sayfalar, Tabcel'in "PDF Olarak Dışa Aktar (tüm sayfalar)" çıktısıyla aynı düzende yazılır. Hiçbir pencere gösterilmez,
soru sorulmaz (parolalı dosya dönüştürülmez), son kullanılanlar listesine eklenmez, kaynak dosya değişmez. Ağ yok.
Çıkış kodları: 0 tamam · 2 kullanım hatası · 3 dosya açılamadı · 4 parolalı dosya · 5 yazdırılacak içerik yok · 6 PDF yazılamadı.
"""
from __future__ import annotations

import os
import sys

TAMAM, KULLANIM, ACILAMADI, PAROLALI, BOS, YAZILAMADI = 0, 2, 3, 4, 5, 6


def _hata(ileti: str) -> None:
    if sys.stderr is not None:                       # paketli (pencereli) exe'de stderr yok
        try:
            print(ileti, file=sys.stderr)
        except Exception:  # noqa: BLE001
            pass


def kitap_oku(yol: str):
    """(kitap, rapor); soru sormaz. Parolalıysa `sifreleme.YanlisParola` yerine PermissionError verir."""
    from ..io import ods_io, sifreleme, xls_io, xlsx_io
    uzanti = os.path.splitext(yol)[1].lower()
    if uzanti == ".xls":
        return xls_io.ac(yol)
    if uzanti == ".ods":
        return ods_io.ac(yol)
    if uzanti == ".csv":                              # CSV ayırıcı/kodlama sorusu ister: bu yolla dönüştürülmez
        raise ValueError("CSV dosyası bu yolla dönüştürülemez")
    if sifreleme.sifreli_mi(yol):
        raise PermissionError("parolalı dosya")
    return xlsx_io.ac(yol)


def pdf_yap(kaynak: str, hedef: str) -> int:
    """QApplication kurulmuş olmalı. Çıkış kodunu döndürür."""
    from ..io.xlsx_io import XlsxHatasi
    from . import yazdir
    from .window import Pencere
    if not os.path.isfile(kaynak):
        _hata(f"Dosya bulunamadı: {kaynak}")
        return ACILAMADI
    try:
        kitap, _rapor = kitap_oku(kaynak)
    except PermissionError:
        _hata("Dosya parolayla korunuyor.")
        return PAROLALI
    except (XlsxHatasi, ValueError, OSError) as e:
        _hata(f"Dosya açılamadı: {e}")
        return ACILAMADI
    except Exception as e:  # noqa: BLE001 — bozuk dosya her türlü hata verebilir; süreç sessizce düşmesin
        _hata(f"Dosya açılamadı: {type(e).__name__}: {e}")
        return ACILAMADI
    p = Pencere(kitap)                                # gösterilmez
    try:
        ok = yazdir.pdf_yaz(p._yazdirilacak(tum=True), hedef)
    except OSError as e:
        _hata(f"PDF yazılamadı: {e}")
        return YAZILAMADI
    if not ok:
        _hata("Yazdırılacak bir şey yok: sayfalar boş.")
        return BOS
    return TAMAM


def calistir(argv: list[str]) -> int:
    """`main.py` çağırır: argv = ['--pdf-yap', kaynak, hedef]."""
    if len(argv) != 3:
        _hata("Kullanım: Tabcel --pdf-yap <kaynak> <hedef.pdf>")
        return KULLANIM
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([sys.argv[0]])
    from .. import APP_NAME
    app.setApplicationName(APP_NAME)
    return pdf_yap(os.path.abspath(argv[1]), os.path.abspath(argv[2]))

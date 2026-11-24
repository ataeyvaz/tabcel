"""Tabcel'in Eagle köprüsü bağlantıları (ortak modül: `eagle_kopru.py`, tek kaynağı eagle-office/kopru).

Gelen istekler (köprü sunucusu, `kur()`):
- `ekle` + `tur=resim`: resim, en son kullanılan Tabcel penceresinin etkin hücresine eklenir (TEK geri al adımı). Tabcel kapalıysa
  köprü onu başlatır; yeni boş kitaba eklenir. (K2: EagleViewer → "Tabcel'e Gönder")
- `ac`: dosya yeni pencerede açılır.

Giden komutlar (Dosya menüsü ve Ctrl+Shift+P komut çubuğu):
- K3 "PDF Olarak EaglePDF'te Aç": kitap köprünün geçici klasörüne PDF yazılır, EaglePDF'te açılır.
- K4 "Seçimi Sözcük'e Gönder": seçili aralık biçimiyle (yazı tipi, renk, dolgu, hizalama) HTML tablo olarak Sözcük'teki açık
  belgenin imleç konumuna eklenir.
- K1 "EagleViewer'da Düzenle": resim sağ tık menüsünde (`grid_nesne_etkilesim.resim_eagleviewer_duzenle`).
"""
from __future__ import annotations

import os
import weakref
from typing import Optional

from PySide6.QtWidgets import QApplication

from . import eagle_kopru as kopru

_sunucu: Optional[kopru.KopruSunucu] = None
_son_pencere = None   # weakref.ref(Pencere)


def _pencere_bul(w):
    from .window import Pencere
    while w is not None and not isinstance(w, Pencere):
        w = w.parentWidget() if hasattr(w, "parentWidget") else None
    return w


def _odak_degisti(_eski, yeni):
    global _son_pencere
    p = _pencere_bul(yeni.window()) if yeni is not None else None
    if p is not None:
        _son_pencere = weakref.ref(p)


def hedef_pencere(olustur: bool = True):
    """İçeriğin gideceği pencere: en son odaklanılan, yoksa açık herhangi biri, yoksa (olustur) yeni boş kitap."""
    from .dosya_islemleri import DosyaIslemleri
    from .window import Pencere
    from ..model.sayfa import CalismaKitabi
    p = _son_pencere() if _son_pencere is not None else None
    if p is None or not p.isVisible():
        acik = [x for x in list(DosyaIslemleri._acik_pencereler) if x.isVisible()]
        p = acik[-1] if acik else None
    if p is None and olustur:
        p = Pencere(CalismaKitabi())
        DosyaIslemleri._tutulan.append(p)
        p.show()
    return p


def _one_getir(p) -> None:
    if p.isMinimized():
        p.showNormal()
    p.raise_()
    p.activateWindow()


def isle(mesaj: dict):
    """Köprü isteği → (tamam, ileti)."""
    if mesaj["komut"] == "ac":
        p = hedef_pencere()
        yeni = p.dosya_ac(mesaj["dosya"])
        if yeni is None:
            return False, "Dosya açılamadı."
        _one_getir(yeni)
        return True, "Dosya açıldı."
    if mesaj["komut"] == "ekle" and mesaj.get("tur") == "resim":
        from ..model.grafik import Konum
        from ..model.resim_yukle import resim_olustur, resim_yukle
        p = hedef_pencere()
        g = p.izgara()
        try:
            veri = resim_yukle(mesaj["dosya"]).veri
            r = resim_olustur(veri, konum=Konum(g._aktif[0], g._aktif[1]),
                              ad=os.path.splitext(mesaj.get("dosya_adi") or os.path.basename(mesaj["dosya"]))[0])
        except (ValueError, OSError) as hata:
            return False, f"Resim eklenemedi: {hata}"
        g.nesne_ekle(r)
        _one_getir(p)
        p.statusBar().showMessage(f"Resim eklendi (kaynak: {mesaj.get('kaynak') or 'başka bir uygulama'}). "
                                  "Geri Al ile kaldırabilirsiniz.", 8000)
        return True, f"Resim Tabcel'e eklendi ({p.belge_adi})."
    return False, "Tabcel bu isteği desteklemiyor."


def kur() -> Optional[kopru.KopruSunucu]:
    """Uygulama açılışında (QApplication kurulduktan sonra) çağrılır. İkinci Tabcel süreci kanalı dinlemez."""
    global _sunucu
    app = QApplication.instance()
    app.focusChanged.connect(_odak_degisti)
    kopru.eski_gecicileri_temizle()
    s = kopru.KopruSunucu(kopru.TABCEL, isle, parent=app)
    if s.baslat():
        _sunucu = s
    return _sunucu


# ------------------------------------------------------------------ giden komutlar
def pdf_eaglepdf_ac(p) -> bool:
    """K3: kitabın tüm sayfalarını PDF olarak yazar ve EaglePDF'te açar."""
    from . import yazdir
    if not kopru.kurulu_mu(kopru.EAGLEPDF):
        p._uyari("EaglePDF bu bilgisayarda bulunamadı (Eagle Office kurulumundan eklenebilir).")
        return False
    yol = kopru.gecici_dosya(os.path.splitext(p.belge_adi or "Kitap")[0] + ".pdf")
    try:
        if not yazdir.pdf_yaz(p._yazdirilacak(True), str(yol)):
            p._yazdirilacak_yok()
            return False
    except OSError as hata:
        p._uyari(f"PDF yazılamadı: {hata}")
        return False
    if not kopru.ac(kopru.EAGLEPDF, yol):
        p._uyari("EaglePDF başlatılamadı.")
        return False
    p.statusBar().showMessage("PDF EaglePDF'te açılıyor… (kalıcı kopya için orada Farklı Kaydet'i kullanın)", 8000)
    return True


def secim_html(g) -> Optional[str]:
    """Izgaranın seçili aralığı → Sözcük'e uygun HTML tablo (ekranda görünen metinler + temel biçim)."""
    from ..model import pano
    if g._ekler:
        return None
    ar = pano.pano_araligi(g.sayfa, g.secim)
    veri = pano.pano_verisi_al(g.sayfa, ar)
    satirlar = pano.gorunen_satirlar(veri)
    if not any(any(h.strip() for h in s) for s in satirlar):
        return None
    tablo = pano.html_yaz(satirlar, veri.stiller)
    tablo = tablo.replace("<table>", '<table border="1" cellspacing="0" cellpadding="4" '
                                     'style="border-collapse:collapse">', 1)
    return f"<html><head><meta charset=\"utf-8\"></head><body>{tablo}</body></html>"


def secimi_sozcuke_gonder(p) -> bool:
    """K4: seçili aralığı Sözcük'teki açık belgeye tablo olarak ekletir (Sözcük kapalıysa açılır)."""
    if not kopru.kurulu_mu(kopru.SOZCUK):
        p._uyari("Sözcük bu bilgisayarda bulunamadı (Eagle Office kurulumundan eklenebilir).")
        return False
    html = secim_html(p.izgara())
    if html is None:
        p._uyari("Gönderilecek bir şey yok: dolu hücreler içeren tek bir aralık seçin.")
        return False
    yol = kopru.gecici_dosya("tablo.html")
    yol.write_text(html, encoding="utf-8")
    p.statusBar().showMessage("Tablo Sözcük'e gönderiliyor…", 8000)

    def bitti(sonuc, pr=weakref.ref(p)):
        pen = pr()
        if pen is None:
            return
        if sonuc["tamam"]:
            pen.statusBar().showMessage(sonuc["ileti"] or "Tablo Sözcük'e eklendi.", 8000)
        else:
            pen._uyari(sonuc["ileti"] or "Tablo Sözcük'e gönderilemedi.")
    kopru.ekle_gonder(kopru.SOZCUK, "html", yol, "Tabcel", bitti)
    return True


def paket_komutlari(p) -> list:
    """Komut çubuğundaki Eagle Office komutları (yalnızca kurulu uygulamalar)."""
    sonuc = []
    if kopru.kurulu_mu(kopru.EAGLEPDF):
        sonuc.append(("PDF Olarak EaglePDF'te Aç", lambda: pdf_eaglepdf_ac(p)))
    if kopru.kurulu_mu(kopru.SOZCUK):
        sonuc.append(("Seçimi Sözcük'e Gönder (tablo)", lambda: secimi_sozcuke_gonder(p)))
    g = p.izgara()
    n = g.sayfa.nesne(g._secili_nesne) if g._secili_nesne is not None else None
    if n is not None and kopru.kurulu_mu(kopru.EAGLEVIEWER) and type(n).__name__ == "Resim" and not n.kaynak:
        sonuc.append(("Seçili Resmi EagleViewer'da Düzenle", lambda k=n.kimlik: g.resim_eagleviewer_duzenle(k)))
    return sonuc


def menu_doldur(p, menu) -> None:
    """Dosya menüsüne Eagle Office komutları (eylem kataloğunda `dosya.eagle_*`); kurulu olmayan uygulama soluk."""
    menu.addSeparator()
    e_pdf = menu.addAction("PDF Olarak EaglePDF'te Aç", lambda: pdf_eaglepdf_ac(p))
    e_soz = menu.addAction("Seçimi Sözcük'e Gönder (tablo)", lambda: secimi_sozcuke_gonder(p))
    e_kc = menu.addAction("Komut Çubuğu…	Ctrl+Shift+P", lambda: komut_cubugu(p))
    p.eylemler.update({"dosya.eagle_pdf": e_pdf, "dosya.eagle_sozcuk": e_soz, "dosya.eagle_komut": e_kc})

    def hazirla():
        e_pdf.setEnabled(kopru.kurulu_mu(kopru.EAGLEPDF))
        e_soz.setEnabled(kopru.kurulu_mu(kopru.SOZCUK))
    menu.aboutToShow.connect(hazirla)
    hazirla()


def komut_cubugu(p):
    return kopru.komut_cubugu_ac(p, paket_komutlari(p))


def kisayol_kur(p) -> None:
    """Ctrl+Shift+P: Tabcel kuralı gereği eyleme değil ayrı QShortcut'a konur (eylem kataloğunda kısayol yok)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeySequence, QShortcut
    k = QShortcut(QKeySequence("Ctrl+Shift+P"), p)
    k.setContext(Qt.WindowShortcut)
    k.activated.connect(lambda: komut_cubugu(p))
    p.komut_cubugu_kisayolu = k

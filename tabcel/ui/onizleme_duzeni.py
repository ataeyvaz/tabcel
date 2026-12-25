"""Yazdırma önizlemesindeki Sayfa Yapısı çubuğunun Tabcel bağlantısı (ortak `sayfa_duzeni_cubugu.py`).

Etkin sayfanın `SayfaYapisi`nı değiştirir: yön, kâğıt, kenar boşlukları (Excel'in Normal/Geniş/Dar hazırları) ve
ölçekleme (Excel'in "Ölçeklendirme yok / Sayfayı tek sayfaya sığdır / Tüm sütunları… / Tüm satırları…"). Her
değişiklik `pencere.sayfa_yapisi_degistir` ile yapılır: geri alınabilir, şeritteki Sayfa Düzeni ile aynı yol.
Taşma: sütunlar birden çok sayfa genişliğine bölünüyorsa (el ile sütun sonu dışında) uyarı verir.
"""
from ..model.sayfa_yapisi import KAGITLAR, KENAR_HAZIR

KENAR_ADLARI = (("normal", "Normal"), ("genis", "Geniş"), ("dar", "Dar"))
OLCEKLER = (("yok", "Ölçeklendirme yok"), ("sayfa", "Sayfayı tek sayfaya sığdır"),
            ("sutun", "Tüm sütunları tek sayfaya sığdır"), ("satir", "Tüm satırları tek sayfaya sığdır"),
            ("o90", "%90"), ("o75", "%75"), ("o50", "%50"))


def _cm(v):
    return f"{v:g}".replace(".", ",")


class TabcelDuzeni:
    def __init__(self, pencere):
        self.pencere = pencere
        self.secenekler = {
            "yon": [("Dikey", "dikey"), ("Yatay", "yatay")],
            "kagit": [(f"{ad}  ({_cm(g)} × {_cm(y)} cm)", ad) for ad, (g, y) in KAGITLAR.items()],
            "kenar": [(f"{metin}  (üst/alt {_cm(KENAR_HAZIR[k][0])}, sol/sağ {_cm(KENAR_HAZIR[k][2])} cm)", k)
                      for k, metin in KENAR_ADLARI],
            "olcek": [(metin, k) for k, metin in OLCEKLER],
        }

    def _yapi(self):
        return self.pencere.izgara().sayfa.sayfa_yapisi

    def durum(self):
        y = self._yapi()
        kenar = next((k for k, v in KENAR_HAZIR.items()
                      if all(abs(a - b) < 0.005 for a, b in zip((y.ust, y.alt, y.sol, y.sag), v))), None)
        if y.sigdir_genislik and y.sigdir_yukseklik:
            olcek = "sayfa"
        elif y.sigdir_genislik:
            olcek = "sutun"
        elif y.sigdir_yukseklik:
            olcek = "satir"
        elif y.olcek == 100:
            olcek = "yok"
        else:
            olcek = f"o{y.olcek}"
        return {"yon": y.yon, "kagit": y.kagit, "kenar": kenar, "olcek": olcek}

    def uygula(self, ad, anahtar):
        if ad in ("yon", "kagit"):
            return self.pencere.sayfa_yapisi_degistir(**{ad: anahtar})
        if ad == "kenar":
            u, a, so, sa = KENAR_HAZIR[anahtar]
            return self.pencere.sayfa_yapisi_degistir(ust=u, alt=a, sol=so, sag=sa)
        if ad == "olcek":
            sig = {"yok": (False, False), "sayfa": (True, True), "sutun": (True, False), "satir": (False, True)}
            if anahtar in sig:
                g, y = sig[anahtar]
                alanlar = dict(sigdir_genislik=g, sigdir_yukseklik=y)
                if anahtar == "yok":
                    alanlar["olcek"] = 100
            else:
                alanlar = dict(olcek=int(anahtar[1:]), sigdir_genislik=False, sigdir_yukseklik=False)
            return self.pencere.sayfa_yapisi_degistir(**alanlar)
        return False

    def pencere_ac(self):
        return self.pencere.sayfa_yapisi_ac()

    def tasma(self):
        """Sütunlar el ile sütun sonlarından fazla sayfa genişliğine bölünüyorsa uyarı metni; yoksa None."""
        from .yazdir import SayfaCizici
        g = self.pencere.izgara()
        try:
            dilimler = SayfaCizici(g.sayfa, g.yazdirma_yuksekligi, g.font()).dilimler()
        except Exception:
            return None
        gruplar = len({d.sutunlar for d in dilimler})
        y = g.sayfa.sayfa_yapisi
        if gruplar > len(y.sutun_kesmeleri) + 1:
            return (f"Sütunlar {gruplar} sayfa genişliğine bölünüyor (sağa taşıyor): Yön → Yatay ya da "
                    "Ölçekleme → Tüm sütunları tek sayfaya sığdır deneyin.")
        return None

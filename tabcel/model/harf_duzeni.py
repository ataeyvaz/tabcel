"""Hücre metinlerinde büyük/küçük harf düzeni ve cümle başı denetimi (Giriş → Yazı Tipi → Aa). Qt yok.

Kurallar Eagle Office'in ortak modülünde: `tabcel/harf_kurallari.py` (tek kaynak eagle-office/kopru; kopyada
değişiklik yapma). Dönüşüm uzunluğu değiştirmediği için hücre içi zengin metin (parça parça biçim, T12d) korunur:
yeni metin parçalara aynı uzunluklarla bölünür.

- Yalnız sabit METİN hücreleri değişir; formüller, sayılar, tarihler, mantıksal değerler ve taşma hücreleri
  (dinamik dizi) atlanır. Excel'de bu komut yok (Word'ün Büyük/Küçük Harf Değiştir'i) — Tabcel'e özel.
- Cümle başı denetimi: hücrede nokta/ünlem/soru işaretinden sonra küçük kalan harfler. Hücrenin İLK harfi yalnız
  hücrede birden çok cümle varsa ve "emin değil" olarak sayılır (tabloda "adet", "kg" gibi küçük harfle başlayan tek
  sözcüklü hücreler olağandır).
"""

from dataclasses import replace
from typing import Dict, Iterable, List, Optional, Tuple

from .. import harf_kurallari as hk
from .adres import Aralik, aralik_icinde
from .komutlar import HucrelerDegis
from .sayfa import Hucre, Sayfa, TasmaHucre

Anahtar = Tuple[int, int]


def _metin_hucreleri(sayfa: Sayfa, araliklar: Optional[Iterable[Aralik]]):
    araliklar = list(araliklar) if araliklar is not None else None
    for r, c, h in sayfa.dolu_hucreler():
        if type(h) is TasmaHucre or h.formul is not None or not isinstance(h.deger, str) or not h.deger:
            continue
        if araliklar is not None and not any(aralik_icinde(a, r, c) for a in araliklar):
            continue
        yield r, c, h


def _parcalara_bol(parcalar: tuple, metin: str) -> tuple:
    yeni, i = [], 0
    for p in parcalar:
        yeni.append(replace(p, metin=metin[i:i + len(p.metin)]))
        i += len(p.metin)
    return tuple(yeni)


class HarfDuzeniDegis:
    """Hücre metinlerini ve zengin metin parçalarını tek adımda değiştirir (geri alınabilir)."""

    def __init__(self, sayfa: Sayfa, hucreler: Dict[Anahtar, Hucre], zengin: Dict[Anahtar, tuple]):
        self.sayfa = sayfa
        self.hucre_komutu = HucrelerDegis(sayfa, hucreler)
        self.zengin = dict(zengin)
        self.eski_zengin: Dict[Anahtar, Optional[tuple]] = {}

    def _zengin_yaz(self, degerler: Dict[Anahtar, Optional[tuple]]) -> None:
        for k, z in degerler.items():
            if z is None:
                self.sayfa.zengin.pop(k, None)
            else:
                self.sayfa.zengin[k] = z

    def yap(self) -> None:
        self.eski_zengin = {k: self.sayfa.zengin.get(k) for k in self.zengin}
        self._zengin_yaz(self.zengin)                  # önce parçalar: hücre olayıyla çizim yeni parçaları görür
        self.hucre_komutu.yap()

    def geri_al(self) -> None:
        self._zengin_yaz(self.eski_zengin)
        self.hucre_komutu.geri_al()

    def bos_mu(self) -> bool:
        return not self.hucre_komutu.yeni


def harf_plani(sayfa: Sayfa, araliklar: Optional[Iterable[Aralik]], kip: str) -> HarfDuzeniDegis:
    """`araliklar` (None = tüm sayfa) içindeki metin hücrelerini `kip`e göre dönüştüren komut."""
    hucreler, zengin = {}, {}
    for r, c, h in _metin_hucreleri(sayfa, araliklar):
        yeni = hk.transform(h.deger, kip)
        if yeni == h.deger:
            continue
        hucreler[(r, c)] = Hucre(yeni)
        z = sayfa.zengin_metin(r, c)
        if z:
            zengin[(r, c)] = _parcalara_bol(z, yeni)
    return HarfDuzeniDegis(sayfa, hucreler, zengin)


def dongu_kipi(sayfa: Sayfa, araliklar: Optional[Iterable[Aralik]]) -> str:
    """Seçimdeki metinlerin birleşimine göre döngünün sıradaki kipi (küçük → BÜYÜK → Her Sözcük)."""
    return hk.cycle_mode(" ".join(h.deger for _, _, h in _metin_hucreleri(sayfa, araliklar)))


def cumle_baslari(sayfa: Sayfa, araliklar: Optional[Iterable[Aralik]]) -> List[Tuple[Anahtar, int, str, str]]:
    """Cümle başında küçük kalan harfler: [((satır, sütun), konum, bağlam, tür)]; tür 'kesin' ya da 'belirsiz'."""
    bulunan = []
    for r, c, h in _metin_hucreleri(sayfa, araliklar):
        metin = h.deger
        cumle_sayisi = len(hk.sentence_bounds(metin))
        for konum, tur in hk.lowercase_sentence_starts(metin):
            if tur == "paragraf":                     # hücre (ya da Alt+Enter satırı) başı
                if cumle_sayisi < 2:
                    continue                          # tek cümlelik/tek sözcüklü hücre: küçük harf olağan
                tur = "belirsiz"
            bulunan.append(((r, c), konum, hk.context(metin, konum), tur))
    return bulunan


def cumle_baslari_plani(sayfa: Sayfa, secilenler: Iterable[Tuple[Anahtar, int]]) -> HarfDuzeniDegis:
    """Seçilen (hücre, konum) harflerini büyüten komut (hücre bu arada değiştiyse o harf atlanır)."""
    konumlar: Dict[Anahtar, List[int]] = {}
    for anahtar, konum in secilenler:
        konumlar.setdefault(anahtar, []).append(konum)
    hucreler, zengin = {}, {}
    for (r, c), liste in konumlar.items():
        h = sayfa.hucre(r, c)
        if h is None or h.formul is not None or not isinstance(h.deger, str):
            continue
        harfler = list(h.deger)
        for k in liste:
            if k < len(harfler) and harfler[k].islower():
                harfler[k] = hk.upper_char(harfler[k])
        yeni = "".join(harfler)
        if yeni == h.deger:
            continue
        hucreler[(r, c)] = Hucre(yeni)
        z = sayfa.zengin_metin(r, c)
        if z:
            zengin[(r, c)] = _parcalara_bol(z, yeni)
    return HarfDuzeniDegis(sayfa, hucreler, zengin)

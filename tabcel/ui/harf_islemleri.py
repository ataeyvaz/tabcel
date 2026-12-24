"""Büyük/küçük harf düzeni arayüzü (Giriş → Yazı Tipi → Aa; Gözden Geçir → Cümle Başları).

Mantık `model/harf_duzeni.py`'de (Qt'siz); burası menü, pencereler ve ızgaraya uygulama. Hücre düzenlenirken
(satır içi düzenleyici açıkken) dönüşüm düzenleyicideki seçili metne (seçim yoksa tümüne) uygulanır.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QDialogButtonBox, QGroupBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QRadioButton, QVBoxLayout,
)

from .. import APP_NAME
from .. import harf_kurallari as hk
from ..model import harf_duzeni as hd
from ..model.adres import hucre_yaz

SECIM, SAYFA = "secim", "sayfa"


def _izgara(pencere):
    return pencere.izgara()


def _duzenleyicide(g, kip) -> bool:
    """Hücre düzenleniyorsa düzenleyicideki metne uygular (formül hariç); uygulandıysa True."""
    e = getattr(g, "_duzenleyici", None)
    if e is None or not e.isVisible():
        return False
    metin = e.text()
    if metin.startswith("="):
        return True                                   # formül yazarken dokunma
    if e.hasSelection():
        bas = e.selectionStart()
        son = bas + len(e.selectedText())
    else:
        bas, son = 0, len(metin)
    if kip == "dongu":
        kip = hk.cycle_mode(metin[bas:son])
    yeni = hk.transform(metin, kip)                   # bağlam (cümle/sözcük başı) tüm metinden
    e.setSelection(bas, son - bas)
    e.insert(yeni[bas:son])
    e.setSelection(bas, son - bas)
    return True


def uygula(pencere, kip, kapsam=SECIM) -> int:
    """Seçili hücrelere (ya da tüm sayfaya) uygular; değişen hücre sayısını döndürür."""
    g = _izgara(pencere)
    if kapsam == SECIM and _duzenleyicide(g, kip):
        return 0
    araliklar = None if kapsam == SAYFA else g.secimler
    if kip == "dongu":
        kip = hd.dongu_kipi(g.sayfa, araliklar)
    komut = hd.harf_plani(g.sayfa, araliklar, kip)
    if komut.bos_mu():
        pencere.statusBar().showMessage("Değiştirilecek metin yok (yalnız metin hücreleri değişir; formül ve "
                                        "sayılara dokunulmaz).", 5000)
        return 0
    g.yigin.calistir(komut)
    g._guncelle()
    n = len(komut.hucre_komutu.yeni)
    pencere.statusBar().showMessage(f"{n} hücrenin harf düzeni değiştirildi (geri almak için Ctrl+Z).", 5000)
    return n


class HarfDuzeniPenceresi(QDialog):
    def __init__(self, ust, kip=hk.CUMLE, kapsam=SECIM):
        super().__init__(ust)
        self.setWindowTitle("Büyük/Küçük Harf")
        duzen = QVBoxLayout(self)
        self.kip_grubu, self.kapsam_grubu = QButtonGroup(self), QButtonGroup(self)
        kapsamlar = [(SECIM, "Seçili hücreler"), (SAYFA, "Tüm sayfa")]
        for baslik, ogeler, grup, gecerli in (("Dönüştür", hk.MODES, self.kip_grubu, kip),
                                              ("Nereye uygulansın", kapsamlar, self.kapsam_grubu, kapsam)):
            kutu = QGroupBox(baslik)
            sutun = QVBoxLayout(kutu)
            for anahtar, metin in ogeler:
                r = QRadioButton(metin)
                r.setProperty("anahtar", anahtar)
                r.setChecked(anahtar == gecerli)
                grup.addButton(r)
                sutun.addWidget(r)
            duzen.addWidget(kutu)
        not_ = QLabel("Yalnız metin hücreleri değişir; formüllere, sayılara ve tarihlere dokunulmaz.")
        not_.setStyleSheet("color: #605E5C;")
        not_.setWordWrap(True)
        duzen.addWidget(not_)
        dugmeler = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        dugmeler.button(QDialogButtonBox.Ok).setText("Uygula")
        dugmeler.button(QDialogButtonBox.Cancel).setText("İptal")
        dugmeler.accepted.connect(self.accept)
        dugmeler.rejected.connect(self.reject)
        duzen.addWidget(dugmeler)

    def degerler(self):
        return (self.kip_grubu.checkedButton().property("anahtar"),
                self.kapsam_grubu.checkedButton().property("anahtar"))


def pencere_ac(pencere) -> None:
    ayar = getattr(pencere, "ayarlar", None)
    kip = ayar.value("harf_kipi", hk.CUMLE) if ayar is not None else hk.CUMLE
    kapsam = ayar.value("harf_kapsami", SECIM) if ayar is not None else SECIM
    d = HarfDuzeniPenceresi(pencere, kip, kapsam)
    if d.exec() != QDialog.Accepted:
        return
    kip, kapsam = d.degerler()
    if ayar is not None:
        ayar.setValue("harf_kipi", kip)
        ayar.setValue("harf_kapsami", kapsam)
    uygula(pencere, kip, kapsam)


class CumleBaslariPenceresi(QDialog):
    """Cümle başında küçük kalan harfleri hücre adresiyle listeler; işaretliler tek adımda büyütülür."""

    def __init__(self, ust, bulunan, nerede):
        super().__init__(ust)
        self.bulunan = bulunan
        self.setWindowTitle("Cümle Başlarını Denetle")
        self.resize(640, 440)
        duzen = QVBoxLayout(self)
        duzen.addWidget(QLabel(
            f"{nerede}: cümle başında küçük harfle başlayan <b>{len(bulunan)}</b> yer bulundu. İşaretli olanlar "
            "büyük harfe çevrilir.<br><span style='color:#605E5C'>Emin olunamayanlar (üç nokta sonrası, çok "
            "cümleli hücrenin ilk harfi) işaretsiz gelir. Tek sözcüklü ya da tek cümlelik hücrelerin ilk harfine "
            "bakılmaz.</span>", wordWrap=True))
        self.liste = QListWidget()
        for (r, c), _, baglam, tur in bulunan:
            oge = QListWidgetItem(f"{hucre_yaz(r, c)}:  {baglam}" + ("   (emin değil)" if tur == "belirsiz" else ""))
            oge.setFlags(oge.flags() | Qt.ItemIsUserCheckable)
            oge.setCheckState(Qt.Checked if tur == "kesin" else Qt.Unchecked)
            self.liste.addItem(oge)
        duzen.addWidget(self.liste, 1)
        satir = QHBoxLayout()
        for metin, durum in (("Tümünü İşaretle", Qt.Checked), ("İşaretleri Kaldır", Qt.Unchecked)):
            d = QPushButton(metin)
            d.setAutoDefault(False)
            d.clicked.connect(lambda _=False, s=durum: self._hepsi(s))
            satir.addWidget(d)
        satir.addStretch()
        self.duzelt = QPushButton("Düzelt")
        self.duzelt.setDefault(True)
        self.duzelt.clicked.connect(self.accept)
        kapat = QPushButton("Kapat")
        kapat.setAutoDefault(False)
        kapat.clicked.connect(self.reject)
        satir.addWidget(self.duzelt)
        satir.addWidget(kapat)
        duzen.addLayout(satir)
        self.liste.itemChanged.connect(self._dugme)
        self._dugme()

    def _hepsi(self, durum):
        for i in range(self.liste.count()):
            self.liste.item(i).setCheckState(durum)

    def _dugme(self, *_):
        n = len(self.secilenler())
        self.duzelt.setText(f"Düzelt ({n})")
        self.duzelt.setEnabled(n > 0)

    def secilenler(self):
        return [(self.bulunan[i][0], self.bulunan[i][1]) for i in range(self.liste.count())
                if self.liste.item(i).checkState() == Qt.Checked]


def cumle_baslarini_denetle(pencere) -> None:
    g = _izgara(pencere)
    tek_hucre = len(g.secimler) == 1 and g.secim.ilk_satir == g.secim.son_satir and \
        g.secim.ilk_sutun == g.secim.son_sutun
    araliklar = None if tek_hucre else g.secimler
    nerede = "Sayfada" if tek_hucre else "Seçili hücrelerde"
    bulunan = hd.cumle_baslari(g.sayfa, araliklar)
    if not bulunan:
        QMessageBox.information(pencere, APP_NAME, f"{nerede} cümle başında küçük kalmış harf bulunamadı.")
        return
    d = CumleBaslariPenceresi(pencere, bulunan, nerede)
    if d.exec() != QDialog.Accepted:
        return
    komut = hd.cumle_baslari_plani(g.sayfa, d.secilenler())
    if komut.bos_mu():
        return
    g.yigin.calistir(komut)
    g._guncelle()
    pencere.statusBar().showMessage(f"{len(d.secilenler())} cümle başı büyük harfe çevrildi "
                                    "(geri almak için Ctrl+Z).", 5000)

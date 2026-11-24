"""Pencere açmadan PDF'e çevirme (`--pdf-yap`, Eagle Office: EaglePDF "Excel → PDF" bunu çağırır)."""
import os
import re
import subprocess
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from tabcel.io import xlsx_io
from tabcel.model.sayfa import CalismaKitabi
from tabcel.ui import pdf_cevir
from tabcel.ui import yazdir as yz
from tabcel.ui.window import Pencere

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _sessiz(app, monkeypatch):
    monkeypatch.setattr(QMessageBox, "critical", lambda *a, **k: QMessageBox.Ok)


def _sayfa_sayisi(yol):
    with open(yol, "rb") as f:
        return len(re.findall(rb"/Type\s*/Page[^s]", f.read()))


@pytest.fixture
def ornek_xlsx(tmp_path, app):
    p = Pencere(CalismaKitabi())
    g = p.izgara()
    for r in range(1, 120):
        g.hucre_gir(r, 1, f"Satır {r} İŞĞÜ")
    yol = str(tmp_path / "örnek kitap.xlsx")
    xlsx_io.kaydet(p.kitap, yol)
    return yol


def test_pdf_yap_gorunur_pencereyle_ayni(ornek_xlsx, tmp_path):
    hedef = str(tmp_path / "çıktı.pdf")
    assert pdf_cevir.pdf_yap(ornek_xlsx, hedef) == pdf_cevir.TAMAM
    # aynı kitap gösterilen pencereden "PDF Olarak Dışa Aktar" → aynı sayfa sayısı
    p = Pencere(xlsx_io.ac(ornek_xlsx)[0])
    p.show()
    elle = str(tmp_path / "elle.pdf")
    assert yz.pdf_yaz(p._yazdirilacak(tum=True), elle)
    assert _sayfa_sayisi(hedef) == _sayfa_sayisi(elle) >= 2


def test_pdf_yap_hatalar(tmp_path, app):
    assert pdf_cevir.pdf_yap(str(tmp_path / "yok.xlsx"), str(tmp_path / "a.pdf")) == pdf_cevir.ACILAMADI
    bozuk = tmp_path / "bozuk.xlsx"
    bozuk.write_bytes(b"bu bir xlsx degil")
    assert pdf_cevir.pdf_yap(str(bozuk), str(tmp_path / "a.pdf")) == pdf_cevir.ACILAMADI
    csv = tmp_path / "a.csv"
    csv.write_text("a;b", encoding="utf-8")
    assert pdf_cevir.pdf_yap(str(csv), str(tmp_path / "a.pdf")) == pdf_cevir.ACILAMADI
    bos = str(tmp_path / "bos.xlsx")
    xlsx_io.kaydet(CalismaKitabi(), bos)
    assert pdf_cevir.pdf_yap(bos, str(tmp_path / "a.pdf")) == pdf_cevir.BOS
    assert not (tmp_path / "a.pdf").exists()
    assert pdf_cevir.calistir(["--pdf-yap", "tek"]) == pdf_cevir.KULLANIM


def test_komut_satiri(ornek_xlsx, tmp_path):
    hedef = tmp_path / "cikti.pdf"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    r = subprocess.run([sys.executable, os.path.join(KOK, "main.py"), "--pdf-yap", ornek_xlsx, str(hedef)],
                       capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 0, r.stderr
    assert _sayfa_sayisi(str(hedef)) >= 2

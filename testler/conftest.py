"""Testler gerçek kullanıcı verisi klasörüne (son dosyalar, kurtarma) yazmasın."""
import os
import tempfile

import pytest

# Oturum geneli yedek: testte açılıp kapatılan pencerelerin otomatik kayıt zamanlayıcıları test BİTTİKTEN sonra da
# çalışabiliyor; o an test başına değişken geri alınmış olur ve yazma gerçek %APPDATA%\Tabcel\recovery'ye giderdi
# (2026-11-21: 17 + 1 "Adsız" kurtarma dosyası birikti). Değişken her zaman geçici bir klasörü göstersin.
os.environ["TABCEL_VERI_KLASORU"] = tempfile.mkdtemp(prefix="tabcel_test_veri_")


@pytest.fixture(autouse=True)
def _veri_klasoru(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("TABCEL_VERI_KLASORU", str(tmp_path_factory.mktemp("veri")))

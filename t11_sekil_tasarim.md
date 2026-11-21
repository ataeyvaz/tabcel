# T11 — Şekiller (belirtme çizgisi), kamera resimleri, resim yapıştır/değiştir

**Tetikleyen (2026-11-21, kullanıcı):** "GABİM RAPOR TASLAĞI.xlsx" Excel'deki gibi açılıp düzenlenebilsin. Dosyanın
"Emsal Krokisi" sayfası bir şablon: uydu/kroki resmi + üstünde **Dikdörtgen Belirtme Çizgisi** şekilleri (`E:1`…`E:4`,
"DEĞERLEME KONUSU TAŞINMAZ"). Kullanıcı her raporda resmi değiştiriyor, kutuları taşıyor.

## 0. Test bulguları (Excel 16 COM ↔ Tabcel 0.1, aynı dosya)
| # | Excel | Tabcel | Neden |
|---|---|---|---|
| 1 | Emsal Krokisi: 1 resim + 5 belirtme çizgisi (`wedgeRectCallout`, yarı saydam beyaz dolgu, 1,75 pt kırmızı çerçeve, kalın kırmızı yazı) | Yalnız resim; şekiller **yok** | Modelde şekil türü yok; openpyxl `xdr:sp` okumaz |
| 2 | — | Açılışta 5 satırlık sarı uyarı ("şekil/SmartArt var; kaydederseniz dosyadan çıkarılır" dahil) | Kaydedilirse şekiller **silinir** |
| 3 | Emsal Uyumlaştırma (B13) ve Natamam (A9): **kamera resmi** (bağlantılı resim, `a14:cameraTool`, EMF) | Görünmüyor ("1 resim okunamadı") | `mc:AlternateContent` içindeki `pic`'i openpyxl atlar; EMF'yi Qt çözemez |
| 4 | Panodan resim yapıştırma (Ctrl+V), Resmi Değiştir | Yok | Ctrl+V yalnız hücre verisi |
| 5 | Üst bilgide logo (`legacyDrawingHF`), dizili açıklama yanıtları | Kaydedince kaybolur | Bu işin kapsamı dışında (ayrı iş) |

Not: Tabcel çökmüyor; "açılış hatası" (2)'deki uyarı şerididir.

## 1. Model — `model/sekil.py` (Qt yok)
- `Sekil` (değişmez, `Resim`/`Grafik` gibi `kimlik`, `konum`, `boyut`, `degistir`, `etiket`): `tur` (DrawingML hazır
  geometri adı `prst`), `ayarlar` (`avLst`: `(("adj1", -88473), …)`), `paragraflar` (`Paragraf` → `MetinParcasi`:
  metin, kalın, italik, altı çizili, renk, pt), `dikey` (ust/orta/alt), `dolgu` (RRGGBB | None) + `dolgu_opaklik`,
  `cizgi` (RRGGBB | None) + `cizgi_kalinlik` (pt), `ad`.
- Liste sırası = z sırası (Faz 6 kuralı); şekiller resim/grafikle aynı `Sayfa.nesneler` listesinde.
- `geometri(tur, ayarlar, w, h)` → çokgen/elips noktaları (Qt'siz; ECMA-376 `presetShapeDefinitions` formülleri).
  İlk sürüm: `rect`, `roundRect`, `ellipse`, `wedgeRectCallout`, `wedgeRoundRectCallout`, `wedgeEllipseCallout`.
  Bilinmeyen `prst`: dikdörtgen çizilir, `tur`/`ayarlar` aynen yazılır (kayıpsız gidiş-dönüş).
- Belirtme çizgisinin ucu kutu dışındadır: `tasma(…)` → (sol, üst, sağ, alt) piksel; çizim ve seçim bunu kullanır.

## 2. .xlsx okuma — `io/xlsx_sekil.py`
- openpyxl'den bağımsız: sayfa → çizim parçası (`worksheets/_rels`) → `xl/drawings/drawingN.xml` ElementTree ile.
- `xdr:sp` → `Sekil` (çapa: two/one/absolute; `spPr` dolgu/çizgi, yoksa `xdr:style` `fillRef/lnRef/fontRef`; tema
  renkleri `schemeClr` + `lumMod/lumOff/shade/tint/alpha`; `txBody`).
- `mc:AlternateContent/mc:Choice` içindeki `xdr:pic` (kamera resmi): medya EMF/WMF ise Pillow (Windows) ile PNG'ye
  çevrilir → `Resim` (anlık görüntü; **canlı bağ korunmaz**, uyarı: "kamera resmi sabit resim olarak açıldı").
- Z sırası: çizimdeki belge sırasına göre `Sayfa.nesneler` yeniden sıralanır (openpyxl önce grafik sonra resim verir).
- Uyarılar: okunan şekil/kamera resmi "kaydederseniz çıkarılır" uyarısından düşer; okunamayan (grup, bağlayıcı,
  SmartArt) için uyarı sürer.

## 3. Çizim — `ui/sekil_boyayici.py` + `grid_nesneler`/`yazdir`
- QPainterPath (geometri listesinden), dolgu opaklığı, çizgi pt → px (yakınlaştırmayla), metin: kenar boşluğu
  (0,1"/0,05"), paragraf hizası, dikey yaslama, kırpma (`vertOverflow="clip"`).
- Izgarada taşma payı kadar büyük pixmap; seçim çerçevesi kutuya göre. Yazdır/PDF aynı boyayıcıyla.

## 4. Etkileşim
- Seç/taşı/boyutlandır/sil/kopyala mevcut nesne altyapısıyla (tür bağımsız).
- Sarı tutamaç: belirtme çizgisinin ucunu sürükle (`adj1/adj2` güncellenir).
- Çift tık: metni düzenle (düz metin; ilk parçanın biçimi korunur).
- Ekle sekmesi → **Şekiller**: Belirtme Çizgisi, Dikdörtgen, Yuvarlak Dikdörtgen, Elips. Sağ tık: Öne Getir / Arkaya Gönder.

## 5. .xlsx yazma
- openpyxl kaydından sonra zip son işlemi: her sayfanın çizim parçasına şekil çapaları **z sırasına göre** eklenir;
  çizimi olmayan sayfaya çizim parçası + ilişki + içerik türü oluşturulur. Geçici dosya → yerine koy (kural 8).
- Doğrulama: gerçek Excel (COM) ile aç → şekil sayısı, türü, metni, konumu (±1 px) aynı.

## 6. Resim
- **Ctrl+V:** panoda resim varsa (ve metin/hücre yoksa) seçili hücreye resim olarak yapıştırılır (PNG baytları).
- **Resmi Değiştir…** (sağ tık + Resim sekmesi): dosyadan ya da panodan; konum, boyut (genişlik korunur, oran yeni
  resimden) ve **z sırası** korunur — belirtme çizgileri üstte kalır. Geri alınır.

## 7. Uygulama sırası (her adım test + kural 12)
| # | İş | Ölçüt |
|---|---|---|
| S1 | `model/sekil.py` + geometri + testler | callout ucu/kenar noktaları formülle aynı |
| S2 | `io/xlsx_sekil.py` okuma (şekil + kamera resmi + z sırası) + uyarılar | GABİM: Emsal Krokisi 6 nesne (1 resim + 5 şekil, metinler), kamera resimleri 2 |
| S3 | Izgara/yazdır çizimi | ekran görüntüsü Excel'le karşılaştırılır |
| S4 | Etkileşim (taşı/boyut/uç tutamacı/metin düzenleme/z sırası) | elle + birim test |
| S5 ✅ | .xlsx yazma + Excel COM doğrulaması (+ sütun genişliği düzeltmesi) | GABİM gidiş-dönüş: Excel'de 5 şekil, metin ve konum aynı (±0,5 pt) |
| S6 ✅ | Panodan resim, Resmi Değiştir | kroki değiştir senaryosu (Excel'de doğrulandı) |
| S7 | Ekle → Şekiller, yardım.md, test.md, surec.md, paket | tam test koşusu |

## 8. Excel'den bilinçli farklar (ilk sürüm)
- Kamera resmi canlı değil (açılıştaki görüntü); kaydedince sabit resim olur.
- Döndürülmüş/çevrilmiş şekil, gölge/3B/gradyan dolgu, WordArt, grup, bağlayıcı, SmartArt desteklenmez (uyarı sürer).

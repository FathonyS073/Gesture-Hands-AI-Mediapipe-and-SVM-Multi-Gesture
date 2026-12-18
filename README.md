# FILKOM Gesture Information — MediaPipe + SVM + Multi-Hand Fusion

**Prototipe mata kuliah Kecerdasan Artificial. Bukan aplikasi resmi FILKOM UB.** Isi 10 menu tetap mengacu pada dokumen rancangan 2 November 2026; materi belum disahkan fakultas. Antarmuka PySide6 (3 layar), interaksi gestur, konfirmasi **Thumbs Up**, pembatalan **Fist**, OpenCV dan TTS bahasa Indonesia dipertahankan.

## Apa yang direvisi

1. MediaPipe Hand Landmarker mendeteksi **maksimal dua tangan** (masing-masing 21 landmark x/y/z).
2. Deteksi (`handedness.score`) **tidak lagi diperlakukan sebagai probabilitas gestur**. Skor itu menunjukkan klasifikasi tangan kiri/kanan, bukan akurasi gesture classifier.
3. Ekstraksi **63 fitur** per tangan: 21 titik × 3 koordinat; dinormalisasi relatif terhadap pergelangan tangan, panjang telapak, orientasi dan cermin kiri/kanan.
4. Model **SVM kernel RBF**, dilatih sendiri dari CSV pengambilan landmark; ada pembanding **Random Forest**, dan baseline metode aturan.
5. **Multi-Hand Decision Fusion:** `5 + 1..5 → 6..10`, urutan kedua tangan tidak berpengaruh; pasangan ambigu ditolak (`UNKNOWN`). Gestur 1–5, Fist dan Thumbs Up memerlukan satu tangan.
6. Pengaturan ambang skor SVM, tampilan status **SVM TERLATIH** versus **RULE-BASED (SVM BELUM DILATIH)**, jumlah tangan, dan prediksi per tangan.
7. Alat pengambilan data dan uji webcam nyata dengan hanya menyimpan landmark/hasil pengujian; **tidak menyimpan frame kamera**.

**Kejujuran metodologis:** ZIP ini belum berisi dataset asli atau model SVM terlatih. Bila `assets/models/gesture_svm.joblib` belum ada, aplikasi menggunakan metode aturan lama sebagai baseline dengan status terbuka. Peningkatan akurasi untuk 6–10 belum boleh diklaim sebelum training dan uji webcam nyata. Pengujian sintetis otomatis hanya memverifikasi kode, bukan validitas penelitian.

## 1. Instalasi

Gunakan Python **3.11 64-bit** dan webcam. Model MediaPipe `assets/models/hand_landmarker.task` **sudah disertakan** di ZIP proyek ini.

### Windows PowerShell

```powershell
cd filkom-gesture-info
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python main.py
```

### Linux (termasuk Linux Mint)

```bash
cd filkom-gesture-info
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python main.py
```

Catatan: pada Linux perlu dukungan V4L2 dan pustaka sistem Qt, OpenGL/GLib serta multimedia. MediaPipe, kamera, GUI dan suara harus diuji di komputer asli. TTS `edge-tts` perlu internet untuk sintesis pertama dan kemudian dapat menggunakan cache audio.

## 2. Menggunakan aplikasi

- Gestur **1–5**: satu tangan membentuk pola kanonis (telunjuk, telunjuk+tengah, dst).
- Gestur **6–10**: satu tangan memperlihatkan 5 jari, tangan lain 1 sampai 5 jari. Jarak kedua tangan sebaiknya cukup agar MediaPipe mendeteksi keduanya secara terpisah.
- **Thumbs Up** ketika menunggu konfirmasi untuk membuka detail dan membacakan narasi.
- **Fist** ketika menunggu konfirmasi atau detail untuk kembali.
- Gerakan harus stabil sekitar **0,8 detik**; angkat tangan atau bentuk pose netral sebelum mengulangi perintah yang sama.
- Klik menu atau gunakan angka keyboard (0 untuk menu 10), Enter untuk konfirmasi, Escape untuk kembali.
- Jika `Klasifikasi: RULE-BASED (SVM BELUM DILATIH)`, hasil masih berdasarkan aturan lama; program otomatis memuat SVM jika model hasil training tersedia ketika aplikasi dimulai ulang.
- Di panel kamera terlihat `N/2 terdeteksi` dan prediksi masing-masing tangan. Untuk kegagalan angka 6–10, pastikan `2/2 terdeteksi` terlebih dahulu.

## 3. Pengumpulan DATASET untuk training SVM

**Wajib ada persetujuan partisipan.** Gunakan kode anonim (`P01`), bukan nama/NIM. Peneliti harus menyimpan CSV dengan aman karena landmark bisa dianggap data biometrik turunan. Tidak ada foto atau video disimpan oleh skrip.

Setiap partisipan perlu direkam untuk **delapan kelas tangan tunggal**:

`FIST`, `1`, `2`, `3`, `4`, `5`, `THUMBS_UP`, `OTHER`.

Kelas `OTHER` berisi pose tangan yang **bukan** salah satu dari perintah di atas (untuk mempelajari penolakan). Untuk satu kelas/partisipan, jalankan:

```powershell
python scripts/capture_gesture_dataset.py --participant P01 --session pagi --label 1 --samples 25 --consent
```

Akan muncul webcam. Bentuk pose sesuai label, tekan **SPACE** untuk mulai/menghentikan perekaman; ubah sedikit jarak, posisi, kemiringan atau sudut tangan agar variasi tercakup. Gunakan **Q** untuk keluar. Proses ini **mewajibkan tepat satu tangan** pada setiap frame yang disimpan. Ulangi untuk label yang lain, partisipan lain, tangan kanan/kiri, dan sesi pencahayaan berbeda.

Contoh kelas lain:

```powershell
python scripts/capture_gesture_dataset.py --participant P01 --session pagi --label 5 --samples 25 --consent
python scripts/capture_gesture_dataset.py --participant P01 --session pagi --label THUMBS_UP --samples 25 --consent
python scripts/capture_gesture_dataset.py --participant P01 --session pagi --label OTHER --samples 25 --consent
```

**Sangat dianjurkan menambahkan sampel saat DUA tangan benar-benar tampil bersama**, agar model belajar variasi pose dan jarak pada angka 6–10. Gunakan script tambahan berikut. Kamera menampilkan preview cermin: taruh tangan **5 jari di sebelah kiri layar**, dan tangan lain di kanan layar dengan 1–5 jari sesuai angka; jika posisinya dibalik, ubah `--five-position right`. Script otomatis menyimpan dua baris berlabel untuk masing-masing tangan dalam setiap frame, tetap dengan participant_id yang sama:

```powershell
python scripts/capture_two_hand_dataset.py --participant P01 --label 6 --five-position left --samples 25 --consent
python scripts/capture_two_hand_dataset.py --participant P01 --label 7 --five-position left --samples 25 --consent
```

Ulangi untuk `8`, `9`, dan `10` dengan pola yang benar. Karena label diberikan berdasarkan posisi kiri/kanan pada preview, **jangan menukar posisi tangan selama perekaman** agar dataset tidak salah label. Pisahkan dua tangan agar terdeteksi `2/2`.

Disarankan **12–20 partisipan** (target pengumpulan, bukan hasil eksperimen) dengan semua delapan kelas per partisipan. Skrip training mensyaratkan setidaknya 7 peserta berbeda dan paling sedikit 5 peserta per kelas, tetapi lebih banyak peserta dengan variasi nyata lebih baik. Data default disimpan di `data/gestures/landmarks.csv`; jangan membagikan berkas CSV mentah tanpa izin. Usahakan sampel dari berbagai pose dan sesi; frame berurutan hampir identik tidak meningkatkan keragaman secara berarti.

## 4. Training dan evaluasi offline

Setelah semua sampel terkumpul:

```powershell
python scripts/train_gesture_svm.py
```

Skrip:

- Membaca CSV landmark dan melakukan normalisasi fitur yang **sama persis** dengan inferensi aplikasi.
- Membagi `train`, `validation`, dan `test` **berdasarkan ID partisipan**; identitas seseorang tidak boleh ada pada dua subset berbeda (perkiraan 60%/20%/20%, jumlah sampel dapat berbeda).
- Mencari kandidat parameter SVM kernel RBF berdasarkan **Macro-F1 validation**.
- Mengukur accuracy, Macro-F1, classification report, confusion matrix pada test yang sebelumnya tidak digunakan memilih parameter.
- Mengukur pembanding Random Forest dan baseline rule-based pada subset yang sama.
- Menganggap prediksi `UNKNOWN` atas label asli `OTHER` sebagai penolakan yang benar pada metrik operasional.

Hasil:

- `assets/models/gesture_svm.joblib` — model **terlatih dari data Anda**, dimuat otomatis pada aplikasi (restart `python main.py`).
- `reports/evaluation.json` — jumlah peserta/sampel, pembagian subjek, parameter terpilih, dan metrik (belum tersedia pada paket awal).

**Penting:** file `joblib` berbasis pickle; jangan membuka model dari sumber tak dipercaya. Jalankan training dan aplikasi pada environment Python/scikit-learn yang sama. Nilai model seperti `predict_proba` dipakai sebagai skor ambang, tetapi tidak otomatis membuktikan kalibrasi probabilitas. Model yang berhasil dimuat bukan berarti sudah valid secara empiris. Nilai training tidak boleh dijadikan klaim akurasi uji dua tangan karena unit training bersifat **per tangan**.

## 5. Uji webcam NYATA khusus gestur 6–10

Pengujian end-to-end memakai kombinasi dua tangan, bukan data per tangan saja. Setelah model SVM terlatih, jalankan untuk setiap angka dan sejumlah percobaan:

```powershell
python scripts/evaluate_live_gestures.py --participant U01 --label 7 --mode svm --trials 10 --consent
python scripts/evaluate_live_gestures.py --participant U01 --label 7 --mode rule --trials 10 --consent
```

Tekan **SPACE** untuk memulai setiap percobaan 2 detik; bentuk pose sesuai label. Rekaman menyimpan label prediksi, kebenaran, jumlah frame, proporsi frame yang mendeteksi jumlah tangan sesuai harapan, dan waktu inferensi. **Tidak menyimpan video/foto.** Ulangi bagi label 1–10, Thumbs Up, Fist, berbagai subjek dan kondisi. Gunakan peserta evaluasi yang belum digunakan selama training, jika mengklaim generalisasi pada orang baru. Pastikan jumlah percobaan/kondisi setara saat membandingkan metode.

Ringkas seluruh hasil nyata:

```powershell
python scripts/summarize_live_evaluation.py
```

Output `reports/live_summary.json`. Bandingkan skor khusus 6–10, akurasi end-to-end, Macro-F1, tingkat deteksi dua tangan dan latensi; evaluasi kegagalan deteksi dipisah dari kegagalan klasifikasi. **Sampai Anda mengujinya pada webcam, semua metrik tersebut masih kosong.**

## 6. Pemeriksaan kode otomatis

```powershell
python -m compileall -q app scripts config.py main.py
python -m pytest -q tests
```

Di lingkungan penyusunan revisi, unit test murni berhasil, tetapi PySide6/MediaPipe dan webcam **tidak tersedia** untuk verifikasi kamera atau GUI nyata. Pengujian fisik diperlukan pada PC Anda.

## Struktur penting

```text
app/services/gesture_features.py       # Representasi landmark 63 fitur yang konsisten
app/services/ml_classifier.py          # SVM / baseline + Multi-Hand Fusion
app/services/hand_landmarker.py        # Hand Landmarker 2 tangan (bukan gesture model)
app/services/camera_worker.py          # Video inference, debug, dan overlay
scripts/capture_gesture_dataset.py     # Ambil landmark per tangan dengan izin
scripts/capture_two_hand_dataset.py    # Data 6–10 dari dua tangan, label per tangan
scripts/train_gesture_svm.py           # Latih SVM dan uji terhadap RF/rule
scripts/evaluate_live_gestures.py      # Uji 1–10 dua tangan langsung dari webcam
scripts/summarize_live_evaluation.py   # Rekap percobaan webcam nyata
data/gestures/                       # CSV privasi, tidak disertakan
assets/models/hand_landmarker.task   # Model MediaPipe yang disertakan
assets/models/gesture_svm.joblib     # Dibuat SETELAH training nyata
reports/                              # JSON evaluasi hanya setelah eksperimen
```

**Batasan:** SVM tidak memperbaiki kegagalan deteksi MediaPipe saat salah satu tangan tertutup/keluar frame. Pose yang mirip, pencahayaan lemah, atau tumpang tindih tangan tetap harus diuji dan diperbaiki dari sisi pengambilan gambar. Seluruh klaim penelitian harus mengikuti hasil pengukuran nyata, bukan hasil unit test atau dataset sintetis.

# Ringkasan revisi pascapresentasi (mata kuliah Kecerdasan Artificial)

## Sebelum
- MediaPipe dipakai untuk mendeteksi landmark 21 titik per tangan.
- Gestur dikelompokkan menggunakan sudut dan kondisi jari **rule-based**, belum ada training data sendiri.
- Skor `handedness` sempat diperlakukan sebagai confidence klasifikasi gestur, padahal merupakan skor prediksi tangan kiri/kanan.
- Gestur 6–10 memakai dua tangan; muncul masalah karena hand detection tidak lengkap, pose tidak sesuai pola, atau stabilisasi yang terputus.

## Sesudah revisi kode
- **MediaPipe Hand Landmarker** tetap untuk ekstraksi landmark tangan hingga dua tangan.
- **SVM (RBF)** untuk klasifikasi per tangan dari dataset asli yang nantinya dikumpulkan dengan persetujuan partisipan; fitur 63 numerik dinormalisasi.
- **Multi-Hand Decision Fusion** deterministik: prediksi 5 + 1..5 diterjemahkan menjadi 6..10; pasangan tidak jelas menghasilkan UNKNOWN.
- **Rule-based baseline** tetap digunakan otomatis ketika model terlatih belum ada. UI menunjukkan status ini, tidak menyamar sebagai SVM.
- **Random Forest** sebagai perbandingan, termasuk pengukuran accuracy/Macro-F1 dan confusion matrix test group-aware (berdasarkan orang).
- Skrip tes webcam nyata mengukur kemampuan sistem end-to-end pada seluruh perintah, termasuk 6–10.

## Yang sudah benar-benar tersedia
Kode pengumpulan dataset, training, evaluasi, integrasi model, status diagnostik, dan unit tests telah dibuat. Jangan menyatakan training nyata atau peningkatan akurasi berhasil sebelum berkas `gesture_svm.joblib` benar-benar dihasilkan dari dataset partisipan dan hasil webcam diverifikasi.

## Kontribusi AI untuk presentasi
1. Ekstraksi fitur landmark 21×3.
2. Supervised learning dengan SVM; parameter dipilih pada subset validasi.
3. Perbandingan dengan Random Forest dan rule-based.
4. Penggabungan keputusan multi-hand untuk 6–10.
5. Evaluasi kinerja per tangan (offline) dan interaksi dua tangan (webcam) pada orang yang tidak masuk pelatihan.

## Kerangka persoalan dan tujuan
Penelitian diarahkan untuk menyediakan **alternatif layanan informasi berbasis gestur tanpa sentuh dengan keluaran visual-audio**, bukan mengklaim semua kelompok disabilitas pasti terbantu. Inklusivitas merupakan motivasi potensial yang masih memerlukan validasi terhadap kelompok pengguna sasaran.

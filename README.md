# 🚀 Transfer Ownership Google Drive Otomatis (Full Shortcut & 1-Folder Focus)

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Atmeg23/transfer-ownership-google-drive/blob/main/V1_1_Transfer_Ownership_Automatic.ipynb)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Solusi otomatis untuk **memindahkan kepemilikan (transfer ownership)** seluruh file dan struktur folder Google Drive dari **akun pengirim** (atau Shared Drive) ke **akun Google tujuan** menggunakan Google Colab — lengkap dengan dukungan **Shortcut**, **verifikasi sebelum salin**, **anti-duplikat**, dan **laporan CSV**.

---

## ✨ Fitur Utama

- **⚡ 1-Klik via Google Colab:** Tidak perlu install library atau setup server — cukup buka di Colab, isi ID/URL folder, dan jalankan.
- **🔗 Input Fleksibel (ID atau URL):** Bisa langsung menempelkan **Folder ID** maupun **URL folder Google Drive** secara utuh.
- **🔀 Dukungan Penuh Shortcut:** Mengenali dan memproses **Folder Asli**, **Shortcut Folder**, **File Asli**, dan **Shortcut File** (`application/vnd.google-apps.shortcut`) — termasuk shortcut berantai hingga 5 level.
- **🎯 Verifikasi Owner Akurat (Anti False-Positive):** Kepemilikan (`Owner`) selalu dicek pada **target asli**, bukan pada objek shortcut.
- **📂 Alur Fokus 1 Folder (`Verify → Langsung Pindahkan`):**
  1. Memindai & memverifikasi isi **1 folder penuh** terlebih dahulu.
  2. Di **Mode 2**, langsung menyalin semua file yang belum berpindah di folder tersebut sebelum lanjut ke subfolder berikutnya secara terstruktur (*depth-first*).
- **🛡️ Pengaman Lengkap:**
  - **Anti-Loop:** Mendeteksi shortcut melingkar (*cycle*) agar tidak terjadi rekursi tanpa akhir.
  - **Anti-Nesting:** Mencegah `TARGET_FOLDER_ID` berada di dalam `SOURCE_FOLDER_ID`.
  - **Validasi Izin & Kuota:** Mengecek izin tulis pada folder tujuan sebelum mulai, serta berhenti rapi jika penyimpanan penuh (`storageQuotaExceeded`).
  - **Smart Retry & Rate-Limit Backoff:** Otomatis melakukan *exponential backoff* jika terkena limit API Google Drive (`429` / `userRateLimitExceeded`).
- **📊 Dashboard & Laporan CSV:** Menampilkan ringkasan visual di Colab dan menyimpan `laporan_verifikasi.csv` (UTF-8 BOM, siap dibuka di Microsoft Excel / Google Sheets), bahkan jika proses dihentikan di tengah jalan.

---

## 📌 Cara Pakai

### 1. Persiapan Folder
1. Pada **akun Google lama/pengirim**, bagikan (**Share**) folder yang ingin dipindahkan ke **akun Google baru/tujuan** (minimal akses **Viewer** agar bisa dibaca dan disalin).
2. Pada **akun Google baru/tujuan**, buat (atau pilih) satu **folder kosong** sebagai wadah tujuan.
3. Salin **URL** atau **ID Folder** dari kedua folder tersebut.
   > Contoh URL: `https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQrStUvWxYz`  
   > (Kamu bisa langsung tempel URL lengkapnya atau hanya ID-nya saja.)

### 2. Buka & Konfigurasi di Google Colab
1. Klik tombol **Open In Colab** di bagian atas halaman ini (atau upload file [`V1_1_Transfer_Ownership_Automatic.ipynb`](V1_1_Transfer_Ownership_Automatic.ipynb) ke Google Drive kamu).
2. Isi form konfigurasi pada cell kode:
   - **`SOURCE_FOLDER_ID`**: ID atau URL folder sumber (dari akun pengirim).
   - **`TARGET_FOLDER_ID`**: ID atau URL folder tujuan (di akun penerima).
   - **`COPY_DELAY_SECONDS`**: Jeda antar penyalinan file dalam detik (default `1.0` detik untuk menjaga stabilitas & menghindari rate limit).

### 3. Jalankan & Pilih Mode
1. Klik tombol **Run (▶)** pada cell.
2. Saat diminta autentikasi, **login menggunakan akun Google tujuan (penerima ownership)**.
3. Periksa info akun & sisa kuota yang tampil di layar, lalu pilih mode operasi:
   - **`1` — Mode Verify Only (Read-Only):**  
     Hanya memindai, menganalisis shortcut, dan membandingkan isi folder sumber vs folder tujuan. **Tidak membuat folder atau menyalin file apa pun.** Cocok untuk audit awal.
   - **`2` — Mode Verify & Transfer (Pindahkan):**  
     Memverifikasi tiap folder lalu langsung menyalin file yang belum berpindah (berdasarkan kepemilikan & deteksi duplikat) ke folder tujuan.

### 4. Unduh Laporan
Setelah selesai (atau jika dihentikan dengan *Interrupt* / kuota penuh), file **`laporan_verifikasi.csv`** otomatis tersimpan di panel **Files** (ikon folder di sidebar kiri Colab) berisi detail status setiap file/folder.

---

## 🧠 Bagaimana Mekanismenya Bekerja?

1. **Resolusi Root & Validasi Keamanan:** Mengubah input URL/ID menjadi Folder ID, memastikan folder tidak berada di Trash, bukan folder yang sama, dan folder tujuan tidak berada di dalam folder sumber.
2. **Pemetaan Folder Tujuan:** Memeriksa item asli (mengabaikan shortcut di tujuan) berdasarkan nama, ukuran, dan `mimeType` agar file yang sudah pernah disalin tidak terduplikasi jika script dijalankan ulang (*resumable*).
3. **Pengecekan Owner Asli:** Jika file sudah dimiliki oleh akun tujuan (`owners[].me == True`), file otomatis dilewati (`SUDAH PINDAH`).
4. **Penyalinan Aman (`files().copy`):** Karena Google Drive tidak mengizinkan transfer ownership lintas akun pribadi/organisasi secara langsung pada banyak kasus, script menyalin file menggunakan akun tujuan sehingga salinan baru **100% dimiliki oleh akun tujuan**.

---

## 📁 Isi Repositori

| File | Keterangan |
| :--- | :--- |
| [`V1_1_Transfer_Ownership_Automatic.ipynb`](V1_1_Transfer_Ownership_Automatic.ipynb) | Notebook utama untuk dijalankan di Google Colab. |
| [`v1_1_transfer_ownership_automatic.py`](v1_1_transfer_ownership_automatic.py) | Versi skrip Python (mendukung Colab maupun eksekusi lokal dengan OAuth `credentials.json`). |
| [`LICENSE`](LICENSE) | Lisensi MIT. |

---

## ⚠️ Catatan & Batasan

- **Kuota Penyimpanan:** File yang disalin akan memakan kuota penyimpanan pada **akun tujuan**. Jika kuota penuh, proses berhenti otomatis dan dapat dilanjutkan kapan saja setelah kuota ditambah.
- **File dengan Izin Terbatas:** File yang diblokir oleh pemilik asli (`capabilities.canCopy = False`) tidak dapat disalin dan akan dicatat di CSV sebagai `TIDAK BISA DISALIN`.
- **Akun Login:** Pastikan kamu login di Colab dengan **akun tujuan** (penerima file), bukan akun pengirim.

---

## 📄 Lisensi

Proyek ini dirilis di bawah lisensi [MIT](LICENSE).

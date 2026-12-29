<div align='center'>

# Transfer Ownership Google Drive

Pindahin isi folder Google Drive dari akun lama ke akun baru lewat Google Colab.

<a href='https://colab.research.google.com/github/Atmeg23/transfer-ownership-google-drive/blob/main/V1_1_Transfer_Ownership_Automatic.ipynb'>
<img src='https://img.shields.io/badge/BUKA%20DI%20COLAB-F9AB00?style=for-the-badge&logo=googlecolab&logoColor=white'>
</a>
<a href='https://github.com/Atmeg23/transfer-ownership-google-drive/blob/main/LICENSE'>
<img src='https://img.shields.io/github/license/Atmeg23/transfer-ownership-google-drive?style=for-the-badge'>
</a>

</div>

<br />

---

<div align="center">

**[KENAPA ADA INI](#-kenapa-ada-ini) •
[CARA PAKAI](#-cara-pakai) •
[CARA KERJA](#-cara-kerja) •
[BATASAN](#%EF%B8%8F-batasan) •
[FILE](#-isi-repo) •
[LISENSI](#%EF%B8%8F-lisensi)**

</div>

<br />

# 🧐 Kenapa ada ini

Google Drive tidak punya tombol "pindahin semua file ke akun lain", apalagi kalau akunnya beda domain atau salah satunya akun pribadi. Cara manualnya: download lalu upload ulang, atau *Make a copy* satu-satu. Kalau isinya ratusan file dengan subfolder bertingkat, itu capek dan gampang ada yang kelewat.

Notebook ini melakukan *Make a copy* itu secara otomatis, dari akun tujuan. Hasil salinan otomatis **dimiliki akun tujuan**, struktur foldernya sama, dan setiap file dicatat di laporan CSV supaya bisa dicek.

Yang ditangani:

- Folder bertingkat, termasuk shortcut folder dan shortcut file (shortcut diikuti sampai ke file aslinya).
- Dijalankan ulang tanpa menggandakan file. File yang sudah ada di tujuan dilewati.
- Rate limit dari Google (otomatis nunggu lalu coba lagi) dan kuota penuh (berhenti, laporan tetap disimpan).

# 📖 Cara pakai

**1. Siapkan folder**

- Di akun lama, share folder yang mau dipindah ke akun baru (minimal *Viewer*).
- Di akun baru, buat folder kosong sebagai tujuan. Folder ini **tidak boleh** berada di dalam folder sumber.
- Salin link atau ID kedua folder. Dua-duanya boleh, contoh:
  `https://drive.google.com/drive/folders/1AbCdEf...` atau cukup `1AbCdEf...`

**2. Buka notebook**

Klik tombol **Buka di Colab** di atas, atau upload [`V1_1_Transfer_Ownership_Automatic.ipynb`](V1_1_Transfer_Ownership_Automatic.ipynb) ke Drive kamu lalu buka dengan Colab.

**3. Isi form**

| Kolom | Isi |
| --- | --- |
| `SOURCE_FOLDER_ID` | Link/ID folder sumber (akun lama) |
| `TARGET_FOLDER_ID` | Link/ID folder tujuan (akun baru) |
| `COPY_DELAY_SECONDS` | Jeda antar file, default `1.0`. Naikkan kalau sering kena rate limit |

**4. Run dan login**

Jalankan cell, lalu login dengan **akun tujuan** (akun penerima), bukan akun lama. Nama akun dan sisa kuota akan ditampilkan, cek dulu sebelum lanjut.

**5. Pilih mode**

- `1` Verify saja: cuma baca dan bandingkan sumber vs tujuan, tidak ada yang dibuat atau disalin. Jalankan ini dulu.
- `2` Verify dan pindahkan: salin file yang belum ada di tujuan, folder demi folder.

**6. Ambil laporan**

`laporan_verifikasi.csv` muncul di panel *Files* di sidebar Colab (ikon folder). Isinya status tiap file/folder. Download sebelum menutup sesi, karena file di Colab hilang saat runtime berhenti.

# ⚙️ Cara kerja

Per folder, urutannya begini:

1. List isi folder sumber, ikuti shortcut sampai target aslinya.
2. Bandingkan dengan isi folder tujuan (nama, ukuran, tipe file).
3. File yang sudah dimiliki akun tujuan atau sudah ada salinannya ditandai *sudah pindah*.
4. Di mode 2, sisanya disalin lewat `files.copy`, lalu lanjut ke subfolder.

Shortcut yang menunjuk ke folder induknya (loop) dilewati dan dicatat. Shortcut yang rusak atau targetnya di Trash juga dicatat, tidak bikin proses berhenti.

# ⚠️ Batasan

- Ini **menyalin**, bukan memindahkan. File asli di akun lama tetap ada dan bisa dihapus manual setelah hasilnya dicek.
- Salinan memakai kuota akun tujuan. Kalau penuh, proses berhenti dan bisa dilanjut setelah kuota ditambah.
- File yang pemiliknya melarang penyalinan (*Prevent viewers from downloading, printing, and copying*) tidak bisa disalin. Statusnya `TIDAK BISA DISALIN` di laporan.
- Tanggal dibuat, riwayat versi, komentar, dan pengaturan sharing tidak ikut terbawa. Namanya juga salinan baru.
- Akses ke Drive lewat Colab memakai izin penuh ke Drive akun tujuan. Kodenya terbuka di repo ini, silakan baca dulu sebelum dijalankan.

# 📁 Isi repo

| File | Keterangan |
| --- | --- |
| [`V1_1_Transfer_Ownership_Automatic.ipynb`](V1_1_Transfer_Ownership_Automatic.ipynb) | Notebook utama untuk Colab |
| [`v1_1_transfer_ownership_automatic.py`](v1_1_transfer_ownership_automatic.py) | Versi skrip. Di luar Colab butuh `credentials.json` OAuth Desktop |

# ✍️ Kontribusi

Nemu bug atau punya ide? Buka [issue](https://github.com/Atmeg23/transfer-ownership-google-drive/issues) atau kirim pull request.

# ⚖️ Lisensi

[MIT](LICENSE). Pakai dengan risiko sendiri, dan selalu coba mode 1 dulu.

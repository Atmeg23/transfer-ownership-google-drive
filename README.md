<div align='center'>

# Transfer Ownership Google Drive

Copy a Google Drive folder to another account using Google Colab.

<a href='https://colab.research.google.com/github/Atmeg23/transfer-ownership-google-drive/blob/main/V1_1_Transfer_Ownership_Automatic.ipynb'>
<img src='https://img.shields.io/badge/OPEN%20IN%20COLAB-F9AB00?style=for-the-badge&logo=googlecolab&logoColor=white'>
</a>
<a href='LICENSE'>
<img src='https://img.shields.io/github/license/Atmeg23/transfer-ownership-google-drive?style=for-the-badge'>
</a>

**English** • [Bahasa Indonesia](#bahasa-indonesia)

</div>

---

# English

## What it does

Google Drive has no "move everything to another account" button. This notebook copies a folder, with all its subfolders and shortcuts, into the account you log in with. The copies are **owned by that account**, and every file is logged in a CSV report.

It can be re-run safely: files that already exist in the destination are skipped.

## How to use

1. **Share** the source folder from the old account with the new account (Viewer is enough).
2. In the new account, create an empty **destination folder** (not inside the source folder).
3. Click **Open in Colab** above.
4. Fill in the form:
   - `SOURCE_FOLDER_ID`: link or ID of the source folder
   - `TARGET_FOLDER_ID`: link or ID of the destination folder
   - `COPY_DELAY_SECONDS`: delay between files (default `1.0`; raise it if you hit rate limits)
   - `MODE_OPERASI`: pick the mode directly here (recommended), or leave it on manual prompt
5. Run the cell and log in with the **new (destination) account**.
6. Mode options:
   - `1` Verify only. Read-only, nothing is copied. Run this first.
   - `2` Verify and copy.
7. Download `laporan_verifikasi.csv` from the Colab *Files* panel before closing the session.

## Limitations

- It **copies**; the originals stay in the old account.
- Copies use the destination account's storage. If it fills up, the run stops and can be resumed later.
- Files the owner has blocked from copying are skipped and marked in the report.
- Version history, comments and sharing settings are not copied.
- Colab asks for full Drive access. Read the code before running it.

---

# Bahasa Indonesia

## Fungsinya

Google Drive tidak punya tombol "pindahkan semua ke akun lain". Notebook ini menyalin satu folder beserta subfolder dan shortcut-nya ke akun yang kamu pakai login. Hasil salinan **dimiliki akun tersebut**, dan setiap file dicatat di laporan CSV.

Aman dijalankan ulang: file yang sudah ada di tujuan dilewati.

## Cara pakai

1. **Share** folder sumber dari akun lama ke akun baru (Viewer sudah cukup).
2. Di akun baru, buat **folder tujuan** kosong (jangan di dalam folder sumber).
3. Klik **Open in Colab** di atas.
4. Isi form:
   - `SOURCE_FOLDER_ID`: link atau ID folder sumber
   - `TARGET_FOLDER_ID`: link atau ID folder tujuan
   - `COPY_DELAY_SECONDS`: jeda antar file (default `1.0`; naikkan kalau kena rate limit)
   - `MODE_OPERASI`: pilih mode langsung di sini (disarankan), atau biarkan untuk input manual
5. Jalankan cell, lalu login dengan **akun baru (tujuan)**.
6. Pilihan mode:
   - `1` Verify saja. Hanya baca, tidak ada yang disalin. Jalankan ini dulu.
   - `2` Verify dan salin.
7. Download `laporan_verifikasi.csv` dari panel *Files* di Colab sebelum menutup sesi.

## Batasan

- Ini **menyalin**; file asli tetap ada di akun lama.
- Salinan memakai kuota akun tujuan. Kalau penuh, proses berhenti dan bisa dilanjut nanti.
- File yang diblokir pemiliknya untuk disalin akan dilewati dan ditandai di laporan.
- Riwayat versi, komentar, dan pengaturan sharing tidak ikut tersalin.
- Colab meminta akses penuh ke Drive. Baca kodenya dulu sebelum menjalankan.

---

**Files:** [`V1_1_Transfer_Ownership_Automatic.ipynb`](V1_1_Transfer_Ownership_Automatic.ipynb) (Colab notebook) • [`v1_1_transfer_ownership_automatic.py`](v1_1_transfer_ownership_automatic.py) (script version) • License: [MIT](LICENSE)

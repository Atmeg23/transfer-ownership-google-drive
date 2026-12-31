# -*- coding: utf-8 -*-
"""V1.1 Transfer Ownership Google Drive Automatic.

Menyalin (transfer ownership) seluruh isi folder Google Drive dari akun pengirim
ke akun tujuan secara otomatis, terstruktur, dan aman (mendukung Google Colab
maupun Python lokal).
"""

#@title ⚙️ Konfigurasi & Eksekusi Transfer Ownership Otomatis
# PASTIKAN LOGIN MENGGUNAKAN AKUN GOOGLE TUJUAN (PENERIMA OWNERSHIP)

from datetime import datetime
import csv
import html
import json
import os
import random
import re
import time
import unicodedata
from urllib.parse import parse_qs, urlparse

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

try:
    from IPython.display import display, HTML
    HAS_IPYTHON_DISPLAY = True
except ImportError:
    HAS_IPYTHON_DISPLAY = False

# ================= CONFIGURATION =================
# ID atau URL Folder Sumber (dari akun lama/pengirim; boleh folder asli atau shortcut folder)
SOURCE_FOLDER_ID = '' #@param {type:"string"}

# ID atau URL Folder Tujuan (wadah hasil salinan di akun baru kamu)
TARGET_FOLDER_ID = '' #@param {type:"string"}

# Jeda antar penyalinan file (detik) untuk mengurangi risiko rate limit
COPY_DELAY_SECONDS = 1.0 #@param {type:"number"}

# Pilih Mode Operasi langsung di Form Colab (disarankan agar bebas bug input() Colab)
MODE_OPERASI = "Tanya Saat Dijalankan (Input Manual)" #@param ["Tanya Saat Dijalankan (Input Manual)", "1. Hanya VERIFY (Read-Only)", "2. VERIFY 1 Folder & LANGSUNG PINDAHKAN"]
# =================================================

# ================= CONSTANTS =====================
MIME_FOLDER = 'application/vnd.google-apps.folder'
MIME_SHORTCUT = 'application/vnd.google-apps.shortcut'
MAX_SHORTCUT_DEPTH = 5
MAX_ANCESTOR_DEPTH = 50
CSV_FILENAME = 'laporan_verifikasi.csv'
DRIVE_SCOPES = ['https://www.googleapis.com/auth/drive']

PLACEHOLDER_VALUES = {
    '',
    'INPUT FOLDER',
    '(INPUT YOUR MAIN FOLDER',
    'INPUT YOUR MAIN FOLDER',
    'YOUR_SOURCE_FOLDER_ID',
    'YOUR_TARGET_FOLDER_ID',
}

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
RATE_LIMIT_REASONS = {
    'userRateLimitExceeded',
    'rateLimitExceeded',
    'sharingRateLimitExceeded',
    'backendError',
    'internalError',
}
NON_RETRYABLE_REASONS = {
    'cannotCopyFile',
    'cannotDownloadFile',
    'copyRequiresWriterPermission',
    'insufficientFilePermissions',
    'notFound',
    'forbidden',
}
# =================================================


class StorageQuotaFullError(Exception):
    """Diangkat ketika kuota penyimpanan Google Drive akun tujuan penuh."""
    pass


# ================= GLOBAL STATE ==================
MODE = 1
drive_service = None
laporan_data = []
shortcut_cache = {}
stats = {}


def reset_runtime_state():
    global laporan_data, shortcut_cache, stats
    laporan_data = []
    shortcut_cache = {}
    stats = {
        'folders_scanned': 0,
        'shortcut_folders_scanned': 0,
        'files_scanned': 0,
        'shortcut_files_scanned': 0,
        'already_owned': 0,
        'already_duplicated': 0,
        'copied_success': 0,
        'copied_bytes': 0,
        'pending_transfer': 0,
        'pending_bytes': 0,
        'failed_copy': 0,
        'broken_shortcuts': 0,
        'skipped_loops': 0,
    }


# ================= AUTHENTICATION ================
def build_drive_service():
    """Autentikasi Google Drive API (otomatis mendukung Google Colab & Python lokal)."""
    try:
        from google.colab import auth
        auth.authenticate_user()
        return build('drive', 'v3')
    except ImportError:
        pass

    # Fallback untuk lingkungan lokal (Jupyter / terminal)
    creds = None
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request

        if os.path.exists('token.json'):
            creds = Credentials.from_authorized_user_file('token.json', DRIVE_SCOPES)
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            with open('token.json', 'w', encoding='utf-8') as token_file:
                token_file.write(creds.to_json())
        if not creds or not creds.valid:
            if os.path.exists('credentials.json'):
                from google_auth_oauthlib.flow import InstalledAppFlow
                flow = InstalledAppFlow.from_client_secrets_file('credentials.json', DRIVE_SCOPES)
                creds = flow.run_local_server(port=0)
                with open('token.json', 'w', encoding='utf-8') as token_file:
                    token_file.write(creds.to_json())
            else:
                import google.auth
                creds, _ = google.auth.default(scopes=DRIVE_SCOPES)
        return build('drive', 'v3', credentials=creds)
    except Exception as exc:
        raise RuntimeError(
            "Gagal autentikasi Google Drive API di lingkungan lokal. "
            "Jalankan notebook ini di Google Colab, atau sediakan file 'credentials.json' OAuth Desktop. "
            f"Detail: {exc}"
        ) from exc


# ================= HELPER FUNCTIONS ==============
def safe_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def extract_drive_id(raw_value, field_name='FOLDER_ID'):
    """Ekstrak Google Drive Folder ID dari input ID langsung maupun URL Google Drive."""
    if raw_value is None:
        raise ValueError(f"{field_name} masih kosong. Isi dengan ID atau URL folder Google Drive.")

    cleaned = str(raw_value).strip()
    if not cleaned or cleaned.upper() in {v.upper() for v in PLACEHOLDER_VALUES}:
        raise ValueError(
            f"{field_name} belum diisi (masih kosong/placeholder). "
            "Salin ID folder atau URL folder Google Drive terlebih dahulu."
        )

    if cleaned.startswith(('http://', 'https://')):
        parsed = urlparse(cleaned)
        match = re.search(r'/folders/([a-zA-Z0-9_-]+)', parsed.path)
        if match:
            return match.group(1)
        query_id = parse_qs(parsed.query).get('id', [])
        if query_id and query_id[0]:
            return query_id[0].strip()
        raise ValueError(
            f"Format URL pada {field_name} tidak dikenali: '{cleaned}'. "
            "Gunakan URL folder Google Drive (contoh: https://drive.google.com/drive/folders/...) atau ID foldernya langsung."
        )

    if not re.fullmatch(r'[a-zA-Z0-9_-]+', cleaned):
        raise ValueError(
            f"Format {field_name} tidak valid: '{cleaned}'. "
            "Pastikan hanya berisi ID folder atau URL folder Google Drive yang benar."
        )
    return cleaned


def format_bytes(num_bytes):
    """Format ukuran byte menjadi format mudah dibaca (B, KB, MB, GB, TB)."""
    if num_bytes is None or num_bytes == '' or num_bytes == '-':
        return '-'
    try:
        size = float(num_bytes)
    except (TypeError, ValueError):
        return '-'
    if size < 0:
        return '-'
    units = ['B', 'KB', 'MB', 'GB', 'TB']
    idx = 0
    while size >= 1024 and idx < len(units) - 1:
        size /= 1024.0
        idx += 1
    if idx == 0:
        return f"{int(size)} B"
    return f"{size:.2f} {units[idx]}"


def format_duration(seconds):
    """Format durasi detik menjadi format ringkas Bahasa Indonesia."""
    total = max(0.0, float(seconds))
    if total < 60:
        return f"{total:.1f}d"
    minutes, secs = divmod(int(total), 60)
    if minutes < 60:
        return f"{minutes}m {secs:02d}d"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}j {minutes:02d}m {secs:02d}d"


def now_stamp():
    return datetime.now().strftime('%H:%M:%S')


def extract_http_error_reason(error):
    """Ekstrak (status_code, reason, message) dari HttpError Google API."""
    status = getattr(getattr(error, 'resp', None), 'status', None)
    reason = ''
    message = str(error)
    content = getattr(error, 'content', None)
    if content:
        try:
            raw = content.decode('utf-8') if isinstance(content, (bytes, bytearray)) else str(content)
            payload = json.loads(raw)
            err_obj = payload.get('error', {})
            message = err_obj.get('message', message)
            errors = err_obj.get('errors') or []
            if errors:
                reason = errors[0].get('reason', '')
        except Exception:
            pass
    return status, reason, message


def is_owned_by_me(file_meta):
    """Cek aman apakah file/folder dimiliki oleh akun tujuan (aman untuk Shared Drive)."""
    owners = file_meta.get('owners') or []
    return any(o.get('me', False) for o in owners)


def get_owner_label(file_meta):
    """Label ringkas pemilik file/folder asli."""
    if is_owned_by_me(file_meta):
        return 'Akun Ini'
    owners = file_meta.get('owners') or []
    if not owners:
        return 'Tidak Diketahui (Shared Drive)'
    first = owners[0]
    return first.get('emailAddress') or first.get('displayName') or 'Tidak Diketahui'


def make_file_key(name, size_raw, mime_type=''):
    size_key = str(size_raw) if size_raw not in (None, '') else '0'
    return f"FILE:{name}_{size_key}_{mime_type}"


def execute_with_retry(request_fn, action_desc, max_retries=6, is_copy=False):
    """Eksekusi request Google Drive API dengan retry cerdas & deteksi kuota penuh."""
    for attempt in range(max_retries + 1):
        try:
            return request_fn()
        except HttpError as error:
            status, reason, message = extract_http_error_reason(error)

            # Berhenti segera jika kuota penyimpanan penuh
            if reason == 'storageQuotaExceeded' or 'storageQuotaExceeded' in str(error):
                raise StorageQuotaFullError(
                    f"Penyimpanan Google Drive akun tujuan penuh saat {action_desc}: {message}"
                ) from error

            is_rate_limit = (
                status == 429
                or reason in {'userRateLimitExceeded', 'rateLimitExceeded', 'sharingRateLimitExceeded'}
                or (status == 403 and ('userRateLimitExceeded' in str(error) or 'rateLimitExceeded' in str(error)))
            )
            is_server_error = status in RETRYABLE_STATUS_CODES or reason in {'backendError', 'internalError'}
            is_non_retryable = (
                status in {400, 404}
                or (reason in NON_RETRYABLE_REASONS and not is_rate_limit)
                or (status == 403 and not is_rate_limit)
            )

            if is_non_retryable or attempt >= max_retries:
                raise

            if is_copy and is_rate_limit:
                delay = min(300, (2 ** attempt) * 15) + random.uniform(1.0, 10.0)
                print(
                    f"  ⏳ [{now_stamp()}] Rate limit saat {action_desc} "
                    f"(percobaan {attempt + 1}/{max_retries}). Menunggu {delay:.1f} detik..."
                )
            elif is_rate_limit or is_server_error:
                delay = min(60, (2 ** attempt)) + random.uniform(0.2, 1.2)
                print(
                    f"  ⚠️ [{now_stamp()}] API {status} ({reason or 'transient'}) saat {action_desc}. "
                    f"Ulang {attempt + 1}/{max_retries} dalam {delay:.1f} detik..."
                )
            else:
                raise

            time.sleep(delay)


def record_report(path, item_type, status, size_bytes, owner_label, source_id, target_id='', note=''):
    """Tambahkan baris ke laporan CSV."""
    laporan_data.append([
        path,
        item_type,
        status,
        format_bytes(size_bytes) if size_bytes not in (None, '') else '-',
        owner_label,
        source_id,
        target_id,
        note,
    ])


# ================= SHORTCUT RESOLUTION ===========
def fetch_file_metadata(file_id):
    """Ambil metadata lengkap file/folder (mendukung Shared Drive) dengan cache."""
    if file_id in shortcut_cache:
        return shortcut_cache[file_id]

    meta = execute_with_retry(
        lambda: drive_service.files().get(
            fileId=file_id,
            fields=(
                'id, name, mimeType, size, trashed, parents, '
                'owners(displayName, emailAddress, me), '
                'capabilities(canCopy, canAddChildren), '
                'shortcutDetails(targetId, targetMimeType)'
            ),
            supportsAllDrives=True,
        ).execute(),
        action_desc=f"membaca metadata target '{file_id}'",
    )
    shortcut_cache[file_id] = meta
    return meta


def is_folder_descendant(candidate_child_id, potential_ancestor_id):
    """Cek apakah candidate_child_id berada di dalam folder potential_ancestor_id."""
    visited = set()
    stack = [candidate_child_id]
    depth = 0

    while stack and depth < MAX_ANCESTOR_DEPTH:
        current_id = stack.pop()
        if current_id in visited:
            continue
        visited.add(current_id)

        try:
            meta = fetch_file_metadata(current_id)
        except HttpError:
            continue

        parents = meta.get('parents') or []
        if potential_ancestor_id in parents:
            return True
        stack.extend(p for p in parents if p not in visited)
        depth += 1

    return False


def resolve_shortcut(item, depth=0):
    """Resolve shortcut Google Drive (termasuk berantai) hingga mendapatkan target asli."""
    if depth > MAX_SHORTCUT_DEPTH:
        return {
            'ok': False,
            'error_status': 'SHORTCUT BERANTAI TERLALU DALAM',
            'error_detail': f'Melebihi batas kedalaman {MAX_SHORTCUT_DEPTH} shortcut',
            'target_id': (item.get('shortcutDetails') or {}).get('targetId', ''),
        }

    shortcut_details = item.get('shortcutDetails') or {}
    target_id = shortcut_details.get('targetId')
    if not target_id:
        return {
            'ok': False,
            'error_status': 'SHORTCUT RUSAK',
            'error_detail': 'Target ID kosong',
            'target_id': '',
        }

    try:
        target_meta = fetch_file_metadata(target_id)
    except StorageQuotaFullError:
        raise
    except HttpError as error:
        status, reason, message = extract_http_error_reason(error)
        if status == 404 or reason == 'notFound':
            return {
                'ok': False,
                'error_status': 'SHORTCUT RUSAK (Target Hilang)',
                'error_detail': message,
                'target_id': target_id,
            }
        if status == 403:
            return {
                'ok': False,
                'error_status': 'AKSES DITOLAK (Target)',
                'error_detail': message,
                'target_id': target_id,
            }
        return {
            'ok': False,
            'error_status': 'ERROR SHORTCUT',
            'error_detail': f'HTTP {status}: {message}',
            'target_id': target_id,
        }

    if target_meta.get('trashed'):
        return {
            'ok': False,
            'error_status': 'SHORTCUT RUSAK (Target di Sampah)',
            'error_detail': f"Target '{target_meta.get('name', target_id)}' berada di Trash",
            'target_id': target_id,
        }

    if target_meta.get('mimeType') == MIME_SHORTCUT:
        return resolve_shortcut(target_meta, depth=depth + 1)

    target_mime = target_meta.get('mimeType', '')
    return {
        'ok': True,
        'target_id': target_meta['id'],
        'target_meta': target_meta,
        'target_mime': target_mime,
        'is_folder': target_mime == MIME_FOLDER,
    }


# ================= DRIVE LIST/CREATE/COPY ========
def list_folder_items(folder_id):
    """Ambil seluruh item langsung di dalam folder asal (termasuk shortcutDetails & owners)."""
    query = f"'{folder_id}' in parents and trashed = false"
    items = []
    page_token = None

    while True:
        results = execute_with_retry(
            lambda pt=page_token: drive_service.files().list(
                q=query,
                pageSize=1000,
                pageToken=pt,
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
                fields=(
                    'nextPageToken, '
                    'files(id, name, mimeType, size, '
                    'owners(displayName, emailAddress, me), '
                    'capabilities(canCopy), '
                    'shortcutDetails(targetId, targetMimeType))'
                ),
            ).execute(),
            action_desc=f"memindai folder '{folder_id}'",
        )
        items.extend(results.get('files', []))
        page_token = results.get('nextPageToken')
        if not page_token:
            break

    items.sort(key=lambda x: x.get('name', '').lower())
    return items


def map_single_folder_items(folder_id):
    """Petakan item ASLI (bukan shortcut) di 1 folder tujuan. Aktif di MODE 1 & MODE 2."""
    maps = {}
    if not folder_id or folder_id == 'MODE_VERIFY_ONLY':
        return maps

    query = f"'{folder_id}' in parents and trashed = false"
    page_token = None

    try:
        while True:
            results = execute_with_retry(
                lambda pt=page_token: drive_service.files().list(
                    q=query,
                    pageSize=1000,
                    pageToken=pt,
                    supportsAllDrives=True,
                    includeItemsFromAllDrives=True,
                    fields='nextPageToken, files(id, name, mimeType, size)',
                ).execute(),
                action_desc=f"memetakan folder tujuan '{folder_id}'",
            )
            for f in results.get('files', []):
                mime = f.get('mimeType', '')
                # Abaikan shortcut di folder tujuan agar tidak dianggap sudah tersalin asli
                if mime == MIME_SHORTCUT:
                    continue
                name = f.get('name', '')
                if mime == MIME_FOLDER:
                    maps[f'FOLDER:{name}'] = f['id']
                else:
                    maps[make_file_key(name, f.get('size'), mime)] = f['id']

            page_token = results.get('nextPageToken')
            if not page_token:
                break
    except StorageQuotaFullError:
        raise
    except HttpError as error:
        print(f"  ❌ [{now_stamp()}] Gagal memetakan folder tujuan '{folder_id}': {error}")

    return maps


def create_folder(name, parent_id=None):
    """Buat folder asli baru di Google Drive tujuan (tidak pernah dijalankan di MODE 1)."""
    if MODE == 1 or not parent_id or parent_id == 'MODE_VERIFY_ONLY':
        return None

    body = {'name': name, 'mimeType': MIME_FOLDER}
    if parent_id:
        body['parents'] = [parent_id]

    folder = execute_with_retry(
        lambda: drive_service.files().create(
            body=body,
            fields='id',
            supportsAllDrives=True,
        ).execute(),
        action_desc=f"membuat folder '{name}'",
        is_copy=True,
    )
    return folder.get('id')


def check_or_create_folder_at_target(name, parent_id, current_maps):
    """Cari folder tujuan; di MODE 2 buat jika belum ada, di MODE 1 read-only."""
    map_key = f'FOLDER:{name}'
    if map_key in current_maps:
        return current_maps[map_key]

    if MODE == 1 or not parent_id or parent_id == 'MODE_VERIFY_ONLY':
        return None

    print(f"  📁 [{now_stamp()}] Membuat folder tujuan baru: '{name}'")
    new_id = create_folder(name, parent_id)
    if new_id:
        current_maps[map_key] = new_id
    return new_id


def copy_file(file_id, file_name, target_folder_id):
    """Salin file menggunakan ID target asli ke folder tujuan."""
    if MODE == 1 or not target_folder_id or target_folder_id == 'MODE_VERIFY_ONLY':
        return False, 'Mode verifikasi saja'

    body = {'name': file_name, 'parents': [target_folder_id]}
    try:
        execute_with_retry(
            lambda: drive_service.files().copy(
                fileId=file_id,
                body=body,
                fields='id, name, size',
                supportsAllDrives=True,
            ).execute(),
            action_desc=f"menyalin '{file_name}'",
            is_copy=True,
        )
        return True, 'OK'
    except StorageQuotaFullError:
        raise
    except HttpError as error:
        status, reason, message = extract_http_error_reason(error)
        detail = f"HTTP {status} ({reason or 'error'}): {message}"
        return False, detail
    except Exception as exc:
        return False, str(exc)


# ================= 1-FOLDER FOCUS ENGINE =========
def print_folder_card(
    folder_index,
    current_path,
    folder_meta_info,
    total_items,
    already_moved_count,
    already_owner_count,
    already_dup_count,
    to_transfer_list,
    child_folders,
    broken_items,
):
    """Tampilkan kartu verifikasi rapi untuk 1 folder yang sedang difokuskan."""
    is_shortcut = folder_meta_info.get('is_shortcut', False)
    owner_label = folder_meta_info.get('owner_label', '-')
    target_is_mine = folder_meta_info.get('target_is_mine', False)

    tipe_label = 'Shortcut Folder → Target' if is_shortcut else 'Folder Asli'
    owner_badge = '🟢 Owner: Akun Ini' if target_is_mine else f'🟡 Owner Asal: {owner_label}'

    sub_real = sum(1 for c in child_folders if not c['is_shortcut'])
    sub_sc = sum(1 for c in child_folders if c['is_shortcut'])
    transfer_bytes = sum(f['size_bytes'] for f in to_transfer_list)

    sep = '═' * 74
    print(f"\n{sep}")
    print(f"📂 [FOLDER #{folder_index}] {current_path}")
    print(f"   Tipe  : {tipe_label} | {owner_badge}")
    print(f"   Status: {total_items} item langsung ditemukan")
    print(
        f"   ├─ ✅ Sudah Pindah : {already_moved_count} file "
        f"(Owner: {already_owner_count}, Duplikat Tujuan: {already_dup_count})"
    )
    print(
        f"   ├─ 📤 Perlu Pindah : {len(to_transfer_list)} file "
        f"({format_bytes(transfer_bytes)})"
    )
    print(f"   ├─ 📁 Subfolder    : {sub_real} asli, {sub_sc} shortcut folder")
    if broken_items:
        print(f"   └─ ⚠️ Rusak/Akses  : {len(broken_items)} shortcut bermasalah")
    else:
        print("   └─ ✨ Rusak/Akses  : 0")
    print(sep)


def process_folder_focused(source_folder_id, target_folder_id, current_path, folder_meta_info, active_ancestors):
    """
    FOKUS 1 FOLDER:
      1) Verify seluruh isi folder ini terlebih dahulu (termasuk shortcut folder & shortcut file).
      2) Di MODE 2, langsung pindahkan semua file belum pindah di folder ini.
      3) Lanjut secara depth-first ke subfolder & shortcut folder satu per satu.
    """
    stats['folders_scanned'] += 1
    if folder_meta_info.get('is_shortcut'):
        stats['shortcut_folders_scanned'] += 1
    folder_index = stats['folders_scanned']

    # ---------- TAHAP 1: VERIFY FOLDER INI TERLEBIH DAHULU ----------
    try:
        all_items = list_folder_items(source_folder_id)
    except StorageQuotaFullError:
        raise
    except HttpError as error:
        print(f"\n❌ [{now_stamp()}] Gagal memindai folder '{current_path}': {error}")
        return

    target_maps = map_single_folder_items(target_folder_id)

    direct_files_already_moved = []
    direct_files_to_transfer = []
    child_folders = []
    broken_items = []

    for item in all_items:
        item_id = item['id']
        item_name = item.get('name', 'Tanpa_Nama')
        mime = item.get('mimeType', '')
        full_item_path = f"{current_path}/{item_name}" if current_path else item_name

        if mime == MIME_SHORTCUT:
            resolved = resolve_shortcut(item)
            if not resolved['ok']:
                broken_items.append({
                    'full_path': full_item_path,
                    'source_item_id': item_id,
                    'target_id': resolved.get('target_id', ''),
                    'error_status': resolved['error_status'],
                    'error_detail': resolved.get('error_detail', ''),
                })
                continue

            target_meta = resolved['target_meta']
            target_id = resolved['target_id']
            target_is_mine = is_owned_by_me(target_meta)
            owner_label = get_owner_label(target_meta)

            if resolved['is_folder']:
                child_folders.append({
                    'source_item_id': item_id,
                    'effective_folder_id': target_id,
                    'display_name': item_name,
                    'is_shortcut': True,
                    'owner_label': owner_label,
                    'target_is_mine': target_is_mine,
                    'full_path': full_item_path,
                    'target_meta': target_meta,
                })
            else:
                stats['files_scanned'] += 1
                stats['shortcut_files_scanned'] += 1
                raw_size = target_meta.get('size')
                size_bytes = safe_int(raw_size, 0)
                can_copy = (target_meta.get('capabilities') or {}).get('canCopy', True)
                target_name = target_meta.get('name', item_name)
                target_mime = target_meta.get('mimeType', '')
                note_extra = f"Target: {target_name}" if target_name != item_name else 'Shortcut File'

                file_key = make_file_key(item_name, raw_size, target_mime)
                is_dup = file_key in target_maps
                file_info = {
                    'effective_id': target_id,
                    'source_item_id': item_id,
                    'display_name': item_name,
                    'size_raw': raw_size,
                    'size_bytes': size_bytes,
                    'is_shortcut': True,
                    'owner_label': owner_label,
                    'target_is_mine': target_is_mine,
                    'is_dup': is_dup,
                    'can_copy': can_copy,
                    'full_path': full_item_path,
                    'note': note_extra,
                }
                if target_is_mine or is_dup:
                    direct_files_already_moved.append(file_info)
                else:
                    direct_files_to_transfer.append(file_info)

        elif mime == MIME_FOLDER:
            child_folders.append({
                'source_item_id': item_id,
                'effective_folder_id': item_id,
                'display_name': item_name,
                'is_shortcut': False,
                'owner_label': get_owner_label(item),
                'target_is_mine': is_owned_by_me(item),
                'full_path': full_item_path,
                'target_meta': item,
            })

        else:
            stats['files_scanned'] += 1
            raw_size = item.get('size')
            size_bytes = safe_int(raw_size, 0)
            can_copy = (item.get('capabilities') or {}).get('canCopy', True)
            is_mine = is_owned_by_me(item)
            file_key = make_file_key(item_name, raw_size, mime)
            is_dup = file_key in target_maps

            file_info = {
                'effective_id': item_id,
                'source_item_id': item_id,
                'display_name': item_name,
                'size_raw': raw_size,
                'size_bytes': size_bytes,
                'is_shortcut': False,
                'owner_label': get_owner_label(item),
                'target_is_mine': is_mine,
                'is_dup': is_dup,
                'can_copy': can_copy,
                'full_path': full_item_path,
                'note': '',
            }
            if is_mine or is_dup:
                direct_files_already_moved.append(file_info)
            else:
                direct_files_to_transfer.append(file_info)

    already_owner_count = sum(1 for f in direct_files_already_moved if f['target_is_mine'])
    already_dup_count = len(direct_files_already_moved) - already_owner_count

    print_folder_card(
        folder_index=folder_index,
        current_path=current_path,
        folder_meta_info=folder_meta_info,
        total_items=len(all_items),
        already_moved_count=len(direct_files_already_moved),
        already_owner_count=already_owner_count,
        already_dup_count=already_dup_count,
        to_transfer_list=direct_files_to_transfer,
        child_folders=child_folders,
        broken_items=broken_items,
    )

    # Catat file yang sudah pindah
    for f in direct_files_already_moved:
        tipe = 'Shortcut File' if f['is_shortcut'] else 'File'
        if f['target_is_mine']:
            status_log = 'SUDAH PINDAH (Owner Target)' if f['is_shortcut'] else 'SUDAH PINDAH (Owner)'
            stats['already_owned'] += 1
        else:
            status_log = 'SUDAH PINDAH (Terduplikat)'
            stats['already_duplicated'] += 1
        record_report(
            path=f['full_path'],
            item_type=tipe,
            status=status_log,
            size_bytes=f['size_raw'] if f['size_raw'] is not None else '-',
            owner_label=f['owner_label'],
            source_id=f['source_item_id'],
            target_id=f['effective_id'] if f['is_shortcut'] else '',
            note=f['note'],
        )

    # Catat shortcut rusak / tidak bisa diakses
    for b in broken_items:
        stats['broken_shortcuts'] += 1
        print(f"  ⚠️ [{b['error_status']}] {b['full_path']} — {b['error_detail']}")
        record_report(
            path=b['full_path'],
            item_type='Shortcut',
            status=b['error_status'],
            size_bytes='-',
            owner_label='-',
            source_id=b['source_item_id'],
            target_id=b['target_id'],
            note=b['error_detail'],
        )

    # ---------- TAHAP 2: LANGSUNG PINDAHKAN FILE DI FOLDER INI ----------
    copy_delay = max(0.0, float(COPY_DELAY_SECONDS))
    if direct_files_to_transfer:
        total_batch = len(direct_files_to_transfer)
        if MODE == 1:
            for f in direct_files_to_transfer:
                tipe = 'Shortcut File' if f['is_shortcut'] else 'File'
                status_log = 'BELUM PINDAH (Shortcut File)' if f['is_shortcut'] else 'BELUM PINDAH'
                stats['pending_transfer'] += 1
                stats['pending_bytes'] += f['size_bytes']
                tag_sc = ' [Shortcut→Target]' if f['is_shortcut'] else ''
                print(f"  🔴 [{status_log}]{tag_sc} {f['display_name']} ({format_bytes(f['size_raw'])})")
                record_report(
                    path=f['full_path'],
                    item_type=tipe,
                    status=status_log,
                    size_bytes=f['size_raw'] if f['size_raw'] is not None else '-',
                    owner_label=f['owner_label'],
                    source_id=f['source_item_id'],
                    target_id=f['effective_id'] if f['is_shortcut'] else '',
                    note=f['note'],
                )
        else:
            print(f"  🚀 [{now_stamp()}] Memindahkan {total_batch} file di folder ini sekarang...")
            for idx, f in enumerate(direct_files_to_transfer, start=1):
                tipe = 'Shortcut File' if f['is_shortcut'] else 'File'
                tag_sc = ' [Shortcut→Target]' if f['is_shortcut'] else ''
                size_label = format_bytes(f['size_raw'])

                if not f['can_copy']:
                    stats['failed_copy'] += 1
                    print(
                        f"  🚫 [{idx}/{total_batch}]{tag_sc} Tidak bisa disalin (izin pemilik membatasi): "
                        f"{f['display_name']}"
                    )
                    record_report(
                        path=f['full_path'],
                        item_type=tipe,
                        status='TIDAK BISA DISALIN',
                        size_bytes=f['size_raw'] if f['size_raw'] is not None else '-',
                        owner_label=f['owner_label'],
                        source_id=f['source_item_id'],
                        target_id=f['effective_id'] if f['is_shortcut'] else '',
                        note='capabilities.canCopy = False',
                    )
                    continue

                t_start = time.time()
                ok, detail = copy_file(f['effective_id'], f['display_name'], target_folder_id)
                elapsed = time.time() - t_start

                if ok:
                    stats['copied_success'] += 1
                    stats['copied_bytes'] += f['size_bytes']
                    status_log = 'BERHASIL PINDAH (Dari Shortcut)' if f['is_shortcut'] else 'BERHASIL PINDAH'
                    print(
                        f"  ✅ [{idx}/{total_batch}]{tag_sc} {f['display_name']} "
                        f"({size_label} • {elapsed:.1f}d)"
                    )
                    record_report(
                        path=f['full_path'],
                        item_type=tipe,
                        status=status_log,
                        size_bytes=f['size_raw'] if f['size_raw'] is not None else '-',
                        owner_label=f['owner_label'],
                        source_id=f['source_item_id'],
                        target_id=f['effective_id'] if f['is_shortcut'] else '',
                        note=f['note'],
                    )
                else:
                    stats['failed_copy'] += 1
                    print(
                        f"  ❌ [{idx}/{total_batch}]{tag_sc} Gagal menyalin {f['display_name']}: {detail}"
                    )
                    record_report(
                        path=f['full_path'],
                        item_type=tipe,
                        status='GAGAL PINDAH',
                        size_bytes=f['size_raw'] if f['size_raw'] is not None else '-',
                        owner_label=f['owner_label'],
                        source_id=f['source_item_id'],
                        target_id=f['effective_id'] if f['is_shortcut'] else '',
                        note=detail,
                    )

                if idx < total_batch and copy_delay > 0:
                    time.sleep(copy_delay)
    else:
        print("  ℹ️  Tidak ada file baru yang perlu dipindahkan di level folder ini.")

    # ---------- TAHAP 3: LANJUT KE SUBFOLDER & SHORTCUT FOLDER ----------
    for child in child_folders:
        child_effective_id = child['effective_folder_id']
        child_type = 'Shortcut Folder' if child['is_shortcut'] else 'Folder'

        # Deteksi shortcut melingkar (cycle)
        if child_effective_id in active_ancestors:
            stats['skipped_loops'] += 1
            print(f"  🔁 [SKIP LOOP] Shortcut folder mengarah ke folder induk: '{child['full_path']}'")
            record_report(
                path=child['full_path'],
                item_type=child_type,
                status='SKIP LOOP (Shortcut ke Induk)',
                size_bytes='-',
                owner_label=child['owner_label'],
                source_id=child['source_item_id'],
                target_id=child_effective_id if child['is_shortcut'] else '',
                note='Terdeteksi referensi melingkar',
            )
            continue

        if child['target_is_mine']:
            folder_status = 'SUDAH PINDAH (Owner Target)' if child['is_shortcut'] else 'SUDAH PINDAH (Owner)'
        elif MODE == 1:
            folder_status = 'BELUM PINDAH'
        else:
            folder_status = 'PROSES PINDAH (Shortcut Folder)' if child['is_shortcut'] else 'PROSES PINDAH'

        target_name = (child.get('target_meta') or {}).get('name', child['display_name'])
        folder_note = (
            f"Target: {target_name}" if child['is_shortcut'] and target_name != child['display_name']
            else ('Shortcut Folder' if child['is_shortcut'] else '')
        )

        record_report(
            path=child['full_path'],
            item_type=child_type,
            status=folder_status,
            size_bytes='-',
            owner_label=child['owner_label'],
            source_id=child['source_item_id'],
            target_id=child_effective_id if child['is_shortcut'] else '',
            note=folder_note,
        )

        child_target_id = check_or_create_folder_at_target(
            child['display_name'],
            target_folder_id,
            target_maps,
        )

        process_folder_focused(
            source_folder_id=child_effective_id,
            target_folder_id=child_target_id,
            current_path=child['full_path'],
            folder_meta_info=child,
            active_ancestors=active_ancestors | {child_effective_id},
        )


# ================= CSV & DASHBOARD ===============
def simpan_laporan_csv(file_log=CSV_FILENAME):
    headers = [
        'Path File/Folder',
        'Tipe',
        'Status Pindah',
        'Ukuran',
        'Owner Asal',
        'Google Drive ID Asal',
        'Target ID (Shortcut)',
        'Keterangan',
    ]
    with open(file_log, mode='w', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(laporan_data)
    print(f"\n💾 Laporan berhasil disimpan ke '{file_log}' ({len(laporan_data)} baris data).")


def tampilkan_ringkasan(elapsed_seconds, status_akhir='SELESAI'):
    mode_label = 'MODE 1 (Hanya Verify)' if MODE == 1 else 'MODE 2 (Verify & Langsung Pindahkan)'
    durasi_str = format_duration(elapsed_seconds)
    copied_size_str = format_bytes(stats['copied_bytes'])
    pending_size_str = format_bytes(stats['pending_bytes'])

    line = '═' * 66
    print(f"\n{line}")
    print(f"📊 RINGKASAN OPERASI — {status_akhir}")
    print(line)
    print(f"  Mode Operasi         : {mode_label}")
    print(f"  Total Waktu          : {durasi_str}")
    print(f"  Folder Dipindai      : {stats['folders_scanned']} ({stats['shortcut_folders_scanned']} shortcut folder)")
    print(f"  File Dianalisis      : {stats['files_scanned']} ({stats['shortcut_files_scanned']} shortcut file)")
    print(f"  Sudah Pindah (Owner) : {stats['already_owned']} file")
    print(f"  Sudah Pindah (Dup.)  : {stats['already_duplicated']} file")
    if MODE == 2:
        print(f"  Berhasil Dipindahkan : {stats['copied_success']} file ({copied_size_str})")
    else:
        print(f"  Belum Pindah         : {stats['pending_transfer']} file ({pending_size_str})")
    print(f"  Gagal / Tidak Disalin: {stats['failed_copy']} file")
    print(f"  Shortcut Rusak/Akses : {stats['broken_shortcuts']} item")
    print(f"  Shortcut Loop Skip   : {stats['skipped_loops']} folder")
    print(f"  File Laporan CSV     : {CSV_FILENAME}")
    print(line)

    if HAS_IPYTHON_DISPLAY:
        accent = '#16a34a' if status_akhir == 'SELESAI' and stats['failed_copy'] == 0 else '#d97706'
        if status_akhir.startswith('TERHENTI'):
            accent = '#dc2626'
        kpi_main_label = 'Berhasil Dipindahkan' if MODE == 2 else 'Belum Pindah'
        kpi_main_value = (
            f"{stats['copied_success']} ({copied_size_str})"
            if MODE == 2
            else f"{stats['pending_transfer']} ({pending_size_str})"
        )
        card_html = f"""
        <div style="font-family:Inter,system-ui,-apple-system,sans-serif;max-width:720px;border:1px solid #e2e8f0;border-left:5px solid {accent};border-radius:10px;padding:16px 20px;background:#ffffff;color:#0f172a;box-shadow:0 2px 8px rgba(15,23,42,0.06);margin-top:8px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <div style="font-size:15px;font-weight:700;">📊 Ringkasan Transfer Ownership — {html.escape(status_akhir)}</div>
            <div style="font-size:12px;color:#475569;background:#f1f5f9;padding:3px 10px;border-radius:999px;">{html.escape(mode_label)}</div>
          </div>
          <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:12px;">
            <div style="background:#f8fafc;border-radius:8px;padding:10px;">
              <div style="font-size:11px;color:#64748b;">Folder Dipindai</div>
              <div style="font-size:18px;font-weight:700;">{stats['folders_scanned']}</div>
              <div style="font-size:11px;color:#64748b;">{stats['shortcut_folders_scanned']} shortcut</div>
            </div>
            <div style="background:#f8fafc;border-radius:8px;padding:10px;">
              <div style="font-size:11px;color:#64748b;">File Dianalisis</div>
              <div style="font-size:18px;font-weight:700;">{stats['files_scanned']}</div>
              <div style="font-size:11px;color:#64748b;">{stats['shortcut_files_scanned']} shortcut</div>
            </div>
            <div style="background:#f0fdf4;border-radius:8px;padding:10px;">
              <div style="font-size:11px;color:#15803d;">Sudah Pindah</div>
              <div style="font-size:18px;font-weight:700;color:#166534;">{stats['already_owned'] + stats['already_duplicated']}</div>
              <div style="font-size:11px;color:#15803d;">{stats['already_owned']} owner • {stats['already_duplicated']} dup</div>
            </div>
            <div style="background:#eff6ff;border-radius:8px;padding:10px;">
              <div style="font-size:11px;color:#1d4ed8;">{html.escape(kpi_main_label)}</div>
              <div style="font-size:16px;font-weight:700;color:#1e40af;">{html.escape(kpi_main_value)}</div>
              <div style="font-size:11px;color:#1d4ed8;">Durasi: {html.escape(durasi_str)}</div>
            </div>
          </div>
          <div style="font-size:12px;color:#475569;border-top:1px solid #e2e8f0;padding-top:8px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;">
            <span>Gagal: <b>{stats['failed_copy']}</b> • Shortcut Rusak: <b>{stats['broken_shortcuts']}</b> • Loop Skip: <b>{stats['skipped_loops']}</b></span>
            <span>Laporan: <code>{html.escape(CSV_FILENAME)}</code></span>
          </div>
        </div>
        """
        display(HTML(card_html))


def tampilkan_info_akun():
    """Tampilkan banner akun aktif & sisa kuota penyimpanan Google Drive."""
    try:
        about = execute_with_retry(
            lambda: drive_service.about().get(fields='user(displayName,emailAddress),storageQuota').execute(),
            action_desc='mengambil info akun Google Drive',
        )
        user = about.get('user') or {}
        quota = about.get('storageQuota') or {}
        usage = safe_int(quota.get('usage'), 0)
        limit = safe_int(quota.get('limit'), 0)
        if limit > 0:
            sisa = max(0, limit - usage)
            quota_str = f"{format_bytes(usage)} / {format_bytes(limit)} (Sisa: {format_bytes(sisa)})"
        else:
            quota_str = f"Terpakai: {format_bytes(usage)} (Tanpa batas)"

        print('═' * 66)
        print('🔐 AKUN TUJUAN AKTIF (PASTIKAN INI AKUN PENERIMA OWNERSHIP)')
        print('═' * 66)
        print(f"  Nama  : {user.get('displayName', '-')}")
        print(f"  Email : {user.get('emailAddress', '-')}")
        print(f"  Kuota : {quota_str}")
        print('═' * 66)
    except Exception as exc:
        print(f"⚠️ Tidak dapat membaca info akun/kuota: {exc}")


def resolve_root_folder(folder_id, label):
    """Validasi root folder (otomatis resolve jika root ID adalah shortcut folder)."""
    meta = fetch_file_metadata(folder_id)
    if meta.get('trashed'):
        raise ValueError(f"{label} ({folder_id}) berada di Trash/Sampah!")

    is_shortcut = meta.get('mimeType') == MIME_SHORTCUT
    if is_shortcut:
        resolved = resolve_shortcut(meta)
        if not resolved['ok']:
            raise ValueError(
                f"{label} adalah shortcut bermasalah ({resolved['error_status']}): {resolved['error_detail']}"
            )
        if not resolved['is_folder']:
            raise ValueError(f"{label} adalah shortcut yang tidak mengarah ke sebuah folder!")
        target_meta = resolved['target_meta']
        return {
            'source_item_id': meta['id'],
            'effective_folder_id': resolved['target_id'],
            'display_name': meta.get('name', 'Folder_Utama'),
            'is_shortcut': True,
            'owner_label': get_owner_label(target_meta),
            'target_is_mine': is_owned_by_me(target_meta),
            'target_meta': target_meta,
        }

    if meta.get('mimeType') != MIME_FOLDER:
        raise ValueError(f"{label} ({folder_id}) bukan sebuah folder Google Drive!")

    return {
        'source_item_id': meta['id'],
        'effective_folder_id': meta['id'],
        'display_name': meta.get('name', 'Folder_Utama'),
        'is_shortcut': False,
        'owner_label': get_owner_label(meta),
        'target_is_mine': is_owned_by_me(meta),
        'target_meta': meta,
    }


# ================= MODE SELECTION ================
def bersihkan_pilihan_mode(raw_text):
    """Bersihkan karakter tersembunyi dari input() Colab dan kembalikan '1', '2', atau None."""
    normalized = unicodedata.normalize('NFKC', str(raw_text))
    digits_only = re.sub(r'[^0-9]', '', normalized)
    if digits_only in ('1', '2'):
        return digits_only
    return None


def pilih_mode_operasi():
    """Ambil mode dari dropdown MODE_OPERASI atau input manual dengan sanitasi & retry."""
    preset = str(MODE_OPERASI).strip()
    if preset.startswith('1'):
        print(f"\n🎛️ Mode dipilih dari Form Colab: {preset}")
        return 1
    if preset.startswith('2'):
        print(f"\n🎛️ Mode dipilih dari Form Colab: {preset}")
        return 2

    print("\nSilahkan pilih operasi yang ingin dijalankan:")
    print("1. Hanya VERIFY file & folder (Bandingkan Source & Tujuan + Analisis Shortcut)")
    print("2. VERIFY 1 Folder & LANGSUNG PINDAHKAN (Termasuk Shortcut Folder & File)")
    print("-" * 66)

    max_attempts = 3
    for attempt in range(1, max_attempts + 1):
        try:
            raw = input("Masukkan angka pilihan (1 atau 2): ")
        except EOFError:
            print(
                "\n⚠️ Input tidak tersedia (EOF). Menggunakan Mode Aman (1. Hanya Verify).\n"
                "💡 Gunakan dropdown MODE_OPERASI di Form Colab agar tidak perlu input manual."
            )
            return 1

        cleaned = bersihkan_pilihan_mode(raw)
        if cleaned == '1':
            return 1
        if cleaned == '2':
            return 2

        sisa = max_attempts - attempt
        print(f"⚠️ Pilihan tidak valid. Input terbaca secara mentah: {repr(raw)}")
        if sisa > 0:
            print(f"   Silahkan ketik angka 1 atau 2 saja ({sisa} percobaan tersisa).")

    print(
        "\n⚠️ Gagal membaca pilihan yang valid setelah 3 percobaan. "
        "Menggunakan Mode Aman (1. Hanya Verify).\n"
        "💡 Disarankan pilih mode langsung lewat dropdown MODE_OPERASI di Form Colab."
    )
    return 1


# ================= MAIN EXECUTION ================
def main():
    global MODE, drive_service
    reset_runtime_state()
    t_global_start = time.time()
    scan_started = False
    status_akhir = 'SELESAI'

    try:
        source_id = extract_drive_id(SOURCE_FOLDER_ID, 'SOURCE_FOLDER_ID')
        target_id = extract_drive_id(TARGET_FOLDER_ID, 'TARGET_FOLDER_ID')

        drive_service = build_drive_service()
        tampilkan_info_akun()

        MODE = pilih_mode_operasi()
        if MODE == 1:
            print("\n▶️ Menjalankan MODE 1: Hanya Verifikasi & Pembuatan Laporan (Read-Only)...")
        else:
            print("\n▶️ Menjalankan MODE 2: Fokus 1 Folder (Verify → Langsung Pindahkan)...")

        print("-" * 66)
        print("⏳ Memvalidasi folder sumber & tujuan...")

        src_info = resolve_root_folder(source_id, 'SOURCE_FOLDER_ID')
        dst_info = resolve_root_folder(target_id, 'TARGET_FOLDER_ID')

        if src_info['effective_folder_id'] == dst_info['effective_folder_id']:
            raise ValueError('SOURCE_FOLDER_ID dan TARGET_FOLDER_ID mengarah ke folder yang sama!')

        if is_folder_descendant(dst_info['effective_folder_id'], src_info['effective_folder_id']):
            raise ValueError(
                'TARGET_FOLDER_ID berada di dalam SOURCE_FOLDER_ID! '
                'Pilih folder tujuan di luar folder sumber untuk mencegah salinan berulang.'
            )

        if MODE == 2:
            can_add = (dst_info['target_meta'].get('capabilities') or {}).get('canAddChildren', True)
            if not can_add:
                raise PermissionError(
                    f"Akun aktif tidak memiliki izin menulis (Editor) pada TARGET_FOLDER_ID "
                    f"('{dst_info['display_name']}')."
                )

        source_root_name = src_info['display_name']
        print(f"  📥 Source : '{source_root_name}' ({'Shortcut Folder' if src_info['is_shortcut'] else 'Folder Asli'})")
        print(f"  📤 Target : '{dst_info['display_name']}' (Folder Wadah Tujuan)")

        print("⏳ Menyiapkan struktur root folder tujuan...")
        root_target_maps = map_single_folder_items(dst_info['effective_folder_id'])
        final_root_target_id = check_or_create_folder_at_target(
            source_root_name,
            dst_info['effective_folder_id'],
            root_target_maps,
        )

        if MODE == 1 and final_root_target_id is None:
            print(
                f"  ℹ️  Folder '{source_root_name}' belum ada di folder tujuan "
                "(verifikasi tetap dilanjutkan tanpa membuat folder)."
            )

        scan_started = True
        process_folder_focused(
            source_folder_id=src_info['effective_folder_id'],
            target_folder_id=final_root_target_id,
            current_path=source_root_name,
            folder_meta_info=src_info,
            active_ancestors={src_info['effective_folder_id']},
        )

    except StorageQuotaFullError as error:
        status_akhir = 'TERHENTI (Kuota Penuh)'
        print(f"\n🛑 {error}")
        print("💡 Kosongkan penyimpanan akun tujuan atau upgrade kuota, lalu jalankan ulang (file yang sudah pindah akan dilewati otomatis).")
    except KeyboardInterrupt:
        status_akhir = 'TERHENTI (Dibatalkan Pengguna)'
        print("\n🛑 Operasi dihentikan oleh pengguna. Menyimpan laporan parsial...")
    except HttpError as error:
        status_akhir = 'TERHENTI (Error API)'
        print(f"\n❌ Error fatal saat mengakses Google Drive API: {error}")
    except Exception as exc:
        status_akhir = 'TERHENTI (Error Sistem)'
        print(f"\n❌ Terjadi kesalahan: {exc}")
    finally:
        if scan_started:
            simpan_laporan_csv()
            tampilkan_ringkasan(time.time() - t_global_start, status_akhir=status_akhir)
            if status_akhir == 'SELESAI':
                print("\n🎉 Operasi selesai dengan sukses!")


if __name__ == '__main__':
    main()
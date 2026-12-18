"""Review & optionally remove specifically identified bad paired captures.

Default is DRY RUN. Targets P05: 6,7,8,9 and P06: 6 for session
'dua_tangan'. Each pair is identified by a shared captured_at_utc and its
TWO per-hand labels (5 + n). Do not use --apply until poses are verified.

No labels are guessed or relabelled. A timestamped full-file backup is made
before any modification. This tool is specific to the reviewed 2026 dataset.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import shutil
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

TARGETS = {'P05': {'6', '7', '8', '9'}, 'P06': {'6'}}
EXPECTED_PAIRS_PER_CLASS = 25


def pair_gesture(labels):
    if len(labels) != 2 or '5' not in labels:
        return None
    other = labels[0] if labels[1] == '5' else labels[1]
    if other not in {'1','2','3','4','5'}:
        return None
    return str(5 + int(other))


def plan_removal(rows):
    grouped = defaultdict(list)
    for i, row in enumerate(rows):
        if row.get('participant_id') in TARGETS and row.get('session_id') == 'dua_tangan':
            grouped[(row['participant_id'], row['captured_at_utc'])].append(i)
    remove_indices = set()
    counts = Counter()
    for (participant, stamp), indices in grouped.items():
        labels = [rows[i]['label'] for i in indices]
        gesture = pair_gesture(labels)
        if gesture in TARGETS[participant]:
            counts[(participant, gesture)] += 1
            remove_indices.update(indices)
        elif len(indices) != 2:
            raise ValueError(f'Pencatatan tak lengkap untuk {participant} {stamp}: {len(indices)} baris. Tidak melakukan perubahan.')
    issues = []
    for participant, targets in TARGETS.items():
        for gesture in sorted(targets):
            found = counts[(participant, gesture)]
            if found != EXPECTED_PAIRS_PER_CLASS:
                issues.append(f'{participant} gestur {gesture}: ditemukan {found}, diharapkan {EXPECTED_PAIRS_PER_CLASS} pasangan')
    return remove_indices, counts, issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', default='data/gestures/landmarks.csv')
    parser.add_argument('--apply', action='store_true', help='Benar-benar menghapus baris setelah diperiksa')
    parser.add_argument('--i-verified-poses', action='store_true', help='Konfirmasi bahwa foto/pose asli telah diverifikasi')
    args = parser.parse_args()
    path = Path(args.dataset)
    if not path.is_file():
        parser.error('Dataset tidak ditemukan: ' + str(path))
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames
        required = {'participant_id','session_id','label','captured_at_utc'}
        if not header or not required.issubset(header):
            parser.error('Struktur CSV tidak sesuai. Wajib: ' + ', '.join(sorted(required)))
        rows = list(reader)
    try:
        to_remove,counts,issues = plan_removal(rows)
    except ValueError as exc:
        parser.error(str(exc))
    print('=== PEMERIKSAAN REKAMAN DUA TANGAN ===')
    for participant in sorted(TARGETS):
        for gesture in sorted(TARGETS[participant]):
            print(f'{participant}, gestur {gesture}: {counts[(participant,gesture)]} pasangan')
    print(f'Baris yang ditandai: {len(to_remove)} dari {len(rows)}')
    print('Target hanya sesi dua_tangan. Sesi satu_tangan dan angka 10 tidak disentuh.')
    if issues:
        print('PENGECEKAN GAGAL:')
        for issue in issues:
            print('  - ' + issue)
        print('Data TIDAK diubah. Periksa laporan dan jumlah pasangan dulu.')
        return 2
    if not args.apply:
        print('MODE PRATINJAU (DRY RUN). Dataset TIDAK diubah.')
        print('Jika sudah memverifikasi pose, jalankan ulang dengan --apply --i-verified-poses.')
        return 0
    if not args.i_verified_poses:
        parser.error('Untuk menerapkan, sertakan --i-verified-poses setelah memverifikasi pose.')
    if len(to_remove) != 2 * EXPECTED_PAIRS_PER_CLASS * sum(map(len,TARGETS.values())):
        parser.error('Jumlah baris target tak sesuai ekspektasi; perubahan dibatalkan.')
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    backup = path.with_name(f'{path.stem}.backup_sebelum_perbaikan_{timestamp}{path.suffix}')
    shutil.copy2(path, backup)
    print('Cadangan penuh:', backup)
    original_hash = hashlib.sha256(backup.read_bytes()).hexdigest()
    print('SHA-256 data asli:', original_hash[:20])
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='', suffix='.tmp',
                                     prefix='landmarks_clean_', dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        writer=csv.DictWriter(f, fieldnames=header, extrasaction='raise')
        writer.writeheader()
        writer.writerows(row for i,row in enumerate(rows) if i not in to_remove)
    try:
        # Verify post-write count before atomically replacing the original.
        with tmp.open('r', encoding='utf-8', newline='') as f:
            remaining=list(csv.DictReader(f))
        if len(remaining) != len(rows)-len(to_remove):
            raise RuntimeError('Verifikasi jumlah baris gagal; dataset tidak diganti.')
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    print(f'BERHASIL: menghapus {len(to_remove)} baris dari sesi salah label. Sisa {len(remaining)} baris.')
    print('Sekarang rekam ulang gestur 6-9 P05 dan gestur 6 P06, lalu train ulang.')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())

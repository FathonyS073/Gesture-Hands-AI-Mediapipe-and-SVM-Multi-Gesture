"""Visual inspection of paired MediaPipe landmarks without changing the CSV.

Example from the FILKOM project root:
    python scripts/review_two_hand_landmarks.py --participant P05
    python scripts/review_two_hand_landmarks.py --participant P06 --per-gesture 4

The output is a contact sheet of landmark skeletons, NOT original camera frames.
This review cannot automatically certify correct labels: inspect the depicted
thumb/index/finger shapes and (where available) compare against capture logs.
"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path

CONNECTIONS = (
    (0, 1, 2, 3, 4), (0, 5, 6, 7, 8), (0, 9, 10, 11, 12),
    (0, 13, 14, 15, 16), (0, 17, 18, 19, 20),
)
COLORS = ((24, 125, 250), (45, 145, 55), (187, 95, 27),
          (170, 65, 160), (190, 125, 18))  # OpenCV BGR
GESTURES = ('6', '7', '8', '9', '10')


def get_pairs(path: Path, participant: str, session: str):
    with path.open('r', encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        required = {'participant_id', 'session_id', 'captured_at_utc', 'label'}
        required.update(f'{axis}{idx}' for idx in range(21) for axis in ('x','y','z'))
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError('Kolom CSV belum lengkap atau tidak cocok dengan proyek.')
        events = defaultdict(list)
        for line, row in enumerate(reader, 2):
            if row['participant_id'] == participant and row['session_id'] == session:
                try:
                    points = [(float(row[f'x{i}']), float(row[f'y{i}'])) for i in range(21)]
                except (ValueError, TypeError, KeyError) as exc:
                    raise ValueError(f'Koordinat pada baris {line} tidak valid.') from exc
                events[row['captured_at_utc']].append((row['label'], points, line))
    by_number = defaultdict(list)
    unexpected = 0
    for timestamp, hands in sorted(events.items()):
        if len(hands) != 2:
            unexpected += 1
            continue
        hand_labels = sorted(str(hand[0]) for hand in hands)
        if '5' not in hand_labels:
            unexpected += 1
            continue
        other = hand_labels[0] if hand_labels[1] == '5' else hand_labels[1]
        if other not in ('1','2','3','4','5'):
            unexpected += 1
            continue
        num = str(5+int(other))
        by_number[num].append((timestamp, hands))
    return by_number, unexpected


def choose_even(values, n):
    if not values:
        return []
    if len(values) <= n:
        return values
    if n == 1:
        return [values[len(values)//2]]
    return [values[round(k*(len(values)-1)/(n-1))] for k in range(n)]


def draw_tile(cv2, np, canvas, x0, y0, width, height, pair, gesture):
    cv2.rectangle(canvas,(x0,y0),(x0+width-2,y0+height-2),(218,226,234),1)
    cv2.putText(canvas, f'Angka {gesture}: 5 + {int(gesture)-5}',
                (x0+12,y0+27),cv2.FONT_HERSHEY_SIMPLEX,.65,(24,42,55),2,cv2.LINE_AA)
    if pair is None:
        cv2.putText(canvas,'TIDAK ADA DATA',(x0+12,y0+75),
                    cv2.FONT_HERSHEY_SIMPLEX,.6,(0,0,190),2,cv2.LINE_AA)
        return
    timestamp, hands = pair
    cv2.putText(canvas,f'Waktu UTC: {timestamp[:19]}',(x0+12,y0+49),
                cv2.FONT_HERSHEY_SIMPLEX,.4,(80,80,80),1,cv2.LINE_AA)
    # Coordinates are stored in camera-frame orientation, while capture preview
    # is mirrored with cv2.flip(frame, 1); hence x_preview = 1 - x_raw.
    margin=10
    top=y0+61
    bottom=y0+height-31
    plot_h=bottom-top
    for label, coords, line in hands:
        xy=[(int(x0+margin+(1-x)*(width-2*margin)),
             int(top+y*plot_h)) for x,y in coords]
        for sequence, color in zip(CONNECTIONS,COLORS):
            for a,b in zip(sequence, sequence[1:]):
                cv2.line(canvas, xy[a], xy[b], color, 3,cv2.LINE_AA)
            cv2.circle(canvas,xy[sequence[-1]],5,color,-1,cv2.LINE_AA)
        for idx, p in enumerate(xy):
            cv2.circle(canvas,p,2,(36,44,56),-1,cv2.LINE_AA)
        wrist=xy[0]
        cx=max(x0+4,min(wrist[0]-8,x0+width-98))
        cy=max(y0+56,min(wrist[1]+15,y0+height-20))
        cv2.rectangle(canvas,(cx,cy-16),(cx+96,cy+5),(43,50,65),-1)
        cv2.putText(canvas,f'LABEL {label}',(cx+4,cy),
                    cv2.FONT_HERSHEY_SIMPLEX,.48,(255,255,255),1,cv2.LINE_AA)
    cv2.putText(canvas,'KIRI LAYAR',(x0+12,y0+height-7),
                cv2.FONT_HERSHEY_SIMPLEX,.43,(70,70,70),1,cv2.LINE_AA)
    cv2.putText(canvas,'KANAN LAYAR',(x0+width-133,y0+height-7),
                cv2.FONT_HERSHEY_SIMPLEX,.43,(70,70,70),1,cv2.LINE_AA)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--participant',required=True,help='Contoh: P05 atau P06')
    parser.add_argument('--session',default='dua_tangan')
    parser.add_argument('--per-gesture',type=int,default=3,help='Contoh per kelas (1–8)')
    parser.add_argument('--dataset',default='data/gestures/landmarks.csv')
    parser.add_argument('--output-dir',default='reports/review_landmarks')
    args=parser.parse_args()
    if args.per_gesture < 1 or args.per_gesture > 8:
        parser.error('--per-gesture harus 1 sampai 8')
    if not Path(args.dataset).is_file():
        parser.error('CSV tidak ditemukan: '+args.dataset)
    import cv2
    import numpy as np
    grouped, unexpected=get_pairs(Path(args.dataset),args.participant,args.session)
    total=sum(map(len,grouped.values()))
    if total==0:
        parser.error('Tidak ada pasangan dua tangan sesuai partisipan/sesi. Cek --participant/--session.')
    tile_w,tile_h=410,330
    w,h=tile_w*5,85+tile_h*args.per_gesture+45
    canvas=np.full((h,w,3),255,np.uint8)
    cv2.putText(canvas,f'REVIEW LANDMARK DUA TANGAN | {args.participant} | sesi {args.session}',
                (18,34),cv2.FONT_HERSHEY_SIMPLEX,.83,(30,41,60),2,cv2.LINE_AA)
    cv2.putText(canvas,'Visualisasi landmark saja, BUKAN foto asli. Periksa pose dan LABEL tiap tangan.',
                (18,64),cv2.FONT_HERSHEY_SIMPLEX,.55,(66,70,85),1,cv2.LINE_AA)
    for col, number in enumerate(GESTURES):
        selection=choose_even(grouped[number],args.per_gesture)
        for row in range(args.per_gesture):
            item=selection[row] if row<len(selection) else None
            draw_tile(cv2,np,canvas,col*tile_w,85+row*tile_h,tile_w,tile_h,item,number)
    cv2.putText(canvas,'Label tidak dikoreksi otomatis. Konfirmasi masalah pada pose sebelum edit/rekam ulang.',
                (18,h-15),cv2.FONT_HERSHEY_SIMPLEX,.56,(42,42,148),1,cv2.LINE_AA)
    out=Path(args.output_dir)
    out.mkdir(parents=True,exist_ok=True)
    dest=out/f'{args.participant}_review_dua_tangan.png'
    if not cv2.imwrite(str(dest),canvas):
        parser.error('Gagal menyimpan gambar review. Periksa izin folder output.')
    print('Partisipan:',args.participant)
    print('Pasangan per kelas:', ', '.join(f'{num}={len(grouped[num])}' for num in GESTURES))
    print('Event tidak lengkap/format tak sesuai:',unexpected)
    print('Gambar review tersimpan:',dest)
    print('PERHATIAN: label dan prediksi model tidak membuktikan pose benar; cek visual landmark dan protokol asli.')


if __name__=='__main__':
    main()

"""Collect CONSENTED, pseudonymous, one-hand MediaPipe landmark samples.

Examples:
  python scripts/capture_gesture_dataset.py --participant P01 --label 1 --session pagi
  python scripts/capture_gesture_dataset.py --participant P01 --label THUMBS_UP

Only normalized landmarks/labels are written; NO video or images are saved.
"""
from __future__ import annotations
import argparse
import csv
import re
import sys
import time
from datetime import datetime,timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.services.gesture_features import (RAW_COLUMNS,feature_vector,raw_point_values)
from app.services.ml_classifier import CLASS_LABELS
from app.services.hand_landmarker import LandmarkEngine

COLUMNS=('participant_id','session_id','label','captured_at_utc','handedness',*RAW_COLUMNS)


def collect(args:argparse.Namespace)->None:
    import cv2
    import numpy as np
    if not args.consent:
        raise SystemExit('Wajib meminta persetujuan peserta sebelum merekam landmark: tambahkan --consent.')
    if not re.fullmatch(r'[A-Za-z0-9_-]{2,32}',args.participant):
        raise SystemExit('Gunakan ID samaran (contoh P01), bukan nama, panjang 2–32 karakter.')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,32}',args.session):
        raise SystemExit('ID sesi tidak valid.')
    dest=Path(args.output)
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists() and dest.stat().st_size:
        with dest.open(newline='',encoding='utf-8') as fh:
            if next(csv.reader(fh),None)!=list(COLUMNS):
                raise SystemExit('Format kolom dataset lama berbeda. Gunakan path CSV baru.')
    camera=cv2.VideoCapture(args.camera,cv2.CAP_DSHOW if sys.platform=='win32' else cv2.CAP_ANY)
    if not camera.isOpened():
        camera.release()
        raise SystemExit('Tidak dapat membuka webcam: cek indeks --camera.')
    engine=None
    recorded=0
    active=False
    last_time=0.0
    last_feature=None
    try:
        engine=LandmarkEngine()
        with dest.open('a',newline='',encoding='utf-8') as fh:
            writer=csv.DictWriter(fh,fieldnames=COLUMNS)
            if dest.stat().st_size==0:
                writer.writeheader()
            while recorded<args.samples:
                ok,frame=camera.read()
                if not ok:
                    raise RuntimeError('Webcam berhenti mengirim frame.')
                rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
                hands=engine.detect(np.ascontiguousarray(rgb))
                now=time.monotonic()
                status='Tampilkan tepat SATU tangan'
                if len(hands)==1:
                    hand=hands[0]
                    try:
                        features=feature_vector(hand.points)
                        enough_change=(last_feature is None or
                            np.linalg.norm(np.array(features)-np.array(last_feature)) >= args.min_change)
                        if active and now-last_time>=args.interval and enough_change:
                            raw=raw_point_values(hand.points)
                            row={'participant_id':args.participant,'session_id':args.session,
                                 'label':args.label,
                                 'captured_at_utc':datetime.now(timezone.utc).isoformat(),
                                 'handedness':hand.handedness}
                            row.update(dict(zip(RAW_COLUMNS,raw)))
                            writer.writerow(row)
                            fh.flush()
                            recorded+=1
                            last_time=now
                            last_feature=features
                        status='OK - ubah sedikit orientasi/jarak untuk variasi' if active else 'SPACE untuk merekam'
                    except ValueError:
                        status='Landmark tidak valid, ubah posisi'
                elif len(hands)>1:
                    status='DUA tangan terdeteksi: hanya satu tangan per sampel'
                view=cv2.flip(frame,1)
                cv2.rectangle(view,(0,0),(view.shape[1],105),(26,32,45),-1)
                for y,text in ((28,f'Label: {args.label}  |  Subjek: {args.participant}  |  {recorded}/{args.samples}'),
                               (55,status),
                               (82,'SPACE: mulai/jeda  |  Q/ESC: selesai')):
                    cv2.putText(view,text,(12,y),cv2.FONT_HERSHEY_SIMPLEX,.56,(245,245,245),2)
                cv2.imshow('FILKOM - Pengambilan Dataset Landmark',view)
                key=cv2.waitKey(1)&0xFF
                if key in (ord('q'),27): break
                if key==32:
                    active=not active
                    last_feature=None
                    last_time=0.0
    finally:
        if engine is not None:engine.close()
        camera.release()
        cv2.destroyAllWindows()
    print(f'Tersimpan {recorded} sampel baru untuk label {args.label} pada {dest}.')


def main():
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--participant',required=True,help='Kode anonim misalnya P01')
    parser.add_argument('--label',required=True,choices=CLASS_LABELS)
    parser.add_argument('--session',default='sesi1')
    parser.add_argument('--samples',type=int,default=25)
    parser.add_argument('--camera',type=int,default=0)
    parser.add_argument('--interval',type=float,default=.40,help='Jarak waktu minimum antar sampel (detik)')
    parser.add_argument('--min-change',type=float,default=.015,help='Perubahan fitur minimum')
    parser.add_argument('--output',default='data/gestures/landmarks.csv')
    parser.add_argument('--consent',action='store_true',help='Konfirmasi izin pengumpulan landmark dari peserta')
    args=parser.parse_args()
    if args.samples<1 or args.interval<=0 or args.min_change<0:
        parser.error('--samples harus >0, --interval >0, --min-change >=0')
    collect(args)

if __name__=='__main__':main()

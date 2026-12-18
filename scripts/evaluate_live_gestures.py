"""Independent real-webcam gesture trial logger (NO image/video recording).

Run one command per intended gesture and participant. Press SPACE to begin each
trial; keep the pose during the indicated duration. Allows counting failures
for the difficult TWO-HAND digits 6–10, not just per-hand model accuracy.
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
from config import SVM_MODEL_FILE
from app.services.hand_landmarker import LandmarkEngine
from app.services.gesture_stabilizer import GestureStabilizer
from app.services.ml_classifier import GesturePredictor

LABELS=tuple(map(str,range(1,11)))+('FIST','THUMBS_UP')
FIELDS=('participant_id','session_id','mode','true_label','predicted_label',
        'correct','trial','frames','fraction_expected_hands_detected',
        'fraction_frames_recognized','mean_inference_ms','measured_at_utc')


def run(args):
    import cv2
    import numpy as np
    if not args.consent:
        raise SystemExit('Rekam hasil pengujian hanya setelah persetujuan peserta: --consent.')
    if not re.fullmatch(r'[A-Za-z0-9_-]{2,32}',args.participant):
        raise SystemExit('Gunakan kode anonim seperti P01, bukan nama pribadi.')
    predictor=GesturePredictor(SVM_MODEL_FILE if args.mode=='svm' else Path('__baseline_only__.joblib'),args.threshold)
    if args.mode=='svm' and predictor.model is None:
        raise SystemExit('Model SVM belum dilatih. Jalankan scripts/train_gesture_svm.py.')
    camera=cv2.VideoCapture(args.camera,cv2.CAP_DSHOW if sys.platform=='win32' else cv2.CAP_ANY)
    if not camera.isOpened():
        camera.release()
        raise SystemExit('Webcam tidak ditemukan.')
    dest=Path(args.output)
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists() and dest.stat().st_size:
        with dest.open(newline='',encoding='utf-8') as fh:
            if next(csv.reader(fh),None)!=list(FIELDS):
                raise SystemExit('Format CSV hasil uji tidak cocok.')
    engine=None
    trial=0
    active=False
    started=0.0
    stabilizer=GestureStabilizer(duration=args.stability,min_frames=4,min_confidence=args.threshold)
    prediction='UNKNOWN'
    expected_hands=2 if args.label in ('6','7','8','9','10') else 1
    num_frames=0
    count_expected=0
    recognized_frames=0
    latency_sum=0.0
    try:
        engine=LandmarkEngine()
        with dest.open('a',newline='',encoding='utf-8') as fh:
            writer=csv.DictWriter(fh,fieldnames=FIELDS)
            if dest.stat().st_size==0:writer.writeheader()
            while trial<args.trials:
                ok,frame=camera.read()
                if not ok:raise RuntimeError('Webcam gagal membaca frame.')
                start=time.monotonic()
                rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
                hands=engine.detect(np.ascontiguousarray(rgb))
                result=predictor.predict(hands)
                elapsed_ms=(time.monotonic()-start)*1000
                if active:
                    num_frames+=1
                    count_expected+=int(len(hands)==expected_hands)
                    recognized_frames+=int(result.label==args.label)
                    latency_sum+=elapsed_ms
                    out=stabilizer.feed(result.label,result.confidence,time.monotonic())
                    if out is not None:prediction=out
                    if time.monotonic()-started>=args.duration:
                        trial+=1
                        row={'participant_id':args.participant,'session_id':args.session,
                             'mode':args.mode,'true_label':args.label,
                             'predicted_label':prediction,'correct':int(prediction==args.label),
                             'trial':trial,'frames':num_frames,
                             'fraction_expected_hands_detected':round(count_expected/max(1,num_frames),4),
                             'fraction_frames_recognized':round(recognized_frames/max(1,num_frames),4),
                             'mean_inference_ms':round(latency_sum/max(1,num_frames),2),
                             'measured_at_utc':datetime.now(timezone.utc).isoformat()}
                        writer.writerow(row);fh.flush()
                        print(f"[{trial}/{args.trials}] expected={args.label}, predicted={prediction}, correct={row['correct']}, detection={row['fraction_expected_hands_detected']}")
                        active=False
                show=cv2.flip(frame,1)
                cv2.rectangle(show,(0,0),(show.shape[1],120),(25,35,48),-1)
                for y,text in ((28,f'Mode: {args.mode.upper()} | GT: {args.label} | trial {trial+1}/{args.trials}'),
                               (54,f'Hands: {len(hands)}/{expected_hands} | Pred: {result.label} | Stable: {prediction}'),
                               (80, f'Rekam {max(0,args.duration-(time.monotonic()-started)):.1f}s' if active else 'SPACE = mulai percobaan berikutnya'),
                               (106,'ESC/Q = selesai tanpa video atau foto tersimpan')):
                    cv2.putText(show,text,(12,y),cv2.FONT_HERSHEY_SIMPLEX,.50,(240,240,240),1)
                cv2.imshow('FILKOM - Uji Real-time Gestur',show)
                key=cv2.waitKey(1)&0xFF
                if key in (27,ord('q')):break
                if key==32 and not active:
                    stabilizer.reset()
                    prediction='UNKNOWN'
                    started=time.monotonic()
                    num_frames=count_expected=recognized_frames=0
                    latency_sum=0.0
                    active=True
    finally:
        if engine is not None:engine.close()
        camera.release();cv2.destroyAllWindows()
    print(f'{trial} trial tersimpan: {dest}')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--participant',required=True)
    p.add_argument('--session',default='uji1')
    p.add_argument('--label',required=True,choices=LABELS)
    p.add_argument('--mode',choices=('svm','rule'),default='svm')
    p.add_argument('--trials',type=int,default=10)
    p.add_argument('--duration',type=float,default=2.0)
    p.add_argument('--stability',type=float,default=.8)
    p.add_argument('--camera',type=int,default=0)
    p.add_argument('--threshold',type=float,default=.55)
    p.add_argument('--output',default='reports/live_trials.csv')
    p.add_argument('--consent',action='store_true')
    args=p.parse_args()
    if args.trials<1 or args.duration<=args.stability or not 0<args.threshold<1:
        p.error('trials >=1, durasi harus lebih lama dari stabilitas, threshold antara 0 dan 1')
    run(args)

if __name__=='__main__':main()

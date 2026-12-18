"""Capture paired 6–10 gestures and label the TWO hands individually for SVM.

IMPORTANT: With mirrored preview, put your five-finger hand on the requested
screen side; the other shows 1..5. Verify the actual pose before pressing SPACE.
Both rows per frame share participant ID, preventing subject leakage.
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
from app.services.hand_landmarker import LandmarkEngine
from app.services.gesture_features import feature_vector,raw_point_values,RAW_COLUMNS
from scripts.capture_gesture_dataset import COLUMNS


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--participant',required=True)
    p.add_argument('--label',required=True,choices=tuple(map(str,range(6,11))))
    p.add_argument('--five-position',choices=('left','right'),default='left',
                   help='Posisi tangan angka 5 pada preview yang tercermin')
    p.add_argument('--session',default='dua_tangan')
    p.add_argument('--samples',type=int,default=25,help='Jumlah pasangan (setiap pasangan menghasilkan dua baris)')
    p.add_argument('--camera',type=int,default=0)
    p.add_argument('--interval',type=float,default=.5)
    p.add_argument('--output',default='data/gestures/landmarks.csv')
    p.add_argument('--consent',action='store_true')
    args=p.parse_args()
    if not args.consent:p.error('Diperlukan persetujuan partisipan: --consent')
    if not re.fullmatch(r'[A-Za-z0-9_-]{2,32}',args.participant):
        p.error('Gunakan kode samaran (misalnya P01) panjang 2–32 karakter.')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,32}',args.session):p.error('ID sesi tidak valid')
    if args.samples<1 or args.interval<=0:p.error('samples >=1 dan interval >0')
    import cv2
    import numpy as np
    dest=Path(args.output);dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists() and dest.stat().st_size:
        with dest.open(newline='',encoding='utf-8') as fh:
            if next(csv.reader(fh),None)!=list(COLUMNS):
                p.error('Format dataset CSV tidak cocok.')
    cam=cv2.VideoCapture(args.camera,cv2.CAP_DSHOW if sys.platform=='win32' else cv2.CAP_ANY)
    if not cam.isOpened():
        cam.release();p.error('Webcam tidak tersedia.')
    engine=None;recorded=0;active=False;last_time=0.;last_features=None
    try:
        engine=LandmarkEngine()
        with dest.open('a',newline='',encoding='utf-8') as fh:
            writer=csv.DictWriter(fh,fieldnames=COLUMNS)
            if dest.stat().st_size==0:writer.writeheader()
            while recorded<args.samples:
                ok,bgr=cam.read()
                if not ok:raise RuntimeError('Webcam gagal mengirim frame.')
                rgb=cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB)
                hands=engine.detect(np.ascontiguousarray(rgb))
                status='Harus ada 2 tangan berjauhan'
                if len(hands)==2:
                    # The displayed webcam is MIRRORED, so x_display=1-x_input.
                    ordered=sorted(hands,key=lambda h:1-h.points[0].x)
                    distance=abs(ordered[0].points[0].x-ordered[1].points[0].x)
                    if distance>=.13:
                        labels=([('5',ordered[0]),(str(int(args.label)-5),ordered[1])]
                                if args.five_position=='left' else
                                [(str(int(args.label)-5),ordered[0]),('5',ordered[1])])
                        try:
                            features=np.concatenate([feature_vector(hand.points) for _,hand in labels])
                            enough_change=(last_features is None or
                                    np.linalg.norm(features-last_features)>.025)
                            if active and time.monotonic()-last_time>=args.interval and enough_change:
                                stamp=datetime.now(timezone.utc).isoformat()
                                for individual,hand in labels:
                                    row={'participant_id':args.participant,
                                         'session_id':args.session,'label':individual,
                                         'captured_at_utc':stamp,'handedness':hand.handedness}
                                    row.update(dict(zip(RAW_COLUMNS,raw_point_values(hand.points))))
                                    writer.writerow(row)
                                fh.flush()
                                recorded+=1
                                last_time=time.monotonic();last_features=features
                            status='Dua tangan OK - periksa pose 5 + '+str(int(args.label)-5)
                        except ValueError:
                            status='Landmark tidak valid'
                view=cv2.flip(bgr,1)
                # Make the label attached to each detected hand visible on
                # the MIRRORED webcam preview. This is a manual labeling cue,
                # not an automatic validation of which fingers are extended.
                if len(hands)==2:
                    ordered_preview=sorted(hands,key=lambda h:1-h.points[0].x)
                    per_hand=(['5',str(int(args.label)-5)]
                              if args.five_position=='left'
                              else [str(int(args.label)-5),'5'])
                    for order,(hand,expected) in enumerate(zip(ordered_preview,per_hand)):
                        xs=[int((1-p.x)*view.shape[1]) for p in hand.points]
                        ys=[int(p.y*view.shape[0]) for p in hand.points]
                        x1=max(0,min(xs)-12);y1=max(120,min(ys)-12)
                        x2=min(view.shape[1]-1,max(xs)+12)
                        y2=min(view.shape[0]-1,max(ys)+12)
                        color=(45,190,75) if expected=='5' else (255,185,45)
                        if x1<x2 and y1<y2:
                            cv2.rectangle(view,(x1,y1),(x2,y2),color,2)
                            tx=x1;ty=min(view.shape[0]-25,max(145,y1+20))
                            cv2.rectangle(view,(tx,ty-22),(min(tx+142,view.shape[1]-1),ty+6),(25,33,46),-1)
                            cv2.putText(view,'LABEL '+expected,(tx+4,ty),
                                        cv2.FONT_HERSHEY_SIMPLEX,.55,color,2,cv2.LINE_AA)
                cv2.rectangle(view,(0,0),(view.shape[1],119),(25,33,46),-1)
                for yy,txt in ((25,f'Gesture: {args.label} = 5 + {int(args.label)-5} | pair: {recorded}/{args.samples}'),
                               (51,f'Screen {args.five_position.upper()}=5 | Screen '+('RIGHT' if args.five_position=='left' else 'LEFT')+f'={int(args.label)-5}'),
                               (78,status),(105,'Periksa pose, lalu SPACE | Q/ESC keluar')):
                    cv2.putText(view,txt,(12,yy),cv2.FONT_HERSHEY_SIMPLEX,.5,(240,240,240),1)
                cv2.imshow('FILKOM - Capture dua tangan',view)
                key=cv2.waitKey(1)&0xFF
                if key in (ord('q'),27):break
                if key==32:active=not active;last_features=None;last_time=0.
    finally:
        if engine is not None:engine.close()
        cam.release();cv2.destroyAllWindows()
    print(f'{recorded} pasangan (masing-masing 2 label tangan) tersimpan di {dest}.')

if __name__=='__main__':main()

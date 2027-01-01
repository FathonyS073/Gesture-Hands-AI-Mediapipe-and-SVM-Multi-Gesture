"""Standalone webcam benchmark using the application's original recognition components."""
import argparse, csv, hashlib, json, random, sys, time, platform
from pathlib import Path
from datetime import datetime
ROOT=next((p for p in Path(__file__).resolve().parents if (p/'config.py').is_file() and (p/'app').is_dir()),None)
if ROOT is None: raise SystemExit('Place script under project experiments/realtime/')
sys.path.insert(0,str(ROOT))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--participant',required=True)
    ap.add_argument('--repeats',type=int,default=3)
    ap.add_argument('--negative-seconds',type=float,default=60)
    ap.add_argument('--camera',type=int,default=0)
    ap.add_argument('--model',type=Path,default=None)
    a=ap.parse_args()
    if a.repeats<1 or a.negative_seconds<=0 or not a.participant.isalnum(): ap.error('Invalid participant/repeats/duration')
    import cv2, numpy as np, sklearn, mediapipe
    from config import SVM_MODEL_FILE, MODEL_FILE
    from app.services.hand_landmarker import LandmarkEngine
    from app.services.ml_classifier import GesturePredictor
    from app.services.gesture_stabilizer import GestureStabilizer
    from app.services.interaction_controller import InteractionController
    model=a.model or SVM_MODEL_FILE
    predictor=GesturePredictor(model,.55)
    if predictor.model is None: raise SystemExit('SVM model missing; no rule-based fallback allowed. Supply --model path to trusted local trained model.')
    engine=LandmarkEngine(download_if_missing=False)
    cap=cv2.VideoCapture(a.camera,cv2.CAP_DSHOW if sys.platform=='win32' else cv2.CAP_ANY)
    if not cap.isOpened(): engine.close();cap.release();raise SystemExit('Camera unavailable; close main app or try --camera 1')
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,960);cap.set(cv2.CAP_PROP_FRAME_HEIGHT,540);cap.set(cv2.CAP_PROP_BUFFERSIZE,1)
    out=ROOT/'experiments'/'realtime'/'results'/f'{a.participant}_{datetime.now():%Y%m%d_%H%M%S_%f}'
    out.mkdir(parents=True)
    rng=random.Random(2026+sum(map(ord,a.participant)))
    durations=[.5,.8,1.2];rng.shuffle(durations)
    meta=dict(participant=a.participant,repeats=a.repeats,negative_seconds=a.negative_seconds,order=durations,threshold=.55,effective_threshold=max(.55,predictor.training_threshold),min_frames=4,release_seconds=.18,model=str(model),model_sha256=hashlib.sha256(model.read_bytes()).hexdigest(),landmarker_sha256=hashlib.sha256(MODEL_FILE.read_bytes()).hexdigest(),platform=platform.platform(),processor=platform.processor(),sklearn=sklearn.__version__,opencv=cv2.__version__,mediapipe=mediapipe.__version__,resolution=[cap.get(3),cap.get(4)],status='incomplete',note='Standalone recognition + stabilization + controller, no Qt rendering or audio. Cue-to-event includes human reaction; negative numeric events are potential menu activations, not actual UI activations.')
    def save(): (out/'metadata.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
    save(); print('Results:',out,flush=True)
    files=[]
    def writer(name,fields):
        f=open(out/name,'w',newline='',encoding='utf8');files.append(f);w=csv.DictWriter(f,fieldnames=fields);w.writeheader();return w,f
    frames,ff=writer('frames.csv',['duration','phase','trial','target','elapsed_s','hands','prediction','confidence','processing_ms','event'])
    trials,tf=writer('trials.csv',['duration','trial','target','outcome','first_numeric','cue_to_event_s','elapsed_s','frames'])
    neg,nf=writer('negative.csv',['duration','elapsed_s','frames','numeric_events','control_events','events_per_min','complete'])
    def run(d,phase,trial,target,seconds):
        st=GestureStabilizer(duration=d,min_frames=4,min_confidence=.55,release_seconds=.18)
        controller=InteractionController(); start=None; count=0; numeric=control=0; first=''; elapsed=0.; latency=''; outcome='timeout'
        while True:
            ok,bgr=cap.read()
            if not ok: raise RuntimeError('Camera read failed')
            t=time.perf_counter(); hands=engine.detect(np.ascontiguousarray(cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB)));g=predictor.predict(hands); now=time.perf_counter();ms=(now-t)*1000
            view=cv2.flip(bgr,1)
            title=('SPACE: start; hands down' if start is None else (f'SHOW {target}' if phase=='command' else 'OTHER: scratch / point / phone / wave; no intended commands'))
            cv2.putText(view,f'{d:.1f}s | {phase} | {trial}',(15,30),0,.65,(255,255,255),2)
            cv2.putText(view,title,(15,65),0,.62,(0,255,255),2)
            cv2.imshow('Gesture benchmark',view);key=cv2.waitKey(1)&255
            if key in (27,ord('q')): raise KeyboardInterrupt
            if start is None:
                if key==32 and g.label=='UNKNOWN': start=time.perf_counter();st.reset()
                continue
            elapsed=now-start;event=st.feed(g.label,g.confidence,now);count+=1
            frames.writerow(dict(duration=d,phase=phase,trial=trial,target=target,elapsed_s=elapsed,hands=len(hands),prediction=g.label,confidence=g.confidence,processing_ms=ms,event=event or ''))
            if event:
                if event.isdigit() and 1<=int(event)<=10:
                    numeric+=1
                    if phase=='command':
                        first=event; latency=elapsed;effects=controller.dispatch(event);outcome='success' if event==target and 'show_confirmation' in effects else 'wrong';break
                else:control+=1
            if elapsed>=seconds:break
        ff.flush()
        if phase=='command':
            trials.writerow(dict(duration=d,trial=trial,target=target,outcome=outcome,first_numeric=first,cue_to_event_s=latency,elapsed_s=elapsed,frames=count));tf.flush();print(d,trial,target,outcome,latency,flush=True)
        else:
            neg.writerow(dict(duration=d,elapsed_s=elapsed,frames=count,numeric_events=numeric,control_events=control,events_per_min=numeric*60/elapsed,complete=True));nf.flush();print(d,'negative events',numeric,flush=True)
    try:
        for d in durations:
            targets=[str(x) for x in range(1,11)]*a.repeats;rng.shuffle(targets)
            for i,target in enumerate(targets,1):
                print(f'{d}s trial {i}/{len(targets)}: next target {target}; prepare hands down, then SPACE',flush=True)
                run(d,'command',i,target,5.)
            print(f'{d}s negative block: SPACE to start',flush=True);run(d,'negative',1,'OTHER',a.negative_seconds)
        meta['status']='complete'
    except KeyboardInterrupt: print('Stopped; completed trials retained.')
    finally:
        save();cap.release();engine.close();cv2.destroyAllWindows()
        for f in files:f.close()
        print('Results:',out,flush=True)
if __name__=='__main__':main()

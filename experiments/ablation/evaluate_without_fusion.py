"""Offline command-level ablation. Same SVM for both variants; no app model writes."""
import argparse, hashlib, json, sys
from pathlib import Path
from collections import Counter
import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix, classification_report
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC


def main():
    root = Path(__file__).resolve().parents[2]
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', type=Path, default=root)
    p.add_argument('--dataset', type=Path)
    p.add_argument('--output', type=Path, default=Path(__file__).resolve().parent/'results'/'ablation_without_fusion.json')
    a = p.parse_args()
    sys.path.insert(0,str(a.repo.resolve()))
    from app.services.gesture_features import feature_vector, points_from_row
    from app.services.ml_classifier import HandPrediction, combine_predictions
    path = a.dataset or a.repo/'data'/'gestures'/'landmarks.csv'
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    expected = '0010904eb16ac01603b018843b8124c67a7e579eecc6fe2031ffd92f5a0de7f2'
    if digest != expected:
        raise ValueError('Dataset hash differs from A1/A2. Restore the same P01-P07 CSV before comparing.')
    d = pd.read_csv(path,dtype=str,low_memory=False).dropna(how='all').reset_index(drop=True)
    splits={'train':['P02','P03','P07'],'validation':['P01','P04'],'test':['P05','P06']}
    if len(d)!=4465 or set(d.participant_id)!=set(sum(splits.values(),[])):
        raise ValueError('Expected 4465 P01-P07 rows')
    y=d.label.to_numpy(); x=np.asarray([feature_vector(points_from_row(r)) for r in d.to_dict('records')]); assert x.shape==(4465,63) and np.isfinite(x).all()
    model=make_pipeline(StandardScaler(),SVC(C=100,gamma='scale',kernel='rbf',probability=True,class_weight='balanced',random_state=2026))
    train=d.participant_id.isin(splits['train']).to_numpy(); model.fit(x[train],y[train])
    numeric=list(map(str,range(1,11))); labels=numeric+['FIST','THUMBS_UP','UNKNOWN']
    output={'status':'preliminary offline command evaluation; labels not fully audited; test subjects previously inspected','dataset_sha256':digest,'sklearn':sklearn.__version__,'seed':2026,'threshold':.55,'split':splits,'ground_truth':'single hand recorded label; two hands sum recorded labels 5+n; exact participant/session/timestamp pairing, not independently verified command labels','without_fusion':'single-hand-only policy: rejects all two-hand frames; same SVM predictions','results':{}}
    for split in ['validation','test']:
        sub=d[d.participant_id.isin(splits[split])]; probs=model.predict_proba(x[sub.index]); predictions={i:HandPrediction(str(model.classes_[r.argmax()]),float(r.max())) for i,r in zip(sub.index,probs)}
        truth=[]; full=[]; ablated=[]; sizes=[]
        for key,g in sub.groupby(['participant_id','session_id','captured_at_utc'],sort=False,dropna=False):
            if any(pd.isna(k) for k in key): raise ValueError('Missing frame key')
            labs=g.label.tolist(); n=len(g)
            if n==2 and key[1]=='dua_tangan' and '5' in labs and all(l in numeric[:5] for l in labs): target=str(sum(map(int,labs)))
            elif n==1 and key[1]!='dua_tangan' and labs[0] in numeric[:5]+['FIST','THUMBS_UP','OTHER']: target='UNKNOWN' if labs[0]=='OTHER' else labs[0]
            else: raise ValueError(f'Invalid or ambiguous frame: {key}, {labs}')
            ps=[predictions[i] for i in g.index]; truth.append(target); sizes.append(n)
            full.append(combine_predictions(ps,.55).label)
            ablated.append(combine_predictions(ps,.55).label if n==1 else 'UNKNOWN')
        truth=np.array(truth); sizes=np.array(sizes); output['results'][split]={'n_frames':len(truth),'n_hand_rows':len(sub),'n_single':int(sum(sizes==1)),'n_double':int(sum(sizes==2)),'support':dict(Counter(truth)),'variants':{}}
        for name,pred in [('A0_with_fusion',full),('A3_without_fusion',ablated)]:
            pred=np.array(pred); entry={}
            for scope,mask,classes in [('all_commands',np.ones(len(truth),dtype=bool),labels),('numeric_1_10',np.isin(truth,numeric),numeric),('two_hand_6_10',sizes==2,numeric[5:])]:
                t,q=truth[mask],pred[mask]; used=[c for c in classes if c in set(t)]
                entry[scope]={'n':len(t),'accuracy':float(accuracy_score(t,q)),'macro_f1':float(f1_score(t,q,labels=used,average='macro',zero_division=0)),'report':classification_report(t,q,labels=used,output_dict=True,zero_division=0)}
            entry['confusion_matrix_labels']=labels; entry['confusion_matrix']=confusion_matrix(truth,pred,labels=labels).tolist()
            output['results'][split]['variants'][name]=entry
            for scope in ['numeric_1_10','two_hand_6_10']:
                e=entry[scope]; print(f'{name} | {split} | {scope} | N={e["n"]} | Accuracy={e["accuracy"]:.2%} | Macro-F1={e["macro_f1"]:.2%}',flush=True)
    a.output.parent.mkdir(parents=True,exist_ok=True); a.output.write_text(json.dumps(output,indent=2),encoding='utf-8'); print(f'Results saved: {a.output}')

if __name__=='__main__': main()

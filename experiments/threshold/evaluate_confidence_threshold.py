"""Offline confidence threshold selection on validation only; fixed subject split."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

LABELS = ['FIST','1','2','3','4','5','THUMBS_UP','UNKNOWN']
SPLITS = {'train':['P02','P03','P07'],'validation':['P01','P04'],'test':['P05','P06']}
EXPECTED_HASH = '0010904eb16ac01603b018843b8124c67a7e579eecc6fe2031ffd92f5a0de7f2'
BASELINE = 0.55
THRESHOLDS = [i/100 for i in range(30,101,5)]

def metrics(y, raw, confidence, threshold):
    pred = np.where((confidence < threshold) | (raw == 'OTHER'),'UNKNOWN',raw)
    unknown = y == 'UNKNOWN'
    known = ~unknown
    rejected = pred == 'UNKNOWN'
    return {'threshold':threshold,'n':len(y),'n_known':int(known.sum()),'n_unknown':int(unknown.sum()),
            'accuracy':float(accuracy_score(y,pred)),
            'macro_f1':float(f1_score(y,pred,labels=LABELS,average='macro',zero_division=0)),
            'unknown_rejection_rate':float(rejected[unknown].mean()),
            'false_acceptance_rate':float((~rejected[unknown]).mean()),
            'false_rejection_rate':float(rejected[known].mean()),
            'known_correct_rate':float((pred[known]==y[known]).mean()),
            'n_false_accepted':int((unknown & ~rejected).sum()),
            'n_false_rejected':int((known & rejected).sum()),
            'confusion_matrix':confusion_matrix(y,pred,labels=LABELS).tolist()}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[2])
    parser.add_argument('--dataset',type=Path)
    parser.add_argument('--output',type=Path,default=Path(__file__).resolve().parent/'results'/'threshold_results.json')
    args=parser.parse_args()
    sys.path.insert(0,str(args.repo.resolve()))
    from app.services.gesture_features import feature_vector, points_from_row
    dataset=args.dataset or args.repo/'data'/'gestures'/'landmarks.csv'
    digest=hashlib.sha256(dataset.read_bytes()).hexdigest()
    if digest != EXPECTED_HASH:
        raise ValueError('Dataset SHA-256 differs from ablation/LOSO dataset. Use unchanged P01-P07 snapshot.')
    data=pd.read_csv(dataset,dtype={'label':str},low_memory=False).dropna(how='all')
    y=data.label.to_numpy(); groups=data.participant_id.to_numpy()
    if len(data)!=4465 or set(groups)!=set(sum(SPLITS.values(),[])) or not set(y).issubset(set(LABELS[:-1])|{'OTHER'}):
        raise ValueError('Unexpected dataset rows, participants or labels')
    truth=np.where(y=='OTHER','UNKNOWN',y)
    X=np.asarray([feature_vector(points_from_row(row)) for row in data.to_dict('records')],dtype=float)
    if X.shape!=(4465,63) or not np.isfinite(X).all(): raise ValueError('Invalid features')
    masks={k:np.isin(groups,v) for k,v in SPLITS.items()}
    params=dict(C=100,gamma='scale',kernel='rbf',probability=True,class_weight='balanced',random_state=2026)
    model=make_pipeline(StandardScaler(),SVC(**params))
    print('Training fixed SVM baseline...',flush=True)
    model.fit(X[masks['train']],y[masks['train']])
    def score_inputs(split):
        m=masks[split]; p=model.predict_proba(X[m]); return truth[m],model.classes_[p.argmax(axis=1)],p.max(axis=1)
    v=score_inputs('validation')
    sweep=[metrics(*v,t) for t in THRESHOLDS]
    for r in sweep:
        print(f"Validation | t={r['threshold']:.2f} | Acc={r['accuracy']:.2%} | F1={r['macro_f1']:.2%} | FAR={r['false_acceptance_rate']:.2%} | FRR={r['false_rejection_rate']:.2%}",flush=True)
    best=max(sweep,key=lambda r:(r['macro_f1'],-abs(r['threshold']-BASELINE),-r['threshold']))
    selected=best['threshold']
    print(f'Selected using validation only: {selected:.2f}',flush=True)
    test=score_inputs('test')
    evaluation={s:{'baseline':metrics(*inputs,BASELINE),'selected':metrics(*inputs,selected)} for s,inputs in [('validation',v),('test',test)]}
    for s,entries in evaluation.items():
        for name,r in entries.items():
            print(f"{s} | {name} | t={r['threshold']:.2f} | Acc={r['accuracy']:.2%} | F1={r['macro_f1']:.2%} | FAR={r['false_acceptance_rate']:.2%} | FRR={r['false_rejection_rate']:.2%}",flush=True)
    result={'status':'preliminary offline per-hand; audit incomplete; test participants previously inspected; no blind holdout','dataset':str(dataset),'dataset_sha256':digest,'n':len(data),'sklearn':sklearn.__version__,'feature_version':'palm_normalized_xyz_v1','params':params,'labels':LABELS,'split':{k:{'participants':v,'n':int(masks[k].sum())} for k,v in SPLITS.items()},'selection':'max validation Macro-F1 over 8 labels; tie: closest to 0.55 then lower threshold','definitions':{'FAR':'fraction of ground-truth OTHER accepted as known','FRR':'fraction of ground-truth known predicted UNKNOWN','unknown_rejection_rate':'1-FAR','known_correct_rate':'fraction of known correctly classified','rejection':'argmax OTHER or max probability strictly below threshold'},'baseline_threshold':BASELINE,'selected_threshold':selected,'validation_sweep':sweep,'evaluation':evaluation,'limitations':['per-hand sample rates, not false activations per minute','OTHER diversity not established','SVC internal probability calibration not group-aware','threshold selection is not probability recalibration']}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(f'Results saved: {args.output}')
if __name__=='__main__': main()

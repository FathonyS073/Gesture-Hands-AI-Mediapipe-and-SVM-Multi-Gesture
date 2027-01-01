"""Preliminary nested LOSO, per-hand SVM. No application model writes."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from itertools import product
import numpy as np
import pandas as pd
import sklearn
from scipy.stats import t
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

SEED = 2026
THRESHOLD = .55
LABELS = ['FIST','1','2','3','4','5','THUMBS_UP','UNKNOWN']
SUBJECTS = [f'P{i:02d}' for i in range(1,8)]
EXPECTED_HASH = '0010904eb16ac01603b018843b8124c67a7e579eecc6fe2031ffd92f5a0de7f2'
GRID = [(c,g) for c,g in product([1,10,100],['scale',.01])]

def fit_predict(X,y,train,test,c,g):
    model = make_pipeline(StandardScaler(), SVC(C=c,gamma=g,kernel='rbf',probability=True,class_weight='balanced',random_state=SEED))
    model.fit(X[train],y[train])
    prob = model.predict_proba(X[test])
    pred = model.classes_[prob.argmax(axis=1)]
    return np.where((prob.max(axis=1)<THRESHOLD)|(pred=='OTHER'),'UNKNOWN',pred)

def metrics(truth,pred):
    return {'accuracy':float(accuracy_score(truth,pred)), 'macro_f1':float(f1_score(truth,pred,labels=LABELS,average='macro',zero_division=0))}

def summarize(values):
    a=np.asarray(values,dtype=float); mean=float(a.mean()); sd=float(a.std(ddof=1)); margin=float(t.ppf(.975,len(a)-1)*sd/np.sqrt(len(a)))
    return {'mean':mean,'sd':sd,'approximate_95_t_ci':[mean-margin,mean+margin],'n_subjects':len(a)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[2])
    parser.add_argument('--dataset',type=Path)
    parser.add_argument('--output',type=Path,default=Path(__file__).resolve().parent/'results'/'nested_loso_results.json')
    args=parser.parse_args()
    sys.path.insert(0,str(args.repo.resolve()))
    from app.services.gesture_features import feature_vector,points_from_row,FEATURE_VERSION
    dataset=args.dataset or args.repo/'data'/'gestures'/'landmarks.csv'
    digest=hashlib.sha256(dataset.read_bytes()).hexdigest()
    if digest != EXPECTED_HASH:
        raise ValueError('Dataset SHA-256 differs from ablation dataset. Restore the original P01-P07 snapshot; do not silently mix datasets.')
    df=pd.read_csv(dataset,dtype={'label':str},low_memory=False).dropna(how='all')
    y=df.label.to_numpy(); groups=df.participant_id.to_numpy()
    if len(df)!=4465 or set(groups)!=set(SUBJECTS) or set(y)!=set(LABELS[:-1])|{'OTHER'}:
        raise ValueError('Expected original 4465 rows, P01-P07 and eight raw classes')
    X=np.asarray([feature_vector(points_from_row(row)) for row in df.to_dict('records')],dtype=float)
    if X.shape!=(len(df),63) or not np.isfinite(X).all(): raise ValueError('Invalid feature matrix')
    truth=np.where(y=='OTHER','UNKNOWN',y)
    result={'status':'preliminary; labels not fully audited; no independent blind holdout; some subjects previously inspected', 'dataset':str(dataset),'dataset_sha256':digest,'n':len(df),'sklearn':sklearn.__version__,'feature_version':FEATURE_VERSION,'seed':SEED,'threshold':THRESHOLD,'labels':LABELS,'grid':[{'C':c,'gamma':g} for c,g in GRID], 'selection':'mean inner subject macro-F1; ties resolved by grid order', 'calibration_limitation':'SVC probability=True uses internal non-group-aware calibration within training data only; outer and inner validation subjects remain excluded from their respective fits', 'ci_limitation':'descriptive Student t interval across seven outer subject scores; overlapping training sets and small n limit inferential interpretation', 'folds':[]}
    pooled=np.empty(len(df),dtype=object)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    partial=args.output.with_name(args.output.stem+'.partial.json')
    for i,outer in enumerate(SUBJECTS,1):
        print(f'Outer {i}/7 | held-out {outer}',flush=True)
        others=[p for p in SUBJECTS if p!=outer]; candidates=[]
        for c,g in GRID:
            inner=[]
            for val in others:
                tr=(groups!=outer)&(groups!=val); va=groups==val
                pred=fit_predict(X,y,tr,va,c,g)
                inner.append({'participant':val,**metrics(truth[va],pred)})
            score=float(np.mean([r['macro_f1'] for r in inner]))
            candidates.append({'C':c,'gamma':g,'mean_inner_macro_f1':score,'inner_folds':inner})
            print(f'  C={c}, gamma={g}: inner Macro-F1={score:.2%}',flush=True)
        best=max(candidates,key=lambda r:r['mean_inner_macro_f1'])
        te=groups==outer; pred=fit_predict(X,y,~te,te,best['C'],best['gamma']); pooled[te]=pred
        fold={'participant':outer,'train_participants':others,'n_train':int((~te).sum()),'n_test':int(te.sum()),'best_params':{'C':best['C'],'gamma':best['gamma']},'inner_candidates':candidates,**metrics(truth[te],pred),'confusion_matrix':confusion_matrix(truth[te],pred,labels=LABELS).tolist()}
        result['folds'].append(fold)
        partial.write_text(json.dumps(result,indent=2),encoding='utf-8')
        print(f"  TEST {outer}: Accuracy={fold['accuracy']:.2%} | Macro-F1={fold['macro_f1']:.2%}",flush=True)
    result['subject_summary']={k:summarize([f[k] for f in result['folds']]) for k in ['accuracy','macro_f1']}
    result['pooled_oof']={**metrics(truth,pooled.astype(str)),'confusion_matrix':confusion_matrix(truth,pooled.astype(str),labels=LABELS).tolist()}
    for k,v in result['subject_summary'].items(): print(f"{k}: mean={v['mean']:.2%}, SD={v['sd']:.2%}, approximate 95% CI={v['approximate_95_t_ci'][0]:.2%} to {v['approximate_95_t_ci'][1]:.2%}",flush=True)
    args.output.write_text(json.dumps(result,indent=2),encoding='utf-8'); partial.unlink(missing_ok=True)
    print(f'Results saved: {args.output}',flush=True)

if __name__=='__main__': main()

"""Train real SVM on consented landmark CSV, subject-independent evaluation.

No fake data are generated; this script refuses to train with missing classes,
insufficient participants, or participant leakage across train/val/test.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.services.gesture_features import (FEATURE_VERSION,FEATURE_COUNT,
                                           feature_vector,points_from_row)
from app.services.ml_classifier import CLASS_LABELS

SEED=2026
OPERATIONAL_LABELS=('FIST','1','2','3','4','5','THUMBS_UP','UNKNOWN')


def operational_truth(labels):
    return ['UNKNOWN' if str(y)=='OTHER' else str(y) for y in labels]


def load_data(path:Path):
    import numpy as np
    features,labels,subjects=[],[],[]
    with path.open(newline='',encoding='utf-8-sig') as fh:
        for number,row in enumerate(csv.DictReader(fh),start=2):
            try:
                label=row['label'].strip()
                person=row['participant_id'].strip()
                if label not in CLASS_LABELS or not person:
                    raise ValueError('Label atau participant_id tidak dikenal')
                vector=feature_vector(points_from_row(row))
                features.append(vector);labels.append(label);subjects.append(person)
            except (ValueError,KeyError,TypeError) as exc:
                raise ValueError(f'Baris CSV {number}: {exc}') from exc
    if not features:
        raise ValueError('Dataset kosong. Jalankan capture_gesture_dataset.py terlebih dahulu.')
    y=np.asarray(labels);g=np.asarray(subjects);x=np.asarray(features,dtype=np.float64)
    if set(y)!=set(CLASS_LABELS):
        raise ValueError('Dataset harus mencakup semua label: '+', '.join(CLASS_LABELS))
    if len(set(g))<7:
        raise ValueError('Diperlukan minimal 7 partisipan berbeda agar train/val/test dipisah menurut orang; 12–20 direkomendasikan.')
    label_people={label:len(set(g[y==label])) for label in CLASS_LABELS}
    if min(label_people.values())<5:
        raise ValueError('Setiap label harus direkam dari >=5 partisipan. Per label: '+str(label_people))
    return x,y,g


def create_group_splits(y,group,seed=SEED):
    """Reproducible 60/20/20 approximate group-aware holdout, no same person."""
    import numpy as np
    from sklearn.model_selection import GroupShuffleSplit
    indices=np.arange(len(y))
    for i in range(250):
        outer=GroupShuffleSplit(n_splits=1,test_size=.2,random_state=seed+i)
        trainval_idx,test_idx=next(outer.split(indices,y,group))
        inner=GroupShuffleSplit(n_splits=1,test_size=.25,random_state=seed+1000+i)
        subtrain,subval=next(inner.split(trainval_idx,y[trainval_idx],group[trainval_idx]))
        train_idx,val_idx=trainval_idx[subtrain],trainval_idx[subval]
        if all(set(y[a])==set(CLASS_LABELS) for a in (train_idx,val_idx,test_idx)):
            groups=[set(group[a]) for a in (train_idx,val_idx,test_idx)]
            assert not(groups[0]&groups[1] or groups[1]&groups[2] or groups[0]&groups[2])
            return train_idx,val_idx,test_idx
    raise ValueError('Tidak berhasil membuat train/val/test dengan seluruh kelas pada tiap bagian. Tambah partisipan untuk setiap kelas.')


def eval_predictions(y_true,y_pred):
    from sklearn.metrics import accuracy_score,f1_score,classification_report,confusion_matrix
    labels=list(OPERATIONAL_LABELS)
    # The operational meaning of class OTHER is a correct rejection (UNKNOWN).
    actual=operational_truth(y_true)
    predicted=operational_truth(y_pred)
    return {
        'accuracy':round(float(accuracy_score(actual,predicted)),5),
        'macro_f1':round(float(f1_score(actual,predicted,labels=labels,average='macro',zero_division=0)),5),
        'classification_report':classification_report(actual,predicted,labels=labels,
                                                       output_dict=True,zero_division=0),
        'confusion_matrix_labels':labels,
        'confusion_matrix':confusion_matrix(actual,predicted,labels=labels).tolist(),
    }


def predict_operational(model,x,threshold=.55):
    # Mirrors live UI: argmax predict_proba with reject for uncertain or OTHER.
    prob=model.predict_proba(x)
    labels=list(map(str,model.classes_))
    result=[]
    for row in prob:
        best=int(row.argmax())
        prediction=labels[best] if float(row[best])>=threshold else 'UNKNOWN'
        result.append('UNKNOWN' if prediction=='OTHER' else prediction)
    return result


def train(args):
    import joblib
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVC
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import f1_score
    from app.services.gesture_classifier import HandObservation,classify_hands
    from app.services.gesture_features import points_from_row

    csv_path=Path(args.dataset)
    x,y,subjects=load_data(csv_path)
    train_idx,val_idx,test_idx=create_group_splits(y,subjects,args.seed)
    # Hyperparameters selected ONLY against held-out validation subjects.
    # STAGE 1: broaden the RBF search; use validation subjects ONLY.
    # The training, validation and test subject splits are unchanged.
    c_values=(0.01,0.1,1.0,10.0,100.0)
    gamma_values=('scale',0.001,0.01,0.1,1.0)
    candidates=[]
    for c in c_values:
        for gamma in gamma_values:
            svm=make_pipeline(
                StandardScaler(),
                SVC(kernel='rbf',C=c,gamma=gamma,
                    probability=True,class_weight='balanced',random_state=args.seed),
            )
            svm.fit(x[train_idx],y[train_idx])
            vp=predict_operational(svm,x[val_idx],args.threshold)
            score=f1_score(
                operational_truth(y[val_idx]),vp,
                labels=list(OPERATIONAL_LABELS),average='macro',zero_division=0,
            )
            candidates.append((float(score),c,gamma,svm))
    # The first candidate wins a tie; the parameter order is deterministic.
    winner=max(candidates,key=lambda a:a[0])
    val_f1,c,gamma,svm=winner
    forest=RandomForestClassifier(n_estimators=200,class_weight='balanced_subsample',
                                  random_state=args.seed,n_jobs=-1,min_samples_leaf=2)
    forest.fit(x[train_idx],y[train_idx])
    reports={
        'svm_validation':eval_predictions(y[val_idx],predict_operational(svm,x[val_idx],args.threshold)),
        'svm_test':eval_predictions(y[test_idx],predict_operational(svm,x[test_idx],args.threshold)),
        'random_forest_validation':eval_predictions(y[val_idx],predict_operational(forest,x[val_idx],args.threshold)),
        'random_forest_test':eval_predictions(y[test_idx],predict_operational(forest,x[test_idx],args.threshold)),
    }
    # Rule-based baseline from exactly the same RAW held-out samples.
    heldout=set(int(j) for j in test_idx)
    baseline_truth=[];baseline_pred=[]
    with csv_path.open(newline='',encoding='utf-8-sig') as fh:
        for i,row in enumerate(csv.DictReader(fh)):
            if i not in heldout:continue
            hand=HandObservation(points_from_row(row))
            predicted=classify_hands((hand,),min_confidence=0.0).label
            baseline_truth.append(row['label']);baseline_pred.append(predicted)
    reports['rule_based_test']=eval_predictions(baseline_truth,baseline_pred)
    source_sha256=hashlib.sha256(csv_path.read_bytes()).hexdigest()
    output=Path(args.output)
    report=Path(args.report)
    output.parent.mkdir(parents=True,exist_ok=True)
    report.parent.mkdir(parents=True,exist_ok=True)
    data={
        'method':'MediaPipe landmarks + trained SVM (RBF), per-hand',
        'feature_version':FEATURE_VERSION,
        'seed':args.seed,
        'threshold':args.threshold,
        'num_samples':len(y),
        'num_participants':len(set(subjects)),
        'label_counts':dict(Counter(map(str,y))),
        'split_counts':{'train':len(train_idx),'validation':len(val_idx),'test':len(test_idx)},
        'split_participants':{'train':sorted(set(subjects[train_idx])),
                              'validation':sorted(set(subjects[val_idx])),
                              'test':sorted(set(subjects[test_idx]))},
        'chosen_svm_params':{'C':c,'gamma':gamma,'kernel':'rbf'},
        'svm_search_results':[
            {'validation_macro_f1':round(score,5),'C':c0,'gamma':g0}
            for score,c0,g0,_ in sorted(candidates,key=lambda item:item[0],reverse=True)
        ],
        'source_csv_sha256':source_sha256,
        'note':'Model selected ONLY by validation Macro-F1; test held out. OTHER is evaluated as correctly rejected UNKNOWN. Metrics are per-hand, not end-to-end two-hand.',
        'metrics':reports,
    }
    artifact={'format_version':1,'feature_version':FEATURE_VERSION,
              'feature_count':FEATURE_COUNT,'classes':list(CLASS_LABELS),
              'model':svm,'trained_at':datetime.now(timezone.utc).isoformat(),
              'source_csv_sha256':source_sha256,'threshold':args.threshold}
    # Local files only; NEVER load/download untrusted joblib files.
    temp=output.with_name(output.name+'.tmp')
    joblib.dump(artifact,temp)
    temp.replace(output)
    report.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Training selesai. Model: '+str(output))
    print('Hasil evaluasi: '+str(report))
    print(f'Konfigurasi SVM diuji: {len(candidates)} kombinasi (kernel RBF)')
    print(f'Parameter terbaik berdasarkan validation Macro-F1: C={c}, gamma={gamma}, F1={val_f1:.4f}')
    for key in ('svm_validation','svm_test','random_forest_test','rule_based_test'):
        print(f"{key}: accuracy={reports[key]['accuracy']:.4f} macro-F1={reports[key]['macro_f1']:.4f}")
    print('Catatan: evaluasi dua tangan 6-10 dan latensi perlu uji webcam nyata tersendiri.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset',default='data/gestures/landmarks.csv')
    p.add_argument('--output',default='assets/models/gesture_svm.joblib')
    p.add_argument('--report',default='reports/evaluation.json')
    p.add_argument('--seed',type=int,default=SEED)
    p.add_argument('--threshold',type=float,default=.55)
    args=p.parse_args()
    if not 0<args.threshold<1:p.error('--threshold harus antara 0 dan 1')
    try:train(args)
    except (ValueError,FileNotFoundError) as exc:p.error(str(exc))

if __name__=='__main__':main()

"""A0 vs A2: per-hand SVM, remove rotation and mirror alignment only, fixed participant split; no application model writes."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC


def main():
    root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=root)
    parser.add_argument('--dataset', type=Path)
    parser.add_argument('--output', type=Path, default=Path(__file__).resolve().parent / 'results' / 'ablation_without_orientation.json')
    args = parser.parse_args()
    sys.path.insert(0, str(args.repo.resolve()))
    from app.services.gesture_features import feature_vector, points_from_row
    dataset = args.dataset or args.repo / 'data' / 'gestures' / 'landmarks.csv'
    if not dataset.is_file():
        parser.error(f'Dataset not found: {dataset}. Supply --dataset PATH.')
    data = pd.read_csv(dataset, dtype={'label': str}, low_memory=False).dropna(how='all')
    y = data.label.to_numpy()
    groups = data.participant_id.to_numpy()
    labels = ['FIST','1','2','3','4','5','THUMBS_UP','UNKNOWN']
    if not set(y).issubset(set(labels[:-1]) | {'OTHER'}):
        raise ValueError('Unexpected or missing label in dataset')
    truth = np.where(y == 'OTHER', 'UNKNOWN', y)
    splits = {'train': ['P02','P03','P07'], 'validation': ['P01','P04'], 'test': ['P05','P06']}
    masks = {k: np.isin(groups, v) for k,v in splits.items()}
    if set(groups) != set(sum(splits.values(), [])) or any(not m.any() for m in masks.values()):
        raise ValueError('Expected exactly participants P01-P07')
    full = np.asarray([feature_vector(points_from_row(row)) for row in data.to_dict('records')], dtype=float)
    assert full.shape == (len(data), 63) and np.isfinite(full).all()
    # Preserve wrist centering and the original XY palm scale; omit both
    # in-plane rotation and canonical left/right reflection.
    raw = np.asarray([[(p.x,p.y,p.z) for p in points_from_row(row)]
                      for row in data.to_dict('records')], dtype=float)
    centered = raw - raw[:,0:1,:]
    scale = np.linalg.norm(centered[:,9,:2], axis=1)
    if not np.isfinite(raw).all() or np.any(scale < 1e-5):
        raise ValueError('Invalid landmarks or palm scale')
    unaligned = (centered / scale[:,None,None]).reshape(-1,63)
    assert np.isfinite(unaligned).all()
    result = {'status':'preliminary; audit corrections not applied; test participants previously inspected', 'dataset':str(dataset), 'dataset_sha256':hashlib.sha256(dataset.read_bytes()).hexdigest(), 'n':len(data), 'sklearn':sklearn.__version__, 'seed':2026, 'threshold':0.55, 'params':{'C':100,'gamma':'scale','kernel':'rbf','probability':True,'class_weight':'balanced'}, 'split':{k:{'participants':v,'n':int(masks[k].sum())} for k,v in splits.items()}, 'labels':labels,'results':{}}
    result['feature_definition'] = {'A0_full_xyz':'original feature_vector: wrist centering, XY palm scale, in-plane rotation, canonical reflection', 'A2_without_orientation':'wrist centering and XY palm scale only; no rotation or reflection'}
    for name, features in [('A0_full_xyz',full),('A2_without_orientation',unaligned)]:
        model = make_pipeline(StandardScaler(), SVC(C=100,gamma='scale',kernel='rbf',probability=True,class_weight='balanced',random_state=2026))
        model.fit(features[masks['train']],y[masks['train']])
        entry = {'n_features':features.shape[1]}
        for split in ['validation','test']:
            m = masks[split]
            prob = model.predict_proba(features[m]); best = prob.argmax(axis=1); pred = model.classes_[best]
            pred = np.where((prob.max(axis=1)<0.55)|(pred=='OTHER'),'UNKNOWN',pred)
            entry[split] = {'accuracy':float(accuracy_score(truth[m],pred)), 'macro_f1':float(f1_score(truth[m],pred,labels=labels,average='macro',zero_division=0)), 'classification_report':classification_report(truth[m],pred,labels=labels,output_dict=True,zero_division=0), 'confusion_matrix':confusion_matrix(truth[m],pred,labels=labels).tolist()}
            print(f"{name} | {split} | Accuracy={entry[split]['accuracy']:.2%} | Macro-F1={entry[split]['macro_f1']:.2%}",flush=True)
        result['results'][name]=entry
    result['delta_A0_minus_A2_pp']={s:{k:100*(result['results']['A0_full_xyz'][s][k]-result['results']['A2_without_orientation'][s][k]) for k in ['accuracy','macro_f1']} for s in ['validation','test']}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(f'Results saved: {args.output}')

if __name__ == '__main__':
    main()

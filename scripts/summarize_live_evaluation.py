"""Summarize recorded two-hand real-webcam experiments, without fabricating results."""
from __future__ import annotations
import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from sklearn.metrics import accuracy_score,classification_report,confusion_matrix,f1_score


def summarize(source):
    with Path(source).open(newline='',encoding='utf-8-sig') as f:
        rows=list(csv.DictReader(f))
    if not rows:raise ValueError('Belum ada hasil uji nyata dalam CSV.')
    result={}
    for mode in sorted(set(row['mode'] for row in rows)):
        selected=[row for row in rows if row['mode']==mode]
        true=[row['true_label'] for row in selected]
        pred=[row['predicted_label'] for row in selected]
        labels=sorted(set(true)|set(pred),key=lambda z:(z!='UNKNOWN',int(z) if z.isdigit() else 99,z))
        def mean(field):return round(sum(float(row[field]) for row in selected)/len(selected),4)
        result[mode]={
            'trials':len(selected),
            'participant_count':len({row['participant_id'] for row in selected}),
            'label_trial_counts':dict(Counter(true)),
            'accuracy':round(float(accuracy_score(true,pred)),4),
            'macro_f1_observed_labels':round(float(f1_score(true,pred,labels=labels,average='macro',zero_division=0)),4),
            'mean_expected_hand_detection_ratio':mean('fraction_expected_hands_detected'),
            'mean_frame_recognition_ratio':mean('fraction_frames_recognized'),
            'mean_inference_ms':mean('mean_inference_ms'),
            'confusion_matrix_labels':labels,
            'confusion_matrix':confusion_matrix(true,pred,labels=labels).tolist(),
            'classification_report':classification_report(true,pred,labels=labels,output_dict=True,zero_division=0),
        }
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',default='reports/live_trials.csv')
    p.add_argument('--output',default='reports/live_summary.json')
    args=p.parse_args()
    try:stats=summarize(args.input)
    except (ValueError,FileNotFoundError) as exc:p.error(str(exc))
    path=Path(args.output);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:{t:v for t,v in s.items() if t in ('trials','participant_count','accuracy','macro_f1_observed_labels','mean_expected_hand_detection_ratio')} for k,s in stats.items()},indent=2))
    print('Disimpan: '+str(path))

if __name__=='__main__':main()

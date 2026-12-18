"""Pure unit tests; not evidence of accuracy on actual webcam users."""
from pathlib import Path
import numpy as np
import pytest
from synthetic_hands import hand
from app.services.gesture_classifier import Point
from app.services.gesture_features import feature_vector,FEATURE_COUNT
from app.services.ml_classifier import (GesturePredictor,HandPrediction,
                                         combine_predictions)


def test_feature_vector_translation_scale_invariance():
    points=hand(3).points
    moved=tuple(Point(.2+1.4*p.x,.07+1.4*p.y,1.4*p.z) for p in points)
    assert len(feature_vector(points))==FEATURE_COUNT
    assert np.allclose(feature_vector(points),feature_vector(moved),rtol=1e-8,atol=1e-8)


def test_two_hand_fusion_in_either_order():
    for number in range(1,6):
        a=HandPrediction('5',.90)
        b=HandPrediction(str(number),.86)
        assert combine_predictions((a,b)).label==str(5+number)
        assert combine_predictions((b,a)).label==str(5+number)
    assert combine_predictions((HandPrediction('5',.94),HandPrediction('FIST',.94))).label=='UNKNOWN'
    assert combine_predictions((HandPrediction('5',.94),HandPrediction('2',.22))).label=='UNKNOWN'
    assert combine_predictions((HandPrediction('THUMBS_UP',.9),HandPrediction('5',.9))).label=='UNKNOWN'
    assert combine_predictions((HandPrediction('1',.9),HandPrediction('1',.9))).label=='UNKNOWN'


def test_rule_fallback_is_explicit(tmp_path:Path):
    predictor=GesturePredictor(tmp_path/'not_trained.joblib')
    assert predictor.model is None and predictor.mode.startswith('RULE-BASED')
    assert predictor.predict((hand(5),hand(3))).label=='8'
    assert predictor.predict((hand(0,thumb_up=True),)).label=='THUMBS_UP'
    assert predictor.predict((hand(0),hand(0))).label=='UNKNOWN'
    assert predictor.predict([]).label=='UNKNOWN'


def test_dataset_split_no_subject_leakage():
    from scripts.train_gesture_svm import create_group_splits
    from app.services.ml_classifier import CLASS_LABELS
    people=np.repeat([f'P{i:02}' for i in range(12)],len(CLASS_LABELS))
    labels=np.tile(CLASS_LABELS,12)
    train,val,test=create_group_splits(labels,people)
    assert set(people[train]).isdisjoint(set(people[val]))
    assert set(people[val]).isdisjoint(set(people[test]))
    assert set(people[train]).isdisjoint(set(people[test]))
    for idx in train,val,test:
        assert set(labels[idx])==set(CLASS_LABELS)


def test_operational_rejection_correctly_scored():
    from scripts.train_gesture_svm import eval_predictions
    metrics=eval_predictions(['OTHER','1','FIST'],['UNKNOWN','1','FIST'])
    assert metrics['accuracy']==1.0
    assert metrics['confusion_matrix_labels'][-1]=='UNKNOWN'

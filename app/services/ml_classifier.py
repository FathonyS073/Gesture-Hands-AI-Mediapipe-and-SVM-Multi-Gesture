"""Trained single-hand SVM + strict two-hand command fusion.

Never loads a missing model as if it were trained. joblib is pickle-based:
load ONLY a file created locally by the included training script.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence
from app.services.gesture_classifier import (HandObservation, Gesture, UNKNOWN,
                                              classify_hands)
from app.services.gesture_features import FEATURE_COUNT, FEATURE_VERSION, feature_vector

LOG = logging.getLogger(__name__)
CLASS_LABELS = ('FIST', '1', '2', '3', '4', '5', 'THUMBS_UP', 'OTHER')

@dataclass(frozen=True)
class HandPrediction:
    label: str
    score: float


def combine_predictions(predictions: Sequence[HandPrediction], minimum: float=.55) -> Gesture:
    """Return safe commands only for 1 hand or precisely five + n (two hands)."""
    if not 1 <= len(predictions) <= 2:
        return UNKNOWN
    if any(not 0 <= p.score <= 1 or p.score < minimum for p in predictions):
        return UNKNOWN
    if len(predictions) == 1:
        p=predictions[0]
        return Gesture(p.label, p.score) if p.label in CLASS_LABELS[:-1] else UNKNOWN
    a,b=predictions
    if a.label == '5' and b.label in ('1','2','3','4','5'):
        return Gesture(str(5+int(b.label)), min(a.score,b.score))
    if b.label == '5' and a.label in ('1','2','3','4','5'):
        return Gesture(str(5+int(a.label)), min(a.score,b.score))
    return UNKNOWN


class GesturePredictor:
    """The app automatically switches from baseline to SVM after genuine training."""
    def __init__(self, model_path: Path, minimum: float=.55):
        self.minimum=float(minimum)
        self.mode='RULE-BASED (SVM BELUM DILATIH)'
        self.model=None
        self.last_hands:tuple[HandPrediction,...]=()
        self.training_threshold=.55
        if model_path.is_file():
            import joblib
            # Only ever load a trusted local artifact; malicious .joblib can execute code.
            payload=joblib.load(model_path)
            from sklearn.pipeline import Pipeline
            from sklearn.svm import SVC
            is_svm=(isinstance(payload,dict) and isinstance(payload.get('model'),Pipeline)
                    and isinstance(payload['model'].steps[-1][1],SVC))
            if (not is_svm
                    or not isinstance(payload,dict) or payload.get('format_version') != 1
                    or payload.get('feature_version') != FEATURE_VERSION
                    or payload.get('feature_count') != FEATURE_COUNT
                    or set(payload.get('classes',())) != set(CLASS_LABELS)
                    or not hasattr(payload.get('model'), 'predict_proba')
                    or set(map(str, getattr(payload['model'],'classes_',()))) != set(CLASS_LABELS)):
                raise RuntimeError('Format model SVM tidak cocok dengan aplikasi.')
            self.model=payload['model']
            self.training_threshold=float(payload.get('threshold',.55))
            if not 0<self.training_threshold<1:
                raise RuntimeError('Ambang klasifikasi model SVM tidak valid.')
            self.mode='SVM TERLATIH'
            LOG.info('Loaded SVM model: %s',model_path)
        else:
            LOG.warning('Model SVM belum ada: menjalankan rule-based baseline: %s',model_path)

    def predict(self, hands: Sequence[HandObservation]) -> Gesture:
        self.last_hands=()
        if not hands or len(hands)>2 or any(len(hand.points)!=21 for hand in hands):
            return UNKNOWN
        if self.model is None:
            # This is a deterministic rule-match, NOT a machine-learning probability.
            result=classify_hands(hands,min_confidence=0.0)
            self.last_hands=tuple(self._baseline_hand(hand) for hand in hands)
            if result.label=='UNKNOWN': return UNKNOWN
            return Gesture(result.label, 1.0, result.fingers)
        try:
            features=[feature_vector(h.points) for h in hands]
            probabilities=self.model.predict_proba(features)
            labels=[str(x) for x in self.model.classes_]
            predictions=[]
            for row in probabilities:
                i=int(row.argmax())
                predictions.append(HandPrediction(labels[i],float(row[i])))
            self.last_hands=tuple(predictions)
            return combine_predictions(predictions,max(self.minimum,self.training_threshold))
        except (ValueError,TypeError,IndexError,AttributeError) as exc:
            LOG.warning('Inference SVM tidak dapat memproses frame: %s',exc)
            return UNKNOWN

    @staticmethod
    def _baseline_hand(hand:HandObservation) -> HandPrediction:
        result=classify_hands((hand,),min_confidence=0.0)
        return HandPrediction(result.label,1.0 if result.label!='UNKNOWN' else 0.0)

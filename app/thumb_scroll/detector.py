"""Opt-in learned thumb router over the unchanged contact detector."""
import hashlib
from pathlib import Path
import numpy as np
from learned_contact import observe as contact_observe
from thumb_scroll.features import features,Predictor

MODEL=Path(__file__).parent/'experiment-01/model.npz'
MODEL_SHA256='02f7806eaf3546a014d3128629cc17f252aca46c6dca1cc7b7d4638745ada636'
THRESHOLD=.95
VERTICAL=.75
_predictor=None

def load():
    global _predictor
    if _predictor is None:
        if hashlib.sha256(MODEL.read_bytes()).hexdigest()!=MODEL_SHA256:
            raise ValueError('拇指模型校验失败；请勿混用其他权重')
        _predictor=Predictor(MODEL)
    return _predictor

def observe(image,world,width=640,height=480):
    base=contact_observe(image,world,width,height)
    if base is None:return None
    x,valid=features(image,width/height)
    if not valid[0]:return None
    score=float(load()(x)[0])
    if not np.isfinite(score):return None
    q=np.asarray(image)[:,:2]*[width,height]
    vector=q[4]-q[2];length=float(np.linalg.norm(vector))
    vertical=float(abs(vector[1])/length) if length>1 else 0.
    pose=base['pose'];route='contact'
    if score>=THRESHOLD:
        # A confident thumb turned sideways is not a click or a scroll.
        pose=('UP' if vector[1]<0 else 'DOWN') if vertical>VERTICAL else 'UNKNOWN'
        route='thumb' if pose!='UNKNOWN' else 'thumb_sideways'
    return dict(base,pose=pose,contact_pose=base['pose'],thumb_score=score,
                thumb_threshold=THRESHOLD,thumb_vertical_ratio=vertical,gesture_route=route)

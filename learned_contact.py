"""Own trained contact classifier, opt-in; no OS actions and no borrowed weights.

The fixed 73-parameter logistic head sits on frozen MediaPipe local shape
features. This is a learned classifier, not a newly trained MediaPipe detector.
"""
import hashlib,math
from pathlib import Path
from learned_click.features import Predictor,extract
from geometry import observe as geometric_observe

MODEL=Path(__file__).parent/'learned_click/experiment-02/combined-linear/model.npz'
MODEL_SHA256='633e0510c1666f22500faeb9f6c9379412800992fd1980ada2ddcd30c2fdb25f'
CLOSE=.8
OPEN=.5
_predictor=None

def load():
    global _predictor
    if _predictor is None:
        if hashlib.sha256(MODEL.read_bytes()).hexdigest()!=MODEL_SHA256:
            raise ValueError('捏合模型校验失败，请勿混用其他权重')
        _predictor=Predictor(MODEL)
    return _predictor

def observe(image,world,width=640,height=480):
    base=geometric_observe(image,world,width,height)
    if base is None:return None
    x=extract(image,world,width,height)
    if x is None:return None
    score=float(load()(x))
    if not math.isfinite(score):return None
    original=base['pose']
    if score>=CLOSE:pose='PINCH'
    elif score<=OPEN:pose=original if original in ('FIST','UP','DOWN') else 'OPEN'
    else:pose='HOLD'
    return dict(base,pose=pose,geometry_pose=original,network_pinch_score=score,
                contact_model='local-shape-linear-02',pinch_distance_basis='learned_local_shape',
                contact_close=CLOSE,contact_open=OPEN)

def configure(cfg):
    # Disable the geometry-specific short-cycle workaround; learned contact
    # never fabricates an image distance or uses the old .28 gate downstream.
    cfg.update(version='pinch-click-v2.3-learned-contact',short_pinch_enabled=False,
               network_close=CLOSE,network_open=OPEN,pinch_detector='geometry')
    return cfg

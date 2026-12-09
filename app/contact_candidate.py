"""V2.7 candidate: own XY/XY+estimated-depth contact heads, unchanged thumb router.

Explicit opt-in. V2.5 weights and launchers are kept intact for comparison.
Scores are classifier outputs, not calibrated probabilities of skin contact.
"""
import hashlib
from pathlib import Path
import numpy as np
from learned_click.features import extract,Predictor
from thumb_scroll.detector import observe as previous_observe
from learned_contact import configure as previous_configure
ROOT=Path(__file__).resolve().parent
MODELS={36:'b6950b3477fcd98eeb9345f6d0987cdd662210a19f2af782ee79ffa49f5fc5d5',
        72:'e0e958f8b49ee9fcb6cd1b0fab7c82852415c914943abd558d4fba5999c32e12'}
_models=None

def load():
    global _models
    if _models is None:
        result={}
        for dims,sha in MODELS.items():
            path=ROOT/f'double_validation/contact-04/mlp-{dims}/model.npz'
            if hashlib.sha256(path.read_bytes()).hexdigest()!=sha:raise ValueError('V2.7 捏合权重校验失败')
            result[dims]=Predictor(path)
        _models=result
    return _models

def observe(image,world,width=640,height=480):
    base=previous_observe(image,world,width,height)
    if base is None:return None
    x=extract(image,world,width,height)
    if x is None:return None
    scores=[float(p(x[:d])) for d,p in load().items()]
    if not np.isfinite(scores).all():return None
    score=sum(scores)/len(scores)
    pose=base['pose'];reason='original_retained'
    if base['gesture_route']=='contact':
        # Never turn an original OPEN/FIST into a press. The learned correction
        # is restricted to uncertainty and visibly separated, hard-negative
        # shapes; this preserves the previously checked non-pinch movement.
        if pose=='HOLD' and score>=.8:pose='PINCH';reason='uncertain_contact_confirmed'
        elif pose in ('PINCH','HOLD') and score<=.5 and scores[0]<=.1:
            pose='OPEN';reason='separation_confirmed'
    result=dict(base,pose=pose,uncorrected_pose=base['pose'],contact_model='paired-local-04-correction',
                contact_correction_score=score,contact_correction=reason,
                contact_xy_score=scores[0],contact_xyz_score=scores[1])
    return result

def configure(cfg):
    return dict(previous_configure(cfg),natural_move=True,version='pinch-click-v2.7-contact-candidate',rapid_contact=True)

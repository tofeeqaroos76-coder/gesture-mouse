"""Optional pinch network scorer for the preview app.

Loads the numpy MLP trained in ../gesture-public-neural-v1. No torch, no network
access, no system input. Missing weights or modules raise a clear error instead of
silently falling back to the geometric rule.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NEURAL = ROOT.parent / "gesture-public-neural-v1"

_model = None


def load(relative=None):
    global _model
    if _model is not None:
        return _model
    if not NEURAL.exists():
        raise RuntimeError("找不到神经网络目录：" + str(NEURAL))
    if str(NEURAL) not in sys.path:
        sys.path.insert(0, str(NEURAL))
    from pinch_model import MLP
    from core import CFG
    weights = NEURAL / (relative or CFG.get("network_weights", "outputs/pinch_mlp-full.npz"))
    if not weights.exists():
        raise RuntimeError("找不到权重文件：" + str(weights))
    _model = MLP.load(weights)
    from core import CFG as _CFG
    if _CFG.get('network_use_model_threshold'):
        _CFG['network_close'] = float(_model.threshold)
        _CFG['network_open'] = round(float(_model.threshold) * 0.5, 3)
    return _model


def score(image_landmarks, width, height):
    """image_landmarks: 21x3 width/height-normalised landmarks. Returns probability."""
    if image_landmarks is None:
        return None
    import numpy as np
    model = load()
    points = np.asarray([[p[0], p[1]] for p in image_landmarks], dtype=np.float32)
    scores, valid = model.score_landmarks(points[None, :, :], float(width) / float(height))
    if not bool(valid[0]):
        return None
    return float(scores[0])

"""Own shape-only thumb detector: image XY, no borrowed network or weights."""
import numpy as np

PAIRS = np.array([(a,b) for a in range(21) for b in range(a+1,21)])
BONES = [(0,5),(0,9),(0,13),(0,17)]

def features(points, aspect=4/3):
    p=np.asarray(points,dtype=np.float32)
    if p.ndim==2:p=p[None]
    q=p[...,:2].copy()
    q[:,:,0]*=np.broadcast_to(aspect,(len(q),))[:,None]
    scale=np.mean(np.stack([np.linalg.norm(q[:,a]-q[:,b],axis=1) for a,b in BONES]),axis=0)
    valid=np.isfinite(q).all(axis=(1,2)) & (scale>1e-6)
    x=np.linalg.norm(q[:,PAIRS[:,0]]-q[:,PAIRS[:,1]],axis=2)/np.maximum(scale[:,None],1e-6)
    x[~valid]=0
    return x.astype(np.float32),valid

class Predictor:
    def __init__(self,path):
        with np.load(path,allow_pickle=False) as z:self.z={k:z[k] for k in z.files}
    def __call__(self,x):
        z=self.z;h=(np.asarray(x)-z['mean'])/z['std']
        for i in range(3):
            h=h@z[f'w{i}'].T+z[f'b{i}']
            if i<2:h=np.maximum(h,0)
        return 1/(1+np.exp(-np.clip(h[...,0],-30,30)))

"""Own 72D local shape representation; no borrowed code/weights or state rules."""
import numpy as np

PAIRS = [(a,b) for a in range(9) for b in range(a+1,9)]
BONES = [(1,2),(2,3),(3,4),(5,6),(6,7),(7,8)]

def extract(image, world, width=640, height=480):
    if image is None or world is None:
        return None
    p,w=np.asarray(image,dtype=np.float64),np.asarray(world,dtype=np.float64)
    if p.shape!=(21,3) or w.shape!=(21,3) or not np.isfinite(p).all() or not np.isfinite(w).all():
        return None
    if width<=0 or height<=0:return None
    result=[]
    for q in (p[:,:2]*[width,height],w):
        scale=sum(np.linalg.norm(q[a]-q[b]) for a,b in BONES)/2
        if not np.isfinite(scale) or scale<1e-8:return None
        result.extend(np.linalg.norm(q[a]-q[b])/scale for a,b in PAIRS)
    result=np.asarray(result,np.float32)
    return result if np.isfinite(result).all() else None

class Predictor:
    def __init__(self,path):
        with np.load(path,allow_pickle=False) as z:
            self.weights={k:z[k] for k in z.files}
        self.layers=int(self.weights['layers'])
    def __call__(self,x):
        z=self.weights
        h=(np.asarray(x,np.float32)-z['mean'])/z['std']
        for i in range(self.layers):
            h=h@z[f'w{i}'].T+z[f'b{i}']
            if i<self.layers-1:h=np.maximum(h,0)
        return 1/(1+np.exp(-np.clip(h[...,0],-30,30)))

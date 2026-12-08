"""Initial explicit geometry on pretrained landmarks; not fitted accuracy."""
import math
import numpy as np
from core import CFG


def angle(a,b,c):
    u,v=a-b,c-b;den=np.linalg.norm(u)*np.linalg.norm(v)
    if den<1e-9:return None
    return float(180-np.degrees(np.arccos(np.clip(np.dot(u,v)/den,-1,1))))


def observe(image,world,image_width_pixels=640,image_height_pixels=480):
    if image is None or world is None:return None
    p,w=np.asarray(image,float),np.asarray(world,float)
    if p.shape!=(21,3) or w.shape!=(21,3) or not np.isfinite(p).all() or not np.isfinite(w).all():return None
    width=float(np.linalg.norm(w[5]-w[17]))
    if width<1e-5:return None
    # Camera aspect correction; do not compare normalized X/Y as equal pixels.
    q=p[:,:2]*[image_width_pixels,image_height_pixels]
    image_width=np.linalg.norm(q[5]-q[17])
    if image_width<5:return None
    center=p[[0,5,9,13,17],:2].mean(0)
    if not ((center>=0)&(center<=1)).all():return None
    curls=[];compact=[]
    for a in (5,9,13,17):
        values=[angle(w[a],w[a+1],w[a+2]),angle(w[a+1],w[a+2],w[a+3])]
        if any(x is None for x in values):return None
        curls.append(sum(values)/2)
        length=sum(np.linalg.norm(w[i+1]-w[i]) for i in range(a,a+3))
        if length<1e-8:return None
        compact.append(float(np.linalg.norm(w[a+3]-w[a])/length))
    ratio=float(np.linalg.norm(w[4]-w[8])/width)
    image_ratio=float(np.linalg.norm(q[4]-q[8])/image_width)
    thumb_values=[angle(w[1],w[2],w[3]),angle(w[2],w[3],w[4])]
    if any(x is None for x in thumb_values):return None
    thumb_vector=q[4]-q[2];thumb_length=np.linalg.norm(thumb_vector)
    vertical=thumb_length>1 and abs(thumb_vector[1])/thumb_length>.75
    thumb_extended=(sum(thumb_values)/2<32 and np.linalg.norm(w[4]-w[2])/width>.60)
    closed=min(curls)>=50 and max(compact)<=.70
    # A near-vertical thumb lying on a fist is NOT an intentional thumbs-up.
    # Require its tip visibly beyond the knuckle envelope by half a palm width.
    # This is provisional geometry, not a threshold-optimized accuracy claim.
    up_margin=float((min(q[[5,9,13,17],1])-q[4,1])/image_width)
    down_margin=float((q[4,1]-max(q[[5,9,13,17],1]))/image_width)
    protrudes=(up_margin>=.5 if thumb_vector[1]<0 else down_margin>=.5)
    network_score=None
    if CFG.get('pinch_detector')=='network':
        import pinch_network
        network_score=pinch_network.score(image,image_width_pixels,image_height_pixels)
        if network_score is None:return None
        pinched=network_score>=CFG['network_close']
        # The network decides the pinch; fist and thumbs up/down keep their own rules.
        if closed and vertical and thumb_extended and protrudes and not pinched:
            pose='UP' if thumb_vector[1]<0 else 'DOWN'
        elif pinched:
            pose='PINCH'
        elif closed:
            pose='FIST'
        elif network_score<=CFG['network_open']:
            pose='OPEN'
        else:
            pose='HOLD'
        return dict(valid=True,pose=pose,center=(float(1-center[0]),float(center[1])),
            pinch_ratio=ratio,image_pinch_ratio=image_ratio,pinch_measure=image_ratio,
            pinch_distance_basis='network',network_pinch_score=network_score,
            curls=curls,compact=compact,thumb_extended=bool(thumb_extended),
            vertical=bool(vertical),thumb_up_margin=up_margin,thumb_down_margin=down_margin)
    if closed and vertical and thumb_extended and protrudes:
        pose='UP' if thumb_vector[1]<0 else 'DOWN'
    elif closed:
        pose='FIST'
    elif image_ratio<=CFG['pinch_close'] and compact[0]>=.55:
        pose='PINCH'
    elif image_ratio>=CFG['pinch_open']:
        pose='OPEN'
    elif image_ratio<CFG['pinch_open'] and compact[0]>=.55:
        pose='HOLD'  # Hysteresis band: never starts a press, holds an existing one.
    else:pose='UNKNOWN'
    return dict(valid=True,pose=pose,center=(float(1-center[0]),float(center[1])),
        pinch_ratio=ratio,image_pinch_ratio=image_ratio,pinch_measure=image_ratio,
        pinch_distance_basis='image_xy',network_pinch_score=None,curls=curls,compact=compact,
        thumb_extended=bool(thumb_extended),vertical=bool(vertical),
        thumb_up_margin=up_margin,thumb_down_margin=down_margin)

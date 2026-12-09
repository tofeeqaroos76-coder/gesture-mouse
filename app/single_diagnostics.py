"""Read-only gate diagnostics. Never used as a detector or control input."""
import math
import numpy as np
from core import CFG


def geometry_diagnostics(image,world,width,height,observation,previous_image=None):
    result=dict(numeric_valid=False,tracking_correctness='unknown_without_image_review',
                first_blocker='unavailable_observation',gates={})
    try:
        p,w=np.asarray(image,dtype=float),np.asarray(world,dtype=float)
        valid=(p.shape==(21,3) and w.shape==(21,3) and np.isfinite(p).all() and np.isfinite(w).all())
        if not valid:return result
        result['numeric_valid']=True
        q=p[:,:2]*[width,height]
        distance=float(np.linalg.norm(q[4]-q[8]))
        palm_width=float(np.linalg.norm(q[5]-q[17]))
        palm_length=float(np.linalg.norm(q[0]-q[9]))
        ratio=distance/palm_width if palm_width>0 else None
        result.update(distance_px=distance,palm_width_px=palm_width,palm_length_px=palm_length,
            ratio_width=ratio,ratio_length=distance/palm_length if palm_length>0 else None,
            estimated_world_ratio=None if observation is None else observation.get('pinch_ratio'),
            image_points_outside_frame=int(np.any((p[:,:2]<0)|(p[:,:2]>1),axis=1).sum()),
            distance_threshold=CFG['pinch_close'],release_threshold=CFG['pinch_open'])
        if previous_image is not None:
            previous=np.asarray(previous_image,dtype=float)
            if previous.shape==(21,3) and np.isfinite(previous).all():
                steps=np.linalg.norm(q-previous[:,:2]*[width,height],axis=1)
                result.update(thumb_tip_step_px=float(steps[4]),index_tip_step_px=float(steps[8]),
                              median_landmark_step_px=float(np.median(steps)))
        if observation is None:return result
        compact=observation.get('compact',[None])[0]
        pose=observation['pose']
        gates=dict(observation_available=True,thumb_priority=pose in ('UP','DOWN'),
            fist_priority=pose=='FIST',distance_close=ratio is not None and ratio<=CFG['pinch_close'],
            index_shape=compact is not None and compact>=.55)
        result.update(index_compact=compact,gates=gates)
        if CFG.get('pinch_detector')=='network':
            result['first_blocker']='network_mode_not_audited'
            return result
        # Preserve runtime priority; do not label FIST as a distance failure.
        result['first_blocker']=('thumb_priority' if gates['thumb_priority'] else
            'fist_priority' if gates['fist_priority'] else
            'distance_close' if not gates['distance_close'] else
            'index_shape' if not gates['index_shape'] else None)
        result['geometric_pinch_candidate']=result['first_blocker'] is None
        return result
    except (TypeError,ValueError,IndexError):
        return result


def engine_snapshot(engine,t):
    tracker=getattr(engine,'short_pinch',None)
    pending=None if tracker is None or tracker.pending is None else dict(tracker.pending)
    return dict(armed=engine.armed,pressed=engine.pressed,candidate=engine.candidate,
        pending_short_cycle=pending,
        last_input_timestamp=engine.previous,
        candidate_since=engine.since,
        candidate_elapsed=max(0.,t-engine.since) if engine.candidate is not None and math.isfinite(t) else None,
        cursor=list(engine.cursor),max_travel=engine.max_travel,status=engine.status)


def decision_diagnostics(before,engine,t,observation,events,geometry):
    after=engine_snapshot(engine,t)
    kinds=[e['kind'] for e in events]
    pose=None if observation is None else observation['pose']
    if 'cancel' in kinds:blocker='cancelled'
    elif 'down' in kinds:blocker=None
    elif before['pressed']:blocker='already_pressed_or_releasing'
    elif geometry['first_blocker'] is not None:blocker='geometry.'+geometry['first_blocker']
    elif not before['armed']:blocker='not_prepared'
    elif pose=='PINCH' and after['candidate_elapsed']<engine.cfg.get('press_confirm_seconds',.07):blocker='pinch_confirmation_time'
    else:blocker='no_down_emitted'
    return dict(before=before,after=after,event_first_blocker=blocker,
        pinch_continuous_seconds=after['candidate_elapsed'] if pose=='PINCH' else 0.,
        press_confirmation_seconds=engine.cfg.get('press_confirm_seconds',.07),
        event_kinds=kinds,cancel_reasons=[e['reason'] for e in events if e['kind']=='cancel'])

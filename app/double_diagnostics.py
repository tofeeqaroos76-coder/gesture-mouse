"""Explain existing click pairing without changing events or waiting."""
import math

def explain(engine, previous_click, events, timestamp):
    result=dict(completed_click_cycles=engine.releases,double_pairs=engine.doubles,
                max_gap_seconds=engine.cfg['virtual_double_seconds'],
                max_distance_virtual_pixels=engine.cfg['virtual_double_pixels'],
                reason='no_completed_click',pair_gap_seconds=None,pair_distance_pixels=None)
    if any(e['kind']=='cancel' for e in events):result['reason']='cancelled_not_click'
    if any(e['kind']=='up' and e.get('drag') for e in events):result['reason']='drag_not_click'
    for e in events:
        if e['kind']!='click':continue
        if previous_click is None:result['reason']='first_click_of_pair'
        else:
            gap=timestamp-previous_click[0]
            a,b=e['cursor'],previous_click[1]
            distance=math.hypot((a[0]-b[0])*600,(a[1]-b[1])*400)
            result.update(pair_gap_seconds=gap,pair_distance_pixels=distance)
            result['reason']=('double_pair' if e['double'] else 'gap_too_long' if gap>result['max_gap_seconds']
                              else 'pointer_too_far' if distance>result['max_distance_virtual_pixels']
                              else 'not_paired')
    return result

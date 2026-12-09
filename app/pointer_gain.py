"""Stateless, captured-time pointer acceleration. No recognition or OS calls."""
import math


def gains(dx,dy,dt,width,height,sensitivity=1.,pressed=False,dragging=False):
    # Keep old gain for click formation, missing/unsafe capture timing, and
    # precise slow movement. Wall-clock queue delivery time is never used.
    if (pressed and not dragging) or dt is None or not math.isfinite(dt) or not 0<dt<=.25:
        return (1.,1.)
    speed=math.hypot(dx*600,dy*400)/dt
    blend=max(0.,min(1.,(speed-80.)/140.))
    blend=blend*blend*(3.-2.*blend)
    # At full gain, 40% of camera width/height (core gain=1.6) spans a screen.
    peak_x=max(1.,width/(600*.64)*sensitivity)
    peak_y=max(1.,height/(400*.64)*sensitivity)
    return (1.+blend*(peak_x-1.),1.+blend*(peak_y-1.))

"""Local CPU hand landmarks + geometric flexion preview; no recording or controls."""
import argparse
import hashlib
import json
import time
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np

ROOT = Path(__file__).resolve().parent
MODEL = ROOT / 'assets/hand_landmarker.task'
MODEL_SHA = 'fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1'
FINGERS = {'Thumb': (1, 2, 3, 4), 'Index': (5, 6, 7, 8),
           'Middle': (9, 10, 11, 12), 'Ring': (13, 14, 15, 16),
           'Pinky': (17, 18, 19, 20)}
EDGES = [(0, 1), (0, 5), (5, 9), (9, 13), (13, 17), (17, 0)]
for chain in FINGERS.values():
    EDGES.extend(zip(chain[:-1], chain[1:]))


def flexion(a, b, c):
    """Zero when straight, 90 at a right angle. Not medical joint measurement."""
    u, v = np.asarray(a)-b, np.asarray(c)-b
    denominator = np.linalg.norm(u)*np.linalg.norm(v)
    if not np.isfinite(denominator) or denominator < 1e-12:
        return None
    return float(180-np.degrees(np.arccos(np.clip(np.dot(u, v)/denominator, -1, 1))))


def finger_values(world):
    points = np.array([[p.x, p.y, p.z] for p in world])
    result = {}
    for name, (a, b, c, d) in FINGERS.items():
        first = flexion(points[a], points[b], points[c])
        second = flexion(points[b], points[c], points[d])
        result[name] = None if first is None or second is None else (first+second)/2
    return result


def state(value):
    if value is None:
        return 'unknown'
    return 'straight' if value < 25 else 'partial' if value < 60 else 'bent'


def create_detector():
    if hashlib.sha256(MODEL.read_bytes()).hexdigest() != MODEL_SHA:
        raise RuntimeError('Model hash mismatch')
    options = mp.tasks.vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(MODEL),
                                       delegate=mp.tasks.BaseOptions.Delegate.CPU),
        running_mode=mp.tasks.vision.RunningMode.VIDEO, num_hands=2,
        min_hand_detection_confidence=0.5, min_hand_presence_confidence=0.5,
        min_tracking_confidence=0.5)
    return mp.tasks.vision.HandLandmarker.create_from_options(options)


def detect(detector, frame, stamp):
    rgb = np.ascontiguousarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    return detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), stamp)


def render(frame, result, mirror, ms, control_status=None):
    view = cv2.flip(frame, 1) if mirror else frame.copy()
    h, w = view.shape[:2]
    panel = np.full((max(h, 520), 480, 3), 25, dtype=np.uint8)
    def text(line, y, color=(230, 230, 230)):
        cv2.putText(panel, line, (12, y), cv2.FONT_HERSHEY_SIMPLEX, .55, color, 1, cv2.LINE_AA)
    text('HAND LANDMARKS / CPU / NO MOUSE CONTROL' if control_status is None
         else 'REAL MOUSE: '+control_status+' | F9 STOP', 26)
    text(f'Detection: {ms:.1f} ms | Mirror: {mirror}', 52)
    text('Q/ESC quit | M mirror | raw, no extra smoothing', 78)
    text('Mean joint flexion: 0 deg = straight', 105)
    if not result.hand_landmarks:
        text('No hand detected - show your whole hand', 150, (0, 200, 255))
    for i, landmarks in enumerate(result.hand_landmarks):
        color = (80, 220, 80) if i == 0 else (255, 180, 60)
        coords = [(int((1-p.x if mirror else p.x)*w), int(p.y*h)) for p in landmarks]
        for a, b in EDGES:
            cv2.line(view, coords[a], coords[b], color, 2)
        for n, xy in enumerate(coords):
            cv2.circle(view, xy, 4, color, -1)
            cv2.putText(view, str(n), xy, cv2.FONT_HERSHEY_SIMPLEX, .35, (255,255,255), 1)
        y = 140+i*175
        side = result.handedness[i][0].category_name
        text(f'Hand {i+1} ({side})', y, color)
        values = finger_values(result.hand_world_landmarks[i])
        for j, (name, value) in enumerate(values.items()):
            val = '--' if value is None else f'{value:5.1f}'
            text(f'{name:6} {val} deg  {state(value)}', y+26+j*26, color)
    text('States are heuristic, not model confidence.', 498)
    canvas = np.zeros((panel.shape[0], w+480, 3), dtype=np.uint8)
    canvas[:h, :w] = view
    canvas[:, w:] = panel
    return canvas


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--camera', type=int, default=0)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    print('Local CPU only. No video saving/upload, mouse or keyboard injection.', flush=True)
    with create_detector() as detector:
        if args.check:
            result = detect(detector, np.zeros((480,640,3), dtype=np.uint8), 0)
            canvas = render(np.zeros((480,640,3), dtype=np.uint8), result, True, 0)
            assert len(result.hand_landmarks) == 0 and canvas.shape == (520,1120,3)
            report = {'mediapipe': mp.__version__, 'opencv': cv2.__version__,
                      'model_sha256': MODEL_SHA, 'blank_inference_passed': True,
                      'camera_tested': False, 'curl_accuracy_tested': False}
            (ROOT/'verification.json').write_text(json.dumps(report, indent=2))
            print(report)
            return
        cap = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW)
        try:
            if not cap.isOpened():
                raise RuntimeError('Camera unavailable; close other previews, or try --camera 1')
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            mirror, previous, last_print = True, -1, 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    raise RuntimeError('Camera disconnected or frame unavailable')
                stamp = max(previous+1, time.monotonic_ns()//1_000_000)
                previous = stamp
                start = time.perf_counter()
                result = detect(detector, frame, stamp)
                ms = (time.perf_counter()-start)*1000
                cv2.imshow('MediaPipe hand flexion preview', render(frame, result, mirror, ms))
                if time.monotonic()-last_print > 1:
                    print([{'side': result.handedness[i][0].category_name,
                            'flexion_degrees': finger_values(world)}
                           for i, world in enumerate(result.hand_world_landmarks)], flush=True)
                    last_print = time.monotonic()
                key = cv2.waitKey(1) & 255
                if key in (27, ord('q')):
                    break
                if key == ord('m'):
                    mirror = not mirror
                if cv2.getWindowProperty('MediaPipe hand flexion preview', cv2.WND_PROP_VISIBLE) < 1:
                    break
        finally:
            cap.release()
            cv2.destroyAllWindows()


if __name__ == '__main__':
    main()

"""Explicit download of the official landmark asset; never opens a camera."""
import hashlib
from pathlib import Path
import urllib.request

URL='https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task'
SHA='fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1'
DEST=Path(__file__).resolve().parents[1]/'app/runtime_support/assets/hand_landmarker.task'

def main():
    if DEST.exists():
        if hashlib.sha256(DEST.read_bytes()).hexdigest()!=SHA:
            raise SystemExit('Existing asset hash mismatch; inspect it manually. Nothing overwritten.')
        print('Official landmark model already verified.');return
    DEST.parent.mkdir(parents=True,exist_ok=True)
    request=urllib.request.Request(URL,headers={'User-Agent':'gesture-mouse-course-project'})
    with urllib.request.urlopen(request,timeout=90) as response:
        data=response.read(32*1024*1024)
    if hashlib.sha256(data).hexdigest()!=SHA:
        raise SystemExit('Downloaded model hash mismatch. Nothing installed.')
    with DEST.open('xb') as output:output.write(data)
    print('Official landmark model downloaded and verified.')

if __name__=='__main__':main()

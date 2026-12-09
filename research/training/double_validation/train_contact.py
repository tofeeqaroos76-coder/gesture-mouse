"""Seed42 contact correction; reviewed RGB states, not task-name labels.

All recordings are development data. Entire held-pinch and drag blocks are
excluded from fitting. Cycles 2/4 are validation, 1/3/5 are training; this is
within-session development, NOT an independent person/session evaluation.
"""
import argparse,hashlib,json,sys
from pathlib import Path
from collections import Counter
import numpy as np
import torch
from torch import nn
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'learned_click'))
from learned_click.features import extract,Predictor
from train import data,weights,metrics
RUN='run-20261208-134508-1796708708959764700'
OUT=ROOT/'double_validation/contact-03'
POS={10,11,35,36,57,79,80,104,131,133,149,150,152,153,174,176,196,197,200,222,223,225}
# Uncertain blurred entry/release frames are deliberately unlabelled.
SKIP={9,12,34,37,56,58,78,81,103,105,130,134,148,154,173,175,177,195,198,199,201,221,226}
GAPS={132,151,224}  # Visible separation, despite old classifier errors.
GROUPS=[(1,24,1),(25,46,2),(47,68,3),(69,91,4),(92,124,5),
        (125,140,1),(141,163,2),(164,185,3),(186,210,4),(211,247,5)]

def samples():
    rows=data(2)
    folder=ROOT/'diagnostics'/RUN
    for r in map(json.loads,(folder/'numeric.jsonl').read_text('utf-8').splitlines()):
        ref=r.get('evidence_ref')
        if not ref:continue
        n=int(Path(ref).stem.split('-')[-1])
        if n>247 or n in SKIP:continue
        group=next((g for a,b,g in GROUPS if a<=n<=b),None)
        if group is None:continue
        x=extract(r['image_xyz'],r['world_xyz'],r['width'],r['height'])
        if x is None:continue
        rows.append(dict(key=RUN+'/'+ref,group=f'{RUN}/cycle{group}',source='new_personal',
            split='validation' if group in (2,4) else 'train',y=int(n in POS),x=x.tolist(),
            sha256=hashlib.sha256((folder/'evidence'/ref).read_bytes()).hexdigest(),
            label_origin='RGB contact-sheet review; blurred transitions omitted; block label not used as contact truth'))
    return rows

def main():
    global OUT
    parser=argparse.ArgumentParser();parser.add_argument('--out',default='contact-03');parser.add_argument('--hard-gaps',action='store_true');args=parser.parse_args()
    OUT=ROOT/'double_validation'/args.out
    OUT.mkdir(exist_ok=False);rows=samples()
    (OUT/'samples.json').write_text(json.dumps(rows),encoding='utf-8')
    (OUT/'protocol.json').write_text(json.dumps(dict(seed=42,epochs=400,lr=.002,
        positive_frames=sorted(POS),uncertain_excluded=sorted(SKIP),visible_gaps=sorted(GAPS),
        development_only=True,hold_and_drag_not_fitted=True,original_contact_model_unchanged=True,
        selection='balanced validation BCE across public/old personal/new personal sources',
        hard_gap_weighting=args.hard_gaps,code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()),indent=2),encoding='utf-8')
    torch.set_num_threads(2);report={}
    for dims in (36,72):
        torch.manual_seed(42);np.random.seed(42)
        tr=[r for r in rows if r['split']=='train'];va=[r for r in rows if r['split']=='validation']
        x=np.array([r['x'][:dims] for r in tr],np.float32);mean=x.mean(0);std=np.maximum(x.std(0),.05)
        train_weights=weights(tr)
        if args.hard_gaps:
            # Balance visibly reopened hard negatives against stable separated
            # frames inside the new-personal negative group; no threshold sweep.
            neg=[i for i,r in enumerate(tr) if r['source']=='new_personal' and r['y']==0]
            hard=[i for i in neg if int(Path(tr[i]['key']).stem.split('-')[-1]) in GAPS]
            ordinary=[i for i in neg if i not in hard];mass=float(train_weights[neg].sum())
            train_weights[hard]=mass*.5/len(hard);train_weights[ordinary]=mass*.5/len(ordinary)
        xt=torch.tensor((x-mean)/std);yt=torch.tensor([r['y'] for r in tr],dtype=torch.float32);wt=torch.tensor(train_weights)
        xv=torch.tensor((np.array([r['x'][:dims] for r in va],np.float32)-mean)/std)
        yv=torch.tensor([r['y'] for r in va],dtype=torch.float32);wv=torch.tensor(weights(va))
        model=nn.Sequential(nn.Linear(dims,32),nn.ReLU(),nn.Linear(32,16),nn.ReLU(),nn.Linear(16,1))
        opt=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.01)
        best=float('inf');history=[]
        for epoch in range(1,401):
            opt.zero_grad();loss=(nn.functional.binary_cross_entropy_with_logits(model(xt)[:,0],yt,reduction='none')*wt).sum()
            loss.backward();opt.step()
            with torch.no_grad():vl=(nn.functional.binary_cross_entropy_with_logits(model(xv)[:,0],yv,reduction='none')*wv).sum().item()
            history.append(dict(epoch=epoch,train_loss=loss.item(),validation_loss=vl))
            if vl<best:best=vl;best_epoch=epoch;state={k:v.detach().clone() for k,v in model.state_dict().items()}
        model.load_state_dict(state);dst=OUT/f'mlp-{dims}';dst.mkdir()
        export=dict(mean=mean,std=std,layers=np.array(3))
        for i,l in enumerate(l for l in model if isinstance(l,nn.Linear)):
            export[f'w{i}']=l.weight.detach().numpy();export[f'b{i}']=l.bias.detach().numpy()
        np.savez_compressed(dst/'model.npz',**export);predict=Predictor(dst/'model.npz')
        p=predict(np.array([r['x'][:dims] for r in va],np.float32))
        report[str(dims)]=dict(epoch=best_epoch,validation_bce=best,
            scores={s:metrics([r['y'] for r in va if r['source']==s],p[[i for i,r in enumerate(va) if r['source']==s]]) for s in sorted({r['source'] for r in va})},
            weights_sha256=hashlib.sha256((dst/'model.npz').read_bytes()).hexdigest())
        (dst/'history.json').write_text(json.dumps(history),encoding='utf-8')
        (dst/'validation.json').write_text(json.dumps([dict(key=r['key'],y=r['y'],p=float(v)) for r,v in zip(va,p)]),encoding='utf-8')
        print(dims,report[str(dims)],flush=True)
    (OUT/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')

if __name__=='__main__':main()

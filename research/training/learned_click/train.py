"""Small, predeclared seed42 comparison. Saves every source/label and split.
Existing user recordings are development data, never a fresh independent test.
"""
import argparse,hashlib,json,sys
from collections import Counter
from pathlib import Path
import numpy as np
import torch
from torch import nn
from features import extract,Predictor

ROOT=Path(__file__).resolve().parents[1]
PUBLIC=ROOT.parent/'gesture-pinch-skeleton-v1'
OLD='run-20261208-013452-1796664892111481900'
NEW='run-20261208-014736-1796665656269445000'

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def data(protocol=1):
    labels={}
    for r in map(json.loads,(PUBLIC/'annotation-events-v1.jsonl').read_text('utf-8').splitlines()):labels[r['frame_key']]=r
    rows=[]
    for r in json.loads((PUBLIC/'front-review-v1/inventory.json').read_text('utf-8'))['records']:
        if r['split'] not in ('train','validation'):continue
        label=labels.get(r['frame_key'])
        if not label or label['state']=='UNCERTAIN' or label['skeleton_quality']!='PASS_2D' or len(r['hands'])!=1:continue
        assert r['sha256']==label['sha256']
        h=r['hands'][0];x=extract(h['image_xyz'],h['world_xyz'],r['width'],r['height'])
        if x is not None:rows.append(dict(key=r['frame_key'],group=r['clip_id'],source='public',split=r['split'],y=int(label['state']=='PINCHED'),x=x.tolist(),sha256=r['sha256'],label_origin='existing assistant visual review'))
    for run in (OLD,NEW):
        folder=ROOT/'diagnostics'/run
        for r in map(json.loads,(folder/'numeric.jsonl').read_text('utf-8').splitlines()):
            ref=r.get('evidence_ref')
            if not ref:continue
            # Index is only used to find visually reviewed frames, never a model input.
            n=int(Path(ref).stem.split('-')[-1]);y=None
            if run==OLD:
                if n in (13,14,39):y=1
                if 1<=n<=11 or 16<=n<=25 or 30<=n<=37 or 42<=n<=60:y=0
                # Close frame27 is motion-blurred: deliberately not supervised.
                split='train' if protocol==1 else 'validation'
            else:
                if 321<=n<=342:y=1
                if 311<=n<=317 or 347<=n<=350:y=0
                split='validation' if protocol==1 else 'train'
                if protocol==2:
                    # Explicit contact-sheet samples only, not whole-block propagation.
                    if n in (105,109,113,117,121,125,129,133,137,141,146,150,154,158,162,166,170,174,178,182,183,190,196,290,297,303,310):y=0
                    if n in (203,210,216,223,230,236,243,250,257,263,270,277,283):y=1
            if y is None:continue
            x=extract(r['image_xyz'],r['world_xyz'],r['width'],r['height'])
            if x is not None:rows.append(dict(key=run+'/'+ref,group=run,source='personal',split=split,y=y,x=x.tolist(),sha256=digest(folder/'evidence'/ref),label_origin='assistant visible state + user held-pinch clarification; uncertain edges omitted'))
    groups={s:{r['source']+'/'+r['group'] for r in rows if r['split']==s} for s in ('train','validation')}
    assert not groups['train']&groups['validation']
    assert not {r['sha256'] for r in rows if r['split']=='train'}&{r['sha256'] for r in rows if r['split']=='validation'}
    return rows

def metrics(y,p):
    y=np.asarray(y);b=np.asarray(p)>=.5
    tp=int(sum(b&(y==1)));fp=int(sum(b&(y==0)));fn=int(sum(~b&(y==1)));tn=int(sum(~b&(y==0)))
    return dict(n=len(y),tp=tp,fp=fp,fn=fn,tn=tn,f1=2*tp/max(1,2*tp+fp+fn))

def weights(rows):
    counts=Counter((r['source'],r['y']) for r in rows)
    a=np.array([1/counts[r['source'],r['y']] for r in rows],np.float32)
    return a/a.sum()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',default='experiment-01');parser.add_argument('--protocol',type=int,choices=(1,2),default=1);args=parser.parse_args()
    out=Path(__file__).parent/args.out;out.mkdir(exist_ok=False)
    rows=data(args.protocol);(out/'samples.json').write_text(json.dumps(rows,ensure_ascii=False),encoding='utf-8')
    config=dict(seed=42,epochs=300,lr=.002,weight_decay=.01,features='72 local pair distances XY + model-estimated worldXYZ',selection='source/class-balanced validation BCE; personal validation is the long-pinch block, not the five-click block',close=.8,open=.2,no_smoke=True,device='cpu',external_classifier_weights=False,independent_test=False)
    config.update(protocol=args.protocol,training_code_sha256=digest(Path(__file__)),feature_code_sha256=digest(Path(__file__).parent/'features.py'))
    if args.protocol==2:config['selection']='Balanced validation BCE on public validation and whole old personal 3-cycle session; new movement/drag/long-hold reviewed frames are training; five-click block not fitted. All are previously seen development data.'
    (out/'config.json').write_text(json.dumps(config,indent=2),encoding='utf-8')
    torch.set_num_threads(2);summaries={}
    for source in ('public','combined'):
        tr=[r for r in rows if r['split']=='train' and (source=='combined' or r['source']=='public')]
        va=[r for r in rows if r['split']=='validation']
        x=np.array([r['x'] for r in tr],np.float32);mean=x.mean(0);std=np.maximum(x.std(0),.05)
        xt=torch.tensor((x-mean)/std);yt=torch.tensor([r['y'] for r in tr],dtype=torch.float32);wt=torch.tensor(weights(tr))
        xv=torch.tensor((np.array([r['x'] for r in va],np.float32)-mean)/std);yv=torch.tensor([r['y'] for r in va],dtype=torch.float32);wv=torch.tensor(weights(va))
        for architecture in ('linear','mlp'):
            torch.manual_seed(42);np.random.seed(42)
            model=nn.Sequential(nn.Linear(72,1)) if architecture=='linear' else nn.Sequential(nn.Linear(72,32),nn.ReLU(),nn.Linear(32,16),nn.ReLU(),nn.Linear(16,1))
            opt=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.01)
            best=float('inf');best_state=None;history=[]
            for epoch in range(1,301):
                model.train();opt.zero_grad()
                logits=model(xt)[:,0];loss=(nn.functional.binary_cross_entropy_with_logits(logits,yt,reduction='none')*wt).sum()
                loss.backward();opt.step();model.eval()
                with torch.no_grad():vl=(nn.functional.binary_cross_entropy_with_logits(model(xv)[:,0],yv,reduction='none')*wv).sum().item()
                history.append(dict(epoch=epoch,loss=loss.item(),validation_loss=vl))
                if vl<best:best=vl;best_epoch=epoch;best_state={k:v.detach().clone() for k,v in model.state_dict().items()}
            model.load_state_dict(best_state);name=source+'-'+architecture;dst=out/name;dst.mkdir()
            export=dict(mean=mean,std=std,layers=np.array(sum(isinstance(l,nn.Linear) for l in model)))
            for i,l in enumerate(l for l in model if isinstance(l,nn.Linear)):export[f'w{i}']=l.weight.detach().numpy();export[f'b{i}']=l.bias.detach().numpy()
            np.savez_compressed(dst/'model.npz',**export);predict=Predictor(dst/'model.npz')
            with torch.no_grad():p=model(xv)[:,0].sigmoid().numpy()
            assert np.allclose(p,predict(np.array([r['x'] for r in va],np.float32)),atol=2e-5)
            scores={s:metrics([r['y'] for r in va if r['source']==s],p[[i for i,r in enumerate(va) if r['source']==s]]) for s in ('public','personal')}
            summaries[name]=dict(best_epoch=best_epoch,validation_loss=best,train_counts=dict(Counter(r['source']+':'+str(r['y']) for r in tr)),scores=scores,weights_sha256=digest(dst/'model.npz'))
            (dst/'history.json').write_text(json.dumps(history),encoding='utf-8')
            (dst/'validation.json').write_text(json.dumps([dict(key=r['key'],y=r['y'],p=float(v)) for r,v in zip(va,p)]),encoding='utf-8')
            print(name,json.dumps(summaries[name]),flush=True)
    (out/'summary.json').write_text(json.dumps(summaries,indent=2),encoding='utf-8')

if __name__=='__main__':main()

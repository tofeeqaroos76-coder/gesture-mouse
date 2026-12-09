"""Seed42 thumb-vs-other training. Preserve the deployed contact head.
Only official train/val plus previously supervised non-thumb frames are fitted.
Latest unlabeled user scroll recordings are diagnostic, not training labels.
"""
import hashlib,json,sys,time
from collections import Counter
from pathlib import Path
import numpy as np
import torch
from torch import nn
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from thumb_scroll.features import features,Predictor
OUT=Path(__file__).parent/'experiment-01'
PUBLIC=ROOT.parent/'gesture-public-neural-v1/prepared/pinch-dataset.npz'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def personal():
    samples=json.loads((ROOT/'learned_click/experiment-02/samples.json').read_text('utf-8'))
    inventory=json.loads((ROOT.parent/'gesture-pinch-skeleton-v1/front-review-v1/inventory.json').read_text('utf-8'))['records']
    indexed={r['frame_key']:r for r in inventory};logs={};out=[]
    for s in samples:
        if s['source']=='public':
            r=indexed[s['key']];p=r['hands'][0]['image_xyz'];aspect=r['width']/r['height']
        else:
            run,ref=s['key'].split('/',1)
            if run not in logs:
                rows=map(json.loads,(ROOT/'diagnostics'/run/'numeric.jsonl').read_text('utf-8').splitlines())
                logs[run]={r['evidence_ref']:r for r in rows if r.get('evidence_ref')}
            r=logs[run][ref];p=r['image_xyz'];aspect=r['width']/r['height']
        x,valid=features(p,aspect)
        if valid[0]:out.append((s,x[0]))
    return out

def main():
    OUT.mkdir(exist_ok=False);torch.set_num_threads(2);torch.manual_seed(42)
    rng=np.random.default_rng(42);started=time.monotonic();parts={};audit={}
    pers=personal()
    with np.load(PUBLIC,allow_pickle=False) as z:
        for a,b in [('train','val'),('train','test'),('val','test')]:
            assert not set(z[a+'_subject']) & set(z[b+'_subject'])
            assert not set(z[a+'_id']) & set(z[b+'_id'])
        for split in ('train','val'):
            labels=z[split+'_source_label'];idx=[]
            for label in sorted(set(labels)):
                ix=np.flatnonzero(labels==label)
                cap=(4000 if label in ('like','dislike') else 500) if split=='train' else 1000
                idx.extend(rng.choice(ix,min(cap,len(ix)),replace=False))
            idx=np.array(idx);labels=labels[idx];p=z[split+'_X'][idx]
            # Original annotation dimensions missing: explicit aspect uncertainty.
            aspect=rng.choice([.5625,.75,1.,4/3,16/9],len(idx))
            x,valid=features(p,aspect);assert valid.all()
            y=np.isin(labels,['like','dislike']).astype(np.float32)
            counts=Counter(labels);nneg=len(counts)-2
            weights=np.array([(.45/2 if t else .45/nneg)/counts[l] for l,t in zip(labels,y)],np.float32)
            local=[(s,f) for s,f in pers if s['split']==('train' if split=='train' else 'validation')]
            x=np.concatenate([x,np.array([f for _,f in local])])
            y=np.concatenate([y,np.zeros(len(local),np.float32)])
            weights=np.concatenate([weights,np.full(len(local),.1/len(local),np.float32)])
            parts[split]=(x,y,weights)
            audit[split]=dict(public_n=len(idx),by_label=dict(counts),personal_and_jester_non_thumb=len(local),
                public_ids=z[split+'_id'][idx].tolist(),non_thumb_keys=[s['key'] for s,_ in local])
    mean=parts['train'][0].mean(0);std=np.maximum(parts['train'][0].std(0),.05)
    tensors={s:(torch.tensor((x-mean)/std),torch.tensor(y),torch.tensor(w)) for s,(x,y,w) in parts.items()}
    model=nn.Sequential(nn.Linear(210,64),nn.ReLU(),nn.Linear(64,32),nn.ReLU(),nn.Linear(32,1))
    opt=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.01)
    best=float('inf');history=[]
    for epoch in range(1,81):
        model.train();x,y,w=tensors['train'];order=torch.randperm(len(x));total=0.
        for ids in order.split(512):
            opt.zero_grad();loss=(nn.functional.binary_cross_entropy_with_logits(model(x[ids])[:,0],y[ids],reduction='none')*w[ids]).sum()*len(x)/len(ids)
            loss.backward();opt.step();total+=float(loss.detach())*len(ids)/len(x)
        model.eval();xv,yv,wv=tensors['val']
        with torch.no_grad():vl=float((nn.functional.binary_cross_entropy_with_logits(model(xv)[:,0],yv,reduction='none')*wv).sum())
        history.append(dict(epoch=epoch,train_loss=total,val_loss=vl))
        if vl<best:best=vl;best_epoch=epoch;state={k:v.detach().clone() for k,v in model.state_dict().items()}
        if epoch%10==0:print(epoch,round(total,4),round(vl,4),flush=True)
    model.load_state_dict(state);export=dict(mean=mean,std=std)
    for i,l in enumerate(l for l in model if isinstance(l,nn.Linear)):
        export[f'w{i}']=l.weight.detach().numpy();export[f'b{i}']=l.bias.detach().numpy()
    np.savez_compressed(OUT/'model.npz',**export);pred=Predictor(OUT/'model.npz')
    p=pred(parts['val'][0]);y=parts['val'][1];stats={}
    for threshold in (.5,.8,.9,.95,.98):
        b=p>=threshold;tp=int(sum(b&(y==1)));fp=int(sum(b&(y==0)));fn=int(sum(~b&(y==1)))
        stats[str(threshold)]=dict(tp=tp,fp=fp,fn=fn,precision=tp/max(1,tp+fp),recall=tp/max(1,tp+fn),non_thumb_local_fp=int(sum(b[-len(audit['val']['non_thumb_keys']):])))
    with torch.no_grad():np.testing.assert_allclose(p,model(tensors['val'][0])[:,0].sigmoid().numpy(),atol=2e-5)
    report=dict(seed=42,epochs=80,best_epoch=best_epoch,validation=stats,parameters=sum(p.numel() for p in model.parameters()),seconds=time.monotonic()-started,
      data_sha256=sha(PUBLIC),model_sha256=sha(OUT/'model.npz'),code_sha256=sha(Path(__file__)),features_sha256=sha(Path(__file__).parent/'features.py'),
      source='https://github.com/hukenovs/hagrid',subject_disjoint=True,public_test_scored=False,independent_personal_test=False,
      aspect_note='Dimensions absent: sampled aspect among .5625,.75,1,4/3,16/9; live uses measured dimensions.',
      reused_negative_labels='Existing reviewed contact/open frames are non-thumb; public grip is NOT a pinch positive.',smoke=False)
    for name,value in [('report',report),('data_audit',audit),('history',history)]:
        (OUT/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2),flush=True)

if __name__=='__main__':main()

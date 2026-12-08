"""Seed42 personal V and two-hand contact heads. Development, not a blind test.

Labels below are visually reviewed stills, NOT all frames of an intent block.
Keep later whole zoom blocks outside fitting. Original deployed heads unchanged.
"""
import json,hashlib,time
from pathlib import Path
import numpy as np
import torch
from torch import nn
from thumb_scroll.features import features
from learned_click.features import extract
ROOT=Path(__file__).parent
SOURCE=ROOT/'diagnostics-v-zoom/run-20261208-182650-1796725610151623600'
OUT=ROOT/'v29_validation/models-02'
V_POS={67,78,232,243,254,386,397,408,419}
V_NEG={1,12,23,34,45,100,111,122,133,199,210,221,279,287,298,309,353,364,375,430,441,452,463}
Z_POS={573,584,595,606,617,694,705,716,727,804,815,826,837,903,914,925,936,1002,1013,1024,1035,
       1122,1134,1146,1158,1170,1230,1242,1254,1266,1278,1290,1350,1362,1374,1386,1398,1410,
       1470,1482,1494,1506,1518,1578,1590,1602,1614}
Z_NEG={529,540,551,650,661,672,749,760,771,848,859,870,881,947,958,969,980,1046,1057,1068,1079,
       1098,1182,1194,1206,1218,1302,1314,1326,1338,1422,1434,1444,1530,1542,1554,1626}
# Full-resolution review corrects contact-sheet reading mistakes. The images,
# not detector confidence or the block label, determine these corrections.
Z_POS=(Z_POS-{1035,1290,1410,1506,1518})|{672,1046}
Z_NEG=(Z_NEG-{672,1046,1057})|{1035,1290,1410,1518}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 OUT.mkdir(exist_ok=False,parents=True);torch.set_num_threads(2);torch.manual_seed(42);rng=np.random.default_rng(42)
 rows=[json.loads(l) for l in (SOURCE/'numeric.jsonl').read_text('utf8').splitlines() if '"kind": "frame"' in l]
 parts={k:[] for k in ('v','zoom')};audit={k:[] for k in parts}
 for r in rows:
  n=int(Path(r['evidence_ref']).stem.split('-')[-1]);hands=r['hands']
  if n in V_POS|V_NEG and len(hands)==1:
   x,valid=features(hands[0]['image_xyz'],r['width']/r['height'])
   if valid[0]:parts['v'].append((x[0],int(n in V_POS),'personal'));audit['v'].append([n,int(n in V_POS)])
  if n in Z_POS|Z_NEG and len(hands)==2:
   for i,h in enumerate(hands):
    x=extract(h['image_xyz'],h['world_xyz'],r['width'],r['height'])
    if x is not None:parts['zoom'].append((x,int(n in Z_POS),'personal'));audit['zoom'].append([n,i,int(n in Z_POS)])
 # Existing reviewed single-hand click/hold/drag sequence is NOT V.
 old=ROOT/'diagnostics/run-20261208-134508-1796708708959764700/numeric.jsonl'
 for r in map(json.loads,old.read_text('utf8').splitlines()):
  if r['kind']!='frame' or r['image_xyz'] is None:continue
  x,valid=features(r['image_xyz'],r['width']/r['height'])
  if valid[0]:parts['v'].append((x[0],0,'prior_non_v'))
 public=ROOT.parent/'gesture-public-neural-v1/prepared/pinch-dataset.npz'
 with np.load(public,allow_pickle=False) as z:
  labels=z['train_source_label'];ids=[]
  for label in np.unique(labels):
   ix=np.flatnonzero(labels==label);ids.extend(rng.choice(ix,min(len(ix),500 if label in ('peace','peace_inverted') else 120),replace=False))
  ids=np.array(ids);x,valid=features(z['train_X'][ids],rng.choice([.75,1.,4/3,16/9],len(ids)))
  for f,l,v in zip(x,labels[ids],valid):
   if v:parts['v'].append((f,int(l in ('peace','peace_inverted')),'public'))
  audit['public_train_ids']=z['train_id'][ids].tolist()
 reports={}
 for name,samples in parts.items():
  torch.manual_seed(42);x=np.array([s[0] for s in samples],np.float32);y=np.array([s[1] for s in samples],np.float32)
  groups=np.array([s[2] for s in samples]);mean=x.mean(0);std=np.maximum(x.std(0),.05)
  weights=np.zeros(len(y),np.float32)
  shares={'personal':.5,'prior_non_v':.1,'public':.4} if name=='v' else {'personal':1.}
  for g,share in shares.items():
   for label in np.unique(y[groups==g]):
    ix=(groups==g)&(y==label);weights[ix]=share/(len(np.unique(y[groups==g]))*ix.sum())
  xt=torch.tensor((x-mean)/std);yt=torch.tensor(y);wt=torch.tensor(weights)
  model=nn.Sequential(nn.Linear(x.shape[1],48 if name=='v' else 32),nn.ReLU(),nn.Linear(48 if name=='v' else 32,16),nn.ReLU(),nn.Linear(16,1))
  opt=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.02)
  history=[];start=time.monotonic()
  for epoch in range(300):
   opt.zero_grad();loss=(nn.functional.binary_cross_entropy_with_logits(model(xt)[:,0],yt,reduction='none')*wt).sum();loss.backward();opt.step()
   if epoch%50==0:history.append([epoch+1,float(loss.detach())])
  export=dict(mean=mean,std=std,layers=3)
  for i,l in enumerate(l for l in model if isinstance(l,nn.Linear)):export[f'w{i}']=l.weight.detach().numpy();export[f'b{i}']=l.bias.detach().numpy()
  np.savez_compressed(OUT/(name+'.npz'),**export)
  reports[name]=dict(n=len(y),positives=int(y.sum()),parameters=sum(p.numel() for p in model.parameters()),epochs=300,history=history,seconds=time.monotonic()-start,sha256=sha(OUT/(name+'.npz')))
 report=dict(seed=42,development_only=True,no_smoke=True,label_review='Full-resolution corrected 672/1046 to contact; 1035/1290/1410/1518 to open; 1057 and1506 excluded as unclear/transition. Rejected models-01 retained.',source_sha256=sha(SOURCE/'numeric.jsonl'),public_sha256=sha(public),
   protocol='Zoom fit only reviewed stills in blocks2/3; blocks4/5 entire replay held out from fitting, same session development. V fit stills cycles1/3/5, cycles2/4/6 not fitted. Earlier 182605 not fitted. Old deployed models unchanged.',models=reports)
 (OUT/'report.json').write_text(json.dumps(report,indent=2),encoding='utf8')
 (OUT/'labels.json').write_text(json.dumps(audit,indent=2),encoding='utf8');print(json.dumps(report,indent=2))
if __name__=='__main__':main()

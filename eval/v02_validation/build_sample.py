import json, re, time, sys, html, csv, urllib.request, urllib.error, numpy as np
BASE='/home/claude/drift/'; OUT=BASE+'v02_validation/'
d=json.load(open(BASE+'eval_build/pools.json')); P=d['pools']
POS=["error","erratum","withdrawn","retracted","removed","corrected","incorrect","mistake","flaw"]
posre=re.compile(r'\b('+'|'.join(POS)+r')',re.I)
excl=set(r['arxiv_id'] for r in csv.DictReader(open(BASE+'eval/sample.csv')))
assert len(excl)==80
pools={};stats={}
for k in ['positive','negative']:
    seen=set();L=[]
    for r in P[k]:
        if r['arxiv_id'] in seen: continue
        seen.add(r['arxiv_id']);L.append(r)
    L2=[r for r in L if r['latest_version']>=2]
    if k=='negative': L2=[r for r in L2 if not posre.search(r['comment'])]
    before=len(L2)
    L3=[r for r in L2 if r['arxiv_id'] not in excl]
    stats[k]=dict(api_hits=len(P[k]),unique=len(L),before_exclusion=before,after_exclusion=len(L3),excluded=before-len(L3))
    assert all(r['latest_version']>=2 for r in L3)
    pools[k]=L3
rng=np.random.default_rng(20261208)
sel=[]
for k in ['positive','negative']:
    idx=rng.permutation(len(pools[k]))
    for i in idx[:60]: sel.append({**pools[k][i],'pool':k})
assert len(sel)==120 and len(set(r['arxiv_id'] for r in sel))==120
print(stats,flush=True)
json.dump({'stats':stats,'sel':sel},open('/tmp/v02_sel.json','w'))
last=[0.0]
def get(url):
    for att in range(6):
        w=3.2-(time.time()-last[0])
        if w>0: time.sleep(w)
        last[0]=time.time()
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'research-sampler/1.0'})
            return 200,urllib.request.urlopen(req,timeout=90).read().decode('utf8','replace')
        except urllib.error.HTTPError as e:
            if e.code==404: return 404,''
            print('retry',att,url,e,file=sys.stderr,flush=True); time.sleep(10*(att+1))
        except Exception as e:
            print('retry',att,url,e,file=sys.stderr,flush=True); time.sleep(10*(att+1))
    return 0,''
def parse(t):
    m=re.search(r'<blockquote class="abstract[^"]*">(.*?)</blockquote>',t,re.S)
    if not m: return None
    s=re.sub(r'<span class="descriptor">.*?</span>','',m.group(1),flags=re.S)
    s=re.sub(r'<[^>]+>','',s)
    return re.sub(r'\s+',' ',html.unescape(s)).strip()
fallbacks=[]; failures=[]
def fetch(i,v):
    st,t=get(f"https://export.arxiv.org/abs/{i}v{v}")
    a=parse(t) if st==200 else None
    if a is None:
        st2,t2=get(f"https://arxiv.org/abs/{i}v{v}")
        a=parse(t2) if st2==200 else None
        fallbacks.append(f"{i}v{v} (export status {st}; fallback {'ok' if a else 'failed'})")
        if a is None: failures.append(f"{i}v{v}")
    return a
rows=[]
for r in sel:
    i=r['arxiv_id']; a1=fetch(i,1); aL=fetch(i,r['latest_version'])
    rows.append({**r,'v1':a1,'lat':aL}); print(len(rows),i,a1 is not None,aL is not None,flush=True)
with open(OUT+'private/sample.csv','w',newline='') as f:
    w=csv.writer(f); w.writerow(['arxiv_id','pool','latest_version','comments'])
    for r in rows: w.writerow([r['arxiv_id'],r['pool'],r['latest_version'],r['comment']])
with open(OUT+'private/abstracts.jsonl','w') as f:
    for r in rows: f.write(json.dumps({'arxiv_id':r['arxiv_id'],'v1_abstract':r['v1'],'latest_abstract':r['lat']})+'\n')
perm=np.random.default_rng(778).permutation(120)
key={}; 
with open(OUT+'labeller_input/blind_input.jsonl','w') as f:
    for n,p in enumerate(perm,1):
        r=rows[p]; key[str(n)]=r['arxiv_id']
        f.write(json.dumps({'item':n,'v1_abstract':r['v1'],'latest_abstract':r['lat']})+'\n')
json.dump(key,open(OUT+'private/key.json','w'),indent=0)
ident=sum(1 for r in rows if r['v1'] is not None and r['v1']==r['lat'])
missing=sum(1 for r in rows if r['v1'] is None or r['lat'] is None)
q=d['queries']
with open(OUT+'private/sample_log.md','w') as f:
    f.write(f"""# Sample log (v0.2 validation, A3)

Built by build/build.py, blind to the tool (nothing under src, tests, e1, labels read or run).

## Queries reused
{len(q)} queries from eval_build/pools.json (monthly windows 2023-01..2026-11, positive and negative) reused unchanged; pools not re-queried.

## Pools (same filtering as eval_build/sample.py: dedupe, latest_version>=2, negative-pool positive-word-stem removal)
{json.dumps(stats,indent=1)}

Pool size before/after exclusion of the 80 E1 papers (eval/sample.csv): positive {stats['positive']['before_exclusion']} -> {stats['positive']['after_exclusion']}; negative {stats['negative']['before_exclusion']} -> {stats['negative']['after_exclusion']}. Total excluded: {stats['positive']['excluded']+stats['negative']['excluded']}.
Latest_version >= 2 verified for all 120 sampled; latest version pinned from pools.json at draw time.

## Sampling
numpy {np.__version__}, default_rng(20261208), one generator; rng.permutation over positive pool then negative pool; first 60 each. Key/item order: default_rng(778).permutation(120) over sample order (positive 60, negative 60).

## Fetch
export.arxiv.org/abs/<id>v<N>, 3.2 s apart, backoff on errors. Fallbacks to arxiv.org / failures: {fallbacks if fallbacks else 'none'}
Papers with a missing abstract (v1 or latest): {missing}
Papers whose v1 and latest abstracts are identical: {ident} of 120

## Deviations
none
""")
print('DONE',ident,missing,fallbacks)

import json, re, time, sys, html, csv, os, urllib.request, urllib.error, numpy as np
BASE='/home/claude/drift/'; OUT=BASE+'v03_validation/'
d=json.load(open(BASE+'eval_build/pools.json')); P=d['pools']
POS=["error","erratum","withdrawn","retracted","removed","corrected","incorrect","mistake","flaw"]
posre=re.compile(r'\b('+'|'.join(POS)+r')',re.I)
e1=set(r['arxiv_id'] for r in csv.DictReader(open(BASE+'eval/sample.csv')))
v2=set(r['arxiv_id'] for r in csv.DictReader(open(BASE+'v02_validation/private/sample.csv')))
assert len(e1)==80 and len(v2)==120
excl=e1|v2; assert len(excl)==200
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
    pools[k]=L3
rng=np.random.default_rng(20261209)
sel=[]
for k in ['positive','negative']:
    idx=rng.permutation(len(pools[k]))
    for i in idx[:180]: sel.append({**pools[k][i],'pool':k})
assert len(sel)==360 and len(set(r['arxiv_id'] for r in sel))==360
assert all(r['latest_version']>=2 and r['arxiv_id'] not in excl for r in sel)
print(stats,flush=True)
CACHE=OUT+'build/fetch_cache.jsonl'
cache={}
if os.path.exists(CACHE):
    for l in open(CACHE): o=json.loads(l); cache[o['key']]=o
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
def clean(s):
    s=re.sub(r'<span class="descriptor">.*?</span>','',s,flags=re.S)
    s=re.sub(r'<[^>]+>','',s)
    return re.sub(r'\s+',' ',html.unescape(s)).strip()
def parse(t):
    m=re.search(r'<blockquote class="abstract[^"]*">(.*?)</blockquote>',t,re.S)
    h=re.search(r'<h1 class="title[^"]*">(.*?)</h1>',t,re.S)
    if not m or not h: return None
    return {'title':clean(h.group(1)),'abstract':clean(m.group(1))}
fallbacks=[];failures=[]
def fetch(i,v):
    key=f"{i}v{v}"
    if key in cache: 
        o=cache[key]; 
        if o.get('fb'): fallbacks.append(o['fb'])
        return o['data']
    st,t=get(f"https://export.arxiv.org/abs/{i}v{v}")
    a=parse(t) if st==200 else None; fb=None
    if a is None:
        st2,t2=get(f"https://arxiv.org/abs/{i}v{v}")
        a=parse(t2) if st2==200 else None
        fb=f"{key} (export status {st}; fallback {'ok' if a else 'failed'})"
        fallbacks.append(fb)
        if a is None: failures.append(key)
    if a is not None:
        with open(CACHE,'a') as f: f.write(json.dumps({'key':key,'data':a,'fb':fb})+'\n')
    return a
rows=[]
for r in sel:
    i=r['arxiv_id']; a1=fetch(i,1); aL=fetch(i,r['latest_version'])
    rows.append({**r,'v1':a1,'lat':aL}); print(len(rows),i,a1 is not None,aL is not None,flush=True)
g=lambda x,k:(x[k] if x else None)
with open(OUT+'private/sample.csv','w',newline='') as f:
    w=csv.writer(f); w.writerow(['arxiv_id','pool','latest_version','comments'])
    for r in rows: w.writerow([r['arxiv_id'],r['pool'],r['latest_version'],r['comment']])
with open(OUT+'private/abstracts.jsonl','w') as f:
    for r in rows: f.write(json.dumps({'arxiv_id':r['arxiv_id'],'v1_title':g(r['v1'],'title'),'latest_title':g(r['lat'],'title'),'v1_abstract':g(r['v1'],'abstract'),'latest_abstract':g(r['lat'],'abstract')})+'\n')
perm=np.random.default_rng(779).permutation(360)
key={}
with open(OUT+'labeller_input/blind_input.jsonl','w') as f:
    for n,p in enumerate(perm,1):
        r=rows[p]; key[str(n)]=r['arxiv_id']
        f.write(json.dumps({'item':n,'v1_abstract':g(r['v1'],'abstract'),'latest_abstract':g(r['lat'],'abstract')})+'\n')
json.dump(key,open(OUT+'private/key.json','w'),indent=0)
ident=sum(1 for r in rows if r['v1'] and r['lat'] and r['v1']['abstract']==r['lat']['abstract'])
missing=sum(1 for r in rows if r['v1'] is None or r['lat'] is None)
with open(OUT+'private/sample_log.md','w') as f:
    f.write(f"""# Sample log (v0.3 validation, A5)

Built by build/build.py (adapted from v02_validation/build/build.py), blind to the tool.

## Pools (dedupe, latest_version>=2, negative-pool positive-word-stem removal, as before)
{json.dumps(stats,indent=1)}

Excluded papers: 200 (E1 80 + v0.2 120). Pool size before/after exclusion: positive {stats['positive']['before_exclusion']} -> {stats['positive']['after_exclusion']}; negative {stats['negative']['before_exclusion']} -> {stats['negative']['after_exclusion']}. Excluded from pools (overlap actually present): {stats['positive']['excluded']+stats['negative']['excluded']}.
Latest_version >= 2 verified for all 360; latest version pinned from pools.json.

## Sampling
numpy {np.__version__}, default_rng(20261209), one generator; permutation over positive pool then negative pool; first 180 each. Key/item order: default_rng(779).permutation(360) over sample order (positive 180, negative 180).

## Fetch
export.arxiv.org/abs/<id>v<N> (titles and abstracts), 3.2 s apart, backoff on errors. Fallbacks to arxiv.org / failures: {fallbacks if fallbacks else 'none'}
Papers with a missing abstract/title (v1 or latest): {missing}
Papers whose v1 and latest abstracts are identical: {ident} of 360

## Deviations
Fetch cache file build/fetch_cache.jsonl added so the run could resume; blind_input contains abstracts only (titles kept in private/abstracts.jsonl), per instructions.
""")
print('DONE',ident,missing,fallbacks)

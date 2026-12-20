"""One continuous endpoint by nominal group. Python 3.10+."""
import csv, json, math, sys, sqlite3, hashlib, statistics as st, shutil, platform
from collections import Counter, defaultdict
from pathlib import Path
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from itertools import combinations
import re

def require(ok,why):
    if not ok: raise ValueError(why)

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def dump(p,x):
    t=p.with_suffix(p.suffix+'.tmp')
    t.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    t.replace(p)

def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def read(p,c):
    meta={'source_sha256':sha(p)}
    if c.get('table'):
        require(not Path(str(p)+'-wal').exists(),'export a consistent, closed SQLite snapshot first')
        with closing(sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)) as db:
            tables=dict(db.execute("select name,sql from sqlite_master where type='table'"))
            name=c['table']
            require(name in tables,'table absent; available '+repr(list(tables)))
            q='SELECT * FROM "'+name.replace('"','""')+'"'
            schema=db.execute('SELECT * FROM pragma_table_info(?)',(name,)).fetchall()
            keys=[r[1] for r in sorted(schema,key=lambda r:r[5]) if r[5]]
            if keys:q+=' ORDER BY '+', '.join('"'+s.replace('"','""')+'"' for s in keys)
            else:
                alias=next((k for k in ('rowid','_rowid_','oid') if k not in {r[1].lower() for r in schema}),None)
                require(alias,"supply a keyed, deterministically ordered extract")
                q+=' ORDER BY '+alias
            cur=db.execute(q)
            cols=[d[0] for d in cur.description]
            data=cur.fetchall()
            meta.update(sql=q,ddl=tables[name],sqlite=sqlite3.sqlite_version)
    else:
        with p.open(encoding=c.get('encoding','utf-8-sig'),newline='') as f:
            rows=csv.reader(f,delimiter=c.get('delimiter',','),strict=True)
            cols=next(rows,[])
            data=list(rows)
    require(data and len(cols)==len(set(cols)) and all(cols),'empty or repeated headers / empty table')
    require(all(len(row)==len(cols) for row in data),'ragged records')
    if c.get("table"):
        meta["schema"]=[dict(cid=r[0],name=r[1],declared_type=r[2],notnull=r[3],pk=r[5]) for r in schema]
    meta.update(columns=cols,n=len(data))
    return meta,[dict(zip(cols,r)) for r in data]

def q(a,p):
    b=sorted(a)
    v=(len(b)-1)*p
    i=int(v)
    return b[i]+(v-i)*(b[math.ceil(v)]-b[i])

def summary(a):
    return dict(n=len(a),mean=st.mean(a),sd=st.stdev(a) if len(a)>1 else None,
                min=min(a),q1=q(a,.25),median=q(a,.5),q3=q(a,.75),max=max(a))

def clean(raw,c):
    m=c['fields']
    require(set(m)=={'group','y','id'} and (m['group'] is None or m['group']) and m['y'],'field roles')
    names=[x for x in m.values() if x is not None]
    require(len(set(names))==len(names) and set(names)<=raw[0].keys(),'mapping error '+repr(names))
    factor=Decimal(str(c['factor']))
    lo,hi=c['bounds']
    require(factor.is_finite() and factor>0 and c['basis'].strip() and c['unit'].strip(),'unit/basis')
    require((lo is None or hi is None or lo<hi) and type(c['independent']) is bool,'bounds/design')
    missing=set(c['missing']); censored=set(c['censored'])
    require(all(isinstance(v,str) and v==v.strip() for v in missing|censored),'use trimmed text markers')
    # Missing codes often apply only to a measurement, not to a category or ID.
    key_missing=set(c.get('id_missing',missing))
    group_missing=set(c.get('group_missing',missing))
    require('' in key_missing and '' in group_missing,'blank keys and groups need explicit disposition')
    require(not missing & censored and '' in missing,'ambiguous markers')
    audit=[]; keys=defaultdict(list)
    for i,row in enumerate(raw,1):
        def field(k):
            v=row[m[k]]
            return '' if v is None else str(v).strip()
        key=field('id') if m['id'] else str(i)
        g=field('group') if m['group'] else 'Overall'; text=field('y')
        flags=[]
        if m['id'] and key in key_missing: flags.append('no_id')
        if m['group'] and g in group_missing: flags.append('no_group')
        y=None; token=text
        if text in missing: flags.append('missing')
        elif text in censored: flags.append('censored')
        else:
            try:
                if not re.fullmatch(r'[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?',text): raise InvalidOperation
                token=Decimal(text)
                z=token*factor
                y=float(z)
                if not math.isfinite(y) or (not y and z): raise InvalidOperation
            except (InvalidOperation,OverflowError):
                flags.append('invalid');y=None;token=text
            if y is not None and ((lo is not None and y<lo) or (hi is not None and y>hi)): flags.append('outside')
        r=dict(row=i,id=key,group=g,y=y,flags=flags)
        audit.append(r)
        if m['id'] and key not in key_missing: keys[key].append((r,(g,token)))
    for records in keys.values():
        if len({t for r,t in records})>1:
            for r,t in records:r['flags'].insert(0,'conflict')
        else:
            for r,t in records[1:]:r['flags'].insert(0,'duplicate')
    cuts=[]
    active=audit
    for reason in ['conflict','duplicate','no_id','no_group','missing','censored','invalid','outside']:
        before=len(active)
        active=[r for r in active if reason not in r['flags']]
        vals=[r['y'] for r in active if r['y'] is not None]
        cuts.append(dict(rule=reason,removed=before-len(active),remaining=len(active),numeric=summary(vals) if vals else None))
    for r in audit:r['action']=r['flags'][0] if r['flags'] else 'keep'
    return audit,cuts

def analyze(a,c):
    groups=defaultdict(list)
    for r in a:
        if r['action']=='keep':groups[r['group']].append(r['y'])
    require(groups,'no eligible records; review audit')
    stats={k:summary(v) for k,v in sorted(groups.items())}
    for r in a:
        if r['action']!='keep':continue
        s=stats[r['group']]; w=1.5*(s['q3']-s['q1'])
        r['screen']='small_n' if s['n']<4 else ('review' if not s['q1']-w<=r['y']<=s['q3']+w else 'inside')
    pairs=[]; warning='Descriptive only. Independence or distribution not established.'
    if c.get('welch') is True:
        require(c['independent'] and str(c.get('assumption_evidence') or '').strip() and len(groups)>=2,'document design and mean-model justification')
        require(all(s['n']>=2 and s['sd']>0 for s in stats.values()),'insufficient n or constant group')
        from scipy.stats import ttest_ind
        for x,y in combinations(stats,2):
            u=ttest_ind(groups[x],groups[y],equal_var=False)
            ci=u.confidence_interval()
            pairs.append(dict(left=x,right=y,difference=stats[x]['mean']-stats[y]['mean'],
                              t=float(u.statistic),df=float(u.df),p=float(u.pvalue),ci95=list(map(float,ci))))
        adj=0
        for i,r in enumerate(sorted(pairs,key=lambda z:z['p'])):
            adj=max(adj,min(1.,(len(pairs)-i)*r['p']))
            r['holm']=adj
        warning='Welch two-sided, left minus right. Marginal 95% intervals; Holm p across all pairs. '+c['assumption_evidence']
    return stats,pairs,warning

def reconcile(a,c,stats,raw):
    buckets=defaultdict(list)
    ungrouped=[]
    for r in a:
        if 'no_group' in r['flags']:ungrouped.append(r['row'])
        else:buckets[r['group']].append(r)
    groups={}
    for g,items in sorted(buckets.items()):
        kept=[r for r in items if r['action']=='keep']
        flagged=[r['row'] for r in kept if r['screen']=='review']
        other=[r['y'] for r in kept if r['screen']!='review']
        groups[g]=dict(input_n=len(items),n=len(kept),excluded=len(items)-len(kept),
            actions=dict(Counter(r['action'] for r in items)),
            zero_n=sum(r['y']==0 for r in kept),review_rows=flagged,
            sensitivity_n=len(other),sensitivity_mean=st.mean(other) if other else None)
    duplicate_rows=[]
    if not c['fields']['id']:
        seen={}
        for j,row in enumerate(raw,1):
            k=tuple(row.values())
            if k in seen:duplicate_rows.append([j,seen[k]])
            else:seen[k]=j
    comparisons=[]
    if len(stats)==2:
        left,right=stats
        delta=stats[left]['mean']-stats[right]['mean']
        x,y=[groups[g]['sensitivity_mean'] for g in (left,right)]
        alt=x-y if None not in (x,y) else None
        comparisons.append(dict(left=left,right=right,observed=delta,sensitivity=alt,
            reversal=(delta*alt<0) if alt is not None else None))
    return dict(input_n=len(a),eligible=sum(s['n'] for s in stats.values()),
        groups=groups,missing_group_rows=ungrouped,exact_repeat_links=duplicate_rows,
        two_group=comparisons)

def report_table(d,c,stats,ledger):
    import html
    def label(s):return html.escape(s).replace('|','&#124;').replace('\n',' ').replace('\r',' ')
    def fmt(t):return '—' if t is None else format(t,'.8g') if isinstance(t,float) else str(t)
    unit=label(c['unit'])
    h=['group','unit','input_n','n','excluded','zero_n','mean','sd','median','q1','q3','review_n','sensitivity_n','sensitivity_mean']
    lines=[f"## {label(c['fields']['y'])} ({unit})",
        f"Records: {ledger['input_n']} input, {ledger['eligible']} retained, {ledger['input_n']-ledger['eligible']} excluded. Missing group: {len(ledger['missing_group_rows'])}.",
        '| Group | In | Kept | Excluded | Zeros | Mean | SD | Median | Q1 | Q3 | Review |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    with (d/'summary.csv').open('w',encoding='utf8',newline='') as fh:
        writer=csv.writer(fh);writer.writerow(h)
        for g,b in ledger['groups'].items():
            row={**b,**stats.get(g,{}),'group':g,'unit':c['unit'],'review_n':len(b['review_rows'])}
            writer.writerow([row.get(k) for k in h])
            lines.append('| '+label(g)+' | '+' | '.join(fmt(row.get(k)) for k in h[2:12])+' |')
    blocks=['\n'.join(lines[:1]),lines[1],'\n'.join(lines[2:]),
        'SD uses n−1. Blank estimates are undefined. Counts refer to records, not necessarily independent subjects.']
    if not c['fields']['id']:
        blocks.append(f"No trusted key. {len(ledger['exact_repeat_links'])} repeated full rows beyond the first, not removed for repetition alone.")
    for g,b in ledger['groups'].items():
        if not b['n']:blocks.append(f"{label(g)}: no eligible measurements. Excluded from plot and comparisons.")
        if b['review_rows']:
            blocks.append(f"{label(g)}: retained {len(b['review_rows'])} IQR flags. Diagnostic only, omitting them gives n={b['sensitivity_n']}, mean {fmt(b['sensitivity_mean'])} {unit}.")
    for x in ledger['two_group']:
        msg=f"Observed mean difference ({label(x['left'])} minus {label(x['right'])}): {fmt(x['observed'])} {unit}."
        if any(b['review_rows'] for b in ledger['groups'].values()):
            msg+=f" Omitting all IQR flags for sensitivity only: {fmt(x['sensitivity'])} {unit}."
            if x['reversal']:msg+=' Direction reverses. Check flagged source records before interpreting the contrast.'
        blocks.append(msg)
    return blocks

def render(d,c,stats,pairs,warning,a,blocks):
    import matplotlib as mpl
    mpl.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import FontProperties,findfont
    from matplotlib.ft2font import FT2Font
    font=c.get('font','DejaVu Sans')
    face=FT2Font(findfont(FontProperties(family=font),fallback_to_default=False))
    require(all(face.get_char_index(ord(x)) for x in ''.join(stats)+c['unit']),'set font with full label coverage')
    require(len(stats)<=40,'split high-cardinality panel; retain full statistics')
    mpl.rcParams.update({'font.family':font,'text.parse_math':False,'svg.hashsalt':'audit1'})
    fig,ax=plt.subplots(figsize=(8,max(3,len(stats)*.51+1.6)),layout='constrained')
    labels=[];marks={}
    for i,(g,s) in enumerate(stats.items()):
        labels.append(f"{g} (n={s['n']})")
        rows=[r for r in a if r['action']=='keep' and r['group']==g]
        for j,r in enumerate(rows):
            h=i+.15+.11*((j*37)%17)/16
            name='obs_'+str(r['row'])
            ax.plot(r['y'],h,'x' if r['screen']=='review' else 'o',color='#27618c',alpha=.62,ms=4,gid=name)
            marks[name]=[r['y'],h]
        ax.plot([s['q1'],s['q3']],[i,i],color='black',lw=2,gid='iqr_'+str(i))
        ax.plot(s['median'],i,'D',color='black',ms=5,gid='median_'+str(i))
    ax.set_yticks(range(len(stats)),labels)
    ax.set_title("Observed values and median with IQR",loc="left",fontsize=12,pad=11)
    ax.set_ylim(len(stats)-.55,-.35)
    ax.set_xlabel(c['fields']['y']+' ('+c['unit']+')')
    ax.spines[['top','right']].set_visible(False)
    ax.grid(axis='x',alpha=.2)
    fig.canvas.draw()
    require(all(face.get_char_index(ord(x)) for x in c['fields']['y']),'missing field glyph')
    require(ax.bbox.width>fig.bbox.width*.36,'shorten labels or split panels')
    fig.savefig(d/'plot.svg',metadata={'Date':None})
    fig.savefig(d/'plot.png',dpi=300)
    plt.close(fig)
    dump(d/'marks.json',marks)
    lines=['# '+str(c['case_id']),c['basis'],warning,
           'Complete eligible records only. Selection may bias summaries. No causal interpretation.',
           '![Observations](plot.png)',
           'Linear axis in '+c['unit']+'. Dots are records, crosses retained for review, vertical offset for visibility only. Black diamond = median, segment = Q1 to Q3 (linear interpolation), not a confidence interval.',
           'Disposition: '+json.dumps(Counter(r['action'] for r in a),sort_keys=True),
           'Source: raw.json (1-based record), audit.json, steps.json and plan.json. SD uses n-1.']
    lines[2:2]=blocks
    lines.append('## Full precision and comparison records')
    lines.append('~~~text')
    for g,s in stats.items():lines.append(g+' | '+json.dumps(s,ensure_ascii=False))
    for r in pairs:lines.append(json.dumps(r,ensure_ascii=False))
    lines.append('~~~')
    (d/'report.md').write_text('\n\n'.join(lines)+'\n',encoding='utf8')

def main(p,d):
    d.mkdir(parents=True,exist_ok=True)
    def log(stage,**kw):
        with (d/'events.jsonl').open('a',encoding='utf8') as f:
            print(json.dumps(dict(time=datetime.now(timezone.utc).isoformat(),stage=stage,**kw)),file=f)
    stage='input'
    try:
        c=load(p);src=(p.parent/c['source']).resolve()
        if c.get('table'):require(not Path(str(src)+'-wal').exists(),'close WAL first')
        code=Path(__file__).resolve()
        version=[sha(p),sha(src),sha(code),sha(code.with_name('verify.py'))]
        if (d/'lock.json').exists():require(load(d/'lock.json')==version,'changed input/code; choose new directory')
        else:
            require(not list(d.iterdir()) or all(t.name=='events.jsonl' for t in d.iterdir()),'choose empty run directory')
            dump(d/'lock.json',version)
        dump(d/'status.json',dict(case_id=c['case_id'],status='partial'))
        log(stage,hashes=version,python=platform.python_version())
        checkpoint=d/'checkpoint.json'
        files=['raw.json','source.json','audit.json','steps.json','plan.json','flow.py','verify.py']
        if checkpoint.exists() and all((d/k).exists() and sha(d/k)==load(checkpoint).get(k) for k in files):
            log('reuse_clean')
            a=load(d/'audit.json')
        else:
            stage='read'
            meta,raw=read(src,c)
            require(meta['source_sha256']==version[1]==sha(src),'source changed')
            dump(d/'source.json',meta);dump(d/'raw.json',raw);dump(d/'plan.json',c)
            for k in ['flow.py','verify.py']:shutil.copyfile(code.with_name(k),d/k)
            stage='clean'
            a,cuts=clean(raw,c)
            dump(d/'audit.json',a);dump(d/'steps.json',cuts)
            dump(checkpoint,{k:sha(d/k) for k in files})
            log(stage,n=len(a),eligible=cuts[-1]['remaining'])
        stage='statistics'
        if not any(r['action']=='keep' for r in a):
            ledger=reconcile(a,c,{},load(d/'raw.json'))
            dump(d/'balance.json',ledger)
            blocks=report_table(d,c,{},ledger)
            (d/'report.md').write_text('PARTIAL: no eligible observations. No plot or inference.\n\n'+'\n\n'.join(blocks),encoding='utf8')
        stats,pairs,w=analyze(a,c)
        cleanrows=[r for r in a if r['action']=='keep']
        dump(d/'clean.json',cleanrows)
        dump(d/'statistics.json',stats);dump(d/'contrasts.json',pairs)
        log(stage,groups=len(stats),pairs=len(pairs))
        stage='balance'
        ledger=reconcile(a,c,stats,load(d/'raw.json'))
        dump(d/'balance.json',ledger)
        blocks=report_table(d,c,stats,ledger)
        (d/'report.md').write_text('PARTIAL: plot and checks pending.\n\n'+'\n\n'.join(blocks),encoding='utf8')
        stage='render'
        render(d,c,stats,pairs,w,a,blocks)
        stage='verify'
        from verify import verify
        verify(d)
        versions={k:v.__version__ for k,v in sys.modules.items() if k in ('matplotlib','numpy','scipy')}
        dump(d/'analysis.json',dict(case_id=c['case_id'],status='verified_component',sources=load(d/'source.json'),
            results=stats,denominators=load(d/'balance.json'),contrasts=pairs,uncertainty=w,changes=load(d/'steps.json'),
            review_rows=[r['row'] for r in cleanrows if r['screen']=='review'],versions=versions))
        dump(d/'hashes.json',{t.name:sha(t) for t in d.iterdir() if t.name not in ['hashes.json','events.jsonl','status.json'] and t.is_file()})
        log(stage,ok=True)
        dump(d/'status.json',dict(case_id=c['case_id'],status='verified_component'))
    except Exception as e:
        log(stage,error=str(e))
        if str(e) not in ['changed input/code; choose new directory','choose empty run directory'] and (d/'lock.json').exists():
            dump(d/'status.json',dict(status='failed',stage=stage,error=str(e)))
        raise

if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]))

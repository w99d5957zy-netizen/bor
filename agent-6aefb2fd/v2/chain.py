"""Checks and report generation shared by the five stages."""
from decimal import Decimal,InvalidOperation
from collections import Counter
from pathlib import Path
import math,statistics as st,json

def require(x,msg):
    if not x:raise ValueError(msg)

def align(primary,other,c,meta):
    a=c['fields'];b=c['mirror']['fields']
    require(set(a)==set(b) and all(not k or k in other[0] for k in b.values()),'mirror fields')
    require(bool(a['id'])==bool(b['id']) and c['mirror']['basis'].strip(),'mirror key or basis')
    def keys(rows,m):
        for r in rows:
            def col(k):
                v=r[m[k]] if m[k] else None
                return '' if v is None else str(v).strip()
            token=col('y')
            if token in c['missing']:token=None
            elif token not in c['censored']:
                try:
                    x=Decimal(token)
                    if x.is_finite() and '_' not in token:token=x
                except InvalidOperation:pass
            yield col('id'),col('group'),token
    def surplus(rows,m,otherkeys):
        pool=Counter(otherkeys);bad=[]
        for i,k in enumerate(keys(rows,m),1):
            if pool[k]:pool[k]-=1
            else:bad.append(dict(row=i,fields=[rows[i-1][j] for j in m.values() if j]))
        return bad
    left=surplus(primary,a,keys(other,b));right=surplus(other,b,keys(primary,a))
    return dict(primary_n=len(primary),mirror_n=len(other),mirror=meta,
        primary_only=left,mirror_only=right,matched=not left and not right)

def profile(raw,a,c):
    result={}
    for k in raw[0]:
        v=[r[k] for r in raw]
        result[k]=dict(role=next((n for n,col in c['fields'].items() if col==k),'unused'),
            null=sum(t is None for t in v),blank=sum(t is not None and not str(t).strip() for t in v),
            types=Counter(type(t).__name__ for t in v),distinct=len(set(v)))
    groups={}
    for r in a:groups.setdefault(r['group'],Counter())[r['action']]+=1
    return dict(basis=c['basis'],columns=result,n=len(raw),actions=Counter(r['action'] for r in a),
        flags=Counter(k for r in a for k in r['flags']),group_flow=groups,
        raw_identical_excess=len(raw)-len({tuple(r.values()) for r in raw}))

def diagnostics(stats,pairs,a,c):
    groups={k:[r for r in a if r['action']=='keep' and r['group']==k] for k in stats}
    diag={};values=[]
    if pairs:from scipy import stats as sc
    for k,rows in groups.items():
        v=[r['y'] for r in rows];values.append(v)
        flagged=[r['row'] for r in rows if r['screen']=='review']
        reduced=[r['y'] for r in rows if r['row'] not in flagged]
        item=dict(rows=[r['row'] for r in rows],retained_extremes=flagged,
                  sensitivity_mean=st.mean(reduced) if reduced else None,zero_n=v.count(0))
        if pairs:
            if 3<=len(v)<=5000 and max(v)>min(v):
                w,p=sc.shapiro(v);item['shapiro']=dict(W=float(w),p=float(p))
            else:item['shapiro']='not estimable or size outside 3..5000'
        diag[k]=item
    result=dict(groups=diag,comparison_family=len(pairs),unit=c['unit'],design=c['basis'])
    if pairs:
        deviations=[[abs(x-st.median(v)) for x in v] for v in values]
        if any(len(set(z))>1 for z in deviations):
            f,p=sc.levene(*values,center='median')
            result['brown_forsythe']=dict(F=float(f),p=float(p))
        else:result['brown_forsythe']='constant absolute deviations'
        if len(values)>2:
            f,p=sc.f_oneway(*values,equal_var=False)
            n=len(values);weights=[len(v)/st.variance(v) for v in values]
            term=sum((1-w/sum(weights))**2/(len(v)-1) for v,w in zip(values,weights))
            result['welch_anova']=dict(F=float(f),p=float(p),df1=n-1,df2=(n*n-1)/(3*term))
    contrasts=[]
    from itertools import combinations
    for x,y in combinations(stats,2):
        if not (diag[x]['retained_extremes'] or diag[y]['retained_extremes']):continue
        full=stats[x]['mean']-stats[y]['mean']
        u,v=diag[x]['sensitivity_mean'],diag[y]['sensitivity_mean']
        delta=None if u is None or v is None else u-v
        contrasts.append(dict(left=x,right=y,primary=full,without_flags=delta,
                         reversal=delta is not None and full*delta<0))
    result['sensitivity']=contrasts
    return result

def narrative(d,stats,pairs,c,diag,quality):
    lines=['## Results for '+c['fields']['y']+' ('+c['unit']+')',
           f"{quality['actions']['keep']} of {quality['n']} records retained. Review decisions in audit.json.",
           '','|Group|n|Mean|Sample SD|Median|Q1 to Q3|True zeros|','|---|---:|---:|---:|---:|---:|---:|']
    def fmt(x):return 'unavailable' if x is None else format(x,'.6g')
    for k,s in stats.items():
        label=k.replace('|','&#124;').replace('\n',' ')
        lines.append('|'+ '|'.join([label,str(s['n']),fmt(s['mean']),fmt(s['sd']),fmt(s['median']),
                      fmt(s['q1'])+' to '+fmt(s['q3']),str(diag['groups'][k]['zero_n'])])+'|')
    lines+=['','Review flags use 1.5 IQR fences at n ≥ 4. Flagged points remain in primary estimates.']
    for k,flow in quality['group_flow'].items():
        if not flow.get('keep'):lines.append(f"Group {k!r}: no usable values among {sum(flow.values())} records. No estimate.")
    for x in diag['sensitivity']:
        lines.append(f"{x['left']} minus {x['right']}: mean difference {fmt(x['primary'])} {c['unit']}, excluding flagged rows for sensitivity only {fmt(x['without_flags'])} {c['unit']}."+
                     (' Direction reverses. Verify the influential records before interpreting.' if x['reversal'] else ''))
    if pairs:
        lines.append('Check diagnostics.json for Shapiro and median-centered Levene diagnostics. Neither establishes independence.')
        if 'welch_anova' in diag:
            z=diag['welch_anova']
            lines.append(f"Overall Welch F({z['df1']}, {fmt(z['df2'])}) = {fmt(z['F'])}, p = {fmt(z['p'])}.")
        for r in pairs:
            lines.append(f"{r['left']} minus {r['right']}: mean difference {fmt(r['difference'])} {c['unit']}, marginal 95% CI [{fmt(r['ci95'][0])}, {fmt(r['ci95'][1])}], Holm p = {fmt(r['holm'])}. "+
                         ('Meets the adjusted 0.05 threshold.' if r['holm']<.05 else 'Does not meet the adjusted 0.05 threshold. This does not establish equivalence.'))
        lines.append('Intervals are per comparison. Practical importance requires a prespecified threshold.')
    else:lines.append('Differences are descriptive. No significance test was requested or justified by this plan.')
    lines+=['','## Full precision and provenance','']
    return '\n'.join(lines)


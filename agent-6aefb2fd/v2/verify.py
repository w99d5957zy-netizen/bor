"""Independent checks on persisted outputs. No import from flow."""
from pathlib import Path
import hashlib, json, math, sqlite3, sys, statistics, xml.etree.ElementTree as ET
from collections import Counter
from itertools import combinations
from fractions import Fraction

def check(b,msg):
    if not b:raise ValueError(msg)

def verify(d,final=False):
    def get(k):return json.loads((d/(k+'.json')).read_text(encoding='utf8'))
    if final:
        check(get('status')['status']=='verified_component','incomplete run')
    a=get('audit'); raw=get('raw'); rows=get('clean');stats=get('statistics')
    c=get('plan');m=c['fields']
    check(len(a)==len(raw)==get('source')['n'],'source size')
    check([r['row'] for r in a]==list(range(1,len(a)+1)),'lineage')
    check([r for r in a if r['action']=='keep']==[{k:v for k,v in r.items() if k!='screen'} for r in rows],'population')
    steps=get('steps')
    n=len(raw)
    for s in steps:
        lost=sum(r['action']==s['rule'] for r in a)
        n-=lost
        check(lost==s['removed'] and n==s['remaining'],'attrition')
    check(n==len(rows)==len(set(r['id'] for r in rows)),'row conservation')
    db=sqlite3.connect(':memory:')
    db.execute('create table obs(i integer primary key,g text,x real)')
    for r in rows:
        src=raw[r['row']-1]
        x=float(Fraction(str(src[m['y']]).strip())*Fraction(str(c['factor'])))
        check(Fraction(r['scaled_decimal'])==Fraction(str(src[m['y']]).strip())*Fraction(str(c['factor'])),'exact unit conversion')
        check(str(src[m['group']]).strip()==r['group'] and math.isclose(x,r['y'],rel_tol=1e-12),'source mapping')
        db.execute('insert into obs values (?,?,?)',(r['row'],r['group'],x))
    report=(d/'report.md').read_text(encoding='utf8')
    quality=get('quality');diag=get('diagnostics')
    check(quality['actions']==Counter(t['action'] for t in a) and quality['n']==len(a),'quality totals')
    check(f"{n} of {len(raw)} records retained." in report,'report denominator')
    if 'mirror' in c:
        m2=get('alignment')
        check(m2['matched'] and m2['primary_n']==m2['mirror_n']==len(raw) and not (m2['primary_only'] or m2['mirror_only']),'alignment')
    check(len(stats)==db.execute('select count(distinct g) from obs').fetchone()[0],'groups')
    xml=ET.parse(d/'plot.svg')
    nodes={e.get('id'):e for e in xml.iter() if e.get('id')}
    marks=get('marks')
    check(set(marks)=={'obs_'+str(r['row']) for r in rows}=={i for i in nodes if i.startswith('obs_')},'SVG ids')
    def point(name):
        u=nodes[name].find('.//{*}use')
        return float(u.get('x')),float(u.get('y'))
    xy=[]
    for k,(x,h) in marks.items():
        check(x==a[int(k[4:])-1]['y'],'mark source')
        xy.append((x,h,*point(k)))
    def affine(j):
        low=min(xy,key=lambda r:r[j]);high=max(xy,key=lambda r:r[j])
        span=high[j]-low[j]
        slope=(high[j+2]-low[j+2])/span if span else 0
        check(slope>0 or not span,'axis direction')
        return lambda v:low[j+2]+slope*(v-low[j])
    fx,fy=affine(0),affine(1)
    for x,h,u,v in xy:check(abs(u-fx(x))<.001 and abs(v-fy(h))<.001,'SVG geometry')
    for i,g in enumerate(stats):
        s=stats[g]
        size,avg,lo,hi=db.execute('select count(*),avg(x),min(x),max(x) from obs where g=?',(g,)).fetchone()
        vals=[v for v, in db.execute('select x from obs where g=? order by x',(g,))]
        qs=statistics.quantiles(vals,n=4,method='inclusive') if size>1 else vals*3
        for key,value in zip(['n','mean','min','max','q1','median','q3'],[size,avg,lo,hi,*qs]):
            check(math.isclose(s[key],value,rel_tol=1e-10,abs_tol=1e-12),'SQL/quantile '+key)
        if size>1:
            sd=math.sqrt(db.execute('select sum((x-?)*(x-?)) from obs where g=?',(avg,avg,g)).fetchone()[0]/(size-1))
            check(math.isclose(sd,s['sd'],rel_tol=1e-9,abs_tol=1e-12),'SD')
        else:check(s['sd'] is None,'singleton SD')
        check(g+' | '+json.dumps(s,ensure_ascii=False) in report,'report mismatch')
        group_rows=[r for r in rows if r['group']==g]
        group=diag['groups'][g]
        check(group['rows']==[r['row'] for r in group_rows] and group['zero_n']==vals.count(0),'diagnostic rows')
        check(quality['group_flow'][g]['keep']==size,'group denominator')
        outliers=[r['row'] for r in group_rows if size>=4 and not qs[0]-1.5*(qs[2]-qs[0])<=r['y']<=qs[2]+1.5*(qs[2]-qs[0])]
        check(outliers==group['retained_extremes'],'review flags')
        remaining=[r['y'] for r in group_rows if r['row'] not in outliers]
        check(group['sensitivity_mean']==statistics.mean(remaining),'sensitivity')
        summary='|'.join('unavailable' if s[k] is None else format(s[k],'.6g') for k in ('mean','sd','median'))
        check('|'+g.replace('|','&#124;').replace('\n',' ')+'|'+str(size)+'|'+summary+'|' in report,'rendered group summary')
        check(abs(point('median_'+str(i))[0]-fx(s['median']))<.001,'median position')
        path=nodes['iqr_'+str(i)].find('.//{*}path').get('d').split()
        check(abs(float(path[1])-fx(s['q1']))<.001 and abs(float(path[4])-fx(s['q3']))<.001,'IQR position')
        for r in rows:
            if r['group']==g:check(.14<marks['obs_'+str(r['row'])][1]-i<.27,'panel')
    pairs=get('contrasts')
    for item in diag['sensitivity']:
        x,y=item['left'],item['right']
        raw_delta=stats[x]['mean']-stats[y]['mean']
        delta=diag['groups'][x]['sensitivity_mean']-diag['groups'][y]['sensitivity_mean']
        check(item['primary']==raw_delta and item['without_flags']==delta and item['reversal']==(raw_delta*delta<0),'sensitivity effect')
        check(f"{x} minus {y}: mean difference {raw_delta:.6g} {c['unit']}, excluding flagged rows for sensitivity only {delta:.6g} {c['unit']}." in report,'sensitivity text')
    check([(t['left'],t['right']) for t in pairs]==(list(combinations(stats,2)) if c.get('welch') else []),'comparison family')
    prev=0
    for i,test in enumerate(sorted(pairs,key=lambda t:t['p'])):
        from scipy.stats import t as dist
        u,v=stats[test['left']],stats[test['right']]
        x,y=u['sd']**2/u['n'],v['sd']**2/v['n']
        df=(x+y)**2/(x*x/(u['n']-1)+y*y/(v['n']-1))
        delta=u['mean']-v['mean'];se=math.sqrt(x+y)
        t=delta/se;p=2*dist.sf(abs(t),df);w=se*dist.ppf(.975,df)
        prev=max(prev,min(1,p*(len(pairs)-i)))
        for value,ref in zip([test['difference'],test['t'],test['df'],test['p'],test['holm'],*test['ci95']],[delta,t,df,p,prev,delta-w,delta+w]):
            check(math.isclose(value,ref,rel_tol=1e-9,abs_tol=1e-12),'Welch or Holm recomputation')
        check(json.dumps(test,ensure_ascii=False) in report and 0<=test['p']<=test['holm']<=1,'contrast')
    from PIL import Image
    with Image.open(d/'plot.png') as img:
        check(min(img.info['dpi'])>=299.9 and img.width>=2399,'PNG resolution')
    pdf=(d/'plot.pdf').read_bytes()
    check(b'/FontFile2' in pdf and b'/Type3' not in pdf,'PDF fonts')
    if final:
        check(get('analysis')['results']==stats and get('analysis')['contrasts']==pairs,'analysis mismatch')
        for k,h in get('hashes').items():check(hashlib.sha256((d/k).read_bytes()).hexdigest()==h,'file changed '+k)
    print('VERIFIED',len(raw),'records',n,'eligible',len(stats),'groups')

if __name__=='__main__':verify(Path(sys.argv[1]),True)

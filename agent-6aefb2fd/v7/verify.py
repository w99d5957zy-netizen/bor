"""Independent checks on persisted outputs. No import from flow."""
from pathlib import Path
import hashlib, json, math, sqlite3, sys, statistics, xml.etree.ElementTree as ET
from collections import Counter

def check(b,msg):
    if not b:raise ValueError(msg)

def check_balance(d,get,raw,a,rows,stats,report,c):
    import csv,html
    b=get('balance')
    with (d/'summary.csv').open(encoding='utf8',newline='') as f:table=list(csv.DictReader(f))
    m=c['fields']
    excluded=[];source=Counter();repeat=[];seen={}
    for i,obs in enumerate(raw,1):
        if not m['id']:
            t=tuple(obs.items())
            if t in seen:repeat.append([i,seen[t]])
            else:seen[t]=i
        v=obs[m['group']] if m['group'] else 'Overall'
        g='' if v is None else str(v).strip()
        if m['group'] and g in c.get('group_missing',c['missing']):excluded.append(i)
        else:source[g]+=1
    check(b['missing_group_rows']==excluded and b['exact_repeat_links']==repeat,'source lineage')
    check([z['group'] for z in table]==sorted(source)==sorted(b['groups']),'all groups including empty')
    check(b['eligible']==len(rows) and b['input_n']==len(raw),'global n')
    check(f"Records: {len(raw)} input, {len(rows)} retained, {len(raw)-len(rows)} excluded. Missing group: {len(excluded)}." in report.splitlines(),'report n')
    def close(x,y):
        if y is None:return x in (None,'')
        return x not in (None,'') and math.isclose(float(x),y,rel_tol=1e-10,abs_tol=1e-12)
    means={}
    for row in table:
        g=row['group'];s=stats.get(g,{});r=b['groups'][g]
        z=[t for t in rows if t['group']==g]
        flags=[]
        if len(z)>=4:
            q1,_,q3=statistics.quantiles([t['y'] for t in z],method='inclusive')
            width=1.5*(q3-q1)
            flags=[t['row'] for t in z if not q1-width<=t['y']<=q3+width]
        check(flags==r['review_rows']==[t['row'] for t in z if t['screen']=='review'],'review links')
        other=[t['y'] for t in z if t['row'] not in flags]
        means[g]=statistics.mean(other) if other else None
        check(r['actions']==Counter(t['action'] for t in a if t['group']==g and 'no_group' not in t['flags']),'group actions')
        fields=dict(input_n=source[g],n=len(z),excluded=source[g]-len(z),zero_n=sum(t['y']==0 for t in z))
        for k,v in dict(fields,sensitivity_n=len(other),sensitivity_mean=means[g]).items():
            check(close(row[k],v) and close(r[k],v),'group ledger '+k)
        check(row['unit']==c['unit'] and int(row['review_n'])==len(flags),'unit/review')
        values=[]
        for k in ('mean','sd','median','q1','q3'):
            check(close(row[k],s.get(k)),'summary '+k)
            values.append('—' if s.get(k) is None else format(s[k],'.8g'))
        label=html.escape(g).replace('|','&#124;').replace('\n',' ').replace('\r',' ')
        cells=[label,*map(str,fields.values()),*values,str(len(flags))]
        check('| '+' | '.join(cells)+' |' in report.splitlines(),'report row')
    check(len(b['two_group'])==int(len(stats)==2),'comparison count')
    for x in b['two_group']:
        u,v=stats
        delta=stats[u]['mean']-stats[v]['mean']
        alt=means[u]-means[v] if None not in (means[u],means[v]) else None
        check([x['left'],x['right']]==[u,v] and close(x['observed'],delta) and close(x['sensitivity'],alt),'sensitivity')
        check(x['reversal']==(delta*alt<0 if alt is not None else None),'reversal')
        check(not x['reversal'] or 'Direction reverses.' in report,'sensitivity warning')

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
        x=float(src[m['y']])*c['factor']
        check((str(src[m['group']]).strip() if m['group'] else 'Overall')==r['group'] and math.isclose(x,r['y'],rel_tol=1e-12),'source mapping')
        db.execute('insert into obs values (?,?,?)',(r['row'],r['group'],x))
    report=(d/'report.md').read_text(encoding='utf8')
    check(len(stats)==db.execute('select count(distinct g) from obs').fetchone()[0],'groups')
    check_balance(d,get,raw,a,rows,stats,report,c)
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
        check(abs(point('median_'+str(i))[0]-fx(s['median']))<.001,'median position')
        path=nodes['iqr_'+str(i)].find('.//{*}path').get('d').split()
        check(abs(float(path[1])-fx(s['q1']))<.001 and abs(float(path[4])-fx(s['q3']))<.001,'IQR position')
        for r in rows:
            if r['group']==g:check(.14<marks['obs_'+str(r['row'])][1]-i<.27,'panel')
    for test in get('contrasts'):
        check(json.dumps(test,ensure_ascii=False) in report and 0<=test['p']<=test['holm']<=1,'contrast')
    if final:
        check(get('analysis')['results']==stats and get('analysis')['denominators']==get('balance')
              and get('analysis')['contrasts']==get('contrasts'),'analysis mismatch')
        check({'raw.json','clean.json','statistics.json','analysis.json','summary.csv','balance.json','plot.png','plot.svg','report.md'}<=set(get('hashes')),'incomplete manifest')
        for k,h in get('hashes').items():check(hashlib.sha256((d/k).read_bytes()).hexdigest()==h,'file changed '+k)
    print('VERIFIED',len(raw),'records',n,'eligible',len(stats),'groups')

if __name__=='__main__':verify(Path(sys.argv[1]),True)

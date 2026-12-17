"""Cross-source comparison and file-based replay. No implicit joins."""
from pathlib import Path
import csv,sys,sqlite3,json,tempfile,math,statistics,traceback
from collections import Counter,defaultdict
from decimal import Decimal,InvalidOperation
from analyze import run,sha,check,save

def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def quote(s):return '"'+s.replace('"','""')+'"'

def reconcile(source,database,config,dest):
    c=load(config)
    fields=c['columns']
    check(fields and all(v['unit'].strip() and v['ref'].strip() and v['kind'] in ('text','decimal') for v in fields.values()),'field evidence')
    check(len({v['db'] for v in fields.values()})==len(fields),'duplicate mapping')
    with source.open(encoding=c.get('encoding','utf-8-sig'),newline='') as f:
        rd=csv.reader(f,delimiter=c.get('delimiter',','),strict=True)
        header=next(rd)
        check(len(header)==len(set(header)) and set(fields)<=set(header),'CSV schema')
        left=[]
        for row in rd:
            check(len(row)==len(header),'CSV width')
            left.append([row[header.index(k)] for k in fields])
    table=quote(c['table'])
    columns=','.join(quote(v['db']) for v in fields.values())
    sql='SELECT '+columns+' FROM '+table
    with sqlite3.connect(database.resolve().as_uri()+'?mode=ro',uri=True) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA trusted_schema=OFF')
        check(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(c['table'],)).fetchone(),'table not found')
        schema=db.execute('PRAGMA table_info('+table+')').fetchall()
        check({v['db'] for v in fields.values()}<={r[1] for r in schema},'SQLite schema mismatch')
        right=db.execute(sql).fetchall()
    def normalize(x,v):
        if x is None or str(x) in v.get('missing',[]):return None
        if v['kind']=='text':return str(x)
        try:n=Decimal(str(x))
        except InvalidOperation:return ('invalid',str(x))
        check(n.is_finite(),'nonfinite decimal')
        return n
    def organize(rows):
        index=defaultdict(list)
        for i,row in enumerate(rows,1):
            index[tuple(normalize(x,v) for x,v in zip(row,fields.values()))].append(i)
        return index
    a,b=organize(left),organize(right)
    matches=[];unmatched=[]
    for key in dict.fromkeys([*a,*b]):
        n=min(len(a[key]),len(b[key]))
        matches.extend(zip(a[key][:n],b[key][:n]))
        for side,idx,rows in [('csv',a[key][n:],left),('db',b[key][n:],right)]:
            unmatched.extend(dict(side=side,record=i,raw=rows[i-1]) for i in idx)
    profile={}
    for j,k in enumerate(fields):
        profile[k]=dict(csv_missing=sum(normalize(r[j],fields[k]) is None for r in left),
                        db_missing=sum(normalize(r[j],fields[k]) is None for r in right),
                        db_types=Counter(type(r[j]).__name__ for r in right))
    save(dest,dict(sql=sql,schema=schema,sqlite=sqlite3.sqlite_version,source_hashes=[sha(x) for x in (source,database,config)],
                   columns=fields,profile=profile,csv_n=len(left),db_n=len(right),matched=matches,unmatched=unmatched,
                   status='mismatch' if unmatched else 'empty' if not left else 'matched_on_selected_columns'))
    check(not unmatched and left,'empty or unmatched sources: see '+str(dest))
    print('PARITY VERIFIED',len(matches))

def verify(source,cfg,folder):
    manifest=load(folder/'run.json')
    check(sha(source)==manifest['source_sha256'] and sha(cfg)==sha(folder/'plan.json'),'input changed')
    c=load(cfg);result=load(folder/'analysis.json')
    with (folder/'included.csv').open(encoding='utf8',newline='') as f:rows=list(csv.DictReader(f))
    check(len(rows)==sum(g['n'] for g in result['groups']),'denominator')
    by={int(r['source_row']):r for r in rows}
    check(len(by)==len(rows),'duplicate row reference')
    for flow,g in zip(result['flow'],result['groups']):
        vals=[float(by[i]['value']) for i in flow['included_rows']]
        check(len(vals)==g['n'] and sum(flow['actions'].values())==flow['raw_n'],'flow')
        if vals:
            check(math.isclose(statistics.mean(vals),g['mean'],abs_tol=1e-12),'mean')
            check(statistics.median(vals)==g['median'],'median')
        if len(vals)>1:check(math.isclose(statistics.stdev(vals),g['sd'],abs_tol=1e-12),'sd')
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'replay'
        run(source,cfg,path)
        check(set(load(path/'run.json')['files'])==set(manifest['files']),'file list')
        for name,digest in manifest['files'].items():
            check(sha(folder/name)==sha(path/name)==digest,'replay mismatch '+name)
    print('REPLAY VERIFIED',len(rows))

if __name__=='__main__':
    op=sys.argv[1];args=list(map(Path,sys.argv[2:]))
    try:
        if op=='match':
            check(not args[-1].exists(),'new report path required')
            reconcile(*args)
        elif op=='check':verify(*args)
        else:raise ValueError('match CSV DB MAP NEW_JSON | check SOURCE PLAN DIRECTORY')
    except Exception:
        traceback.print_exc()
        sys.exit(1)

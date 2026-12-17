"""Run from any directory. Synthetic interface tests, never official cases."""
import sys,json,sqlite3,csv,tempfile,math
from pathlib import Path
sys.dont_write_bytecode=True
from analyze import run,check
base=Path(__file__).resolve().parent
source=base/"example.csv"
def load(p):return json.loads(p.read_text(encoding="utf8"))
with tempfile.TemporaryDirectory() as temp:
    root=Path(temp)
    def test(name,rows=None,**extra):
        cfg=load(base/"plan.json")
        cfg.update(extra)
        f=root/(name+".json")
        f.write_text(json.dumps(cfg),encoding="utf8")
        p=source
        if rows:
            p=root/(name+".csv")
            p.write_text("id,arm,response\n"+rows,encoding="utf8")
        if "table" in cfg:
            p=root/"test.db"
            with sqlite3.connect(p) as db,source.open(encoding="utf8") as stream:
                db.execute("create table measurements(id text,arm text,response text)")
                db.executemany("insert into measurements values(?,?,?)",list(csv.reader(stream))[1:])
            db.close()
        run(p,f,root/name)
        return load(root/name/"analysis.json")
    a=test("gold")
    z=a["comparisons"][0]
    check(a["actions"]==dict(include=8,invalid=1,missing=1,duplicate=1),"counts")
    for k,x in dict(difference=2,df=6,t=math.sqrt(24/5),standardized=2/math.sqrt(5/3),p=23/324).items():
        check(abs(z[k]-x)<1e-10,k)
    check(z["ci"][0]<0<z["ci"][1],"interval")
    check(test("db",table="measurements")==a,"CSV/SQLite")
    check(test("again")==a,"replay")
    b=test("pairs","1,A,1\n2,A,2\n3,A,1\n2,B,5\n3,B,3\n1,B,2\n4,A,0\n",design="paired")
    check(b["comparisons"][0]["difference"]==2 and b["actions"]["incomplete_pair"]==1,"pairs")
    c=test("multi",source.read_text().split("\n",1)[1].rstrip()+"\n11,C,6\n12,C,7\n13,C,8\n",groups=["B","A","C"])
    check(c["welch_anova"]["df1"]==2 and len(c["comparisons"])==3,"multi")
    check(test("rank",method="rank")["comparisons"][0]["rank"]["U"]==14,"rank")
    d=test("conflict","1,A,2\n1,A,4\n2,A,4\n3,B,1\n4,B,1\n")
    check(d["actions"]["conflict"]==2 and "reason" in d["comparisons"][0],"conflict")
    e=test("outlier","1,A,1\n2,A,2\n3,A,3\n4,A,4\n5,A,99\n6,B,1\n7,B,1\n")
    check(e["outliers_retained"]==[5] and e["comparisons"][0]["reason"]=="constant group","outlier")
    print("TEST PASS: reference, SQLite, replay, pairs, multiple groups, ranks, conflict, outlier")
    from audit import reconcile,verify
    from evidence import ranks
    import numpy as np
    from itertools import product
    from analyze import sha
    def must_fail(fn,fragment):
        try:fn()
        except ValueError as exc:
            check(fragment in str(exc),str(exc))
            print("DETECTED",fragment)
        else:raise AssertionError(fragment)
    spec=root/"map.json"
    spec.write_text(json.dumps(dict(table="measurements",columns={
        k:dict(db=k,kind="decimal" if k=="response" else "text",unit="mm" if k=="response" else "ID",
               ref="example.csv header",missing=["NA"]) for k in ("id","arm","response")})),encoding="utf8")
    reconcile(source,root/"test.db",spec,root/"match.json")
    with sqlite3.connect(root/"test.db") as db:
        db.execute("UPDATE measurements SET response='7' WHERE id='05'")
    db.close()
    must_fail(lambda:reconcile(source,root/"test.db",spec,root/"diff.json"),"unmatched sources")
    check(len(load(root/"diff.json")["unmatched"])==2,"unmatched details")
    verify(source,root/"gold.json",root/"gold")
    bad=root/"gold"/"analysis.json"
    bad.write_text(bad.read_text(encoding="utf8").replace('"difference": 2.0','"difference": 7.0'),encoding="utf8")
    mf=root/"gold"/"run.json"
    meta=load(mf);meta["files"]["analysis.json"]=sha(bad)
    mf.write_text(json.dumps(meta),encoding="utf8")
    must_fail(lambda:verify(source,root/"gold.json",root/"gold"),"replay mismatch analysis.json")
    must_fail(lambda:test("badzero",missing=["-0e2"]),"zero sentinel")
    x=np.array([0.,1.,-1.,2.,2.,3.]);y=np.zeros(len(x))
    v=ranks(x,y,True,.05,1,721)
    # Midranks 1.5,1.5,3.5,3.5,5. Observed signed sum = 12.
    gold=sum(abs(sum(a*b for a,b in zip(signs,[1.5,1.5,3.5,3.5,5])))>=12 for signs in product([-1,1],repeat=5))/32
    check(v["p"]==gold and v["zero_pairs"]==1 and abs(v["rank_biserial"]-.8)<1e-12,"midrank gold")
    check(v==ranks(x,y,True,.05,1,721),"seed replay")
    check(ranks(y,y,True,.05,1,721)["reason"]=="all differences zero","undefined")
    f=test("constantRank","1,B,1\n2,B,1\n3,A,2\n4,A,3\n",method="rank")
    check(f["interpretations"][0]["estimate"]==-1,"rank despite constant")
    check(abs(c["descriptive_eta_squared"]["value"]-c["descriptive_eta_squared"]["ss_between"]/c["descriptive_eta_squared"]["ss_total"])<1e-12,"eta")
    check(all(abs(row["p_adjusted"]-min(1,row["p"]*3))<1e-12 for row in c["interpretations"]),"family")
    u=f["comparisons"][0]["rank"]
    check(u["permutations"]==6 and u["extreme"]==2 and abs(u["p"]-1/3)<1e-12,"two extreme allocations")
    check("0.3333333333333333" in (root/"constantRank/summary.txt").read_text(encoding="utf8"),"report")
    print("STATS V3 PASS",gold,v["rank_biserial"],u["p"])

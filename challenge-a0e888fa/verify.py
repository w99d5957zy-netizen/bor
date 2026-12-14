"""Independent accounting checks on a clean.py run directory."""
import csv, hashlib, json, sys, io
from collections import Counter
from decimal import Decimal as D
from fractions import Fraction as F
from pathlib import Path

def check(ok, label):
    if not ok:
        raise ValueError(label)

def verify(p):
    def read(name):
        return (p/name).read_text(encoding="utf8")
    def rows(name):
        with (p/name).open(encoding="utf8",newline="") as f:
            return list(csv.reader(f))
    expected={"source.bin","rules.json","clean.py","audit.jsonl","clean.csv","review.csv","quality.json"}
    hashes=json.loads(read("run.json"))["sha256"]
    check(set(hashes)==expected,"manifest")
    for name,h in hashes.items():
        check(hashlib.sha256((p/name).read_bytes()).hexdigest()==h,name)
    c=json.loads(read("rules.json").lstrip("\ufeff"))
    src=list(csv.reader(io.StringIO((p/"source.bin").read_bytes().decode(c.get("encoding","utf-8-sig")),newline=""),delimiter=c.get("delimiter",",")))
    log=[json.loads(line) for line in read("audit.jsonl").split("\n") if line]
    q=json.loads(read("quality.json"))
    check(len(log)==len(src)-1==q["records"],"record count")
    check(Counter(t["action"] for t in log)==q["actions"],"action counts")
    kept,review=rows("clean.csv"),rows("review.csv")
    check(kept[0]==src[0],"headers")
    keys={}
    j=l=1
    for i,t in enumerate(log,1):
        label=f"record {i}"
        check(t["id"]==i and t["raw"]==dict(zip(src[0],src[i])),label+" source")
        key=tuple(t["key"])
        if t["action"]=="keep":
            check(key not in keys and not t["flags"],label+" key")
            keys[key]=i
            r=c["metrics"][t["metric"]]
            raw=t["raw"].copy()
            a=raw[c["value"]].strip()
            a=r.get("tokens",{}).get(a,a)
            y=F(D(a))*F(D(r["units"][raw[c["unit"]].strip()]))
            check(y==F(D(t["candidate"])) and y>=F(r.get("min",y)) and y<=F(r.get("max",y)),label+" conversion")
            raw.update(zip(c["key"],key))
            raw.update({c["value"]:t["candidate"],c["unit"]:r["target"]})
            check(kept[j]==[raw[x] for x in src[0]],label+" output")
            j+=1
        else:
            check(review[l]==[str(i),t["action"],"|".join(t["flags"]),str(t["peer"] or "")],label+" review")
            if t["action"]=="duplicate":
                check(keys.get(key)==t["peer"] and D(log[t["peer"]-1]["candidate"])==D(t["candidate"]),label+" peer")
            l+=1
    check(j==len(kept) and l==len(review),"partition")
    check(set(q["metrics"])==set(c["metrics"])|{t["metric"] for t in log},"metric coverage")
    for name,d in q["metrics"].items():
        g=[t for t in log if t["metric"]==name]
        flags=Counter(f for t in g for f in t["flags"])
        check(d["n"]==len(g) and flags==d["flags"] and d["missing_or_censored"]==flags["missing_or_censored"],name+" flags")
        check(d["states"]==Counter(t["state"] for t in g) and d["actions"]==Counter(t["action"] for t in g),name+" totals")
    print("verified",len(log),"input",j-1,"kept",l-1,"review or duplicate")

if __name__=="__main__":
    verify(Path(sys.argv[1]))

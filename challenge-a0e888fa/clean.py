"""Dictionary-driven aggregate QC. Python 3.9+, standard library."""
import csv, hashlib, io, json, re, sys, unicodedata
from collections import Counter, defaultdict
from decimal import Decimal as D, Inexact, getcontext
from pathlib import Path
from datetime import datetime, timezone
import shutil

getcontext().prec = 100
getcontext().traps[Inexact] = True
def sha(data):
    return hashlib.sha256(data).hexdigest()

def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True)+"\n", encoding="utf8")

def one(mapping):
    out = {}
    for k,v in mapping:
        if k in out:
            raise ValueError("duplicate config key: "+k)
        out[k] = v
    return out

def norm(s):
    return unicodedata.normalize("NFC", s).strip()

def number(s):
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", s):
        raise ValueError("invalid decimal")
    x = D(s)
    if abs(x.adjusted()) > 500 or len(x.as_tuple().digits)>90:
        raise ValueError("decimal outside supported precision")
    return x

def table(path, header, rows):
    with path.open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)

def run(source, rules, out):
    data, spec = source.read_bytes(), rules.read_bytes()
    c = json.loads(spec.decode("utf-8-sig"), object_pairs_hook=one)
    key, m, v, u = c["key"], c["metric"], c["value"], c["unit"]
    if not key or m not in key or {v,u}.intersection(key) or v==u or len(set(key))!=len(key):
        raise ValueError("key must include metric and exclude measurement and unit")
    text = data.decode(c.get("encoding","utf-8-sig"), errors="strict")
    if "\x00" in text or "\ufffd" in text:
        raise ValueError("check encoding or replacement character")
    reader = csv.reader(io.StringIO(text,newline=""),delimiter=c.get("delimiter",","),strict=True)
    h = next(reader,[])
    required = set(key+[m,v,u]+c.get("compare",[])+c.get("fold",[]))
    if not required.issubset(h) or len(h)!=len(set(h)) or any(not x.strip() for x in h):
        raise ValueError("missing or ambiguous headers: "+repr(h))
    if not set(c.get("fold",[])).issubset(key):
        raise ValueError("fold is restricted to key columns")
    if not c["source"] or not c["metrics"]:
        raise ValueError("provide dictionary references")
    for name,r in c["metrics"].items():
        if not r["ref"] or not r["units"] or not r["target"]:
            raise ValueError("incomplete metric "+name)
        for factor in r["units"].values():
            if number(factor)<=0:
                raise ValueError("nonpositive unit factor")
        if "min" in r and "max" in r and number(r["min"])>number(r["max"]):
            raise ValueError("bounds reversed")
        if "0" in r.get("missing",{}):
            raise ValueError("zero cannot be a default missing code")
    rows,groups = [],defaultdict(list)
    for i,fields in enumerate(reader,1):
        if len(fields)!=len(h):
            raise ValueError(f"ragged record {i} ending at line {reader.line_num}")
        raw = dict(zip(h,fields))
        k = []
        for col in key:
            a = norm(raw[col]) if col in c.get("trim",key) else raw[col]
            if col in c.get("fold",[]): a = a.casefold()
            k.append(c.get("aliases",{}).get(col,{}).get(a,a))
        metric = k[key.index(m)]
        r = c["metrics"].get(metric)
        a,b = norm(raw[v]),norm(raw[u])
        rec = dict(id=i,line_end=reader.line_num,raw=raw,key=k,metric=metric,
                   rule=r["ref"] if r else None, flags=[],state="valid",candidate=None,
                   target=r["target"] if r else None,factor=None,action="keep",peer=None)
        rows.append(rec)
        flags = rec["flags"]
        if not all(t.strip() for t in k): flags.append("missing_key")
        else: groups[tuple(k)].append(rec)
        if not r:
            flags.append("unknown_metric")
            rec["state"]="unresolved"
        else:
            miss = r.get("missing",{})
            a = r.get("tokens",{}).get(a,a)
            if a in miss or not a:
                rec["state"]=miss.get(a,"blank")
                flags.append("missing_or_censored")
            else:
                try:
                    x = number(a)
                except ValueError:
                    flags.append("unparsed")
                    rec["state"]="unparsed"
                else:
                    if b not in r["units"]:
                        flags.append("unknown_unit")
                        rec["state"]="unresolved"
                    else:
                        f = r["units"][b]
                        y = x * number(f)
                        rec.update(candidate=str(y),factor=f)
                        if ("min" in r and y<number(r["min"])) or ("max" in r and y>number(r["max"])):
                            flags.append("outside_bounds")
                            rec["state"]="invalid"
                        elif y==0:
                            rec["state"]="zero"
        if flags: rec["action"]="review"
    duplicates = []
    for k,g in groups.items():
        if len(g)<2: continue
        vals = {(D(t["candidate"]) if t["candidate"] is not None else None,
                 t["state"],tuple(t["raw"][a] for a in c.get("compare",[]))) for t in g}
        merge = len(vals)==1 and all(t["action"]=="keep" for t in g) and c.get("collapse_equal") is True
        duplicates.append(dict(key=k,records=[t["id"] for t in g],merged=merge))
        for j,t in enumerate(g):
            if merge:
                if j:
                    t.update(action="duplicate",peer=g[0]["id"])
                    t["flags"].append("equivalent")
            else:
                t.update(action="review")
                t["flags"].append("key_conflict" if len(vals)>1 else "key_review")
    out.mkdir(parents=True,exist_ok=False)
    (out/"source.bin").write_bytes(data)
    (out/"rules.json").write_bytes(spec)
    shutil.copyfile(__file__,out/"clean.py")
    with (out/"audit.jsonl").open("w",encoding="utf8") as f:
        for t in rows: f.write(json.dumps(t,ensure_ascii=False)+"\n")
    def result(t):
        d = t["raw"].copy()
        d.update(zip(key,t["key"]))
        d[v],d[u] = t["candidate"],t["target"]
        return [d[a] for a in h]
    kept = [t for t in rows if t["action"]=="keep"]
    table(out/"clean.csv",h,[result(t) for t in kept])
    table(out/"review.csv",["record","action","flags","peer"],
          [[t["id"],t["action"],"|".join(t["flags"]),t["peer"]] for t in rows if t["action"]!="keep"])
    report = dict(records=len(rows),actions=Counter(t["action"] for t in rows),groups=duplicates,metrics={},columns={})
    for a in h:
        report["columns"][a] = dict(blank=sum(not norm(t["raw"][a]) for t in rows),
            changed_kept=sum(t["raw"][a]!=z for t,z in zip(kept,[result(t)[h.index(a)] for t in kept])))
    by = defaultdict(list)
    for t in rows: by[t["metric"]].append(t)
    for name in sorted(set(by)|set(c["metrics"])):
        g = by[name]
        miss = sum("missing_or_censored" in t["flags"] for t in g)
        report["metrics"][name]=dict(n=len(g),missing_or_censored=miss,
            fraction=f"{miss}/{len(g)}" if g else None,
            states=Counter(t["state"] for t in g),actions=Counter(t["action"] for t in g),
            flags=Counter(a for t in g for a in t["flags"]),
            converted_candidates=sum(t["factor"] is not None and (D(t["factor"])!=1 or t["raw"][u]!=t["target"]) for t in g))
    dump(out/"quality.json",report)
    status = "empty" if not rows else "review" if any(t["action"]=="review" for t in rows) else "ok"
    dump(out/"run.json",dict(version="1.0",utc=datetime.now(timezone.utc).isoformat(),
        python=sys.version,seed=None,input_name=source.name,status=status,
        sha256={p.name:sha(p.read_bytes()) for p in out.iterdir() if p.is_file()}))
    print(status,len(rows),len(kept))

if __name__=="__main__":
    if len(sys.argv)!=4: sys.exit("python clean.py SOURCE RULES NEW_DIRECTORY")
    run(*map(Path,sys.argv[1:]))

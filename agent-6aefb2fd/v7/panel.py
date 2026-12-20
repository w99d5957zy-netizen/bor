"""Optional panel of descriptive endpoints from one snapshot. No pooled listwise deletion."""
from pathlib import Path
import csv,sys,shutil,json
from flow import main,load,dump,sha,require
from verify import verify

def run(plan,out):
    c=load(plan)
    src=(plan.parent/c["source"]).resolve()
    fields=c["fields"]
    require(set(fields)=={"id","group"} and not c.get("welch"),"panel needs id/group, descriptive endpoints only")
    endpoints=c["endpoints"]
    require(isinstance(endpoints,list) and endpoints,"need endpoints")
    names=[e["y"] for e in endpoints]
    require(len(names)==len(set(names)),"repeated endpoint")
    allowed={"y","unit","bounds","factor","missing","censored","basis"}
    require(all(set(e)<=allowed and allowed-{"missing","censored"}<=set(e) for e in endpoints),"endpoint fields")
    require(all(k in c for k in ("missing","censored","id_missing","group_missing")),"declare markers by role")
    code=Path(__file__).resolve()
    stamp=[sha(plan),sha(src),sha(code),sha(code.with_name("flow.py")),sha(code.with_name("verify.py"))]
    out.mkdir(exist_ok=True,parents=True)
    if (out/"input.json").exists():
        require(load(out/"input.json")==stamp,"changed inputs or code, use new directory")
    else:
        require(not list(out.iterdir()),"choose empty output")
        dump(out/"input.json",stamp)
    shutil.copyfile(code,out/"panel.py")
    shutil.copyfile(plan,out/"spec.json")
    state=dict(case_id=c["case_id"],status="partial",endpoints=[])
    dump(out/"index.json",state)
    summary=[]; fields_out=None
    for i,e in enumerate(endpoints,1):
        label=f"m{i:03d}"
        d=out/label
        p=out/(label+".json")
        step=dict(metric=e["y"],unit=e["unit"],folder=label)
        item={**c,**e,"source":str(src),"basis":c["basis"]+" / "+e["basis"],
              "fields":dict(fields,y=e["y"]),"independent":False}
        del item["y"],item["endpoints"]
        dump(p,item)
        try:
            require(sha(src)==stamp[1],"source changed during batch")
            # Only reuse a fully verified result with this exact plan.
            if (d/"status.json").exists() and load(d/"status.json").get("status")=="verified_component":
                require(load(d/"plan.json")==item and load(d/"source.json")["source_sha256"]==stamp[1],"saved plan or source differs")
            else:main(p,d)
            verify(d,True)
            require(load(d/"source.json")["source_sha256"]==stamp[1],"snapshot mismatch")
            with (d/"summary.csv").open(encoding="utf8",newline="") as f:
                reader=csv.DictReader(f)
                fields_out=reader.fieldnames
                data=list(reader)
            n=load(d/"balance.json")["eligible"]
            require(sum(int(r["n"]) for r in data)==n,"group totals")
            summary.extend([dict(metric=e["y"],folder=label,**r) for r in data])
            step.update(status="verified_component",eligible=n)
        except Exception as ex:
            step.update(status="failed",reason=type(ex).__name__+": "+str(ex))
        state["endpoints"].append(step)
        dump(out/"index.json",state)
    with (out/"panel.csv").open("w",encoding="utf8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=["metric","folder"]+(fields_out or ["group","unit","n"]))
        writer.writeheader()
        writer.writerows(summary)
    with (out/"panel.csv").open(encoding="utf8",newline="") as f:
        require(list(csv.DictReader(f))==summary,"panel serialization")
    lines=["# "+str(c["case_id"]),"Each endpoint has its own denominator. Do not add sample sizes across endpoints."]
    for t in state["endpoints"]:
        label=t["folder"]
        if t["status"]=="failed":lines.append(label+" "+t["metric"]+" FAILED: "+t["reason"])
        else:lines.append(f"[{label} · {t['metric']} ({t['unit']}) · n={t['eligible']}]({label}/report.md)")
    (out/"report.md").write_text("\n\n".join(lines)+"\n",encoding="utf8")
    require(sha(src)==stamp[1],"source changed")
    if all(t["status"]=="verified_component" for t in state["endpoints"]):state["status"]="verified_component"
    state["summary_sha256"]=sha(out/"panel.csv")
    dump(out/"index.json",state)
    print(state["status"],len(summary),"group rows")
    require(state["status"]=="verified_component","partial batch: inspect index.json and individual events")

if __name__=="__main__":run(*map(Path,sys.argv[1:]))

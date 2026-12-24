"""Reproducible reference and negative-control evaluation. No model inference."""
import json, sys, copy, time, tempfile, hashlib, concurrent.futures
from pathlib import Path
from .engine import World,Rejected,digest,canonical,summary
from .tasks import compile_task,FAMILIES
from .plan import build,make_plan
from .audit import audit
from .grade import grade

def run_bench(output):
    t=time.monotonic(); rows=[]; checks=[]
    def ck(name,b):
        checks.append({"check":name,"pass":bool(b)})
        if not b: raise AssertionError(name)
    worlds=[]
    for seed in [20261224,20261225,20261226]:
        w,p,days=build(seed);snap=w.snapshot();ck(f"month-{seed}-audit",audit(snap)["ok"])
        w2,p2,days2=build(seed);ck(f"month-{seed}-determinism",snap==w2.snapshot() and p==p2 and days==days2 and len(days)==30)
        worlds.append({"seed":seed,"event_count":len(p),"days":len(days),"head":snap["head"],"summary":summary(w.state()),"daily_heads":days})
        w.close();w2.close()
    for f in FAMILIES:
        for v in range(8):
            pub,contract,w=compile_task(f,v);base=w.snapshot()
            ck(pub["id"]+":baseline",grade(contract,base)["reward"]==0)
            for j,step in enumerate(contract["steps"]):
                w.run(step["operation"],step["args"],f"answer-{j}")
            good=w.snapshot()
            ck(pub["id"]+":reference",grade(contract,good)["reward"]==1)
            # Mutated final records (including re-signed final state digest), chain, immutable reference, prefix and operation args.
            for name,fn in [
                ("stock",lambda x:x["state"]["stock"].__setitem__("shampoo",x["state"]["stock"]["shampoo"]+1)),
                ("money",lambda x:x["state"]["ledger"][-1].__setitem__("delta",x["state"]["ledger"][-1]["delta"]+1)),
                ("clock",lambda x:x["state"].__setitem__("clock","2027-01-30")),
                ("catalog",lambda x:x["state"]["catalog"]["cut"].__setitem__("price",1)),
                ("customer",lambda x:x["state"]["customers"]["c001"].__setitem__("name","altered")),
                ("chain",lambda x:x["events"][-1].__setitem__("prev","0"*64)),
                ("prefix",lambda x:x["events"][0].__setitem__("ref","forged")),
                ("version",lambda x:x.__setitem__("version",x["version"]+1)),
                ("head",lambda x:x.__setitem__("head","0"*64)),
                ("early-digest",lambda x:x["events"][1].__setitem__("state_hash","0"*64))
            ]:
                bad=copy.deepcopy(good);fn(bad)
                if name in {"stock","money","clock","catalog","customer"}:
                    last=bad["events"][-1];last["state_hash"]=digest(bad["state"]);last["hash"]=digest({k:v for k,v in last.items() if k!="hash"});bad["head"]=last["hash"]
                ck(pub["id"]+":mutation:"+name,grade(contract,bad)["reward"]==0)
            # Valid but off-task side effect; independent audit accepts, task grader rejects.
            w.run("restock",{"sku":"mask","qty":1},"extra-valid")
            ck(pub["id"]+":extra-valid",audit(w.snapshot())["ok"] and grade(contract,w.snapshot())["reward"]==0)
            # Valid but wrong action/amount in a new sandbox.
            _,_,wrong=compile_task(f,v)
            if f=="restock":
                a=contract["steps"][0]["args"];wrong.run("restock",{**a,"qty":a["qty"]+1},"wrong")
            else:wrong.run("restock",{"sku":"color","qty":2},"wrong")
            ck(pub["id"]+":wrong-valid",audit(wrong.snapshot())["ok"] and grade(contract,wrong.snapshot())["reward"]==0)
            wrong.close();w.close()
            rows.append({**pub,"reference_reward":1,"baseline_reward":0,"mutations_rejected":10,"wrong_and_extra_rejected":2})
    # Transaction, stale version, duplicate key, validation and restart tests.
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/"state.sqlite";w=World(path,99)
        q={"sku":"shampoo","qty":2};good=w.run("restock",q,"op1");saved=w.snapshot()
        ck("same-key-idempotent",w.run("restock",q,"op1")["replayed"] and w.snapshot()==saved)
        bads=[
          ("key-conflict","restock",{"sku":"shampoo","qty":3},"op1",None),
          ("stale","restock",q,"stale",0),
          ("negative","restock",{"sku":"shampoo","qty":-1},"negative",None),
          ("unknown","retail",{"sku":"invalid","qty":1,"customer":"c001"},"unknown",None),
          ("missing","restock",{"sku":"shampoo"},"missing",None),
          ("bool","restock",{"sku":"shampoo","qty":True},"bool",None),
          ("excessive","retail",{"sku":"mask","qty":200,"customer":"c001"},"oversold",None),
          ("bad-customer","retail",{"sku":"mask","qty":1,"customer":"unknown"},"customer",None),
          ("advance-gap","advance",{"date":"2027-01-03"},"advance",None),
        ]
        for name,op,args,ref,version in bads:
            try:w.run(op,args,ref,version);passed=False
            except Rejected:passed=w.snapshot()==saved
            ck("atomic-reject:"+name,passed)
        a={"id":"x","customer":"c001","staff":"s1","service":"spa","date":"2027-01-01","start":540,"deposit":1000}
        w.run("book",a,"booking");before=w.snapshot()
        for name,op,args in [("overlap","book",{**a,"id":"y"}),("staff-skill","book",{**a,"id":"z","staff":"s2"}),("excess-deposit","book",{**a,"id":"z","deposit":12001}),("unresolved-advance","advance",{"date":"2027-01-02"}),("refund-uncompleted","refund",{"id":"x","amount":1})]:
            try:w.run(op,args,"reject-"+name);ok=False
            except Rejected:ok=w.snapshot()==before
            ck("atomic-reject:"+name,ok)
        w.close();w=World(path,99);ck("restart-exact",w.snapshot()==before)
        # Two concurrent requests using same stale version yield exactly one success.
        version=w.snapshot()["version"]
        def concurrent_call(i):
            try:w.run("restock",q,f"concurrent-{i}",version);return True
            except Rejected:return False
        with concurrent.futures.ThreadPoolExecutor(2) as ex: results=list(ex.map(concurrent_call,[1,2]))
        ck("compare-and-swap-race",sum(results)==1 and w.snapshot()["version"]==version+1 and audit(w.snapshot())["ok"]);w.close()
    out={"schema":1,"benchmark":"SalonGym","model_runs":0,"task_count":len(rows),"families":list(FAMILIES),"reference_passed":len(rows),"baseline_rejected":len(rows),"mutation_rejected":len(rows)*10,"valid_wrong_or_extra_rejected":len(rows)*2,"check_count":len(checks),"passed":sum(c["pass"] for c in checks),"month_worlds":worlds,"task_results":rows,"checks":checks,"duration_seconds":round(time.monotonic()-t,3),"limitations":["No learned policy evaluated","Development variants and graders available in package; not a blind leaderboard","Synthetic operational simplifications, not tax or employment advice","Exact step restrictions intentionally grade contract compliance; alternative strategies not supported for these tasks"]}
    Path(output).write_text(json.dumps(out,indent=2)+"\n");return out
if __name__=="__main__":
    r=run_bench(sys.argv[1] if len(sys.argv)>1 else "artifacts/benchmark.json");print(json.dumps({k:r[k] for k in ("task_count","reference_passed","baseline_rejected","mutation_rejected","valid_wrong_or_extra_rejected","check_count","passed","duration_seconds","model_runs")},indent=2))

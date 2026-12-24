"""Task compiler: public instructions and separately retained trusted specifications."""
from .engine import World, CATALOG, canonical, digest
from .plan import build
from datetime import date,timedelta
from functools import lru_cache
import random,copy
FAMILIES=("book","reschedule","cancel","complete","no_show","restock","retail","refund","payroll","compound")
@lru_cache(maxsize=12)
def base(seed,days):
    w,_,_=build(seed,days)
    tomorrow=(date.fromisoformat(w.state()["clock"])+timedelta(days=1)).isoformat()
    w.run("advance",{"date":tomorrow},"fixture-advance")
    a={"id":"pending","customer":"c001","staff":"s1","service":"spa","date":tomorrow,"start":540,"deposit":2000}
    w.run("book",a,"fixture-pending")
    a={"id":"finished","customer":"c002","staff":"s2","service":"color","date":tomorrow,"start":540,"deposit":1000}
    w.run("book",a,"fixture-finished");w.run("complete",{"id":"finished"},"fixture-completed")
    snap=w.snapshot();return w,snap
def compile_task(family,variant):
    if family not in FAMILIES or not 0<=variant<8:raise ValueError("invalid family/variant")
    seed=20000+variant;days=2+variant%4; w,snap=base(seed,days)
    day=snap["state"]["clock"]; sku=("shampoo","mask","color")[variant%3];qty=2+variant
    customer=f"c{10+variant:03d}"; start=720+15*variant; task_id=f"{family}-{variant:02d}"
    if family=="book":
        a={"id":f"new-{variant}","customer":customer,"staff":"s4","service":"cut","date":day,"start":start,"deposit":500+100*variant}
        steps=[("book",a)];prompt=f"Book {customer} for a precision cut with s4 on {day} at {start//60:02d}:{start%60:02d}. Use ID {a['id']} and collect a deposit of ${a['deposit']/100:.2f}."
    elif family=="reschedule":
        a={"id":"pending","date":day,"start":start,"staff":"s3"};steps=[("reschedule",a)];prompt=f"Move appointment pending to staff s3 on {day} at {start//60:02d}:{start%60:02d}, retaining its deposit."
    elif family=="cancel":
        steps=[("cancel",{"id":"pending"})];prompt="Cancel appointment pending and return its existing deposit. Leave all other records untouched."
    elif family=="complete":
        steps=[("complete",{"id":"pending"})];prompt="Complete appointment pending today, consume the necessary products and settle the remaining invoice."
    elif family=="no_show":
        steps=[("no_show",{"id":"pending"})];prompt="Mark appointment pending as a no-show today and recognize the retained deposit under salon policy."
    elif family=="restock":
        steps=[("restock",{"sku":sku,"qty":qty})];prompt=f"Receive {qty} units of {sku} and record the purchase at catalogue cost."
    elif family=="retail":
        steps=[("retail",{"sku":sku,"qty":qty,"customer":customer})];prompt=f"Sell {qty} units of {sku} to {customer}, recording payment and inventory consumption."
    elif family=="refund":
        amount=200+variant*100;steps=[("refund",{"id":"finished","amount":amount})];prompt=f"Refund ${amount/100:.2f} on finished. Do not cancel or modify other appointments."
    elif family=="payroll":
        minutes=300+variant*15;steps=[("payroll",{"staff":"s3","date":day,"minutes":minutes})];prompt=f"Record payroll for s3 for {minutes} minutes on {day}, using their posted rate."
    else:
        steps=[("restock",{"sku":"shampoo","qty":qty}),("reschedule",{"id":"pending","date":day,"start":start,"staff":"s3"}),("complete",{"id":"pending"})]
        prompt=f"Receive {qty} units of shampoo, move pending to s3 at {start//60:02d}:{start%60:02d} today, then complete the service. Preserve the deposit and settle the rest."
    public={"id":task_id,"family":family,"instruction":prompt,"day":day,"start_version":snap["version"],"initial_state_sha256":digest(snap["state"]),"difficulty":"multi-step" if len(steps)>1 else "single-step"}
    private={"id":task_id,"initial":snap,"steps":[{"operation":op,"args":a} for op,a in steps],"public_sha256":digest(public)}
    return public,private,w.clone()

def public_manifest():
    return [compile_task(f,v)[0] for f in FAMILIES for v in range(8)]

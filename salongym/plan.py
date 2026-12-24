"""Seeded 30-day plan. Synthetic only; never sourced from a real business."""
import random
from datetime import date,timedelta
from .engine import World,CATALOG,STAFF,canonical,digest
def make_plan(seed=20261224,days=30):
    if not 1<=days<=30: raise ValueError("days 1..30")
    r=random.Random(seed); result=[];seq=0
    def add(day,op,args):
        nonlocal seq;seq+=1;result.append({"day":day,"op":op,"args":args,"ref":f"plan-{seq:05d}"})
    for j in range(days):
        d=(date(2027,1,1)+timedelta(days=j)).isoformat()
        if j: add(d,"advance",{"date":d})
        if j%5==0:
            for sku,q in [("shampoo",55),("mask",20),("color",20)]:add(d,"restock",{"sku":sku,"qty":q})
        for staff,person in STAFF.items():
            start=540
            for k in range(3):
                service=r.choice(person["skills"]); aid=f"a{j+1:02d}-{staff}-{k+1}"
                customer=f"c{r.randrange(1,65):03d}"; deposit=r.choice([0,1000,2000])
                add(d,"book",{"id":aid,"customer":customer,"staff":staff,"service":service,"date":d,"start":start,"deposit":deposit})
                v=r.randrange(100)
                op="cancel" if v<8 else ("no_show" if v<14 else "complete")
                add(d,op,{"id":aid})
                if op=="complete" and r.randrange(20)==0:add(d,"refund",{"id":aid,"amount":500})
                start+=CATALOG[service]["duration"]+15
            add(d,"payroll",{"staff":staff,"date":d,"minutes":480})
        if j%2==0:add(d,"retail",{"sku":r.choice(["shampoo","mask","color"]),"qty":1,"customer":f"c{r.randrange(1,65):03d}"})
    return result
def build(seed=20261224,days=30,path=":memory:"):
    world=World(path,seed);plan=make_plan(seed,days); snapshots={}
    for i,e in enumerate(plan):
        world.run(e["op"],e["args"],e["ref"])
        if i+1==len(plan) or plan[i+1]["day"]!=e["day"]: snapshots[e["day"]]=world.snapshot()["head"]
    return world,plan,snapshots

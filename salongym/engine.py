"""Transactional, event-sourced simulator. All amounts in integer USD cents."""
from __future__ import annotations
import hashlib, json, sqlite3, threading, re
from pathlib import Path
from dataclasses import dataclass
from typing import Any
from datetime import date, timedelta

def canonical(x): return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
def digest(x): return hashlib.sha256(canonical(x).encode()).hexdigest()
class Rejected(ValueError): pass
def require(condition,message):
    if not condition: raise Rejected(message)
def integer(x,lo=0,hi=10**9): return type(x) is int and lo<=x<=hi
def valid_id(x): return isinstance(x,str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",x) is not None
def iso(x): 
    try: return isinstance(x,str) and date.fromisoformat(x).isoformat()==x
    except (ValueError,TypeError): return False

CATALOG={
 "cut":{"name":"Precision cut","price":6500,"duration":60,"supplies":{"shampoo":1}},
 "spa":{"name":"Signature head spa","price":12000,"duration":90,"supplies":{"shampoo":2,"mask":1}},
 "color":{"name":"Colour refresh","price":15500,"duration":120,"supplies":{"color":2,"shampoo":1}},
 "blow":{"name":"Blowout","price":4500,"duration":45,"supplies":{"shampoo":1}}
}
STOCK={"shampoo":{"cost":450,"retail":1200,"opening":180},"mask":{"cost":700,"retail":2000,"opening":85},"color":{"cost":900,"retail":2600,"opening":90}}
STAFF={f"s{i}":{"name":n,"hourly_cents":r,"skills":skills,"starts":540,"ends":1080} for i,n,r,skills in [(1,"Amara",2200,["cut","spa","blow"]),(2,"Nia",2400,["cut","color","blow"]),(3,"Kai",2100,["spa","blow"]),(4,"Maya",2500,["cut","color","spa","blow"])]}
SCHEMA={
 "book":["id","customer","staff","service","date","start","deposit"],
 "cancel":["id"],"complete":["id"],"no_show":["id"],"reschedule":["id","date","start","staff"],
 "restock":["sku","qty"],"retail":["sku","qty","customer"],"refund":["id","amount"],
 "payroll":["staff","date","minutes"],"advance":["date"]
}
def initial(seed=1):
    return {"seed":seed,"clock":"2027-01-01","catalog":json.loads(canonical(CATALOG)),"staff":json.loads(canonical(STAFF)),
    "customers":{f"c{i:03d}":{"name":f"Synthetic client {i:03d}"} for i in range(1,65)},
    "stock":{k:d["opening"] for k,d in STOCK.items()},"appointments":{},"ledger":[],
    "payroll":{},"retail_sales":[]}
def post(s,ref,kind,lines):
    require(sum(v for _,v in lines)==0,"journal not balanced")
    for account,delta in lines:
        require(type(delta) is int,"noninteger amount")
        s["ledger"].append({"ref":ref,"kind":kind,"date":s["clock"],"account":account,"delta":delta})
def available(s,staff,service,day,start,exclude=None):
    spec=s["catalog"][service]; person=s["staff"][staff]; end=start+spec["duration"]
    require(service in person["skills"],"staff not qualified")
    require(person["starts"]<=start and end<=person["ends"],"outside shift")
    for a in s["appointments"].values():
        if a["id"]==exclude or a["date"]!=day or a["staff"]!=staff or a["status"] not in ("booked","completed","no_show"): continue
        require(end<=a["start"] or start>=a["start"]+a["duration"],"staff schedule conflict")
    return end
def change(s,op,p,ref):
    require(op in SCHEMA and type(p) is dict and set(p)==set(SCHEMA[op]),"invalid tool schema")
    today=s["clock"]; ap=s["appointments"]; cap=s["catalog"]
    if op=="advance":
        require(iso(p["date"]) and today<p["date"]<="2027-01-30","invalid day advance")
        require((date.fromisoformat(p["date"])-date.fromisoformat(today)).days==1,"advance one day")
        require(not any(a["status"]=="booked" and a["date"]<p["date"] for a in ap.values()),"unresolved prior appointment")
        s["clock"]=p["date"]; return
    if op=="book":
        require(valid_id(p["id"]) and p["id"] not in ap,"duplicate or invalid appointment")
        require(isinstance(p["customer"],str) and p["customer"] in s["customers"],"unknown customer")
        require(isinstance(p["staff"],str) and p["staff"] in s["staff"] and isinstance(p["service"],str) and p["service"] in cap,"unknown staff or service")
        require(iso(p["date"]) and today<=p["date"]<="2027-01-30","date unavailable")
        require(integer(p["start"],0,1440),"invalid start")
        spec=cap[p["service"]]; require(integer(p["deposit"],0,spec["price"]),"invalid deposit")
        available(s,p["staff"],p["service"],p["date"],p["start"])
        a={**p,"duration":spec["duration"],"price":spec["price"],"status":"booked","paid":p["deposit"],"refunded":0}
        ap[p["id"]]=a
        if p["deposit"]: post(s,ref,"deposit",[("cash",p["deposit"]),("customer_deposits",-p["deposit"])])
        return
    if op in ("cancel","complete","no_show","reschedule","refund"):
        require(isinstance(p["id"],str) and p["id"] in ap,"unknown appointment")
        a=ap[p["id"]]
        if op=="refund":
            require(a["status"]=="completed","only completed service refundable")
            require(integer(p["amount"],1,a["paid"]-a["refunded"]),"invalid or excessive refund")
            a["refunded"]+=p["amount"]; post(s,ref,"refund",[("cash",-p["amount"]),("refunds",p["amount"])])
            return
        require(a["status"]=="booked","appointment not booked")
        if op=="reschedule":
            require(isinstance(p["staff"],str) and p["staff"] in s["staff"],"unknown staff")
            require(iso(p["date"]) and today<=p["date"]<="2027-01-30" and integer(p["start"],0,1440),"invalid slot")
            available(s,p["staff"],a["service"],p["date"],p["start"],a["id"])
            a.update({k:p[k] for k in ("staff","date","start")}); return
        require(a["date"]>=today,"past appointment")
        if op=="cancel":
            a["status"]="cancelled"
            if a["deposit"]:
                post(s,ref,"deposit_return",[("cash",-a["deposit"]),("customer_deposits",a["deposit"])])
                a["refunded"]=a["deposit"]
            return
        require(a["date"]==today,"appointment is not today")
        if op=="no_show":
            a["status"]="no_show"
            if a["deposit"]: post(s,ref,"no_show_fee",[("customer_deposits",a["deposit"]),("service_revenue",-a["deposit"])])
            return
        for sku,qty in cap[a["service"]]["supplies"].items(): require(s["stock"][sku]>=qty,"insufficient service stock")
        for sku,qty in cap[a["service"]]["supplies"].items():
            s["stock"][sku]-=qty; cost=STOCK[sku]["cost"]*qty
            post(s,ref,"consumption",[("cost_of_goods",cost),("inventory",-cost)])
        due=a["price"]-a["deposit"]
        post(s,ref,"service",[("cash",due),("customer_deposits",a["deposit"]),("service_revenue",-a["price"])])
        a["paid"]=a["price"]; a["status"]="completed"; return
    if op in ("retail","restock"):
        require(isinstance(p["sku"],str) and p["sku"] in STOCK and integer(p["qty"],1,200),"invalid stock movement")
        sku,q=p["sku"],p["qty"]; cost=STOCK[sku]["cost"]*q
        if op=="restock":
            s["stock"][sku]+=q; post(s,ref,"restock",[("inventory",cost),("cash",-cost)]);return
        require(isinstance(p["customer"],str) and p["customer"] in s["customers"],"unknown customer")
        require(s["stock"][sku]>=q,"insufficient retail stock")
        val=STOCK[sku]["retail"]*q; s["stock"][sku]-=q
        s["retail_sales"].append({"ref":ref,"date":today,"sku":sku,"qty":q,"customer":p["customer"],"amount":val})
        post(s,ref,"retail",[("cash",val),("retail_revenue",-val),("cost_of_goods",cost),("inventory",-cost)]);return
    if op=="payroll":
        require(isinstance(p["staff"],str) and p["staff"] in s["staff"] and p["date"]==today and integer(p["minutes"],15,540) and p["minutes"]%15==0,"invalid payroll")
        key=p["staff"]+":"+today; require(key not in s["payroll"],"already paid")
        minutes=p["minutes"]; amount=(s["staff"][p["staff"]]["hourly_cents"]*minutes+30)//60
        s["payroll"][key]={"staff":p["staff"],"date":today,"minutes":minutes,"amount":amount}
        post(s,ref,"payroll",[("wage_expense",amount),("cash",-amount)]);return
    raise Rejected("unknown action")

class World:
    """One isolated SQLite run. Journal and materialization commit atomically."""
    def __init__(self,path=":memory:",seed=1):
        self.db=sqlite3.connect(str(path),isolation_level=None,check_same_thread=False)
        self.db.row_factory=sqlite3.Row
        self.lock=threading.RLock()
        self.db.executescript("CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY CHECK(id=1),json TEXT NOT NULL); CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,ref TEXT UNIQUE NOT NULL,operation TEXT NOT NULL,args TEXT NOT NULL,prev TEXT NOT NULL,hash TEXT NOT NULL,state_hash TEXT NOT NULL);")
        if not self.db.execute("SELECT 1 FROM state WHERE id=1").fetchone():
            s=initial(seed); self.db.execute("INSERT INTO state VALUES(1,?)",(canonical(s),))
    def close(self): self.db.close()
    def state(self):
        return json.loads(self.db.execute("SELECT json FROM state WHERE id=1").fetchone()[0])
    def events(self):
        return [{**dict(r),"args":json.loads(r["args"])} for r in self.db.execute("SELECT * FROM events ORDER BY seq")]
    def run(self,op,args,ref,expected_version=None):
        require(valid_id(ref),"invalid request id")
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                old=self.db.execute("SELECT * FROM events WHERE ref=?",(ref,)).fetchone()
                if old:
                    require(old["operation"]==op and old["args"]==canonical(args),"idempotency key conflict")
                    self.db.execute("COMMIT"); return {"ok":True,"replayed":True,"version":old["seq"],"state_hash":old["state_hash"]}
                last=self.db.execute("SELECT seq,hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
                seq=(last["seq"] if last else 0)+1
                require(expected_version is None or (type(expected_version) is int and expected_version==seq-1),"stale version")
                s=self.state();change(s,op,args,ref); sh=digest(s); prev=last["hash"] if last else "0"*64
                e={"seq":seq,"ref":ref,"operation":op,"args":args,"prev":prev,"state_hash":sh}; eh=digest(e)
                self.db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?)",(seq,ref,op,canonical(args),prev,eh,sh))
                self.db.execute("UPDATE state SET json=? WHERE id=1",(canonical(s),))
                self.db.execute("COMMIT");return {"ok":True,"version":seq,"state_hash":sh}
            except BaseException:
                self.db.execute("ROLLBACK");raise
    def snapshot(self):
        with self.lock:
            s=self.state();ev=self.events()
            return {"version":len(ev),"head":ev[-1]["hash"] if ev else "0"*64,"state":s,"events":ev}
    def clone(self):
        out=World(":memory:",self.state()["seed"])
        with self.lock: self.db.backup(out.db)
        return out

def summary(s):
    bal={}
    for e in s["ledger"]:bal[e["account"]]=bal.get(e["account"],0)+e["delta"]
    return {"day":s["clock"],"completed":sum(a["status"]=="completed" for a in s["appointments"].values()),"booked":sum(a["status"]=="booked" for a in s["appointments"].values()),"cancelled":sum(a["status"]=="cancelled" for a in s["appointments"].values()),"no_show":sum(a["status"]=="no_show" for a in s["appointments"].values()),"gross_revenue":-bal.get("service_revenue",0)-bal.get("retail_revenue",0),"refunds":bal.get("refunds",0),"sales_cash":bal.get("cash",0),"payroll":bal.get("wage_expense",0),"cogs":bal.get("cost_of_goods",0),"deposit_liability":-bal.get("customer_deposits",0),"stock":s["stock"],"net_income":-bal.get("service_revenue",0)-bal.get("retail_revenue",0)-bal.get("refunds",0)-bal.get("wage_expense",0)-bal.get("cost_of_goods",0)}

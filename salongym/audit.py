"""Independent ledger/state oracle; deliberately does not import engine or change()."""
import hashlib,json
from collections import Counter, defaultdict
from datetime import date
def ser(x): return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
def sha(x): return hashlib.sha256(ser(x).encode()).hexdigest()
PRICE={"cut":6500,"spa":12000,"color":15500,"blow":4500}
DUR={"cut":60,"spa":90,"color":120,"blow":45}
USE={"cut":{"shampoo":1},"spa":{"shampoo":2,"mask":1},"color":{"color":2,"shampoo":1},"blow":{"shampoo":1}}
COST={"shampoo":450,"mask":700,"color":900}; RETAIL={"shampoo":1200,"mask":2000,"color":2600}
OPEN={"shampoo":180,"mask":85,"color":90}
RATE={"s1":2200,"s2":2400,"s3":2100,"s4":2500}
NAMES={"cut":"Precision cut","spa":"Signature head spa","color":"Colour refresh","blow":"Blowout"}
PEOPLE={"s1":("Amara",["cut","spa","blow"]),"s2":("Nia",["cut","color","blow"]),"s3":("Kai",["spa","blow"]),"s4":("Maya",["cut","color","spa","blow"])}
SCHEMAS={"advance":{"date"},"book":{"id","customer","staff","service","date","start","deposit"},"cancel":{"id"},"no_show":{"id"},"complete":{"id"},"reschedule":{"id","date","start","staff"},"refund":{"id","amount"},"restock":{"sku","qty"},"retail":{"sku","qty","customer"},"payroll":{"staff","date","minutes"}}
SKILLS={"s1":{"cut","spa","blow"},"s2":{"cut","color","blow"},"s3":{"spa","blow"},"s4":{"cut","color","spa","blow"}}
def audit(snapshot):
    errors=[]
    def check(b,label):
        if not b: errors.append(label)
    try:
        s=snapshot["state"]; events=snapshot["events"]
        catalog={k:{"name":NAMES[k],"price":PRICE[k],"duration":DUR[k],"supplies":USE[k]} for k in PRICE}
        staff={k:{"name":v[0],"skills":v[1],"hourly_cents":RATE[k],"starts":540,"ends":1080} for k,v in PEOPLE.items()}
        customers={f"c{i:03d}":{"name":f"Synthetic client {i:03d}"} for i in range(1,65)}
        check(s["catalog"]==catalog and s["staff"]==staff and s["customers"]==customers and type(s["seed"]) is int,"immutable reference data")
        clock="2027-01-01"; ap={}; stock=OPEN.copy(); payroll={}; retail=[]; ledger=[];seen=set();prev="0"*64
        def entries(ref,kind,*lines):
            for ac,d in lines: ledger.append({"ref":ref,"kind":kind,"date":clock,"account":ac,"delta":d})
        def slot(staff,service,day,start,skip=""):
            check(staff in SKILLS and service in SKILLS[staff],"qualification")
            check(type(start) is int and 540<=start and start+DUR[service]<=1080,"shift")
            for i,a in ap.items():
                if i!=skip and a["date"]==day and a["staff"]==staff and a["status"] in ("booked","completed","no_show"):
                    check(start+DUR[service]<=a["start"] or a["start"]+a["duration"]<=start,"overlap")
        for i,event in enumerate(events,1):
            e=dict(event); h=e.pop("hash")
            check(e["seq"]==i and e["prev"]==prev and sha(e)==h,"chain")
            prev=h; r=e["ref"]; check(r not in seen,"unique request"); seen.add(r)
            op=e["operation"]; p=e["args"]
            check(op in SCHEMAS and type(p) is dict and set(p)==SCHEMAS[op],"event schema")
            if op=="advance":
                check((date.fromisoformat(p["date"])-date.fromisoformat(clock)).days==1 and p["date"]<="2027-01-30","calendar")
                check(not any(a["status"]=="booked" and a["date"]<p["date"] for a in ap.values()),"past pending")
                clock=p["date"]
            elif op=="book":
                a=p.copy();sid=a["service"];dep=a["deposit"];check(a["id"] not in ap,"unique appointment")
                check(clock<=a["date"]<="2027-01-30" and 0<=dep<=PRICE[sid] and type(dep) is int,"booking bounds")
                check(a["customer"] in {f"c{x:03d}" for x in range(1,65)},"customer")
                slot(a["staff"],sid,a["date"],a["start"])
                a.update(duration=DUR[sid],price=PRICE[sid],status="booked",paid=dep,refunded=0);ap[a["id"]]=a
                if dep: entries(r,"deposit",("cash",dep),("customer_deposits",-dep))
            elif op in ("cancel","complete","no_show","reschedule","refund"):
                a=ap[p["id"]]; dep=a["deposit"];price=a["price"]
                if op=="refund":
                    check(a["status"]=="completed" and 0<p["amount"]<=a["paid"]-a["refunded"] and type(p["amount"]) is int,"refund bounds")
                    a["refunded"]+=p["amount"];entries(r,"refund",("cash",-p["amount"]),("refunds",p["amount"]))
                else:
                    check(a["status"]=="booked","appointment transition")
                    if op=="reschedule":
                        check(clock<=p["date"]<="2027-01-30","reschedule date")
                        slot(p["staff"],a["service"],p["date"],p["start"],a["id"])
                        for k in ("staff","date","start"):a[k]=p[k]
                    elif op=="cancel":
                        check(a["date"]>=clock,"cancel date");a["status"]="cancelled";a["refunded"]=dep
                        if dep:entries(r,"deposit_return",("cash",-dep),("customer_deposits",dep))
                    elif op=="no_show":
                        check(a["date"]==clock,"no-show day");a["status"]="no_show"
                        if dep:entries(r,"no_show_fee",("customer_deposits",dep),("service_revenue",-dep))
                    else:
                        check(a["date"]==clock,"completion date")
                        for sku,q in sorted(USE[a["service"]].items()):
                            stock[sku]-=q;check(stock[sku]>=0,"stock negative")
                            v=q*COST[sku];entries(r,"consumption",("cost_of_goods",v),("inventory",-v))
                        entries(r,"service",("cash",price-dep),("customer_deposits",dep),("service_revenue",-price))
                        a.update(status="completed",paid=price)
            elif op=="restock":
                sku=p["sku"];q=p["qty"];check(type(q) is int and 1<=q<=200,"restock qty")
                stock[sku]+=q;v=q*COST[sku];entries(r,"restock",("inventory",v),("cash",-v))
            elif op=="retail":
                sku=p["sku"];q=p["qty"];check(type(q) is int and 1<=q<=200,"retail qty")
                check(p["customer"] in {f"c{x:03d}" for x in range(1,65)},"retail customer");stock[sku]-=q
                check(stock[sku]>=0,"stock negative");v=RETAIL[sku]*q;cost=COST[sku]*q
                retail.append({"ref":r,"date":clock,"sku":sku,"qty":q,"customer":p["customer"],"amount":v})
                entries(r,"retail",("cash",v),("retail_revenue",-v),("cost_of_goods",cost),("inventory",-cost))
            elif op=="payroll":
                key=p["staff"]+":"+clock;m=p["minutes"]
                check(p["date"]==clock and key not in payroll and type(m) is int and 15<=m<=540 and m%15==0,"payroll bounds")
                # Quarter-hour increments with supplied even rates are exact.
                amount=RATE[p["staff"]]*m//60
                payroll[key]={"staff":p["staff"],"date":clock,"minutes":m,"amount":amount}
                entries(r,"payroll",("wage_expense",amount),("cash",-amount))
            else:errors.append("unknown operation")
            shadow={"seed":s["seed"],"clock":clock,"catalog":catalog,"staff":staff,"customers":customers,"stock":stock,"appointments":ap,"ledger":ledger,"payroll":payroll,"retail_sales":retail}
            check(sha(shadow)==e["state_hash"],"per-event state digest")
        check(snapshot["version"]==len(events) and snapshot["head"]==prev,"tip")
        check(s["clock"]==clock and s["appointments"]==ap and s["stock"]==stock and s["payroll"]==payroll and s["retail_sales"]==retail,"materialized entities")
        check(s["ledger"]==ledger,"independent journal")
        check(not events or events[-1]["state_hash"]==sha(s),"state digest")
        # independently derive liability and inventory from final entity conservation
        balances=Counter();per_ref=Counter()
        for l in s["ledger"]:
            check(type(l["delta"]) is int,"integer cents");balances[l["account"]]+=l["delta"];per_ref[l["ref"]]+=l["delta"]
        check(all(v==0 for v in per_ref.values()) and sum(balances.values())==0,"double-entry")
        check(-balances["customer_deposits"]==sum(a["deposit"] for a in ap.values() if a["status"]=="booked"),"deposit conservation")
        check(balances["inventory"]==sum((stock[k]-OPEN[k])*COST[k] for k in stock),"inventory conservation")
        check(-balances["service_revenue"]==sum(a["price"] if a["status"]=="completed" else (a["deposit"] if a["status"]=="no_show" else 0) for a in ap.values()),"service revenue")
        check(-balances["retail_revenue"]==sum(x["amount"] for x in retail),"retail revenue")
        check(balances["wage_expense"]==sum(x["amount"] for x in payroll.values()),"wage conservation")
        return {"ok":not errors,"errors":sorted(set(errors)),"events":len(events),"balance":sum(balances.values())}
    except (KeyError,ValueError,TypeError,IndexError,AttributeError,OverflowError) as ex:
        return {"ok":False,"errors":["malformed snapshot: "+type(ex).__name__]}

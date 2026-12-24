"""Exercise the actual agent HTTP interface, without exposing evaluator endpoints."""
import sys,json,urllib.request,urllib.error,threading, tempfile
from http.server import ThreadingHTTPServer
from pathlib import Path
from salongym.tasks import compile_task
from salongym.server import App,make_handler
from salongym.grade import grade
def run():
 pub,contract,w=compile_task("compound",4)
 server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(App(w,"agent",pub)))
 thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
 url=f"http://127.0.0.1:{server.server_port}"
 def req(path,body=None):
    try:
      request=urllib.request.Request(url+path,data=json.dumps(body).encode() if body is not None else None,headers={"Content-Type":"application/json"})
      with urllib.request.urlopen(request,timeout=3) as r:return r.status,json.load(r)
    except urllib.error.HTTPError as e:return e.code,json.load(e)
 checks={}
 try:
    checks["agent_task_public_only"]=req("/api/task")== (200,{"task":pub})
    checks["schema_has_no_answers"]=len(req("/api/tools")[1]["tools"])==10
    checks["grade_hidden"]=req("/api/grade",{})[0]==404
    checks["reset_hidden"]=req("/api/reset",{"family":"book","variant":0})[0]==404
    checks["report_hidden"]=req("/api/report")[0]==404
    v=req("/api/state")[1]["version"];snap=req("/api/export")[1]
    checks["no_op_rejected"]=grade(contract,snap)["reward"]==0
    x={"operation":"restock","args":{"sku":"shampoo","qty":-1},"ref":"bad","expected_version":v}
    checks["bad_operation_atomic"]=req("/api/action",x)[0]==409 and req("/api/export")[1]==snap
    for i,step in enumerate(contract["steps"]):
        x={**step,"ref":f"agent-{i}","expected_version":v+i}
        status,result=req("/api/action",x); checks[f"tool_step_{i+1}"]=status==200 and result["version"]==v+i+1
    checks["reference_agent_run"]=grade(contract,req("/api/export")[1])["reward"]==1
    checks["idempotent_http"]=req("/api/action",x)[1]["replayed"]
    checks["valid_but_extra_rejected"]=req("/api/action",{"operation":"restock","args":{"sku":"color","qty":1},"ref":"extra","expected_version":v+3})[0]==200 and grade(contract,req("/api/export")[1])["reward"]==0
 finally:
    server.shutdown();server.server_close();w.close();thread.join(timeout=2)
 assert all(checks.values()),checks
 return {"passed":sum(checks.values()),"total":len(checks),"checks":checks}
if __name__=="__main__":print(json.dumps(run(),indent=2))

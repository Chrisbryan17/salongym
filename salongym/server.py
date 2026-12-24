"""Local JSON tool API and optional interactive evaluator demo."""
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from threading import RLock
import json,argparse,re
from .engine import World,Rejected,SCHEMA,summary

WEB=Path(__file__).resolve().parents[1]/"web"
MAX_BODY=32_768
def tools():
    types={"id":"string","customer":"string","staff":"string","service":"string","date":"string","start":"integer","deposit":"integer","sku":"string","qty":"integer","amount":"integer","minutes":"integer"}
    return [{"name":op,"parameters":{"type":"object","properties":{k:{"type":types[k]} for k in keys},"required":keys,"additionalProperties":False}} for op,keys in SCHEMA.items()]

class App:
    def __init__(self, world, mode, public=None, contract=None):
        self.world=world;self.mode=mode;self.public=public;self.contract=contract;self.lock=RLock()

def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def write(self,value,status=200):
            data=json.dumps(value,allow_nan=False,ensure_ascii=True).encode()
            self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(data)));self.send_header("X-Content-Type-Options","nosniff");self.end_headers();self.wfile.write(data)
        def page(self,path,mime):
            data=path.read_bytes();self.send_response(200);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(data)));self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.send_header("Content-Security-Policy","default-src 'self';style-src 'self';script-src 'self';connect-src 'self';frame-ancestors 'none';base-uri 'none'");self.end_headers();self.wfile.write(data)
        def get_json(self):
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=MAX_BODY or self.headers.get_content_type()!="application/json":raise Rejected("expected bounded JSON request")
            def no_duplicate(pairs):
                obj={}
                for k,v in pairs:
                    if k in obj:raise Rejected("duplicate key")
                    obj[k]=v
                return obj
            return json.loads(self.rfile.read(n),object_pairs_hook=no_duplicate,parse_constant=lambda _: (_ for _ in ()).throw(Rejected("invalid JSON constant")))
        def do_GET(self):
            with app.lock:
                if self.path=="/health":return self.write({"ok":True,"mode":app.mode,"synthetic":True})
                if self.path=="/api/tools":return self.write({"tools":tools()})
                if self.path=="/api/task":return self.write({"task":app.public})
                if self.path=="/api/state":
                    s=app.world.snapshot();return self.write({"version":s["version"],"head":s["head"],"state":s["state"],"summary":summary(s["state"])})
                if self.path=="/api/export":return self.write(app.world.snapshot())
                if app.mode=="demo":
                    if self.path in ("/","/index.html"):return self.page(WEB/"index.html","text/html; charset=utf-8")
                    if self.path=="/app.js":return self.page(WEB/"app.js","text/javascript; charset=utf-8")
                    if self.path=="/style.css":return self.page(WEB/"style.css","text/css; charset=utf-8")
                    if self.path=="/api/tasks":
                        from .tasks import FAMILIES
                        return self.write({"families":list(FAMILIES),"variants":8})
                    if self.path=="/api/report":
                        p=WEB.parent/"artifacts"/"benchmark.json"
                        if p.exists():
                            r=json.loads(p.read_text());return self.write({k:r[k] for k in ("task_count","reference_passed","baseline_rejected","mutation_rejected","valid_wrong_or_extra_rejected","check_count","passed","model_runs","month_worlds","limitations")})
                        return self.write({"pending":True})
                return self.write({"error":"not found"},404)
        def do_POST(self):
            if self.path not in ("/api/action","/api/reset","/api/grade"):return self.write({"error":"not found"},404)
            if self.path!="/api/action" and app.mode!="demo":return self.write({"error":"not found"},404)
            try:
                body=self.get_json()
                if type(body) is not dict:raise Rejected("expected JSON object")
                with app.lock:
                    if self.path=="/api/action":
                        if set(body)-{"operation","args","ref","expected_version"} or not {"operation","args","ref"}<=set(body):raise Rejected("invalid request schema")
                        if not isinstance(body["operation"],str):raise Rejected("invalid operation")
                        return self.write(app.world.run(body["operation"],body["args"],body["ref"],body.get("expected_version")))
                    if self.path=="/api/reset":
                        if set(body)!={"family","variant"} or not isinstance(body["family"],str) or type(body["variant"]) is not int:raise Rejected("invalid task selector")
                        from .tasks import compile_task
                        public,contract,new=compile_task(body["family"],body["variant"])
                        app.world.close();app.world=new;app.public=public;app.contract=contract
                        return self.write({"task":public,"version":new.snapshot()["version"]})
                    if self.path=="/api/grade":
                        if body:raise Rejected("grade takes no arguments")
                        from .grade import grade
                        return self.write(grade(app.contract,app.world.snapshot()))
            except (Rejected,ValueError,TypeError,KeyError,OverflowError) as e:return self.write({"error":str(e)[:220]},409)
    return Handler
def main():
    p=argparse.ArgumentParser();p.add_argument("--mode",choices=["demo","agent"],default="demo");p.add_argument("--port",type=int,default=8765);p.add_argument("--database");p.add_argument("--task-file");a=p.parse_args()
    if a.mode=="demo":
        from .tasks import compile_task
        public,contract,w=compile_task("compound",0)
        app=App(w,"demo",public,contract)
    else:
        if not a.database or not a.task_file:p.error("agent mode needs existing prepared database and public task file")
        if not Path(a.database).is_file():p.error("database does not exist")
        public=json.loads(Path(a.task_file).read_text());w=World(a.database)
        snap=w.snapshot()
        if public["start_version"]!=snap["version"]:p.error("task database version differs; start fresh from prepared package")
        app=App(w,"agent",public)
    srv=ThreadingHTTPServer(("127.0.0.1",a.port),make_handler(app));print(f"SalonGym {a.mode} on http://127.0.0.1:{a.port}",flush=True)
    try:srv.serve_forever()
    except KeyboardInterrupt:pass
    finally:srv.server_close();app.world.close()
if __name__=="__main__":main()

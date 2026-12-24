"""Local, browser-rendered UI smell audit. Uses installed Chromium + websocket-client."""
import json,time,subprocess,tempfile,os,socket,threading,base64,urllib.request,sys
from pathlib import Path
from http.server import ThreadingHTTPServer
import websocket
from salongym.tasks import compile_task
from salongym.server import App,make_handler
def main(chrome,folder):
    pub,con,w=compile_task("compound",0); app=App(w,"demo",pub,con)
    http=ThreadingHTTPServer(("127.0.0.1",0),make_handler(app));threading.Thread(target=http.serve_forever,daemon=True).start()
    url=f"http://127.0.0.1:{http.server_port}"
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as profile:
        proc=subprocess.Popen([chrome,"--headless","--disable-dev-shm-usage","--no-first-run","--no-default-browser-check","--disable-background-networking","--no-sandbox",f"--user-data-dir={profile}","--remote-debugging-port=0","about:blank"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            active=Path(profile)/"DevToolsActivePort"
            for _ in range(100):
                if active.exists():break
                if proc.poll() is not None:raise RuntimeError("browser exited")
                time.sleep(.1)
            port=int(active.read_text().splitlines()[0]); pages=json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
            ws=websocket.create_connection(pages[0]["webSocketDebuggerUrl"],timeout=10,suppress_origin=True)
            seq=0
            def call(method,params={}):
                nonlocal seq;seq+=1;n=seq;ws.send(json.dumps({"id":n,"method":method,"params":params}))
                while True:
                    v=json.loads(ws.recv())
                    if v.get("id")==n:
                        if "error" in v:raise RuntimeError(v["error"])
                        return v.get("result",{})
            def ev(expr):
                v=call("Runtime.evaluate",{"expression":expr,"returnByValue":True,"awaitPromise":True})
                if "exceptionDetails" in v:raise RuntimeError(v["exceptionDetails"])
                return v.get("result",{}).get("value")
            def wait(expr):
                for _ in range(100):
                    if ev(expr):return
                    time.sleep(.08)
                raise AssertionError("timeout: "+expr)
            def set_value(id,value):
                ev(f"(()=>{{const x=document.getElementById({json.dumps(id)});x.value={json.dumps(str(value))};x.dispatchEvent(new Event('change',{{bubbles:true}}));return x.value}})()")
            def click(id):ev(f"document.getElementById({json.dumps(id)}).click()")
            def shot(name):
                d=call("Page.captureScreenshot",{"format":"png","captureBeyondViewport":True,"fromSurface":True});(folder/name).write_bytes(base64.b64decode(d["data"]))
            call("Page.enable");call("Emulation.setDeviceMetricsOverride",{"width":1440,"height":1000,"deviceScaleFactor":1,"mobile":False});call("Page.navigate",{"url":url})
            wait("document.getElementById('taskid')?.textContent==='compound-00' && document.getElementById('reference')?.textContent==='80/80'")
            checks={}
            checks["desktop_no_horizontal_overflow"]=bool(ev("document.documentElement.scrollWidth<=innerWidth"))
            checks["real_report"]=ev("document.getElementById('mutations').textContent")== "800"
            click("evaluate");wait("document.getElementById('grade').textContent.includes('reward 0')")
            checks["baseline_visible_failure"]=True
            set_value("operation","restock");set_value("field-sku","shampoo");set_value("field-qty",-1)
            version=ev("document.getElementById('version').textContent");click("run");wait("document.getElementById('message').textContent.includes('invalid stock movement')")
            checks["recoverable_error_preserves_version"]=ev("document.getElementById('version').textContent")==version
            set_value("field-qty",2);click("run");wait("document.getElementById('message').textContent.includes('committed')")
            set_value("operation","reschedule");set_value("field-id","pending");set_value("field-staff","s3");set_value("field-date",ev("document.getElementById('day').textContent"));set_value("field-start",720)
            ev("document.getElementById('message').textContent=''");click("run");wait("document.getElementById('message').textContent.includes('committed')")
            set_value("operation","complete");ev("document.getElementById('message').textContent=''");click("run");wait("document.getElementById('message').textContent.includes('committed')")
            click("evaluate");wait("document.getElementById('grade').textContent.includes('reward 1')")
            checks["compound_pass_visible"]=True
            checks["empty_open_appointments"]=ev("document.getElementById('appointments').textContent.includes('No open appointments')")
            shot("dashboard-desktop.png")
            call("Emulation.setDeviceMetricsOverride",{"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
            set_value("family","cancel");set_value("variant",1);click("reset");wait("document.getElementById('taskid').textContent==='cancel-01'")
            checks["mobile_no_horizontal_overflow"]=bool(ev("document.documentElement.scrollWidth<=innerWidth"))
            ev("document.getElementById('operation').focus()");call("Input.dispatchKeyEvent",{"type":"keyDown","key":"Tab","code":"Tab","windowsVirtualKeyCode":9});call("Input.dispatchKeyEvent",{"type":"keyUp","key":"Tab","code":"Tab","windowsVirtualKeyCode":9})
            checks["keyboard_focus_moves"]=bool(ev("document.activeElement.id.startsWith('field-')"))
            set_value("operation","cancel");set_value("field-id","pending");click("run");wait("document.getElementById('message').textContent.includes('committed')")
            click("evaluate");wait("document.getElementById('grade').textContent.includes('reward 1')")
            checks["mobile_cancel_pass"]=True;shot("dashboard-mobile.png")
            ws.close();assert all(checks.values()),checks
            report={"passed":sum(checks.values()),"total":len(checks),"checks":checks,"browser":"Chromium","viewports":[[1440,1000],[390,844]]}
            (folder/"ui-audit.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report))
        finally:
            proc.terminate()
            try:proc.wait(timeout=5)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
            http.shutdown();http.server_close();app.world.close()
if __name__=="__main__":main(sys.argv[1],sys.argv[2])

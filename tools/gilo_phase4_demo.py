"""Local synthetic product demonstration against the built Web UI.

Requires the existing repository venv, a production Web build, and Edge.
No live API, user data, or plan mutation is used.
"""
from argparse import ArgumentParser
from base64 import b64decode
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
from time import sleep, monotonic
from urllib.parse import urlsplit
from urllib.request import urlopen

from websockets.sync.client import connect

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tests.test_gilo_coaching_intelligence_phase4 import versioned_plan,request
from server.services.ai_plan_service import validate_generated_plan


def demo_data():
    data=validate_generated_plan(versioned_plan(),request())
    rows=[]
    for week in data["weeks"]:
        for row in week["workouts"]:
            rows.append({"id":len(rows)+1,"workout_date":row["date"],"block_name":"合成训练周",
                         "planned_content":row["planned_content"],"focus_note":"合成任务，仅用于展示",
                         "planned_distance_km":row["planned_distance_km"],"main_type_raw":row["main_type"],
                         "main_type_normalized":"tempo" if row["main_type"]=="T2" else "long_run",
                         "target_pace_text":row["target_pace_text"],"sort_order":len(rows)+1})
    validation=data["prescription_validation"]
    validation["weeks"][0]["block_name"]="合成训练周"
    return {"id":42,"job_id":42,"title":"合成半马训练草稿","goal":"验证训练处方",
        "target_result":"01:50:00","start_date":data["start_date"],"end_date":data["end_date"],
        "summary":"合成数据演示：结构化主课、恢复与放松。","risk_notes":["虚构示例，仅展示确定性校验。"],
        "status":"draft","created_at":"2026-12-19T10:00:00","updated_at":"2026-12-19T10:00:00",
        "workouts":rows,"prescription_validation":validation}


class MockHandler(SimpleHTTPRequestHandler):
    data=demo_data()

    def log_message(self,*_):
        pass

    def do_POST(self):
        self.send_error(409,"Synthetic read-only demo")

    def do_GET(self):
        path=urlsplit(self.path).path
        if path.startswith("/api/"):
            responses={"/api/auth/me":{"id":101,"username":"synthetic","role":"user"},
                "/api/system/settings":{"auth_entry_mode":"page"},
                "/api/ai-plan/quota":{"model_name":"synthetic","daily_limit":5,"used_count":1,"remaining_count":4,"cooldown_seconds":0,"can_generate":True},
                "/api/ai-plan/drafts":[self.data],"/api/ai-plan/drafts/42":self.data,
                "/api/ai-plan/context":{"schema_version":"2.0","as_of_date":"2026-12-19","timezone":"Asia/Shanghai",
                    "runner_facts":{},"suggestions":{},"hard_constraints":{},"soft_preferences":{},"user_reported":{},"feasibility":[]}}
            content=json.dumps(responses.get(path,{}),ensure_ascii=False).encode("utf-8")
            self.send_response(200);self.send_header("Content-Type","application/json; charset=utf-8")
            self.send_header("Content-Length",str(len(content)));self.end_headers();self.wfile.write(content)
            return
        if path=="/ai-plan" or path=="/":
            self.path="/index.html"
        super().do_GET()


def main():
    cli=ArgumentParser()
    cli.add_argument("--output",type=Path,required=True)
    args=cli.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    build=ROOT/"web-dist"
    assert (build/"index.html").exists()
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(MockHandler,directory=str(build)))
    thread=Thread(target=server.serve_forever,daemon=True);thread.start()
    edge=Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
    with tempfile.TemporaryDirectory(prefix="gilo-phase4-demo-") as profile:
        proc=subprocess.Popen([str(edge),"--headless=new","--no-first-run","--disable-gpu","--disable-background-networking",
            "--no-default-browser-check","--remote-debugging-address=127.0.0.1","--remote-debugging-port=0",
            "--user-data-dir="+profile,"about:blank"],creationflags=subprocess.CREATE_NO_WINDOW,
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            portfile=Path(profile)/"DevToolsActivePort"
            end=monotonic()+20
            while not portfile.exists() and monotonic()<end:
                sleep(.2)
            port=portfile.read_text().splitlines()[0]
            with urlopen(f"http://127.0.0.1:{port}/json/list") as response:
                page=next(item for item in json.load(response) if item["type"]=="page")
            with connect(page["webSocketDebuggerUrl"],open_timeout=5) as ws:
                sequence=0
                def call(method,params=None):
                    nonlocal sequence
                    sequence+=1;ident=sequence
                    ws.send(json.dumps({"id":ident,"method":method,"params":params or {}}))
                    while True:
                        value=json.loads(ws.recv(timeout=10))
                        if value.get("id")==ident:
                            if "error" in value:
                                raise RuntimeError(value["error"]["message"])
                            return value.get("result",{})
                def evaluate(expression):
                    result=call("Runtime.evaluate",{"expression":expression,"returnByValue":True})
                    if "exceptionDetails" in result:
                        return None
                    return result.get("result",{}).get("value")
                def wait_for(expression):
                    limit=monotonic()+20
                    while monotonic()<limit:
                        if evaluate(expression):
                            return
                        sleep(.25)
                    raise RuntimeError("Synthetic product view did not become ready.")
                call("Page.enable")
                call("Page.addScriptToEvaluateOnNewDocument",{"source":"localStorage.setItem('gaitlogic_access_token','x.'+btoa(JSON.stringify({sub:'101'}))+'.x')"})
                for label,width,height in (("desktop",1440,1000),("mobile-web",390,844)):
                    call("Emulation.setDeviceMetricsOverride",{"width":width,"height":height,"deviceScaleFactor":1,"mobile":False})
                    call("Page.navigate",{"url":f"http://127.0.0.1:{server.server_port}/ai-plan"})
                    wait_for("Array.from(document.querySelectorAll('button')).some(x=>x.innerText.trim()==='查看')")
                    evaluate("Array.from(document.querySelectorAll('button')).find(x=>x.innerText.trim()==='查看').click()")
                    wait_for("document.body.innerText.includes('已校验结构化分段和数值') && document.body.innerText.includes('20.8 km') && document.body.innerText.includes('5 km')")
                    evaluate("Array.from(document.querySelectorAll('details')).find(x=>x.innerText.includes('训练处方校验')).scrollIntoView({block:'center'})")
                    sleep(.4)
                    image=call("Page.captureScreenshot",{"format":"png","captureBeyondViewport":False})
                    (args.output/(label+".png")).write_bytes(b64decode(image["data"]))
                    print(label,"verified synthetic prescription preview")
                try:
                    call("Browser.close")
                except Exception:
                    pass
        finally:
            if proc.poll() is None:
                try: proc.wait(timeout=10)
                except subprocess.TimeoutExpired: proc.terminate();proc.wait(timeout=10)
            server.shutdown();server.server_close()
if __name__=="__main__":
    main()

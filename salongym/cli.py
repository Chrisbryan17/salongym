"""Prepare independent public/agent and private/evaluator packages."""
import argparse,json,os
from pathlib import Path
from .engine import World,canonical,digest
def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="cmd",required=True)
    q=sub.add_parser("prepare");q.add_argument("family");q.add_argument("variant",type=int);q.add_argument("--agent-dir",required=True);q.add_argument("--evaluator-dir",required=True)
    q=sub.add_parser("grade");q.add_argument("--contract",required=True);q.add_argument("--submission",required=True)
    x=p.parse_args()
    if x.cmd=="prepare":
        from .tasks import compile_task
        pub,contract,w=compile_task(x.family,x.variant)
        a,e=Path(x.agent_dir).resolve(),Path(x.evaluator_dir).resolve()
        if a==e or a in e.parents or e in a.parents:raise SystemExit("use separate non-nested directories")
        a.mkdir(mode=0o700,parents=True,exist_ok=False); e.mkdir(mode=0o700,parents=True,exist_ok=False);os.chmod(a,0o700);os.chmod(e,0o700)
        out=World(a/"world.sqlite",w.state()["seed"]);w.db.backup(out.db);out.close();w.close()
        (a/"task.json").write_text(canonical(pub)+"\n");(e/"contract.json").write_text(canonical(contract)+"\n");os.chmod(e/"contract.json",0o600)
        print(json.dumps({"task":pub,"agent_files":["world.sqlite","task.json"],"evaluator_files":["contract.json"]},indent=2))
    else:
        from .grade import grade
        r=grade(json.loads(Path(x.contract).read_text()),json.loads(Path(x.submission).read_text()));print(json.dumps(r,indent=2));raise SystemExit(0 if r["reward"] else 1)
if __name__=="__main__":main()

"""Verify exact source/evidence bytes in this release package."""
from pathlib import Path
import hashlib
root=Path(__file__).resolve().parent
def files():
    return {str(p.relative_to(root)).replace("\\","/"):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts and ".git" not in p.parts and not p.name.endswith(".pyc") and p.name!="SHA256SUMS"}
def main():
    expected={}
    for line in (root/"SHA256SUMS").read_text().splitlines():
        h,name=line.split("  ",1)
        if name in expected:raise SystemExit("duplicate manifest path")
        expected[name]=h
    got=files()
    if got!=expected:raise SystemExit("manifest mismatch: "+str(sorted(set(got)^set(expected)|{x for x in set(got)&set(expected) if got[x]!=expected[x]})))
    print(f"Verified {len(expected)} source and evidence files.")
if __name__=="__main__":main()

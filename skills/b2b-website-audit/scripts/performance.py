"""Optional same-settings Lighthouse 13.8.0 mobile tests; skip if unavailable."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from audit_engine import read, write
from capture import crawling_policy, allowed_host, default_hosts


def cli_prefix(value):
    if value and value.lower().endswith(".js"):
        return ["node",str(Path(value).resolve())]
    path=value or shutil.which("lighthouse")
    if not path:
        raise SystemExit("Lighthouse CLI is unavailable. Keep performance metrics unknown; no automatic install.")
    return [path]


def sanitized(data,requested):
    """Remove other request query values, cookies and auth-like fields."""
    def clean(obj):
        if isinstance(obj,dict):
            return {k:clean(v) for k,v in obj.items() if not re.fullmatch(r"(?i)(authorization|cookie|set-cookie|api[_-]?key|password|token|secret)",k)}
        if isinstance(obj,list):
            return [clean(x) for x in obj]
        if isinstance(obj,str) and obj!=requested:
            return re.sub(r"""(https?://[^\s?"'<>]+)\?[^\s"'<>]*""",lambda match: match.group(1)+"?[redacted]",obj)
        return obj
    return clean(data)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scope");p.add_argument("evidence");p.add_argument("--cli");p.add_argument("--chrome")
    args=p.parse_args()
    scope=read(args.scope);evidence=Path(args.evidence);prefix=cli_prefix(args.cli)
    version=subprocess.run(prefix+["--version"],capture_output=True,text=True,check=True,timeout=20).stdout.strip()
    if version!="13.8.0":
        raise SystemExit("Expected Lighthouse 13.8.0; got "+version)
    record=evidence/"render/BR.json"
    robots=evidence/"raw/BR.txt"
    if not record.is_file() or not robots.is_file():
        raise SystemExit("No current robots evidence; performance not measured.")
    br=read(record);body=robots.read_bytes()
    output=evidence/"performance";output.mkdir(parents=True,exist_ok=True)
    env=os.environ.copy()
    if args.chrome:env["CHROME_PATH"]=str(Path(args.chrome).resolve())
    pages=scope["performance"]["pages"]
    if len(pages)>2:raise ValueError("Maximum two performance pages")
    for i in range(1,4):
        for code in pages:
            url=scope["pages"][code]
            allowed_host(url,default_hosts(scope["target"]))
            ok,why=crawling_policy(br,body,url)
            if not ok:
                print(code,why,"not measured");continue
            file=output/f"run-{code}-{i}.json"
            if file.exists():raise FileExistsError(file)
            scratch=output/f"run-{code}-{i}.private-tmp"
            if scratch.exists():raise FileExistsError(scratch)
            # Match the baseline CLI parameters; browser major is recorded by each JSON.
            cmd=prefix+[url,"--quiet","--no-enable-error-reporting","--only-categories=performance",
                        "--form-factor=mobile","--throttling-method=simulate",
                        "--chrome-flags=--headless --disable-extensions","--output=json","--output-path="+str(scratch.resolve())]
            proc=subprocess.run(cmd,capture_output=True,text=True,env=env,timeout=180)
            if proc.returncode or not scratch.is_file():
                print(code,"failed",proc.returncode);continue
            data=read(scratch)
            write(file,sanitized(data,url))
            # scratch is retained privately and never attached to HTML; it is not used by scorer.
            print(code,i,"saved sanitized report")
            time.sleep(10)


if __name__=="__main__":
    main()

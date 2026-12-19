"""Measure mobile performance with local Lighthouse, then PSI for incomplete pages."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from datetime import datetime
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen
import audit_engine as engine
from audit_engine import read, write
from capture import crawling_policy, allowed_host, default_hosts, now, origin


METRICS = ("largest-contentful-paint", "cumulative-layout-shift", "total-blocking-time")
PSI = "https://pagespeedonline.googleapis.com/pagespeedonline/v5/runPagespeed"


def cli_prefix(value):
    value = value or os.environ.get("LIGHTHOUSE_CLI")
    if value and value.lower().endswith(".js"):
        return ["node",str(Path(value).resolve())]
    path=value or shutil.which("lighthouse")
    return [path] if path else None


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


def fetch_psi(url):
    query = urlencode({"url":url, "strategy":"mobile", "category":"performance"})
    with urlopen(PSI+"?"+query, timeout=75) as response:
        return json.loads(response.read(16*1024*1024))


def values(data):
    metrics = [data.get("audits",{}).get(m,{}).get("numericValue") for m in METRICS]
    if any(type(n) not in (float,int) or not math.isfinite(n) or n < 0 for n in metrics):
        raise ValueError("missing metric")
    return metrics


def psi_summary(payload, url):
    data = payload.get("lighthouseResult") or {}
    cfg = data.get("configSettings") or {}
    if (data.get("runtimeError") or data.get("requestedUrl") != url
            or data.get("finalUrl",data.get("finalDisplayedUrl")) != url
            or data.get("finalDisplayedUrl",url) != url
            or cfg.get("formFactor",cfg.get("emulatedFormFactor")) != "mobile"
            or not data.get("lighthouseVersion")):
        raise ValueError("unexpected PSI response")
    datetime.fromisoformat(data["fetchTime"].replace("Z","+00:00"))
    lcp, cls, tbt = values(data)
    return dict(version=data["lighthouseVersion"], time=data["fetchTime"], lcp_ms=lcp, cls=cls, tbt_ms=tbt)


def local_run(prefix, url, scratch, env):
    if scratch.exists():
        raise FileExistsError(scratch)
    cmd=prefix+[url,"--quiet","--no-enable-error-reporting","--only-categories=performance",
                "--form-factor=mobile","--throttling-method=simulate",
                "--chrome-flags=--headless --disable-extensions","--output=json","--output-path="+str(scratch.resolve())]
    proc=subprocess.run(cmd,capture_output=True,env=env,timeout=180)
    if not scratch.is_file():
        raise OSError("Lighthouse failed")
    data=read(scratch)
    requests = data.get("audits",{}).get("network-requests",{}).get("details",{}).get("items",[])
    if any(r.get("url")==url and r.get("statusCode") in (401,403,429) for r in requests):
        raise PermissionError("site refused")
    if proc.returncode or not engine.valid_lab(data,url,"13.8.0") or not data.get("fetchTime"):
        raise ValueError("invalid lab response")
    datetime.fromisoformat(data["fetchTime"].replace("Z","+00:00"))
    values(data)
    return sanitized(data,url)


def preflight(scope,evidence,code):
    url=scope["pages"][code]
    parsed=urlsplit(url)
    if (parsed.query or parsed.fragment or origin(url)!=origin(scope["target"])
            or parsed.username is not None or "\\" in url or any(c.isspace() for c in url)):
        return "仅检测已确认主站的公开干净网址"
    record=evidence/"render/BR.json"
    robots=evidence/"raw/BR.txt"
    if not record.is_file() or not robots.is_file():
        return "缺少本轮 robots 证据"
    br=read(record)
    expected=origin(url)+"/robots.txt"
    if br.get("url")!=expected or br.get("final",expected)!=expected:
        return "robots 来源与受测网站不符"
    if not crawling_policy(br,robots.read_bytes(),url)[0]:
        return "robots 不可读或未许可"
    for path in (evidence/"render").glob("*.json"):
        row=read(path)
        if row.get("status") in (401,403,429) and origin(row.get("url",url))==origin(url):
            return "网站拒绝访问或已限流"
    try:
        allowed_host(url,default_hosts(scope["target"]))
    except (ValueError,OSError):
        return "无法确认公网解析"
    return ""


def run(scope,evidence,cli=None,chrome=None,local_only=False):
    output=evidence/"performance"
    output.mkdir(parents=True,exist_ok=True)
    log=evidence/"performance-attempts.json"
    if log.exists() or any(output.glob("*.json")) or any(output.glob("*.private-tmp")):
        raise FileExistsError("Preserve existing evidence. Use a new run directory.")
    pages=scope["performance"]["pages"]
    if not 1<=len(pages)<=2 or len(set(pages))!=len(pages):
        raise ValueError("Expected one or two distinct performance pages")
    env=os.environ.copy()
    if chrome:env["CHROME_PATH"]=str(Path(chrome).resolve())
    prefix=cli_prefix(cli)
    unavailable="未找到本地 Lighthouse"
    if prefix:
        try:
            version=subprocess.run(prefix+["--version"],capture_output=True,text=True,check=True,timeout=20).stdout.strip()
            unavailable="" if version=="13.8.0" else "本地 Lighthouse 版本与 13.8.0 不符"
        except (OSError,subprocess.SubprocessError):
            unavailable="本地 Lighthouse 无法启动"
    entries={}
    for code in pages:
        blocked=preflight(scope,evidence,code)
        entries[code]=dict(url=scope["pages"][code],started=now(),runs=0,
                           local=blocked or unavailable,psi="访问限制，未向外部发送" if blocked else "")
    write(log,entries)
    paused=False
    for i in range(1,4):
        for code,item in entries.items():
            if item["local"]:continue
            if paused:time.sleep(10)
            paused=True
            try:
                data=local_run(prefix,item["url"],output/f"run-{code}-{i}.private-tmp",env)
            except PermissionError:
                for other in entries.values():
                    other.update(local="网站拒绝访问或权限不足",psi="已停止请求")
            except (subprocess.TimeoutExpired,TimeoutError):
                item["local"]="本地测量超时"
            except (OSError,ValueError,TypeError,AttributeError,KeyError,subprocess.SubprocessError):
                item["local"]="本地执行失败或结果与固定配置不符"
            else:
                write(output/f"run-{code}-{i}.json",data)
                item["runs"]+=1
                if i==3:item.update(local="已完成三轮移动测试",psi="无需补测")
            write(log,entries)
    stop=""
    for code,item in entries.items():
        if item["psi"]:continue
        if local_only or stop:
            item["psi"]=stop or "仅允许本地检测"
        else:
            if paused:time.sleep(10)
            paused=True
            try:
                item["reference"]=psi_summary(fetch_psi(item["url"]),item["url"])
                item["psi"]="已取得移动端参考值"
            except HTTPError as ex:
                item["psi"]=f"服务返回 HTTP {ex.code}"
                if ex.code in (401,403,429):stop=f"服务拒绝或限流 HTTP {ex.code}，停止后续调用"
            except (OSError,TimeoutError):
                item["psi"]="服务连接失败或超时"
            except (ValueError,TypeError,AttributeError,KeyError):
                item["psi"]="响应缺少有效指标或网址、设备不一致"
        write(log,entries)
    for code,item in entries.items():
        item["finished"]=now()
        print(code,item["runs"],item["local"],item["psi"])
    write(log,entries)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scope");p.add_argument("evidence");p.add_argument("--cli");p.add_argument("--chrome")
    p.add_argument("--local-only",action="store_true",help="Do not send public page URLs to Google")
    args=p.parse_args()
    engine.configure(args.scope)
    run(engine.SCOPE,Path(args.evidence),args.cli,args.chrome,args.local_only)


if __name__=="__main__":
    main()

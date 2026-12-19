"""Optional read-only public web collector; no API keys or model dependency."""
import argparse
from datetime import datetime, timezone
import ipaddress
import json
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit, urldefrag
from urllib.request import Request, HTTPRedirectHandler, build_opener
from xml.etree import ElementTree

from audit_engine import read, write, VENDOR, sitemap_entries
from bs4 import BeautifulSoup
from geo_optimizer.utils.robots_parser import classify_bot, parse_robots_txt

AGENT = "B2BWebsiteAudit/0.4 (read-only website assessment)"
MAX_BODY = 8 * 1024 * 1024
MAX_PAGES = 24


def now():
    return datetime.now(timezone.utc).isoformat()


def host(url):
    p = urlsplit(url)
    if p.scheme not in ("https","http") or not p.hostname or p.username or p.password or p.port not in (None,80,443):
        raise ValueError("Only public HTTP(S) web pages, no embedded credentials or custom ports")
    return p.hostname.lower().rstrip(".")


def check_public_hostname(name):
    values = socket.getaddrinfo(name, None, type=socket.SOCK_STREAM)
    if not values or any(not ipaddress.ip_address(v[4][0].split("%")[0]).is_global for v in values):
        raise ValueError("Private, reserved or mixed network location refused: " + name)


def allowed_host(url, allowed):
    name = host(url)
    if name not in allowed:
        raise ValueError("Unapproved redirect or asset origin: "+name)
    check_public_hostname(name)


def origin(url):
    u = urlsplit(url)
    return f"{u.scheme}://{u.netloc}"


def default_hosts(url):
    h = host(url)
    return {h, h[4:] if h.startswith("www.") else "www."+h}


class RedirectGuard(HTTPRedirectHandler):
    def __init__(self, allowed):
        self.allowed = allowed

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        allowed_host(newurl, self.allowed)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def http_get(url, allowed):
    allowed_host(url, allowed)
    op = build_opener(RedirectGuard(allowed))
    req = Request(url, headers={"User-Agent": AGENT, "Accept":"text/html,application/xml,text/plain,*/*;q=0.5"})
    try:
        r = op.open(req, timeout=20)
    except HTTPError as error:
        r = error
    with r:
        payload = r.read(MAX_BODY+1)
        if len(payload)>MAX_BODY:
            raise ValueError("response exceeds 8 MiB")
        headers = {k.lower():v for k,v in r.headers.items() if k.lower() in ("date","content-type","x-robots-tag","link","last-modified")}
        return {"status":r.code,"final":r.geturl(),"headers":headers}, payload


class BrowserCollector:
    def __enter__(self):
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start()
        try:
            self.browser = self.pw.chromium.launch(channel="chrome",headless=True)
        except Exception:
            self.browser = self.pw.chromium.launch(headless=True)
        return self

    def __exit__(self, *_):
        self.browser.close()
        self.pw.stop()

    def get(self, url, allowed, assets):
        allowed_host(url, allowed)
        allowed_assets = allowed | assets
        # Validate explicitly approved hosts, then keep the browser in the allowlist.
        for name in allowed_assets:
            check_public_hostname(name)
        context = self.browser.new_context(viewport={"width":1366,"height":850},accept_downloads=False,service_workers="block")
        def guard(route):
            p = urlsplit(route.request.url)
            if (p.scheme in ("https","http") and (p.hostname or "").lower().rstrip(".") in allowed_assets
                and route.request.method in ("GET","HEAD") and route.request.resource_type not in ("media","websocket")):
                route.continue_()
            elif p.scheme in ("data","blob") and route.request.method == "GET":
                route.continue_()
            else:
                route.abort()
        context.route("**/*",guard)
        page=context.new_page()
        try:
            response=page.goto(url,wait_until="commit",timeout=25000)
            if response is None:
                raise ValueError("no main response")
            if host(response.url) not in allowed:
                raise ValueError("main document redirected outside approved hosts")
            data={"status":response.status,"final":response.url,"browser":self.browser.version,
                  "headers":{k:v for k,v in response.headers.items() if k in ("date","content-type","x-robots-tag","link","last-modified")}}
            body=response.body()
            if len(body)>MAX_BODY:
                raise ValueError("response exceeds 8 MiB")
            if response.status==200 and "text/html" in data["headers"].get("content-type",""):
                try:
                    page.wait_for_load_state("domcontentloaded",timeout=18000)
                    page.wait_for_timeout(1800)
                    data["text"]=page.locator("body").inner_text(timeout=5000)
                    data["forms"]=page.locator("form").evaluate_all(
                        'els=>els.map(e=>[e.method,Array.from(e.elements).filter(x=>x.type!=="hidden").map(x=>[x.name,x.type,x.placeholder,x.required,x.offsetWidth])])')
                except Exception as ex:
                    data["render_error"]=str(ex)[:250]
            return data,body
        finally:
            context.close()


def save_request(url, code, dest, getter, allowed, assets, mode, extension=None):
    dest=Path(dest)
    (dest/"raw").mkdir(parents=True,exist_ok=True)
    (dest/"render").mkdir(parents=True,exist_ok=True)
    safe_code=code.replace("|","-")
    if not re.fullmatch(r"[A-Za-z0-9_-]+",safe_code):
        raise ValueError("unsafe sample ID")
    file=dest/"render"/f"{safe_code}.json"
    if file.exists():
        raise FileExistsError(file)
    data={"id":code,"url":url,"start":now(),"method":mode}
    raw=None
    try:
        got,raw=getter(url,allowed,assets)
        data.update(got)
        if not extension:
            extension=".txt" if urlsplit(url).path.endswith(".txt") else ".xml" if urlsplit(url).path.endswith(".xml") else ".html"
        path=dest/"raw"/(safe_code+extension)
        path.write_bytes(raw)
        data.update(file=path.relative_to(dest).as_posix(),bytes=len(raw))
    except (OSError, ValueError, URLError, RuntimeError) as ex:
        data["error"]=str(ex)[:400]
    except Exception as ex:
        data["error"]=str(ex)[:400]
    data["end"]=now()
    write(file,data)
    time.sleep(2)
    return data,raw


def crawling_policy(record, content, url):
    status=record.get("status")
    if status in (404,410):
        return True, "robots file not found"
    if status!=200 or not content or re.match(rb"\s*<",content):
        return False, "robots not readable; don't automatically crawl"
    try:
        rules=parse_robots_txt(content.decode("utf-8-sig"))
    except UnicodeDecodeError:
        return False, "robots text not decoded"
    path=urlsplit(url).path or "/"
    status=classify_bot("B2BWebsiteAudit","",rules,page_path=path,wildcards=True).status
    return status in ("allowed","missing"), "robots: "+status


def skipped(dest,code,url,why,mode):
    file=dest/"render"/(code+".json")
    if file.exists():
        raise FileExistsError(file)
    write(file,{"id":code,"url":url,"start":now(),"method":mode,"error":why})


def crawl(scope, evidence, getter, mode):
    evidence=Path(evidence)
    (evidence/"render").mkdir(parents=True,exist_ok=True)
    pages={**scope["pages"],**scope.get("reference",{})}
    if len(pages)+2>MAX_PAGES:
        raise ValueError("lightweight page budget exceeded")
    allowed=set().union(*(default_hosts(u) for u in [scope["target"],*pages.values()]))
    assets=set(scope.get("allowed_asset_hosts",[]))
    grouped={}
    for code,url in pages.items():
        grouped.setdefault(origin(url),[]).append((code,url))
    main_origin=origin(scope["target"])
    policies={}
    stopped=set()
    br,body=save_request(scope["robots"],"BR",evidence,getter,allowed,assets,mode,".txt")
    policies[main_origin]=(br,body)
    for key in grouped:
        if key==main_origin:
            continue
        alt_br,alt_body=save_request(key+"/robots.txt","robots-"+str(len(policies)),evidence,getter,allowed,assets,mode,".txt")
        policies[key]=(alt_br,alt_body)
    sitemap=scope.get("sitemap")
    if sitemap:
        permitted,why=crawling_policy(br,body,sitemap)
        if permitted:
            record, payload = save_request(sitemap,"BS",evidence,getter,allowed,assets,mode,".xml")
            if record.get("status") in (401,403,429):
                stopped.add(main_origin)
            if record.get("status") == 200 and payload:
                kind, children = sitemap_entries(payload)
                if kind == "sitemapindex" and len(pages) + 2 + len(children) <= MAX_PAGES:
                    for i, url in enumerate(children, 1):
                        if origin(url) != main_origin or not crawling_policy(br,body,url)[0]:
                            break
                        child, _ = save_request(url, f"BS-{i}", evidence, getter, allowed, assets, mode, ".xml")
                        if child.get("status") in (401,403,429):
                            stopped.add(main_origin)
                            break
                        if child.get("status") != 200:
                            break
        else:
            skipped(evidence,"BS",sitemap,why,mode)
    for code,url in pages.items():
        key=origin(url)
        policy=policies[key]
        permitted,why=crawling_policy(*policy,url)
        if not permitted or key in stopped:
            skipped(evidence,code,url,why if not permitted else "site rate-limit/access denial; further capture stopped",mode)
            continue
        rec,_=save_request(url,code,evidence,getter,allowed,assets,mode)
        if rec.get("status") in (401,403,429):
            stopped.add(key)
    print("Capture complete:",evidence,mode)


def discover(site, out, getter, mode):
    root=origin(site)
    hosts=default_hosts(site)
    data,body=save_request(root+"/robots.txt","BR",out,getter,hosts,set(),mode,".txt")
    ok,why=crawling_policy(data,body,root+"/")
    candidates=[]
    homepage=None
    if ok:
        homepage,raw=save_request(root+"/","BH",out,getter,hosts,set(),mode)
        if homepage.get("status")==200 and raw:
            seen=set()
            soup=BeautifulSoup(raw,"html.parser")
            for a in soup.select("a[href]"):
                url=urldefrag(urljoin(homepage["final"],a["href"]))[0]
                if urlsplit(url).scheme in ("http","https") and urlsplit(url).hostname in hosts and url not in seen:
                    if urlsplit(url).username or urlsplit(url).password: continue
                    seen.add(url)
                    candidates.append({"url":url,"label":a.get_text(" ",strip=True)[:200]})
                if len(candidates)>=250: break
    result={"root":root,"robots":data,"homepage":homepage,"candidates":candidates,
            "note":"Only homepage links; model chooses and freezes representative URLs before further capture. "+why}
    write(Path(out)/"discovery.json",result)
    print("Discovery candidates:",len(candidates),Path(out)/"discovery.json")


def cli():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode",choices=["http","browser","auto"],default="auto")
    sub=p.add_subparsers(dest="command",required=True)
    d=sub.add_parser("discover");d.add_argument("site");d.add_argument("output")
    c=sub.add_parser("capture");c.add_argument("scope");c.add_argument("evidence")
    c.add_argument("--cli");c.add_argument("--chrome")
    c.add_argument("--local-only",action="store_true",help="Never send page URLs to PageSpeed Insights")
    args=p.parse_args()
    if args.command=="capture":
        import audit_engine
        audit_engine.configure(args.scope)
    def collect(getter,mode):
        if args.command=="discover":
            discover(args.site,Path(args.output),getter,mode)
            return
        import performance
        evidence=Path(args.evidence)
        crawl(audit_engine.SCOPE,evidence,getter,mode)
        performance.run(audit_engine.SCOPE,evidence,args.cli,args.chrome,args.local_only)
    if args.mode!="http":
        try:
            collector=BrowserCollector()
            collector.__enter__()
        except Exception as ex:
            if args.mode=="browser":
                raise SystemExit("Browser execution unavailable: "+str(ex)[:250])
            print("Browser unavailable; HTTP only. Render-dependent results remain unknown.")
            collector=None
        if collector:
            try:
                collect(collector.get,"browser")
            finally:
                collector.__exit__()
            return
    def getter(url,allowed,_assets):
        return http_get(url,allowed)
    collect(getter,"http")


if __name__=="__main__":
    cli()

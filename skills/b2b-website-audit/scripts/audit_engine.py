"""Versioned, evidence-backed scoring and comparable-sample deltas. No network."""
import argparse
from collections import Counter, defaultdict
from datetime import date
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
RUBRIC_PATH = ROOT / "references/rubric-v0.4.json"
VENDOR = HERE / "vendor"
sys.dont_write_bytecode = True
sys.path.insert(0, str(VENDOR))


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


RUBRIC = read(RUBRIC_PATH)
RULES = {r["id"]: r for r in RUBRIC["rules"]}
SCOPE_PATH = None
SCOPE, SIGNATURE, GROUPS = {}, {}, {}
PAGE_IDS, PRODUCT_IDS, PERF_PAGES = [], [], []
STATES = {"pass", "fail", "unknown", "na"}
for dimension in RUBRIC["dimensions"]:
    assert sum(r["weight"] for r in RULES.values() if r["dimension"] == dimension["name"]) == dimension["weight"]
assert sum(d["weight"] for d in RUBRIC["dimensions"]) == 100


def configure(scope_path):
    """Freeze the particular customer's sample; the rubric stays independent."""
    global SCOPE_PATH, SCOPE, SIGNATURE, GROUPS, PAGE_IDS, PRODUCT_IDS, PERF_PAGES
    SCOPE_PATH = Path(scope_path).resolve()
    SCOPE = read(SCOPE_PATH)
    PAGE_IDS = list(SCOPE["pages"])
    PRODUCT_IDS = list(SCOPE["product_fields"])
    PERF_PAGES = SCOPE["performance"]["pages"]
    if not PERF_PAGES or len(set(PERF_PAGES))!=len(PERF_PAGES):
        raise ValueError("Choose at least one performance page without duplicates")
    if "BH" not in PAGE_IDS or not PRODUCT_IDS or not set(PERF_PAGES) <= set(PAGE_IDS):
        raise ValueError("scope needs BH, applicable product sample/slots and valid performance pages")
    if len(PAGE_IDS) > 20 or len(PRODUCT_IDS) > 8 or len(PERF_PAGES) > 2:
        raise ValueError("sample too large for this lightweight audit")
    for k, u in {**SCOPE["pages"], **SCOPE.get("reference", {})}.items():
        if not re.fullmatch(r"[A-Za-z0-9_-]+", k) or urlsplit(u).scheme not in ("http","https") or not urlsplit(u).hostname:
            raise ValueError(f"invalid sample ID/URL: {k}/{u}")
    if len(set(SCOPE["pages"].values())) != len(PAGE_IDS):
        raise ValueError("duplicate primary sample URL")
    if set(SCOPE["semantic_anchors"]) != set(PAGE_IDS):
        raise ValueError("each primary page needs a fixed semantic anchor")
    unresolved = set(SCOPE.get("unresolved_products", {}))
    if set(PRODUCT_IDS)-set(PAGE_IDS) != unresolved:
        raise ValueError("product slots without URLs must be declared unresolved, not silently removed")
    if any(len(set(fields)) != len(fields) or not fields for fields in SCOPE["product_fields"].values()):
        raise ValueError("product field list must be nonempty and unique")
    if SCOPE["bots"] != ["OAI-SearchBot","PerplexityBot"]:
        raise ValueError("V0.4 search crawler list is fixed")
    if SCOPE["performance"]["repetitions"] != 3 or SCOPE["performance"]["lighthouse"] != "13.8.0":
        raise ValueError("V0.4 performance repetitions and Lighthouse version are fixed")
    SIGNATURE = {"rubric": RUBRIC["version"], "rubric_sha256": digest(RUBRIC_PATH),
                 "scope": SCOPE["scope_version"], "scope_sha256": digest(SCOPE_PATH)}
    GROUPS = {
        "pages": PAGE_IDS, "products": PRODUCT_IDS, "home": ["BH"],
        "specs": [f"{code}|{field}" for code, fields in SCOPE["product_fields"].items() for field in fields],
        "crawl": [f"{code}|{bot}" for code in PAGE_IDS for bot in SCOPE["bots"]],
        "performance": [f"{code}|{n}" for code in PERF_PAGES for n in range(1, SCOPE["performance"]["repetitions"]+1)],
        "field_performance": PERF_PAGES, **SCOPE["groups"]
    }
    for rule in RULES.values():
        if rule["method"] != "ratio" and rule["unit_group"] not in GROUPS:
            raise ValueError("Missing group " + rule["unit_group"])


def result(state, note="", evidence=(), **extra):
    assert state in STATES
    return {"state": state, "note": note, "evidence": list(evidence), **extra}


def observed(ok, note, evidence):
    return result("pass" if ok else "fail", note, evidence)


def blank_review():
    return {"signature": SIGNATURE, "review_version": 2,
            "instruction": "逐项核对新证据，pass/fail 填 note、可公开的 public_note 及 evidence。G02/P01 通过项填 selector 和含上下文的 quote，P01 另填 value。T05 需 URL 级现场数值。详见 workflow.md。存疑留 unknown。",
            "review_rules": {r["id"]: {"name":r["name"], "pass":r["pass"], "weight":r["weight"]}
                             for r in RULES.values() if r["method"] == "review"},
            "checks": {
        r["id"]: {unit: result("unknown", "待复测人工核查") for unit in GROUPS[r["unit_group"]]}
        for r in RULES.values() if r["method"] == "review"
    }}


def get_group(rule_id):
    return GROUPS[RULES[rule_id]["unit_group"]]


def load_pages(evidence):
    from bs4 import BeautifulSoup
    pages = {}
    for code in PAGE_IDS:
        file = evidence / "render" / f"{code}.json"
        if not file.is_file():
            pages[code] = None
            continue
        r = read(file)
        if r.get("url") != SCOPE["pages"][code]:
            raise ValueError(f"{code} URL differs from locked scope")
        raw_file = evidence / r.get("file", "")
        if r.get("status") != 200 or r.get("final") != r["url"] or not raw_file.is_file():
            pages[code] = {"record": r, "refs": [f"render/{code}.json"], "doc": None}
            continue
        doc = BeautifulSoup(raw_file.read_bytes(), "html.parser")
        title = doc.title.get_text(" ", strip=True) if doc.title else ""
        h1s = [h.get_text(" ", strip=True) for h in doc.select("h1")]
        desc = doc.select_one('meta[name="description"]')
        canonical = doc.select_one('link[rel~="canonical"]')
        meta_robots = " ".join(m.get("content", "") for m in doc.select("meta[name]")
                               if m.get("name", "").lower() in ("robots", "googlebot", "bingbot"))
        robot_header = (r.get("headers") or {}).get("x-robots-tag", "")
        alternates = {el.get("hreflang", "").lower(): el.get("href") for el in doc.select("link[hreflang]")}
        nodes = []
        for node in doc.select('script[type="application/ld+json"]'):
            try:
                obj = json.loads(node.get_text())
            except (json.JSONDecodeError, TypeError):
                continue
            nodes.extend(obj if isinstance(obj, list) else [obj])
        expanded = []
        for obj in nodes:
            if isinstance(obj, dict):
                expanded.append(obj)
                if isinstance(obj.get("@graph"), list):
                    expanded.extend(v for v in obj["@graph"] if isinstance(v, dict))
        types = set()
        for obj in expanded:
            value = obj.get("@type", [])
            for kind in (value if isinstance(value, list) else [value]):
                if isinstance(kind, str) and kind.strip():
                    types.add(kind.strip())
        pages[code] = {
            "record": r, "refs": [r["file"], f"render/{code}.json"], "doc": doc,
            "title": title, "h1": next((h for h in h1s if h), ""), "desc": desc.get("content", "").strip() if desc else "",
            "canonical": canonical.get("href") if canonical else None, "noindex": "noindex" in (meta_robots + " " + robot_header).lower(),
            "alternates": alternates, "types": sorted(types),
        }
    return pages


def sitemap_entries(payload):
    try:
        root = ElementTree.fromstring(payload)
    except ElementTree.ParseError:
        return "", []
    kind = root.tag.split("}")[-1]
    element = "sitemap" if kind == "sitemapindex" else "url"
    entries = root.findall(f"./{{*}}{element}")
    values = [(node.findtext("{*}loc") or "").strip() for node in entries]
    if not all(values) or (kind == "sitemapindex" and len(values) > 6):
        return "", []
    return kind, values


def get_sitemap(evidence):
    raw_file = evidence / "raw/BS.xml"
    record_file = evidence / "render/BS.json"
    if not raw_file.is_file() or (record_file.is_file() and read(record_file).get("status") != 200):
        return [], []
    kind, entries = sitemap_entries(raw_file.read_bytes())
    refs = ["raw/BS.xml"]
    if kind == "urlset":
        return entries, refs
    if kind != "sitemapindex":
        return [], []
    # Only a complete set of child maps can establish absence or uniqueness.
    urls = []
    for i, url in enumerate(entries, 1):
        raw, meta = f"raw/BS-{i}.xml", f"render/BS-{i}.json"
        if not (evidence/raw).is_file() or not (evidence/meta).is_file():
            return [], []
        record = read(evidence/meta)
        if record.get("status") != 200 or record.get("url") != url or record.get("final") != url:
            return [], []
        child_kind, child = sitemap_entries((evidence/raw).read_bytes())
        if child_kind != "urlset" or not child:
            return [], []
        refs.extend([raw,meta])
        urls.extend(child)
    return urls, refs


def robots_observations(evidence):
    path = evidence / "raw/BR.txt"
    record_file = evidence / "render/BR.json"
    if not path.is_file() or not record_file.is_file() or read(record_file).get("status") != 200:
        return {unit: result("unknown", "未获得有效 robots.txt") for unit in GROUPS["crawl"]}
    raw = path.read_text(encoding="utf-8-sig")
    if re.match(r"\s*<", raw):
        return {unit: result("unknown", "响应不是 robots.txt 文本") for unit in GROUPS["crawl"]}
    sys.path.insert(0, str(VENDOR))
    from geo_optimizer.utils.robots_parser import parse_robots_txt, classify_bot
    parsed = parse_robots_txt(raw)
    paths = [urlsplit(SCOPE["pages"][code]).path or "/" for code in PAGE_IDS]
    request = json.dumps({"raw": raw, "agents": SCOPE["bots"], "paths": paths})
    try:
        process = subprocess.run(["node", str(VENDOR / "robots.mjs")], input=request,
                                 capture_output=True, text=True, encoding="utf-8", check=True)
        open_seo = json.loads(process.stdout)
    except (OSError, subprocess.CalledProcessError, json.JSONDecodeError):
        return {unit: result("unknown", "开源解析器未同时成功") for unit in GROUPS["crawl"]}
    refs = ["raw/BR.txt", "render/BR.json"]
    outcomes = {}
    for code, path, allowed in zip(PAGE_IDS, paths, open_seo["allowed"], strict=True):
        for bot in SCOPE["bots"]:
            geo = classify_bot(bot, "", parsed, page_path=path, wildcards=True).status
            first = allowed[bot]
            key = f"{code}|{bot}"
            if geo == "allowed" and first:
                outcomes[key] = observed(True, "两解析器许可", refs)
            elif geo == "blocked" and not first:
                outcomes[key] = observed(False, "两解析器禁止", refs)
            else:
                outcomes[key] = result("unknown", f"解析器结果需要人工复核：{geo}/{first}", refs)
    return outcomes


def valid_lab(d, url, version):
    cfg = d.get("configSettings", {})
    throttle = cfg.get("throttling", {})
    screen = cfg.get("screenEmulation", {})
    doc = next((x for x in d.get("audits", {}).get("network-requests", {}).get("details", {}).get("items", [])
                if x.get("url") == url), {})
    return (doc.get("statusCode") == 200 and not d.get("runtimeError")
            and d.get("requestedUrl") == d.get("finalDisplayedUrl") == url
            and cfg.get("formFactor") == "mobile" and d.get("lighthouseVersion") == version
            and cfg.get("throttlingMethod") == "simulate" and throttle.get("rttMs") == 150
            and throttle.get("throughputKbps") == 1638.4 and throttle.get("cpuSlowdownMultiplier") == 4
            and screen.get("width") == 412 and screen.get("height") == 823 and screen.get("mobile") is True
            and not cfg.get("disableStorageReset", False))


def performance_observations(evidence):
    rules = {"T02": ("largest-contentful-paint", 2500),
             "T03": ("cumulative-layout-shift", .1), "T04": ("total-blocking-time", 200)}
    checks = {rule: {u: result("unknown", "对应移动端测试未完成") for u in GROUPS["performance"]}
              for rule in rules}
    by_url = {SCOPE["pages"][code]: code for code in PERF_PAGES}
    runs = defaultdict(list)
    for path in sorted((evidence / "performance").glob("*.json")):
        d = read(path)
        if d.get("requestedUrl") in by_url:
            runs[by_url[d["requestedUrl"]]].append((d, path))
    for code, group in runs.items():
        if len(group) > SCOPE["performance"]["repetitions"]:
            raise ValueError(f"{code} more than three runs; keep initial fixed three in the retest")
        group.sort(key=lambda pair: pair[0]["fetchTime"])
        for i, (d, path) in enumerate(group, 1):
            audits = d.get("audits", {})
            ua = d.get("environment", {}).get("hostUserAgent", d.get("userAgent", ""))
            version = re.search(r"(?:Headless)?Chrome/(\d+)", ua)
            browser_major = version.group(1) if version else "unknown"
            unit = f"{code}|{i}"
            if not valid_lab(d, SCOPE["pages"][code], SCOPE["performance"]["lighthouse"]):
                for rule in rules:
                    checks[rule][unit] = result("unknown", "主文档或测试配置不满足冻结口径", [str(path.relative_to(evidence).as_posix())])
                continue
            context = f"LH {d['lighthouseVersion']}|Chrome {browser_major}|mobile 412x823|RTT150|1638.4Kbps|CPU4|cold"
            for rule, (metric, cutoff) in rules.items():
                value = audits.get(metric, {}).get("numericValue")
                if type(value) in (float, int) and math.isfinite(value) and value >= 0:
                    checks[rule][unit] = result("pass" if value <= cutoff else "fail",
                                               f"{value:.6g}，阈值 {cutoff:g}",
                                               [path.relative_to(evidence).as_posix()], value=value,
                                               context=context, fetch_time=d.get("fetchTime"))
    return checks


def automatic_checks(evidence):
    pages = load_pages(evidence)
    good = {code: p for code, p in pages.items() if p and p["doc"] is not None}
    titles = Counter(p["title"] for p in good.values())
    template = {k: p["desc"].casefold().replace(p["h1"].casefold(), "{product}")
                for k, p in good.items() if k in PRODUCT_IDS and p["h1"]}
    templates = Counter(template.values())
    sitemap, sitemap_refs = get_sitemap(evidence)
    locs = set(sitemap)
    checks = defaultdict(dict)
    for code, p in pages.items():
        if not p:
            continue
        refs = p["refs"]
        record = p["record"]
        is_browser = record.get("method") == "browser" or bool(record.get("browser"))
        checks["T01"][code] = (observed(urlsplit(record["url"]).scheme == "https" and record["status"] == 200 and record.get("final") == record["url"],
                                      f"HTTP {record['status']}，final={record.get('final')}", refs)
                                if isinstance(record.get("status"), int) and is_browser else result("unknown", "未获浏览器主文档状态", refs))
        if code not in good:
            continue
        title = p["title"]
        checks["S01"][code] = (observed(bool(title) and titles[title] == 1, title or "页面 title 为空", refs)
                                if len(good) == len(PAGE_IDS) or not title or titles[title] > 1
                                else result("unknown", "其余样本未全部取得，唯一性待核", refs))
        desc_valid = bool(p["desc"]) and p["desc"].casefold() != p["h1"].casefold()
        if code in PRODUCT_IDS and desc_valid:
            if code not in template:
                checks["S02"][code] = result("unknown", "缺产品 H1，无法执行模板比对", refs)
            elif templates[template[code]] > 1:
                checks["S02"][code] = observed(False, "去除本页 H1 后存在产品共用模板", refs)
            elif len(template) == len(PRODUCT_IDS):
                checks["S02"][code] = observed(True, "描述非空且无同模板", refs)
            else:
                checks["S02"][code] = result("unknown", "产品模板未齐", refs)
        else:
            checks["S02"][code] = observed(desc_valid, "描述非空且不等于 H1" if desc_valid else "描述空或等于 H1", refs)
        checks["S03"][code] = observed(bool(p["h1"]), p["h1"] or "未见文字 H1", refs)
        checks["S04"][code] = observed(p["canonical"] == record["url"], p["canonical"] or "未见有效 canonical 地址", refs)
        checks["S05"][code] = (observed(record["url"] in locs and not p["noindex"],
                                       "地图包含且无 noindex" if record["url"] in locs and not p["noindex"] else "地图缺少或 noindex",
                                       refs + sitemap_refs) if sitemap else result("unknown", "地图未测", refs))
        if code == "BH":
            checks["G03"][code] = observed("Organization" in p["types"], ", ".join(p["types"]) or "未发现 Organization 结构化数据", refs)
        if code in PRODUCT_IDS:
            checks["G04"][code] = observed("Product" in p["types"], ", ".join(p["types"]) or "未发现 Product 结构化数据", refs)
            checks["Q02"][code] = observed(bool(p["doc"].select_one('a[href^="tel:"]') and p["doc"].select_one('a[href^="mailto:"]')),
                                           "电话与邮件链接检查", refs)
        wrong = {k: v for k, v in p["alternates"].items() if k in ("en", "x-default") and v != record["url"]}
        checks["I02"][code] = observed(not wrong, f"错误语言链接：{wrong}" if wrong else "无错误语言声明", refs)
        if "text" in record:
            placeholder = "[[" in p["title"] or "]]" in p["title"] or "[your company name]" in record["text"].casefold()
            checks["I03"][code] = observed(not placeholder, "检查约定两类残留", refs)
    checks["G01"] = robots_observations(evidence)
    checks.update(performance_observations(evidence))
    checks["S06"] = ({"ratio": {"state": "measured", "passed": len(locs), "total": len(sitemap),
                               "note": "不同 loc 原值 / loc 总数", "evidence": sitemap_refs}}
                     if sitemap else {"ratio": {"state": "unknown", "note": "地图未测", "evidence": []}})
    for rule in RULES.values():
        if rule["method"] == "auto":
            for unit in get_group(rule["id"]):
                checks[rule["id"]].setdefault(unit, result("unknown", "页面或检测输入未取得"))
    return checks


def validate_review(checks):
    for rule_id, units in checks.items():
        if RULES[rule_id]["method"] != "review":
            continue
        for unit, row in units.items():
            if row["state"] not in ("pass", "fail"):
                continue
            note = row.get("public_note")
            if not isinstance(note, str) or not note.strip() or "可查阅本轮本地证据" in note:
                raise ValueError(f"{rule_id}/{unit} needs a redacted public_note with the actual finding")
            if rule_id == "T05":
                validate_field_metrics(unit, row)


def validate_field_metrics(unit, row):
    field = row.get("field", {})
    if field.get("url") != SCOPE["pages"][unit] or field.get("level") != "url":
        raise ValueError(f"T05/{unit} needs URL-level field data for this page")
    if field.get("device") not in ("mobile", "desktop", "all") or not field.get("source"):
        raise ValueError(f"T05/{unit} needs device and field data source")
    window = (date.fromisoformat(field["end"]) - date.fromisoformat(field["start"])).days + 1
    values = [field.get(k) for k in ("lcp_ms_p75", "inp_ms_p75", "cls_p75")]
    if window < 1 or any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in values):
        raise ValueError(f"T05/{unit} needs a valid period and three p75 metrics")
    passed = all(v <= limit for v, limit in zip(values, (2500, 200, 0.1)))
    if passed != (row["state"] == "pass"):
        raise ValueError(f"T05/{unit} state disagrees with p75 metrics")
    row["context"] = f"field|{field['source']}|{field['device']}|{window}d"


def validate_literal_evidence(evidence, checks, version=1):
    evidence = Path(evidence)
    if version not in (1, 2):
        raise ValueError("Unsupported review version")
    if version == 2:
        validate_review(checks)
    # The semantic field/anchor stays fixed; its literal value may legitimately change.
    # Positive manual claims for those two rules must match new raw and rendered text.
    if not any(row["state"] == "pass" for key in ("G02","P01") for row in checks[key].values()):
        return
    pages = load_pages(evidence)
    norm = lambda s: " ".join(str(s).split()).casefold()
    for rule_id in ("G02", "P01"):
        for unit, row in checks[rule_id].items():
            if row["state"] != "pass":
                continue
            code = unit.split("|")[0]
            source = pages.get(code)
            quote = row.get("quote") if rule_id == "G02" else row.get("value")
            if not source or not source["doc"] or not quote or not source["record"].get("text"):
                raise ValueError(f"{rule_id}/{unit} positive finding needs new literal evidence")
            # For product observations the reviewer checks the actual detail area.
            soup = source["doc"]
            if version == 2:
                selector = row.get("selector", "")
                excerpt = norm(row.get("quote") or "")
                refs = row.get("evidence", [])
                if not set(source["refs"]).issubset(refs):
                    raise ValueError(f"{rule_id}/{unit} requires this page's raw and rendered evidence")
                nodes = soup.select(selector) if selector else []
                if (len(nodes) != 1 or nodes[0].name in ("body","html","head","script","style","nav","footer")
                        or nodes[0].find_parent(["head","nav","footer","script","style"])):
                    raise ValueError(f"{rule_id}/{unit} needs a unique selector within the relevant content")
                text = nodes[0].get_text(" ", strip=True)
                if (not excerpt or len(excerpt) > 300 or norm(quote) not in excerpt
                        or (rule_id == "P01" and excerpt == norm(quote))
                        or (rule_id == "G02" and len(excerpt.split()) < 2 and not re.search("[一-龥]{4}",excerpt))):
                    raise ValueError(f"{rule_id}/{unit} needs a contextual quote supporting the field")
                quote = excerpt
            elif rule_id == "P01":
                product = soup.select_one(".prodetails-bref")
                headline = soup.h1.parent if soup.h1 else None
                text = " ".join(x.get_text(" ", strip=True) for x in (headline,product) if x)
                if not text:
                    text = soup.body.get_text(" ", strip=True) if soup.body else soup.get_text(" ", strip=True)
            else:
                text = soup.body.get_text(" ", strip=True) if soup.body else soup.get_text(" ", strip=True)
            if norm(quote) not in norm(text) or norm(quote) not in norm(source["record"]["text"]):
                raise ValueError(f"{rule_id}/{unit} literal value not found in both raw and visible text: {quote}")


def attach_attempts(checks, evidence, required):
    name = "performance-attempts.json"
    path = Path(evidence)/name
    if not required and not path.exists():
        return
    entries = read(path) if path.is_file() else {}
    for code in PERF_PAGES:
        rows = [checks[rid][f"{code}|{n}"] for rid in ("T02","T03","T04") for n in range(1,4)]
        entry = entries.get(code, {})
        complete = all(row["state"] in ("pass","fail") for row in rows)
        if complete and not entry:
            continue
        if (entry.get("url") != SCOPE["pages"][code] or not entry.get("local") or not entry.get("psi")
                or not entry.get("finished") or entry.get("runs") not in range(4)
                or sum(row["state"] in ("pass","fail") for row in rows) != 3*entry["runs"]):
            raise ValueError(f"{code}: run performance.py before scoring. Missing performance evidence or attempt log.")
        for row in rows:
            if name not in row["evidence"]:
                row["evidence"].append(name)
            if row["state"] == "unknown":
                row["note"] = f'{entry["local"]}。PageSpeed Insights · {entry["psi"]}'


def observe(evidence, review_path, run_id):
    evidence = Path(evidence)
    manual = read(review_path)
    if manual["signature"] != SIGNATURE:
        raise ValueError("review file does not match rubric/scope fingerprint")
    checks = automatic_checks(evidence)
    attach_attempts(checks, evidence, manual.get("performance_required"))
    for rule in RULES.values():
        if rule["method"] != "review":
            continue
        recorded = manual["checks"].get(rule["id"], {})
        if set(recorded) - set(get_group(rule["id"])):
            raise ValueError(f"{rule['id']} extra unknown sample")
        checks[rule["id"]] = {u: recorded.get(u, result("unknown", "未填写人工核查"))
                              for u in get_group(rule["id"])}
    version = manual.get("review_version", 1)
    validate_literal_evidence(evidence, checks, version)
    hashes = {}
    for rule_id, units in checks.items():
        for unit, row in units.items():
            if row.get("state") in ("pass", "fail", "measured") and not row.get("evidence"):
                raise ValueError(f"{rule_id}/{unit} has no evidence")
            for ref in row.get("evidence", []):
                path = (evidence / ref).resolve()
                if not path.is_relative_to(evidence.resolve()) or not path.is_file():
                    raise ValueError(f"{rule_id}/{unit} missing or invalid evidence {ref}")
                hashes[ref] = digest(path)
    return {"signature": SIGNATURE, "run_id": run_id, "review_sha256": digest(review_path),
            **({"review_version": version} if version != 1 else {}),
            "evidence_sha256": dict(sorted(hashes.items())), "checks": dict(checks)}


def rule_score(r, observations):
    weight = r["weight"]
    if r["method"] == "ratio":
        row = observations["ratio"]
        if row["state"] == "unknown":
            return {"passed": None, "eligible": None, "measured": 0, "points": 0, "tested_weight": 0, "na_weight": 0}
        if row["state"] != "measured" or not 0 <= row["passed"] <= row["total"] or row["total"] <= 0:
            raise ValueError(f"invalid ratio {r['id']}")
        if not row.get("evidence"):
            raise ValueError(f"{r['id']} no evidence")
        return {"passed": row["passed"], "eligible": row["total"], "measured": row["total"],
                "points": weight * row["passed"] / row["total"], "tested_weight": weight, "na_weight": 0}
    if set(observations) != set(get_group(r["id"])):
        raise ValueError(f"{r['id']} sample keys differ from scope")
    states = Counter()
    for unit, row in observations.items():
        if row["state"] not in STATES:
            raise ValueError(f"{r['id']}/{unit} invalid state")
        if row["state"] in ("pass", "fail") and (not row.get("note") or not row.get("evidence")):
            raise ValueError(f"{r['id']}/{unit} needs observation and evidence")
        if row["state"] == "na" and not row.get("note"):
            raise ValueError(f"{r['id']}/{unit} NA needs reason")
        states[row["state"]] += 1
    passed, measured = states["pass"], states["pass"] + states["fail"]
    eligible = len(observations) - states["na"]
    return {"passed": passed, "eligible": eligible, "measured": measured,
            "points": weight * passed / eligible if eligible else 0,
            "tested_weight": weight * measured / eligible if eligible else 0, "na_weight": weight if not eligible else 0}


def score(data):
    if data["signature"] != SIGNATURE or set(data["checks"]) != set(RULES):
        raise ValueError("rubric/scope changed or rules missing")
    if data.get("review_version") == 2:
        validate_review(data["checks"])
    dims = {r["name"]: {"weight": r["weight"], "points": 0., "tested_weight": 0., "na_weight": 0., "rules": []}
            for r in RUBRIC["dimensions"]}
    for rule_id, r in RULES.items():
        s = rule_score(r, data["checks"][rule_id])
        d = dims[r["dimension"]]
        for key in ("points", "tested_weight", "na_weight"):
            d[key] += s[key]
        d["rules"].append({"id": rule_id, "name": r["name"], "weight": r["weight"], **s})
    for d in dims.values():
        d["normalized"] = 100 * d["points"] / d["tested_weight"] if d["tested_weight"] else None
    total = sum(d["points"] for d in dims.values())
    covered = sum(d["tested_weight"] for d in dims.values())
    blockers = []
    for unit, row in data["checks"]["G05"].items():
        if row["state"] == "fail":
            blockers.append({"rule": "G05", "unit": unit, "note": row["note"]})
    for unit, row in data["checks"]["P01"].items():
        if row["state"] == "fail" and row.get("conflict"):
            blockers.append({"rule": "P01", "unit": unit, "note": row["note"]})
    return {"signature": SIGNATURE, "run_id": data["run_id"], "points": total, "tested_weight": covered,
            "normalized": 100 * total / covered if covered else None,
            "na_weight": sum(d["na_weight"] for d in dims.values()), "dimensions": dims, "critical": blockers}


def seal(data, evidence):
    """For host-tool observations verify and fingerprint local evidence before scoring."""
    evidence = Path(evidence).resolve()
    if data.get("performance_required"):
        data["checks"].update(performance_observations(evidence))
        attach_attempts(data["checks"], evidence, True)
    score(data)
    validate_literal_evidence(evidence, data["checks"], data.get("review_version", 1))
    hashes = {}
    for rule_id, units in data["checks"].items():
        for unit, row in units.items():
            if row["state"] in ("pass","fail","measured") and not row.get("evidence"):
                raise ValueError(f"{rule_id}/{unit} missing evidence")
            for ref in row.get("evidence", []):
                file = (evidence/ref).resolve()
                if not file.is_relative_to(evidence) or not file.is_file():
                    raise ValueError(f"{rule_id}/{unit} invalid evidence ref: {ref}")
                hashes[ref] = digest(file)
    data["evidence_sha256"] = dict(sorted(hashes.items()))
    return data


def verify_evidence(data, evidence):
    original = data.get("evidence_sha256", {})
    import copy
    checked = seal(copy.deepcopy(data), evidence)
    if original != checked["evidence_sha256"]:
        raise ValueError("Evidence missing, changed or not yet sealed")


def compare(before, after):
    original, current = score(before), score(after)
    changed_review = before.get("review_version", 1) != after.get("review_version", 1)
    delta = []
    for rule_id, r in RULES.items():
        old, new = before["checks"][rule_id], after["checks"][rule_id]
        weight = r["weight"]
        row = {"id": rule_id, "name": r["name"], "dimension": r["dimension"], "common_weight": 0.,
               "common_before": 0., "common_after": 0., "newly_measured_weight": 0.,
               "lost_measured_weight": 0., "incomparable_weight": 0., "changed_units": []}
        if r["method"] == "ratio":
            first, second = old["ratio"], new["ratio"]
            if first["state"] == second["state"] == "measured":
                row.update(common_weight=weight, common_before=weight * first["passed"]/first["total"],
                           common_after=weight * second["passed"]/second["total"])
            elif first["state"] == "measured":
                row["lost_measured_weight"] = weight
            elif second["state"] == "measured":
                row["newly_measured_weight"] = weight
        else:
            old_na = {k for k, v in old.items() if v["state"] == "na"}
            new_na = {k for k, v in new.items() if v["state"] == "na"}
            if old_na != new_na:
                row["incomparable_weight"] = weight
                row["reason"] = "适用对象变化"
            elif len(old_na) < len(old):
                unit_weight = weight / (len(old)-len(old_na))
                for unit, first in old.items():
                    second = new[unit]
                    a, b = first["state"], second["state"]
                    if a == "na":
                        continue
                    a_known, b_known = a in ("pass","fail"), b in ("pass","fail")
                    if a_known and b_known:
                        if changed_review and rule_id in ("P01","G02"):
                            row["incomparable_weight"] += unit_weight
                            row["reason"] = "人工取证要求改变，需按相同要求复核历史原件"
                            continue
                        if first.get("context") != second.get("context"):
                            row["incomparable_weight"] += unit_weight
                            continue
                        row["common_weight"] += unit_weight
                        row["common_before"] += unit_weight if a == "pass" else 0
                        row["common_after"] += unit_weight if b == "pass" else 0
                        if a != b:
                            row["changed_units"].append({"unit":unit,"before":a,"after":b,
                                                         "delta":unit_weight * ((b=="pass")-(a=="pass")),
                                                         "before_evidence":first["evidence"],"after_evidence":second["evidence"]})
                    elif b_known:
                        row["newly_measured_weight"] += unit_weight
                    elif a_known:
                        row["lost_measured_weight"] += unit_weight
        row["comparable_delta"] = row["common_after"] - row["common_before"]
        delta.append(row)
    cw = sum(r["common_weight"] for r in delta)
    cb = sum(r["common_before"] for r in delta)
    ca = sum(r["common_after"] for r in delta)
    return {"signature":SIGNATURE,"before":original["run_id"],"after":current["run_id"],
            "full_before":original["normalized"],"full_after":current["normalized"],
            "common_weight":cw,"common_before":cb,"common_after":ca,
            "same_coverage_percent_before":100*cb/cw if cw else None,
            "same_coverage_percent_after":100*ca/cw if cw else None,
            "comparable_delta":ca-cb,
            "newly_measured_weight":sum(r["newly_measured_weight"] for r in delta),
            "lost_measured_weight":sum(r["lost_measured_weight"] for r in delta),
            "incomparable_weight":sum(r["incomparable_weight"] for r in delta),
            "rules":delta}


def init_run(run_dir):
    run_dir = Path(run_dir)
    if run_dir.exists():
        raise FileExistsError(run_dir)
    ev = run_dir / "evidence"
    for name in ("raw", "render", "performance"):
        (ev / name).mkdir(parents=True)
    pages = {"BR": SCOPE["robots"], "BS": SCOPE["sitemap"], **SCOPE["pages"], **SCOPE.get("reference", {})}
    batches = SCOPE.get("render", {}).get("batches", [["BR","BS"], PAGE_IDS, list(SCOPE.get("reference",{}))])
    for i, batch in enumerate(batches):
        write(ev / f"fixed-sample-{i}.json", {code: pages[code] for code in batch})
    write(run_dir / "review.json", dict(blank_review(), performance_required=True))
    write(run_dir / "scope-signature.json", SIGNATURE)
    (run_dir / "scope.json").write_bytes(SCOPE_PATH.read_bytes())
    print(f"Created {run_dir}; capture these fixed URLs with capture.py or host tools.")


def cli():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scope", required=True, help="locked customer scope JSON")
    actions = p.add_subparsers(dest="cmd", required=True)
    t = actions.add_parser("template"); t.add_argument("output")
    t = actions.add_parser("observation-template"); t.add_argument("run_id"); t.add_argument("output")
    t = actions.add_parser("init"); t.add_argument("run_dir")
    t = actions.add_parser("observe"); t.add_argument("evidence"); t.add_argument("review"); t.add_argument("run_id"); t.add_argument("output")
    t = actions.add_parser("seal"); t.add_argument("evidence"); t.add_argument("observations"); t.add_argument("output")
    t = actions.add_parser("score"); t.add_argument("observations"); t.add_argument("output")
    t = actions.add_parser("compare"); t.add_argument("before"); t.add_argument("after"); t.add_argument("output")
    args = p.parse_args()
    configure(args.scope)
    if args.cmd == "template":
        write(args.output, blank_review())
    elif args.cmd == "observation-template":
        checks = {}
        for r in RULES.values():
            if r["method"] == "ratio":
                checks[r["id"]] = {"ratio": {"state":"unknown","note":"无可核查地图统计","evidence":[]}}
            else:
                checks[r["id"]] = {unit: result("unknown", "等待可复查检测证据")
                                   for unit in get_group(r["id"])}
        write(args.output, {"signature":SIGNATURE,"run_id":args.run_id,"review_version":2,"performance_required":True,"evidence_sha256":{},"checks":checks})
    elif args.cmd == "init":
        init_run(args.run_dir)
    elif args.cmd == "observe":
        write(args.output, observe(args.evidence, args.review, args.run_id))
    elif args.cmd == "seal":
        write(args.output, seal(read(args.observations), args.evidence))
    elif args.cmd == "score":
        s = score(read(args.observations)); write(args.output, s)
        print(f"{s['points']:.4f}/{s['tested_weight']:.2f}, {s['normalized']:.2f}/100" if s["normalized"] is not None else "No measured weight")
    else:
        d = compare(read(args.before), read(args.after)); write(args.output, d)
        print(f"same-scope weighted delta {d['comparable_delta']:+.3f}, comparable weight {d['common_weight']:.2f}, new coverage {d['newly_measured_weight']:.2f}")


if __name__ == "__main__":
    cli()

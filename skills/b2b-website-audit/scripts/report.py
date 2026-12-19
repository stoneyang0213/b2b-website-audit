"""Single-file HTML report from sealed V0.4 observations; no model calls."""
import argparse
from html import escape
from pathlib import Path
from statistics import median
from urllib.parse import urlsplit
import audit_engine as engine
from interview import business_rows


def text(x):
    return escape(str(x if x is not None else ""))


def safe_link(label, url):
    p=urlsplit(url)
    if p.scheme not in ("http","https") or not p.hostname or p.username or p.password:
        return text(label)
    return f'<a href="{escape(url,quote=True)}" rel="noopener noreferrer">{text(label)}</a>'


def num(v):
    return "待测" if v is None else f"{v:.2f}".rstrip("0").rstrip(".")


def pct(v):
    return "待测" if v is None else f"{v:.1f}"


def table(headers,rows,cls=""):
    return f'<div class="scroll"><table class="{cls}"><thead><tr>'+"".join(f"<th>{text(h)}</th>" for h in headers)+"</tr></thead><tbody>"+"".join(
        "<tr>"+"".join(f"<td>{v}</td>" for v in row)+"</tr>" for row in rows)+"</tbody></table></div>"


def tag(state):
    states={"pass":("满足","good"),"fail":("未满足","bad"),"unknown":("未测",""),"na":("不适用",""),"measured":("已测","good")}
    label,css=states[state];return f'<span class="tag {css}">{label}</span>'


def bar(value):
    v=value or 0
    return f'<span class="bar {"low" if v<50 else ""}"><i style="width:{v:.3f}%"></i></span>'


def coverage_label(measured, applicable):
    if not applicable:
        return "不适用"
    if not measured:
        return "待测"
    if measured < applicable / 2:
        return "覆盖不足"
    return ""


def dimension_card(dimension, d, slug):
    measured = d["tested_weight"]
    applicable = d["weight"] - d["na_weight"]
    label = coverage_label(measured, applicable)
    score = text(label) if label else f'{pct(d["normalized"])}<span> /100</span>'
    coverage = f'已测 {num(measured)}/{num(applicable)} 权重'
    if applicable:
        coverage += f' · {pct(100 * measured / applicable)}%'
    classes = "card limited" if label else "card"
    return (f'<a class="{classes}" href="#{slug}"><div class="card-top"><span>{text(dimension)}</span>'
            f'<span>{d["weight"]}%</span></div><div class="number">{score}</div>'
            f'{bar(d["normalized"]) if not label else ""}<small>{coverage}</small>'
            f'<small>实得 {num(d["points"])} · 待测 {num(applicable-measured)} · 不适用 {num(d["na_weight"])}</small></a>')


def business_section(path, target, repeat):
    rows = business_rows(path, target, repeat)
    safe_rows = [tuple(text(value) for value in row) for row in rows]
    return ('<section id="business"><h2>搜索、访问与询盘</h2>'
            '<p>此处列出客户授权展示的经营汇总，独立于网站质量评分。空缺表示暂无可展示数据。</p>'
            + table(["来源", "统计时段", "统计范围", "客户提供的汇总"], safe_rows)
            + '<p class="muted">搜索点击、访问会话、关键事件和有效询盘各有统计口径。'
              '核查询盘质量需以企业实际接收记录为准。</p></section>')


def performance_section(obs,evidence,scope):
    log="performance-attempts.json"
    attempts=engine.read(Path(evidence)/log) if log in obs["evidence_sha256"] else {}
    rows=[];references=[];status=[]
    for code in scope["performance"]["pages"]:
        label=safe_link(code,scope["pages"][code])
        item=attempts.get(code)
        if item:
            status.append((label,text(item["local"]),text(item["psi"])))
            ref=item.get("reference")
            if ref:
                references.append((label,text(ref["time"]),text(ref["version"]),f'{ref["lcp_ms"]/1000:.3g}',
                                   f'{ref["cls"]:.4g}',f'{ref["tbt_ms"]:.4g}'))
        cells=[]
        for key,divisor in [("T02",1000),("T03",1),("T04",1)]:
            vals=[x["value"]/divisor for u,x in obs["checks"][key].items() if u.startswith(code+"|")
                  and x["state"] in ("pass","fail") and isinstance(x.get("value"),(int,float))]
            cells.append(f"{median(vals):.4g}" if len(vals)==3 else f"{len(vals)}/3 次有效")
        rows.append((label,*cells))
    html=('<h3>模拟手机打开网页</h3><p>Lighthouse 模拟手机首次打开页面。LCP 看主要内容多久出现，'
          'CLS 看画面是否跳动，TBT 看加载时脚本造成的阻塞。按每次实测值评分，表中列出三次中位数。</p>'
          +table(["页面","LCP 秒","CLS","TBT 毫秒"],rows))
    if status:
        html+='<h3>自动检测记录</h3>'+table(["页面","本地 Lighthouse","Google PageSpeed Insights"],status)
    if references:
        html+='<h3>PageSpeed Insights 移动端参考值</h3><p>Google 云端单次测量，独立展示。仅固定条件的本地实验计入本次评分和复测。</p>'
        html+=table(["页面","测量时间","Lighthouse 版本","LCP 秒","CLS","TBT 毫秒"],references)
    elif not any(r["state"] in ("pass","fail") for key in ("T02","T03","T04") for r in obs["checks"][key].values()):
        html='<div class="box warn">暂无有效移动端实验数据。HTTPS 页面能打开，无法据此判断加载速度。</div>'+html
    return html+'<p class="muted">真实访客体验另看 T05，需要同一网址的现场数据。</p>'


def url_for(unit):
    code=unit.split("|")[0].split(":")[0]
    return engine.SCOPE["pages"].get(code) or engine.SCOPE.get("reference",{}).get(code)


def evidence_unit(unit,row,rule_id):
    url=url_for(unit)
    label=safe_link(unit,url) if url else text(unit)
    # Share only explicitly reviewed public summaries and numeric observations.
    note=row.get("public_note","")
    if not note and engine.RULES[rule_id]["method"] in ("auto","ratio"):
        note=str(row.get("note",""))[:240]
        if rule_id == "S04" and note == "None":
            note = "未见有效 canonical 地址"
    if isinstance(row.get("value"),(int,float)):
        note=f"实测数值 {row['value']:.6g}。" + note
    if not note:
        if row["state"] in ("pass","fail"):
            note = ("达到标准 · " if row["state"] == "pass" else "未达到标准 · ") + engine.RULES[rule_id]["pass"]
        else:
            note = "本项不适用。" if row["state"] == "na" else "本项缺少可核查数据。"
    refs = row.get("evidence", [])
    # Private record names can contain customer or recipient information.
    names = " · ".join(Path(p).name for p in refs)
    if rule_id in ("C04","Q04","T05"):
        names = "已核验脱敏记录" if refs and row["state"] in ("pass","fail") else "—"
    return (label,tag(row["state"]),text(note),text(names))


def load_commentary(path):
    if not path:return {}
    d=engine.read(path)
    for key in d.get("rules",{}):
        if key not in engine.RULES:raise ValueError("Unknown commentary rule "+key)
    return d


def render(scope_path,obs_path,evidence,output,commentary_path=None,previous_path=None,intake_path=None):
    engine.configure(scope_path);scope=engine.SCOPE
    obs=engine.read(obs_path)
    engine.verify_evidence(obs,evidence)
    score=engine.score(obs)
    commentary=load_commentary(commentary_path)
    name=scope.get("company_name") or commentary.get("company_name") or urlsplit(scope["target"]).hostname
    company=text(name)
    run=text(obs["run_id"])
    target=safe_link(scope["target"],scope["target"])
    summary=text(commentary.get("overview") or "按固定规则、公开样本和可核查证据完成本轮质量评估。未测项目在报告中单列。")
    total=score["normalized"]
    measured=score["tested_weight"]
    applicable=100-score["na_weight"]
    unknown=applicable-measured
    label = coverage_label(measured, applicable)
    score_text = label or num(total)
    business = business_section(intake_path, scope["target"], bool(previous_path))
    if obs.get("review_version") == 2 and not intake_path:
        raise ValueError("New reports require --intake with completed interview answers")
    cards=[];sections=[];nav=[("overview","总分"),("scope","评估范围")]
    for i,(dimension,d) in enumerate(score["dimensions"].items(),1):
        slug=f"dim-{i}";nav.append((slug,dimension))
        cards.append(dimension_card(dimension,d,slug))
        limit = coverage_label(d["tested_weight"], d["weight"] - d["na_weight"])
        heading = limit or pct(d["normalized"])
        basis = "待补充检测" if limit else "已测折算 /100"
        if limit == "不适用":
            basis = "本期无适用项"
        rules=[];deep=[]
        for r in d["rules"]:
            rid=r["id"];conf=engine.RULES[rid];review=commentary.get("rules",{}).get(rid,{})
            actual=f'{r["passed"]}/{r["measured"]}' if r["measured"] else "未测" if r["na_weight"]==0 else "不适用"
            awarded=num(r["points"]) if r["measured"] else "—"
            hint=review.get("diagnosis") or (f"{r['passed']}/{r['measured']} 已测样本通过。" if r["measured"] else "待取得可核查证据。")
            if r["na_weight"]:
                hint = review.get("diagnosis") or "本期无适用对象。"
            if rid == "S02" and r["measured"]:
                failed = [u for u,v in obs["checks"][rid].items() if v["state"] == "fail"]
                products = [u for u in failed if u in scope["product_fields"]]
                hint = f"未通过 {len(failed)} 页，其中产品页 {len(products)} 个。" + "、".join(failed)
            rules.append((f'<b>{rid} {text(r["name"])}</b><small>{text(conf["pass"])}</small>',text(actual),
                          f"<b>{awarded}</b>/{num(r['weight'])}",f'{num(r["tested_weight"])} 分',text(hint)))
            units=obs["checks"][rid]
            rows=[evidence_unit(uid,row,rid) for uid,row in units.items()]
            target_text=review.get("acceptance") or conf["pass"]
            action=review.get("action")
            more=f'<p><b>验收目标</b>　{text(target_text)}</p>'
            if action:more=f'<p><b>建议动作</b>　{text(action)}</p>'+more
            deep.append(f'<details><summary>{rid} {text(r["name"])} · 证据与复测条件</summary>'+
                        (table(["采样对象","判定","实测摘要","本地证据编号"],rows) if rows else '<p class="muted">本规则当前无适用对象。</p>')+more+"</details>")
        extra=""
        if dimension=="产品与采购信息":
            matrix=[]
            for code,fields in scope["product_fields"].items():
                items=obs["checks"]["P01"]
                states=[items[code+"|"+field]["state"] for field in fields]
                n_pass=states.count("pass")
                n_conflict=sum(bool(items[code+"|"+field].get("conflict")) for field in fields)
                missing="、".join(field for field in fields if items[code+"|"+field]["state"]=="fail")
                ident=safe_link(code,scope["pages"][code]) if code in scope["pages"] else text(code+" 待补样本")
                matrix.append((ident,f"{n_pass}/{len(fields)}",str(n_conflict),text(missing or "—")))
            extra="<h3>产品规格覆盖与冲突</h3>"+table(["产品样本","通过字段","已知冲突数","未满足字段"],matrix)
        elif dimension=="技术与性能":
            extra=performance_section(obs,evidence,scope)
        sections.append(f'<section id="{slug}"><div class="heading-score"><div><div class="kicker">专项诊断 · 固定 V0.4 规则</div><h2>{text(dimension)}</h2></div><div><strong>{heading}</strong><span>{basis}</span></div></div>'+
                        f'<div class="strip"><span>设计权重 <b>{num(d["weight"])}%</b></span><span>实得 <b>{num(d["points"])}/{num(d["tested_weight"])}</b></span><span>未测权重 <b>{num(d["weight"]-d["tested_weight"]-d["na_weight"])}</b></span></div>'+
                        table(["规则 / 通过标准","通过/已测","实得/满分","已测权重","本轮判断"],rules,"rules")+extra+
                        '<h3>逐项证据与整改目标</h3>'+"".join(deep)+"</section>")
    def mini(v,label):return f'<div class="mini"><strong>{text(v)}</strong><span>{text(label)}</span></div>'
    sample_rows=[(text(code),safe_link(url,url),text(scope["semantic_anchors"].get(code,""))) for code,url in scope["pages"].items()]
    missing=scope.get("missing_page_roles",[])
    unresolved=scope.get("unresolved_products",{})
    missing_text="；".join(map(str,missing)) if isinstance(missing,list) else str(missing)
    scope_body=(f'<section id="scope"><h2>范围、数据与评分口径</h2><p>适用权重 {num(applicable)}/100 · 已测 {num(measured)} · 未测 {num(unknown)} · 不适用 {num(score["na_weight"])}。单项按固定权重与通过比例计算。未测项从可评分上限剔除。</p><p class="muted">GEO 仅检测站内发现、抓取、提取和数据一致性。实际 AI 曝光、排名、流量、销售与真实送达需独立证据。</p>{table(["编号","实际 URL","事实锚点"],sample_rows)}'+
      (f'<div class="box warn">未找到的页面角色：{text(missing_text)}；产品待补样本：{text(unresolved)}</div>' if missing or unresolved else '')+f'<p class="minor">规则 SHA-256：{text(score["signature"]["rubric_sha256"])}<br>范围 SHA-256：{text(score["signature"]["scope_sha256"])}</p></section>')
    nav.extend([("business","经营数据"),("growth","整改与复测")])
    gaps=[]
    for dimension,d in score["dimensions"].items():
        for r in d["rules"]:
            gap=r["tested_weight"]-r["points"]
            if gap>0.000001:
                public=commentary.get("rules",{}).get(r["id"],{})
                priority=public.get("priority","P1")
                if any(x["rule"]==r["id"] for x in score["critical"]):priority="P0"
                gaps.append((priority,gap,r,public))
    gaps.sort(key=lambda x:({"P0":0,"P1":1,"P2":2}.get(x[0],3),-x[1]))
    urgent = sum(1 for priority, *_ in gaps if priority == "P0")
    score_visual = (f'<strong class="limited-score">{score_text}</strong>' if label else
                    f'<div class="ring" style="--rate:{total:.4f}%"><div><strong>{score_text}</strong><span>/100</span></div></div>')
    overview = (f'<section id="overview"><div class="hero"><div><div class="kicker">B2B 外贸独立站综合评估 · {text(engine.RUBRIC["version"])}</div>'
                f'<h1>{company}</h1><p>评估对象　{target}</p><small>运行编号 {run} · 已冻结规则与样本</small>'
                f'<p class="coverage">已测权重 {num(measured)}/100 · 待测 {num(unknown)} · 不适用 {num(score["na_weight"])}</p>'
                f'</div><div class="hero-score">{score_visual}<b>综合得分（已测折算）</b>'
                f'<small>实得 {num(score["points"])} / 已测 {num(measured)}</small></div></div>'
                '<div class="minis">' + mini(len(scope["pages"]),"主样本 URL")
                + mini(len(scope["product_fields"]),"产品样本（含待补）")
                + mini(f"{num(measured)}%","检测覆盖（满权重 100）") + mini(urgent,"P0 整改项")
                + '</div><h3>七维得分</h3><div class="cards">' + "".join(cards)
                + '</div><p class="minor">各维度按已测部分折算。已测不足适用权重一半时，只展示已测范围与实得分。</p>'
                + f'<div class="box"><b>本轮结论</b><p>{summary}</p></div></section>')
    actions=[(text(prio),text(r["id"]+" "+r["name"]),text(num(gap)),text(public.get("action") or engine.RULES[r["id"]]["pass"]),
              text(public.get("acceptance") or engine.RULES[r["id"]]["pass"])) for prio,gap,r,public in gaps]
    grow='<section id="growth"><h2>整改与增长台账</h2><p>已测缺口是固定规则下可复测的权重差。达到整改目标后，以新检测证据计算实际变化。</p>'+table(["优先级","规则","已测缺口","整改动作","复测目标"],actions)
    if score["critical"]:
        grow+='<div class="box warn"><b>优先整改未通过</b><p>'+text("；".join(c["rule"]+" "+c["unit"] for c in score["critical"]))+"</p></div>"
    if previous_path:
        prev=engine.read(previous_path);delta=engine.compare(prev,obs)
        grow+=f'<h3>与上一相同口径基线的实际差异</h3><div class="strip"><span>可比较权重 <b>{num(delta["common_weight"])}</b></span><span>实际权重增量 <b>{delta["comparable_delta"]:+.2f}</b></span><span>共同已测分 <b>{pct(delta["same_coverage_percent_before"])} → {pct(delta["same_coverage_percent_after"])}</b></span></div><p>新增检测权重 {num(delta["newly_measured_weight"])}；丢失检测 {num(delta["lost_measured_weight"])}；环境/适用性不可比较 {num(delta["incomparable_weight"])}。</p>'
        changes=[]
        for r in delta["rules"]:
            if r.get("reason"):
                grow += f'<p>{text(r["id"])} · {text(r["reason"])}</p>'
            if abs(r["comparable_delta"])>1e-8 or r["changed_units"]:
                changes.append((text(r["id"]+" "+r["name"]),text(f'{r["comparable_delta"]:+.3f}'),text("、".join(u["unit"]+" "+u["before"]+"→"+u["after"] for u in r["changed_units"]))))
        grow+=table(["规则","同口径权重增量","发生变化的固定样本"],changes) if changes else '<p>共同已测样本暂未发现规则得分变化。</p>'
    else:
        grow+='<div class="box"><b>本轮建立比较基线</b><p>整改后保留同一 scope.json 和规则版本，重新采集与判定，使用 compare 得出同覆盖的增量。尚无实际整改后复测结果。</p></div>'
    grow+='<h3>复测证据</h3><p>每次保存 scope.json、observations.json、score.json、证据原件与 comparison.json（如有）。HTML 内含公开摘要和采样 URL，原件保存在任务工作区。</p></section>'
    css=(engine.ROOT/"assets/report.css").read_text("utf-8")
    html='<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:"><title>'+company+" · B2B 独立站评估</title><style>"+css+"</style></head><body><nav>"+"".join(f'<a href="#{slug}">{text(label)}</a>' for slug,label in nav)+"</nav><main>"+overview+scope_body+"".join(sections)+business+grow+"<footer>公开页面样本评估 · 规则版本 V0.4</footer></main></body></html>"
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(html,"utf-8")
    print(output.resolve())


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scope",required=True);p.add_argument("--observations",required=True);p.add_argument("--evidence",required=True);p.add_argument("--output",required=True)
    p.add_argument("--commentary");p.add_argument("--previous");p.add_argument("--intake")
    args=p.parse_args()
    render(args.scope,args.observations,args.evidence,args.output,args.commentary,args.previous,args.intake)

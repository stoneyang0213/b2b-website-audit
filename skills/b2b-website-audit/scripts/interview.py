"""Select one unanswered question. The host stores the answers in a private task file."""
import argparse
from datetime import date
import json
import math
from pathlib import Path
from urllib.parse import urlsplit


QUESTIONS = json.loads((Path(__file__).resolve().parents[1] / "references/interview.json").read_text("utf-8"))
SOURCES = {"gsc": "Google Search Console", "ga4": "Google Analytics 4", "crm": "企业询盘记录"}


def next_question(answers):
    site = urlsplit(answers.get("site", ""))
    if site.scheme not in ("https", "http") or not site.hostname or site.username or site.password:
        return "site"
    if not answers.get("company", "").strip() or answers["company"] == "skip":
        return "company"
    if answers.get("mode") not in ("new", "repeat"):
        return "mode"
    if answers["mode"] == "repeat" and answers.get("baseline") not in ("verified", "new"):
        return "baseline"
    if not answers.get("quick") and answers.get("baseline") != "verified":
        for field in ("products", "market", "goal"):
            if not answers.get(field):
                return field
    if answers.get("analysis") == "public":
        return None
    if answers.get("analysis") != "extended":
        return "analysis"
    for field in SOURCES:
        if not answers.get(field):
            return field
    if any(isinstance(answers[k], dict) for k in SOURCES) and answers.get("display") not in ("yes", "no"):
        return "display"
    return None


def metrics(source, record):
    """Only report supported numeric aggregates. Read totals from the original report."""
    values = []
    labels = {"gsc": {"clicks": "点击", "impressions": "展示", "position": "平均排名"},
              "ga4": {"sessions": "会话", "key_events": "关键事件"},
              "crm": {"inquiries": "有效询盘"}}
    for key, label in labels[source].items():
        number = record.get(key)
        if number is None:
            continue
        if type(number) not in (int, float) or not math.isfinite(number) or number < 0:
            raise ValueError(f"Invalid {source}/{key}")
        if key in ("clicks", "impressions", "sessions", "inquiries") and not float(number).is_integer():
            raise ValueError(f"Expected an integer for {source}/{key}")
        if key == "key_events":
            if not record.get("event"):
                raise ValueError("Provide the measured event name")
            label += " " + record["event"]
        values.append(f"{label} {number:,}")
    if source == "gsc" and record.get("impressions") is not None and record.get("clicks") is not None:
        if record["impressions"]:
            values.append(f'点击率 {100 * record["clicks"] / record["impressions"]:.2f}%')
        elif record["clicks"]:
            raise ValueError("Positive clicks require impressions")
    if not values:
        raise ValueError(f"Missing metrics for {source}, use skip if unavailable")
    return " · ".join(values)


def business_rows(path, target, repeat):
    answers = json.loads(Path(path).read_text("utf-8-sig")) if path else {}
    if path:
        pending = next_question(answers)
        if pending:
            raise ValueError(f"Interview pending: {pending}")
        if answers["site"].rstrip("/") != target.rstrip("/"):
            raise ValueError("Interview and report target differ")
        if repeat != (answers["mode"] == "repeat" and answers.get("baseline") == "verified"):
            raise ValueError("Interview and baseline comparison differ")
    rows = []
    for key, source in SOURCES.items():
        record = answers.get(key)
        if answers.get("analysis") != "extended" or not isinstance(record, dict):
            rows.append((source, "—", "—", "暂无可核验数据"))
        elif answers.get("display") != "yes":
            rows.append((source, "—", "—", "仅内部留存"))
        else:
            start = date.fromisoformat(record["start"])
            end = date.fromisoformat(record["end"])
            if end < start or not record.get("scope") or record.get("site") != answers["site"]:
                raise ValueError(f"Check {key} date range, scope and site")
            root = Path(path).resolve().parent
            evidence = (root / record["file"]).resolve()
            if not evidence.is_relative_to(root) or not evidence.is_file() or not evidence.stat().st_size:
                raise ValueError(f"Missing {key} evidence, use skip if unavailable")
            rows.append((source, f"{start} 至 {end}", record["scope"], metrics(key, record)))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("intake", type=Path)
    path = parser.parse_args().intake
    answers = json.loads(path.read_text("utf-8-sig")) if path.exists() else {}
    key = next_question(answers)
    print(QUESTIONS[key] if key else "READY")

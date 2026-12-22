#!/usr/bin/env python3
"""Fetch the permitted ReBEC ICTRP XML feed once per workflow run.

The token is read only from the GitHub Actions secret REBEC_API_TOKEN.
The API permits one XML request per token per 60 seconds; this script deliberately
makes one XML request and never retries a 429 response.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

BASE = "https://ensaiosclinicos.gov.br/api2/api/ictrp"
USER_AGENT = "ReBEC-ICTRP-Client/1.0"
OBGYN = re.compile(
    r"pregnan|maternal|obstetric|gynecol|gynaecol|fertilit|infertilit|"
    r"pcos|polycystic|ivf|icsi|embryo|oocyte|ovarian|endometri|uterin|"
    r"preeclamps|miscarriage|miscarriage|lactation|antenatal|prenatal|"
    r"preeclampsia|sperm|azoospermia|male factor",
    re.I,
)

def request(url, token, accept):
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + token,
        "User-Agent": USER_AGENT,
        "Accept": accept,
        "Cache-Control": "no-cache",
    })
    with urllib.request.urlopen(req, timeout=300) as response:
        return response.read()

def local_name(tag):
    return tag.rsplit("}", 1)[-1].lower().replace("-", "_")

def field_text(node, names):
    names = set(names)
    for child in node.iter():
        if local_name(child.tag) in names:
            value = " ".join(" ".join(child.itertext()).split())
            if value:
                return value
    return ""

def parse_records(xml_bytes):
    root = ET.fromstring(xml_bytes)
    record_tags = {"trial", "clinical_trial", "clinicalstudy", "clinical_study", "study", "record", "trial_record"}
    candidates = [n for n in root.iter() if local_name(n.tag) in record_tags]
    if not candidates:
        candidates = list(root)
    found = {}
    for node in candidates:
        blob = " ".join(" ".join(node.itertext()).split())
        uid = field_text(node, {"primary_id", "primaryid", "registration_number", "registrationnumber", "trial_id", "trialid", "registry_id", "registryid"})
        if not uid:
            match = re.search(r"RBR-[A-Z0-9]+", blob, re.I)
            uid = match.group(0).upper() if match else ""
        title = field_text(node, {"brief_title", "brieftitle", "public_title", "publictitle", "scientific_title", "scientifictitle", "title"})
        if not uid or not title:
            continue
        summary = field_text(node, {"brief_summary", "briefsummary", "summary", "study_summary", "studysummary", "description", "objective", "objectives"})
        condition = field_text(node, {"condition", "health_condition", "healthcondition", "condition_studied", "conditionstudied"})
        intervention = field_text(node, {"intervention_name", "interventionname", "intervention", "treatment"})
        status = field_text(node, {"overall_status", "overallstatus", "recruitment_status", "recruitmentstatus", "status"})
        date_value = field_text(node, {"date_of_registration", "dateofregistration", "registration_date", "registrationdate", "date_assigned", "dateassigned", "study_start_date", "studystartdate"})
        results_text = field_text(node, {"results_summary", "resultssummary", "study_results", "studyresults", "results", "primary_results", "primaryresults"})
        country = field_text(node, {"country", "recruitment_country", "recruitmentcountry"}) or "Brazil"
        text_blob = " ".join([title, summary, condition, intervention])
        if not OBGYN.search(text_blob):
            continue
        uid = uid.strip()
        if uid in found and len(found[uid].get("abstractExcerpt", "")) >= len(summary):
            continue
        abstract = " ".join(x for x in [summary, "Condition: " + condition if condition else "", "Intervention: " + intervention if intervention else ""] if x)
        found[uid] = {
            "uid": uid, "year": date_value[:4] if date_value[:4].isdigit() else "",
            "level": "Registered Clinical Trial", "hasResults": bool(results_text),
            "title": title, "journal": "ReBEC (Brazil)", "authors": "Registry record",
            "country": country, "badges": [uid, status or "Registry record", "ReBEC / Brazil"],
            "outcomeHighlight": (results_text or summary)[:240] or "Registered protocol; no results are inferred.",
            "abstractExcerpt": " ".join(x for x in [abstract, "Results: " + results_text if results_text else ""] if x)[:3000] or title,
            "url": "https://ensaiosclinicos.gov.br/rg/" + uid,
            "source": "ReBEC (Brazil)",
        }
    return list(found.values())

def main():
    token = os.environ.get("REBEC_API_TOKEN", "").strip()
    if not token:
        print("ReBEC sync skipped: REBEC_API_TOKEN secret is not configured.")
        return 0
    try:
        status = json.loads(request(BASE + "/status", token, "application/json").decode("utf-8"))
        if status.get("status") != "ok":
            print("ReBEC status check did not confirm an active service; preserving existing feed.")
            return 0
        print("ReBEC status check passed; requesting one XML feed.")
        # The status endpoint does not consume the XML quota. A short wait protects
        # against an immediately preceding manual run of this workflow.
        time.sleep(62)
        xml_bytes = request(BASE + "/xml/all", token, "application/xml")
        records = parse_records(xml_bytes)
        path = "data/global_trials.json"
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        existing = payload.get("trials", [])
        by_uid = {item.get("uid"): item for item in existing if item.get("uid")}
        for item in records:
            by_uid[item["uid"]] = item
        payload["trials"] = list(by_uid.values())
        payload["count"] = len(payload["trials"])
        payload["updatedAt"] = datetime.now(timezone.utc).isoformat()
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        print("ReBEC sync completed: " + str(len(records)) + " reproductive registry records parsed.")
        return 0
    except urllib.error.HTTPError as exc:
        print("ReBEC sync HTTP error " + str(exc.code) + "; existing feed preserved.")
        return 0 if exc.code == 429 else 1
    except Exception as exc:
        print("ReBEC sync failed; existing feed preserved: " + type(exc).__name__)
        return 1

if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Low-volume nightly ISRCTN metadata search, using the approved public API."""
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

QUERY = '(pregnancy OR PCOS OR IVF OR infertility OR fertility OR endometriosis OR obstetric OR gynecology OR miscarriage OR preeclampsia OR sperm)'
URL = "https://www.isrctn.com/api/query/format/who?" + urllib.parse.urlencode({"q": QUERY, "limit": 100})
OBGYN = re.compile(r"pregnan|maternal|obstetric|gynecol|gynaecol|fertilit|infertilit|pcos|ivf|icsi|embryo|oocyte|ovarian|endometri|uterin|preeclamps|miscarriage|lactation|antenatal|prenatal|sperm|azoospermia", re.I)

def lname(tag):
    return tag.rsplit("}", 1)[-1].lower().replace("-", "_")

def text_for(node, names):
    names = set(names)
    for child in node.iter():
        if lname(child.tag) in names:
            value = " ".join(" ".join(child.itertext()).split())
            if value:
                return value
    return ""

def main():
    req = urllib.request.Request(URL, headers={
        "User-Agent": "Meditrue360-ISRCTN-Registry-Search/1.0",
        "Accept": "application/xml",
    })
    with urllib.request.urlopen(req, timeout=120) as response:
        root = ET.fromstring(response.read())
    tags = {"trial", "study", "record", "clinical_trial", "clinicalstudy"}
    candidates = [n for n in root.iter() if lname(n.tag) in tags] or list(root)
    records = {}
    for node in candidates:
        blob = " ".join(" ".join(node.itertext()).split())
        uid = text_for(node, {"isrctn", "isrctn_number", "registration_number", "trial_id", "trialid"})
        if not uid:
            m = re.search(r"ISRCTN\d{8}", blob, re.I)
            uid = m.group(0).upper() if m else ""
        title = text_for(node, {"public_title", "publictitle", "scientific_title", "scientifictitle", "title"})
        if not uid or not title:
            continue
        summary = text_for(node, {"study_objective", "studyobjective", "objective", "objectives", "condition", "condition_studied", "conditionstudied", "health_condition", "healthcondition"})
        intervention = text_for(node, {"intervention", "intervention_name", "interventionname", "treatment"})
        status = text_for(node, {"overall_status", "overallstatus", "recruitment_status", "recruitmentstatus", "status"})
        date_value = text_for(node, {"date_registered", "dateregistered", "date_of_registration", "dateofregistration", "registration_date", "registrationdate", "date_assigned", "dateassigned"})
        results_text = text_for(node, {"results_summary", "resultssummary", "results", "results_publication", "resultspublication"})
        combined = " ".join([title, summary, intervention])
        if not OBGYN.search(combined):
            continue
        uid = uid if uid.upper().startswith("ISRCTN") else "ISRCTN" + uid
        records[uid] = {
            "uid": uid, "year": date_value[:4] if date_value[:4].isdigit() else "",
            "level": "Registered Clinical Trial", "hasResults": bool(results_text),
            "title": title, "journal": "ISRCTN Registry", "authors": "Registry record",
            "country": "Global", "badges": [uid, status or "Registry record", "ISRCTN / Global"],
            "outcomeHighlight": (results_text or summary)[:240] or "Registered protocol; no results are inferred.",
            "abstractExcerpt": " ".join(x for x in [summary, "Intervention: " + intervention if intervention else "", "Results: " + results_text if results_text else ""] if x)[:3000] or title,
            "url": "https://www.isrctn.com/" + uid, "source": "ISRCTN Registry",
        }
    path = "data/global_trials.json"
    with open(path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    by_uid = {item.get("uid"): item for item in payload.get("trials", []) if item.get("uid")}
    by_uid.update(records)
    payload["trials"] = list(by_uid.values())
    payload["count"] = len(payload["trials"])
    payload["updatedAt"] = datetime.now(timezone.utc).isoformat()
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    print("ISRCTN sync completed: " + str(len(records)) + " reproductive metadata records.")
if __name__ == "__main__":
    main()

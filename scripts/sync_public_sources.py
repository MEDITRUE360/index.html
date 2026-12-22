#!/usr/bin/env python3
"""Paginated nightly discovery for reproductive-health trials and publications.

Sources are kept distinct: ClinicalTrials.gov registry records, Europe PMC
publication records, ReBEC registry records and ISRCTN registry records.
No source is described as WHO ICTRP unless the record itself proves that origin.
"""
import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

DATA = "data/global_trials.json"
UA = "Meditrue360-ReproductiveEvidence/1.0 (public API client)"
MAX_PAGES_PER_QUERY = 5
PAGE_SIZE = 1000
REPRODUCTIVE = re.compile(
    r"pregnan|maternal|obstetric|gynecol|gynaecol|fertilit|infertilit|"
    r"pcos|polycystic|ivf|icsi|embryo|oocyte|ovarian|endometri|uterin|"
    r"preeclamps|miscarriage|lactation|antenatal|prenatal|postpartum|"
    r"sperm|azoospermia|male factor|reproductive", re.I
)

# Wide condition coverage plus common reproductive interventions. Keep each
# query focused enough that relevant records are not buried by broad searches.
CTG_QUERIES = [
    ("cond", "Pregnancy"), ("cond", "Infertility"), ("cond", "Polycystic Ovary Syndrome"),
    ("cond", "Endometriosis"), ("cond", "Pre-eclampsia"), ("cond", "Pregnancy Complications"),
    ("cond", "Reproductive Techniques"), ("cond", "Female Infertility"),
    ("cond", "Male Infertility"), ("cond", "Miscarriage"), ("cond", "Gestational Diabetes"),
    ("cond", "Preterm Birth"), ("term", "IVF OR in vitro fertilization"),
    ("term", "ICSI OR intracytoplasmic sperm injection"), ("term", "ovulation induction"),
    ("term", "embryo transfer"), ("term", "oocyte OR ovarian stimulation"),
    ("term", "sperm OR semen OR male factor infertility"),
    ("term", "luteal support OR progesterone pregnancy"),
    ("term", "antenatal OR prenatal OR postpartum"),
    ("term", "myo-inositol OR D-chiro-inositol"),
    ("term", "coenzyme Q10 OR ubiquinol OR ubiquinone"),
    ("term", "PQQ OR pyrroloquinoline quinone"),
    ("term", "Quatrefolic OR 5-MTHF OR methylfolate"),
    ("term", "Lactobacillus reuteri OR probiotic pregnancy"),
    ("term", "L-arginine OR L-citrulline pregnancy"),
    ("term", "DHA OR choline OR riboflavin pregnancy"),
    ("term", "magnesium OR vitamin D pregnancy"),
    ("term", "quercetin OR NAC reproductive OR fertility"),
]
EPMC_TERMS = [
    'TITLE_ABS:(pregnancy OR pregnant OR maternal OR obstetric OR antenatal OR prenatal)',
    'TITLE_ABS:(infertility OR fertility OR IVF OR ICSI OR "embryo transfer" OR oocyte)',
    'TITLE_ABS:(PCOS OR "polycystic ovary syndrome" OR endometriosis OR ovulation)',
    'TITLE_ABS:("male infertility" OR sperm OR semen OR azoospermia)',
    'TITLE_ABS:("gestational diabetes" OR preeclampsia OR miscarriage OR preterm)',
    'TITLE_ABS:("myo-inositol" OR "D-chiro-inositol" OR "coenzyme Q10" OR ubiquinol)',
    'TITLE_ABS:(PQQ OR pyrroloquinoline OR Quatrefolic OR methylfolate OR 5-MTHF)',
    'TITLE_ABS:("Lactobacillus reuteri" OR probiotic pregnancy OR microbiome pregnancy)',
    'TITLE_ABS:("L-arginine" OR "L-citrulline" OR DHA OR choline pregnancy)',
    'TITLE_ABS:(riboflavin OR magnesium OR "vitamin D" pregnancy)',
    'TITLE_ABS:(quercetin OR NAC OR antioxidant fertility OR reproductive)',
]

def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as response:
        return json.loads(response.read().decode("utf-8"))

def get_ctg():
    out = {}
    page_calls = 0
    for field, term in CTG_QUERIES:
        token = None
        for _ in range(MAX_PAGES_PER_QUERY):
            params = {f"query.{field}": term, "pageSize": str(PAGE_SIZE), "countTotal": "true"}
            if token:
                params["pageToken"] = token
            url = "https://clinicaltrials.gov/api/v2/studies?" + urllib.parse.urlencode(params)
            try:
                data = get_json(url)
            except Exception as exc:
                print(f"ClinicalTrials.gov query failed ({field}={term}): {type(exc).__name__}")
                break
            page_calls += 1
            for study in data.get("studies", []):
                p = study.get("protocolSection", {})
                ident = p.get("identificationModule", {})
                uid = ident.get("nctId")
                title = ident.get("briefTitle") or ident.get("officialTitle")
                if not uid or not title:
                    continue
                conds = p.get("conditionsModule", {}).get("conditions", [])
                summary = p.get("descriptionModule", {}).get("briefSummary", "")
                interventions = p.get("armsInterventionsModule", {}).get("interventions", [])
                intr = "; ".join(x.get("name", "") for x in interventions if x.get("name"))
                searchable = " ".join([title, summary, " ".join(conds), intr])
                if not REPRODUCTIVE.search(searchable):
                    continue
                status = p.get("statusModule", {})
                locs = p.get("contactsLocationsModule", {}).get("locations", [])
                countries = sorted({x.get("country", "") for x in locs if x.get("country")})
                results = study.get("resultsSection")
                out[uid] = {
                    "uid": uid,
                    "year": (status.get("studyFirstPostDateStruct", {}).get("date") or status.get("studyFirstSubmitDate") or "")[:4],
                    "level": "Clinical trial registry record",
                    "hasResults": bool(study.get("hasResults")),
                    "title": title,
                    "journal": "ClinicalTrials.gov",
                    "authors": p.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {}).get("name", "Registry record"),
                    "country": ", ".join(countries) or "Not reported",
                    "badges": [uid, status.get("overallStatus", "Status not reported").replace("_", " ")],
                    "outcomeHighlight": summary[:240] or "Registry protocol; no results text supplied in this record.",
                    "abstractExcerpt": " ".join([summary, "Conditions: " + "; ".join(conds) if conds else "", "Interventions: " + intr if intr else ""]).strip()[:5000],
                    "url": "https://clinicaltrials.gov/study/" + uid,
                    "source": "ClinicalTrials.gov",
                }
            token = data.get("nextPageToken")
            if not token:
                break
            time.sleep(0.15)
    print(f"ClinicalTrials.gov: {len(out)} unique relevant records; {page_calls} pages requested.")
    return out

def get_epmc():
    out = {}
    page_calls = 0
    for query in EPMC_TERMS:
        cursor = "*"
        for _ in range(MAX_PAGES_PER_QUERY):
            params = {
                "query": query,
                "format": "json",
                "resultType": "core",
                "pageSize": str(PAGE_SIZE),
                "cursorMark": cursor,
                "synonym": "true",
                "sort": "FIRST_PDATE_D desc",
            }
            url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(params)
            try:
                data = get_json(url)
            except Exception as exc:
                print(f"Europe PMC query failed ({query[:70]}): {type(exc).__name__}")
                break
            page_calls += 1
            for art in data.get("resultList", {}).get("result", []):
                uid = art.get("pmcid") or ("PMID-" + str(art.get("pmid") or art.get("id") or ""))
                title = art.get("title")
                if not uid or uid == "PMID-" or not title:
                    continue
                abstract = re.sub(r"<[^>]+>", " ", art.get("abstractText") or "")
                abstract = re.sub(r"\s+", " ", abstract).strip()
                searchable = " ".join([title, abstract])
                if not REPRODUCTIVE.search(searchable):
                    continue
                out[uid] = {
                    "uid": uid,
                    "year": str(art.get("pubYear") or ""),
                    "level": "Published research record",
                    "hasResults": False,
                    "title": title,
                    "journal": art.get("journalTitle") or "Europe PMC indexed publication",
                    "authors": art.get("authorString") or "Publication record",
                    "country": "Not consistently indexed",
                    "badges": ["Europe PMC", "Published literature", str(art.get("pubYear") or "")],
                    "outcomeHighlight": abstract[:240] or "Publication record; inspect the source article for findings.",
                    "abstractExcerpt": abstract[:5000] or title,
                    "url": "https://europepmc.org/article/" + str(art.get("source") or "MED") + "/" + str(art.get("id") or uid),
                    "source": "Europe PMC publication",
                }
            next_cursor = data.get("nextCursorMark")
            if not next_cursor or next_cursor == cursor:
                break
            cursor = next_cursor
            time.sleep(0.12)
    print(f"Europe PMC: {len(out)} unique reproductive publications; {page_calls} pages requested.")
    return out

def main():
    ctg = get_ctg()
    epmc = get_epmc()
    merged = {}
    try:
        with open(DATA, encoding="utf-8") as f:
            previous = json.load(f)
        for item in previous.get("trials", []):
            uid = item.get("uid")
            if uid:
                merged[uid] = item
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    merged.update(epmc)
    merged.update(ctg)
    records = list(merged.values())
    records.sort(key=lambda x: (x.get("year") or "", x.get("uid") or ""), reverse=True)
    payload = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "count": len(records),
        "trials": records,
        "sourceCounts": {
            "ClinicalTrials.gov": sum(x.get("source") == "ClinicalTrials.gov" for x in records),
            "Europe PMC publication": sum(x.get("source") == "Europe PMC publication" for x in records),
            "ReBEC": sum("ReBEC" in (x.get("source") or "") for x in records),
            "ISRCTN": sum("ISRCTN" in (x.get("source") or "") for x in records),
        },
    }
    with open(DATA, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print("Merged database now contains " + str(len(records)) + " unique records.")
    print("Source counts: " + json.dumps(payload["sourceCounts"], ensure_ascii=False))

if __name__ == "__main__":
    main()

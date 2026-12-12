import json
import os
import urllib.request
import urllib.parse
from datetime import datetime, timezone

os.makedirs("data", exist_ok=True)

def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "MEDITRUE360-SyncBot/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))

def sync_trials():
    trials = []
    seen_ids = set()

    pmc_query = urllib.parse.quote(
        '(Gynecology OR Obstetrics OR PCOS OR Endometriosis OR Pregnancy OR Infertility) AND (CTRI OR ISRCTN OR ACTRN OR EUCTR)'
    )
    pmc_url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query={pmc_query}&resultType=lite&sort=FIRST_PDATE_D%20desc&pageSize=50&format=json"

    try:
        pmc_data = fetch_json(pmc_url)
        for item in pmc_data.get("resultList", {}).get("result", []):
            title = item.get("title", "")
            reg = "WHO / International"
            reg_id = item.get("id", "")
            for prefix, label in [("CTRI/", "CTRI (India)"), ("ISRCTN", "ISRCTN (UK/Global)"), ("ACTRN", "ANZCTR (Aus/NZ)"), ("EUCTR", "EU Clinical Trials")]:
                if prefix in title:
                    reg = label
                    start = title.find(prefix)
                    reg_id = title[start:start+22].split()[0].strip(".,;)")
                    break

            if reg_id not in seen_ids:
                seen_ids.add(reg_id)
                trials.append({
                    "id": reg_id,
                    "registry": reg,
                    "title": title,
                    "condition": "Obstetrics & Gynecology",
                    "country": "India" if "CTRI" in reg else "Global",
                    "updated": item.get("firstPublicationDate", ""),
                    "url": f"https://europepmc.org/article/{item.get('source', 'MED')}/{item.get('id')}"
                })
    except Exception as e:
        print("PMC registry sync warning:", e)

    ct_query = urllib.parse.quote("Gynecology OR Obstetrics OR PCOS OR Endometriosis OR Pregnancy")
    ct_url = f"https://clinicaltrials.gov/api/v2/studies?query.cond={ct_query}&query.locn=India&sort=LastUpdatePostDate:desc&pageSize=30"

    try:
        ct_data = fetch_json(ct_url)
        for s in ct_data.get("studies", []):
            p = s.get("protocolSection", {})
            nct = p.get("identificationModule", {}).get("nctId", "")
            if nct and nct not in seen_ids:
                seen_ids.add(nct)
                trials.append({
                    "id": nct,
                    "registry": "ClinicalTrials.gov (India Site)",
                    "title": p.get("identificationModule", {}).get("briefTitle", ""),
                    "condition": ", ".join(p.get("conditionsModule", {}).get("conditions", [])[:2]),
                    "country": "India",
                    "updated": p.get("statusModule", {}).get("lastUpdatePostDateStruct", {}).get("date", ""),
                    "url": f"https://clinicaltrials.gov/study/{nct}"
                })
    except Exception as e:
        print("ClinicalTrials India sync warning:", e)

    output = {
        "last_updated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "total_indexed": len(trials),
        "trials": trials
    }

    with open("data/global_trials.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"Successfully synced {len(trials)} global/India OB/GYN trials.")

if __name__ == "__main__":
    sync_trials()

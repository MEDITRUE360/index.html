import json
import os
import re
import urllib.request
import urllib.parse
from datetime import datetime, timezone

os.makedirs("data", exist_ok=True)

def fetch_json(url):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Meditrue360-GlobalHarvest/2.0",
            "Cache-Control": "no-cache"
        }
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))

REGISTRY_PATTERNS = [
    (r"CTRI/\d{4}/\d+/\d+", "CTRI (India)", "India"),
    (r"ChiCTR\d+", "ChiCTR (China)", "China"),
    (r"ACTRN\d+", "ANZCTR (Australia/NZ)", "Australia / NZ"),
    (r"ISRCTN\d+", "ISRCTN (UK/Global)", "UK / Global"),
    (r"EUCTR\d{4}-\d+-\d+", "EU-CTR (Europe)", "Europe"),
    (r"jRCT\w+", "jRCT (Japan)", "Japan"),
    (r"UMIN\d+", "UMIN-CTR (Japan)", "Japan"),
    (r"KCT\d+", "CRiS (South Korea)", "South Korea"),
    (r"IRCT\d+\w*", "IRCT (Iran)", "Iran"),
    (r"DRKS\d+", "DRKS (Germany)", "Germany"),
    (r"PACTR\d+", "PACTR (Pan-African)", "Africa"),
    (r"RBR-\w+", "ReBEC (Brazil)", "Brazil"),
    (r"TCTR\d+", "TCTR (Thailand)", "Thailand"),
    (r"SLCTR/\d+/\d+", "SLCTR (Sri Lanka)", "Sri Lanka"),
]

def sync_all_world_registries():
    trials = []
    seen_ids = set()

    # 1. Harvest Worldwide National Registries (China, Australia, India, Japan, Korea, Europe, Africa, Brazil) via Europe PMC Full-Text/Abstract Index
    world_query = urllib.parse.quote(
        '(Gynecology OR Obstetrics OR PCOS OR Endometriosis OR IVF OR Infertility OR Pregnancy OR Preeclampsia) AND '
        '(CTRI OR ChiCTR OR ACTRN OR ISRCTN OR EUCTR OR jRCT OR UMIN OR KCT OR IRCT OR DRKS OR PACTR OR RBR OR TCTR)'
    )
    pmc_url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query={world_query}&resultType=core&sort=FIRST_PDATE_D%20desc&pageSize=100&format=json"

    try:
        pmc_data = fetch_json(pmc_url)
        for item in pmc_data.get("resultList", {}).get("result", []):
            title = item.get("title", "")
            abstract = (item.get("abstractText") or "")
            blob = f"{title} {abstract}"

            reg_label = "WHO ICTRP / Global"
            country = "Global"
            reg_id = f"PMC-{item.get('id', '')}"

            for pattern, label, ctry in REGISTRY_PATTERNS:
                m = re.search(pattern, blob, re.IGNORECASE)
                if m:
                    reg_id = m.group(0).upper()
                    reg_label = label
                    country = ctry
                    break

            if reg_id not in seen_ids:
                seen_ids.add(reg_id)
                clean_abs = re.sub(r"<[^>]+>", " ", abstract).strip()
                trials.append({
                    "uid": reg_id,
                    "year": str(item.get("pubYear") or "2026"),
                    "level": "Global Registry Trial",
                    "badges": [reg_label, country, "Published"],
                    "title": title,
                    "journal": item.get("journalTitle") or reg_label,
                    "authors": (item.get("authorString") or "International Investigators").split(",")[0] + " et al.",
                    "outcomeHighlight": clean_abs[:210] + "..." if len(clean_abs) > 210 else (clean_abs or f"Registered under {reg_label} ({country})."),
                    "abstractExcerpt": clean_abs[:600] if clean_abs else f"Worldwide clinical study indexed from {reg_label}.",
                    "url": f"https://europepmc.org/article/{item.get('source', 'MED')}/{item.get('id')}",
                    "country": country,
                    "source": reg_label
                })
    except Exception as e:
        print("World registry sync warning:", e)

    # 2. Harvest Latest Multi-Country ClinicalTrials.gov Studies (India, China, Australia, Europe, US, Global)
    ct_query = urllib.parse.quote("Gynecology OR Obstetrics OR PCOS OR Endometriosis OR IVF OR Pregnancy")
    ct_url = f"https://clinicaltrials.gov/api/v2/studies?query.cond={ct_query}&sort=LastUpdatePostDate:desc&pageSize=80"

    try:
        ct_data = fetch_json(ct_url)
        for s in ct_data.get("studies", []):
            p = s.get("protocolSection", {})
            nct = p.get("identificationModule", {}).get("nctId", "")
            if not nct or nct in seen_ids:
                continue
            seen_ids.add(nct)

            status = p.get("statusModule", {}).get("overallStatus", "RECRUITING").replace("_", " ")
            phases = ", ".join(p.get("designModule", {}).get("phases", []))
            locs = p.get("contactsLocationsModule", {}).get("locations", [])
            countries = list(dict.fromkeys([l.get("country", "") for l in locs if l.get("country")]))
            country_str = ", ".join(countries[:3]) if countries else "Global"
            yr = (p.get("statusModule", {}).get("lastUpdatePostDateStruct", {}).get("date") or "2026")[:4]
            sponsor = p.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {}).get("name", "Clinical Sponsor")
            primary = (p.get("outcomesModule", {}).get("primaryOutcomes") or [{}])[0].get("measure", "Primary clinical efficacy & safety")
            summary = p.get("descriptionModule", {}).get("briefSummary", "")

            badges = [nct, status, country_str]
            if "India" in countries:
                badges.append("India Cohort")

            trials.append({
                "uid": nct,
                "year": yr,
                "level": phases.replace("PHASE", "Phase ") + " Trial" if phases else "Clinical Registry Trial",
                "badges": badges,
                "title": p.get("identificationModule", {}).get("briefTitle", ""),
                "journal": f"ClinicalTrials.gov ({country_str})",
                "authors": sponsor,
                "outcomeHighlight": f"Primary Endpoint: {primary}",
                "abstractExcerpt": summary[:600] if summary else "Full protocol available on ClinicalTrials.gov.",
                "url": f"https://clinicaltrials.gov/study/{nct}",
                "country": country_str,
                "source": "ClinicalTrials.gov"
            })
    except Exception as e:
        print("ClinicalTrials sync warning:", e)

    output = {
        "last_updated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "total_indexed": len(trials),
        "trials": trials
    }

    with open("data/global_trials.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"Indexed {len(trials)} worldwide OB/GYN trials.")

if __name__ == "__main__":
    sync_all_world_registries()

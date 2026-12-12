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
            "User-Agent": "Meditrue360-GlobalHarvest/3.0",
            "Cache-Control": "no-cache"
        }
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))

OBGYN_GUARD = re.compile(
    r"(gynecolog|obstetric|pregnan|pcos|polycystic ovary|endometrios|infertilit|ivf|icsi|art\b|"
    r"preeclampsia|gestational|placenta|ovarian|uterin|cervical|endometri|luteal|miscarriage|"
    r"preterm|fetal|maternal|folate|lactoferrin|myo-inositol|dydrogesterone|progesterone|menopaus|fibroid)",
    re.IGNORECASE
)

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
]

def extract_stats_and_takeaway(abstract):
    clean = re.sub(r"<[^>]+>", " ", abstract or "").strip()
    clean = re.sub(r"\s+", " ", clean)
    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', clean) if len(s.strip()) > 25]

    stat_sentences = [s for s in sentences if re.search(r"(p\s*[<>=]\s*0\.\d+|95%\s*CI|OR\s*=|RR\s*=|SMD\s*=|significantly|mg/day|mcg)", s, re.I)]
    stats_text = " ".join(stat_sentences[:2])[:230] if stat_sentences else (sentences[1] if len(sentences) > 1 else clean[:220])

    conc_match = re.search(r"(?:Conclusions?|Takeaway|Summary)[:\s]+(.+)", clean, re.I)
    if conc_match:
        takeaway = conc_match.group(1)[:230]
    else:
        takeaway = sentences[-1][:230] if sentences else clean[:220]

    return stats_text, takeaway, clean

def sync_all_world_registries():
    trials = []
    seen_ids = set()

    world_query = urllib.parse.quote(
        '(TITLE:"PCOS" OR TITLE:"Pregnancy" OR TITLE:"IVF" OR TITLE:"Endometriosis" OR TITLE:"Infertility" OR TITLE:"Preeclampsia" OR TITLE:"Gynecology" OR TITLE:"Obstetrics") '
        'AND (CTRI OR ChiCTR OR ACTRN OR ISRCTN OR EUCTR OR jRCT OR KCT OR IRCT OR "Randomized" OR "Meta-Analysis")'
    )
    pmc_url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query={world_query}&resultType=core&sort=FIRST_PDATE_D%20desc&pageSize=80&format=json"

    try:
        pmc_data = fetch_json(pmc_url)
        for item in pmc_data.get("resultList", {}).get("result", []):
            title = item.get("title", "")
            abstract = item.get("abstractText") or ""
            if not abstract or not OBGYN_GUARD.search(f"{title} {abstract}"):
                continue

            blob = f"{title} {abstract}"
            reg_label = "PubMed / PMC"
            country = "Global"
            raw_id = str(item.get("id", ""))
            reg_id = raw_id if raw_id.startswith("PMC") else f"PMID-{raw_id}"

            for pattern, label, ctry in REGISTRY_PATTERNS:
                m = re.search(pattern, blob, re.IGNORECASE)
                if m:
                    reg_id = m.group(0).upper()
                    reg_label = label
                    country = ctry
                    break

            if reg_id in seen_ids:
                continue
            seen_ids.add(reg_id)

            stats_text, takeaway, clean_abs = extract_stats_and_takeaway(abstract)
            pub_types = " ".join(item.get("pubTypeList", {}).get("pubType", []))
            level = "Level 1A • Meta-Analysis" if re.search(r"Meta-Analysis|Systematic", f"{pub_types} {title}", re.I) else (
                "Level 1B • RCT" if re.search(r"Randomized", f"{pub_types} {title}", re.I) else "Clinical Study"
            )

            trials.append({
                "uid": reg_id,
                "pmid": item.get("pmid", ""),
                "year": str(item.get("pubYear") or "2026"),
                "level": level,
                "cohortDesign": "Published Systematic Cohort" if "1A" in level else "Clinical Trial Cohort",
                "badges": [reg_label, country, "Published"],
                "title": title,
                "journal": item.get("journalTitle") or reg_label,
                "authors": (item.get("authorString") or "Research Group").split(",")[0] + " et al.",
                "statEndpoints": stats_text,
                "outcomeHighlight": takeaway,
                "abstractExcerpt": clean_abs[:650],
                "url": f"https://europepmc.org/article/{item.get('source', 'MED')}/{item.get('id')}",
                "country": country,
                "source": reg_label
            })
    except Exception as e:
        print("PMC sync warning:", e)

    ct_query = urllib.parse.quote("PCOS OR Pregnancy OR IVF OR Endometriosis OR Infertility OR Preeclampsia")
    ct_url = f"https://clinicaltrials.gov/api/v2/studies?query.cond={ct_query}&sort=LastUpdatePostDate:desc&pageSize=60"

    try:
        ct_data = fetch_json(ct_url)
        for s in ct_data.get("studies", []):
            p = s.get("protocolSection", {})
            nct = p.get("identificationModule", {}).get("nctId", "")
            title = p.get("identificationModule", {}).get("briefTitle", "")
            if not nct or nct in seen_ids or not OBGYN_GUARD.search(title):
                continue
            seen_ids.add(nct)

            status = p.get("statusModule", {}).get("overallStatus", "RECRUITING").replace("_", " ")
            phases = ", ".join(p.get("designModule", {}).get("phases", []))
            enrollment = p.get("designModule", {}).get("enrollmentInfo", {}).get("count", "")
            locs = p.get("contactsLocationsModule", {}).get("locations", [])
            countries = list(dict.fromkeys([l.get("country", "") for l in locs if l.get("country")]))
            country_str = ", ".join(countries[:3]) if countries else "Global"
            yr = (p.get("statusModule", {}).get("lastUpdatePostDateStruct", {}).get("date") or "2026")[:4]
            sponsor = p.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {}).get("name", "Clinical Sponsor")
            primary = (p.get("outcomesModule", {}).get("primaryOutcomes") or [{}])[0]
            primary_measure = primary.get("measure", "Primary clinical efficacy & safety")
            timeframe = primary.get("timeFrame", "")
            summary = p.get("descriptionModule", {}).get("briefSummary", "")

            trials.append({
                "uid": nct,
                "pmid": "",
                "year": yr,
                "level": phases.replace("PHASE", "Phase ") + " Trial" if phases else "Clinical Registry Trial",
                "cohortDesign": f"Target Enrollment: N = {enrollment} ({status})" if enrollment else status,
                "badges": [nct, status, country_str],
                "title": title,
                "journal": f"ClinicalTrials.gov ({country_str})",
                "authors": sponsor,
                "statEndpoints": f"Primary Endpoint: {primary_measure}" + (f" ({timeframe})" if timeframe else ""),
                "outcomeHighlight": summary[:230] if summary else primary_measure,
                "abstractExcerpt": summary[:650] if summary else "Full protocol details on ClinicalTrials.gov.",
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

    print(f"Indexed {len(trials)} strictly OB/GYN worldwide trials.")

if __name__ == "__main__":
    sync_all_world_registries()

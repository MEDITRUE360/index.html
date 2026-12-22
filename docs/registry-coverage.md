# Meditrue 360 trial-source coverage

Last reviewed: 22 December 2026

This file distinguishes live search services from registry feeds and registry names detected in indexed records. A registry identifier appearing in an article is **not** proof of a direct registry API connection.

## Live search in the Clinical Evidence Desk

| Service | What it provides | Connection |
|---|---|---|
| ClinicalTrials.gov API v2 | Trial registry records, status, interventions and posted results | Live API search |
| Europe PMC | Biomedical publications, abstracts and some registry-linked publications | Live literature API; not a direct connection to every registry |
| OpenAlex | Scholarly works and abstracts where available | Live scholarly-index API |

## Nightly registry metadata feeds

| Registry | Connection | Notes |
|---|---|---|
| ReBEC (Brazil) | Configured direct authenticated XML feed (first post-merge run must verify the XML schema) | Uses the existing `REBEC_API_TOKEN` GitHub secret. One XML request per token per 60 seconds; workflow is serialized and makes one XML request. No credential is stored in source code. |
| ISRCTN | Configured direct public query API (first post-merge run must verify the returned XML schema) | One low-volume sequential nightly query; selected metadata and original ISRCTN record links are retained. |

The nightly feed contains metadata, not necessarily trial results. A registered study is not labelled as having posted results unless the source record explicitly contains results content.

## Not yet verified as direct integrations

- CTRI (India), ChiCTR (China), ANZCTR (Australia/New Zealand), jRCT and UMIN (Japan), CRiS (South Korea), IRCT (Iran), PACTR (Africa), TCTR, SLCTR, DRKS and other national registries.
- Some records from these registries may be discoverable through Europe PMC or other indexed publications, but that is indirect discovery.
- WHO ICTRP web-service access remains subject to its application/partner process. The portal must not label this as a live WHO connection until access is granted and tested.
- DRKS has requested clarification about institutional status and a website. A reply has been sent; direct access is not yet established.

## Search and evidence limitations

- Ingredient aliases improve recall but cannot guarantee that a source indexed every spelling, salt, brand name, strain or study.
- Registry metadata and published results are different evidence types. The portal must keep these distinct.
- Search results are restricted to the reproductive-health scope. A trial may be missed if its record contains no detectable reproductive-health context.
- The source-status panel reports which live APIs responded to a particular search. It is not a global registry count and does not imply every national registry was queried.
- Source availability, API terms, rate limits and permission must be respected. No scraping or bypassing access restrictions is used.

## Expanded nightly collection (22 December 2026)

The nightly collector now runs multiple reproductive-health condition and intervention searches instead of a single 100-record query.

- ClinicalTrials.gov: paginates using the API's `nextPageToken`, with a maximum of five pages per query and up to 1,000 records per page. The collector runs separate searches for pregnancy, infertility, PCOS, endometriosis, obstetric complications, IVF/ICSI, embryo transfer, male-factor fertility and selected ingredient/intervention terms.
- Europe PMC: paginates using `nextCursorMark`, with a maximum of five pages per query and up to 1,000 records per page. Synonym expansion is enabled. It separately searches reproductive conditions and selected ingredients/compounds.
- Live doctor search: page sizes have been increased for the connected live sources (Europe PMC 100; ClinicalTrials.gov 100; OpenAlex 50) to return more relevant records in one search response.
- Existing records are retained and merged by source identifier. The feed is sorted by year and identifier.
- Europe PMC publications are labelled as published research records, not as registry entries, and are not automatically labelled as having trial results.
- ClinicalTrials.gov posted-results status is taken from the API's explicit `hasResults` flag.

This increases recall and the number of records collected; it does not guarantee every global trial, every spelling of every compound, or direct coverage of every national registry. A five-page cap is intentional to keep nightly API use bounded. The next run must be inspected for actual counts, duplicates, source mix, and parser correctness before calling the expansion verified.


import csv
import json
import re
from pathlib import Path
from collections import defaultdict
from urllib.parse import urlparse

BASE = Path(__file__).resolve().parent

INPUTS = {
    "APIFY": "apify_berta_employees.json",
    "XRAY_GENERAL": "linkedin_xray.json",
    "XRAY_BUYERS": "berta_buyers.json",
    "XRAY_TARGETED": "berta_targeted.json",
}

COMPANY_PATTERNS = [
    r"\bberta\s+group\b",
    r"\bberta\s+group\s+of\s+companies\b",
]

FORMER_PATTERNS = [
    r"\bformer\b",
    r"\bpreviously\b",
    r"\bworked\s+at\b",
    r"\buntil\s+(?:march|april|may|june|july|august|"
    r"september|october|november|december|january|february)\b",
    r"\b(?:19|20)\d{2}\s*[-–]\s*(?:19|20)\d{2}\b",
]

ROLE_KEYWORDS = [
    "procurement",
    "purchasing",
    "buyer",
    "sourcing",
    "supply chain",
    "import",
    "category manager",
    "logistics",
    "raw materials",
    "purchase",
]

FIELDS = [
    "company_target",
    "person_name",
    "headline",
    "location",
    "linkedin_url",
    "company_evidence",
    "affiliation_status",
    "employment_verification",
    "role_relevance_score",
    "matched_role_keywords",
    "sources",
    "source_count",
    "email",
    "email_verification_status",
    "review_status",
]


def normalize_url(url):
    if not url:
        return ""

    parsed = urlparse(url.strip())
    parts = [p for p in parsed.path.split("/") if p]

    if len(parts) >= 3 and parts[-1].lower() in {
        "en", "uk", "de", "fr", "pl", "ru"
    }:
        parts.pop()

    if len(parts) < 2 or parts[0].lower() != "in":
        return ""

    return "https://www.linkedin.com/" + "/".join(parts).lower()


def load_inputs():
    profiles = defaultdict(list)

    for source, filename in INPUTS.items():
        path = BASE / filename

        with path.open(encoding="utf-8") as f:
            data = json.load(f)

        records = data if isinstance(data, list) else data.get("results", [])

        for record in records:
            url = (
                record.get("profileUrl")
                if source == "APIFY"
                else record.get("url")
            )

            canonical = normalize_url(url)

            if canonical:
                profiles[canonical].append({
                    "source": source,
                    "record": record,
                    "original_url": url,
                })

    return profiles


def get_text(record, source):
    if source == "APIFY":
        return " ".join([
            str(record.get("companyName", "")),
            str(record.get("currentCompany", "")),
            str(record.get("headline", "")),
            str(record.get("about", "")),
        ])

    return " ".join([
        str(record.get("title", "")),
        str(record.get("content", "")),
    ])


def company_evidence(entries):
    texts = []

    for entry in entries:
        texts.append(get_text(entry["record"], entry["source"]))

    combined = " ".join(texts)
    lower = combined.lower()

    matches = []
    for pattern in COMPANY_PATTERNS:
        if re.search(pattern, lower, re.I):
            matches.append(pattern)

    return combined, bool(matches)


def role_score(name, headline, evidence):
    combined = f"{name} {headline} {evidence}".lower()

    matched = [
        keyword for keyword in ROLE_KEYWORDS
        if keyword in combined
    ]

    score = min(100, len(matched) * 15)

    if re.search(r"\b(head of|director|manager|chief)\b", combined):
        score = min(100, score + 15)

    return score, matched


def choose_name(entries):
    for entry in entries:
        record = entry["record"]

        if entry["source"] == "APIFY":
            name = record.get("fullName", "").strip()
            if name:
                return name

    for entry in entries:
        title = entry["record"].get("title", "")
        title = re.sub(r"\s*\|\s*LinkedIn\s*$", "", title, flags=re.I)

        # Remove common separator suffixes after the person's name.
        name = re.split(r"\s+[–—]\s+|\s+-\s+", title)[0].strip()

        if name:
            return name

    return ""


def choose_headline(entries):
    for entry in entries:
        record = entry["record"]

        if entry["source"] == "APIFY":
            if record.get("headline"):
                return record["headline"]

    for entry in entries:
        title = entry["record"].get("title", "")
        title = re.sub(r"\s*\|\s*LinkedIn\s*$", "", title, flags=re.I)
        parts = re.split(r"\s+[–—]\s+|\s+-\s+", title, maxsplit=1)

        if len(parts) > 1:
            return parts[1].strip()

    return ""


def classify_affiliation(entries, evidence, has_company_mention):
    apify_verified = any(
        e["source"] == "APIFY"
        and e["record"].get("verified") is True
        and str(e["record"].get("currentCompany", "")).strip().lower()
            == "berta group"
        for e in entries
    )

    if apify_verified:
        return (
            "CURRENT_VERIFIED",
            "APIFY_VERIFIED_CURRENT_COMPANY",
        )

    if not has_company_mention:
        return "UNRELATED", "NOT_ESTABLISHED"

    lower = evidence.lower()

    if any(re.search(pattern, lower, re.I) for pattern in FORMER_PATTERNS):
        return "FORMER_EMPLOYEE", "PUBLIC_SNIPPET_INDICATES_PAST"

    # A specific BERTA Group reference is not proof of current employment.
    # Keep it in a review queue until independently checked.
    return "NEEDS_REVIEW", "PUBLIC_SNIPPET_UNCONFIRMED"


def main():
    profiles = load_inputs()
    master = []
    evidence_archive = []

    for url, entries in sorted(profiles.items()):
        name = choose_name(entries)
        headline = choose_headline(entries)

        combined_text, has_company = company_evidence(entries)

        affiliation, verification = classify_affiliation(
            entries, combined_text, has_company
        )

        score, matched = role_score(
            name, headline, combined_text
        )

        location = ""
        for entry in entries:
            location = entry["record"].get("location", "")
            if location:
                break

        sources = sorted(set(e["source"] for e in entries))

        row = {
            "company_target": "BERTA group",
            "person_name": name,
            "headline": headline,
            "location": location,
            "linkedin_url": url,
            "company_evidence": combined_text[:1500],
            "affiliation_status": affiliation,
            "employment_verification": verification,
            "role_relevance_score": score,
            "matched_role_keywords": ", ".join(matched),
            "sources": ", ".join(sources),
            "source_count": len(sources),
            "email": "",
            "email_verification_status": "NOT_CHECKED",
            "review_status": "PENDING_MANUAL_REVIEW",
        }

        master.append(row)

        evidence_archive.append({
            "linkedin_url": url,
            "person_name": name,
            "source_records": entries,
        })

    outputs = {
        "berta_master_all.csv": master,
        "berta_current_candidates.csv": [
            r for r in master
            if r["affiliation_status"] == "CURRENT_VERIFIED"
        ],
        "berta_former_employees.csv": [
            r for r in master
            if r["affiliation_status"] == "FORMER_EMPLOYEE"
        ],
        "berta_needs_review.csv": [
            r for r in master
            if r["affiliation_status"] == "NEEDS_REVIEW"
        ],
        "berta_unrelated_candidates.csv": [
            r for r in master
            if r["affiliation_status"] == "UNRELATED"
        ],
    }

    for filename, rows in outputs.items():
        with (BASE / filename).open(
            "w", newline="", encoding="utf-8-sig"
        ) as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)

    with (BASE / "berta_master_evidence.json").open(
        "w", encoding="utf-8"
    ) as f:
        json.dump(evidence_archive, f, indent=2, ensure_ascii=False)

    print("BERTA GROUP QUALIFICATION COMPLETE")
    print("Unique profiles:", len(master))

    for filename, rows in outputs.items():
        print(f"{filename}: {len(rows)}")

    print("Original evidence retained: berta_master_evidence.json")


if __name__ == "__main__":
    main()

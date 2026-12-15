#!/usr/bin/env python3
"""
Standalone Phase 3 database initializer and BERTA Group importer.

Run from:
    D:\LinkedIn_Discovery_Test

Usage:
    python phase3_database.py

Safe to rerun:
- Contacts are upserted using normalized LinkedIn URL.
- Evidence is upserted using a stable source-record fingerprint.
- Employment rows are upserted using contact + company + dates + title.
- The BERTA import run is updated rather than duplicated.
- Original CSV/JSON source files are never modified.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "phase3_contacts.db"

MASTER_CSV = BASE_DIR / "berta_master_all.csv"
EVIDENCE_JSON = BASE_DIR / "berta_master_evidence.json"
APIFY_JSON = BASE_DIR / "apify_berta_employees.json"

COMPANY_NAME = "BERTA Group"
COMPANY_DOMAIN = ""
COMPANY_WEBSITE = ""
IMPORT_RUN_KEY = "berta-group-initial-import"

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS companies (
    company_id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_name TEXT NOT NULL COLLATE NOCASE UNIQUE,
    website TEXT,
    domain TEXT,
    country TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS phase3_company_runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    run_key TEXT NOT NULL UNIQUE,
    run_type TEXT NOT NULL DEFAULT 'DISCOVERY',
    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING','IN_PROGRESS','REVIEW_REQUIRED','COMPLETED','FAILED')),
    review_status TEXT NOT NULL DEFAULT 'NOT_STARTED'
        CHECK (review_status IN ('NOT_STARTED','IN_PROGRESS','COMPLETED')),
    apify_status TEXT NOT NULL DEFAULT 'NOT_RUN',
    xray_status TEXT NOT NULL DEFAULT 'NOT_RUN',
    started_at TEXT,
    completed_at TEXT,
    total_profiles INTEGER NOT NULL DEFAULT 0,
    primary_count INTEGER NOT NULL DEFAULT 0,
    additional_count INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (company_id) REFERENCES companies(company_id)
);

CREATE TABLE IF NOT EXISTS contacts (
    contact_id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_name TEXT NOT NULL,
    linkedin_url TEXT NOT NULL,
    linkedin_url_normalized TEXT NOT NULL UNIQUE,
    headline TEXT,
    location TEXT,
    current_company TEXT,
    communication_category TEXT NOT NULL DEFAULT 'ADDITIONAL'
        CHECK (communication_category IN ('PRIMARY','ADDITIONAL','UNCLASSIFIED')),
    target_company_relationship TEXT NOT NULL DEFAULT 'UNKNOWN'
        CHECK (target_company_relationship IN
            ('CURRENT','FORMER','MENTIONED','UNKNOWN','UNRELATED')),
    role_relevance_score INTEGER NOT NULL DEFAULT 0,
    matched_role_keywords TEXT,
    employment_verification TEXT,
    identity_verification TEXT NOT NULL DEFAULT 'UNVERIFIED'
        CHECK (identity_verification IN ('VERIFIED','UNVERIFIED','NEEDS_REVIEW')),
    review_status TEXT NOT NULL DEFAULT 'NEEDS_REVIEW',
    email TEXT,
    email_verification_status TEXT,
    first_discovered_at TEXT NOT NULL,
    last_updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS employment_history (
    employment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER NOT NULL,
    company_name TEXT NOT NULL,
    job_title TEXT,
    employment_start TEXT,
    employment_end TEXT,
    employment_status TEXT NOT NULL DEFAULT 'UNKNOWN'
        CHECK (employment_status IN ('CURRENT','FORMER','UNKNOWN')),
    evidence_text TEXT,
    source_label TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (contact_id) REFERENCES contacts(contact_id) ON DELETE CASCADE,
    UNIQUE(contact_id, company_name, job_title, employment_start, employment_end)
);

CREATE TABLE IF NOT EXISTS contact_evidence (
    evidence_id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER NOT NULL,
    run_id INTEGER,
    provider TEXT NOT NULL,
    evidence_type TEXT NOT NULL DEFAULT 'SOURCE_RECORD',
    source_url TEXT,
    search_query TEXT,
    evidence_text TEXT,
    raw_record_json TEXT NOT NULL,
    record_fingerprint TEXT NOT NULL UNIQUE,
    collected_at TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (contact_id) REFERENCES contacts(contact_id) ON DELETE CASCADE,
    FOREIGN KEY (run_id) REFERENCES phase3_company_runs(run_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS communication_history (
    communication_id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER NOT NULL,
    channel TEXT NOT NULL DEFAULT 'UNDECIDED',
    communication_type TEXT NOT NULL DEFAULT 'INITIAL_OUTREACH',
    status TEXT NOT NULL DEFAULT 'NOT_CONTACTED',
    subject TEXT,
    message_summary TEXT,
    sent_at TEXT,
    response_at TEXT,
    follow_up_at TEXT,
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (contact_id) REFERENCES contacts(contact_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_contacts_category
    ON contacts(communication_category);
CREATE INDEX IF NOT EXISTS idx_contacts_relationship
    ON contacts(target_company_relationship);
CREATE INDEX IF NOT EXISTS idx_contacts_review
    ON contacts(review_status);
CREATE INDEX IF NOT EXISTS idx_employment_contact
    ON employment_history(contact_id);
CREATE INDEX IF NOT EXISTS idx_evidence_contact
    ON contact_evidence(contact_id);
CREATE INDEX IF NOT EXISTS idx_runs_company_status
    ON phase3_company_runs(company_id, status);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clean(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value).strip()


def normalize_linkedin_url(url: str) -> str:
    value = clean(url)
    if not value:
        return ""
    value = value.strip().rstrip("/")
    value = re.sub(r"^https?://(www\.)?", "https://www.", value, flags=re.I)
    value = re.sub(r"^https://www\.linkedin\.com/", "https://www.linkedin.com/", value, flags=re.I)
    value = re.sub(r"[?#].*$", "", value)
    return value.lower()


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def parse_json_field(value: str) -> Any:
    text = clean(value)
    if not text:
        return None
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return [part.strip() for part in text.split(";") if part.strip()]


def classify_relationship(row: dict[str, str]) -> str:
    status = clean(row.get("affiliation_status")).upper()
    verification = clean(row.get("employment_verification")).upper()

    if "CURRENT" in status or "CURRENT" in verification:
        return "CURRENT"
    if "FORMER" in status or "FORMER" in verification or "PAST" in status:
        return "FORMER"
    if "UNRELATED" in status:
        return "UNRELATED"
    if "MENTION" in status:
        return "MENTIONED"
    return "UNKNOWN"


def classify_category(relationship: str, score: int) -> str:
    # Primary is deliberately conservative: current relationship plus relevant role.
    if relationship == "CURRENT" and score >= 20:
        return "PRIMARY"
    if relationship in {"FORMER", "MENTIONED", "UNKNOWN", "UNRELATED"}:
        return "ADDITIONAL"
    return "ADDITIONAL"


def infer_provider(record: dict[str, Any]) -> str:
    keys = {str(k).lower() for k in record}
    if keys.intersection({"profileurl", "companyname", "companyslug", "matchreason", "foundby"}):
        return "APIFY"
    return "SEARXNG_XRAY"


def record_text(record: dict[str, Any]) -> str:
    fields = []
    for key in ("title", "content", "headline", "about", "companyName", "currentCompany", "foundBy"):
        value = clean(record.get(key))
        if value:
            fields.append(value)
    return "\n".join(fields)


def fingerprint(record: dict[str, Any], provider: str, linkedin_url: str) -> str:
    stable = json.dumps(
        {"provider": provider, "url": normalize_linkedin_url(linkedin_url), "record": record},
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(stable.encode("utf-8")).hexdigest()


def extract_source_records(evidence_item: dict[str, Any]) -> list[dict[str, Any]]:
    records = evidence_item.get("source_records", [])
    if isinstance(records, list):
        return [item for item in records if isinstance(item, dict)]
    if isinstance(records, dict):
        return [records]
    return []


def upsert_company(conn: sqlite3.Connection, company_name: str) -> int:
    stamp = now_iso()
    conn.execute(
        """
        INSERT INTO companies(company_name, website, domain, country, created_at, updated_at)
        VALUES(?, ?, ?, ?, ?, ?)
        ON CONFLICT(company_name) DO UPDATE SET updated_at=excluded.updated_at
        """,
        (company_name, COMPANY_WEBSITE or None, COMPANY_DOMAIN or None, None, stamp, stamp),
    )
    row = conn.execute(
        "SELECT company_id FROM companies WHERE company_name = ? COLLATE NOCASE",
        (company_name,),
    ).fetchone()
    return int(row["company_id"])


def upsert_run(conn: sqlite3.Connection, company_id: int, run_key: str) -> int:
    stamp = now_iso()
    conn.execute(
        """
        INSERT INTO phase3_company_runs(
            company_id, run_key, run_type, status, review_status,
            apify_status, xray_status, started_at, completed_at,
            notes, created_at, updated_at
        )
        VALUES(?, ?, 'DISCOVERY', 'COMPLETED', 'IN_PROGRESS',
               'DATA_IMPORTED', 'DATA_IMPORTED', ?, ?, ?, ?, ?)
        ON CONFLICT(run_key) DO UPDATE SET
            status='COMPLETED',
            review_status='IN_PROGRESS',
            apify_status='DATA_IMPORTED',
            xray_status='DATA_IMPORTED',
            completed_at=excluded.completed_at,
            notes=excluded.notes,
            updated_at=excluded.updated_at
        """,
        (
            company_id, run_key, stamp, stamp,
            "Existing BERTA discovery data imported. Discovery is complete; individual contact review remains open.",
            stamp, stamp,
        ),
    )
    row = conn.execute(
        "SELECT run_id FROM phase3_company_runs WHERE run_key=?",
        (run_key,),
    ).fetchone()
    return int(row["run_id"])


def upsert_contact(conn: sqlite3.Connection, row: dict[str, str]) -> int:
    url = clean(row.get("linkedin_url"))
    normalized = normalize_linkedin_url(url)
    name = clean(row.get("person_name")) or "Unknown"
    stamp = now_iso()
    relationship = classify_relationship(row)
    try:
        score = int(float(clean(row.get("role_relevance_score")) or 0))
    except ValueError:
        score = 0

    category = classify_category(relationship, score)
    review_status = clean(row.get("review_status")) or "NEEDS_REVIEW"
    employment_verification = clean(row.get("employment_verification")) or "UNVERIFIED"
    keywords = clean(row.get("matched_role_keywords"))
    email = clean(row.get("email"))

    if not normalized:
        normalized = "missing-url:" + hashlib.sha256(
            f"{name}|{clean(row.get('headline'))}|{clean(row.get('location'))}".encode("utf-8")
        ).hexdigest()

    conn.execute(
        """
        INSERT INTO contacts(
            person_name, linkedin_url, linkedin_url_normalized, headline, location,
            current_company, communication_category, target_company_relationship,
            role_relevance_score, matched_role_keywords, employment_verification,
            identity_verification, review_status, email, email_verification_status,
            first_discovered_at, last_updated_at
        )
        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'NEEDS_REVIEW', ?, ?, ?, ?, ?)
        ON CONFLICT(linkedin_url_normalized) DO UPDATE SET
            person_name=excluded.person_name,
            linkedin_url=CASE WHEN excluded.linkedin_url <> '' THEN excluded.linkedin_url ELSE contacts.linkedin_url END,
            headline=CASE WHEN excluded.headline <> '' THEN excluded.headline ELSE contacts.headline END,
            location=CASE WHEN excluded.location <> '' THEN excluded.location ELSE contacts.location END,
            current_company=CASE WHEN excluded.current_company <> '' THEN excluded.current_company ELSE contacts.current_company END,
            communication_category=excluded.communication_category,
            target_company_relationship=excluded.target_company_relationship,
            role_relevance_score=excluded.role_relevance_score,
            matched_role_keywords=excluded.matched_role_keywords,
            employment_verification=excluded.employment_verification,
            review_status=excluded.review_status,
            email=CASE WHEN excluded.email <> '' THEN excluded.email ELSE contacts.email END,
            email_verification_status=excluded.email_verification_status,
            last_updated_at=excluded.last_updated_at
        """,
        (
            name, url, normalized, clean(row.get("headline")), clean(row.get("location")),
            "", category, relationship, score, keywords, employment_verification,
            review_status, email, clean(row.get("email_verification_status")),
            stamp, stamp,
        ),
    )
    result = conn.execute(
        "SELECT contact_id FROM contacts WHERE linkedin_url_normalized=?",
        (normalized,),
    ).fetchone()
    return int(result["contact_id"])


def save_employment(conn: sqlite3.Connection, contact_id: int, company_name: str,
                    title: str, status: str, evidence: str, source_label: str) -> None:
    if not company_name:
        return
    stamp = now_iso()
    existing = conn.execute(
        """
        SELECT employment_id FROM employment_history
        WHERE contact_id=? AND company_name=? AND COALESCE(job_title,'')=?
          AND employment_start IS NULL AND employment_end IS NULL
        LIMIT 1
        """,
        (contact_id, company_name, title),
    ).fetchone()
    if existing:
        conn.execute(
            """
            UPDATE employment_history
            SET employment_status=?, evidence_text=?, source_label=?, updated_at=?
            WHERE employment_id=?
            """,
            (status, evidence or None, source_label or None, stamp, int(existing["employment_id"])),
        )
    else:
        conn.execute(
            """
            INSERT INTO employment_history(
                contact_id, company_name, job_title, employment_start, employment_end,
                employment_status, evidence_text, source_label, created_at, updated_at
            )
            VALUES(?, ?, ?, NULL, NULL, ?, ?, ?, ?, ?)
            """,
            (contact_id, company_name, title or None, status, evidence or None,
             source_label or None, stamp, stamp),
        )


def save_evidence(conn: sqlite3.Connection, contact_id: int, run_id: int,
                  record: dict[str, Any], linkedin_url: str,
                  default_provider: str = "UNKNOWN") -> None:
    provider = infer_provider(record) if default_provider == "UNKNOWN" else default_provider
    fp = fingerprint(record, provider, linkedin_url)
    collected_at = clean(record.get("fetched_at")) or None
    query = clean(record.get("foundBy")) or clean(record.get("query"))
    source_url = clean(record.get("url")) or clean(record.get("profileUrl")) or None
    stamp = now_iso()
    conn.execute(
        """
        INSERT INTO contact_evidence(
            contact_id, run_id, provider, evidence_type, source_url, search_query,
            evidence_text, raw_record_json, record_fingerprint, collected_at, created_at
        )
        VALUES(?, ?, ?, 'SOURCE_RECORD', ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(record_fingerprint) DO UPDATE SET
            run_id=excluded.run_id,
            evidence_text=excluded.evidence_text,
            raw_record_json=excluded.raw_record_json,
            collected_at=COALESCE(excluded.collected_at, contact_evidence.collected_at)
        """,
        (
            contact_id, run_id, provider, source_url, query,
            record_text(record), json.dumps(record, ensure_ascii=False, sort_keys=True),
            fp, collected_at, stamp,
        ),
    )


def load_master_rows() -> list[dict[str, str]]:
    if not MASTER_CSV.exists():
        raise FileNotFoundError(f"Missing required file: {MASTER_CSV}")
    with MASTER_CSV.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def import_berta() -> None:
    master_rows = load_master_rows()
    evidence_items = load_json(EVIDENCE_JSON, [])
    apify_records = load_json(APIFY_JSON, [])

    evidence_by_url: dict[str, dict[str, Any]] = {}
    if isinstance(evidence_items, list):
        for item in evidence_items:
            if isinstance(item, dict):
                key = normalize_linkedin_url(clean(item.get("linkedin_url")))
                if key:
                    evidence_by_url[key] = item

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(SCHEMA)
        conn.execute("BEGIN")

        company_id = upsert_company(conn, COMPANY_NAME)
        run_id = upsert_run(conn, company_id, IMPORT_RUN_KEY)

        imported = 0
        for row in master_rows:
            contact_id = upsert_contact(conn, row)
            imported += 1
            url_key = normalize_linkedin_url(clean(row.get("linkedin_url")))
            evidence_item = evidence_by_url.get(url_key, {})
            source_records = extract_source_records(evidence_item)

            # Preserve every original source record for this person.
            for source_record in source_records:
                save_evidence(
                    conn, contact_id, run_id, source_record,
                    clean(row.get("linkedin_url"))
                )

            # Retain the consolidated row itself as import evidence.
            save_evidence(
                conn, contact_id, run_id,
                {"record_type": "CONSOLIDATED_MASTER_ROW", "row": row},
                clean(row.get("linkedin_url")), "PHASE3_CONSOLIDATION"
            )

            relationship = classify_relationship(row)
            if relationship in {"CURRENT", "FORMER"}:
                save_employment(
                    conn, contact_id, COMPANY_NAME,
                    clean(row.get("headline")), relationship,
                    clean(row.get("company_evidence")),
                    clean(row.get("sources"))
                )

        # Save the downloaded Apify record even if a future master CSV omits it.
        for record in apify_records if isinstance(apify_records, list) else []:
            if not isinstance(record, dict):
                continue
            profile_url = clean(record.get("profileUrl"))
            normalized = normalize_linkedin_url(profile_url)
            contact = conn.execute(
                "SELECT contact_id FROM contacts WHERE linkedin_url_normalized=?",
                (normalized,),
            ).fetchone()
            if contact:
                save_evidence(conn, int(contact["contact_id"]), run_id, record, profile_url, "APIFY")

        counts = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN communication_category='PRIMARY' THEN 1 ELSE 0 END) AS primary_count,
                SUM(CASE WHEN communication_category='ADDITIONAL' THEN 1 ELSE 0 END) AS additional_count
            FROM contacts
            WHERE contact_id IN (
                SELECT DISTINCT contact_id FROM contact_evidence WHERE run_id=?
            )
            """,
            (run_id,),
        ).fetchone()

        conn.execute(
            """
            UPDATE phase3_company_runs
            SET total_profiles=?, primary_count=?, additional_count=?,
                status='COMPLETED', review_status='IN_PROGRESS',
                completed_at=?, updated_at=?
            WHERE run_id=?
            """,
            (
                int(counts["total"] or 0),
                int(counts["primary_count"] or 0),
                int(counts["additional_count"] or 0),
                now_iso(), now_iso(), run_id,
            ),
        )
        conn.commit()

        print("PHASE 3 DATABASE IMPORT SUCCESS")
        print(f"Database: {DB_PATH}")
        print(f"Master CSV rows processed: {imported}")
        print(f"Evidence packages available: {len(evidence_items) if isinstance(evidence_items, list) else 0}")
        print(f"Apify records available: {len(apify_records) if isinstance(apify_records, list) else 0}")
        print(f"Contacts associated with this import run: {counts['total']}")
        print(f"Primary contacts: {counts['primary_count'] or 0}")
        print(f"Additional contacts: {counts['additional_count'] or 0}")
        print("BERTA discovery status: COMPLETED")
        print("Contact review status: IN_PROGRESS")
        print("\nTABLE COUNTS:")
        for table in (
            "companies", "phase3_company_runs", "contacts",
            "employment_history", "contact_evidence", "communication_history"
        ):
            count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            print(f"{table}: {count}")
        print("\nSafe to rerun: yes. Existing contacts/evidence are deduplicated.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    import_berta()


PRAGMA foreign_keys = ON;

-- ============================================================
-- LinkedIn Decision Maker Discovery
-- Phase 3 database schema
-- Schema only: no populated research or contact records.
-- ============================================================

CREATE TABLE companies (
    company_id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_name TEXT NOT NULL COLLATE NOCASE UNIQUE,
    website TEXT,
    domain TEXT,
    country TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE phase3_company_runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    run_key TEXT NOT NULL UNIQUE,
    run_type TEXT NOT NULL DEFAULT 'DISCOVERY',
    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (status IN (
            'PENDING',
            'IN_PROGRESS',
            'REVIEW_REQUIRED',
            'COMPLETED',
            'FAILED'
        )),
    review_status TEXT NOT NULL DEFAULT 'NOT_STARTED'
        CHECK (review_status IN (
            'NOT_STARTED',
            'IN_PROGRESS',
            'COMPLETED'
        )),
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

CREATE TABLE contacts (
    contact_id INTEGER PRIMARY KEY AUTOINCREMENT,
    person_name TEXT NOT NULL,
    linkedin_url TEXT NOT NULL,
    linkedin_url_normalized TEXT NOT NULL UNIQUE,
    headline TEXT,
    location TEXT,
    current_company TEXT,
    communication_category TEXT NOT NULL DEFAULT 'ADDITIONAL'
        CHECK (communication_category IN (
            'PRIMARY',
            'ADDITIONAL',
            'UNCLASSIFIED'
        )),
    target_company_relationship TEXT NOT NULL DEFAULT 'UNKNOWN'
        CHECK (target_company_relationship IN (
            'CURRENT',
            'FORMER',
            'MENTIONED',
            'UNKNOWN',
            'UNRELATED'
        )),
    role_relevance_score INTEGER NOT NULL DEFAULT 0,
    matched_role_keywords TEXT,
    employment_verification TEXT,
    identity_verification TEXT NOT NULL DEFAULT 'UNVERIFIED'
        CHECK (identity_verification IN (
            'VERIFIED',
            'UNVERIFIED',
            'NEEDS_REVIEW'
        )),
    review_status TEXT NOT NULL DEFAULT 'NEEDS_REVIEW',
    email TEXT,
    email_verification_status TEXT,
    first_discovered_at TEXT NOT NULL,
    last_updated_at TEXT NOT NULL
);

CREATE TABLE employment_history (
    employment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER NOT NULL,
    company_name TEXT NOT NULL,
    job_title TEXT,
    employment_start TEXT,
    employment_end TEXT,
    employment_status TEXT NOT NULL DEFAULT 'UNKNOWN'
        CHECK (employment_status IN (
            'CURRENT',
            'FORMER',
            'UNKNOWN'
        )),
    evidence_text TEXT,
    source_label TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (contact_id) REFERENCES contacts(contact_id)
        ON DELETE CASCADE,
    UNIQUE (
        contact_id,
        company_name,
        job_title,
        employment_start,
        employment_end
    )
);

CREATE TABLE contact_evidence (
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
    FOREIGN KEY (contact_id) REFERENCES contacts(contact_id)
        ON DELETE CASCADE,
    FOREIGN KEY (run_id) REFERENCES phase3_company_runs(run_id)
        ON DELETE SET NULL
);

CREATE TABLE communication_history (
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
    FOREIGN KEY (contact_id) REFERENCES contacts(contact_id)
        ON DELETE CASCADE
);

-- ============================================================
-- End of Phase 3 schema
-- ============================================================

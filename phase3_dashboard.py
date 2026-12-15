from __future__ import annotations

import csv
import io
import os
import sqlite3
from html import escape
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("PHASE3_DB_PATH", os.path.join(BASE_DIR, "phase3_contacts.db"))

app = FastAPI(title="Phase 3 Decision-Maker Discovery", version="1.0.0")

# The main dashboard intentionally shows only the manually identified shortlist.
# All other research records remain untouched in SQLite.
SHORTLIST_NAMES = (
    "Iryna Savchuk",
    "Vitaliy Senkiv",
    "Anastasia Strelkova",
    "Denys Dmytriiev",
    "Nataliia Hrynchuk",
    "Tetiana Markhevka",
    "Ulyana Kyrychuk",
)


def db():
    if not os.path.exists(DB_PATH):
        raise RuntimeError(f"Database not found: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def e(value):
    return escape("" if value is None else str(value), quote=True)


def layout(title, body, active="dashboard"):
    nav = [
        ("/", "Company Tracker", "dashboard"),
        ("/contacts", "Shortlisted Decision-Makers", "contacts"),
    ]

    nav_html = "".join(
        f'<a class="navlink {"active" if active == key else ""}" href="{url}">{label}</a>'
        for url, label, key in nav
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} · Phase 3 Discovery</title>
<style>
:root{{--bg:#f4f6fa;--panel:#fff;--ink:#182230;--muted:#667085;--line:#e5e9f0;--blue:#2457c5;--blue2:#eaf0ff;--green:#137a52;--amber:#9a6700;--red:#b42318}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 "Segoe UI",Arial,sans-serif}}
header{{background:#101d35;color:white;padding:18px 28px;display:flex;justify-content:space-between;align-items:center;gap:16px}}
.brand{{font-size:18px;font-weight:700}}.subbrand{{color:#b8c5dc;font-size:12px}}
.shell{{display:flex;min-height:calc(100vh - 65px)}}aside{{width:235px;background:#172641;padding:22px 14px;flex-shrink:0}}
.navlink{{display:block;color:#d6deeb;text-decoration:none;padding:11px 13px;border-radius:8px;margin-bottom:5px}}
.navlink:hover,.navlink.active{{background:#2a4168;color:white}}main{{padding:28px;width:100%;max-width:1500px;margin:0 auto}}
h1{{font-size:25px;margin:0 0 5px}}h2{{font-size:17px;margin:0 0 14px}}.muted{{color:var(--muted)}}.topline{{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:22px;flex-wrap:wrap}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin:18px 0 24px}}
.card,.panel{{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:18px;box-shadow:0 1px 2px #1018280a}}
.metric{{font-size:27px;font-weight:700;margin-top:5px}}.metric-label{{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.04em}}
.panel{{margin:16px 0}}.tablewrap{{overflow:auto}}table{{width:100%;border-collapse:collapse;min-width:760px}}th,td{{padding:11px 12px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}th{{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em;background:#fafbfc}}tr:last-child td{{border-bottom:0}}
a{{color:var(--blue);text-decoration:none}}a:hover{{text-decoration:underline}}.btn,button{{display:inline-block;border:0;border-radius:7px;background:var(--blue);color:white;padding:9px 13px;font-weight:600;cursor:pointer;text-decoration:none;font-size:13px}}.btn.secondary{{background:#eef2f7;color:#344054}}.btn.danger{{background:#b42318}}
input,select,textarea{{padding:9px 10px;border:1px solid #cfd6e2;border-radius:7px;background:white;color:var(--ink);font:inherit}}input[type=search]{{min-width:240px}}.filters{{display:flex;gap:9px;flex-wrap:wrap;align-items:center}}
.badge{{display:inline-block;border-radius:20px;padding:3px 9px;background:#eef2f7;color:#344054;font-size:11px;font-weight:700}}.badge.green{{background:#e7f6ee;color:#137a52}}.badge.amber{{background:#fff4d6;color:#8a5b00}}.badge.red{{background:#feeceb;color:#b42318}}
.grid2{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}}.kv{{display:grid;grid-template-columns:150px 1fr;gap:7px 12px}}.kv div:nth-child(odd){{color:var(--muted)}}
.empty{{padding:24px;text-align:center;color:var(--muted)}}.right{{text-align:right}}.small{{font-size:12px}}.section-title{{margin:24px 0 10px}}.reviewform{{display:flex;gap:8px;flex-wrap:wrap;align-items:center}}
@media(max-width:760px){{.shell{{display:block}}aside{{width:100%;display:flex;overflow:auto;padding:8px}}.navlink{{white-space:nowrap;margin:0 4px}}main{{padding:16px}}header{{padding:14px 16px}}.kv{{grid-template-columns:1fr}}}}
</style></head><body>
<header><div><div class="brand">Phase 3 · Decision-Maker Discovery</div><div class="subbrand">Standalone research database · Local workspace</div></div><div class="subbrand">Database: {e(os.path.basename(DB_PATH))}</div></header>
<div class="shell"><aside>{nav_html}</aside><main>{body}<p class="muted small" style="margin-top:30px">Local dashboard · Existing SQLite database · No external searches are triggered</p></main></div>
</body></html>"""


def scalar(conn, sql, args=()):
    row = conn.execute(sql, args).fetchone()
    return row[0] if row else 0


def badge(value):
    text = "" if value is None else str(value)
    cls = "green" if text.upper() in {"COMPLETED", "APPROVED", "VERIFIED", "PRIMARY"} else (
        "amber" if text.upper() in {"IN_PROGRESS", "PENDING", "NEEDS_REVIEW", "REVIEW_REQUIRED"} else
        "red" if text.upper() in {"FAILED", "REJECTED", "UNREACHABLE"} else "")
    return f'<span class="badge {cls}">{e(text or "—")}</span>'


@app.get("/", response_class=HTMLResponse)
def dashboard():
    with db() as conn:
        company_count = scalar(conn, "SELECT COUNT(*) FROM companies")
        marks = ",".join("?" for _ in SHORTLIST_NAMES)
        shortlist_filter = f"person_name IN ({marks})"
        contact_count = scalar(conn, f"SELECT COUNT(*) FROM contacts WHERE {shortlist_filter}", SHORTLIST_NAMES)
        primary_count = scalar(conn, f"SELECT COUNT(*) FROM contacts WHERE {shortlist_filter} AND UPPER(COALESCE(communication_category,''))='PRIMARY'", SHORTLIST_NAMES)
        additional_count = scalar(conn, f"SELECT COUNT(*) FROM contacts WHERE {shortlist_filter} AND UPPER(COALESCE(communication_category,''))='ADDITIONAL'", SHORTLIST_NAMES)
        pending_count = scalar(conn, f"SELECT COUNT(*) FROM contacts WHERE {shortlist_filter} AND UPPER(COALESCE(review_status,'')) IN ('PENDING','NEEDS_REVIEW','NOT_STARTED')", SHORTLIST_NAMES)
        runs = conn.execute("""
            SELECT r.*, c.company_name, c.website, c.country
            FROM phase3_company_runs r JOIN companies c ON c.company_id=r.company_id
            ORDER BY COALESCE(r.completed_at,r.started_at,r.created_at) DESC, r.run_id DESC
        """).fetchall()
    metrics = [
       ("Companies tracked", company_count),
("Shortlisted people", contact_count),
("Awaiting contact review", pending_count),
    ]
    cards = "".join(f'<div class="card"><div class="metric-label">{label}</div><div class="metric">{value}</div></div>' for label, value in metrics)
    rows = ""
    for r in runs:
        rows += f"""<tr><td><strong>{e(r['company_name'])}</strong><div class="muted small">{e(r['country'])}</div></td>
<td>{e(r['run_type'])}</td><td>{badge(r['status'])}</td><td>{badge(r['review_status'])}</td>
<td>{e(r['total_profiles'])}</td>
<td>{e(r['completed_at'] or r['started_at'] or '—')}</td></tr>"""
    if not rows:
        rows = '<tr><td colspan="8" class="empty">No company discovery runs found.</td></tr>'
    body = f"""<div class="topline"><div><h1>Company Tracker</h1><div class="muted">Track company discovery completion separately from contact review.</div></div><a class="btn" href="/contacts">Open contact database</a></div>
<div class="cards">{cards}</div><div class="muted small">Contact metrics show the BERTA shortlist only. The original discovery run totals below represent all collected source profiles.</div><section class="panel"><h2>Company discovery runs</h2><div class="tablewrap"><table><thead><tr><th>Company</th><th>Run type</th><th>Discovery status</th><th>Contact review</th><th>Profiles</th><th>Primary</th><th>Additional</th><th>Completed / started</th></tr></thead><tbody>{rows}</tbody></table></div></section>"""
    return layout("Company Tracker", body, "dashboard")



def contact_query(search="", review=""):
    conditions = []
    args = []

    # Show only the seven shortlisted people.
    shortlist_conditions = [
        "LOWER(TRIM(person_name)) LIKE ?"
        for _ in SHORTLIST_NAMES
    ]

    conditions.append("(" + " OR ".join(shortlist_conditions) + ")")
    args.extend([f"%{name.lower()}%" for name in SHORTLIST_NAMES])

    # Optional search filter.
    if search:
        like = f"%{search.strip()}%"
        conditions.append("""
            (
                person_name LIKE ?
                OR headline LIKE ?
                OR current_company LIKE ?
                OR location LIKE ?
                OR linkedin_url LIKE ?
                OR matched_role_keywords LIKE ?
            )
        """)
        args.extend([like] * 6)

    # Optional review-status filter.
    if review:
        conditions.append(
            "UPPER(COALESCE(review_status,'')) = ?"
        )
        args.append(review.upper())

    sql = """
        SELECT *
        FROM contacts
        WHERE """ + " AND ".join(conditions) + """
        ORDER BY person_name COLLATE NOCASE
    """

    return sql, args




@app.get("/contacts", response_class=HTMLResponse)
def contacts(search: str = "", review: str = ""):

    with db() as conn:
        sql, args = contact_query(search, review)
        records = conn.execute(sql, args).fetchall()

        review_values = [
            r[0] for r in conn.execute("""
                SELECT DISTINCT review_status
                FROM contacts
                WHERE review_status IS NOT NULL
                  AND review_status <> ''
                ORDER BY review_status
            """).fetchall()
        ]

    rows = ""

    for c in records:
        rows += f"""<tr>
<td>
    <a href="/contacts/{c['contact_id']}">
        <strong>{e(c['person_name'] or 'Unnamed contact')}</strong>
    </a>
    <div class="muted small">{e(c['headline'])}</div>
</td>
<td>BERTA Group</td>
<td>{e(c['target_company_relationship'] or 'Current/former status to confirm')}</td>
<td>{e(c['role_relevance_score'] if c['role_relevance_score'] is not None else '—')}</td>
<td>{badge(c['review_status'])}</td>
<td><a href="/contacts/{c['contact_id']}">View details</a></td>
</tr>"""

    if not rows:
        rows = '<tr><td colspan="6" class="empty">No contacts match these filters.</td></tr>'

    options = '<option value="">All review statuses</option>' + "".join(
        f'<option value="{e(v)}" {"selected" if review.upper()==str(v).upper() else ""}>{e(v)}</option>'
        for v in review_values
    )

    export_params = urlencode({
        "search": search,
        "review": review
    })

    body = f"""
<div class="topline">
    <div>
        <h1>Shortlisted Decision-Makers</h1>
        <div class="muted">
            {len(records)} shortlisted contact(s) ·
            Other research records remain safely stored but hidden from this view.
        </div>
    </div>
    <a class="btn secondary" href="/contacts/export?{export_params}">
        Export CSV
    </a>
</div>

<section class="panel">
    <form class="filters" method="get" action="/contacts">

        <input
            type="search"
            name="search"
            placeholder="Search name, role, company, URL…"
            value="{e(search)}"
        >

        <select name="review">
            {options}
        </select>

        <button type="submit">Apply filters</button>

        <a class="btn secondary" href="/contacts">Clear</a>

    </form>
</section>

<section class="panel">
    <div class="tablewrap">
        <table>
            <thead>
                <tr>
                    <th>Person / designation</th>
                    <th>Target company</th>
                    <th>Employment relationship</th>
                    <th>Role score</th>
                    <th>Review status</th>
                    <th></th>
                </tr>
            </thead>
            <tbody>{rows}</tbody>
        </table>
    </div>
</section>
"""

    return layout("Shortlisted Decision-Makers", body, "contacts")


@app.get("/contacts/export")
def export_contacts(search: str = "", category: str = "", review: str = ""):
    with db() as conn:
        sql, args = contact_query(search, category, review)
        records = conn.execute(sql, args).fetchall()
    output = io.StringIO()
    fields = ["contact_id", "person_name", "linkedin_url", "headline", "location", "current_company",
              "communication_category", "target_company_relationship", "role_relevance_score",
              "matched_role_keywords", "employment_verification", "identity_verification",
              "review_status", "email", "email_verification_status"]
    writer = csv.writer(output)
    writer.writerow(fields)
    for row in records:
        writer.writerow([row[f] for f in fields])
    data = io.BytesIO(output.getvalue().encode("utf-8-sig"))
    return StreamingResponse(data, media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="phase3_shortlisted_contacts.csv"'})


@app.get("/contacts/{contact_id}", response_class=HTMLResponse)
def contact_detail(contact_id: int):
    with db() as conn:
        marks = ",".join("?" for _ in SHORTLIST_NAMES)
        c = conn.execute(
            f"SELECT * FROM contacts WHERE contact_id=? AND person_name IN ({marks})",
            (contact_id, *SHORTLIST_NAMES)
        ).fetchone()
        if c is None:
            raise HTTPException(404, "Shortlisted contact not found")
        employment = conn.execute("SELECT * FROM employment_history WHERE contact_id=? ORDER BY employment_start DESC, employment_id DESC", (contact_id,)).fetchall()
        evidence = conn.execute("SELECT * FROM contact_evidence WHERE contact_id=? ORDER BY collected_at DESC, evidence_id DESC", (contact_id,)).fetchall()
    fields = [
        ("Target company", "BERTA Group"), ("Employment relationship", c["target_company_relationship"]),
        ("Current employer (if recorded)", c["current_company"]), ("Designation / headline", c["headline"]), ("Location", c["location"]),
        ("Communication category", c["communication_category"]),
        ("Role relevance score", c["role_relevance_score"]), ("Matched role keywords", c["matched_role_keywords"]),
        ("Employment verification", c["employment_verification"]), ("Identity verification", c["identity_verification"]),
        ("Email", c["email"]), ("Email verification", c["email_verification_status"]),
        ("First discovered", c["first_discovered_at"]), ("Last updated", c["last_updated_at"]),
    ]
    kv = "".join(f"<div>{e(k)}</div><div>{e(v or '—')}</div>" for k, v in fields)
    linkedin = f'<a href="{e(c["linkedin_url"])}" target="_blank" rel="noopener">Open LinkedIn profile</a>' if c["linkedin_url"] else "—"
    emp_rows = "".join(f"""<tr><td>{e(x['company_name'])}</td><td>{e(x['job_title'])}</td><td>{e(x['employment_start'] or '—')}</td><td>{e(x['employment_end'] or '—')}</td><td>{badge(x['employment_status'])}</td><td>{e(x['source_label'] or '—')}</td></tr>""" for x in employment)
    if not emp_rows:
        emp_rows = '<tr><td colspan="6" class="empty">No structured employment-history entries recorded.</td></tr>'
    ev_rows = ""
    for x in evidence:
        source = f'<a href="{e(x["source_url"])}" target="_blank" rel="noopener">Open source</a>' if x["source_url"] else "—"
        ev_rows += f"""<tr><td>{e(x['provider'])}</td><td>{e(x['evidence_type'])}</td><td>{e(x['search_query'] or '—')}</td><td>{e(x['evidence_text'] or '—')}</td><td>{source}</td><td>{e(x['collected_at'] or '—')}</td></tr>"""
    if not ev_rows:
        ev_rows = '<tr><td colspan="6" class="empty">No source evidence found.</td></tr>'
    body = f"""<div class="topline"><div><h1>{e(c['person_name'] or 'Unnamed contact')}</h1><div class="muted">Contact ID: {contact_id} · {badge(c['communication_category'])}</div></div><a class="btn secondary" href="/contacts">Back to contacts</a></div>
<section class="panel"><h2>Profile and verification</h2><div class="kv">{kv}<div>LinkedIn URL</div><div>{linkedin}</div></div></section>
<section class="panel"><h2>Review management</h2><div class="muted small">This updates only the contact's review_status field.</div>
<form class="reviewform" method="post" action="/contacts/{contact_id}/review">
<select name="review_status" id="review_status">{''.join(f'<option value="{v}" {"selected" if str(c["review_status"] or "").upper()==v else ""}>{v}</option>' for v in ["PENDING", "APPROVED", "REJECTED", "NEEDS_REVIEW", "IN_PROGRESS", "COMPLETED"])}</select>
<button type="submit">Save review status</button><span class="muted">Current: {badge(c['review_status'])}</span></form></section>
<section class="panel"><h2>Employment history ({len(employment)})</h2><div class="tablewrap"><table><thead><tr><th>Company</th><th>Job title</th><th>Start</th><th>End</th><th>Status</th><th>Source</th></tr></thead><tbody>{emp_rows}</tbody></table></div></section>
<section class="panel"><h2>Original source evidence ({len(evidence)})</h2><div class="tablewrap"><table><thead><tr><th>Provider</th><th>Evidence type</th><th>Search query</th><th>Evidence text</th><th>Source</th><th>Collected</th></tr></thead><tbody>{ev_rows}</tbody></table></div></section>"""
    return layout("Contact Details", body, "contacts")


@app.post("/contacts/{contact_id}/review")
async def update_review(contact_id: int, request: Request):
    form = await request.form()
    status = str(form.get("review_status", "")).upper().strip()
    allowed = {"PENDING", "APPROVED", "REJECTED", "NEEDS_REVIEW", "IN_PROGRESS", "COMPLETED"}
    if status not in allowed:
        raise HTTPException(400, "Invalid review status")
    with db() as conn:
        marks = ",".join("?" for _ in SHORTLIST_NAMES)
        cur = conn.execute(
            f"UPDATE contacts SET review_status=? WHERE contact_id=? AND person_name IN ({marks})",
            (status, contact_id, *SHORTLIST_NAMES)
        )
        if cur.rowcount == 0:
            raise HTTPException(404, "Shortlisted contact not found")
        conn.commit()
    return RedirectResponse(url=f"/contacts/{contact_id}", status_code=303)


@app.get("/health")
def health():
    with db() as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        required = {"companies", "phase3_company_runs", "contacts", "employment_history", "contact_evidence", "communication_history"}
        if not required.issubset(tables):
            raise HTTPException(500, "Expected database tables are missing")
        return {"status": "ok", "database": DB_PATH, "tables": sorted(required),
                "contacts": scalar(conn, "SELECT COUNT(*) FROM contacts"),
                "evidence": scalar(conn, "SELECT COUNT(*) FROM contact_evidence")}

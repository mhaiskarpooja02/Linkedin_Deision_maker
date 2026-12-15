

\# LinkedIn Decision Maker Discovery



\## 1. Project Overview



LinkedIn Decision Maker Discovery is a standalone Phase 3 prototype designed to identify, consolidate, evaluate, and review potential decision-makers associated with a target company.



The project is being developed separately from Buyer Discovery Lab. Integration will be planned and approved before any changes are made to the main application.



\## 2. Project Objectives



\- Discover potential company employees and decision-makers.

\- Consolidate research results from available sources.

\- Identify duplicate professional profiles.

\- Evaluate employment relationships with target companies.

\- Identify relevant procurement, purchasing, import, and sourcing professionals.

\- Support manual candidate review.

\- Maintain evidence and employment history.

\- Prepare verified results for future business communication workflows.



\## 3. Technology Stack



\- Python

\- FastAPI

\- SQLite

\- Apify research data

\- Search engine X-Ray research using SearXNG

\- HTML-based dashboard



\## 4. Main Source Files



\- `phase3\_dashboard.py` - Dashboard application.

\- `phase3\_database.py` - Database operations and data import.

\- `consolidate\_phase3.py` - Research data consolidation.

\- `inspect\_sources.py` - Source data inspection.



\## 5. Database



The prototype uses SQLite for local storage.



Database tables:



1\. `companies`

2\. `phase3\_company\_runs`

3\. `contacts`

4\. `employment\_history`

5\. `contact\_evidence`

6\. `communication\_history`



The populated SQLite database and actual research records are excluded from the public source repository. The database schema is maintained separately under the database folder.



\## 6. Local Setup



1\. Install a compatible Python version.

2\. Clone or download this repository.

3\. Create a Python virtual environment.

4\. Install the project dependencies required by the source files.

5\. Configure local environment settings if required.

6\. Initialize the SQLite database using the project database script and documented schema.



\## 7. Run the Dashboard



Run the following command from the project directory:



```cmd

python -m uvicorn phase3\_dashboard:app --host 127.0.0.1 --port 8001

```



Open `http://127.0.0.1:8001` in your browser.



Note: Confirm the installed dependencies and current database configuration before running.



\## 8. Data and Security Policy



The following files must remain outside GitHub:



\- Populated SQLite database files.

\- Actual contact and candidate research records.

\- Apify JSON exports.

\- Private CSV and Excel research files.

\- API tokens, credentials, and session information.

\- Local logs and temporary files.



Only safe source code, database schemas, documentation, and approved sample configuration should be committed.



\## 9. Project Status



This repository represents a standalone Phase 3 prototype.



Research consolidation, SQLite storage, and dashboard development have been established. Candidate filtering, employment verification, identity resolution, and integration planning require further validation.



\## 10. Future Development



\- Improve identity verification.

\- Improve current and former employee classification.

\- Implement reliable duplicate detection.

\- Improve evidence-based candidate filtering.

\- Complete manual review workflows.

\- Prepare Buyer Discovery Lab integration.

\- Develop controlled communication workflows.



\## 11. Integration Boundary



This repository remains independent of Buyer Discovery Lab until the integration design is reviewed and explicitly approved.



Phase 1, Phase 2, and Gosom workflows in Buyer Discovery Lab must remain unchanged during standalone Phase 3 development.



\---



\*\*Project:\*\* LinkedIn Decision Maker Discovery



\*\*Repository:\*\* https://github.com/mhaiskarpooja02/Linkedin\_Deision\_maker




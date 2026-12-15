
import json
from collections import defaultdict
from pathlib import Path

files = [
    "apify_berta_employees.json",
    "linkedin_xray.json",
    "berta_buyers.json",
    "berta_targeted.json",
]

seen = defaultdict(list)

print("SOURCE SUMMARY")

for filename in files:
    path = Path(filename)

    if not path.exists():
        print(f"{filename}: MISSING")
        continue

    with path.open(encoding="utf-8") as f:
        data = json.load(f)

    records = data if isinstance(data, list) else data.get("results", [])

    print(f"{filename}: {len(records)} records")

    for record in records:
        url = (
            record.get("profileUrl")
            or record.get("url")
        )

        if url and "linkedin.com/in/" in url.lower():
            seen[url.rstrip("/").lower()].append(filename)

print("\nPROFILE OVERLAPS")

overlaps = 0

for url, sources in sorted(seen.items()):
    if len(sources) > 1:
        overlaps += 1
        print(url)
        print("  Sources:", ", ".join(sources))

print("\nUNIQUE PROFILE URLS:", len(seen))
print("OVERLAPPING PROFILES:", overlaps)

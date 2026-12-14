
from pipeline import fetch_all_assets

records = fetch_all_assets()

print("Total API records:", len(records))

for record in records:
    print(record["asset_id"], record["risk_score"])


import sqlite3

conn = sqlite3.connect("assets.db")

print("Total unique assets:",
      conn.execute("SELECT COUNT(*) FROM cloud_assets").fetchone()[0])

print("\nAsset records:")

records = conn.execute("""
    SELECT asset_id, tenant_id, risk_score, region
    FROM cloud_assets
    ORDER BY asset_id
""").fetchall()

for record in records:
    print(record)

conn.close()

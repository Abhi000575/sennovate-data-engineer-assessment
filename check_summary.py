from pipeline import init_db, get_tenant_risk_summary

conn = init_db()

results = get_tenant_risk_summary(conn)

for row in results:
    print(row)

conn.close()

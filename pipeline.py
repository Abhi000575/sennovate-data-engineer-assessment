import json
import sqlite3
import requests
import re
import time

API_BASE_URL = "http://127.0.0.1:8000/api/v1/assets"
DB_PATH = "assets.db"


def init_db(db_path: str = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS asset_owners (owner_id TEXT PRIMARY KEY, owner_name TEXT NOT NULL, department TEXT NOT NULL)")
    cur.executemany("INSERT OR IGNORE INTO asset_owners VALUES (?, ?, ?)", [
        ("own-1", "Alice Sharma", "Security"), ("own-2", "Bob Verma",
                                                "Data Platform"), ("own-3", "Charlie Rao", "AI Engineering"),
    ])
    cur.execute("""
    CREATE TABLE IF NOT EXISTS cloud_assets (
        asset_id TEXT PRIMARY KEY,
        name TEXT,
        tenant_id TEXT,
        owner_id TEXT,
        provider TEXT,
        risk_score INTEGER,
        region TEXT,
        raw_metadata TEXT
    )
""")
    conn.commit()
    return conn


def fetch_all_assets(base_url: str = API_BASE_URL) -> list[dict]:
    all_records = []
    page = 1
    max_retries = 3

    while page is not None:
        for attempt in range(max_retries):
            try:
                response = requests.get(
                    base_url,
                    params={"page": page},
                    timeout=10
                )

                if response.status_code == 429:
                    wait_time = float(
                        response.headers.get("Retry-After", 1)
                    )
                    print(f"Rate limited. Waiting {wait_time} seconds...")
                    time.sleep(wait_time)
                    continue

                if response.status_code == 500:
                    print(f"Server error on page {page}. Retrying...")
                    time.sleep(2 ** attempt)
                    continue

                response.raise_for_status()

                payload = response.json()
                all_records.extend(payload.get("data", []))

                page = payload.get("next_page")
                break

            except requests.RequestException as error:
                if attempt == max_retries - 1:
                    raise

                print(f"Request failed: {error}. Retrying...")
                time.sleep(2 ** attempt)

        else:
            raise RuntimeError(
                f"Failed to retrieve page after {max_retries} attempts"
            )

    return all_records


def sanitize_data(value):
    if isinstance(value, dict):
        cleaned = {}

        for key, item in value.items():
            # Normalize key names: apiKey, api_key, API-KEY
            normalized_key = re.sub(
                r"[^a-z0-9]", "", key.lower()
            )

            sensitive_terms = (
                "apikey",
                "accesskey",
                "privatekey",
                "secret",
                "token",
                "password",
                "email",
                "credential",
            )

            if any(term in normalized_key for term in sensitive_terms):
                cleaned[key] = "[REDACTED]"

            elif normalized_key == "rawconfig" and isinstance(item, str):
                try:
                    parsed = json.loads(item)
                    cleaned[key] = sanitize_data(parsed)
                except json.JSONDecodeError:
                    cleaned[key] = "[REDACTED]"

            else:
                cleaned[key] = sanitize_data(item)

        return cleaned

    elif isinstance(value, list):
        return [sanitize_data(item) for item in value]

    elif isinstance(value, str):
        return re.sub(
            r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}",
            "[REDACTED]",
            value
        )

    return value


def clean_record(raw: dict) -> dict:
    # Sanitize the entire API record first
    safe_raw = sanitize_data(raw)

    # Handle missing or null metadata
    meta = safe_raw.get("metadata") or {}

    risk = safe_raw.get("risk_score")

    try:
        risk = int(risk) if risk is not None else None
    except (ValueError, TypeError):
        risk = None

    tenant = safe_raw.get("tenant_id") or ""

    return {
        "asset_id": safe_raw["asset_id"],
        "name": safe_raw["name"],
        "tenant_id": tenant.strip().lower(),
        "owner_id": safe_raw["owner_id"],
        "provider": safe_raw["provider"],
        "risk_score": risk,
        "region": meta.get("region"),
        "raw_metadata": json.dumps(meta),
    }


def save_assets(conn: sqlite3.Connection, records: list[dict]) -> None:
    cur = conn.cursor()

    query = """
        INSERT INTO cloud_assets (
            asset_id, name, tenant_id, owner_id,
            provider, risk_score, region, raw_metadata
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(asset_id) DO UPDATE SET
            name = excluded.name,
            tenant_id = excluded.tenant_id,
            owner_id = excluded.owner_id,
            provider = excluded.provider,
            risk_score = excluded.risk_score,
            region = excluded.region,
            raw_metadata = excluded.raw_metadata
    """

    for record in records:
        cur.execute(query, (
            record["asset_id"],
            record["name"],
            record["tenant_id"],
            record["owner_id"],
            record["provider"],
            record["risk_score"],
            record["region"],
            record["raw_metadata"]
        ))

    conn.commit()


def get_tenant_risk_summary(conn: sqlite3.Connection) -> list[tuple]:
    cur = conn.cursor()
    cur.execute("""
        SELECT a.tenant_id, o.department, COUNT(a.asset_id), ROUND(AVG(a.risk_score), 2)
        FROM cloud_assets a JOIN asset_owners o ON a.owner_id = o.owner_id
        GROUP BY a.tenant_id, o.department ORDER BY a.tenant_id, o.department
    """)
    return cur.fetchall()


def run_pipeline(db_path: str = DB_PATH, base_url: str = API_BASE_URL) -> None:
    conn = init_db(db_path)
    save_assets(conn, [clean_record(r) for r in fetch_all_assets(base_url)])
    conn.close()


if __name__ == "__main__":
    run_pipeline()
    print("Pipeline finished.")

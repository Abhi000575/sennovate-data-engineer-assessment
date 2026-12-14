
import json
import sqlite3

from pipeline import clean_record, init_db, save_assets


def sample_record():
    return {
        "asset_id": "ast-101",
        "name": "prod-ml-bucket",
        "tenant_id": "Tenant_A",
        "owner_id": "own-1",
        "provider": "AWS",
        "risk_score": 85,
        "metadata": {
            "region": "us-east-1",
            "api_key": "sk-live-12345",
            "contact_email": "alice@example.com"
        }
    }


def test_pii_and_secret_redaction():
    cleaned = clean_record(sample_record())

    metadata = json.loads(cleaned["raw_metadata"])

    assert metadata["api_key"] == "[REDACTED]"
    assert metadata["contact_email"] == "[REDACTED]"
    assert "sk-live-12345" not in cleaned["raw_metadata"]
    assert "alice@example.com" not in cleaned["raw_metadata"]


def test_database_idempotency(tmp_path):
    db_path = tmp_path / "test_assets.db"

    conn = init_db(str(db_path))

    record = clean_record(sample_record())

    save_assets(conn, [record])
    save_assets(conn, [record])

    count = conn.execute(
        "SELECT COUNT(*) FROM cloud_assets"
    ).fetchone()[0]

    assert count == 1

    conn.close()


def test_null_metadata_and_risk_score():
    raw = sample_record()
    raw["metadata"] = None
    raw["risk_score"] = None

    cleaned = clean_record(raw)

    assert cleaned["risk_score"] is None
    assert cleaned["region"] is None
    assert json.loads(cleaned["raw_metadata"]) == {}


def test_invalid_risk_score():
    raw = sample_record()
    raw["risk_score"] = "high"

    cleaned = clean_record(raw)

    assert cleaned["risk_score"] is None

"""Tests for autoapply/db.py — the Mongo port of the forked AutoApply's SQLite
db/database.py. Uses mongomock-motor (in-memory, Motor-compatible) instead of a
live Atlas connection, per Phase 2's "update the test suite's fixtures" step.

GridFS (autoapply/session_store.py) is NOT covered here — mongomock-motor
doesn't support it (see that module's docstring); its pure tar/encrypt/decrypt
logic is tested separately in test_autoapply_session_store.py, and the actual
GridFS I/O is verified against real Mongo in Phase 6's deploy check.
"""
from __future__ import annotations

import os

os.environ.setdefault("GROQ_API_KEY", "test-key")
os.environ.setdefault("APP_ENV", "dev")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
os.environ.setdefault("AUTOAPPLY_ENCRYPTION_KEY", "kf1V6M9m2h8p9q0r7s6t5u4v3w2x1y0z9a8b7c6d5e0=")

import pytest
from mongomock_motor import AsyncMongoMockClient

from autoapply import db as aa_db
from autoapply.config import AppConfig, SearchCriteria, UserProfile


@pytest.fixture(autouse=True)
async def mock_db():
    client = AsyncMongoMockClient()
    aa_db._client = client
    aa_db._db = client["autoapply_test"]
    await aa_db.init_indexes()
    yield aa_db._db
    aa_db._client = None
    aa_db._db = None


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------

async def test_save_and_get_application():
    app_id = await aa_db.save_application(
        external_id="ext1", platform="linkedin", job_title="Engineer",
        company="Acme", location="Remote", salary=None, apply_url="https://x",
        match_score=80, resume_path="r.pdf", cover_letter_path=None,
        cover_letter_text=None, status="applied", error_message=None,
    )
    assert app_id == 1

    app = await aa_db.get_application(app_id)
    assert app.job_title == "Engineer"
    assert app.status == "applied"
    assert isinstance(app.applied_at, str)


async def test_dedup_exists():
    await aa_db.save_application(
        external_id="ext1", platform="linkedin", job_title="Engineer",
        company="Acme", location=None, salary=None, apply_url="https://x",
        match_score=80, resume_path=None, cover_letter_path=None,
        cover_letter_text=None, status="applied", error_message=None,
    )
    assert await aa_db.exists("ext1", "linkedin") is True
    assert await aa_db.exists("ext1", "indeed") is False

    # duplicate (external_id, platform) should raise, mirroring the original
    # SQLite unique index (callers are expected to check `exists()` first).
    from pymongo.errors import DuplicateKeyError
    with pytest.raises(DuplicateKeyError):
        await aa_db.save_application(
            external_id="ext1", platform="linkedin", job_title="Dup",
            company="Acme", location=None, salary=None, apply_url="https://x",
            match_score=1, resume_path=None, cover_letter_path=None,
            cover_letter_text=None, status="applied", error_message=None,
        )


async def test_update_status_and_filtering():
    a1 = await aa_db.save_application(
        external_id="e1", platform="indeed", job_title="A", company="C1",
        location=None, salary=None, apply_url="u", match_score=90,
        resume_path=None, cover_letter_path=None, cover_letter_text=None,
        status="applied", error_message=None,
    )
    await aa_db.save_application(
        external_id="e2", platform="linkedin", job_title="B", company="C2",
        location=None, salary=None, apply_url="u", match_score=50,
        resume_path=None, cover_letter_path=None, cover_letter_text=None,
        status="rejected", error_message=None,
    )

    await aa_db.update_status(a1, "interview", notes="phone screen booked")
    app = await aa_db.get_application(a1)
    assert app.status == "interview"
    assert app.notes == "phone screen booked"

    applied_only = await aa_db.get_all_applications(status="interview")
    assert len(applied_only) == 1 and applied_only[0].id == a1

    search_hit = await aa_db.get_all_applications(search="B")
    assert len(search_hit) == 1 and search_hit[0].company == "C2"


# ---------------------------------------------------------------------------
# Resume versions
# ---------------------------------------------------------------------------

async def test_resume_versions_and_favorite():
    app_id = await aa_db.save_application(
        external_id="e1", platform="indeed", job_title="A", company="C1",
        location=None, salary=None, apply_url="u", match_score=90,
        resume_path=None, cover_letter_path=None, cover_letter_text=None,
        status="applied", error_message=None,
    )
    rv_id = await aa_db.save_resume_version(
        application_id=app_id, job_title="A", company="C1",
        resume_md_path="r.md", resume_pdf_path="r.pdf", match_score=90,
        llm_provider="groq", llm_model="llama",
    )
    versions, total = await aa_db.get_resume_versions()
    assert total == 1
    assert versions[0]["application_status"] == "applied"
    assert versions[0]["resume_pdf_exists"] is False  # nothing uploaded to GridFS

    assert await aa_db.toggle_favorite(rv_id) is True
    assert await aa_db.toggle_favorite(rv_id) is False


async def test_resume_metrics_by_provider():
    app_id = await aa_db.save_application(
        external_id="e1", platform="indeed", job_title="A", company="C1",
        location=None, salary=None, apply_url="u", match_score=90,
        resume_path=None, cover_letter_path=None, cover_letter_text=None,
        status="interview", error_message=None,
    )
    await aa_db.save_resume_version(
        application_id=app_id, job_title="A", company="C1",
        resume_md_path="r.md", resume_pdf_path="r.pdf", match_score=90,
        llm_provider="groq", llm_model="llama",
    )
    metrics = await aa_db.get_resume_metrics()
    assert metrics["total_versions"] == 1
    assert metrics["tailored_interview_rate"] == 100.0
    assert metrics["by_provider"] == [
        {"provider": "groq", "count": 1, "interview_rate": 100.0}
    ]


# ---------------------------------------------------------------------------
# Knowledge base + usage log / effectiveness
# ---------------------------------------------------------------------------

async def test_kb_entry_dedup_and_search():
    id1 = await aa_db.save_kb_entry(category="skills", text="Python expert")
    dup = await aa_db.save_kb_entry(category="skills", text="Python expert")
    assert id1 is not None and dup is None

    entries = await aa_db.get_kb_entries(search="python")
    assert len(entries) == 1
    assert entries[0]["id"] == id1


async def test_kb_usage_and_effectiveness():
    eid = await aa_db.save_kb_entry(category="skills", text="Rust")
    app_id = await aa_db.save_application(
        external_id="e1", platform="indeed", job_title="A", company="C1",
        location=None, salary=None, apply_url="u", match_score=90,
        resume_path=None, cover_letter_path=None, cover_letter_text=None,
        status="applied", error_message=None,
    )
    await aa_db.log_kb_usage([eid], application_id=app_id, scores={eid: 0.9})
    entry = await aa_db.get_kb_entry(eid)
    assert entry["usage_count"] == 1

    updated = await aa_db.update_kb_outcome(app_id, "interview")
    assert updated == 1
    entry = await aa_db.get_kb_entry(eid)
    assert entry["effectiveness_score"] == 1.0

    top = await aa_db.get_kb_effectiveness()
    assert top[0]["id"] == eid

    stats = await aa_db.get_reuse_stats()
    assert stats["total_assemblies"] == 1
    assert stats["interviews_from_kb"] == 1
    assert stats["top_categories"] == {"skills": 1}


async def test_soft_delete_excludes_from_active_search():
    eid = await aa_db.save_kb_entry(category="skills", text="Cobol")
    assert await aa_db.soft_delete_kb_entry(eid) is True
    assert await aa_db.get_kb_entries(active_only=True) == []
    assert len(await aa_db.get_kb_entries(active_only=False)) == 1


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------

async def test_role_dedup_returns_existing_id():
    r1 = await aa_db.save_role(title="SWE", company="Acme", start_date="2020-01-01")
    r2 = await aa_db.save_role(title="SWE", company="Acme", start_date="2020-01-01")
    assert r1 == r2


# ---------------------------------------------------------------------------
# Presets / custom templates / portal credentials
# ---------------------------------------------------------------------------

async def test_presets_crud():
    pid = await aa_db.save_preset("My preset", "[1,2,3]")
    preset = await aa_db.get_preset(pid)
    assert preset["name"] == "My preset"

    assert await aa_db.update_preset(pid, name="Renamed") is True
    preset = await aa_db.get_preset(pid)
    assert preset["name"] == "Renamed"

    assert await aa_db.delete_preset(pid) is True
    assert await aa_db.get_preset(pid) is None


async def test_custom_template_default_switch():
    t1 = await aa_db.save_custom_template("classic", "\\documentclass{...}", is_default=True)
    t2 = await aa_db.save_custom_template("modern", "\\documentclass{...}", is_default=True)

    assert (await aa_db.get_default_template())["id"] == t2
    assert await aa_db.set_default_template(t1) is True
    assert (await aa_db.get_default_template())["id"] == t1

    # upsert-by-name: saving "classic" again updates rather than duplicates
    t1_again = await aa_db.save_custom_template("classic", "\\documentclass{updated}")
    assert t1_again == t1
    assert (await aa_db.get_custom_template(t1))["tex_content"] == "\\documentclass{updated}"


async def test_portal_credentials_upsert_and_login_tracking():
    cid = await aa_db.save_portal_credential(
        domain="linkedin.com", portal_type="linkedin", username="me@x.com",
        password="encrypted-blob",
    )
    await aa_db.record_login_attempt("linkedin.com", success=True)
    await aa_db.record_login_attempt("linkedin.com", success=False)

    cred = await aa_db.get_portal_credential_by_domain("linkedin.com")
    assert cred["login_success_count"] == 1
    assert cred["login_failure_count"] == 1

    all_creds = await aa_db.get_all_portal_credentials()
    assert "password_hash" not in all_creds[0]

    # upsert: saving the same domain again updates the existing row, not a new one
    cid2 = await aa_db.save_portal_credential(
        domain="linkedin.com", portal_type="linkedin", username="new@x.com",
        password="new-blob",
    )
    assert cid2 == cid
    assert await aa_db.delete_portal_credential_by_domain("linkedin.com") is True


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------

async def test_analytics_summary_and_enhanced():
    await aa_db.save_application(
        external_id="e1", platform="indeed", job_title="A", company="C1",
        location=None, salary=None, apply_url="u", match_score=90,
        resume_path=None, cover_letter_path=None, cover_letter_text=None,
        status="interview", error_message=None,
    )
    await aa_db.save_application(
        external_id="e2", platform="indeed", job_title="B", company="C1",
        location=None, salary=None, apply_url="u", match_score=40,
        resume_path=None, cover_letter_path=None, cover_letter_text=None,
        status="applied", error_message=None,
    )

    summary = await aa_db.get_analytics_summary()
    assert summary["total"] == 2
    assert summary["by_platform"] == {"indeed": 2}
    assert summary["by_status"] == {"interview": 1, "applied": 1}

    enhanced = await aa_db.get_enhanced_analytics(days=30)
    assert enhanced["summary"]["total"] == 2
    assert enhanced["funnel"]["applied"] == 2  # "applied" status set includes interview too
    assert len(enhanced["score_distribution"]) == 10
    assert enhanced["top_companies"][0]["company"] == "C1"
    assert enhanced["top_companies"][0]["total"] == 2


# ---------------------------------------------------------------------------
# AppConfig (Mongo-backed, replaces ~/.autoapply/config.json)
# ---------------------------------------------------------------------------

async def test_config_round_trip_encrypts_api_key():
    assert await aa_db.is_first_run() is True

    config = AppConfig(
        profile=UserProfile(
            first_name="Ada", last_name="Lovelace", email="ada@x.com",
            phone="5551234", city="London", state="", bio="Mathematician",
        ),
        search_criteria=SearchCriteria(job_titles=["Engineer"], locations=["Remote"]),
    )
    config.llm.api_key = "sk-super-secret"
    await aa_db.save_config(config)

    raw = await aa_db._col("config").find_one({"_id": "app_config"})
    assert raw["llm"]["api_key"] != "sk-super-secret"  # stored encrypted

    loaded = await aa_db.load_config()
    assert loaded.llm.api_key == "sk-super-secret"  # decrypted on read
    assert loaded.profile.full_name == "Ada Lovelace"
    assert await aa_db.is_first_run() is False


# ---------------------------------------------------------------------------
# Watchdog heartbeat
# ---------------------------------------------------------------------------

async def test_heartbeat_write_and_read():
    assert await aa_db.get_heartbeat() is None
    await aa_db.write_heartbeat(status="running", applications_today=3)
    hb = await aa_db.get_heartbeat()
    assert hb["status"] == "running"
    assert hb["applications_today"] == 3
    assert isinstance(hb["ts"], str)

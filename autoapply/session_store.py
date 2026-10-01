"""GridFS-backed storage for the two things AutoApply used to keep on local
disk that can't survive Render's ephemeral filesystem:

1. The Playwright persistent browser profile (`launch_persistent_context`'s
   `user_data_dir` — cookies, local storage, cache; NOT just a cookie jar).
   Tarred, Fernet-encrypted, and stored as one GridFS file, replaced wholesale
   on each save. GridFS (not a plain document) because a real Chrome profile
   routinely exceeds Mongo's 16MB BSON document limit.
2. Generated resume/cover-letter PDFs — stored in Mongo per the owner's Phase-2
   decision (see docs/decisions.md's "Planned: AutoApply merge" section), keyed by the
   same `resume_pdf_path`/`cover_letter_path` string the SQLite schema already
   uses, so callers don't need to change how they reference a file.

Both buckets share the encryption in autoapply/crypto.py; PDFs are NOT
encrypted (they're not secrets, and encrypting would block browser-side
preview/download without a decrypt round trip) — only the browser profile is.
"""
from __future__ import annotations

import io
import tarfile
from pathlib import Path

from motor.motor_asyncio import AsyncIOMotorGridFSBucket

from autoapply.crypto import decrypt_bytes, encrypt_bytes
from autoapply.db import get_db

SESSION_FILENAME = "browser_profile.tar.enc"


def _profile_bucket() -> AsyncIOMotorGridFSBucket:
    return AsyncIOMotorGridFSBucket(get_db(), bucket_name="browser_sessions")


def _bucket(name: str) -> AsyncIOMotorGridFSBucket:
    return AsyncIOMotorGridFSBucket(get_db(), bucket_name=name)


# ---------------------------------------------------------------------------
# Generic blob storage — same GridFS-by-key pattern as the PDF helpers below,
# for anything else that used to be a plain file (job description HTML
# snapshots, uploaded documents' raw files, etc). `bucket` names a GridFS
# bucket (its own Mongo collection pair); `key` is what the SQLite schema
# already stores as a *_path string, unchanged, so callers don't need a new
# addressing scheme.
# ---------------------------------------------------------------------------

async def save_blob(bucket: str, key: str, data: bytes) -> None:
    b = _bucket(bucket)
    async for old in b.find({"filename": key}):
        await b.delete(old._id)
    await b.upload_from_stream(key, data)


async def load_blob(bucket: str, key: str) -> bytes | None:
    b = _bucket(bucket)
    async for doc in b.find({"filename": key}):
        stream = await b.open_download_stream(doc._id)
        return await stream.read()
    return None


async def blob_exists(bucket: str, key: str) -> bool:
    if not key:
        return False
    doc = await get_db()[f"{bucket}.files"].find_one({"filename": key}, {"_id": 1})
    return doc is not None


async def delete_blob(bucket: str, key: str) -> None:
    b = _bucket(bucket)
    async for old in b.find({"filename": key}):
        await b.delete(old._id)


# ---------------------------------------------------------------------------
# Pure tar/encrypt helpers — split out from the GridFS I/O below so they're
# unit-testable without a real Mongo (mongomock-motor, used elsewhere in this
# package's tests, doesn't support GridFS — see tests/test_autoapply_db.py).
# ---------------------------------------------------------------------------

def _tar_and_encrypt(profile_dir: Path) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(profile_dir, arcname=".")
    return encrypt_bytes(buf.getvalue())


def _decrypt_and_untar(encrypted: bytes, dest_dir: Path) -> None:
    raw = decrypt_bytes(encrypted)
    dest_dir.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
        tar.extractall(dest_dir, filter="data")


# ---------------------------------------------------------------------------
# Browser profile (encrypted tarball, single "latest" file per bucket)
# ---------------------------------------------------------------------------

async def save_browser_profile(profile_dir: Path) -> None:
    """Tar `profile_dir`, encrypt it, and store it in GridFS — replacing any
    previous save. Call on graceful shutdown and periodically while the bot
    loop runs, so a mid-session crash doesn't lose the whole login."""
    encrypted = _tar_and_encrypt(profile_dir)
    bucket = _profile_bucket()
    async for old in bucket.find({"filename": SESSION_FILENAME}):
        await bucket.delete(old._id)
    await bucket.upload_from_stream(SESSION_FILENAME, encrypted)


async def restore_browser_profile(profile_dir: Path) -> bool:
    """Fetch the latest saved profile and extract it into `profile_dir`.
    Returns False (leaving profile_dir empty/untouched) if nothing was saved
    yet — the caller falls back to a fresh, logged-out browser context."""
    bucket = _profile_bucket()
    latest = None
    async for doc in bucket.find({"filename": SESSION_FILENAME}).sort("uploadDate", -1):
        latest = doc
        break
    if latest is None:
        return False

    stream = await bucket.open_download_stream(latest._id)
    encrypted = await stream.read()
    _decrypt_and_untar(encrypted, profile_dir)
    return True


# ---------------------------------------------------------------------------
# Resume/cover-letter PDFs — keyed by the path string already used everywhere
# else (resume_pdf_path / cover_letter_path columns), so this is a drop-in
# replacement for filesystem reads/writes rather than a new addressing scheme.
# ---------------------------------------------------------------------------

async def save_pdf(path_key: str, data: bytes) -> None:
    await save_blob("resume_pdfs", path_key, data)


async def load_pdf(path_key: str) -> bytes | None:
    return await load_blob("resume_pdfs", path_key)


async def pdf_exists(path_key: str) -> bool:
    return await blob_exists("resume_pdfs", path_key)


async def delete_pdf(path_key: str) -> None:
    await delete_blob("resume_pdfs", path_key)


# ---------------------------------------------------------------------------
# Cloud run support (2026-10-02) — what a fresh Render instance needs that
# otherwise only exists on the owner's Mac. Deliberately NOT the whole browser
# profile (250MB locally): only the site session COOKIES (a few KB) move, and
# the two profile files generation depends on.
# ---------------------------------------------------------------------------

SESSION_BUCKET = "sessions"
SESSION_KEY = "browser_cookies"
PROFILE_FILES_BUCKET = "profile_files"
PROFILE_FILES = ("experiences/resume.txt", "base_resume.pdf")
RESUMES_BUCKET = "tailored_resumes"


async def save_session_cookies(cookies: list[dict]) -> None:
    """Encrypted (Fernet, AUTOAPPLY_ENCRYPTION_KEY) — these cookies ARE the
    owner's LinkedIn/Indeed login."""
    import json
    await save_blob(SESSION_BUCKET, SESSION_KEY, encrypt_bytes(json.dumps(cookies).encode()))


async def load_session_cookies() -> list[dict] | None:
    import json
    blob = await load_blob(SESSION_BUCKET, SESSION_KEY)
    if not blob:
        return None
    return json.loads(decrypt_bytes(blob).decode())


async def upload_profile_files(profile_dir: Path) -> list[str]:
    uploaded = []
    for rel in PROFILE_FILES:
        path = profile_dir / rel
        if path.exists():
            await save_blob(PROFILE_FILES_BUCKET, rel, path.read_bytes())
            uploaded.append(rel)
    return uploaded


async def restore_profile_files(profile_dir: Path) -> list[str]:
    """Write any MISSING profile file from Mongo (a fresh cloud disk)."""
    restored = []
    for rel in PROFILE_FILES:
        path = profile_dir / rel
        if path.exists():
            continue
        data = await load_blob(PROFILE_FILES_BUCKET, rel)
        if data:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            restored.append(rel)
    return restored


async def save_tailored_resume(application_id: int, data: bytes) -> None:
    await save_blob(RESUMES_BUCKET, f"{application_id}.pdf", data)


async def load_tailored_resume(application_id: int) -> bytes | None:
    return await load_blob(RESUMES_BUCKET, f"{application_id}.pdf")

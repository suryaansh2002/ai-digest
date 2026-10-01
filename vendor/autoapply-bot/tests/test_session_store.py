"""Tests for the pure tar/encrypt/decrypt logic in autoapply/session_store.py.
GridFS itself (the Mongo I/O around these helpers) isn't covered here — see
that module's docstring — this only proves the profile directory survives a
round trip through the same tar+encrypt+decrypt+untar path used before/after
a GridFS save/restore.
"""
from __future__ import annotations

import os

os.environ.setdefault("AUTOAPPLY_ENCRYPTION_KEY", "kf1V6M9m2h8p9q0r7s6t5u4v3w2x1y0z9a8b7c6d5e0=")

from autoapply.session_store import _decrypt_and_untar, _tar_and_encrypt


def test_tar_encrypt_round_trip(tmp_path):
    profile_dir = tmp_path / "profile"
    (profile_dir / "Default").mkdir(parents=True)
    (profile_dir / "Default" / "Cookies").write_bytes(b"fake-cookie-db")
    (profile_dir / "Preferences").write_text('{"some": "pref"}')

    encrypted = _tar_and_encrypt(profile_dir)
    assert encrypted != b""

    restore_dir = tmp_path / "restored"
    _decrypt_and_untar(encrypted, restore_dir)

    assert (restore_dir / "Default" / "Cookies").read_bytes() == b"fake-cookie-db"
    assert (restore_dir / "Preferences").read_text() == '{"some": "pref"}'


def test_wrong_key_fails_to_decrypt(tmp_path):
    profile_dir = tmp_path / "profile"
    profile_dir.mkdir()
    (profile_dir / "f").write_text("data")
    encrypted = _tar_and_encrypt(profile_dir)

    from cryptography.fernet import Fernet

    from autoapply import crypto
    from autoapply.config import settings

    original_key = settings.encryption_key
    settings.encryption_key = Fernet.generate_key().decode()
    crypto._cipher.cache_clear()
    try:
        import pytest
        from autoapply.crypto import EncryptionNotConfigured

        with pytest.raises(EncryptionNotConfigured):
            _decrypt_and_untar(encrypted, tmp_path / "restored2")
    finally:
        settings.encryption_key = original_key
        crypto._cipher.cache_clear()

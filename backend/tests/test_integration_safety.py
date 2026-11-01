"""Safety checks run without Docker or optional integration dependencies."""

import pytest

from integration.safety import isolated_environment, stop_arguments, validate_status


def local_status():
    return {
        "API_URL": "http://127.0.0.1:55111",
        "DB_URL": "postgresql://postgres:local@127.0.0.1:55112/postgres",
        "ANON_KEY": "local-anon",
        "SERVICE_ROLE_KEY": "local-service",
    }


def test_accepts_only_the_run_owned_endpoints():
    validate_status(local_status(), 55111, 55112)


def test_process_environment_removes_personal_settings_and_proxy_variants():
    parent = {
        "PATH": "runtime-path",
        "SUPABASE_ACCESS_TOKEN": "personal",
        "pocket_vapid_private_key": "personal",
        "VITE_SUPABASE_URL": "https://example.supabase.co",
        "https_proxy": "http://proxy.example.test",
    }
    assert isolated_environment(parent) == {
        "PATH": "runtime-path",
        "NO_PROXY": "127.0.0.1,localhost",
        "no_proxy": "127.0.0.1,localhost",
    }
    assert parent["SUPABASE_ACCESS_TOKEN"] == "personal"


@pytest.mark.parametrize(
    "field,value",
    [
        ("API_URL", "https://example.supabase.co"),
        ("API_URL", "http://127.0.0.1:54321"),
        ("DB_URL", "postgresql://postgres:local@db.example.test:55112/postgres"),
        ("DB_URL", "postgresql://postgres:local@127.0.0.1:54322/postgres"),
        ("DB_URL", "postgresql://postgres:local@127.0.0.1:55112/another_database"),
        ("ANON_KEY", ""),
        ("SERVICE_ROLE_KEY", ""),
    ],
)
def test_rejects_remote_or_unowned_targets_and_missing_keys(field, value):
    status = {**local_status(), field: value}
    with pytest.raises(ValueError):
        validate_status(status, 55111, 55112)


@pytest.mark.parametrize(
    "project", ["another-project", "", "pocket-test-", "pocket-test-../../other"]
)
def test_cleanup_refuses_unrelated_projects(project):
    with pytest.raises(ValueError):
        stop_arguments(project)


def test_cleanup_targets_one_generated_project_without_a_backup():
    assert stop_arguments("pocket-test-012345abcdef") == [
        "stop",
        "--project-id",
        "pocket-test-012345abcdef",
        "--no-backup",
    ]

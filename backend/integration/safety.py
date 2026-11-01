"""Checks that keep integration tests away from hosted or unrelated databases."""

import re
from collections.abc import Mapping
from urllib.parse import urlsplit


def isolated_environment(environment: Mapping[str, str]) -> dict[str, str]:
    result = {
        key: value
        for key, value in environment.items()
        if not key.upper().startswith(("POCKET_", "SUPABASE_", "VITE_"))
        and key.upper() not in {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"}
    }
    result.update(
        {"NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"}
    )
    return result


def validate_project_id(project_id: str) -> None:
    if not re.fullmatch(r"pocket-test-[0-9a-f]{12}", project_id):
        raise ValueError("Expected a disposable pocket-test project ID")


def validate_status(status: dict, api_port: int, db_port: int) -> None:
    api = urlsplit(status.get("API_URL", ""))
    database = urlsplit(status.get("DB_URL", ""))
    if api.scheme != "http" or api.hostname != "127.0.0.1" or api.port != api_port:
        raise ValueError("Integration API must be this run's loopback endpoint")
    if (
        database.scheme not in ("postgres", "postgresql")
        or database.hostname != "127.0.0.1"
        or database.port != db_port
        or database.path != "/postgres"
        or database.username != "postgres"
    ):
        raise ValueError("Integration database must be this run's loopback database")
    if not status.get("ANON_KEY") or not status.get("SERVICE_ROLE_KEY"):
        raise ValueError("Local Supabase did not return test credentials")


def stop_arguments(project_id: str) -> list[str]:
    validate_project_id(project_id)
    return ["stop", "--project-id", project_id, "--no-backup"]

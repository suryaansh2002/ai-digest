"""Tiny PostgREST client using the Supabase secret key. Only used inside services/, never logged or returned."""
import httpx

from ..config import Settings


class Admin:
    def __init__(self, settings: Settings):
        self.base = f"{settings.supabase_url}/rest/v1"
        self.headers = {"apikey": settings.supabase_service_role_key, "Content-Type": "application/json"}

    def get(self, table: str, **params: str) -> list[dict]:
        r = httpx.get(f"{self.base}/{table}", params=params, headers=self.headers, timeout=8)
        r.raise_for_status()
        return r.json()

    def insert(self, table: str, rows: list[dict]) -> None:
        headers = {**self.headers, "Prefer": "return=minimal"}
        httpx.post(f"{self.base}/{table}", json=rows, headers=headers, timeout=8).raise_for_status()

    def delete(self, table: str, **params: str) -> None:
        httpx.delete(f"{self.base}/{table}", params=params, headers=self.headers, timeout=8).raise_for_status()

    def patch(self, table: str, body: dict, **params: str) -> None:
        httpx.patch(f"{self.base}/{table}", params=params, json=body, headers=self.headers, timeout=8).raise_for_status()

    def patch_returning(self, table: str, body: dict, **params: str) -> list[dict]:
        """PATCH that returns the rows it actually changed (empty if the filters matched nothing)."""
        headers = {**self.headers, "Prefer": "return=representation"}
        r = httpx.patch(f"{self.base}/{table}", params=params, json=body, headers=headers, timeout=8)
        r.raise_for_status()
        return r.json()

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import Barrier
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from pocket_home.config import Settings
from pocket_home.services import notify
from pocket_home.services.supabase_admin import Admin

from .defects import KnownRegression

pytestmark = pytest.mark.integration


@dataclass
class Reminder:
    settings: Settings = field(repr=False)
    sent: list


@pytest.fixture
def reminder(home, monkeypatch):
    # Explicit values and no dotenv: only this session's disposable service is used.
    settings = Settings(
        _env_file=None,
        supabase_url=home.stack.api_url,
        supabase_anon_key=home.stack.anon_key,
        supabase_service_role_key=home.stack.secret_key,
    )
    response = home.stack.request(
        "POST",
        "/rest/v1/push_subscriptions",
        actor=home.owner,
        json={
            "user_id": home.owner.id,
            "endpoint": f"https://push.example.test/{uuid4().hex}",
            "p256dh": "local-key",
            "auth": "local-auth",
        },
    )
    assert response.status_code == 201
    assert home.post(home.partner).status_code == 201
    sent = []

    def send_one(_settings, subscription, payload):
        sent.append((subscription, payload))
        return "sent"

    monkeypatch.setattr(notify, "send_one", send_one)
    return Reminder(settings, sent)


def in_the_reminder_hour(home) -> datetime:
    """Today's 23:30 in the test house's own time zone, so the job is due whatever the real time is."""
    zone = ZoneInfo(home.current_room()["timezone"])
    return (
        datetime.now(zone)
        .replace(hour=23, minute=30, second=0, microsecond=0)
        .astimezone(UTC)
    )


def test_real_database_reminder_is_once_per_day_and_only_for_non_posters(
    home, reminder
):
    settings, sent = reminder.settings, reminder.sent
    admin = Admin(settings)
    now = in_the_reminder_hour(home)
    # Outside the reminder hour (noon in the house) nothing is claimed or sent, so the day is still open.
    zone = ZoneInfo(home.current_room()["timezone"])
    noon = now.astimezone(zone).replace(hour=12, minute=0).astimezone(UTC)
    assert notify.run_daily_reminder(settings, admin, noon) == {"rooms": 0, "sent": 0}
    assert home.current_room()["last_reminder_date"] is None and sent == []
    assert notify.run_daily_reminder(settings, admin, now) == {"rooms": 1, "sent": 1}
    assert notify.run_daily_reminder(settings, admin, now) == {"rooms": 0, "sent": 0}
    assert len(sent) == 1
    assert home.current_room()["last_reminder_date"] == home.today()


def test_overlapping_reminder_jobs_do_not_send_the_same_reminder_twice(home, reminder):
    settings, sent = reminder.settings, reminder.sent
    now = in_the_reminder_hour(home)
    both_read = Barrier(2, timeout=10)

    class OverlappingAdmin(Admin):
        def get(self, table, **params):
            rows = super().get(table, **params)
            if table == "rooms":
                both_read.wait()  # Both jobs read the actual unclaimed database row.
            return rows

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(
                notify.run_daily_reminder, settings, OverlappingAdmin(settings), now
            )
            for _ in range(2)
        ]
        results = [future.result(timeout=30) for future in futures]
    if sum(result["sent"] for result in results) == 2 and len(sent) == 2:
        raise KnownRegression("REG-008: both jobs sent the same user's daily reminder")
    assert sum(result["sent"] for result in results) == 1
    assert len(sent) == 1

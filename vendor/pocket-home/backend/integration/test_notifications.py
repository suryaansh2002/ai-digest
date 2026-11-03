import random
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest

from pocket_home.config import Settings
from pocket_home.services import fun, notify
from pocket_home.services.supabase_admin import Admin

pytestmark = pytest.mark.integration


@pytest.fixture
def subscribed(home, monkeypatch):
    """Both partners have a push subscription; sending is captured instead of reaching a push service."""
    settings = Settings(
        _env_file=None,
        supabase_url=home.stack.api_url,
        supabase_anon_key=home.stack.anon_key,
        supabase_service_role_key=home.stack.secret_key,
    )
    for index, actor in enumerate((home.owner, home.partner)):
        response = home.stack.request(
            "POST",
            "/rest/v1/push_subscriptions",
            actor=actor,
            json={
                "user_id": actor.id,
                "endpoint": f"https://push.example.test/{index}-{actor.id}",
                "p256dh": "local-key",
                "auth": "local-auth",
            },
        )
        assert response.status_code == 201
    sent: list = []
    monkeypatch.setattr(
        notify,
        "send_one",
        lambda _s, sub, payload: sent.append((sub.endpoint, payload)) or "sent",
    )
    return settings, sent


def make_hungry(home, pet_id, *, hours=18):
    home.stack.sql(
        "update public.pets set fullness=100, last_fed_at=now()-make_interval(hours => %s) where id=%s",
        (hours, pet_id),
    )


def test_hungry_pet_is_announced_once_to_both_players_then_cleared_after_feeding(
    home, subscribed
):
    settings, sent = subscribed
    admin = Admin(settings)
    pet = home.hatch()
    make_hungry(home, pet["id"])

    assert fun.run_hungry_pets(settings, admin) == {"rooms": 1, "sent": 2}
    assert {endpoint.split("-", 1)[1] for endpoint, _ in sent} == {
        home.owner.id,
        home.partner.id,
    }
    assert sent[0][1]["url"] == "/?tab=pets" and sent[0][1]["tag"] == "pet-hungry"
    assert home.stack.sql(
        "select hungry_notified_at is not null from public.pets where id=%s",
        (pet["id"],),
    ) == [(True,)]

    # Still hungry on later runs: no second announcement.
    assert fun.run_hungry_pets(settings, admin) == {"rooms": 0, "sent": 0}
    assert len(sent) == 2

    # Fed (fresh last_fed_at): the flag clears, and a later hunger episode is announced again.
    home.stack.sql(
        "update public.pets set fullness=100, last_fed_at=now() where id=%s",
        (pet["id"],),
    )
    assert fun.run_hungry_pets(settings, admin) == {"rooms": 0, "sent": 0}
    assert home.stack.sql(
        "select hungry_notified_at is null from public.pets where id=%s", (pet["id"],)
    ) == [(True,)]
    later = datetime.now(UTC) + timedelta(hours=19)
    assert fun.run_hungry_pets(settings, admin, later) == {"rooms": 1, "sent": 2}


def test_several_hungry_pets_give_one_combined_notification(home, subscribed):
    settings, sent = subscribed
    first, second = home.hatch(), home.hatch()
    make_hungry(home, first["id"])
    make_hungry(home, second["id"])
    assert fun.run_hungry_pets(settings, Admin(settings)) == {"rooms": 1, "sent": 2}
    assert {payload["body"] for _, payload in sent} == {
        "Two of your pets are getting hungry. A snack would be lovely."
    }


def test_overlapping_hunger_jobs_announce_a_pet_only_once(home, subscribed):
    settings, sent = subscribed
    pet = home.hatch()
    make_hungry(home, pet["id"])
    both_read = Barrier(2, timeout=10)

    class OverlappingAdmin(Admin):
        def get(self, table, **params):
            rows = super().get(table, **params)
            if table == "pets":
                both_read.wait()  # both jobs have read the pet as not yet announced
            return rows

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(fun.run_hungry_pets, settings, OverlappingAdmin(settings))
            for _ in range(2)
        ]
        results = [future.result(timeout=30) for future in futures]
    assert (
        sum(result["sent"] for result in results) == 2
    )  # one announcement to two people, not two
    assert len(sent) == 2


def test_fun_nudge_goes_to_one_member_and_remembers_the_message(home, subscribed):
    settings, sent = subscribed
    home.hatch()
    admin = Admin(settings)
    assert fun.run_fun_nudges(settings, admin, random.Random(4), chance=1.0) == {
        "rooms": 1,
        "sent": 1,
    }
    assert len(sent) == 1
    recorded = home.stack.sql(
        "select user_id::text, last_fun_message from public.room_members where last_fun_message is not null"
    )
    assert len(recorded) == 1
    assert recorded[0][1] in fun.FUN_MESSAGES
    assert recorded[0][0] in sent[0][0]
    assert "{" not in sent[0][1]["body"]

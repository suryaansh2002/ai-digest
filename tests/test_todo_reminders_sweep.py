"""todo_bot/reminders.py must remove persisted jobs this build no longer registers.

Until 2026-10-13 the sweep iterated `_scheduler.get_jobs()` BEFORE `start()`. With
APScheduler 3.x that only lists in-memory pending jobs (the Mongo jobstore is not
opened until start), so a stale `daily_reminder_*` doc from a build with task nags
on was never removed and kept firing. The sweep now deletes directly from the
jobstore collection. Verified here against an in-memory mongomock client — no
network, and never the shared `voice_todo` database.
"""
import mongomock
import pytest

from todo_bot import reminders
from todo_bot.config import settings as todo_settings

TEST_DB = "voice_todo_sweep_test"


@pytest.fixture
def jobstore(monkeypatch):
    fake = mongomock.MongoClient()
    monkeypatch.setattr(reminders, "MongoClient", lambda *a, **kw: fake)
    monkeypatch.setattr(todo_settings, "mongo_db", TEST_DB)
    col = fake[TEST_DB][reminders.JOBSTORE_COLLECTION]
    # Stale doc in APScheduler's own shape (unpicklable job_state on purpose: the sweep
    # must not depend on being able to load the job).
    col.insert_one({"_id": "daily_reminder_0800", "next_run_time": 1.0, "job_state": b"stale"})
    col.insert_one({"_id": "habit_card_0800", "next_run_time": 1.0, "job_state": b"stale"})
    reminders.stop_scheduler()   # clean slate; the async test stops its own scheduler
    return col


def test_remove_stale_jobs_deletes_only_unregistered_ids(jobstore):
    removed = reminders._remove_stale_jobs(jobstore.database.client, {"habit_card_0800"})
    assert removed == ["daily_reminder_0800"]
    assert {d["_id"] for d in jobstore.find()} == {"habit_card_0800"}


def test_remove_stale_jobs_never_raises(monkeypatch):
    class _Broken:
        def __getitem__(self, _):
            raise RuntimeError("no db")
    assert reminders._remove_stale_jobs(_Broken(), {"x"}) == []


async def test_start_scheduler_sweeps_the_persisted_store(jobstore):
    try:
        reminders.start_scheduler(task_nags=False, habit_cards=True)
        ids = {d["_id"] for d in jobstore.find({}, {"_id": 1})}
        assert "daily_reminder_0800" not in ids
        assert ids == {f"habit_card_{h:02d}{m:02d}" for h, m in todo_settings.habit_card_time_list}
        assert reminders.habit_cards_live() is True
        assert reminders.reminders_live() is False
    finally:
        reminders.stop_scheduler()   # while the loop is still open (AsyncIOScheduler needs it)

"""Upgrade fixtures must remain pinned when later migrations are added."""

import pytest

from integration.migrations import migration_files


def test_default_discovers_all_migrations_but_rehearsal_uses_an_exact_prefix(tmp_path):
    names = ["0011_house_areas.sql", "0001_init.sql", "0010_fixes.sql"]
    for name in names:
        (tmp_path / name).write_text("select 1;", encoding="utf-8")
    (tmp_path / "notes.md").write_text("not a migration", encoding="utf-8")

    assert [path.name for path in migration_files(tmp_path)] == sorted(names)
    assert [path.name for path in migration_files(tmp_path, through="0010")] == [
        "0001_init.sql",
        "0010_fixes.sql",
    ]


@pytest.mark.parametrize("baseline", ["0009", "9999", "", "../0010", "0010_fixes.sql"])
def test_unknown_baselines_fail_instead_of_quietly_running_the_wrong_schema(
    tmp_path, baseline
):
    (tmp_path / "0010_fixes.sql").touch()
    with pytest.raises(ValueError, match="Unknown migration baseline"):
        migration_files(tmp_path, through=baseline)


@pytest.mark.parametrize(
    "names,message",
    [
        (["0010_a.sql", "0010_b.sql"], "Duplicate migration version"),
        (["unversioned.sql"], "Invalid migration filename"),
    ],
)
def test_ambiguous_or_unversioned_migrations_fail_before_service_startup(
    tmp_path, names, message
):
    for name in names:
        (tmp_path / name).touch()
    with pytest.raises(ValueError, match=message):
        migration_files(tmp_path)

"""Focused #22 SQL rehearsal in ONE owned scratch container; no Supabase/API.

Run from the repo root after permission to use Docker. All SQL uses stdin and
psql arguments, never shell interpolation. Uses local test stubs, not real JWT
or PostgREST: those checks remain in later browser/integration phases.
"""

import argparse
import concurrent.futures
import hashlib
import html
import json
import subprocess
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SQL = ROOT / "backend/supabase"
OUT = ROOT / "docs/issue-22/phase-2"
MIGRATIONS = sorted((SQL / "migrations").glob("*.sql"))
TARGET = SQL / "migrations/0027_object_state.sql"
OWNER = "42700000-0000-4000-8000-000000000001"
PARTNER = "42700000-0000-4000-8000-000000000002"
SUITES = ["object_state_test.sql", "furniture_rotation_test.sql", "sell_back_test.sql"]


def fresh_fingerprint():
    paths = [
        *MIGRATIONS,
        SQL / "seed_catalog.sql",
        SQL / "tests/stubs.sql",
        *(SQL / "tests" / name for name in SUITES),
    ]
    return hashlib.sha256(b"".join(path.read_bytes() for path in paths)).hexdigest()


def write_preview(results):
    rows = "".join(
        f"<tr><td>{html.escape(step['name'])}</td><td>{'ON' if step['is_on'] else 'OFF'}</td>"
        f"<td>{step['state_version']}</td><td>{step['placement_version']}</td><td>{step['tile_x']}</td><td>{step['coins']}</td></tr>"
        for step in results["steps"]
    )
    checks = "".join(
        f"<li>{html.escape(check['name'])} — passed{' (preserved)' if check.get('reused') else ''}</li>"
        for check in results["checks"]
    )
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Phase 2 — shared object foundation</title>
<style>body{{font:16px/1.6 system-ui;color:#473548;background:#f4edfa;max-width:1000px;margin:auto;padding:24px}}
section{{background:white;padding:20px;border-radius:14px;margin:20px 0}}table{{border-collapse:collapse;width:100%}}td,th{{padding:10px;border-bottom:1px solid #e7dce9;text-align:left}}.scroll{{overflow:auto}}small{{color:#74627a}}</style>
<p>POCKET HOME / PHASE 2</p><h1>Remember the switch. Keep the furniture move.</h1>
<p>Actual disposable Postgres results. No live house or app data was changed.</p>
<section><h2>Independent revisions, unchanged wallet</h2><div class="scroll"><table>
<thead><tr><th>Verified step</th><th>Power</th><th>State revision</th><th>Placement revision</th><th>Tile X</th><th>Coins</th></tr></thead>
<tbody>{rows}</tbody></table></div></section>
<section><h2>Verified database boundaries</h2><ul>{checks}</ul>
<p>Exactly one owned scratch container at a time; removed afterward. Previously passed unchanged SQL suites were preserved.</p>
<small>Uses local auth/storage stubs. Real JWT/PostgREST, partner Realtime, Phaser and physical iPhone checks belong to later phases. These rows are database results, not screenshots or a simulated app.</small></section>
<section><h2>Next: Phase 3</h2><p>Wire the six lamps and fireplace into real room controls, shared rendering and accessible interactions. No new room controls are enabled by Phase 2 alone.</p>
<p><a href="../phase-1/index.html">Approved art and sound gallery</a> · <a href="results.json">Raw SQL receipt</a></p></section></html>"""
    (OUT / "preview.html").write_text(page, encoding="utf-8")


def run(args, *, source=None, check=True, timeout=60):
    result = subprocess.run(
        args,
        check=False,  # the caller below reports the exit code and output itself
        input=source,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if check and result.returncode:
        raise RuntimeError(result.stderr or result.stdout)
    return result


def main(resume=False, output=None):
    global OUT
    if output is not None:
        OUT = Path(output).resolve()
    name = f"pocket-object-check-{uuid.uuid4().hex[:12]}"
    created = False
    results = {
        "scope": "scratch Postgres with local auth/storage stubs; no real JWT/API/browser",
        "steps": [],
        "checks": [],
        "fresh_fingerprint": fresh_fingerprint(),
    }
    previous = json.loads((OUT / "results.json").read_text()) if resume else None
    reuse_fresh = bool(
        previous
        and previous.get("fresh_fingerprint") == results["fresh_fingerprint"]
        and all(
            any(
                check["name"] == name and check["passed"]
                for check in previous["checks"]
            )
            for name in SUITES
        )
    )
    if resume and not reuse_fresh:
        raise RuntimeError(
            "Cannot reuse fresh checks: SQL inputs changed or receipt is incomplete"
        )

    def sql(database, source, *, check=True):
        return run(
            [
                "docker",
                "exec",
                "-i",
                name,
                "psql",
                "-X",
                "-qAt",
                "-U",
                "postgres",
                "-d",
                database,
                "-v",
                "ON_ERROR_STOP=1",
            ],
            source=source,
            check=check,
        )

    def query(database, source):
        return json.loads(sql(database, source).stdout.strip())

    def apply(database, file):
        sql(database, "begin;\n" + file.read_text(encoding="utf-8") + "\ncommit;")

    def prepare(database, modern):
        sql("postgres", f"create database {database};")
        stubs = (SQL / "tests/stubs.sql").read_text()
        # Roles are cluster-wide, while auth/storage schemas are per database.
        if query(
            "postgres",
            "select to_json(exists(select 1 from pg_roles where rolname='authenticated'));",
        ):
            stubs = stubs.replace(
                "create role anon nologin; create role authenticated nologin;", ""
            )
        sql(database, stubs)
        for migration in MIGRATIONS:
            if modern or migration != TARGET:
                apply(database, migration)
        apply(database, SQL / "seed_catalog.sql")

    def snapshot():
        return query(
            "object_upgrade",
            """select json_build_object(
          'house',(select to_jsonb(h)-'object_contract_version' from public.rooms h limit 1),
          'items',(select jsonb_agg(to_jsonb(i)-'is_on'-'media_key'-'state_version' order by id) from public.items i),
          'areas',(select jsonb_agg(to_jsonb(a) order by id) from public.areas a),
          'catalog',(select jsonb_agg(to_jsonb(c)-'object_action'-'object_media_keys' order by key) from public.catalog c));""",
        )

    def checkpoint(label):
        row = query(
            "object_upgrade",
            """select json_build_object('is_on',is_on,'media_key',media_key,
           'state_version',state_version,'placement_version',placement_version,'tile_x',tile_x,
           'coins',(select coins from public.rooms where id=i.room_id)) from public.items i where item_key='lamp_cream';""",
        )
        results["steps"].append({"name": label, **row})
        return row

    def act(body, user=OWNER):
        return f"begin; set local role authenticated; select set_config('request.jwt.claim.sub','{user}',true); {body}; commit;"

    target_item = "(select id from public.items where item_key='lamp_cream')"
    target_house = "(select id from public.rooms limit 1)"
    try:
        run(["docker", "info", "--format", "{{.ServerVersion}}"], timeout=8)
        run(
            [
                "docker",
                "run",
                "--detach",
                "--rm",
                "--name",
                name,
                "--memory",
                "384m",
                "--cpus",
                "1",
                "--label",
                "pocket-home.owner=issue22-check",
                "--env",
                "POSTGRES_PASSWORD=disposable-only",
                "postgres:16-alpine",
            ],
            timeout=120,
        )
        created = True
        for _ in range(30):
            ready = run(
                [
                    "docker",
                    "exec",
                    name,
                    "pg_isready",
                    "-h",
                    "127.0.0.1",
                    "-U",
                    "postgres",
                ],
                check=False,
            )
            if ready.returncode == 0:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("Scratch Postgres did not become ready")
        if not reuse_fresh:
            prepare("object_fresh", True)
        for suite in SUITES:
            if not reuse_fresh:
                sql("object_fresh", (SQL / "tests" / suite).read_text())
            results["checks"].append(
                {"name": suite, "passed": True, "reused": reuse_fresh}
            )
        print(
            "Reused unchanged fresh SQL suites"
            if reuse_fresh
            else "Fresh schema and three affected SQL suites passed",
            flush=True,
        )
        prepare("object_upgrade", False)
        sql(
            "object_upgrade",
            f"""insert into auth.users(id,email) values
          ('{OWNER}','upgrade-owner@example.test'),('{PARTNER}','upgrade-partner@example.test');
          {act("select public.create_room('Upgrade fixture','UTC')")}
          insert into public.room_members(room_id,user_id) select id,'{PARTNER}' from public.rooms;
          {act(f"select public.buy_item({target_house},'lamp_cream')")}
          {act(f"select public.set_item_placement_v2({target_house},{target_item},(select id from public.areas where template_key='living_room'),true,3::smallint,5::smallint,false,0::smallint,0)")}
        """,
        )
        assert query(
            "object_upgrade", "select to_json(count(*)=2) from public.room_members;"
        ), "Both race participants must be members"
        before = snapshot()
        partial = sql(
            "object_upgrade",
            "begin; alter table public.items add column is_on boolean;\n"
            + TARGET.read_text(),
            check=False,
        )
        assert partial.returncode and "partial_object_schema" in partial.stderr
        assert snapshot() == before
        results["checks"].append(
            {
                "name": "partial schema rejected and transaction rolled back",
                "passed": True,
            }
        )
        apply("object_upgrade", TARGET)
        assert snapshot() == before, (
            "Upgrade changed existing house, layout, catalogue prices or wallet"
        )
        initial = checkpoint("After populated upgrade")
        assert initial["is_on"] is False and initial["state_version"] == 0
        sql(
            "object_upgrade",
            act(
                f"select public.set_item_state({target_house},{target_item},true,null,0,1)"
            ),
        )
        lit = checkpoint("Owner switches ON")
        assert (
            lit["is_on"] is True
            and lit["state_version"] == 1
            and lit["placement_version"] == 1
        )
        apply("object_upgrade", TARGET)
        assert checkpoint("Migration replay retains ON") == lit
        results["checks"].append(
            {"name": "populated upgrade and state-preserving replay", "passed": True}
        )
        # Two real DB sessions contend on the same revision. One wins; one conflicts.
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [
                pool.submit(
                    sql,
                    "object_upgrade",
                    act(
                        f"select public.set_item_state({target_house},{target_item},false,null,1,1); select pg_sleep(0.2)",
                        user,
                    ),
                    check=False,
                )
                for user in (OWNER, PARTNER)
            ]
            race = [job.result() for job in jobs]
        assert sorted(result.returncode == 0 for result in race) == [False, True]
        assert "item_state_conflict" in next(
            result.stderr for result in race if result.returncode
        ), [result.stderr for result in race]
        off = checkpoint("Two partners race: one OFF, one conflict")
        assert off["is_on"] is False and off["state_version"] == 2
        results["checks"].append(
            {"name": "two-session same-revision race", "passed": True}
        )
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            change = pool.submit(
                sql,
                "object_upgrade",
                act(
                    f"select public.set_item_state({target_house},{target_item},true,null,2,1)",
                    OWNER,
                ),
                check=False,
            )
            move = pool.submit(
                sql,
                "object_upgrade",
                act(
                    f"select public.set_item_placement_v2({target_house},{target_item},(select id from public.areas where template_key='living_room'),true,4::smallint,5::smallint,false,0::smallint,1)",
                    PARTNER,
                ),
                check=False,
            )
            power_result, move_result = change.result(), move.result()
        assert move_result.returncode == 0
        moved = checkpoint("Power versus move preserves both revision groups")
        assert moved["placement_version"] == 2 and moved["tile_x"] == 4
        assert moved["is_on"] == (power_result.returncode == 0)
        assert moved["state_version"] == (3 if power_result.returncode == 0 else 2)
        if power_result.returncode:
            assert "item_placement_conflict" in power_result.stderr
        assert all(step["coins"] == initial["coins"] for step in results["steps"])
        results["checks"].append(
            {
                "name": "two-session power versus placement race; wallet unchanged",
                "passed": True,
            }
        )
        results["status"] = "passed"
    finally:
        if created:
            run(["docker", "rm", "--force", name])
        results["owned_container_removed"] = created
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "results.json").write_text(
            json.dumps(results, indent=2) + "\n", encoding="utf-8"
        )
        if results.get("status") == "passed":
            write_preview(results)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Reuse passed fresh SQL suites only when their SQL input hashes match",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Evidence directory; local gates use ignored test-results",
    )
    args = parser.parse_args()
    main(args.resume, args.output)

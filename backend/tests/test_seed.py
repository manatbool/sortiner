import asyncio

from seed import seed

EXPECTED = {
    "plant_settings": 1,
    "areas": 15,
    "roles": 6,
    "staff": 16,
    "shift_templates": 3,
    "weekly_schedule": 15,
    "calendar_exceptions": 1,
    "attendance": 0,
    "events": 0,
    "orders": 3,
    "skids": 2,
}


def counts(repos):
    return {name: len(getattr(repos, name).docs) for name in EXPECTED}


def test_seed_is_idempotent(repos):
    asyncio.run(seed(repos))
    assert counts(repos) == EXPECTED
    ids = [d["id"] for d in repos.staff.docs]

    asyncio.run(seed(repos))
    assert counts(repos) == EXPECTED
    assert [d["id"] for d in repos.staff.docs] == ids


def test_reseed_keeps_changed_timezone(repos):
    asyncio.run(seed(repos))
    repos.plant_settings.docs[0]["timezone"] = "Europe/Madrid"
    asyncio.run(seed(repos))
    assert repos.plant_settings.docs[0]["timezone"] == "Europe/Madrid"

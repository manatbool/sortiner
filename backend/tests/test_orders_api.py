from datetime import datetime, timezone

import pytest
from conftest import staff_doc

from app.services import orders

# Tuesday 10:00 and Saturday noon in America/New_York
TUESDAY = datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc)
SATURDAY = datetime(2026, 12, 19, 17, 0, tzinfo=timezone.utc)
ORDER = {
    "orderNo": "T-1", "customer": "Test Co", "material": "Steel",
    "thickness": 2, "line": "LASER", "priority": "NORMAL",
}
SKID = {
    "label": "T-1-A", "piecesPerPackage": 10, "container": "SKID", "paper": ["TOP"],
    "cornerProtectors": True, "stretchFilm": False, "weightClass": "LIGHT",
    "handling": "EASY", "skeleton": "NONE",
}


@pytest.fixture
def now(monkeypatch):
    value = [TUESDAY]
    monkeypatch.setattr(orders, "clock", lambda: value[0])
    return value


@pytest.fixture
def client(make_client, sign_in, now):
    signed = make_client()
    signed.headers.update(sign_in(signed, "F-012"))
    return signed


def laser(repos, code="L2"):
    return next(a["id"] for a in repos.areas.docs if a["code"] == code)


def order_id(repos, number):
    return next(o["id"] for o in repos.orders.docs if o["orderNo"] == number)


def new_order(client, number="T-1", **changes):
    body = {**ORDER, "orderNo": number, **changes}
    return client.post("/api/orders", json=body).json()["id"]


def start(client, order, laser_id, mode="TABLE"):
    return client.post(f"/api/orders/{order}/start", json={"laserId": laser_id, "packingMode": mode})


def finish(client, order):
    return client.post(f"/api/orders/{order}/finish")


def add_skid(client, order, **changes):
    return client.post(f"/api/orders/{order}/skids", json={**SKID, **changes})


def outcome(response):
    return response.status_code, response.json()


def conflict(detail):
    return 409, {"detail": detail}


INVALID = (422, {"detail": "Invalid request"})
CALLS = [
    ("POST", "/api/orders", ORDER),
    ("GET", "/api/orders", None),
    ("GET", "/api/orders/x", None),
    ("POST", "/api/orders/x/start", {"laserId": "x", "packingMode": "TABLE"}),
    ("POST", "/api/orders/x/finish", None),
    ("POST", "/api/orders/x/skids", SKID),
    ("GET", "/api/orders/x/skids", None),
    ("GET", "/api/skids/x", None),
    ("GET", "/api/lasers/status", None),
]


@pytest.mark.parametrize("method, path, body", CALLS)
def test_roles(make_client, sign_in, method, path, body):
    client = make_client()
    assert client.request(method, path, json=body).status_code == 401
    headers = sign_in(client, "ST-201", "PACKING")
    assert client.request(method, path, json=body, headers=headers).status_code == 403


def test_laser_operator_reads_and_starts_but_cannot_create(make_client, sign_in, repos, now):
    client = make_client()
    headers = sign_in(client, "ST-109")
    assert client.post("/api/orders", json=ORDER, headers=headers).status_code == 403
    client.headers.update(headers)
    assert len(client.get("/api/orders").json()) == 3
    assert start(client, order_id(repos, "SO-1001"), laser(repos)).status_code == 200


def test_create_start_capture_and_events(client, repos):
    order = new_order(client)
    assert client.get(f"/api/orders/{order}").json()["status"] == "WAITING"
    started = start(client, order, laser(repos)).json()
    assert (started["status"], started["packingMode"]) == ("CUTTING", "TABLE")
    skid = add_skid(client, order, needsCrane=True, paper=[]).json()
    assert (skid["status"], skid["packingMode"], skid["paper"]) == ("CAPTURED", "TABLE", [])
    assert client.get(f"/api/skids/{skid['id']}").json() == skid
    assert client.get(f"/api/orders/{order}/skids").json() == [skid]
    events = repos.events.docs
    assert [e["type"] for e in events] == ["ORDER_CREATED", "ORDER_STARTED", "SKID_CAPTURED"]
    actor = staff_doc(repos, "F-012")["id"]
    for event in events:
        assert (event["actorId"], event["at"], event["outsideShift"]) == (actor, TUESDAY, False)
        assert event["shiftDate"] == "2026-12-15" and event["shiftId"]


def test_busy_laser_and_two_lasers_for_one_operator(client, repos):
    first, second = new_order(client), new_order(client, "T-2")
    assert start(client, first, laser(repos)).status_code == 200
    assert outcome(start(client, second, laser(repos))) == conflict("Laser busy")
    assert outcome(start(client, first, laser(repos, "L3"))) == conflict("Order already started")
    assert start(client, second, laser(repos, "L3")).status_code == 200


def test_finish_frees_the_laser(client, repos):
    first, second = new_order(client), new_order(client, "T-2")
    assert outcome(finish(client, first)) == conflict("Order is not cutting")
    start(client, first, laser(repos))
    assert finish(client, first).json()["status"] == "CUT_DONE"
    event = repos.events.docs[-1]
    assert (event["type"], event["shiftDate"]) == ("ORDER_FINISHED", "2026-12-15")
    assert outcome(finish(client, first)) == conflict("Order is not cutting")
    assert add_skid(client, first).status_code == 201
    assert start(client, second, laser(repos)).status_code == 200


def test_seeded_order_can_be_finished(client, repos):
    assert finish(client, order_id(repos, "SO-1000")).status_code == 200
    assert start(client, order_id(repos, "SO-1001"), laser(repos, "L1")).status_code == 200


def test_outside_a_shift(client, repos, now):
    now[0] = SATURDAY
    order = new_order(client)
    assert start(client, order, laser(repos)).status_code == 200
    assert add_skid(client, order).status_code == 201
    assert finish(client, order).status_code == 200
    assert len(repos.events.docs) == 4
    for event in repos.events.docs:
        assert (event["shiftDate"], event["shiftId"], event["outsideShift"]) == (None, None, True)


def test_press_order_cannot_start_on_a_laser(client, repos):
    response = start(client, order_id(repos, "SO-1002"), laser(repos))
    assert outcome(response) == conflict("Not a laser order")


def test_invalid_laser_and_waiting_order(client, repos):
    order = new_order(client)
    for bad in ("unknown", laser(repos, "PK1")):
        assert outcome(start(client, order, bad)) == INVALID
    assert outcome(add_skid(client, order)) == conflict("Order not started")


def test_crane_needs_table_packing(client, repos):
    order = new_order(client)
    start(client, order, laser(repos), "IN_LINE")
    assert outcome(add_skid(client, order, needsCrane=True)) == INVALID
    assert add_skid(client, order).json()["packingMode"] == "IN_LINE"


def test_duplicates(client, repos):
    order = new_order(client)
    response = client.post("/api/orders", json=ORDER)
    assert outcome(response) == conflict("Order number already exists")
    start(client, order, laser(repos))
    add_skid(client, order)
    assert outcome(add_skid(client, order)) == conflict("Label already exists")


@pytest.mark.parametrize(
    "path, base, change",
    [
        ("/api/orders", ORDER, {"line": "SAW"}),
        ("/api/orders", ORDER, {"priority": "URGENT"}),
        ("/api/orders", ORDER, {"thickness": 0}),
        ("/api/orders", ORDER, {"extra": 1}),
        ("start", {"laserId": "x"}, {"packingMode": "BOTH"}),
        ("skids", SKID, {"container": "BAG"}),
        ("skids", SKID, {"paper": ["NONE"]}),
        ("skids", SKID, {"paper": ["TOP", "TOP"]}),
        ("skids", SKID, {"paper": "TOP"}),
        ("skids", SKID, {"weightClass": "HUGE"}),
        ("skids", SKID, {"handling": "FRAGILE"}),
        ("skids", SKID, {"skeleton": "MEDIUM"}),
        ("skids", SKID, {"stretchFilm": "yes"}),
    ],
)
def test_invalid_options(client, repos, path, base, change):
    if not path.startswith("/"):
        path = f"/api/orders/{order_id(repos, 'SO-1000')}/{path}"
    assert outcome(client.post(path, json={**base, **change})) == INVALID


def test_laser_status_and_no_sensitive_fields(client, repos):
    lasers = client.get("/api/lasers/status").json()
    assert len(lasers) == 8
    busy = [x for x in lasers if x["order"]]
    assert [(x["code"], x["operator"], x["order"]["orderNo"]) for x in busy] == [
        ("L1", "Nadia Kowalski", "SO-1000")
    ]
    text = client.get("/api/lasers/status").text + client.get("/api/orders").text
    for word in ("employeeNo", "ST-104", "pinHash", "startedAt", "finishedAt", "startedBy"):
        assert word not in text


def test_unknown_ids(client):
    for path in ("/api/orders/x", "/api/orders/x/skids", "/api/skids/x"):
        assert outcome(client.get(path)) == (404, {"detail": "Not found"})

"""After a quiet spell the next visitor gets clean demo data; nobody is reset while using the app."""
import pytest

from app import fresh_demo, main
from app.routers import voice

H = {"X-Demo-User": "lakshmi"}


@pytest.fixture
def clock(monkeypatch, engine):
    now = {"t": 1000.0}
    monkeypatch.setattr(main, "engine", engine)  # the test database, never the real file
    monkeypatch.setattr(fresh_demo.time, "monotonic", lambda: now["t"])
    monkeypatch.setattr(fresh_demo, "_last_used", None)
    monkeypatch.setenv("DEMO_IDLE_RESET_MIN", "30")
    return now


def leave_a_mess(client):
    client.post("/dev/batches/3/status", json={"status": "recalled"}, headers=H)
    client.post("/agent/step", headers=H)
    voice._talks[1] = object()


def batch_13(client):
    return client.get("/public/batch/CP13-R9WX").json()["status"]


def test_next_visitor_after_a_quiet_spell_gets_a_clean_demo(client, clock):
    leave_a_mess(client)
    clock["t"] += 31 * 60
    assert client.get("/agent/case", headers=H).json()["state"] == "ONBOARDING"
    assert batch_13(client) == "active"
    assert voice._talks == {}


def test_no_reset_while_someone_is_using_it(client, clock):
    leave_a_mess(client)
    for _ in range(4):  # 80 minutes of use, never 30 quiet minutes
        clock["t"] += 20 * 60
        assert client.get("/agent/case", headers=H).json()["state"] == "RECIPE_CAPTURED"
    assert batch_13(client) == "recalled"
    voice.forget_talks()


def test_uptime_checks_and_qr_scans_do_not_reset_or_count_as_use(client, clock):
    leave_a_mess(client)
    for _ in range(8):  # 40 minutes of nothing but pings and scans
        clock["t"] += 5 * 60
        client.get("/health")
        assert batch_13(client) == "recalled"
    client.get("/me", headers=H)  # a real visitor
    assert batch_13(client) == "active"


def test_off_by_default(client, clock, monkeypatch):
    monkeypatch.delenv("DEMO_IDLE_RESET_MIN")
    leave_a_mess(client)
    clock["t"] += 99 * 60
    client.get("/me", headers=H)
    assert batch_13(client) == "recalled"
    voice.forget_talks()


def test_dev_reset_also_clears_the_voice_talk(client):
    voice._talks[1] = object()
    assert client.post("/dev/reset").status_code == 200
    assert voice._talks == {}

"""
Regression tests for kick_participant in routers/rooms.py.

Kicking a participant_id that does not exist (or was already removed) must
return 404 instead of silently succeeding with {"ok": True}. The host must
still be protected, and kicking a real guest must still work.

The database and other heavy imports are stubbed out, so this runs without
a live database or any external service:

    python test_kick_participant.py
"""
import sys
import types
from types import SimpleNamespace
from unittest.mock import MagicMock

# Stub the modules routers.rooms imports that need settings / a database /
# external services, before importing it.
_config = types.ModuleType("config")
_config.settings = SimpleNamespace(
    SECRET_KEY="test-secret", FRONTEND_URL="http://localhost:3000"
)
sys.modules.setdefault("config", _config)

_crud = MagicMock(name="crud")
_db = types.ModuleType("db")
_db.crud = _crud
sys.modules.setdefault("db", _db)
_db_session = types.ModuleType("db.session")
_db_session.get_db = lambda: None
sys.modules.setdefault("db.session", _db_session)

sys.modules.setdefault("vault", types.ModuleType("vault"))

_agent = types.ModuleType("agent")
sys.modules.setdefault("agent", _agent)
_mcp_client = types.ModuleType("agent.mcp_client")
_mcp_client.call_swiggy_tool = MagicMock()
sys.modules.setdefault("agent.mcp_client", _mcp_client)

from fastapi import HTTPException  # noqa: E402

from routers import rooms  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    assert cond, name


def _kick(participant):
    """Call kick_participant as the room host with crud stubbed out."""
    rooms.crud.reset_mock()
    rooms.crud.get_room.return_value = SimpleNamespace(
        id="room-1", host_user_id="host-1"
    )
    rooms.crud.get_participant.return_value = participant
    try:
        result = rooms.kick_participant(
            room_id="room-1",
            participant_id="participant-1",
            host_uid="host-1",
            db=MagicMock(),
        )
        return result, None
    except HTTPException as exc:
        return None, exc


def test_kick_unknown_participant_returns_404():
    print("\n[kick_participant: unknown participant]")
    result, exc = _kick(participant=None)
    check("unknown participant raises 404",
          exc is not None and exc.status_code == 404,
          f"result={result} exc={exc}")
    check("unknown participant is not deleted",
          not rooms.crud.delete_participant.called)


def test_kick_host_still_blocked():
    print("\n[kick_participant: host]")
    result, exc = _kick(participant=SimpleNamespace(id="participant-1", is_host=True))
    check("kicking the host raises 400",
          exc is not None and exc.status_code == 400,
          f"result={result} exc={exc}")
    check("host is not deleted", not rooms.crud.delete_participant.called)


def test_kick_guest_still_works():
    print("\n[kick_participant: guest]")
    result, exc = _kick(participant=SimpleNamespace(id="participant-1", is_host=False))
    check("kicking a guest returns ok", result == {"ok": True} and exc is None,
          f"result={result} exc={exc}")
    check("guest is deleted",
          rooms.crud.delete_participant.call_count == 1)


if __name__ == "__main__":
    for test in (
        test_kick_unknown_participant_returns_404,
        test_kick_host_still_blocked,
        test_kick_guest_still_works,
    ):
        try:
            test()
        except AssertionError:
            pass
    print(f"\n{'='*60}")
    print(f"  PASSED: {len(PASS)} / {len(PASS) + len(FAIL)}")
    if FAIL:
        print(f"  FAILED: {len(FAIL)}")
        for f in FAIL:
            print(f"    ✗ {f}")
    else:
        print("  All checks passed.")
    sys.exit(0 if not FAIL else 1)

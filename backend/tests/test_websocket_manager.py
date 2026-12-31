"""ConnectionManager 測試：同一用戶多條連接（多分頁、多裝置）"""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from app.websocket.manager import ConnectionManager


@pytest.fixture
def mgr() -> ConnectionManager:
    return ConnectionManager()


async def _connect(mgr: ConnectionManager, user_id: str) -> AsyncMock:
    """登記一條假連接（略過 Token 驗證，connect 的驗證由 test_websocket.py 涵蓋）"""
    websocket = AsyncMock()
    mgr.active_connections.setdefault(user_id, set()).add(websocket)
    mgr._socket_users[websocket] = user_id
    mgr.connection_heartbeats[websocket] = datetime.now(UTC)
    return websocket


class TestMultipleConnections:
    async def test_closing_old_tab_keeps_new_tab_connected(self, mgr):
        """關掉舊分頁不可以把新分頁一起斷線（舊實作一人一條連接，B 蓋掉 A 後 A 斷線會關到 B）"""
        tab_a = await _connect(mgr, "alice")
        tab_b = await _connect(mgr, "alice")

        await mgr.disconnect("alice", tab_a)

        assert mgr.active_connections["alice"] == {tab_b}
        tab_b.close.assert_not_awaited()
        assert await mgr.is_online("alice") is True
        assert tab_a not in mgr.connection_heartbeats
        assert tab_b in mgr.connection_heartbeats

    async def test_user_goes_offline_after_last_connection_closes(self, mgr):
        tab_a = await _connect(mgr, "alice")
        tab_b = await _connect(mgr, "alice")

        await mgr.disconnect("alice", tab_a)
        await mgr.disconnect("alice", tab_b)

        assert "alice" not in mgr.active_connections
        assert await mgr.is_online("alice") is False
        assert mgr._socket_users == {}
        assert mgr.connection_heartbeats == {}

    async def test_disconnect_without_websocket_closes_every_connection(self, mgr):
        """停權、改密碼：斷開該用戶所有連接，並帶上指定的關閉碼"""
        tab_a = await _connect(mgr, "alice")
        tab_b = await _connect(mgr, "alice")
        bob = await _connect(mgr, "bob")

        await mgr.disconnect("alice", code=1008, reason="Session revoked")

        tab_a.close.assert_awaited_once_with(code=1008, reason="Session revoked")
        tab_b.close.assert_awaited_once_with(code=1008, reason="Session revoked")
        bob.close.assert_not_awaited()
        assert "alice" not in mgr.active_connections
        assert await mgr.is_online("bob") is True

    async def test_disconnect_unknown_user_is_noop(self, mgr):
        await mgr.disconnect("nobody")
        assert mgr.active_connections == {}

    async def test_close_failure_does_not_leave_connection_registered(self, mgr):
        """對端已先關閉時 close 會丟例外，登記仍要清掉"""
        ws = await _connect(mgr, "alice")
        ws.close.side_effect = RuntimeError("already closed")

        await mgr.disconnect("alice", ws)

        assert "alice" not in mgr.active_connections

    async def test_personal_message_reaches_every_connection(self, mgr):
        tab_a = await _connect(mgr, "alice")
        tab_b = await _connect(mgr, "alice")

        await mgr.send_personal_message("alice", {"type": "notification_liked"})

        tab_a.send_json.assert_awaited_once_with({"type": "notification_liked"})
        tab_b.send_json.assert_awaited_once_with({"type": "notification_liked"})

    async def test_send_failure_drops_only_the_broken_connection(self, mgr):
        broken = await _connect(mgr, "alice")
        healthy = await _connect(mgr, "alice")
        broken.send_json.side_effect = RuntimeError("connection lost")

        await mgr.send_personal_message("alice", {"type": "ping"})

        assert mgr.active_connections["alice"] == {healthy}
        healthy.send_json.assert_awaited_once()


class TestMatchRooms:
    async def test_room_membership_is_per_connection(self, mgr):
        """A 分頁在聊天室、B 分頁不在：只有 A 分頁收到聊天室廣播"""
        tab_a = await _connect(mgr, "alice")
        tab_b = await _connect(mgr, "alice")
        await mgr.join_match_room("m1", "alice", tab_a)

        await mgr.send_to_match("m1", {"type": "new_message"})

        tab_a.send_json.assert_awaited_once_with({"type": "new_message"})
        tab_b.send_json.assert_not_awaited()
        assert mgr.is_user_in_room("m1", "alice") is True

    async def test_user_stays_in_room_until_last_connection_leaves(self, mgr):
        tab_a = await _connect(mgr, "alice")
        tab_b = await _connect(mgr, "alice")
        await mgr.join_match_room("m1", "alice", tab_a)
        await mgr.join_match_room("m1", "alice", tab_b)

        await mgr.leave_match_room("m1", "alice", tab_a)
        assert mgr.is_user_in_room("m1", "alice") is True

        await mgr.disconnect("alice", tab_b)
        assert mgr.is_user_in_room("m1", "alice") is False
        assert "m1" not in mgr.match_rooms

    async def test_exclude_user_skips_all_of_that_users_connections(self, mgr):
        alice_a = await _connect(mgr, "alice")
        alice_b = await _connect(mgr, "alice")
        bob = await _connect(mgr, "bob")
        for user_id, ws in (("alice", alice_a), ("alice", alice_b), ("bob", bob)):
            await mgr.join_match_room("m1", user_id, ws)

        await mgr.send_to_match("m1", {"type": "typing"}, exclude_user="alice")

        alice_a.send_json.assert_not_awaited()
        alice_b.send_json.assert_not_awaited()
        bob.send_json.assert_awaited_once_with({"type": "typing"})

    async def test_broadcast_continues_after_one_connection_fails(self, mgr):
        """廣播途中有連接失效被移除，其餘連接仍要收到"""
        sockets = []
        for user_id in ("alice", "bob", "carol"):
            ws = await _connect(mgr, user_id)
            await mgr.join_match_room("m1", user_id, ws)
            sockets.append(ws)
        for ws in sockets:
            ws.send_json.side_effect = None
        failing = next(iter(mgr.match_rooms["m1"]))
        failing.send_json.side_effect = RuntimeError("connection lost")

        await mgr.send_to_match("m1", {"type": "new_message"})

        delivered = [ws for ws in sockets if ws is not failing]
        assert all(ws.send_json.await_count == 1 for ws in delivered)
        assert failing not in mgr.match_rooms["m1"]

    async def test_join_ignores_connection_that_already_disconnected(self, mgr):
        """成員驗證（查 DB）期間連接已斷開：不可把失效連接留在聊天室"""
        ws = await _connect(mgr, "alice")
        await mgr.disconnect("alice", ws)

        await mgr.join_match_room("m1", "alice", ws)

        assert "m1" not in mgr.match_rooms

    async def test_send_to_empty_room_is_noop(self, mgr):
        await mgr.send_to_match("missing", {"type": "new_message"})


class TestHeartbeat:
    async def test_update_heartbeat_only_touches_that_connection(self, mgr):
        tab_a = await _connect(mgr, "alice")
        tab_b = await _connect(mgr, "alice")
        old = datetime.now(UTC) - timedelta(minutes=5)
        mgr.connection_heartbeats[tab_a] = old
        mgr.connection_heartbeats[tab_b] = old

        await mgr.update_heartbeat(tab_a)

        assert mgr.connection_heartbeats[tab_a] > old
        assert mgr.connection_heartbeats[tab_b] == old

    async def test_update_heartbeat_ignores_unknown_connection(self, mgr):
        await mgr.update_heartbeat(AsyncMock())
        assert mgr.connection_heartbeats == {}

    async def test_cleanup_drops_only_stale_connections(self, mgr):
        """同一用戶一條連接逾時、另一條正常：只清掉逾時的那條"""
        stale = await _connect(mgr, "alice")
        fresh = await _connect(mgr, "alice")
        mgr.connection_heartbeats[stale] = datetime.now(UTC) - timedelta(
            seconds=mgr.HEARTBEAT_TIMEOUT + 10
        )

        await mgr._cleanup_stale_connections()

        assert mgr.active_connections["alice"] == {fresh}
        stale.close.assert_awaited_once()
        fresh.close.assert_not_awaited()

    async def test_heartbeat_ping_goes_to_every_connection(self, mgr):
        tab_a = await _connect(mgr, "alice")
        tab_b = await _connect(mgr, "alice")

        await mgr._send_heartbeat_to_all()

        for ws in (tab_a, tab_b):
            [call] = ws.send_json.await_args_list
            assert call.args[0]["type"] == "ping"

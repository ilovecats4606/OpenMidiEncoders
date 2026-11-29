"""The app API, over a real WebSocket, with grandMA3 faked."""
import asyncio
import json
import socket

import aiohttp
import pytest

from openmidiencoders.api.server import API_VERSION, ApiServer
from openmidiencoders.network import Access


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def api(engine):
    server = ApiServer(engine, Access(), free_port())
    server.start()
    assert not server.error
    yield server
    server.stop()


async def receive(ws, kind, timeout=2.0):
    """The next message of a kind (others are skipped)."""
    while True:
        m = json.loads((await ws.receive(timeout=timeout)).data)
        if m["type"] == kind:
            return m


async def settle():
    await asyncio.sleep(0.15)


def run(coro):
    return asyncio.run(coro)


def test_welcome_and_input(api, engine):
    async def go():
        async with aiohttp.ClientSession() as s, s.ws_connect(api.address) as ws:
            welcome = await receive(ws, "welcome")
            assert welcome["api"] == API_VERSION and welcome["state"]["ma"]["state"] == "connected"
            await ws.send_json({"type": "hello", "name": "test pad"})
            await ws.send_json({"type": "press", "action": "key:STORE"})
            await ws.send_json({"type": "release", "action": "key:STORE"})
            await ws.send_json({"type": "turn", "action": "encoder:1:inner", "clicks": -2})
            await ws.send_json({"type": "set", "action": "fader:201", "value": 0.25})
            await settle()
            assert api.connected == [{"name": "test pad", "address": "127.0.0.1", "via": ""}]
    run(go())
    assert engine.injector.posted == [["k", 66, 1], ["k", 66, 0], ["t", 5, -2, 24, False]]
    assert engine.faders.values == [("f 201", 25.0)]


def test_rejections_go_to_the_sender(api):
    async def go():
        async with aiohttp.ClientSession() as s, s.ws_connect(api.address) as ws:
            await ws.send_json({"type": "press", "action": "key:NOPE"})
            assert (await receive(ws, "rejected"))["action"] == "key:NOPE"
            await ws.send_json({"type": "fly"})
            assert "unknown message type" in (await receive(ws, "rejected"))["reason"]
    run(go())


def test_actions_catalogue(api):
    async def go():
        async with aiohttp.ClientSession() as s, s.ws_connect(api.address) as ws:
            await ws.send_json({"type": "actions"})
            actions = (await receive(ws, "actions"))["actions"]
            ids = {a["id"]: a for a in actions}
            assert ids["key:STORE"]["input"] == "button" and ids["execkey:101"]["input"] == "button"
    run(go())


def test_disconnect_releases_held_keys(api, engine):
    async def go():
        async with aiohttp.ClientSession() as s:
            async with s.ws_connect(api.address) as ws:
                await ws.send_json({"type": "press", "action": "key:GO"})
                await settle()
            await settle()
    run(go())
    assert engine.injector.posted == [["k", 42, 1], ["k", 42, 0]]
    assert api.connected == []


def test_touch_frame_and_disconnect_lets_go(api, engine):
    async def go():
        async with aiohttp.ClientSession() as s:
            async with s.ws_connect(api.address) as ws:
                await ws.send_json({"type": "touch", "action": "fader:202", "down": True})
                await ws.send_json({"type": "touch", "action": "fader:special:2", "down": True})
                await ws.send_json({"type": "touch", "action": "fader:special:2", "down": False})
                await ws.send_json({"type": "touch", "action": "key:STORE", "down": True})
                assert "not a fader" in (await receive(ws, "rejected"))["reason"]
            await settle()
    run(go())
    assert engine.injector.posted == [["f", 101, 1], ["f", 391, 1], ["f", 391, 0], ["f", 101, 0]]


def test_fader_positions_skip_the_client_that_moved_the_fader(api, engine):
    report = "s;v=0.0.1;pg=1.1;se=1.2;f=500;m="

    async def go():
        async with aiohttp.ClientSession() as s, s.ws_connect(api.address) as mover, s.ws_connect(api.address) as other:
            await mover.send_json({"type": "set", "action": "fader:201", "value": 0.5})
            await settle()
            engine.plugin_line(report)
            assert (await receive(other, "faders"))["values"] == {"fader:201": 0.5}
            with pytest.raises(asyncio.TimeoutError):
                await receive(mover, "faders", timeout=0.3)
    run(go())


def test_status_is_broadcast(api, engine):
    async def go():
        async with aiohttp.ClientSession() as s, s.ws_connect(api.address) as ws:
            await receive(ws, "welcome")
            engine.emit("ma", {"state": "lost", "text": "grandMA3 has quit", "pid": 1, "version": ""})
            assert (await receive(ws, "ma"))["state"] == "lost"
    run(go())


def test_an_app_can_turn_the_desk_lock_off(api, engine):
    async def go():
        async with aiohttp.ClientSession() as s, s.ws_connect(api.address) as ws:
            await ws.send_json({"type": "options", "deskLock": False})
            await settle()
            assert engine.no_desk_lock == {"api:1"}
        await settle()
    run(go())
    assert engine.no_desk_lock == set()  # forgotten when the app disconnects


def test_only_the_chosen_networks_are_listened_on(engine):
    from openmidiencoders import network
    nets = network.networks()
    access = Access(lan=True, all_networks=False, networks=[])  # other computers allowed, but no network chosen
    server = ApiServer(engine, access, free_port())
    server.start()
    try:
        assert not server.error and set(server.sites.sites) == {"127.0.0.1"}
        for n in nets:
            with socket.socket() as c:
                c.settimeout(0.5)
                assert c.connect_ex((n.addresses[0], server.port)) != 0
    finally:
        server.stop()

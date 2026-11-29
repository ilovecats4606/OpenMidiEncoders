from __future__ import annotations

import asyncio
import itertools
import json
import threading
from concurrent.futures import ThreadPoolExecutor

from aiohttp import WSMsgType, web

from .. import APP_NAME, __version__, controls, network
from ..network import Access

API_VERSION = 1
DEFAULT_PORT = 47800


class ApiServer:
    def __init__(self, engine, access: Access | None = None, port: int = DEFAULT_PORT):
        self.engine = engine
        self.access = access or Access()
        self.port = port
        self.loop: asyncio.AbstractEventLoop | None = None
        self.runner: web.AppRunner | None = None
        self.sites: network.Sites | None = None
        self._watch: asyncio.Task | None = None
        # only touched on the server's event loop
        self.clients: dict[web.WebSocketResponse, str] = {}  # websocket -> source id
        self.names: dict[str, str] = {}  # source id -> client name
        self.peers: dict[str, str] = {}  # source id -> the client's address
        self.vias: dict[str, str] = {}  # source id -> the network it came in on ('' = this computer)
        self.connected: list[dict] = []  # [{"name", "address", "via"}]: replaced as a whole, safe to read anywhere
        self.ids = itertools.count(1)
        self.ready = threading.Event()
        self.error = ""
        self.thread: threading.Thread | None = None
        self.on_clients = lambda clients: None  # GUI hook: called with `connected` when it changes
        # one worker: messages reach grandMA3 in the order they were sent (a press before its release)
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="api-input")

    # ---- lifecycle -------------------------------------------------------------------------------
    def start(self):
        self.engine.subscribe(self._engine_event)
        self.thread = threading.Thread(target=self._serve, name="api", daemon=True)
        self.thread.start()
        self.ready.wait(5)

    def stop(self):
        self.engine.unsubscribe(self._engine_event)
        if self.loop and self.runner and self.loop.is_running():
            if self._watch:
                self.loop.call_soon_threadsafe(self._watch.cancel)
            for ws in list(self.clients):
                asyncio.run_coroutine_threadsafe(ws.close(), self.loop)
            asyncio.run_coroutine_threadsafe(self.runner.cleanup(), self.loop).result(5)
            self.loop.call_soon_threadsafe(self.loop.stop)
        if self.thread:
            self.thread.join(5)

    def _serve(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        app = web.Application()
        app.router.add_get("/ws", self._ws)
        app.router.add_get("/", self._info)
        self.runner = web.AppRunner(app, access_log=None)
        self.loop.run_until_complete(self.runner.setup())
        self.sites = network.Sites(self.runner, self.port)
        errors = self.loop.run_until_complete(self.sites.update(self.access.hosts()))
        main = network.EVERYWHERE if self.access.lan and self.access.all_networks else network.LOCAL
        if main in errors:
            self.error = f"API port {self.port} is not free: {errors[main]}"
            self.ready.set()
            self.loop.run_until_complete(self.runner.cleanup())
            self.loop.close()
            return
        self.ready.set()
        if self.access.watched:
            self._watch = self.loop.create_task(self._watch_networks())
        self.loop.run_forever()
        self.loop.close()

    @property
    def address(self) -> str:
        """The address for apps on this computer."""
        return f"ws://{network.LOCAL}:{self.port}/ws"

    async def _watch_networks(self):
        """Only some networks allowed: follow their adapters as they connect, disconnect or change address."""
        while True:
            await asyncio.sleep(network.WATCH_EVERY)
            hosts = await self.loop.run_in_executor(None, self.access.hosts)
            await self.sites.update(hosts)

    # ---- clients ---------------------------------------------------------------------------------
    async def _info(self, request):
        return web.json_response({"app": APP_NAME, "version": __version__, "api": API_VERSION, "ws": "/ws"})

    async def _ws(self, request):
        ws = web.WebSocketResponse(heartbeat=10)
        await ws.prepare(request)
        source = f"api:{next(self.ids)}"
        self.clients[ws] = source
        self.names[source] = "app"
        self.peers[source] = request.remote or ""
        local = (request.transport.get_extra_info("sockname") or ("",))[0] if request.transport else ""
        self.vias[source] = "" if network.is_local(self.peers[source]) else network.network_of(local)
        await ws.send_json({"type": "welcome", "app": APP_NAME, "version": __version__, "api": API_VERSION,
                            "state": self.engine.snapshot()})
        self._clients_changed()
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    m = json.loads(msg.data)
                except ValueError:
                    continue
                if not isinstance(m, dict):
                    continue
                if m.get("type") == "hello":
                    self.names[source] = str(m.get("name") or "app")[:40]
                    self._clients_changed()
                    continue
                if m.get("type") == "options":
                    if isinstance(m.get("deskLock"), bool):
                        self.engine.set_desk_lock(source, m["deskLock"])
                    continue
                reply = await self.loop.run_in_executor(self.worker, self._handle, source, m)
                if reply:
                    await ws.send_json(reply)
        finally:
            self.clients.pop(ws, None)
            await self.loop.run_in_executor(self.worker, self.engine.release_source, source)
            self.names.pop(source, None)
            self.peers.pop(source, None)
            self.vias.pop(source, None)
            self._clients_changed()
        return ws

    def _handle(self, source: str, m: dict) -> dict | None:
        """One client message (runs off the event loop: posting to grandMA3 is a blocking call)."""
        t = m.get("type")
        if t == "actions":
            return {"type": "actions", "actions": [
                {"id": a.id, "label": a.label, "group": a.group, "input": a.input}
                for a in controls.catalogue()]}
        action = str(m.get("action", ""))
        try:
            if t == "press":
                self.engine.press(source, action)
            elif t == "release":
                self.engine.release(source, action)
            elif t == "turn":
                self.engine.turn(source, action, int(m.get("clicks", 0)))
            elif t == "set":
                self.engine.set(source, action, float(m.get("value", 0)))
            elif t == "touch":
                self.engine.touch(source, action, bool(m.get("down")))
            else:
                return {"type": "rejected", "action": action, "reason": f"unknown message type {t!r}"}
        except (ValueError, TypeError) as e:
            return {"type": "rejected", "action": action, "reason": str(e)}
        return None

    def _clients_changed(self):  # on the event loop
        self.connected = [{"name": self.names.get(s, "app"), "address": self.peers.get(s, ""),
                           "via": self.vias.get(s, "")} for s in self.clients.values()]
        self.on_clients(self.connected)

    # ---- engine -> clients -----------------------------------------------------------------------
    def _engine_event(self, event: str, payload):
        msg = None
        if event == "faders":
            if self.loop and self.clients:
                self.loop.call_soon_threadsafe(self._send_faders, payload)
            return
        if event == "colors":
            msg = {"type": "colors", **payload}
        elif event == "keys":
            msg = {"type": "keys", "lit": payload}
        elif event == "encoderbar":
            msg = {"type": "encoderbar", **payload}
        elif event == "ma":
            msg = {"type": "ma", **payload}
        elif event == "plugin":
            msg = {"type": "plugin", **self.engine.snapshot()["plugin"]}
        if msg and self.loop and self.clients:
            data = json.dumps(msg)
            self.loop.call_soon_threadsafe(self._broadcast, data)

    def _send_faders(self, values: dict):
        """Fader positions grandMA3 reports, to every client except back to the one that just moved it."""
        for ws, source in list(self.clients.items()):
            mine = {aid: v for aid, v in values.items() if not self.engine.is_echo(aid, source)}
            if mine and not ws.closed:
                asyncio.ensure_future(ws.send_json({"type": "faders", "values": mine}))

    def _broadcast(self, data: str):
        for ws in list(self.clients):
            if not ws.closed:
                asyncio.ensure_future(ws.send_str(data))

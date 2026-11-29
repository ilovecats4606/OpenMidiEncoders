"""The injector with a fake Frida that, like the real one, runs every callback and every call reply on
one thread of its own."""
import queue
import threading
import time

from openmidiencoders.engine import Engine
from openmidiencoders.ma.injector import AGENT, Injector
from openmidiencoders.ma.plugin import ReportReader

REPORT = "s;v=0.0.1;pg=1.1;se=1.2;f=500;m="


class FakeFrida:
    def __init__(self):
        self.tasks: queue.Queue = queue.Queue()
        self.sessions = []
        self.processes = [("app_gma3.exe", 3084)]
        self.dying: set[int] = set()  # crashed: attaching fails, but not with "unable to find process"
        threading.Thread(target=self._thread, daemon=True).start()

    def _thread(self):  # Frida's own thread
        while True:
            self.tasks.get()()

    # frida API
    def attach(self, pid):
        if pid in self.dying:
            raise RuntimeError("unexpected error allocating memory in target process (VirtualAllocEx returned 0x5)")
        if pid not in [p for _, p in self.processes]:
            raise RuntimeError(f"unable to find process with pid {pid}")
        s = FakeSession(self, pid)
        self.sessions.append(s)
        return s

    def get_local_device(self):
        frida = self

        class Device:
            def enumerate_processes(self):
                return [type("P", (), {"name": n, "pid": p})() for n, p in frida.processes]
        return Device()


class FakeSession:
    def __init__(self, frida, pid):
        self.frida, self.pid, self.on_detached, self.script = frida, pid, None, None

    def on(self, event, cb):
        self.on_detached = cb

    def create_script(self, source):
        self.script = FakeScript(self.frida)
        return self.script

    def detach(self):
        pass

    def quit(self):  # grandMA3 quits
        self.frida.tasks.put(lambda: self.on_detached("process-terminated", None))


class FakeScript:
    def __init__(self, frida):
        self.frida, self.on_message, self.events = frida, None, []
        self.dead = False
        script = self

        class Exports:
            def status(self):
                if script.dead:
                    raise RuntimeError("script has been destroyed")
                return script._call({"compatible": True, "ready": True, "version": "2.5.1.1", "execKeys": True})

            def events(self, items):
                script.events.extend(items)
                return script._call("ok")

            def executor_colors(self, items):
                return script._call(None)

            def encoder_leds(self):
                return script._call(None)
        self.exports_sync = Exports()

    def _call(self, result):
        done = threading.Event()
        self.frida.tasks.put(done.set)
        if not done.wait(2):
            raise TimeoutError("no reply: Frida's thread is stuck")
        return result

    def on(self, event, cb):
        self.on_message = cb

    def load(self):
        pass

    def unload(self):
        pass


def wait_until(check, timeout=3.0):
    end = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.02)


class NoFaders:
    def set(self, key, percent):
        pass


def test_connects_and_reports_status():
    seen = []
    inj = Injector(on_status=seen.append, frida_module=FakeFrida(), interval=0.05)
    inj.connect(3084)
    wait_until(lambda: inj.status.ready)
    assert inj.status.version == "2.5.1.1" and [s.state for s in seen][:2] == ["connecting", "connected"]
    assert inj.status.exec_keys  # the agent presses executor buttons through grandMA3's own key step
    inj.close()


def test_plugin_reports_while_keys_are_posted_do_not_deadlock(tmp_path):
    frida = FakeFrida()
    inj = Injector(frida_module=frida, interval=0.05)
    engine = Engine(inj, NoFaders())
    report = tmp_path / "report.txt"
    reader = ReportReader(engine.plugin_line, report, interval=0.002)
    reader.start()
    inj.connect(3084)
    wait_until(lambda: inj.status.ready)
    # the engine holds its lock while posting; reports arrive on the reader's thread meanwhile
    for i in range(20):
        report.write_text(f"{REPORT};n={i}\n", encoding="ascii")
        assert engine.press("api:1", "key:STORE")
        assert engine.release("api:1", "key:STORE")
    wait_until(lambda: engine.plugin_running)
    assert len(frida.sessions[0].script.events) == 40
    reader.close()
    inj.close()


def test_the_agent_hooks_nothing():
    # Frida patches hooks in and out of running code; taking them out while grandMA3's threads run through
    # them is where Frida itself has crashed grandMA3 (VirtualProtect on a freed page, then abort)
    code = AGENT.read_text(encoding="utf-8")
    assert "Interceptor." not in code and "Stalker." not in code
    # the one code write: on macOS, putting back the original system bytes over Frida's own leftover redirect
    assert code.count("Memory.patchCode") == 1
    restore = code[code.index("function restoreCode"):code.index("rpc.exports = {")]
    assert "Memory.patchCode" in restore and "if (!DARWIN) return []" in restore
    assert "if (!isRedirect(at)) continue" in restore


def test_follows_grandma3_after_a_restart():
    frida = FakeFrida()
    inj = Injector(frida_module=frida, interval=0.05)
    inj.connect(3084)
    wait_until(lambda: inj.status.ready)
    frida.processes = []
    frida.sessions[0].quit()
    wait_until(lambda: inj.status.state == "lost")
    frida.processes = [("app_gma3.exe", 4242)]  # grandMA3 started again
    wait_until(lambda: inj.status.ready and inj.status.pid == 4242)
    inj.close()


def test_follows_grandma3_after_a_crash():
    """grandMA3 crashes: calls fail before Frida reports the detach, and attaching to the dying process fails
    with an access error. Its supervisor starts a new grandMA3, which must be found."""
    frida = FakeFrida()
    inj = Injector(frida_module=frida, interval=0.05)
    inj.connect(3084)
    wait_until(lambda: inj.status.ready)
    frida.sessions[0].script.dead = True
    frida.dying = {3084}
    frida.processes = [("app_gma3.exe", 5150)]  # restarted by app_system.exe
    wait_until(lambda: inj.status.ready and inj.status.pid == 5150)
    inj.close()


def test_post_when_not_connected():
    inj = Injector(frida_module=FakeFrida(), interval=0.05)
    assert inj.post([["k", 66, 1]]) == "No grandMA3 selected"
    assert inj.post([]) == "ok"
    inj.close()


def test_a_grandma3_started_before_it_was_prepared_needs_a_restart(monkeypatch, tmp_path):
    # macOS: the new signature counts from the next start, so a grandMA3 already running still keeps us out
    from openmidiencoders.ma import instances
    exe = tmp_path / "app_gma3"
    exe.write_bytes(b"")
    changed = exe.stat().st_mtime
    monkeypatch.setattr(instances, "process_start", lambda pid: changed - 60)
    assert instances._started_before(1, str(exe))
    monkeypatch.setattr(instances, "process_start", lambda pid: changed + 60)
    assert not instances._started_before(1, str(exe))
    monkeypatch.setattr(instances, "process_start", lambda pid: 0.0)  # unknown: do not claim a restart is needed
    assert not instances._started_before(1, str(exe))

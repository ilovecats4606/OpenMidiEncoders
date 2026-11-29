from openmidiencoders.config import Settings
from openmidiencoders.ma import plugin
from openmidiencoders.ma.instances import Instance
from openmidiencoders.midi.mapping import Binding


def test_parse_report():
    r = plugin.parse_report("s;v=0.0.1;pg=14.14.1.13.1;se=14.19.1.7.1;f=552,-,,1000;m=1:1000,2:0,5:500")
    assert r.version == "0.0.1"
    assert r.page == [14, 14, 1, 13, 1] and r.specials_path == [14, 19, 1, 7, 1]
    assert r.faders == {201: 0.552, 202: None, 203: None, 204: 1.0}
    assert r.specials == {1: 1.0, 2: 0.0, 5: 0.5}


def test_report_ignores_fields_it_does_not_know():
    assert plugin.parse_report("s;v=0.0.1;pg=1.2;se=;f=;m=;x=1").page == [1, 2]


def test_report_says_what_waits_on_the_command_line():
    assert plugin.parse_report("s;v=0.0.1;pg=;se=;f=;m=;c=Store").command == "Store"
    assert plugin.parse_report("s;v=0.0.1;pg=;se=;f=;m=;c=").command == ""


def test_fader_writer_commands_come_first_and_in_order(tmp_path):
    inbox = tmp_path / "inbox.txt"
    w = plugin.FaderWriter(inbox, interval=3600)
    w.set("f 201", 5)
    w.command("lock")
    w.command("lock")
    w.flush()
    assert inbox.read_text(encoding="ascii").splitlines() == ["lock", "lock", "f 201 5.00"]
    w.close()


def test_parse_report_ignores_other_lines():
    assert plugin.parse_report("hello") is None
    assert plugin.parse_report("") is None
    assert plugin.parse_report("s;").page == []


def test_fader_writer_keeps_the_newest_value(tmp_path):
    inbox = tmp_path / "OpenMidiEncoders" / "inbox.txt"
    w = plugin.FaderWriter(inbox, interval=3600)  # no background flush during the test
    w.set("f 201", 10)
    w.set("f 201", 42.5)
    w.set("sf 1", 100)
    w.flush()
    w.flush()  # nothing new
    assert inbox.read_text(encoding="ascii").splitlines() == ["f 201 42.50", "sf 1 100.00"]
    w.close()


def test_report_reader_hands_on_each_new_complete_report(tmp_path):
    report = tmp_path / "report.txt"
    report.write_text("s;v=old;n=7\n", encoding="ascii")  # from before the app started
    got = []
    r = plugin.ReportReader(got.append, report, interval=3600)
    assert not r.poll() and got == []
    report.write_text("s;v=0.0.1;n=1", encoding="ascii")  # the plugin is still writing it
    assert not r.poll()
    report.write_text("s;v=0.0.1;n=1\n", encoding="ascii")
    assert r.poll() and not r.poll()  # once
    report.write_text("s;v=0.0.1;n=2\n", encoding="ascii")  # same report, a second later
    assert r.poll()
    assert got == ["s;v=0.0.1;n=1", "s;v=0.0.1;n=2"]
    report.unlink()
    assert not r.poll()
    r.close()


def test_the_inbox_gets_a_ping_only_while_it_is_empty(tmp_path):
    inbox = tmp_path / "inbox.txt"
    w = plugin.FaderWriter(inbox, interval=3600)
    w.ping()
    w.flush()
    w.ping()  # the plugin has not taken the inbox: no second ping
    w.flush()
    assert inbox.read_text(encoding="ascii").splitlines() == ["ping"]
    inbox.unlink()  # taken
    w.ping()
    w.set("f 201", 5)
    w.flush()
    assert inbox.read_text(encoding="ascii").splitlines() == ["ping", "f 201 5.00"]
    w.close()


def test_install(tmp_path):
    assert not plugin.installed(tmp_path)
    dest = plugin.install(tmp_path)
    assert plugin.installed(tmp_path)
    assert sorted(p.name for p in dest.iterdir()) == ["OpenMidiEncoders.lua", "OpenMidiEncoders.xml"]
    assert (tmp_path / "OpenMidiEncoders").is_dir()  # the inbox folder


def test_plugin_version_matches_the_app():
    from openmidiencoders import __version__

    lua = (plugin.PLUGIN_DIR / "OpenMidiEncoders.lua").read_text(encoding="utf-8")
    xml = (plugin.PLUGIN_DIR / "OpenMidiEncoders.xml").read_text(encoding="utf-8")
    assert f"local VERSION = '{__version__}'" in lua
    assert f'Version="{__version__}"' in xml


def test_settings_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    s = Settings(onboarding_done=True, midi_inputs=["pad 1"], bindings=[Binding("key:STORE", "note", 36)])
    s.save(path)
    loaded = Settings.load(path)
    assert loaded == s
    assert Settings.load(tmp_path / "missing.json") == Settings()
    access = Settings(api_lan=True, api_all_networks=False, api_networks=["Wi-Fi"]).api_access
    assert (access.lan, access.all_networks, access.networks) == (True, False, ["Wi-Fi"])


def test_instance_from_window_title():
    i = Instance(3084, "Display 1 onPC 2.5.1.1 [My Show]")
    assert (i.version, i.show, i.supported) == ("2.5.1.1", "My Show", True)
    assert not Instance(1, "Display 1 onPC 2.4.2.2 [x]").supported
    assert Instance(2).describe() == "grandMA3 · PID 2"

"""Which networks apps on other computers may connect from.

The API listens on this computer only (127.0.0.1), on every network (0.0.0.0), or on the addresses of
the network adapters the user ticked (Ethernet, Wi-Fi, ...). Adapters come and go and change address,
so the chosen ones are looked up again every few seconds and the listening sockets follow.
"""
from __future__ import annotations

import ctypes
import socket
import sys
from dataclasses import dataclass, field

from aiohttp import web

LOCAL = "127.0.0.1"
EVERYWHERE = "0.0.0.0"
WATCH_EVERY = 3.0  # s


@dataclass(frozen=True)
class Network:
    name: str  # the adapter's name: Windows' adapter name, or the macOS hardware port ("Ethernet", "Wi-Fi", ...)
    kind: str  # "Ethernet", "Wi-Fi" or "Other"
    addresses: tuple[str, ...]  # its IPv4 addresses


@dataclass
class Access:
    lan: bool = False  # other computers may connect
    all_networks: bool = True  # ... on any network, or only on `networks` (adapter names)
    networks: list[str] = field(default_factory=list)

    def hosts(self, available: list[Network] | None = None) -> list[str]:
        """The addresses to listen on."""
        if not self.lan:
            return [LOCAL]
        if self.all_networks:
            return [EVERYWHERE]
        nets = networks() if available is None else available
        return [LOCAL] + sorted({ip for n in nets if n.name in self.networks for ip in n.addresses})

    def reachable(self, available: list[Network] | None = None) -> list[tuple[str, str]]:
        """(address, network name) other computers can use."""
        if not self.lan:
            return []
        nets = networks() if available is None else available
        return [(ip, n.name) for n in nets if self.all_networks or n.name in self.networks for ip in n.addresses]

    @property
    def watched(self) -> bool:
        """The listening addresses depend on the adapters (they are looked up again every few seconds)."""
        return self.lan and not self.all_networks


def network_of(ip: str, available: list[Network] | None = None) -> str:
    """The name of this computer's network that has local address `ip`, or ''."""
    for n in networks() if available is None else available:
        if ip in n.addresses:
            return n.name
    return ""


def is_local(address: str) -> bool:
    return address in ("", LOCAL, "::1", "::ffff:127.0.0.1")


class Sites:
    """aiohttp listening sockets on a set of addresses that can change while running."""

    def __init__(self, runner: web.AppRunner, port: int):
        self.runner, self.port = runner, port
        self.sites: dict[str, web.TCPSite] = {}

    async def update(self, hosts: list[str]) -> dict[str, str]:
        """Listen on exactly `hosts`. Returns {host: error} for the ones that could not be opened."""
        errors = {}
        for host in [h for h in self.sites if h not in hosts]:
            await self.sites.pop(host).stop()
        for host in hosts:
            if host in self.sites:
                continue
            site = web.TCPSite(self.runner, host, self.port)
            try:
                await site.start()
            except OSError as e:
                errors[host] = e.strerror or str(e)
                continue
            self.sites[host] = site
        return errors


# ---- Windows: GetAdaptersAddresses -----------------------------------------------------------------
class _SockAddrIn(ctypes.Structure):
    _fields_ = [("family", ctypes.c_ushort), ("port", ctypes.c_ushort), ("addr", ctypes.c_ubyte * 4)]


class _SocketAddress(ctypes.Structure):
    _fields_ = [("sockaddr", ctypes.POINTER(_SockAddrIn)), ("length", ctypes.c_int)]


class _Unicast(ctypes.Structure):
    pass


_Unicast._fields_ = [("length", ctypes.c_ulong), ("flags", ctypes.c_ulong), ("next", ctypes.POINTER(_Unicast)),
                     ("address", _SocketAddress)]


class _Adapter(ctypes.Structure):  # IP_ADAPTER_ADDRESSES, up to OperStatus
    pass


_Adapter._fields_ = [
    ("length", ctypes.c_ulong), ("index", ctypes.c_ulong), ("next", ctypes.POINTER(_Adapter)),
    ("adapter_name", ctypes.c_char_p), ("unicast", ctypes.POINTER(_Unicast)), ("anycast", ctypes.c_void_p),
    ("multicast", ctypes.c_void_p), ("dns_server", ctypes.c_void_p), ("dns_suffix", ctypes.c_wchar_p),
    ("description", ctypes.c_wchar_p), ("friendly_name", ctypes.c_wchar_p), ("physical", ctypes.c_ubyte * 8),
    ("physical_length", ctypes.c_ulong), ("flags", ctypes.c_ulong), ("mtu", ctypes.c_ulong),
    ("if_type", ctypes.c_ulong), ("oper_status", ctypes.c_int)]

_KINDS = {6: "Ethernet", 71: "Wi-Fi"}  # IF_TYPE_ETHERNET_CSMACD, IF_TYPE_IEEE80211
_LOOPBACK, _UP = 24, 1
_SKIP_ANYCAST_MULTICAST_DNS = 0x2 | 0x4 | 0x8
_BUFFER_OVERFLOW = 111


def _networks_windows() -> list[Network]:
    get = ctypes.windll.iphlpapi.GetAdaptersAddresses
    size = ctypes.c_ulong(16 * 1024)
    for _ in range(3):
        buf = ctypes.create_string_buffer(size.value)
        result = get(socket.AF_INET, _SKIP_ANYCAST_MULTICAST_DNS, None, buf, ctypes.byref(size))
        if result == 0:
            break
        if result != _BUFFER_OVERFLOW:
            return []
    else:
        return []
    out = []
    p = ctypes.cast(buf, ctypes.POINTER(_Adapter))
    while p:
        a = p.contents
        if a.if_type != _LOOPBACK and a.oper_status == _UP:
            addrs, u = [], a.unicast
            while u:
                sa = u.contents.address.sockaddr
                if sa and sa.contents.family == socket.AF_INET:
                    ip = ".".join(str(b) for b in sa.contents.addr)
                    if not ip.startswith("169.254."):
                        addrs.append(ip)
                u = u.contents.next
            if addrs:
                out.append(Network(a.friendly_name or "Network", _KINDS.get(a.if_type, "Other"), tuple(addrs)))
        p = a.next
    return out


# ---- macOS: getifaddrs, named after the hardware ports in System Settings ("Wi-Fi", "Ethernet", ...) --------
class _SockAddrBSD(ctypes.Structure):  # sockaddr_in on macOS (BSD: a length byte, then the family byte)
    _fields_ = [("len", ctypes.c_ubyte), ("family", ctypes.c_ubyte), ("port", ctypes.c_ushort),
                ("addr", ctypes.c_ubyte * 4)]


class _IfAddrs(ctypes.Structure):
    pass


_IfAddrs._fields_ = [("next", ctypes.POINTER(_IfAddrs)), ("name", ctypes.c_char_p), ("flags", ctypes.c_uint),
                     ("addr", ctypes.POINTER(_SockAddrBSD)), ("netmask", ctypes.c_void_p),
                     ("dstaddr", ctypes.c_void_p), ("data", ctypes.c_void_p)]

_IFF_UP, _IFF_LOOPBACK, _IFF_RUNNING = 0x1, 0x8, 0x40
_ports_cache: tuple[float, dict[str, str]] = (-1e9, {})


def hardware_ports(text: str | None = None) -> dict[str, str]:
    """BSD interface name -> hardware port name ("en0" -> "Wi-Fi"), from `networksetup -listallhardwareports`
    (read again at most once a minute)."""
    global _ports_cache
    import time
    if text is None:
        if time.monotonic() - _ports_cache[0] < 60:
            return _ports_cache[1]
        try:
            import subprocess
            text = subprocess.run(["/usr/sbin/networksetup", "-listallhardwareports"], capture_output=True,
                                  text=True, timeout=5).stdout
        except (OSError, ValueError, subprocess.SubprocessError):
            text = ""
    ports, port = {}, ""
    for line in text.splitlines():
        if line.startswith("Hardware Port:"):
            port = line.split(":", 1)[1].strip()
        elif line.startswith("Device:") and port:
            ports[line.split(":", 1)[1].strip()] = port
    _ports_cache = (time.monotonic(), ports)
    return ports


def kind_of(port: str) -> str:
    p = port.lower()
    if "wi-fi" in p or "airport" in p or "wlan" in p:
        return "Wi-Fi"
    if "ethernet" in p or "lan" in p or "thunderbolt" in p:
        return "Ethernet"
    return "Other"


def _networks_darwin() -> list[Network]:
    libc = ctypes.CDLL("libc.dylib", use_errno=True)
    head = ctypes.POINTER(_IfAddrs)()
    if libc.getifaddrs(ctypes.byref(head)) != 0:
        return []
    found: dict[str, list[str]] = {}
    try:
        p = head
        while p:
            a = p.contents
            up = a.flags & _IFF_UP and a.flags & _IFF_RUNNING and not a.flags & _IFF_LOOPBACK
            if up and a.addr and a.addr.contents.family == socket.AF_INET:
                ip = ".".join(str(b) for b in a.addr.contents.addr)
                if not ip.startswith("169.254."):
                    found.setdefault(a.name.decode(errors="replace"), []).append(ip)
            p = a.next
    finally:
        libc.freeifaddrs(head)
    ports = hardware_ports()
    out = []
    for dev, addrs in found.items():
        port = ports.get(dev, "")
        if not port and dev.startswith(("utun", "awdl", "llw", "bridge", "gif", "stf", "anpi", "ap")):
            port = dev  # VPN tunnels and the like: by their device name
        out.append(Network(port or dev, kind_of(port or dev), tuple(addrs)))
    return out


def networks() -> list[Network]:
    """The connected network adapters with an IPv4 address (not loopback, not link-local only)."""
    if sys.platform == "win32":
        return _networks_windows()
    if sys.platform == "darwin":
        try:
            return _networks_darwin()
        except (OSError, AttributeError):
            return []
    return []

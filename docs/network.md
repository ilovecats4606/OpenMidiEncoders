# Network access

OpenMidiEncoders' API (and, the same way, commandPad's pad server) listens on addresses chosen on the Apps page
(`network.py`):

| Choice | Listens on | Who can connect |
|---|---|---|
| *Allow apps on other computers* off (default) | `127.0.0.1` | apps on this computer |
| on, *All networks, also ones connected later* | `0.0.0.0` | any computer that can reach this one, on every network, also networks connected later |
| on, single networks ticked | `127.0.0.1` + the IPv4 addresses of the ticked adapters | this computer, and computers on those networks only |

With single networks, the adapters are looked up again every **3 seconds** and the listening sockets follow:
an adapter that connects or gets a new address is listened on, one that disconnects is dropped. A ticked
network that is not connected stays in the list as *not connected*.

## Adapters

| | Windows | macOS |
|---|---|---|
| Source | `GetAdaptersAddresses` (IPv4, up adapters, not loopback) | `getifaddrs` (IPv4, interfaces up and running, not loopback) |
| Name | the adapter's name in Windows (*Ethernet*, *Wi-Fi*, *Ethernet 2*) | the hardware port name from `networksetup -listallhardwareports` (*Wi-Fi*, *Ethernet*, *USB 10/100/1000 LAN*, *Thunderbolt Bridge*); VPN tunnels and the like by their device name (`utun3`) |
| Kind | interface type: Ethernet (6), Wi-Fi (71), else Other | from the port name: Wi-Fi, Ethernet (also LAN / Thunderbolt), else Other |

Link-local addresses (169.254.x.x) are left out. Networks are saved by name (`api_networks`), so a ticked
network keeps working when its address changes.

## Which network an app came from

For an app on another computer, the Apps page shows its address and the network it came in on: the local
address of the connection is looked up in the adapter list. Apps on this computer show *this computer*.

## Ports in use

If the port cannot be opened, the API does not start and the window shows *API port 47800 is not free: …*.
With single networks, an address that cannot be opened is skipped (the others still work). Port 8080 is
grandMA3's own web server; OpenMidiEncoders uses 47800, commandPad 8090.

## Firewalls

Windows may ask whether OpenMidiEncoders may accept connections when other computers are first allowed; allow it
for the networks you use. On macOS, allow incoming connections if the application firewall asks, and allow
*local network* access when asked.

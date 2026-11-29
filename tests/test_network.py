from openmidiencoders.network import Access, Network, is_local, network_of

NETS = [Network("Ethernet", "Ethernet", ("192.168.1.20",)), Network("Wi-Fi", "Wi-Fi", ("10.0.0.5", "10.0.0.6"))]


def test_this_computer_only():
    assert Access().hosts(NETS) == ["127.0.0.1"] and Access().reachable(NETS) == []


def test_all_networks():
    a = Access(lan=True)
    assert a.hosts(NETS) == ["0.0.0.0"] and not a.watched
    assert a.reachable(NETS) == [("192.168.1.20", "Ethernet"), ("10.0.0.5", "Wi-Fi"), ("10.0.0.6", "Wi-Fi")]


def test_chosen_networks():
    a = Access(lan=True, all_networks=False, networks=["Wi-Fi", "Gone"])
    assert a.hosts(NETS) == ["127.0.0.1", "10.0.0.5", "10.0.0.6"] and a.watched
    assert a.reachable(NETS) == [("10.0.0.5", "Wi-Fi"), ("10.0.0.6", "Wi-Fi")]


def test_network_of_an_address():
    assert network_of("10.0.0.6", NETS) == "Wi-Fi" and network_of("8.8.8.8", NETS) == ""
    assert is_local("127.0.0.1") and is_local("::1") and not is_local("10.0.0.5")


def test_this_computers_networks_can_be_read():
    from openmidiencoders.network import networks
    for n in networks():
        assert n.name and n.addresses and all(not ip.startswith("127.") for ip in n.addresses)

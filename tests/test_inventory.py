import pytest

from netpulse.inventory import InventoryError, load_inventory, parse_inventory


def test_valid_inventory_with_defaults():
    inv = parse_inventory(
        {
            "defaults": {"timeout_seconds": 1, "ping_count": 2},
            "devices": [
                {"name": "gw", "host": "192.168.1.1", "ports": [22, 443]},
                {"name": "site", "host": "example.com"},
            ],
        }
    )
    assert inv.defaults.timeout_seconds == 1.0
    assert inv.defaults.ping_count == 2
    gw, site = inv.devices
    assert gw.ports == (22, 443)
    assert gw.check_dns is False  # IP address: no DNS check by default
    assert site.check_dns is True  # hostname: DNS is checked
    assert site.ports == ()


def test_dns_can_be_forced_off_for_hostnames():
    inv = parse_inventory({"devices": [{"name": "a", "host": "example.com", "dns": False}]})
    assert inv.devices[0].check_dns is False


@pytest.mark.parametrize(
    "devices, message",
    [
        ([], "non-empty"),
        ([{"host": "1.1.1.1"}], "missing a 'name'"),
        ([{"name": "a"}], "missing a 'host'"),
        ([{"name": "a", "host": "1.1.1.1", "ports": [70000]}], "out of range"),
        ([{"name": "a", "host": "1.1.1.1", "ports": ["ssh"]}], "must be an integer"),
        ([{"name": "a", "host": "1.1.1.1", "ports": [True]}], "must be an integer"),
        ([{"name": "a", "host": "1.1.1.1", "ports": 22}], "must be a list"),
        ([{"name": "a", "host": "1.1.1.1"}, {"name": "a", "host": "8.8.8.8"}], "Duplicate"),
        (["not-a-mapping"], "must be a mapping"),
    ],
)
def test_invalid_devices_are_rejected(devices, message):
    with pytest.raises(InventoryError, match=message):
        parse_inventory({"devices": devices})


@pytest.mark.parametrize("defaults", [{"timeout_seconds": 0}, {"ping_count": 0}, {"timeout_seconds": "fast"}])
def test_invalid_defaults_are_rejected(defaults):
    with pytest.raises(InventoryError):
        parse_inventory({"defaults": defaults, "devices": [{"name": "a", "host": "1.1.1.1"}]})


def test_load_inventory_from_file(tmp_path):
    path = tmp_path / "inventory.yaml"
    path.write_text("devices:\n  - name: dns\n    host: 8.8.8.8\n    ports: [53]\n")
    assert load_inventory(path).devices[0].ports == (53,)


def test_missing_file(tmp_path):
    with pytest.raises(InventoryError, match="not found"):
        load_inventory(tmp_path / "nope.yaml")


def test_broken_yaml(tmp_path):
    path = tmp_path / "inventory.yaml"
    path.write_text("devices: [unclosed\n")
    with pytest.raises(InventoryError, match="Invalid YAML"):
        load_inventory(path)

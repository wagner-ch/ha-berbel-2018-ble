"""Contract tests for the actual local GATT registration helper, with fake D-Bus."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
# Use a separate package so these tests do not alter the connection test's stubs.
package = types.ModuleType("gatt_test_package")
package.__path__ = [str(ROOT / "custom_components" / "berbel_2018_ble")]
sys.modules[package.__name__] = package


class ServiceInterface:
    def __init__(self, name):
        self.name = name


class Variant:
    def __init__(self, signature, value):
        self.signature = signature
        self.value = value


class FakeBus:
    def __init__(self, bus_type, fail=False):
        self.events = []
        self.fail = fail

    async def connect(self):
        self.events.append("connect")
        return self

    def export(self, path, interface):
        self.events.append(("export", path, interface.name))

    async def introspect(self, name, adapter):
        self.events.append(("introspect", name, adapter))
        return None

    def get_proxy_object(self, name, adapter, intro):
        return self

    def get_interface(self, interface):
        self.events.append(("interface", interface))
        return self

    async def call_register_application(self, path, options):
        self.events.append(("register", path, options))
        if self.fail:
            raise RuntimeError("registration denied")

    async def call_unregister_application(self, path):
        self.events.append(("unregister", path))

    def disconnect(self):
        self.events.append("disconnect")


def module(name, **attrs):
    result = types.ModuleType(name)
    result.__dict__.update(attrs)
    return result


with patch.dict(sys.modules, {
    "dbus_fast": module("dbus_fast", BusType=types.SimpleNamespace(SYSTEM=1), Variant=Variant),
    "dbus_fast.aio": module("dbus_fast.aio", MessageBus=FakeBus),
    "dbus_fast.constants": module("dbus_fast.constants", PropertyAccess=types.SimpleNamespace(READ=1)),
    "dbus_fast.service": module("dbus_fast.service", ServiceInterface=ServiceInterface,
                                dbus_property=lambda **kwargs: property,
                                method=lambda **kwargs: lambda f: f),
}):
    spec = importlib.util.spec_from_file_location(
        "gatt_test_package.gatt", ROOT / "custom_components" / "berbel_2018_ble" / "gatt.py"
    )
    gatt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gatt)


class LocalGattTests(unittest.IsolatedAsyncioTestCase):
    async def test_service_definition(self):
        app = gatt.Application("/com/berbel/service0")
        props = app.GetManagedObjects()["/com/berbel/service0"][gatt.GATT_SERVICE]
        self.assertEqual(props["UUID"].value, "eb0ebe81-7dd6-489c-b0fc-2ede8e9c37fe")
        self.assertTrue(props["Primary"].value)
        self.assertEqual(props["Includes"].value, [])
        service = gatt.BerbelService()
        self.assertEqual(service.UUID, props["UUID"].value)
        self.assertTrue(service.Primary)

    async def test_exports_then_registers_and_cleans_up(self):
        obj = gatt.LocalGatt("/org/bluez/hci3")
        await obj.register()
        bus = obj.bus
        self.assertTrue(obj.registered)
        self.assertEqual(bus.events[1:3], [
            ("export", obj.app_path, "org.freedesktop.DBus.ObjectManager"),
            ("export", obj.service_path, gatt.GATT_SERVICE),
        ])
        self.assertIn(("introspect", "org.bluez", "/org/bluez/hci3"), bus.events)
        self.assertEqual(bus.events[-1], ("register", obj.app_path, {}))
        await obj.close()
        self.assertEqual(bus.events[-2:], [("unregister", obj.app_path), "disconnect"])
        self.assertFalse(obj.registered)

    async def test_failed_registration_disconnects_bus(self):
        obj = gatt.LocalGatt("/org/bluez/hci0")
        bus = FakeBus(1, fail=True)
        with patch.object(gatt, "MessageBus", return_value=bus):
            with self.assertRaisesRegex(RuntimeError, "denied"):
                await obj.register()
            await obj.close()
        self.assertEqual(bus.events[-1], "disconnect")
        self.assertFalse(obj.registered)


if __name__ == "__main__":
    unittest.main()

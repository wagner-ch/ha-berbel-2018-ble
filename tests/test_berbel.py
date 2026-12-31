"""Standard-library tests; fake Home Assistant, BLE and local D-Bus.

These exercise the actual protocol and connection source without requiring a
Home Assistant installation. They do not prove BlueZ/HAOS interoperability.
"""
import asyncio
import importlib
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1]
# Avoid executing the HA integration's entry-point when importing its modules.
package = types.ModuleType("berbel")
package.__path__ = [str(ROOT / "berbel")]
sys.modules["berbel"] = package


def fake_module(name, **attrs):
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    sys.modules[name] = module
    return module


class FakeHAError(Exception):
    pass


fake_module("homeassistant")
fake_module("homeassistant.components")
bluetooth = fake_module("homeassistant.components.bluetooth")
sys.modules["homeassistant.components"].bluetooth = bluetooth
fake_module("homeassistant.core", HomeAssistant=object)
fake_module("homeassistant.exceptions", HomeAssistantError=FakeHAError)
fake_module("bleak", BleakClient=object)
fake_module("berbel.gatt", LocalGatt=object)

protocol = importlib.import_module("berbel.protocol")
connection = importlib.import_module("berbel.connection")
const = importlib.import_module("berbel.const")


class ProtocolTests(unittest.TestCase):
    def test_notebook_frames(self):
        off = protocol.decode_tx(bytes.fromhex("0b 80 08 00"))
        on = protocol.decode_tx(bytes.fromhex("0b 82 08 00"))
        self.assertFalse(off.effect)
        self.assertTrue(on.effect)
        self.assertTrue(off.cooktop)
        self.assertTrue(off.ceiling)
        self.assertEqual(off.fan_level, 3)
        self.assertEqual(protocol.decode_tx(bytes.fromhex("0b 80 08")), off)

    def test_decode_individual_bits(self):
        for bit, field in ((3, "cooktop"), (4, "coal_filter"),
                           (5, "trailing"), (6, "circulation"),
                           (7, "lift_up"), (8, "lift_down"), (9, "effect"),
                           (10, "rgb"), (11, "fat_filter"),
                           (19, "ceiling"), (20, "autorun_reset")):
            with self.subTest(field=field):
                state = protocol.decode_tx((1 << bit).to_bytes(3, "little"))
                self.assertTrue(getattr(state, field))
        self.assertIsNone(protocol.decode_tx(b"\x07\0\0").fan_level)

    def test_configuration(self):
        cf = protocol.decode_cf(bytes.fromhex("bf 01 00"))
        self.assertTrue(cf["effect_light"])
        self.assertTrue(cf["ceiling_light"])
        self.assertTrue(cf["lift"])
        self.assertTrue(cf["cooktop_dimmer"])
        self.assertTrue(cf["effect_dimmer"])
        self.assertFalse(cf["auto_trailing"])
        self.assertEqual(cf["fan_curve"], 2)

    def test_short_packets(self):
        for decoder in (protocol.decode_tx, protocol.decode_cf):
            with self.assertRaises(ValueError):
                decoder(b"\0\0")

    def test_only_local_device_paths(self):
        address = const.DEFAULT_ADDRESS
        path = "/org/bluez/hci2/dev_" + address.replace(":", "_")
        self.assertEqual(protocol.local_adapter_path({"path": path}, address),
                         "/org/bluez/hci2")
        self.assertIsNone(protocol.local_adapter_path({"path": "/proxy/" + address}, address))
        self.assertIsNone(protocol.local_adapter_path({"path": path}, "00:00:00:00:00:00"))
        self.assertIsNone(protocol.local_adapter_path(None, address))


class FakeClient:
    def __init__(self, device=None, disconnected_callback=None, timeout=None,
                 events=None, emit_initial=True):
        self.is_connected = False
        self.notifications = {}
        self.writes = []
        self.services = self
        self.disconnected_callback = disconnected_callback
        self.events = events if events is not None else []
        self.emit_initial = emit_initial
        self.confirm_writes = True

    def get_service(self, uuid):
        return self if uuid == const.SERVICE_UUID else None

    def get_characteristic(self, uuid):
        return object() if uuid in (const.CF_UUID, const.TX_UUID, const.RX_UUID) else None

    async def connect(self):
        self.events.append("connect")
        self.is_connected = True

    async def disconnect(self):
        self.events.append("disconnect")
        self.is_connected = False
        if self.disconnected_callback:
            self.disconnected_callback(self)

    async def start_notify(self, uuid, callback):
        self.notifications[uuid] = callback
        self.events.append("subscribe:" + uuid)
        if self.emit_initial:
            self.emit(uuid, "0b 80 08 00" if uuid == const.TX_UUID else "bf 01 00")

    def emit(self, uuid, hex_data):
        self.notifications[uuid](None, bytearray.fromhex(hex_data))

    async def write_gatt_char(self, uuid, data, response):
        self.writes.append((uuid, data, response))
        if self.confirm_writes:
            self.emit(const.TX_UUID, "0b 82 08 00")


class ConnectionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hood = connection.BerbelConnection(None, const.DEFAULT_ADDRESS, "auto")
        self.events = []
        self.client = FakeClient(events=self.events)

        class FakeGatt:
            registered = False
            def __init__(gatt, path):
                gatt.path = path
            async def register(gatt):
                self.events.append("register")
                gatt.registered = True
            async def close(gatt):
                self.events.append("unregister")
                gatt.registered = False

        self.fake_gatt = FakeGatt
        self.patches = [
            patch.object(connection, "LocalGatt", self.fake_gatt),
            patch.object(connection, "BleakClient", lambda *a, **k: self.client),
            patch.object(connection.asyncio, "sleep", new=AsyncMock()),
            patch.object(connection, "CONFIRM_TIMEOUT", 0.02),
            patch.object(connection, "INITIAL_TIMEOUT", 0.02),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    async def start_session(self):
        task = asyncio.create_task(self.hood._session(object(), "/org/bluez/hci0"))
        self.addAsyncCleanup(self.finish_session, task)
        # Wait for the real connection code to finish initialization.
        async with asyncio.timeout(1):
            while not self.hood.available:
                self.hood._changed.clear()
                await self.hood._changed.wait()
        return task

    async def finish_session(self, task):
        self.hood._invalidate()
        try:
            await task
        except asyncio.CancelledError:
            pass

    async def test_registration_order_cleanup_and_no_startup_command(self):
        task = await self.start_session()
        self.assertEqual(self.events, [
            "register", "connect", "subscribe:" + const.TX_UUID,
            "subscribe:" + const.CF_UUID,
        ])
        self.assertEqual(self.client.writes, [])
        await self.finish_session(task)
        self.assertEqual(self.events[-2:], ["disconnect", "unregister"])
        self.assertFalse(self.hood.available)

    async def test_confirmed_toggle_and_idempotence(self):
        await self.start_session()
        await self.hood.set_effect(False)
        self.assertEqual(self.client.writes, [])
        await self.hood.set_effect(True)
        self.assertTrue(self.hood.state.effect)
        await self.hood.set_effect(True)
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x08", False)])
        self.client.emit(const.TX_UUID, "0b 80 08 00")
        self.assertFalse(self.hood.state.effect)

    async def test_missing_confirmation_does_not_repeat(self):
        task = await self.start_session()
        self.client.confirm_writes = False
        with self.assertRaisesRegex(FakeHAError, "not confirmed"):
            await self.hood.set_effect(True)
        self.assertEqual(len(self.client.writes), 1)
        self.assertFalse(self.hood.available)
        await task
        self.assertIn("unregister", self.events)

    async def test_missing_initial_notifications_never_allows_control(self):
        self.client.emit_initial = False
        with self.assertRaisesRegex(FakeHAError, "Missing initial"):
            await self.hood._session(object(), "/org/bluez/hci0")
        self.assertFalse(self.hood.available)
        self.assertEqual(self.client.writes, [])
        self.assertEqual(self.events[-2:], ["disconnect", "unregister"])

    async def test_unavailable_no_write(self):
        with self.assertRaises(FakeHAError):
            await self.hood.set_effect(True)
        self.assertEqual(self.client.writes, [])

    async def test_cancellation_cleans_resources(self):
        task = await self.start_session()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(self.events[-2:], ["disconnect", "unregister"])
        self.assertFalse(self.hood.available)

    async def test_local_adapter_selection(self):
        def candidate(path, rssi):
            return types.SimpleNamespace(
                ble_device=types.SimpleNamespace(details={"path": path}),
                advertisement=types.SimpleNamespace(rssi=rssi),
            )

        suffix = "/dev_" + const.DEFAULT_ADDRESS.replace(":", "_")
        local_0 = candidate("/org/bluez/hci0" + suffix, -65)
        local_2 = candidate("/org/bluez/hci2" + suffix, -50)
        proxy = candidate("/proxy" + suffix, -20)
        bluetooth.async_scanner_devices_by_address = lambda *a, **k: [local_0, local_2, proxy]
        self.assertEqual(self.hood._find_device(), (local_2.ble_device, "/org/bluez/hci2"))
        self.hood.adapter = "hci0"
        self.assertEqual(self.hood._find_device(), (local_0.ble_device, "/org/bluez/hci0"))
        self.hood.adapter = "hci5"
        self.assertIsNone(self.hood._find_device())


if __name__ == "__main__":
    unittest.main()

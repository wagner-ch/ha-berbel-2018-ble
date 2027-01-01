"""Standard-library tests; fake Home Assistant, BLE and local D-Bus.

These exercise the actual protocol and connection source without requiring a
Home Assistant installation. They do not prove BlueZ/HAOS interoperability.
"""
import asyncio
import importlib
from enum import IntFlag
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1]
TEST_ADDRESS = "02:00:00:00:00:01"
# Avoid executing the HA integration's entry-point when importing its modules.
package = types.ModuleType("berbel_2018_ble")
package.__path__ = [str(ROOT / "custom_components" / "berbel_2018_ble")]
sys.modules["berbel_2018_ble"] = package


def fake_module(name, **attrs):
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    sys.modules[name] = module
    return module


async def checkpoint():
    event = asyncio.Event()
    asyncio.get_running_loop().call_soon(event.set)
    await event.wait()


class FakeHAError(Exception):
    pass


fake_module("homeassistant")
fake_module("homeassistant.components")
bluetooth = fake_module("homeassistant.components.bluetooth")
sys.modules["homeassistant.components"].bluetooth = bluetooth
fake_module("homeassistant.core", HomeAssistant=object, callback=lambda fn: fn)
fake_module("homeassistant.exceptions", HomeAssistantError=FakeHAError)
fake_module("bleak", BleakClient=object)
fake_module("berbel_2018_ble.gatt", LocalGatt=object)

protocol = importlib.import_module("berbel_2018_ble.protocol")
connection = importlib.import_module("berbel_2018_ble.connection")
const = importlib.import_module("berbel_2018_ble.const")


class FakeEntity:
    async def async_added_to_hass(self):
        self.updates = 0

    def async_on_remove(self, remove):
        self.remove_listener = remove

    def async_write_ha_state(self):
        self.updates += 1


class FanEntityFeature(IntFlag):
    SET_SPEED = 1
    TURN_ON = 2
    TURN_OFF = 4


class ColorMode:
    ONOFF = "onoff"


fake_module("homeassistant.components.fan", FanEntity=FakeEntity, FanEntityFeature=FanEntityFeature)
fake_module("homeassistant.components.light", LightEntity=FakeEntity, ColorMode=ColorMode)
fake_module("homeassistant.helpers")
fake_module("homeassistant.helpers.device_registry", DeviceInfo=dict)
fake_module("homeassistant.helpers.entity_platform", AddEntitiesCallback=object)
package.BerbelConfigEntry = object
fan = importlib.import_module("berbel_2018_ble.fan")
light = importlib.import_module("berbel_2018_ble.light")


class ProtocolTests(unittest.TestCase):
    def test_domain_and_folder_match(self):
        manifest = json.loads((ROOT / "custom_components" / const.DOMAIN / "manifest.json").read_text())
        self.assertEqual(const.DOMAIN, "berbel_2018_ble")
        self.assertEqual(manifest["domain"], const.DOMAIN)
        self.assertEqual(const.DEFAULT_ADDRESS, "")

    def test_fan_percentage_mapping(self):
        for percentage, level in [(0, 0), (1, 1), (25, 1), (26, 2),
                                  (50, 2), (51, 3), (75, 3), (76, 4), (100, 4)]:
            self.assertEqual(protocol.percentage_to_fan_level(percentage), level)
        for level, percentage in enumerate((0, 25, 50, 75, 100, 100)):
            self.assertEqual(protocol.fan_level_to_percentage(level), percentage)
        self.assertIsNone(protocol.fan_level_to_percentage(None))
        for bad in (-1, 101, True, 25.5, "25"):
            with self.assertRaises(ValueError):
                protocol.percentage_to_fan_level(bad)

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
        address = TEST_ADDRESS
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
        self.tx = bytearray.fromhex("0b 80 08 00")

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
        raw = bytearray.fromhex(hex_data)
        if uuid == const.TX_UUID and len(raw) >= 3:
            self.tx = raw
        self.notifications[uuid](None, raw)

    def set_level(self, level):
        tx = self.tx[:]
        tx[0] = (tx[0] & ~7) | level
        self.emit(const.TX_UUID, tx.hex())

    async def write_gatt_char(self, uuid, data, response):
        self.writes.append((uuid, data, response))
        if self.confirm_writes:
            if data == const.EFFECT_TOGGLE:
                tx = self.tx[:]
                tx[1] ^= 2
                self.emit(const.TX_UUID, tx.hex())
            elif data in const.FAN_COMMANDS:
                self.set_level(const.FAN_COMMANDS.index(data))
            else:
                raise AssertionError(f"Unexpected write {data!r}")


class ConnectionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hood = connection.BerbelConnection(None, TEST_ADDRESS, "auto")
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

    async def test_fan_exact_bytes_and_idempotence(self):
        await self.start_session()
        for level in (1, 2, 4, 3, 0):
            await self.hood.set_fan_level(level)
            self.assertEqual(self.hood.state.fan_level, level)
            self.assertEqual(self.client.writes[-1], (const.RX_UUID, bytes([level]), False))
            await self.hood.set_fan_level(level)
        self.assertEqual(len(self.client.writes), 5)

    async def test_fan_restore_observed_level_and_level_five_noop_on(self):
        await self.start_session()
        self.client.set_level(2)
        self.client.set_level(5)
        await self.hood.turn_fan_on()
        self.assertEqual(self.client.writes, [])
        self.client.set_level(0)
        await self.hood.turn_fan_on()
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x02", False)])

    async def test_fan_unknown_level_unavailable_only_fan(self):
        await self.start_session()
        self.client.set_level(7)
        self.assertFalse(fan.BerbelFan(self.hood).available)
        self.assertTrue(light.BerbelEffectLight(self.hood).available)
        with self.assertRaisesRegex(FakeHAError, "unknown"):
            await self.hood.set_fan_level(1)
        await self.hood.set_effect(True)
        self.assertEqual(self.client.writes, [(const.RX_UUID, const.EFFECT_TOGGLE, False)])

    async def test_fan_reject_invalid_level_and_no_command_before_init(self):
        with self.assertRaises(FakeHAError):
            await self.hood.set_fan_level(1)
        await self.start_session()
        for invalid in (-1, 5, 6, True, 1.5, "1"):
            with self.subTest(invalid=invalid), self.assertRaises(FakeHAError):
                await self.hood.set_fan_level(invalid)
        self.assertEqual(self.client.writes, [])

    async def test_fan_confirmation_rejects_unrelated_or_malformed_tx(self):
        task = await self.start_session()
        async def write(uuid, data, response):
            self.client.writes.append((uuid, data, response))
            self.client.emit(const.CF_UUID, "bf 01 00")
            self.client.emit(const.TX_UUID, "01")
            self.client.emit(const.TX_UUID, "0b 82 08 00")
        self.client.write_gatt_char = write
        with self.assertRaisesRegex(FakeHAError, "not confirmed"):
            await self.hood.set_fan_level(1)
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x01", False)])
        self.assertFalse(self.hood.available)
        await task

    async def test_fan_disconnected_during_command(self):
        task = await self.start_session()
        async def write(uuid, data, response):
            self.client.writes.append((uuid, data, response))
            self.client.is_connected = False
            self.hood._disconnected(self.client)
        self.client.write_gatt_char = write
        with self.assertRaisesRegex(FakeHAError, "not confirmed"):
            await self.hood.set_fan_level(1)
        self.assertEqual(len(self.client.writes), 1)
        self.assertFalse(self.hood.available)
        await task

    async def test_fan_cancellation_invalidates_without_repeating(self):
        session = await self.start_session()
        started = asyncio.Event()
        async def write(uuid, data, response):
            self.client.writes.append((uuid, data, response))
            started.set()
            await asyncio.Event().wait()
        self.client.write_gatt_char = write
        command = asyncio.create_task(self.hood.set_fan_level(1))
        await started.wait()
        command.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await command
        self.assertEqual(len(self.client.writes), 1)
        self.assertFalse(self.hood.available)
        await session

    async def test_fan_and_effect_serialized_using_latest_state(self):
        await self.start_session()
        first_write = asyncio.Event()
        release = asyncio.Event()
        original_write = self.client.write_gatt_char
        async def write(uuid, data, response):
            if data == b"\x01":
                first_write.set()
                await release.wait()
            await original_write(uuid, data, response)
        self.client.write_gatt_char = write
        one = asyncio.create_task(self.hood.set_fan_level(1))
        await first_write.wait()
        # Run an effect request and same-level request while fan is pending.
        two = asyncio.create_task(self.hood.set_effect(True))
        three = asyncio.create_task(self.hood.set_fan_level(1))
        await checkpoint()
        self.assertEqual(self.client.writes, [])
        release.set()
        await asyncio.gather(one, two, three)
        self.assertEqual([x[1] for x in self.client.writes], [b"\x01", const.EFFECT_TOGGLE])
        self.assertTrue(self.hood.state.effect)
        self.assertEqual(self.hood.state.fan_level, 1)

    async def test_queued_fan_request_cannot_cross_session(self):
        await self.start_session()
        # Simulate replacement while another command holds the lock.
        async with self.hood._command_lock:
            queued = asyncio.create_task(self.hood.set_fan_level(1))
            await checkpoint()
            old_client, old_session = self.hood.client, self.hood._session_end
            replacement = FakeClient()
            replacement.is_connected = True
            self.hood.client = replacement
            self.hood._session_end = asyncio.Event()
        try:
            with self.assertRaisesRegex(FakeHAError, "session ended"):
                await queued
            self.assertEqual(replacement.writes, [])
            self.assertEqual(old_client.writes, [])
        finally:
            self.hood.client, self.hood._session_end = old_client, old_session

    async def test_stale_client_tx_cannot_confirm_fan(self):
        task = await self.start_session()
        stale = FakeClient()
        async def write(uuid, data, response):
            self.client.writes.append((uuid, data, response))
            self.hood._notification(stale, "TX", bytearray.fromhex("09 80 08 00"))
        self.client.write_gatt_char = write
        with self.assertRaisesRegex(FakeHAError, "not confirmed"):
            await self.hood.set_fan_level(1)
        self.assertEqual(self.hood.state.fan_level, 3)
        self.assertEqual(len(self.client.writes), 1)
        await task

    async def test_fan_entity_state_device_and_listener(self):
        await self.start_session()
        entities = []
        await fan.async_setup_entry(None, types.SimpleNamespace(runtime_data=self.hood), entities.extend)
        entity = entities[0]
        self.assertEqual(entity._attr_unique_id, f"{TEST_ADDRESS}_fan")
        self.assertEqual(entity._attr_device_info, light.BerbelEffectLight(self.hood)._attr_device_info)
        self.assertEqual(entity._attr_speed_count, 4)
        self.assertEqual(entity._attr_supported_features,
                         FanEntityFeature.SET_SPEED | FanEntityFeature.TURN_ON | FanEntityFeature.TURN_OFF)
        await entity.async_added_to_hass()
        self.client.set_level(5)
        self.assertTrue(entity.is_on)
        self.assertEqual(entity.percentage, 100)
        self.assertEqual(entity.extra_state_attributes, {"fan_level": 5})
        await entity.async_turn_on()
        self.assertEqual(self.client.writes, [])
        await entity.async_set_percentage(100)
        self.assertEqual(entity.extra_state_attributes, {"fan_level": 4})
        await entity.async_turn_off()
        self.assertFalse(entity.is_on)
        await entity.async_turn_on()
        self.assertEqual(entity.percentage, 100)
        await entity.async_turn_on(percentage=26)
        self.assertEqual(entity.percentage, 50)
        self.assertGreater(entity.updates, 0)
        entity.remove_listener()
        before = entity.updates
        self.client.set_level(1)
        self.assertEqual(entity.updates, before)
        self.assertEqual(entity.percentage, 25)

    async def test_local_adapter_selection(self):
        def candidate(path, rssi):
            return types.SimpleNamespace(
                ble_device=types.SimpleNamespace(details={"path": path}),
                advertisement=types.SimpleNamespace(rssi=rssi),
            )

        suffix = "/dev_" + TEST_ADDRESS.replace(":", "_")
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

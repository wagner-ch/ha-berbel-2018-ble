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
fake_module("homeassistant.core", HomeAssistant=object, ServiceCall=object, callback=lambda fn: fn)
fake_module("homeassistant.exceptions", HomeAssistantError=FakeHAError,
            ServiceValidationError=FakeHAError)
fake_module("bleak", BleakClient=object)
fake_module("berbel_2018_ble.gatt", LocalGatt=object)

protocol = importlib.import_module("berbel_2018_ble.protocol")
connection = importlib.import_module("berbel_2018_ble.connection")
const = importlib.import_module("berbel_2018_ble.const")
probe = importlib.import_module("berbel_2018_ble.dimming_probe")
UNKNOWN_UUIDS = ("6480cc02-50f9-4c89-95a0-793a810e4ef0",
                 "ede84c25-0440-46e1-b564-56fc2fe4af2e")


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
    BRIGHTNESS = "brightness"


fake_module("homeassistant.components.fan", FanEntity=FakeEntity, FanEntityFeature=FanEntityFeature)
fake_module("homeassistant.components.light", LightEntity=FakeEntity, ColorMode=ColorMode, ATTR_BRIGHTNESS="brightness")
fake_module("homeassistant.components.button", ButtonEntity=FakeEntity)
fake_module("homeassistant.components.binary_sensor", BinarySensorEntity=FakeEntity)
fake_module("homeassistant.helpers")
fake_module("homeassistant.helpers.device_registry", DeviceInfo=dict)
fake_module("homeassistant.helpers.entity_platform", AddEntitiesCallback=object)
fake_module("homeassistant.config_entries", ConfigEntryState=types.SimpleNamespace(LOADED=object()))
fake_module("homeassistant.helpers.service", async_register_admin_service=lambda *a, **k: None)
fake_module("voluptuous", Schema=lambda value: value, Required=lambda value: value,
            Optional=lambda value, default: value, In=tuple)
services = importlib.import_module("berbel_2018_ble.services")
package.BerbelConfigEntry = object
fan = importlib.import_module("berbel_2018_ble.fan")
light = importlib.import_module("berbel_2018_ble.light")
button = importlib.import_module("berbel_2018_ble.button")
binary_sensor = importlib.import_module("berbel_2018_ble.binary_sensor")
brightness = importlib.import_module("berbel_2018_ble.brightness")


class ServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_admin_only_action_targets_single_loaded_entry(self):
        calls = []
        pulse = AsyncMock()
        dim = AsyncMock()
        lift = AsyncMock()
        runtime = types.SimpleNamespace(
            start_dimming_capture=lambda entry: calls.append(entry),
            test_dimming_pulse=pulse, dim_light=dim, test_lift_command=lift,
        )
        entry = types.SimpleNamespace(state=services.ConfigEntryState.LOADED, runtime_data=runtime)
        entries = [entry]
        hass = types.SimpleNamespace(config_entries=types.SimpleNamespace(
            async_entries=lambda domain: entries if domain == const.DOMAIN else []
        ))
        registered = {}

        def register(host, domain, name, handler, *, schema):
            registered[name] = dict(host=host, domain=domain, handler=handler, schema=schema)

        with patch.object(services, "async_register_admin_service", register):
            services.async_setup_services(hass)
        self.assertEqual(set(registered), {"capture_dimming_diagnostics", "test_dimming_pulse", "dim_light", "test_lift_command"})
        diag = registered["capture_dimming_diagnostics"]
        test = registered["test_dimming_pulse"]
        relative = registered["dim_light"]
        lift_action = registered["test_lift_command"]
        self.assertEqual(relative["domain"], const.DOMAIN)
        self.assertEqual(relative["schema"]["seconds"], tuple(range(1, 9)))
        self.assertIs(diag["host"], hass)
        self.assertEqual(diag["domain"], const.DOMAIN)
        self.assertEqual(diag["schema"], {})
        self.assertIs(test["host"], hass)
        self.assertEqual(test["domain"], const.DOMAIN)
        self.assertEqual(set(test["schema"]), {"light", "seconds", "supervised"})
        self.assertEqual(calls, [])  # Registration has no BLE side effects.
        await diag["handler"](None)
        self.assertEqual(calls, [entry])
        call = types.SimpleNamespace(data={"light": "cooktop", "seconds": "0.5", "supervised": False})
        with self.assertRaisesRegex(FakeHAError, "Confirm"):
            await test["handler"](call)
        pulse.assert_not_awaited()
        call.data["supervised"] = True
        await test["handler"](call)
        pulse.assert_awaited_once_with(entry, const.LightChannel.COOKTOP, 0.5)
        await relative["handler"](types.SimpleNamespace(data={"light": "ceiling", "seconds": 8}))
        dim.assert_awaited_once_with(entry, const.LightChannel.CEILING, 8)
        self.assertEqual(lift_action["domain"], const.DOMAIN)
        self.assertEqual(lift_action["schema"]["command"], ("up", "down", "stop"))
        for approved in (False, None):
            with self.assertRaisesRegex(FakeHAError, "Confirm"):
                await lift_action["handler"](types.SimpleNamespace(data={"command": "down", "supervised": approved}))
        lift.assert_not_awaited()
        await lift_action["handler"](types.SimpleNamespace(data={"command": "down", "supervised": True}))
        lift.assert_awaited_once_with(const.LiftCommand.DOWN)
        for invalid in ([], [types.SimpleNamespace(state="not_loaded")], [entry, entry]):
            entries[:] = invalid
            with self.assertRaisesRegex(FakeHAError, "must be loaded"):
                await diag["handler"](None)
            with self.assertRaisesRegex(FakeHAError, "must be loaded"):
                await relative["handler"](types.SimpleNamespace(data={"light": "cooktop", "seconds": 1}))
            with self.assertRaisesRegex(FakeHAError, "must be loaded"):
                await lift_action["handler"](types.SimpleNamespace(data={"command": "up", "supervised": True}))
        self.assertEqual(calls, [entry])
        lift.assert_awaited_once_with(const.LiftCommand.DOWN)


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

    def test_lift_selection_from_owner_frames_and_reserved_value(self):
        for frame, expected, up, down in (
            ("00 80 08 00", const.LiftSelection.NONE, False, False),
            ("80 80 08 00", const.LiftSelection.UP, True, False),
            ("00 81 08 00", const.LiftSelection.DOWN, False, True),
            ("80 81 08 00", const.LiftSelection.RESERVED, False, False),
        ):
            state = protocol.decode_tx(bytes.fromhex(frame))
            self.assertEqual(state.lift_selection, expected)
            self.assertEqual((state.lift_up, state.lift_down), (up, down))
            self.assertTrue(state.ceiling)
            self.assertEqual(state.fan_level, 0)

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


class BrightnessModelTests(unittest.TestCase):
    def test_nine_levels_roundtrip_and_bounds(self):
        for level in range(1, 10):
            self.assertEqual(brightness.level_from_brightness(brightness.brightness_from_level(level)), level)
        self.assertEqual(brightness.brightness_from_level(1), 1)
        self.assertEqual(brightness.brightness_from_level(9), 255)
        for value in (0, 256, True, 5.5):
            with self.assertRaises(ValueError):
                brightness.level_from_brightness(value)

    def test_reset_and_direction_reversal(self):
        reset = brightness.BrightnessEstimate()
        self.assertEqual((reset.level, reset.direction), (9, -1))
        self.assertEqual(reset.pulses_to(7, 8), (2,))
        current = reset.after_pulse(2, 8)
        self.assertEqual((current.position, current.direction), (7, 1))
        self.assertEqual(current.pulses_to(2, 8), (0.5, 5.5))
        primed = current.after_pulse(0.5, 8)
        self.assertEqual((primed.position, primed.direction), (7.5, -1))
        final = primed.after_pulse(5.5, 8)
        self.assertEqual((final.level, final.direction), (2, 1))
        self.assertEqual(final.pulses_to(2, 8), ())

    def test_endpoint_reflection_and_near_endpoint(self):
        reset = brightness.BrightnessEstimate()
        low = reset.after_pulse(8, 8)
        self.assertEqual((low.level, low.direction), (1, 1))
        self.assertEqual((low.after_pulse(8, 8).level, low.after_pulse(8, 8).direction), (9, -1))
        bounced = brightness.BrightnessEstimate(3, -1).after_pulse(4, 8)
        self.assertEqual((bounced.position, bounced.direction), (3, -1))
        self.assertEqual(brightness.BrightnessEstimate(8.75, 1).pulses_to(1, 8), (8,))

    def test_planner_all_levels_directions_and_calibrations(self):
        for sweep in (6, 7.5, 8):
            for quarter in range(4, 37):
                for direction in (-1, 1):
                    for target in range(1, 10):
                        state = brightness.BrightnessEstimate(quarter / 4, direction)
                        plan = state.pulses_to(target, sweep)
                        self.assertLessEqual(len(plan), 2)
                        for seconds in plan:
                            self.assertTrue(0.5 <= seconds <= 8)
                            state = state.after_pulse(seconds, sweep)
                        self.assertEqual(state.level, target, (quarter, direction, target, sweep, plan))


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
        self.initial_cf = "bf 01 00"
        self.probe_values = {uuid: b"\x00" for uuid in UNKNOWN_UUIDS}
        self.probe_properties = {uuid: ["read", "write", "notify"] for uuid in UNKNOWN_UUIDS}

    def get_service(self, uuid):
        return self if uuid == const.SERVICE_UUID else None

    def get_characteristic(self, uuid):
        if uuid in self.probe_properties:
            return types.SimpleNamespace(properties=self.probe_properties[uuid])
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
            if uuid in UNKNOWN_UUIDS:
                self.emit(uuid, self.probe_values[uuid].hex())
            else:
                self.emit(uuid, "0b 80 08 00" if uuid == const.TX_UUID else self.initial_cf)

    async def read_gatt_char(self, uuid):
        self.events.append("read:" + uuid)
        return bytearray(self.probe_values[uuid])

    async def stop_notify(self, uuid):
        self.events.append("unsubscribe:" + uuid)
        self.notifications.pop(uuid, None)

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
            # Model the wire values independently of implementation constants.
            if data in (b"\x08", b"\x09", b"\x0d"):
                byte, mask = {b"\x08": (1, 2), b"\x09": (0, 8), b"\x0d": (2, 8)}[data]
                tx = self.tx[:]
                tx[byte] ^= mask
                self.emit(const.TX_UUID, tx.hex())
            elif data in (b"\x0a", b"\x0b"):
                # Model the verified direction-selection behavior, not
                # physical travel, position or hardware timing.
                tx = self.tx[:]
                current = ((tx[0] >> 7) & 1) | ((tx[1] & 1) << 1)
                requested = 1 if data == b"\x0a" else 2
                selected = 0 if current == requested else requested
                tx[0] = (tx[0] & 0x7f) | ((selected & 1) << 7)
                tx[1] = (tx[1] & 0xfe) | ((selected >> 1) & 1)
                self.emit(const.TX_UUID, tx.hex())
            elif data == b"\x06":
                tx = self.tx[:]
                tx[0] |= 0x20
                self.emit(const.TX_UUID, tx.hex())
            elif data in const.FAN_COMMANDS:
                self.set_level(const.FAN_COMMANDS.index(data))
            elif data in (b"\x0f", b"\x10", b"\x11", b"\x12", b"\x25", b"\x26"):
                # No brightness/stop feedback is known from the hood.
                pass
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

    async def test_lift_select_reverse_and_clear_exact_bytes(self):
        await self.start_session()
        initial = self.hood.state
        await self.hood.test_lift_command(const.LiftCommand.DOWN)
        self.assertEqual(self.hood.state.lift_selection, const.LiftSelection.DOWN)
        await self.hood.test_lift_command(const.LiftCommand.DOWN)  # No accidental same-direction stop.
        self.assertEqual(len(self.client.writes), 1)
        await self.hood.test_lift_command(const.LiftCommand.UP)
        self.assertEqual(self.hood.state.lift_selection, const.LiftSelection.UP)
        await self.hood.test_lift_command(const.LiftCommand.STOP)
        self.assertEqual(self.hood.state.lift_selection, const.LiftSelection.NONE)
        await self.hood.test_lift_command(const.LiftCommand.DOWN)
        await self.hood.test_lift_command(const.LiftCommand.STOP)
        self.assertEqual(self.client.writes, [
            (const.RX_UUID, b"\x0b", False), (const.RX_UUID, b"\x0a", False),
            (const.RX_UUID, b"\x0a", False), (const.RX_UUID, b"\x0b", False),
            (const.RX_UUID, b"\x0b", False),
        ])
        self.assertEqual(self.hood.state, initial)
        result = self.hood.diagnostics()
        self.assertEqual(result["lift_selected_direction"], "none")
        self.assertFalse(result["lift_physical_motion_known"])
        self.assertFalse(result["lift_test_blocked"])

    async def test_lift_stop_uses_latch_even_if_mechanical_endpoint_unknown(self):
        await self.start_session()
        # Owner observed down TX stays latched after the physical lower limit.
        self.client.emit(const.TX_UUID, "00 81 08 00")
        self.assertEqual(self.hood.diagnostics()["lift_selected_direction"], "down")
        self.assertFalse(self.hood.diagnostics()["lift_physical_motion_known"])
        self.assertEqual(self.client.writes, [])
        await self.hood.test_lift_command(const.LiftCommand.STOP)
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x0b", False)])
        self.assertEqual(self.hood.state.lift_selection, const.LiftSelection.NONE)
        with self.assertRaisesRegex(FakeHAError, "No lift direction selected"):
            await self.hood.test_lift_command(const.LiftCommand.STOP)
        self.assertEqual(len(self.client.writes), 1)

    async def test_lift_rejects_not_ready_unsupported_reserved_and_invalid(self):
        with self.assertRaisesRegex(FakeHAError, "not initialized"):
            await self.hood.test_lift_command(const.LiftCommand.UP)
        await self.start_session()
        with self.assertRaisesRegex(FakeHAError, "Invalid"):
            await self.hood.test_lift_command("up")
        self.client.emit(const.CF_UUID, "b7 01 00")
        with self.assertRaisesRegex(FakeHAError, "unsupported"):
            await self.hood.test_lift_command(const.LiftCommand.DOWN)
        self.client.emit(const.CF_UUID, "bf 01 00")
        self.client.emit(const.TX_UUID, "80 81 08 00")
        self.assertEqual(self.hood.diagnostics()["lift_selected_direction"], "reserved")
        for command in const.LiftCommand:
            with self.assertRaisesRegex(FakeHAError, "unknown"):
                await self.hood.test_lift_command(command)
        self.assertEqual(self.client.writes, [])
        self.assertFalse(self.hood.diagnostics()["lift_test_blocked"])

    async def test_lift_rejects_busy_without_queueing(self):
        await self.start_session()
        self.client.emit(const.TX_UUID, "80 80 08 00")
        async with self.hood._command_lock:
            for command in (const.LiftCommand.DOWN, const.LiftCommand.STOP):
                with self.assertRaisesRegex(FakeHAError, "busy"):
                    await self.hood.test_lift_command(command)
        self.assertEqual(self.client.writes, [])
        self.assertEqual(self.hood.state.lift_selection, const.LiftSelection.UP)

    async def test_lift_waits_for_matching_fresh_tx_and_serializes(self):
        await self.start_session()
        self.client.confirm_writes = False
        with patch.object(connection, "CONFIRM_TIMEOUT", 1):
            task = asyncio.create_task(self.hood.test_lift_command(const.LiftCommand.DOWN))
            await self.wait_for_pulse_start()
            self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x0b", False)])
            self.assertEqual(self.hood.state.lift_selection, const.LiftSelection.NONE)
            self.client.emit(const.TX_UUID, "00 82 08 00")  # unrelated effect state
            self.client.emit(const.TX_UUID, "01")  # malformed
            self.client.emit(const.TX_UUID, "80 80 08 00")  # wrong direction
            await checkpoint()
            self.assertFalse(task.done())
            with self.assertRaisesRegex(FakeHAError, "busy"):
                await self.hood.test_lift_command(const.LiftCommand.STOP)
            self.client.emit(const.TX_UUID, "00 81 08 00")
            await task
        self.assertEqual(self.hood.state.lift_selection, const.LiftSelection.DOWN)
        self.assertEqual(len(self.client.writes), 1)

    async def test_lift_timeout_blocks_until_reload_and_no_resend_on_reconnect(self):
        session = await self.start_session()
        self.client.confirm_writes = False
        with self.assertRaisesRegex(FakeHAError, "unconfirmed.*physical remote"):
            await self.hood.test_lift_command(const.LiftCommand.DOWN)
        await session
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x0b", False)])
        self.assertTrue(self.hood.diagnostics()["lift_test_blocked"])
        self.client = FakeClient(events=self.events)
        await self.start_session()
        for command in const.LiftCommand:
            with self.assertRaisesRegex(FakeHAError, "reload"):
                await self.hood.test_lift_command(command)
        self.assertEqual(self.client.writes, [])

    async def test_lift_cancel_does_not_send_stop_or_retry(self):
        session = await self.start_session()
        self.client.confirm_writes = False
        with patch.object(connection, "CONFIRM_TIMEOUT", 1):
            task = asyncio.create_task(self.hood.test_lift_command(const.LiftCommand.UP))
            await self.wait_for_pulse_start()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        await session
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x0a", False)])
        self.assertTrue(self.hood.diagnostics()["lift_test_blocked"])

    async def test_lift_disconnect_during_write_blocks_and_never_resends(self):
        session = await self.start_session()
        original = self.client.write_gatt_char
        self.client.confirm_writes = False

        async def write(uuid, data, response):
            await original(uuid, data, response)
            self.client.is_connected = False
            self.hood._disconnected(self.client)

        self.client.write_gatt_char = write
        with self.assertRaisesRegex(FakeHAError, "physical remote"):
            await self.hood.test_lift_command(const.LiftCommand.UP)
        await session
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x0a", False)])
        self.assertTrue(self.hood.diagnostics()["lift_test_blocked"])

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

    async def test_release_lifecycle_all_entities_reconnect_and_reload(self):
        """Exercise the real entry point and every platform with a fake HA lifecycle."""
        platforms = types.SimpleNamespace(LIGHT="light", FAN="fan", BUTTON="button",
                                          BINARY_SENSOR="binary_sensor")
        config_entries = sys.modules["homeassistant.config_entries"]
        validation = types.ModuleType("homeassistant.helpers.config_validation")
        validation.config_entry_only_config_schema = lambda domain: domain
        registry_module = types.ModuleType("homeassistant.helpers.entity_registry")
        registry_records, removed = {}, []

        def add_registered(entity_id, unique_id, *, domain="button",
                           platform=const.DOMAIN, entry_id="test-entry"):
            registry_records[entity_id] = types.SimpleNamespace(
                domain=domain, platform=platform, unique_id=unique_id,
                config_entry_id=entry_id,
            )

        def get_registered_id(domain, platform, unique_id):
            return next((entity_id for entity_id, record in registry_records.items()
                         if (record.domain, record.platform, record.unique_id)
                         == (domain, platform, unique_id)), None)

        def remove_registered(entity_id):
            removed.append(entity_id)
            del registry_records[entity_id]

        registry = types.SimpleNamespace(
            async_get_entity_id=get_registered_id, async_get=registry_records.get,
            async_remove=remove_registered,
        )
        registry_module.async_get = lambda _hass: registry
        typing_module = types.ModuleType("homeassistant.helpers.typing")
        typing_module.ConfigType = dict
        const_module = types.ModuleType("homeassistant.const")
        const_module.CONF_ADDRESS = "address"
        const_module.Platform = platforms
        # The existing module fakes deliberately omit the integration entry point.
        # Load its actual source here without changing the persistent fake package.
        loader = importlib.machinery.SourceFileLoader(
            "berbel_2018_ble._entrypoint",
            str(ROOT / "custom_components" / const.DOMAIN / "__init__.py"),
        )
        spec = importlib.util.spec_from_loader(loader.name, loader, is_package=False)
        entrypoint = importlib.util.module_from_spec(spec)
        with patch.object(config_entries, "ConfigEntry", object, create=True), patch.dict(
            sys.modules, {
                "homeassistant.const": const_module,
                "homeassistant.helpers.config_validation": validation,
                "homeassistant.helpers.entity_registry": registry_module,
                "homeassistant.helpers.typing": typing_module,
            },
        ):
            spec.loader.exec_module(entrypoint)

        expected = {"fan", "cooktop_light", "effect_light", "ceiling_light",
                    "lift_up",
                    "lift_down", "lift_stop", "start_post_run", "post_run_active"}
        entities, unload_callbacks = [], []
        entry = self._pulse_entry()
        entry.data = {"address": TEST_ADDRESS, "adapter": "auto"}
        entry.options = {"cooktop_sweep_seconds": 7.0}
        entry.entry_id = "test-entry"
        # Include renamed old buttons, retained IDs, another integration,
        # another hood and a different entity domain with the same unique ID.
        retired = {
            f"button.renamed_{channel.value}": f"{TEST_ADDRESS}_{channel.value}_dim"
            for channel in const.LightChannel
        }
        for entity_id, unique_id in retired.items():
            add_registered(entity_id, unique_id)
        for suffix in expected:
            domain = ("light" if suffix.endswith("_light") else
                      "fan" if suffix == "fan" else
                      "binary_sensor" if suffix == "post_run_active" else "button")
            add_registered(f"{domain}.retained_{suffix}", f"{TEST_ADDRESS}_{suffix}", domain=domain)
        add_registered("button.other_hood", "02:00:00:00:00:02_cooktop_dim", entry_id="other-entry")
        add_registered("button.other_integration", f"{TEST_ADDRESS}_cooktop_dim", platform="berbel")
        add_registered("light.other_entity", f"{TEST_ADDRESS}_cooktop_dim", domain="light")
        add_registered("button.similar_suffix", f"{TEST_ADDRESS}_extra_cooktop_dim")
        preserved = {entity_id for entity_id in registry_records if entity_id not in retired}
        entry.async_on_unload = unload_callbacks.append
        modules = {"light": light, "fan": fan, "button": button, "binary_sensor": binary_sensor}

        async def forward(current, names):
            self.assertIs(current, entry)
            self.assertEqual(set(names), set(modules))
            for name in names:
                await modules[name].async_setup_entry(None, current, entities.extend)

        async def unload_platforms(current, names):
            self.assertIs(current, entry)
            self.assertEqual(set(names), set(modules))
            for entity in entities:
                entity.remove_listener()
            return True

        hass = types.SimpleNamespace(config_entries=types.SimpleNamespace(
            async_forward_entry_setups=forward, async_unload_platforms=unload_platforms,
        ))

        def make_client(*args, **kwargs):
            self.client.disconnected_callback = kwargs["disconnected_callback"]
            return self.client

        async def wait_ready(runtime):
            async with asyncio.timeout(1):
                while not runtime.available:
                    runtime._changed.clear()
                    await runtime._changed.wait()

        def assert_identity():
            self.assertEqual(len(entities), 9)
            self.assertEqual({e._attr_unique_id for e in entities},
                             {f"{TEST_ADDRESS}_{suffix}" for suffix in expected})
            for entity in entities:
                self.assertEqual(entity._attr_device_info["identifiers"],
                                 {(const.DOMAIN, TEST_ADDRESS)})

        with patch.object(connection.BerbelConnection, "_find_device",
                          return_value=(object(), "/org/bluez/hci0")), patch.object(
            connection, "BleakClient", make_client
        ):
            for cycle in range(2):
                self.client = FakeClient(events=self.events)
                self.assertTrue(await entrypoint.async_setup_entry(hass, entry))
                runtime = entry.runtime_data
                self.assertEqual(set(removed), set(retired))
                self.assertEqual(len(removed), 3)
                # Repeated setup must not remove matching unique IDs owned by
                # another config entry, nor any of the nine retained entities.
                self.assertEqual(set(registry_records), preserved)
                try:
                    await wait_ready(runtime)
                    assert_identity()
                    self.assertEqual(runtime.sweep_seconds(const.LightChannel.COOKTOP), 7.0)
                    for entity in entities:
                        await entity.async_added_to_hass()
                    if cycle == 0:
                        old_client = self.client
                        self.client = FakeClient(events=self.events)
                        await old_client.disconnect()
                        self.assertFalse(runtime.available)
                        await wait_ready(runtime)
                        self.assertIs(runtime.client, self.client)
                        assert_identity()
                        old_client.emit(const.TX_UUID, "00 00 00 00")
                        self.assertEqual(runtime.state.fan_level, 3)
                        self.assertEqual(old_client.writes, [])
                    self.assertEqual(self.client.writes, [])
                    # A refused unload must leave the working entry running.
                    if cycle == 0:
                        with patch.object(hass.config_entries, "async_unload_platforms",
                                          new=AsyncMock(return_value=False)):
                            self.assertFalse(await entrypoint.async_unload_entry(hass, entry))
                            self.assertTrue(runtime.available)
                    self.assertTrue(await entrypoint.async_unload_entry(hass, entry))
                    self.assertFalse(runtime.available)
                    self.assertIsNone(runtime.client)
                    self.assertIsNone(runtime.gatt)
                    self.assertIsNone(runtime._task)
                finally:
                    await runtime.stop()
                    for callback in unload_callbacks:
                        callback()
                self.assertEqual(runtime._listeners, set())
                self.assertEqual(self.client.writes, [])
                self.assertEqual(self.events[-2:], ["disconnect", "unregister"])
                entities.clear()
                unload_callbacks.clear()
                if cycle == 0:
                    add_registered("button.foreign_entry", f"{TEST_ADDRESS}_cooktop_dim",
                                   entry_id="other-entry")
                    preserved.add("button.foreign_entry")
        self.assertEqual(self.events.count("register"), 3)
        self.assertEqual(self.events.count("unregister"), 3)

    async def test_release_diagnostics_redact_target_address(self):
        """The download omits the configured MAC and known D-Bus path spellings."""
        diagnostics = importlib.import_module("berbel_2018_ble.diagnostics")
        await self.start_session()
        # Use a fictional address with letters to exercise all four spellings.
        address = "02:AB:CD:EF:12:34"
        self.hood.address = address
        forms = (address, address.lower(), address.replace(":", "_"),
                 address.lower().replace(":", "_"))
        self.hood.last_error = " ".join(forms)
        entry = types.SimpleNamespace(runtime_data=self.hood)
        result = await diagnostics.async_get_config_entry_diagnostics(None, entry)
        self.assertEqual(result["last_error"], " ".join(["**REDACTED**"] * 4))
        for value in forms:
            self.assertNotIn(value, json.dumps(result))
        self.assertEqual(result["tx_raw"], self.hood.tx_raw)
        self.assertEqual(result["cf_raw"], self.hood.cf_raw)
        self.assertEqual(self.hood.last_error, " ".join(forms))
        self.assertEqual(self.client.writes, [])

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
        self.assertTrue(light.BerbelEffectLight(self.hood, self._pulse_entry()).available)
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
        self.assertEqual(entity._attr_device_info, light.BerbelEffectLight(self.hood, self._pulse_entry())._attr_device_info)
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

    async def setup_lights(self):
        entities = []
        cleanup = []
        entry = self._pulse_entry()
        entry.runtime_data = self.hood
        entry.async_on_unload = cleanup.append
        await light.async_setup_entry(None, entry, entities.extend)
        for callback in cleanup:
            self.addCleanup(callback)
        return entities, cleanup

    async def test_light_entities_discovered_from_ready_cf_once(self):
        entities, _ = await self.setup_lights()
        self.assertEqual([e._attr_name for e in entities], ["Effect light", "Cooktop light"])
        self.assertTrue(all(not e.available and e.is_on is None for e in entities))
        await self.start_session()
        self.assertEqual([e._attr_name for e in entities],
                         ["Effect light", "Cooktop light", "Ceiling light"])
        self.assertEqual([e._attr_unique_id for e in entities], [
            f"{TEST_ADDRESS}_effect_light", f"{TEST_ADDRESS}_cooktop_light",
            f"{TEST_ADDRESS}_ceiling_light",
        ])
        for entity in entities:
            self.assertEqual(entity._attr_device_info, fan.BerbelFan(self.hood)._attr_device_info)
            self.assertFalse(entity._attr_should_poll)
            await entity.async_added_to_hass()
            self.assertEqual(entity._attr_supported_color_modes, {ColorMode.BRIGHTNESS})
            self.assertTrue(entity.available)
        self.assertEqual([e.is_on for e in entities], [False, True, True])
        self.client.emit(const.CF_UUID, "bf 01 00")
        self.assertEqual(len(entities), 3)
        self.assertEqual(self.client.writes, [])

    async def test_light_setup_already_initialized(self):
        await self.start_session()
        entities, _ = await self.setup_lights()
        self.assertEqual(len(entities), 3)
        self.assertEqual(self.client.writes, [])

    async def test_ceiling_capability_delays_entity_and_guards_commands(self):
        self.client.initial_cf = "01 00 00"  # effect, no ceiling or dimmer
        await self.start_session()
        entities, _ = await self.setup_lights()
        self.assertEqual(len(entities), 2)
        self.assertTrue(entities[1].available)  # dimmer absence is not cooktop absence
        ceiling = light.BerbelCeilingLight(self.hood, self._pulse_entry())
        self.assertFalse(ceiling.available)
        self.assertIsNone(ceiling.is_on)
        with self.assertRaisesRegex(FakeHAError, "unsupported"):
            await ceiling.async_turn_off()
        self.assertEqual(self.client.writes, [])
        # Later CF reports capability; the entity appears once, not on every TX.
        self.client.emit(const.CF_UUID, "05 00 00")
        self.assertEqual(len(entities), 3)
        self.assertTrue(entities[2].is_on)
        self.client.emit(const.CF_UUID, "01 00 00")
        self.assertFalse(entities[2].available)
        self.assertIsNone(entities[2].is_on)
        with self.assertRaisesRegex(FakeHAError, "unsupported"):
            await entities[2].async_turn_off()
        self.client.emit(const.CF_UUID, "05 00 00")
        self.assertEqual(len(entities), 3)
        self.assertEqual(self.client.writes, [])

    async def test_discovery_listener_removed_on_unload_before_ceiling_found(self):
        self.client.initial_cf = "01 00 00"
        await self.start_session()
        entities, cleanup = await self.setup_lights()
        self.assertEqual(len(entities), 2)
        for callback in cleanup:
            callback()
        self.client.emit(const.CF_UUID, "05 00 00")
        self.assertEqual(len(entities), 2)
        self.assertEqual(self.client.writes, [])

    async def test_effect_missing_capability_preserves_identity_without_writes(self):
        self.client.initial_cf = "04 00 00"
        await self.start_session()
        entities, _ = await self.setup_lights()
        effect = entities[0]
        self.assertEqual(effect._attr_unique_id, f"{TEST_ADDRESS}_effect_light")
        self.assertFalse(effect.available)
        self.assertIsNone(effect.is_on)
        with self.assertRaisesRegex(FakeHAError, "unsupported"):
            await effect.async_turn_on()
        self.assertEqual(self.client.writes, [])

    async def test_new_lights_exact_bytes_independence_idempotence_and_remote(self):
        await self.start_session()
        entities, _ = await self.setup_lights()
        effect, cooktop, ceiling = entities
        for e in entities:
            await e.async_added_to_hass()
        await cooktop.async_turn_off()
        self.assertEqual([e.is_on for e in entities], [False, False, True])
        await cooktop.async_turn_off()
        await ceiling.async_turn_off()
        self.assertEqual([e.is_on for e in entities], [False, False, False])
        await ceiling.async_turn_off()
        await cooktop.async_turn_on()
        await ceiling.async_turn_on()
        await effect.async_turn_on()
        self.assertEqual([e.is_on for e in entities], [True, True, True])
        self.assertEqual(self.hood.state.fan_level, 3)
        self.assertEqual(self.client.writes, [
            (const.RX_UUID, b"\x09", False), (const.RX_UUID, b"\x0d", False),
            (const.RX_UUID, b"\x09", False), (const.RX_UUID, b"\x0d", False),
            (const.RX_UUID, b"\x08", False),
        ])
        before = len(self.client.writes)
        before_updates = cooktop.updates
        self.client.emit(const.TX_UUID, "03 82 00 00")
        self.assertEqual([e.is_on for e in entities], [True, False, False])
        self.assertGreater(cooktop.updates, before_updates)
        cooktop.remove_listener()
        after_updates = cooktop.updates
        self.client.emit(const.TX_UUID, "0b 82 00 00")
        self.assertTrue(cooktop.is_on)
        self.assertEqual(cooktop.updates, after_updates)
        self.assertEqual(len(self.client.writes), before)

    async def test_new_light_rejected_before_initialization_and_bad_requests(self):
        for channel in (const.LightChannel.COOKTOP, const.LightChannel.CEILING):
            with self.assertRaises(FakeHAError):
                await self.hood.set_light(channel, True)
        await self.start_session()
        for channel, target in (("bad", True), ("cooktop", True),
                                (const.LightChannel.COOKTOP, 1)):
            with self.assertRaisesRegex(FakeHAError, "Invalid"):
                await self.hood.set_light(channel, target)
        self.assertEqual(self.client.writes, [])

    async def test_light_waits_for_matching_tx_without_optimistic_state(self):
        await self.start_session()
        cooktop = light.BerbelCooktopLight(self.hood, self._pulse_entry())
        wrote = asyncio.Event()
        async def write(uuid, data, response):
            self.client.writes.append((uuid, data, response))
            wrote.set()
        self.client.write_gatt_char = write
        command = asyncio.create_task(cooktop.async_turn_off())
        await wrote.wait()
        self.assertTrue(cooktop.is_on)
        self.client.emit(const.TX_UUID, "0b 82 00 00")  # other lights only
        await checkpoint()
        self.assertFalse(command.done())
        self.assertTrue(cooktop.is_on)
        self.client.emit(const.TX_UUID, "03 82 00 00")
        await command
        self.assertFalse(cooktop.is_on)
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x09", False)])

    async def test_light_unrelated_malformed_stale_tx_does_not_confirm_or_resend(self):
        session = await self.start_session()
        stale = FakeClient()
        async def write(uuid, data, response):
            self.client.writes.append((uuid, data, response))
            self.client.emit(const.CF_UUID, "bf 01 00")
            self.client.emit(const.TX_UUID, "00")
            self.client.emit(const.TX_UUID, "03 82 08 00")  # ceiling not changed
            self.hood._notification(stale, "TX", bytearray.fromhex("03 82 00 00"))
        self.client.write_gatt_char = write
        with self.assertRaisesRegex(FakeHAError, "not confirmed"):
            await self.hood.set_light(const.LightChannel.CEILING, False)
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x0d", False)])
        self.assertFalse(self.hood.available)
        await session
        self.assertIn("unregister", self.events)

    async def test_all_lights_and_fan_share_lock_and_check_latest_state(self):
        await self.start_session()
        first_write = asyncio.Event()
        release = asyncio.Event()
        original_write = self.client.write_gatt_char
        async def write(uuid, data, response):
            if data == b"\x09":
                first_write.set()
                await release.wait()
            await original_write(uuid, data, response)
        self.client.write_gatt_char = write
        one = asyncio.create_task(self.hood.set_light(const.LightChannel.COOKTOP, False))
        await first_write.wait()
        tasks = [asyncio.create_task(action) for action in (
            self.hood.set_light(const.LightChannel.CEILING, False),
            self.hood.set_effect(True),
            self.hood.set_fan_level(1),
            self.hood.set_light(const.LightChannel.COOKTOP, False),
        )]
        await checkpoint()
        self.assertEqual(self.client.writes, [])
        release.set()
        await asyncio.gather(one, *tasks)
        self.assertEqual([x[1] for x in self.client.writes],
                         [b"\x09", b"\x0d", b"\x08", b"\x01"])
        self.assertEqual(self.hood.state.fan_level, 1)
        self.assertTrue(self.hood.state.effect)
        self.assertFalse(self.hood.state.ceiling)
        self.assertFalse(self.hood.state.cooktop)

    async def test_queued_ceiling_rechecks_capability_under_lock(self):
        await self.start_session()
        async with self.hood._command_lock:
            command = asyncio.create_task(self.hood.set_light(const.LightChannel.CEILING, False))
            await checkpoint()
            self.client.emit(const.CF_UUID, "01 00 00")
        with self.assertRaisesRegex(FakeHAError, "unsupported"):
            await command
        self.assertTrue(self.hood.available)
        self.assertEqual(self.client.writes, [])

    async def test_queued_light_cannot_cross_session(self):
        await self.start_session()
        async with self.hood._command_lock:
            command = asyncio.create_task(self.hood.set_light(const.LightChannel.COOKTOP, False))
            await checkpoint()
            old_client, old_session = self.hood.client, self.hood._session_end
            replacement = FakeClient()
            replacement.is_connected = True
            self.hood.client = replacement
            self.hood._session_end = asyncio.Event()
        try:
            with self.assertRaisesRegex(FakeHAError, "session ended"):
                await command
            self.assertEqual(replacement.writes, [])
            self.assertEqual(old_client.writes, [])
        finally:
            self.hood.client, self.hood._session_end = old_client, old_session

    async def test_new_lights_available_with_unknown_fan_level(self):
        await self.start_session()
        entities, _ = await self.setup_lights()
        self.client.set_level(7)
        self.assertFalse(fan.BerbelFan(self.hood).available)
        self.assertTrue(all(e.available for e in entities))
        await entities[1].async_turn_off()
        self.assertFalse(entities[1].is_on)
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x09", False)])

    async def test_light_cancellation_never_retries(self):
        session = await self.start_session()
        started = asyncio.Event()
        async def write(uuid, data, response):
            self.client.writes.append((uuid, data, response))
            started.set()
            await asyncio.Event().wait()
        self.client.write_gatt_char = write
        command = asyncio.create_task(self.hood.set_light(const.LightChannel.COOKTOP, False))
        await started.wait()
        command.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await command
        self.assertFalse(self.hood.available)
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x09", False)])
        await session

    async def test_light_disconnect_during_write_never_retries(self):
        session = await self.start_session()
        async def write(uuid, data, response):
            self.client.writes.append((uuid, data, response))
            self.client.is_connected = False
            self.hood._disconnected(self.client)
        self.client.write_gatt_char = write
        with self.assertRaisesRegex(FakeHAError, "not confirmed"):
            await self.hood.set_light(const.LightChannel.CEILING, False)
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x0d", False)])
        self.assertFalse(self.hood.available)
        await session

    def _button_entry(self, connection_override=None):
        unload = []
        entry = self._pulse_entry()
        entry.runtime_data = self.hood if connection_override is None else connection_override
        entry.async_on_unload = unload.append
        return entry, unload

    async def test_dim_capabilities_never_create_retired_buttons(self):
        entry, unload = self._button_entry()
        added = []
        await button.async_setup_entry(None, entry, added.extend)
        self.assertEqual(added, [])  # No optimistic entities before CF/TX.
        self.client.initial_cf = "b7 01 00"  # All dimmers, no lift.
        await self.start_session()
        self.assertEqual(len(added), 1)
        self.assertIsInstance(added[0], button.BerbelPostRunButton)
        for config in ("87 01 00", "b7 01 00", "01 00 00", "11 00 00"):
            self.client.emit(const.CF_UUID, config)
            self.assertEqual(len(added), 1)
        self.client.emit(const.TX_UUID, "08 82 08 00")
        self.assertEqual(len(added), 1)
        for cleanup in unload:
            cleanup()
        self.assertEqual(self.client.writes, [])

    async def test_button_discovery_unload_before_lift_capability(self):
        self.client.initial_cf = "01 00 00"  # Effect light present, no dimmers or lift.
        await self.start_session()
        entry, unload = self._button_entry()
        added = []
        await button.async_setup_entry(None, entry, added.extend)
        self.assertEqual(len(added), 1)
        self.assertIsInstance(added[0], button.BerbelPostRunButton)
        self.client.emit(const.CF_UUID, "11 00 00")
        self.assertEqual(len(added), 1)
        for cleanup in unload:
            cleanup()
        self.client.emit(const.CF_UUID, "bf 01 00")
        self.assertEqual(len(added), 1)
        self.assertEqual(self.client.writes, [])

    async def test_lift_buttons_discovery_lifecycle_and_stable_ids(self):
        entry, unload = self._button_entry()
        added = []
        self.client.initial_cf = "b7 01 00"  # All dimmers, no lift.
        await button.async_setup_entry(None, entry, added.extend)
        self.assertEqual(added, [])
        await self.start_session()
        self.assertEqual(len(added), 1)
        self.assertEqual(len([e for e in added if isinstance(e, button.BerbelPostRunButton)]), 1)
        # Creating post-run must not remove the listener before lift is found.
        self.client.emit(const.CF_UUID, "bf 01 00")
        lifts = {e._command: e for e in added if isinstance(e, button.BerbelLiftButton)}
        self.assertEqual(set(lifts), set(const.LiftCommand))
        self.assertEqual(len(added), 4)
        for command, entity in lifts.items():
            self.assertEqual(entity._attr_unique_id, f"{TEST_ADDRESS}_lift_{command.value}")
            self.assertEqual(entity._attr_translation_key, "lift_" + command.value)
            self.assertEqual(entity._attr_device_info["identifiers"], {(const.DOMAIN, TEST_ADDRESS)})
            await entity.async_added_to_hass()
        self.assertTrue(lifts[const.LiftCommand.UP].available)
        self.assertTrue(lifts[const.LiftCommand.DOWN].available)
        self.assertFalse(lifts[const.LiftCommand.STOP].available)
        self.client.emit(const.TX_UUID, "00 81 08 00")
        self.assertTrue(lifts[const.LiftCommand.STOP].available)
        self.assertEqual(lifts[const.LiftCommand.STOP].updates, 1)
        self.client.emit(const.CF_UUID, "b7 01 00")
        self.assertTrue(all(not e.available for e in lifts.values()))
        self.client.emit(const.CF_UUID, "bf 01 00")
        self.assertTrue(all(e.available for e in lifts.values()))
        self.assertEqual(len(added), 4)
        for entity in lifts.values():
            entity.remove_listener()
        updates = [e.updates for e in lifts.values()]
        self.client.emit(const.TX_UUID, "00 80 08 00")
        self.assertEqual([e.updates for e in lifts.values()], updates)
        for cleanup in unload:
            cleanup()
        self.assertEqual(self.client.writes, [])

    async def test_lift_buttons_initial_capability_and_no_automatic_writes(self):
        entry, unload = self._button_entry()
        added = []
        await self.start_session()
        await button.async_setup_entry(None, entry, added.extend)
        self.assertEqual(len(added), 4)
        self.assertEqual(len([e for e in added if isinstance(e, button.BerbelLiftButton)]), 3)
        self.client.emit(const.CF_UUID, "bf 01 00")
        self.assertEqual(len(added), 4)
        for cleanup in unload:
            cleanup()
        self.assertEqual(self.client.writes, [])

    async def test_lift_buttons_press_exact_bytes_reverse_stop_and_no_repeat(self):
        await self.start_session()
        entry, _ = self._button_entry()
        up, down, stop = (button.BerbelLiftButton(entry, command) for command in
                          (const.LiftCommand.UP, const.LiftCommand.DOWN, const.LiftCommand.STOP))
        self.assertFalse(stop.available)
        await down.async_press()
        self.assertTrue(stop.available)
        await down.async_press()  # No second toggle.
        self.assertEqual(self.hood.state.lift_selection, const.LiftSelection.DOWN)
        await up.async_press()
        await up.async_press()
        self.assertEqual(self.hood.state.lift_selection, const.LiftSelection.UP)
        await stop.async_press()
        self.assertFalse(stop.available)
        await up.async_press()
        await down.async_press()
        await stop.async_press()
        self.assertFalse(stop.available)
        self.assertEqual(self.client.writes, [
            (const.RX_UUID, bytes([value]), False)
            for value in (0x0b, 0x0a, 0x0a, 0x0a, 0x0b, 0x0b)
        ])
        self.assertFalse(self.hood.diagnostics()["lift_physical_motion_known"])

    async def test_lift_buttons_reject_unavailable_reserved_busy_and_no_selection(self):
        entry, _ = self._button_entry()
        buttons = {command: button.BerbelLiftButton(entry, command) for command in const.LiftCommand}
        self.assertTrue(all(not e.available for e in buttons.values()))
        with self.assertRaisesRegex(FakeHAError, "not initialized"):
            await buttons[const.LiftCommand.UP].async_press()
        await self.start_session()
        with self.assertRaisesRegex(FakeHAError, "No lift direction selected"):
            await buttons[const.LiftCommand.STOP].async_press()
        self.client.emit(const.TX_UUID, "80 81 08 00")
        self.assertTrue(all(not e.available for e in buttons.values()))
        for entity in buttons.values():
            with self.assertRaisesRegex(FakeHAError, "selection unknown"):
                await entity.async_press()
        self.client.emit(const.TX_UUID, "00 81 08 00")
        self.client.emit(const.CF_UUID, "b7 01 00")
        self.assertTrue(all(not e.available for e in buttons.values()))
        with self.assertRaisesRegex(FakeHAError, "unsupported"):
            await buttons[const.LiftCommand.STOP].async_press()
        self.client.emit(const.CF_UUID, "bf 01 00")
        async with self.hood._command_lock:
            for entity in buttons.values():
                with self.assertRaisesRegex(FakeHAError, "busy"):
                    await entity.async_press()
        self.assertEqual(self.client.writes, [])

    async def test_lift_button_unconfirmed_command_blocks_other_buttons_and_test_action(self):
        session = await self.start_session()
        entry, _ = self._button_entry()
        buttons = {command: button.BerbelLiftButton(entry, command) for command in const.LiftCommand}
        self.client.confirm_writes = False
        with self.assertRaisesRegex(FakeHAError, "unconfirmed"):
            await buttons[const.LiftCommand.DOWN].async_press()
        await session
        self.client = FakeClient(events=self.events)
        await self.start_session()
        self.assertTrue(all(not entity.available for entity in buttons.values()))
        for entity in buttons.values():
            with self.assertRaisesRegex(FakeHAError, "reload"):
                await entity.async_press()
        with self.assertRaisesRegex(FakeHAError, "reload"):
            await self.hood.test_lift_command(const.LiftCommand.UP)
        self.assertEqual(self.client.writes, [])

    async def test_post_run_entities_manual_log_and_remote_feedback(self):
        entry, unload = self._button_entry()
        added, sensors = [], []
        await button.async_setup_entry(None, entry, added.extend)
        await binary_sensor.async_setup_entry(None, entry, sensors.extend)
        self.assertEqual(len(sensors), 1)
        sensor = sensors[0]
        self.assertFalse(sensor.available)
        self.assertIsNone(sensor.is_on)
        self.assertEqual(added, [])
        await self.start_session()
        post = next(e for e in added if isinstance(e, button.BerbelPostRunButton))
        self.assertEqual(post._attr_unique_id, f"{TEST_ADDRESS}_start_post_run")
        self.assertEqual(sensor._attr_unique_id, f"{TEST_ADDRESS}_post_run_active")
        for entity in (post, sensor):
            self.assertEqual(entity._attr_device_info["identifiers"], {(const.DOMAIN, TEST_ADDRESS)})
            await entity.async_added_to_hass()
        self.assertFalse(self.hood.config["auto_trailing"])
        self.assertTrue(post.available)
        for frame, level, active in (
            ("09 82 08 00", 1, False),
            ("29 82 08 00", 1, True),
            ("08 82 08 00", 0, False),
            ("0b 80 00 00", 3, False),
        ):
            self.client.emit(const.TX_UUID, frame)
            self.assertEqual(self.hood.state.fan_level, level)
            self.assertEqual(sensor.is_on, active)
            self.assertEqual(post.available, level > 0 and not active)
        self.assertEqual(sensor.updates, 4)
        self.assertEqual(post.updates, 4)
        # Unknown fan level doesn't invalidate an independent TX flag.
        self.client.emit(const.TX_UUID, "2f 80 00 00")
        self.assertTrue(sensor.is_on)
        self.assertFalse(post.available)
        # A CF update changing auto-trailing configuration creates no extra button.
        self.client.emit(const.CF_UUID, "ff 01 00")
        self.assertEqual(len([e for e in added if isinstance(e, button.BerbelPostRunButton)]), 1)
        for entity in (post, sensor):
            entity.remove_listener()
        snapshots = (post.updates, sensor.updates)
        self.client.emit(const.TX_UUID, "00 80 00 00")
        self.assertEqual((post.updates, sensor.updates), snapshots)
        self.hood._invalidate()
        self.assertFalse(sensor.available)
        self.assertIsNone(sensor.is_on)
        self.assertFalse(post.available)
        for cleanup in unload:
            cleanup()
        self.assertEqual(self.client.writes, [])

    async def test_post_run_start_exact_byte_and_idempotence(self):
        await self.start_session()
        entry, _ = self._button_entry()
        post = button.BerbelPostRunButton(entry)
        sensor = binary_sensor.BerbelPostRunActive(self.hood)
        self.client.emit(const.TX_UUID, "09 82 08 00")
        initial = self.hood.state
        await post.async_press()
        self.assertTrue(sensor.is_on)
        self.assertFalse(post.available)
        self.assertEqual(self.hood.state.fan_level, initial.fan_level)
        self.assertEqual(self.hood.state.cooktop, initial.cooktop)
        await post.async_press()
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x06", False)])
        self.client.emit(const.TX_UUID, "08 82 08 00")
        self.assertFalse(sensor.is_on)
        self.assertFalse(post.available)
        self.assertEqual(len(self.client.writes), 1)

    async def test_post_run_reject_off_unknown_intensive_and_unready(self):
        with self.assertRaisesRegex(FakeHAError, "not initialized"):
            await self.hood.start_post_run()
        await self.start_session()
        for frame in ("08 82 08 00", "0e 82 08 00", "0d 82 08 00"):
            self.client.emit(const.TX_UUID, frame)
            self.assertFalse(self.hood.post_run_button_available)
            with self.assertRaisesRegex(FakeHAError, "running fan"):
                await self.hood.start_post_run()
        self.assertEqual(self.client.writes, [])

    async def test_post_run_rechecks_after_lock_remote_activation_or_off(self):
        await self.start_session()
        for frame in ("29 82 08 00", "08 82 08 00"):
            self.client.emit(const.TX_UUID, "09 82 08 00")
            async with self.hood._command_lock:
                pending = asyncio.create_task(self.hood.start_post_run())
                await checkpoint()
                self.client.emit(const.TX_UUID, frame)
                self.assertEqual(self.client.writes, [])
            if frame.startswith("29"):
                await pending
            else:
                with self.assertRaisesRegex(FakeHAError, "running fan"):
                    await pending
            self.assertEqual(self.client.writes, [])

    async def test_post_run_requires_fresh_matching_tx_and_serializes(self):
        await self.start_session()
        self.client.confirm_writes = False
        with patch.object(connection, "CONFIRM_TIMEOUT", 1):
            task = asyncio.create_task(self.hood.start_post_run())
            await checkpoint()
            self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x06", False)])
            second = asyncio.create_task(self.hood.start_post_run())
            self.hood._notification(self.client, "TX", bytearray.fromhex("29"))
            self.client.emit(const.CF_UUID, "ff 01 00")
            self.client.emit(const.TX_UUID, "09 82 08 00")
            await checkpoint()
            self.assertFalse(task.done())
            self.assertFalse(second.done())
            self.assertFalse(self.hood.state.trailing)
            self.client.emit(const.TX_UUID, "29 82 08 00")
            await asyncio.gather(task, second)
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x06", False)])
        self.assertTrue(self.hood.state.trailing)

    async def test_post_run_unconfirmed_invalidates_without_resend(self):
        session = await self.start_session()
        self.client.confirm_writes = False
        with self.assertRaisesRegex(FakeHAError, "not confirmed"):
            await self.hood.start_post_run()
        self.assertFalse(self.hood.available)
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x06", False)])
        await session
        self.client = FakeClient(events=self.events)
        await self.start_session()
        self.assertEqual(self.client.writes, [])
        self.assertFalse(self.hood.state.trailing)

    async def test_relative_action_default_and_no_optimistic_state(self):
        await self.start_session()
        entry = self._pulse_entry()
        initial = self.hood.state
        started = asyncio.get_running_loop().time()
        await self.hood.dim_light(entry, const.LightChannel.COOKTOP)
        self.assertGreaterEqual(asyncio.get_running_loop().time() - started, 0.99)
        self.assertEqual(self.client.writes, [
            (const.RX_UUID, b"\x0f", False), (const.RX_UUID, b"\x10", False),
        ])
        self.assertEqual(self.hood.state, initial)
        result = self.hood.diagnostics()["last_dimming_pulse"]
        self.assertEqual(result["requested_seconds"], 1)
        self.assertEqual(result["status"], "writes_submitted_unconfirmed")
        self.assertFalse(result["physical_stop_confirmed"])
        self.hood._pulse_blocked = True
        with self.assertRaisesRegex(FakeHAError, "reload"):
            await self.hood.dim_light(entry, const.LightChannel.COOKTOP)
        self.assertEqual(len(self.client.writes), 2)

    async def test_relative_duration_range_and_validation(self):
        await self.start_session()
        entry = self._pulse_entry()
        expected = tuple(range(1, 9))
        self.assertEqual(const.DIM_SECONDS, expected)
        with patch.object(self.hood, "_execute_dimming_pulse", new=AsyncMock()) as run:
            for seconds in expected:
                await self.hood.dim_light(entry, const.LightChannel.COOKTOP, seconds)
                self.assertEqual(run.await_args.args[3], float(seconds))
            await self.hood.dim_light(entry, const.LightChannel.COOKTOP)
            self.assertEqual(run.await_args.args[3], 1)
            for bad in (0, 0.5, 1.5, 9, True, float("nan"), "8"):
                with self.assertRaisesRegex(FakeHAError, "1 to 8"):
                    await self.hood.dim_light(entry, const.LightChannel.COOKTOP, bad)
            self.assertEqual(run.await_count, 9)
        self.assertEqual(self.client.writes, [])

    async def test_relative_eight_second_pulse_has_finite_deadline(self):
        await self.start_session()
        entry = self._pulse_entry()
        initial = self.hood.state
        begin = asyncio.get_running_loop().time()
        await asyncio.wait_for(self.hood.dim_light(entry, const.LightChannel.COOKTOP, 8), 10)
        elapsed = asyncio.get_running_loop().time() - begin
        self.assertGreaterEqual(elapsed, 7.99)
        self.assertEqual(self.client.writes, [
            (const.RX_UUID, b"\x0f", False), (const.RX_UUID, b"\x10", False),
        ])
        self.assertEqual(self.hood.state, initial)
        result = self.hood.diagnostics()["last_dimming_pulse"]
        self.assertEqual(result["requested_seconds"], 8)
        self.assertEqual(result["status"], "writes_submitted_unconfirmed")

    async def test_relative_long_pulse_same_light_off_stops_before_toggle(self):
        await self.start_session()
        task = asyncio.create_task(self.hood.dim_light(self._pulse_entry(), const.LightChannel.COOKTOP, 8))
        await self.wait_for_pulse_start()
        await asyncio.wait_for(self.hood.set_light(const.LightChannel.COOKTOP, False), 1)
        with self.assertRaisesRegex(FakeHAError, "interrupted"):
            await task
        self.assertEqual(self.client.writes, [
            (const.RX_UUID, b"\x0f", False), (const.RX_UUID, b"\x10", False),
            (const.RX_UUID, b"\x09", False),
        ])
        self.assertFalse(self.hood.state.cooktop)
        self.assertTrue(self.hood.available)

    async def test_relative_long_pulse_caps_uncertain_start_write(self):
        session = await self.start_session()
        original_write = self.client.write_gatt_char

        async def write(uuid, data, response):
            await original_write(uuid, data, response)
            if data == b"\x0f":
                await asyncio.Event().wait()

        self.client.write_gatt_char = write
        with patch.object(connection, "DIM_START_TIMEOUT", 0.03):
            with self.assertRaisesRegex(FakeHAError, "uncertain"):
                await asyncio.wait_for(
                    self.hood.dim_light(self._pulse_entry(), const.LightChannel.COOKTOP, 8), 1
                )
        await session
        self.assertEqual(self.client.writes, [
            (const.RX_UUID, b"\x0f", False), (const.RX_UUID, b"\x10", False),
        ])
        self.assertEqual(self.hood.diagnostics()["last_dimming_pulse"]["start_write"], "uncertain_TimeoutError")
        self.assertTrue(self.hood.diagnostics()["dimming_test_blocked"])

    def _pulse_entry(self):
        return types.SimpleNamespace(async_create_background_task=(
            lambda hass, coro, name: asyncio.create_task(coro, name=name)
        ))

    async def pulse(self, light=const.LightChannel.COOKTOP, seconds=0.5):
        await self.hood.test_dimming_pulse(self._pulse_entry(), light, seconds)

    async def wait_for_pulse_start(self):
        async with asyncio.timeout(1):
            while not self.client.writes:
                await checkpoint()

    async def test_pulse_exact_bytes_duration_and_no_fake_brightness(self):
        await self.start_session()
        self.client.emit(const.TX_UUID, "08 82 08 00")
        initial = self.hood.state
        # Independently specify the wire values for the three source pairs.
        for channel, start, stop in (
            (const.LightChannel.COOKTOP, b"\x0f", b"\x10"),
            (const.LightChannel.EFFECT, b"\x11", b"\x12"),
            (const.LightChannel.CEILING, b"\x25", b"\x26"),
        ):
            begin = asyncio.get_running_loop().time()
            await self.pulse(channel)
            elapsed = asyncio.get_running_loop().time() - begin
            self.assertGreaterEqual(elapsed, 0.49)
            self.assertEqual(self.client.writes[-2:], [
                (const.RX_UUID, start, False), (const.RX_UUID, stop, False),
            ])
            result = self.hood.diagnostics()["last_dimming_test"]
            self.assertEqual(result["status"], "writes_submitted_unconfirmed")
            self.assertFalse(result["physical_stop_confirmed"])
            self.assertEqual(result["requested_seconds"], 0.5)
            self.assertEqual(self.hood.state, initial)
            self.assertTrue(self.hood.available)
        self.assertEqual(len(self.client.writes), 6)

    async def test_slider_turn_on_and_reverse_exact_wire_sequence(self):
        await self.start_session()
        entities, _ = await self.setup_lights()
        effect, cooktop, ceiling = entities
        self.assertIsNone(cooktop.brightness)  # Already on at initial TX, no estimate.
        self.assertIsNone(ceiling.brightness)
        self.assertIsNone(effect.brightness)
        entry = effect._entry
        with patch.object(self.hood, "_pulse_locked", wraps=self.hood._pulse_locked) as pulses:
            await effect.async_turn_on(brightness=brightness.brightness_from_level(7))
            self.assertEqual([x[1] for x in self.client.writes], [b"\x08", b"\x11", b"\x12"])
            self.assertEqual(pulses.await_args.args[3], 2)
            self.assertEqual(effect.brightness, brightness.brightness_from_level(7))
            self.assertEqual(effect.extra_state_attributes["next_dimming_direction"], "up")
            self.assertTrue(effect.extra_state_attributes["brightness_estimated"])
            await effect.async_turn_on(brightness=brightness.brightness_from_level(2))
            self.assertEqual([x.args[3] for x in pulses.await_args_list], [2, 0.5, 5.5])
            self.assertEqual([x[1] for x in self.client.writes],
                             [b"\x08", b"\x11", b"\x12", b"\x11", b"\x12", b"\x11", b"\x12"])
            self.assertEqual(effect.extra_state_attributes["estimated_level"], 2)
            await self.hood.set_brightness(entry, const.LightChannel.EFFECT, 2)
            self.assertEqual(pulses.await_count, 3)
        self.assertTrue(all(uuid == const.RX_UUID and not response for uuid, _, response in self.client.writes))
        self.assertIsNone(cooktop.brightness)
        self.assertIsNone(ceiling.brightness)
        await effect.async_turn_off()
        self.assertIsNone(effect.brightness)
        await effect.async_turn_on()
        self.assertEqual(effect.brightness, 255)
        self.assertEqual(effect.extra_state_attributes["next_dimming_direction"], "down")
        self.assertEqual([x[1] for x in self.client.writes[-2:]], [b"\x08", b"\x08"])

    async def test_remote_edges_reset_independently_and_relative_updates(self):
        await self.start_session()
        entry = self._pulse_entry()
        cooktop, effect, ceiling = const.LightChannel.COOKTOP, const.LightChannel.EFFECT, const.LightChannel.CEILING
        self.client.emit(const.TX_UUID, "00 80 00 00")
        self.client.emit(const.TX_UUID, "08 82 08 00")
        for channel in const.LightChannel:
            self.assertEqual(self.hood.brightness_estimate(channel).level, 9)
        await self.hood.dim_light(entry, cooktop, 1)
        self.assertEqual(self.hood.brightness_estimate(cooktop).level, 8)
        self.assertEqual(self.hood.brightness_estimate(cooktop).direction, 1)
        self.assertEqual(self.hood.brightness_estimate(effect).level, 9)
        self.assertEqual(self.hood.brightness_estimate(ceiling).level, 9)
        self.client.emit(const.TX_UUID, "08 82 08 00")
        self.assertEqual(self.hood.brightness_estimate(cooktop).level, 8)
        self.client.emit(const.TX_UUID, "00 82 08 00")
        self.assertIsNone(self.hood.brightness_estimate(cooktop))
        self.client.emit(const.TX_UUID, "08 82 08 00")
        self.assertEqual(self.hood.brightness_estimate(cooktop).direction, -1)
        self.assertEqual(self.hood.diagnostics()["brightness_estimates"]["cooktop"]["level"], 9)

    async def test_slider_unknown_requires_explicit_recalibration(self):
        session = await self.start_session()
        channel = const.LightChannel.COOKTOP
        entry = self._pulse_entry()
        with self.assertRaisesRegex(FakeHAError, "recalibrate"):
            await self.hood.set_brightness(entry, channel, 4)
        self.assertEqual(self.client.writes, [])
        await self.hood.set_light(channel, False)
        await self.hood.set_brightness(entry, channel, 9)
        self.assertEqual([x[1] for x in self.client.writes], [b"\x09", b"\x09"])
        self.assertEqual(self.hood.brightness_estimate(channel).level, 9)
        self.hood._invalidate()
        await session
        self.client = FakeClient(events=self.events)
        await self.start_session()
        self.assertIsNone(self.hood.brightness_estimate(channel))
        with self.assertRaisesRegex(FakeHAError, "recalibrate"):
            await self.hood.set_brightness(entry, channel, 9)
        self.assertEqual(self.client.writes, [])

    async def test_slider_off_during_priming_gap_prevents_second_start(self):
        await self.start_session()
        channel = const.LightChannel.COOKTOP
        self.hood._brightness[channel] = brightness.BrightnessEstimate(7, 1)
        with patch.object(connection, "PULSE_GAP_SECONDS", 2):
            task = asyncio.create_task(self.hood.set_brightness(self._pulse_entry(), channel, 2))
            async with asyncio.timeout(1):
                while len(self.client.writes) < 2:
                    await checkpoint()
            self.assertTrue(self.hood._command_lock.locked())
            with self.assertRaisesRegex(FakeHAError, "busy"):
                await self.hood.set_brightness(self._pulse_entry(), const.LightChannel.CEILING, 5)
            await self.hood.set_light(channel, False)
            with self.assertRaisesRegex(FakeHAError, "interrupted"):
                await task
        self.assertEqual([x[1] for x in self.client.writes], [b"\x0f", b"\x10", b"\x09"])
        self.assertIsNone(self.hood.brightness_estimate(channel))

    async def test_slider_interrupted_pulse_estimate_unknown_until_reset(self):
        await self.start_session()
        channel = const.LightChannel.COOKTOP
        self.client.emit(const.TX_UUID, "00 80 08 00")
        self.client.emit(const.TX_UUID, "08 80 08 00")
        task = asyncio.create_task(self.hood.set_brightness(self._pulse_entry(), channel, 2))
        await self.wait_for_pulse_start()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual([x[1] for x in self.client.writes], [b"\x0f", b"\x10"])
        self.assertIsNone(self.hood.brightness_estimate(channel))
        self.assertTrue(self.hood.available)
        with self.assertRaisesRegex(FakeHAError, "recalibrate"):
            await self.hood.set_brightness(self._pulse_entry(), channel, 2)
        self.assertEqual(len(self.client.writes), 2)

    async def test_slider_from_off_never_dims_before_confirmed_on(self):
        session = await self.start_session()
        self.client.confirm_writes = False
        with self.assertRaisesRegex(FakeHAError, "not confirmed"):
            await self.hood.set_brightness(self._pulse_entry(), const.LightChannel.EFFECT, 5)
        await session
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x08", False)])
        self.assertFalse(self.hood.available)
        self.assertIsNone(self.hood.brightness_estimate(const.LightChannel.EFFECT))

    async def test_slider_capability_and_per_light_calibration(self):
        self.hood = connection.BerbelConnection(None, TEST_ADDRESS, "auto", {
            "cooktop_sweep_seconds": 7.5,
            "effect_sweep_seconds": 6,
            "ceiling_sweep_seconds": 25,
        })
        await self.start_session()
        self.assertEqual(self.hood.sweep_seconds(const.LightChannel.COOKTOP), 7.5)
        self.assertEqual(self.hood.sweep_seconds(const.LightChannel.EFFECT), 6)
        self.assertEqual(self.hood.sweep_seconds(const.LightChannel.CEILING), 8)
        entities, _ = await self.setup_lights()
        for entity in entities:
            await entity.async_added_to_hass()
        self.client.emit(const.CF_UUID, "8f 01 00")
        self.assertEqual(entities[0]._attr_supported_color_modes, {ColorMode.ONOFF})
        self.assertEqual(entities[1]._attr_supported_color_modes, {ColorMode.ONOFF})
        self.assertIsNone(entities[1].brightness)
        with self.assertRaisesRegex(FakeHAError, "unsupported"):
            await self.hood.set_brightness(self._pulse_entry(), const.LightChannel.COOKTOP, 5)
        self.assertEqual(self.client.writes, [])

    async def test_pulse_requires_ready_on_capable_and_valid_duration(self):
        with self.assertRaisesRegex(FakeHAError, "not initialized"):
            await self.pulse()
        await self.start_session()
        for bad in (0, 0.2, 1.5, 3, True, float("nan"), "1"):
            with self.assertRaisesRegex(FakeHAError, "duration"):
                await self.pulse(seconds=bad)
        with self.assertRaisesRegex(FakeHAError, "Invalid"):
            await self.pulse("not_a_light")
        with self.assertRaisesRegex(FakeHAError, "Turn on"):
            await self.pulse(const.LightChannel.EFFECT)  # Initial effect off.
        self.client.emit(const.CF_UUID, "8f 01 00")  # no dim flags
        with self.assertRaisesRegex(FakeHAError, "Turn on"):
            await self.pulse()
        self.assertEqual(self.client.writes, [])

    async def test_pulse_serializes_control_and_rejects_other_tests(self):
        await self.start_session()
        async with self.hood._command_lock:
            with self.assertRaisesRegex(FakeHAError, "busy"):
                await self.pulse()
        running = asyncio.create_task(self.pulse())
        await self.wait_for_pulse_start()
        with self.assertRaisesRegex(FakeHAError, "busy"):
            await self.pulse()
        with self.assertRaisesRegex(FakeHAError, "test already running"):
            self.start_capture()
        fan_task = asyncio.create_task(self.hood.set_fan_level(1))
        await checkpoint()
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x0f", False)])
        await running
        await fan_task
        self.assertEqual(self.client.writes, [
            (const.RX_UUID, b"\x0f", False), (const.RX_UUID, b"\x10", False),
            (const.RX_UUID, b"\x01", False),
        ])

    async def test_pulse_refuses_when_probe_running(self):
        await self.start_session()
        capture = self.start_capture()
        with self.assertRaisesRegex(FakeHAError, "busy"):
            await self.pulse()
        self.hood._invalidate()
        await capture
        self.assertEqual(self.client.writes, [])

    async def test_pulse_caller_cancellation_sends_stop_once(self):
        await self.start_session()
        task = asyncio.create_task(self.pulse(seconds=2))
        await self.wait_for_pulse_start()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(task, 1)
        self.assertEqual(self.client.writes, [
            (const.RX_UUID, b"\x0f", False), (const.RX_UUID, b"\x10", False),
        ])
        result = self.hood.diagnostics()["last_dimming_test"]
        self.assertEqual(result["status"], "interrupted_stop_submitted")
        self.assertTrue(self.hood.available)

    async def test_pulse_cancel_during_stop_does_not_cancel_paired_write(self):
        await self.start_session()
        stop_entered = asyncio.Event()
        stop_released = asyncio.Event()
        original = self.client.write_gatt_char

        async def write(uuid, data, response):
            await original(uuid, data, response)
            if data == b"\x10":
                stop_entered.set()
                await stop_released.wait()

        self.client.write_gatt_char = write
        task = asyncio.create_task(self.pulse())
        await asyncio.wait_for(stop_entered.wait(), 1)
        task.cancel()
        await checkpoint()
        self.assertFalse(task.done())
        stop_released.set()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(task, 1)
        self.assertEqual(self.hood.diagnostics()["last_dimming_test"]["stop_write"], "submitted")
        self.assertEqual(len(self.client.writes), 2)

    async def test_pulse_managed_task_cancellation_during_start_attempts_stop(self):
        session = await self.start_session()
        original = self.client.write_gatt_char

        async def write(uuid, data, response):
            await original(uuid, data, response)
            if data == b"\x0f":
                await asyncio.Event().wait()

        self.client.write_gatt_char = write
        task = asyncio.create_task(self.pulse(seconds=2))
        await self.wait_for_pulse_start()
        self.hood._pulse_task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(task, 1)
        await session
        self.assertEqual(self.client.writes, [
            (const.RX_UUID, b"\x0f", False), (const.RX_UUID, b"\x10", False),
        ])
        result = self.hood.diagnostics()["last_dimming_test"]
        self.assertEqual(result["start_write"], "uncertain_cancelled")
        self.assertEqual(result["stop_write"], "submitted")
        self.assertTrue(self.hood.diagnostics()["dimming_test_blocked"])

    async def test_pulse_start_exception_attempts_one_stop_and_blocks(self):
        session = await self.start_session()
        original = self.client.write_gatt_char

        async def write(uuid, data, response):
            await original(uuid, data, response)
            if data == b"\x0f":
                raise RuntimeError("start uncertain")

        self.client.write_gatt_char = write
        with self.assertRaisesRegex(FakeHAError, "uncertain"):
            await self.pulse()
        await session
        self.assertEqual(self.client.writes, [
            (const.RX_UUID, b"\x0f", False), (const.RX_UUID, b"\x10", False),
        ])
        self.assertTrue(self.hood.diagnostics()["dimming_test_blocked"])
        self.assertFalse(self.hood.available)
        self.client = FakeClient(events=self.events)
        await self.start_session()
        with self.assertRaisesRegex(FakeHAError, "reload"):
            await self.pulse()
        self.assertEqual(self.client.writes, [])

    async def test_pulse_slow_start_uses_deadline_and_attempts_stop(self):
        session = await self.start_session()
        original = self.client.write_gatt_char

        async def write(uuid, data, response):
            await original(uuid, data, response)
            if data == b"\x0f":
                await asyncio.Event().wait()

        self.client.write_gatt_char = write
        with self.assertRaisesRegex(FakeHAError, "uncertain"):
            await asyncio.wait_for(self.pulse(), 1)
        await session
        result = self.hood.diagnostics()["last_dimming_test"]
        self.assertEqual(result["start_write"], "uncertain_TimeoutError")
        self.assertEqual(result["stop_write"], "submitted")
        self.assertEqual(len(self.client.writes), 2)

    async def test_pulse_stop_timeout_no_retry_and_rejects_queued_command(self):
        session = await self.start_session()
        original = self.client.write_gatt_char

        async def write(uuid, data, response):
            await original(uuid, data, response)
            if data == b"\x10":
                await asyncio.Event().wait()

        self.client.write_gatt_char = write
        with patch.object(connection, "DIM_STOP_TIMEOUT", 0.03):
            task = asyncio.create_task(self.pulse())
            await self.wait_for_pulse_start()
            queued = asyncio.create_task(self.hood.set_fan_level(1))
            with self.assertRaisesRegex(FakeHAError, "uncertain"):
                await task
            with self.assertRaises(FakeHAError):
                await queued
        await session
        self.assertEqual(self.hood.diagnostics()["last_dimming_test"]["stop_write"], "uncertain_TimeoutError")
        self.assertEqual(len(self.client.writes), 2)

    async def test_pulse_physical_off_aborts_and_stops(self):
        await self.start_session()
        task = asyncio.create_task(self.pulse(seconds=2))
        await self.wait_for_pulse_start()
        self.client.emit(const.TX_UUID, "00 80 08 00")
        with self.assertRaisesRegex(FakeHAError, "interrupted"):
            await asyncio.wait_for(task, 1)
        self.assertEqual(self.client.writes, [
            (const.RX_UUID, b"\x0f", False), (const.RX_UUID, b"\x10", False),
        ])
        self.assertFalse(self.hood.state.cooktop)
        self.assertTrue(self.hood.available)

    async def test_pulse_lost_link_never_stops_new_session(self):
        session = await self.start_session()
        task = asyncio.create_task(self.pulse(seconds=2))
        await self.wait_for_pulse_start()
        self.client.is_connected = False
        self.hood._disconnected(self.client)
        with self.assertRaisesRegex(FakeHAError, "uncertain"):
            await asyncio.wait_for(task, 1)
        await session
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x0f", False)])
        self.assertEqual(self.hood.diagnostics()["last_dimming_test"]["stop_write"], "not_connected")
        self.client = FakeClient(events=self.events)
        await self.start_session()
        self.assertEqual(self.client.writes, [])

    async def test_pulse_unload_attempts_stop_before_disconnect(self):
        session = await self.start_session()
        self.hood._task = session
        original = self.client.write_gatt_char

        async def write(uuid, data, response):
            self.events.append("write:" + data.hex())
            await original(uuid, data, response)

        self.client.write_gatt_char = write
        task = asyncio.create_task(self.pulse(seconds=2))
        await self.wait_for_pulse_start()
        await asyncio.wait_for(self.hood.stop(), 1)
        with self.assertRaisesRegex(FakeHAError, "interrupted"):
            await task
        self.assertEqual(self.events[-4:], ["write:0f", "write:10", "disconnect", "unregister"])

    def start_capture(self):
        entry = types.SimpleNamespace(async_create_background_task=(
            lambda hass, coro, name: asyncio.create_task(coro, name=name)
        ))
        self.hood.start_dimming_capture(entry)
        return self.hood._dimming_task

    async def wait_for_probe_read(self, uuid=UNKNOWN_UUIDS[1]):
        async with asyncio.timeout(1):
            while "read:" + uuid not in self.events:
                await checkpoint()

    async def test_probe_opt_in_capture_and_cleanup(self):
        self.assertEqual(probe.PROBE_UUIDS, UNKNOWN_UUIDS)
        await self.start_session()
        self.assertIsNone(self.hood.diagnostics()["dimming_capture"])
        self.assertEqual(set(self.client.notifications), {const.TX_UUID, const.CF_UUID})
        with patch.object(probe, "CAPTURE_SECONDS", 0.12), patch.object(probe, "POLL_SECONDS", 0.015):
            capture = self.start_capture()
            await self.wait_for_probe_read()
            self.client.probe_values[UNKNOWN_UUIDS[0]] = b"\x01\x02"
            self.client.emit(UNKNOWN_UUIDS[1], "ab cd ef")
            self.client.emit(const.TX_UUID, "08 82 00 00")
            self.client.emit(const.CF_UUID, "bf 01 00")
            with self.assertRaisesRegex(FakeHAError, "already running"):
                self.start_capture()
            await asyncio.wait_for(capture, timeout=1)
        result = self.hood.diagnostics()["dimming_capture"]
        self.assertEqual(result["status"], "complete")
        self.assertIsNotNone(result["finished_at"])
        observations = {(item["uuid"], item["kind"], item["hex"]) for item in result["events"]}
        self.assertIn((const.TX_UUID, "initial", "0b 80 08 00"), observations)
        self.assertIn((const.TX_UUID, "notify", "08 82 00 00"), observations)
        self.assertIn((const.CF_UUID, "notify", "bf 01 00"), observations)
        self.assertIn((UNKNOWN_UUIDS[0], "read", "01 02"), observations)
        self.assertIn((UNKNOWN_UUIDS[1], "notify", "ab cd ef"), observations)
        self.assertEqual(self.events[-2:], [
            "unsubscribe:" + UNKNOWN_UUIDS[1], "unsubscribe:" + UNKNOWN_UUIDS[0],
        ])
        self.assertEqual(set(self.client.notifications), {const.TX_UUID, const.CF_UUID})
        self.assertEqual(self.client.writes, [])
        self.assertTrue(self.hood.available)
        self.assertTrue(self.hood.state.effect)

    async def test_probe_unavailable_does_not_touch_ble(self):
        with self.assertRaisesRegex(FakeHAError, "not initialized"):
            self.start_capture()
        self.assertEqual(self.events, [])
        self.assertIsNone(self.hood.diagnostics()["dimming_capture"])

    async def test_probe_missing_and_unsupported_characteristics(self):
        await self.start_session()
        del self.client.probe_properties[UNKNOWN_UUIDS[0]]
        self.client.probe_properties[UNKNOWN_UUIDS[1]] = ["write"]
        await asyncio.wait_for(self.start_capture(), timeout=1)
        result = self.hood.diagnostics()["dimming_capture"]
        self.assertEqual(result["status"], "unsupported")
        self.assertIn(UNKNOWN_UUIDS[0] + ":discover", result["errors"])
        self.assertIn(UNKNOWN_UUIDS[1] + ":read", result["errors"])
        self.assertIn(UNKNOWN_UUIDS[1] + ":subscribe", result["errors"])
        self.assertEqual(set(self.client.notifications), {const.TX_UUID, const.CF_UUID})
        self.assertTrue(self.hood.available)
        self.assertEqual(self.client.writes, [])

    async def test_probe_failures_are_isolated_and_errors_redacted(self):
        await self.start_session()
        original_subscribe = self.client.start_notify
        original_read = self.client.read_gatt_char

        async def subscribe(uuid, callback):
            await original_subscribe(uuid, callback)
            if uuid == UNKNOWN_UUIDS[0]:
                raise RuntimeError(TEST_ADDRESS)

        async def read(uuid):
            if uuid == UNKNOWN_UUIDS[0]:
                raise RuntimeError(TEST_ADDRESS)
            return await original_read(uuid)

        self.client.start_notify = subscribe
        self.client.read_gatt_char = read
        with patch.object(probe, "CAPTURE_SECONDS", 0.04):
            await asyncio.wait_for(self.start_capture(), timeout=1)
        result = self.hood.diagnostics()["dimming_capture"]
        self.assertEqual(result["errors"][UNKNOWN_UUIDS[0] + ":subscribe"]["reason"], "RuntimeError")
        self.assertIn(UNKNOWN_UUIDS[0] + ":read", result["errors"])
        self.assertNotIn(TEST_ADDRESS, json.dumps(result))
        self.assertEqual(set(self.client.notifications), {const.TX_UUID, const.CF_UUID})
        self.assertEqual(self.client.writes, [])
        self.assertTrue(self.hood.available)
        await self.hood.set_fan_level(1)
        self.assertEqual(self.hood.state.fan_level, 1)

    async def test_probe_serializes_gatt_operations_not_entire_capture(self):
        await self.start_session()
        async with self.hood._command_lock:
            capture = self.start_capture()
            await checkpoint()
            self.assertNotIn("subscribe:" + UNKNOWN_UUIDS[0], self.events)
        await self.wait_for_probe_read()
        await self.hood.set_effect(True)
        self.assertTrue(self.hood.state.effect)
        self.assertFalse(capture.done())
        self.hood._invalidate()
        await asyncio.wait_for(capture, timeout=1)
        self.assertEqual(self.client.writes, [(const.RX_UUID, b"\x08", False)])

    async def test_probe_disconnect_does_not_read_or_subscribe_on_new_session(self):
        session = await self.start_session()
        capture = self.start_capture()
        await self.wait_for_probe_read()
        callback = self.client.notifications[UNKNOWN_UUIDS[0]]
        self.client.is_connected = False
        self.hood._disconnected(self.client)
        await asyncio.wait_for(session, timeout=1)
        self.assertTrue(capture.done())
        result = self.hood.diagnostics()["dimming_capture"]
        self.assertEqual(result["status"], "session_ended")
        callback(None, b"\x99")
        self.assertEqual(self.hood.diagnostics()["dimming_capture"], result)
        self.assertEqual(self.client.writes, [])
        self.client = FakeClient(events=self.events)
        await self.start_session()
        self.assertEqual(set(self.client.notifications), {const.TX_UUID, const.CF_UUID})
        self.assertEqual(self.hood.diagnostics()["dimming_capture"], result)

    async def test_probe_unload_unsubscribes_before_disconnect(self):
        session = await self.start_session()
        self.hood._task = session
        capture = self.start_capture()
        await self.wait_for_probe_read()
        await asyncio.wait_for(self.hood.stop(), timeout=1)
        self.assertTrue(capture.done())
        self.assertEqual(self.events[-4:], [
            "unsubscribe:" + UNKNOWN_UUIDS[1], "unsubscribe:" + UNKNOWN_UUIDS[0],
            "disconnect", "unregister",
        ])
        self.assertEqual(self.hood.diagnostics()["dimming_capture"]["status"], "session_ended")
        self.assertEqual(self.client.writes, [])

    async def test_probe_cancel_and_timeout_clean_up(self):
        await self.start_session()
        capture = self.start_capture()
        await self.wait_for_probe_read()
        capture.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await capture
        self.assertEqual(self.hood.diagnostics()["dimming_capture"]["status"], "cancelled")
        self.assertEqual(set(self.client.notifications), {const.TX_UUID, const.CF_UUID})
        self.assertTrue(self.hood.available)

        async def stalled_read(uuid):
            await asyncio.Event().wait()

        self.client.read_gatt_char = stalled_read
        with patch.object(probe, "CAPTURE_SECONDS", 0.06), patch.object(probe, "OPERATION_TIMEOUT", 0.01):
            await asyncio.wait_for(self.start_capture(), timeout=1)
        result = self.hood.diagnostics()["dimming_capture"]
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["errors"][UNKNOWN_UUIDS[0] + ":read"]["reason"], "TimeoutError")
        self.assertTrue(self.hood.available)
        self.assertEqual(set(self.client.notifications), {const.TX_UUID, const.CF_UUID})
        self.assertEqual(self.client.writes, [])

    async def test_probe_cancel_before_first_task_step(self):
        await self.start_session()
        capture = self.start_capture()
        capture.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await capture
        await checkpoint()
        result = self.hood.diagnostics()["dimming_capture"]
        self.assertEqual(result["status"], "cancelled")
        self.assertIsNone(self.hood._dimming_probe)
        self.assertEqual(set(self.client.notifications), {const.TX_UUID, const.CF_UUID})
        self.assertEqual(self.client.writes, [])

    async def test_probe_failed_unsubscribe_blocks_repeat_until_reconnect(self):
        await self.start_session()
        original = self.client.stop_notify

        async def stop_notify(uuid):
            if uuid == UNKNOWN_UUIDS[0]:
                raise RuntimeError("cleanup failed")
            await original(uuid)

        self.client.stop_notify = stop_notify
        with patch.object(probe, "CAPTURE_SECONDS", 0.04):
            await asyncio.wait_for(self.start_capture(), timeout=1)
        result = self.hood.diagnostics()["dimming_capture"]
        self.assertEqual(result["status"], "cleanup_failed")
        self.assertIn(UNKNOWN_UUIDS[0] + ":unsubscribe", result["errors"])
        self.client.emit(UNKNOWN_UUIDS[0], "99")
        self.assertEqual(self.hood.diagnostics()["dimming_capture"], result)
        with self.assertRaisesRegex(FakeHAError, "Reload"):
            self.start_capture()
        self.assertTrue(self.hood.available)
        self.assertEqual(self.client.writes, [])

    async def test_probe_bounded_payload_and_event_buffer(self):
        await self.start_session()
        with patch.object(probe, "CAPTURE_SECONDS", 0.06), patch.object(probe, "MAX_EVENTS", 9):
            capture = self.start_capture()
            await self.wait_for_probe_read()
            self.client.emit(UNKNOWN_UUIDS[0], "ab" * 513)
            for _ in range(20):
                self.client.emit(UNKNOWN_UUIDS[0], "55")
            await asyncio.wait_for(capture, timeout=1)
        result = self.hood.diagnostics()["dimming_capture"]
        self.assertEqual(len(result["events"]), 9)
        self.assertGreater(result["dropped_events"], 0)
        long = next(item for item in result["events"] if item["length"] == 513)
        self.assertEqual(len(bytes.fromhex(long["hex"])), 512)
        self.assertEqual(self.client.writes, [])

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

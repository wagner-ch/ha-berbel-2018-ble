"""Persistent connection and notification-confirmed hood control."""
import asyncio
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime, timezone
import logging

from bleak import BleakClient
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import (
    ADAPTER_AUTO, CF_UUID, COMMAND_TIMEOUT, CONFIRM_TIMEOUT, CONNECT_TIMEOUT,
    FAN_COMMANDS, FAN_SPEED_COUNT, INITIAL_TIMEOUT, LIGHT_CAPABILITIES, LIGHT_TOGGLES,
    LightChannel, RX_UUID, SERVICE_UUID, TX_UUID,
)
from .gatt import LocalGatt
from .protocol import HoodState, decode_cf, decode_tx, local_adapter_path

_LOGGER = logging.getLogger(__name__)


class BerbelConnection:
    """Manage exactly one session, using HA's shared Bluetooth discovery."""

    def __init__(self, hass: HomeAssistant, address: str, adapter: str):
        self.hass = hass
        self.address = address
        self.adapter = adapter
        self.adapter_path: str | None = None
        self.client: BleakClient | None = None
        self.gatt: LocalGatt | None = None
        self.state: HoodState | None = None
        self._last_fan_level = 1  # Only changed by observed ordinary levels.
        self.config: dict | None = None
        self.tx_raw: str | None = None
        self.cf_raw: str | None = None
        self.last_tx: str | None = None
        self.last_cf: str | None = None
        self.tx_count = 0
        self.cf_count = 0
        self.phase = "waiting"
        self.last_error: str | None = None
        self._ready = False
        self._closed = False
        self._task: asyncio.Task | None = None
        self._listeners: set[Callable[[], None]] = set()
        self._changed = asyncio.Event()
        self._session_end = asyncio.Event()
        self._command_lock = asyncio.Lock()

    @property
    def available(self) -> bool:
        return bool(
            self._ready and self.client is not None and self.client.is_connected
            and self.state is not None and self.config is not None
            and not self._session_end.is_set() and not self._closed
        )

    def subscribe(self, callback: Callable[[], None]) -> Callable[[], None]:
        self._listeners.add(callback)
        return lambda: self._listeners.discard(callback)

    def _publish(self) -> None:
        self._changed.set()
        for listener in tuple(self._listeners):
            try:
                listener()
            except Exception:
                _LOGGER.exception("Berbel entity update failed")

    def _set_phase(self, phase: str) -> None:
        self.phase = phase
        _LOGGER.debug("Berbel %s: %s", self.address, phase)
        self._publish()

    def _invalidate(self) -> None:
        self._ready = False
        self._session_end.set()
        self._publish()

    def _find_device(self):
        candidates = []
        for candidate in bluetooth.async_scanner_devices_by_address(
            self.hass, self.address, connectable=True
        ):
            device = candidate.ble_device
            path = local_adapter_path(device.details, self.address)
            if path is None:
                continue
            if self.adapter != ADAPTER_AUTO and path.rsplit("/", 1)[-1] != self.adapter:
                continue
            candidates.append((candidate.advertisement.rssi, device, path))
        if not candidates:
            return None
        _, device, path = max(candidates, key=lambda item: item[0])
        return device, path

    def start(self, entry) -> None:
        self._task = entry.async_create_background_task(
            self.hass, self._run(), name=f"berbel connection {self.address}"
        )

    async def stop(self) -> None:
        self._closed = True
        self._invalidate()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            finally:
                self._task = None

    def _notification(self, client: BleakClient, kind: str, data: bytearray) -> None:
        if client is not self.client or self._session_end.is_set():
            return
        raw = bytes(data)
        try:
            if kind == "TX":
                self.state = decode_tx(raw)
                if self.state.fan_level in range(1, FAN_SPEED_COUNT + 1):
                    self._last_fan_level = self.state.fan_level
                self.tx_raw = raw.hex(" ")
                self.last_tx = datetime.now(timezone.utc).isoformat()
                self.tx_count += 1
            else:
                self.config = decode_cf(raw)
                self.cf_raw = raw.hex(" ")
                self.last_cf = datetime.now(timezone.utc).isoformat()
                self.cf_count += 1
        except ValueError:
            _LOGGER.warning("Ignoring invalid Berbel %s packet: %s", kind, raw.hex(" "))
            return
        _LOGGER.debug("Berbel %s: %s", kind, raw.hex(" "))
        self._publish()

    def _disconnected(self, client: BleakClient) -> None:
        if client is self.client:
            self._invalidate()

    async def _wait_until(
        self, predicate: Callable[[], bool], timeout: float,
        session_end: asyncio.Event | None = None,
    ) -> None:
        session_end = self._session_end if session_end is None else session_end
        async with asyncio.timeout(timeout):
            while True:
                if session_end is not self._session_end or session_end.is_set() or self._closed:
                    raise HomeAssistantError("Berbel BLE session ended")
                if predicate():
                    return
                self._changed.clear()
                await self._changed.wait()

    async def _session(self, device, adapter_path: str) -> None:
        self._session_end = asyncio.Event()
        self._ready = False
        self.state = None
        self.config = None
        self.tx_raw = self.cf_raw = None
        self.last_tx = self.last_cf = None
        self.adapter_path = adapter_path
        self.gatt = LocalGatt(adapter_path)
        try:
            self._set_phase("registering_local_gatt")
            await self.gatt.register()
            await asyncio.sleep(2)  # Matches the successful notebook test.

            self._set_phase("connecting")
            client = BleakClient(
                device, disconnected_callback=self._disconnected,
                timeout=CONNECT_TIMEOUT,
            )
            self.client = client
            async with asyncio.timeout(CONNECT_TIMEOUT + 5):
                await client.connect()
            if not client.is_connected or self._session_end.is_set():
                raise HomeAssistantError("Berbel connection ended during setup")
            service = client.services.get_service(SERVICE_UUID)
            if service is None or any(
                service.get_characteristic(uuid) is None
                for uuid in (RX_UUID, TX_UUID, CF_UUID)
            ):
                raise HomeAssistantError("2018 Berbel GATT service is incomplete")

            self._set_phase("subscribing")
            async with asyncio.timeout(INITIAL_TIMEOUT):
                await client.start_notify(TX_UUID, lambda _, data: self._notification(client, "TX", data))
                await client.start_notify(CF_UUID, lambda _, data: self._notification(client, "CF", data))

            self._set_phase("waiting_for_notifications")
            try:
                await self._wait_until(
                    lambda: self.state is not None and self.config is not None,
                    INITIAL_TIMEOUT,
                )
            except TimeoutError as exc:
                raise HomeAssistantError(
                    "Missing initial TX or CF notification "
                    f"(TX={self.tx_raw}, CF={self.cf_raw})"
                ) from exc
            self._ready = True
            self.last_error = None
            self._set_phase("ready")
            _LOGGER.info("Berbel initialized: TX=%s CF=%s", self.tx_raw, self.cf_raw)
            await self._session_end.wait()
        finally:
            self._invalidate()
            client, self.client = self.client, None
            try:
                if client is not None:
                    try:
                        async with asyncio.timeout(12):
                            await client.disconnect()
                    except Exception:
                        _LOGGER.debug("Berbel BLE disconnect failed", exc_info=True)
            finally:
                if self.gatt is not None:
                    await self.gatt.close()
                    self.gatt = None

    async def _run(self) -> None:
        delay = 5
        try:
            while not self._closed:
                try:
                    found = self._find_device()
                    if found is None:
                        self._set_phase("waiting_for_local_advertisement")
                        await asyncio.sleep(5)
                        continue
                    await self._session(*found)
                    delay = 5
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    self.last_error = f"{self.phase}: {type(exc).__name__}: {exc}"
                    _LOGGER.warning("Berbel %s; retrying in %s seconds", self.last_error, delay)
                    _LOGGER.debug("Berbel connection exception", exc_info=True)
                self._set_phase("reconnecting")
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60)
        finally:
            self._set_phase("stopped")

    async def _command(
        self, label: str,
        prepare: Callable[[HoodState], tuple[bytes, Callable[[HoodState], bool]] | None],
    ) -> None:
        """Serialize, select using fresh TX, write at most once and confirm."""
        # Capture before waiting for the lock; never carry queued commands
        # into a new session after a disconnect.
        client = self.client
        session_end = self._session_end
        if client is None or not self.available:
            raise HomeAssistantError("Berbel is not initialized or connected")
        async with self._command_lock:
            if (
                self.client is not client or self._session_end is not session_end
                or not self.available or self.state is None
            ):
                raise HomeAssistantError("Berbel BLE session ended before command")
            request = prepare(self.state)
            if request is None:
                return
            payload, matches = request
            before = self.tx_count
            try:
                _LOGGER.debug("Writing Berbel %s %s", label, payload.hex())
                async with asyncio.timeout(COMMAND_TIMEOUT):
                    await client.write_gatt_char(RX_UUID, payload, response=False)
                await self._wait_until(
                    lambda: self.client is client and self.tx_count > before
                    and self.state is not None and matches(self.state),
                    CONFIRM_TIMEOUT, session_end,
                )
                if self.client is not client or not self.available:
                    raise HomeAssistantError("Berbel disconnected before confirmation")
            except asyncio.CancelledError:
                if self.client is client and self._session_end is session_end:
                    self._invalidate()
                raise
            except Exception as exc:
                if self.client is client and self._session_end is session_end:
                    self.last_error = (
                        f"{label} command unconfirmed: {type(exc).__name__}: {exc}"
                    )
                    _LOGGER.warning("Berbel %s; not retrying command", self.last_error)
                    self._invalidate()
                raise HomeAssistantError(
                    f"Berbel {label} command not confirmed; reconnecting "
                    "without repeating the command"
                ) from exc

    def supports_light(self, channel: LightChannel) -> bool:
        """Use initial/current CF; do not infer presence from a dimmer bit."""
        if self.config is None:
            return False
        capability = LIGHT_CAPABILITIES[channel]
        return capability is None or self.config.get(capability) is True

    async def set_light(self, channel: LightChannel, target: bool) -> None:
        """At most one toggle, confirmed by the corresponding current TX bit."""
        if not isinstance(channel, LightChannel) or type(target) is not bool:
            raise HomeAssistantError("Invalid Berbel light request")

        def prepare(state: HoodState):
            # Capability and target state must be checked under the common lock,
            # after earlier commands and any intervening CF/TX notifications.
            if not self.supports_light(channel):
                raise HomeAssistantError(f"Berbel {channel.value} light is unsupported")
            if getattr(state, channel.value) == target:
                return None
            return LIGHT_TOGGLES[channel], lambda updated: (
                self.supports_light(channel) and getattr(updated, channel.value) == target
            )

        await self._command(f"{channel.value} toggle", prepare)

    async def set_effect(self, target: bool) -> None:
        """Retain the original effect-control entry point."""
        await self.set_light(LightChannel.EFFECT, target)

    @staticmethod
    def _fan_request(state: HoodState, level: int):
        if state.fan_level is None:
            raise HomeAssistantError("Berbel fan level is unknown")
        if state.fan_level == level:
            return None
        return FAN_COMMANDS[level], lambda updated: updated.fan_level == level

    async def set_fan_level(self, level: int) -> None:
        """Request only ordinary levels (0–4); level 5 is not yet verified."""
        if type(level) is not int or not 0 <= level <= FAN_SPEED_COUNT:
            raise HomeAssistantError("Berbel fan level must be an integer from 0 to 4")
        await self._command("fan level", lambda state: self._fan_request(state, level))

    async def turn_fan_on(self) -> None:
        """Restore last observed ordinary speed, without changing an active fan."""
        def prepare(state: HoodState):
            if state.fan_level is None:
                raise HomeAssistantError("Berbel fan level is unknown")
            if state.fan_level > 0:
                return None
            return self._fan_request(state, self._last_fan_level)

        await self._command("fan level", prepare)

    def diagnostics(self) -> dict:
        return {
            "adapter_selection": self.adapter,
            "adapter_path": self.adapter_path,
            "phase": self.phase,
            "available": self.available,
            "local_gatt_registered": bool(self.gatt and self.gatt.registered),
            "last_error": self.last_error,
            "tx_raw": self.tx_raw,
            "cf_raw": self.cf_raw,
            "last_tx": self.last_tx,
            "last_cf": self.last_cf,
            "tx_count": self.tx_count,
            "cf_count": self.cf_count,
            "state": asdict(self.state) if self.state is not None else None,
            "capabilities": self.config,
        }

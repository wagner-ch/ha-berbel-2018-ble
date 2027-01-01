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

from .brightness import (
    BrightnessEstimate, DEFAULT_SWEEP_SECONDS, MAX_PULSE_SECONDS, MIN_SWEEP_SECONDS,
    PULSE_GAP_SECONDS, sweep_option,
)
from .const import (
    ADAPTER_AUTO, CF_UUID, COMMAND_TIMEOUT, CONFIRM_TIMEOUT, CONNECT_TIMEOUT,
    DIM_CAPABILITIES, DIM_DEFAULT_SECONDS, DIM_PULSES, DIM_SECONDS,
    DIM_START_TIMEOUT, DIM_STOP_TIMEOUT, DIM_TEST_SECONDS,
    FAN_COMMANDS, FAN_SPEED_COUNT, INITIAL_TIMEOUT, LIGHT_CAPABILITIES, LIGHT_TOGGLES,
    LIFT_TOGGLES, LiftCommand, LiftSelection, LightChannel, POST_RUN_START, RX_UUID, SERVICE_UUID, TX_UUID,
)
from .dimming_probe import DimmingProbe
from .gatt import LocalGatt
from .protocol import HoodState, decode_cf, decode_tx, local_adapter_path

_LOGGER = logging.getLogger(__name__)


class BerbelConnection:
    """Manage exactly one session, using HA's shared Bluetooth discovery."""

    def __init__(self, hass: HomeAssistant, address: str, adapter: str, options: dict | None = None):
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
        self._dimming_probe: DimmingProbe | None = None
        self._dimming_task: asyncio.Task | None = None
        self._dimming_result: dict | None = None
        self._dimming_cleanup_failed_session: asyncio.Event | None = None
        self._pulse_task: asyncio.Task | None = None
        self._pulse_abort: asyncio.Event | None = None
        self._pulse_channel: LightChannel | None = None
        self._pulse_blocked = False
        self._last_pulse: dict | None = None
        self._lift_test_blocked = False
        self._brightness: dict[LightChannel, BrightnessEstimate | None] = {
            channel: None for channel in LightChannel
        }
        self._sweep_seconds: dict[LightChannel, float] = {}
        for channel in LightChannel:
            seconds = (options or {}).get(sweep_option(channel.value), DEFAULT_SWEEP_SECONDS)
            self._sweep_seconds[channel] = (
                float(seconds) if type(seconds) in (int, float)
                and MIN_SWEEP_SECONDS <= seconds <= MAX_PULSE_SECONDS
                else DEFAULT_SWEEP_SECONDS
            )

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
        self._brightness = dict.fromkeys(LightChannel)
        self._session_end.set()
        if self._pulse_abort is not None:
            self._pulse_abort.set()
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
        previous_state = self.state
        try:
            if kind == "TX":
                self.state = decode_tx(raw)
                for channel in LightChannel:
                    if not getattr(self.state, channel.value):
                        self._brightness[channel] = None
                    elif previous_state is not None and not getattr(previous_state, channel.value):
                        # Only an observed off -> on edge establishes the reset.
                        self._brightness[channel] = BrightnessEstimate()
                if self.state.fan_level in range(1, FAN_SPEED_COUNT + 1):
                    self._last_fan_level = self.state.fan_level
                self.tx_raw = raw.hex(" ")
                self.last_tx = datetime.now(timezone.utc).isoformat()
                self.tx_count += 1
            else:
                self.config = decode_cf(raw)
                for channel in LightChannel:
                    if not self.supports_dimming(channel):
                        self._brightness[channel] = None
                self.cf_raw = raw.hex(" ")
                self.last_cf = datetime.now(timezone.utc).isoformat()
                self.cf_count += 1
        except ValueError:
            _LOGGER.warning("Ignoring invalid Berbel %s packet: %s", kind, raw.hex(" "))
            return
        _LOGGER.debug("Berbel %s: %s", kind, raw.hex(" "))
        if (
            self._pulse_abort is not None and self._pulse_channel is not None
            and (
                (self.config is not None and not self.supports_dimming(self._pulse_channel))
                or (previous_state is not None and self.state is not None
                    and getattr(previous_state, self._pulse_channel.value)
                    and not getattr(self.state, self._pulse_channel.value))
            )
        ):
            self._pulse_abort.set()
        if self._dimming_probe is not None:
            self._dimming_probe.record_state(
                TX_UUID if kind == "TX" else CF_UUID, "notify", raw
            )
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
        self._brightness = dict.fromkeys(LightChannel)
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
            try:
                await self._wait_for_pulse()
                # The event stops polling; allow the probe to unsubscribe
                # before dropping the original link and local GATT service.
                if self._dimming_task is not None:
                    try:
                        await asyncio.gather(self._dimming_task, return_exceptions=True)
                    finally:
                        self._dimming_task = None
            finally:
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
            await self._command_locked(client, session_end, label, prepare)

    async def _command_locked(
        self, client: BleakClient, session_end: asyncio.Event, label: str,
        prepare: Callable[[HoodState], tuple[bytes, Callable[[HoodState], bool]] | None],
    ) -> None:
        """Shared confirmation path, with the caller holding the command lock."""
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
        # A same-light OFF request interrupts a long relative pulse, so the
        # paired stop is attempted before the normal notification-confirmed off.
        if not target and self._pulse_channel is channel and self._pulse_abort is not None:
            self._pulse_abort.set()

        await self._command(
            f"{channel.value} toggle", lambda state: self._light_request(state, channel, target)
        )

    def _light_request(self, state: HoodState, channel: LightChannel, target: bool):
        if not self.supports_light(channel):
            raise HomeAssistantError(f"Berbel {channel.value} light is unsupported")
        if getattr(state, channel.value) == target:
            return None
        return LIGHT_TOGGLES[channel], lambda updated: (
            self.supports_light(channel) and getattr(updated, channel.value) == target
        )

    async def set_effect(self, target: bool) -> None:
        """Retain the original effect-control entry point."""
        await self.set_light(LightChannel.EFFECT, target)

    def supports_lift(self) -> bool:
        return bool(self.config is not None and self.config.get("lift") is True)

    def lift_button_available(self, command: LiftCommand) -> bool:
        """A usable selection, not a physical motor or endpoint determination."""
        if (
            not self.available or not self.supports_lift()
            or self._lift_test_blocked or self.state is None
            or self.state.lift_selection == LiftSelection.RESERVED
        ):
            return False
        return command is not LiftCommand.STOP or self.state.lift_selection != LiftSelection.NONE

    async def test_lift_command(self, command: LiftCommand) -> None:
        """Keep the original supervised test action on the same command path."""
        await self.set_lift_selection(command)

    async def set_lift_selection(self, command: LiftCommand) -> None:
        """TX confirms only the requested direction latch, not physical motion."""
        if not isinstance(command, LiftCommand):
            raise HomeAssistantError("Invalid Berbel lift command")
        if self._lift_test_blocked:
            raise HomeAssistantError(
                "Previous lift command uncertain; use the physical remote, check the hood and reload Berbel"
            )

        # A motor command must not start later, unexpectedly, behind a dimming
        # operation or another command. The physical remote remains the stop
        # mechanism if HA is busy or unavailable.
        if (
            self._command_lock.locked()
            or (self._pulse_task is not None and not self._pulse_task.done())
            or (self._dimming_task is not None and not self._dimming_task.done())
        ):
            raise HomeAssistantError("Berbel is busy; lift command not queued; use the physical remote")

        attempted = False

        def prepare(state: HoodState):
            nonlocal attempted
            if not self.supports_lift():
                raise HomeAssistantError("Berbel lift is unsupported")
            selected = state.lift_selection
            if selected == LiftSelection.RESERVED:
                raise HomeAssistantError("Berbel lift selection unknown; use the physical remote")
            if command is LiftCommand.STOP:
                if selected == LiftSelection.NONE:
                    # No valid direction-specific stop byte can be chosen.
                    # Neither bit being set does not establish physical stop.
                    raise HomeAssistantError(
                        "No lift direction selected; no stop sent; use the physical remote if needed"
                    )
                payload = LIFT_TOGGLES[selected]
                target = LiftSelection.NONE
            else:
                target = LiftSelection.UP if command is LiftCommand.UP else LiftSelection.DOWN
                if selected == target:
                    _LOGGER.info("Berbel lift %s already selected; no write (motion unknown)", command.value)
                    return None
                payload = LIFT_TOGGLES[target]
            attempted = True
            return payload, lambda updated: (
                self.supports_lift() and updated.lift_selection == target
            )

        try:
            # Uses the existing session guard, confirmation and lock; exactly
            # one source-derived write. No retry or automatic stop after error.
            await self._command(f"lift {command.value} selection", prepare)
        except (Exception, asyncio.CancelledError) as exc:
            if attempted:
                self._lift_test_blocked = True
                self._publish()
                _LOGGER.warning("Berbel lift selection uncertain; use the physical remote before reloading")
                if not isinstance(exc, asyncio.CancelledError):
                    raise HomeAssistantError(
                        "Berbel lift command unconfirmed; use the physical remote, check the hood and reload Berbel"
                    ) from exc
            raise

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

    @property
    def post_run_button_available(self) -> bool:
        state = self.state
        return bool(
            self.available and state is not None
            and state.fan_level in range(1, FAN_SPEED_COUNT + 1)
            and not state.trailing
        )

    async def start_post_run(self) -> None:
        """Activate the hood's own timer once; never start the fan or reset the timer."""
        def prepare(state: HoodState):
            if state.trailing:
                return None
            if state.fan_level not in range(1, FAN_SPEED_COUNT + 1):
                raise HomeAssistantError("Berbel post-run requires a running fan at level 1–4")
            return POST_RUN_START, lambda updated: updated.trailing

        await self._command("post-run start", prepare)

    def supports_dimming(self, channel: LightChannel) -> bool:
        """Capability, not brightness or current on/off state."""
        return bool(
            self.supports_light(channel) and self.config is not None
            and self.config.get(DIM_CAPABILITIES[channel]) is True
        )

    def brightness_estimate(self, channel: LightChannel) -> BrightnessEstimate | None:
        if self.available and self._can_dim(channel) and not self._pulse_blocked:
            return self._brightness[channel]
        return None

    def sweep_seconds(self, channel: LightChannel) -> float:
        return self._sweep_seconds[channel]

    def _can_dim(self, channel: LightChannel) -> bool:
        return bool(
            self.state is not None and getattr(self.state, channel.value)
            and self.supports_dimming(channel)
        )

    def dim_button_available(self, channel: LightChannel) -> bool:
        return self.available and not self._pulse_blocked and self._can_dim(channel)

    async def _wait_for_pulse(self) -> None:
        """Abort is signalled by invalidation; let the same-session stop finish."""
        task = self._pulse_task
        if task is not None and not task.done():
            # Session teardown waits before disconnecting. Shield the pulse
            # if the session coroutine is cancelled during that wait.
            waiter = asyncio.gather(task, return_exceptions=True)
            try:
                await asyncio.shield(waiter)
            except asyncio.CancelledError:
                await asyncio.shield(waiter)
                raise

    async def test_dimming_pulse(self, entry, channel: LightChannel, seconds: float) -> None:
        """Retain the original supervised test action and its short durations."""
        if type(seconds) not in (int, float) or seconds not in DIM_TEST_SECONDS:
            raise HomeAssistantError("Berbel test duration must be 0.5, 1 or 2 seconds")
        await self._dimming_pulse(entry, channel, seconds)

    async def dim_light(self, entry, channel: LightChannel, seconds: float = DIM_DEFAULT_SECONDS) -> None:
        """Owner-requested relative beta control, not an absolute level or direction."""
        if type(seconds) not in (int, float) or seconds not in DIM_SECONDS:
            raise HomeAssistantError("Berbel dimming duration must be a whole number from 1 to 8 seconds")
        await self._dimming_pulse(entry, channel, seconds)

    async def _dimming_pulse(self, entry, channel: LightChannel, seconds: float) -> None:
        """One bounded start/stop pair on the current session, never queued or retried."""
        await self._launch_dimming(entry, channel, seconds=seconds)

    async def set_brightness(self, entry, channel: LightChannel, level: int) -> None:
        """Set an estimated level in one serialized, cancellable operation."""
        if type(level) is not int or not 1 <= level <= 9:
            raise HomeAssistantError("Berbel brightness level must be an integer from 1 to 9")
        await self._launch_dimming(entry, channel, level=level)

    async def _launch_dimming(
        self, entry, channel: LightChannel, *,
        seconds: float | None = None, level: int | None = None,
    ) -> None:
        if not isinstance(channel, LightChannel):
            raise HomeAssistantError("Invalid Berbel dimming light")
        client, session_end = self.client, self._session_end
        if client is None or not self.available:
            raise HomeAssistantError("Berbel is not initialized or connected")
        if self._pulse_blocked:
            raise HomeAssistantError(
                "Previous dimming test uncertain; check the light with the remote and reload Berbel"
            )
        if (
            self._command_lock.locked()
            or (self._pulse_task is not None and not self._pulse_task.done())
            or (self._dimming_task is not None and not self._dimming_task.done())
        ):
            raise HomeAssistantError("Berbel is busy; dimming test not queued")
        if level is not None and not self.supports_dimming(channel):
            raise HomeAssistantError("Berbel light is unsupported for dimming")
        if level is None and not self._can_dim(channel):
            raise HomeAssistantError("Turn on the supported light before testing dimming")

        abort = asyncio.Event()
        self._pulse_abort = abort
        self._pulse_channel = channel
        operation = (
            self._execute_dimming_pulse(client, session_end, channel, float(seconds), abort)
            if level is None else self._execute_brightness(client, session_end, channel, level, abort)
        )
        task = entry.async_create_background_task(
            self.hass, operation, name="berbel dimming operation",
        )
        self._pulse_task = task
        try:
            # Caller cancellation requests early stop, never cancels the paired
            # cleanup write on the in-flight task.
            await asyncio.shield(task)
        except asyncio.CancelledError:
            abort.set()
            await self._wait_for_pulse()
            raise
        finally:
            if task.done() and self._pulse_task is task:
                self._pulse_task = None
                self._pulse_abort = None
                self._pulse_channel = None

    async def _execute_dimming_pulse(
        self, client: BleakClient, session_end: asyncio.Event,
        channel: LightChannel, seconds: float, abort: asyncio.Event,
    ) -> None:
        def is_current() -> bool:
            return self.client is client and self._session_end is session_end

        # No waiting/queueing behind an intervening command. Once acquired,
        # retain the common lock for the entire start/wait/stop operation.
        if self._command_lock.locked():
            raise HomeAssistantError("Berbel is busy; dimming test not queued")
        async with self._command_lock:
            if abort.is_set() or not is_current() or not self.available:
                raise HomeAssistantError("Berbel session ended before dimming test")
            if not self._can_dim(channel):
                raise HomeAssistantError("Turn on the supported light before testing dimming")

            await self._pulse_locked(client, session_end, channel, seconds, abort)

    async def _execute_brightness(
        self, client: BleakClient, session_end: asyncio.Event,
        channel: LightChannel, level: int, abort: asyncio.Event,
    ) -> None:
        """Keep turn-on, priming, pause and target pulse under the same lock."""
        def check() -> None:
            if (
                abort.is_set() or self.client is not client
                or self._session_end is not session_end or not self.available
                or not self.supports_dimming(channel)
            ):
                raise HomeAssistantError("Berbel brightness operation interrupted")

        if self._command_lock.locked():
            raise HomeAssistantError("Berbel is busy; dimming test not queued")
        async with self._command_lock:
            check()
            turned_on = not self._can_dim(channel)
            if turned_on:
                await self._command_locked(
                    client, session_end, f"{channel.value} toggle",
                    lambda state: self._light_request(state, channel, True),
                )
            check()
            estimate = self.brightness_estimate(channel)
            if estimate is None:
                raise HomeAssistantError(
                    "Berbel brightness unknown; turn this light off and on to recalibrate"
                )
            pulses = estimate.pulses_to(level, self.sweep_seconds(channel))
            try:
                for index, seconds in enumerate(pulses):
                    if index or turned_on:
                        # Give the firmware time to finish the previous command.
                        try:
                            async with asyncio.timeout(PULSE_GAP_SECONDS):
                                await abort.wait()
                        except TimeoutError:
                            pass
                    check()
                    if not self._can_dim(channel):
                        raise HomeAssistantError("Berbel light switched off during dimming")
                    await self._pulse_locked(client, session_end, channel, seconds, abort)
            except (Exception, asyncio.CancelledError):
                if self.client is client and self._session_end is session_end:
                    self._brightness[channel] = None
                    self._publish()
                raise

    async def _pulse_locked(
        self, client: BleakClient, session_end: asyncio.Event,
        channel: LightChannel, seconds: float, abort: asyncio.Event,
    ) -> None:
        """Original bounded start/stop, while the caller owns the common lock."""
        def is_current() -> bool:
            return self.client is client and self._session_end is session_end

        estimate = self.brightness_estimate(channel)
        start, stop = DIM_PULSES[channel]
        result = {
            "light": channel.value, "requested_seconds": seconds,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "start_byte": start.hex(), "stop_byte": stop.hex(),
            "start_write": "attempted", "stop_write": "not_attempted",
            "status": "running", "physical_stop_confirmed": False,
        }
        self._last_pulse = result
        loop = asyncio.get_running_loop()
        begun = loop.time()
        deadline = begun + seconds
        start_deadline = min(deadline, begun + DIM_START_TIMEOUT)
        cancelled = False
        try:
            _LOGGER.info("Berbel supervised %s dimming start: %s (%.1fs)", channel.value, start.hex(), seconds)
            # The start write consumes part of the pulse budget. A slow or
            # uncertain write does NOT extend the intended hold time;
            # a long requested pulse also does not permit a long stalled
            # start-write attempt.
            async with asyncio.timeout_at(start_deadline):
                await client.write_gatt_char(RX_UUID, start, response=False)
            result["start_write"] = "submitted"
            if not is_current() or not self.available:
                abort.set()
            if not abort.is_set():
                try:
                    async with asyncio.timeout_at(deadline):
                        await abort.wait()
                except TimeoutError:
                    pass  # Normal pulse deadline.
        except asyncio.CancelledError:
            cancelled = True
            abort.set()
            if result["start_write"] != "submitted":
                result["start_write"] = "uncertain_cancelled"
        except Exception as exc:
            result["start_write"] = "uncertain_" + type(exc).__name__
            abort.set()
        finally:
            # A failed start may have reached the hood. Attempt one paired
            # stop only if the ORIGINAL client is still physically linked,
            # including during orderly invalidation/unload. No new-session
            # stop, retry or attempt after a start that was never issued.
            if is_current() and client.is_connected:
                _LOGGER.info("Berbel supervised %s dimming stop: %s", channel.value, stop.hex())
                try:
                    async with asyncio.timeout(DIM_STOP_TIMEOUT):
                        await client.write_gatt_char(RX_UUID, stop, response=False)
                    result["stop_write"] = "submitted"
                except asyncio.CancelledError:
                    result["stop_write"] = "uncertain_cancelled"
                    cancelled = True
                except Exception as exc:
                    result["stop_write"] = "uncertain_" + type(exc).__name__
            else:
                result["stop_write"] = "not_connected"

            if (
                result["start_write"] != "submitted" or result["stop_write"] != "submitted"
                or not is_current() or not client.is_connected
            ):
                result["status"] = "uncertain"
                # Block additional tests even after ordinary reconnect. Only
                # the owner, after checking the actual lamp, may reload.
                self._pulse_blocked = True
                if is_current():
                    self.last_error = "Dimming test uncertain; check light with physical remote"
                    self._invalidate()
                _LOGGER.warning("Berbel dimming test uncertain; check the light with physical remote")
            elif abort.is_set() or cancelled:
                result["status"] = "interrupted_stop_submitted"
            else:
                result["status"] = "writes_submitted_unconfirmed"
            if is_current():
                self._brightness[channel] = (
                    estimate.after_pulse(seconds, self.sweep_seconds(channel))
                    if estimate is not None and result["status"] == "writes_submitted_unconfirmed"
                    and self.available and self._can_dim(channel)
                    else None
                )
            result["finished_at"] = datetime.now(timezone.utc).isoformat()
            self._publish()
            _LOGGER.info("Berbel supervised %s dimming test: %s; physical stop not confirmed",
                         channel.value, result["status"])

        if cancelled:
            raise asyncio.CancelledError
        if result["status"] == "uncertain":
            raise HomeAssistantError("Dimming test uncertain; check the light with the physical remote before reloading")
        if result["status"] == "interrupted_stop_submitted":
            raise HomeAssistantError("Dimming test interrupted; stop submitted, check the actual light")

    def start_dimming_capture(self, entry) -> None:
        """Explicit one-shot diagnostic on the already initialized session."""
        client = self.client
        session_end = self._session_end
        if client is None or not self.available:
            raise HomeAssistantError("Berbel is not initialized or connected")
        if self._dimming_task is not None and not self._dimming_task.done():
            raise HomeAssistantError("Berbel dimming diagnostics already running")
        if self._pulse_task is not None and not self._pulse_task.done():
            raise HomeAssistantError("Berbel dimming test already running")
        if self._dimming_cleanup_failed_session is session_end:
            raise HomeAssistantError("Reload Berbel before another diagnostic capture")

        def is_current() -> bool:
            return self.client is client and self._session_end is session_end

        def is_ready() -> bool:
            return is_current() and self.available

        probe = DimmingProbe(
            client, session_end, self._command_lock, is_current, is_ready
        )
        self._dimming_probe = probe
        self._dimming_result = None
        for uuid, raw in ((TX_UUID, self.tx_raw), (CF_UUID, self.cf_raw)):
            if raw is not None:
                probe.record_state(uuid, "initial", bytes.fromhex(raw))

        async def run_capture() -> None:
            try:
                await probe.run()
            finally:
                self._dimming_result = probe.snapshot()
                self._dimming_probe = None
                if probe.cleanup_failed:
                    self._dimming_cleanup_failed_session = session_end

        self._dimming_task = entry.async_create_background_task(
            self.hass, run_capture(), name="berbel dimming diagnostics"
        )
        def finish_unstarted(_task: asyncio.Task) -> None:
            if self._dimming_probe is probe:
                probe.finish_unstarted()
                self._dimming_result = probe.snapshot()
                self._dimming_probe = None

        self._dimming_task.add_done_callback(finish_unstarted)
        _LOGGER.info("Berbel dimming diagnostics started")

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
            "lift_selected_direction": (
                self.state.lift_selection.name.lower()
                if self.available and self.supports_lift() and self.state is not None
                else None
            ),
            "lift_physical_motion_known": False,
            "lift_test_blocked": self._lift_test_blocked,
            "brightness_estimates": {
                channel.value: {
                    "level": estimate.level if estimate else None,
                    "position": estimate.position if estimate else None,
                    "next_direction": ("up" if estimate.direction == 1 else "down") if estimate else None,
                    "sweep_seconds": self.sweep_seconds(channel),
                    "measured": False,
                }
                for channel in LightChannel
                for estimate in [self.brightness_estimate(channel)]
            },
            "last_dimming_pulse": self._last_pulse.copy() if self._last_pulse else None,
            "last_dimming_test": self._last_pulse.copy() if self._last_pulse else None,
            "dimming_test_blocked": self._pulse_blocked,
            "dimming_capture": (
                self._dimming_probe.snapshot() if self._dimming_probe else self._dimming_result
            ),
        }

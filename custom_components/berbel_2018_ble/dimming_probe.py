"""Opt-in, bounded observation of the two unexplained 2018 characteristics."""
import asyncio
from collections.abc import Callable
from datetime import datetime, timezone
import logging

from bleak import BleakClient

from .const import CF_UUID, SERVICE_UUID, TX_UUID

_LOGGER = logging.getLogger(__name__)

PROBE_UUIDS = (
    "6480cc02-50f9-4c89-95a0-793a810e4ef0",
    "ede84c25-0440-46e1-b564-56fc2fe4af2e",
)
CAPTURE_SECONDS = 60
POLL_SECONDS = 2
OPERATION_TIMEOUT = 3
MAX_EVENTS = 512
MAX_PAYLOAD_BYTES = 512


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class DimmingProbe:
    """Capture opaque values on one initialized session. Never write RX."""

    def __init__(
        self, client: BleakClient, session_end: asyncio.Event,
        lock: asyncio.Lock, is_current: Callable[[], bool],
        is_ready: Callable[[], bool],
    ) -> None:
        self._client = client
        self._session_end = session_end
        self._lock = lock
        self._is_current = is_current
        self._is_ready = is_ready
        self._accepting = True
        self._attempted: list[str] = []
        self.cleanup_failed = False
        self._readable: list[str] = []
        self.started_at = _now()
        self.finished_at: str | None = None
        self.status = "running"
        self.events: list[dict] = []
        self.dropped_events = 0
        self.errors: dict[str, dict] = {}

    def _record(self, uuid: str, kind: str, payload: bytes) -> None:
        if len(self.events) >= MAX_EVENTS:
            self.dropped_events += 1
            return
        self.events.append({
            "time": _now(), "uuid": uuid, "kind": kind,
            "hex": payload[:MAX_PAYLOAD_BYTES].hex(" "),
            "length": len(payload),
        })

    def record_state(self, uuid: str, kind: str, payload: bytes) -> None:
        """Observe TX/CF without changing their normal parsing or dispatch."""
        if self._accepting and self._is_ready() and uuid in (TX_UUID, CF_UUID):
            self._record(uuid, kind, payload)

    def _notify(self, uuid: str, payload: bytearray) -> None:
        if self._accepting and self._is_ready():
            self._record(uuid, "notify", bytes(payload))

    def _error(self, uuid: str, operation: str, reason: str) -> None:
        # Do not include exception messages: BlueZ can embed private addresses.
        key = f"{uuid}:{operation}"
        previous = self.errors.get(key, {})
        self.errors[key] = {"count": previous.get("count", 0) + 1, "reason": reason}

    async def _subscribe(self, uuid: str) -> None:
        try:
            async with asyncio.timeout(OPERATION_TIMEOUT):
                async with self._lock:
                    if not self._is_ready():
                        return
                    # Even a failed/cancelled subscribe could have changed the
                    # CCCD; attempt cleanup while the original client exists.
                    self._attempted.append(uuid)
                    await self._client.start_notify(
                        uuid, lambda _, data: self._notify(uuid, data)
                    )
        except Exception as exc:
            self._error(uuid, "subscribe", type(exc).__name__)

    async def _read(self, uuid: str) -> None:
        try:
            async with asyncio.timeout(OPERATION_TIMEOUT):
                async with self._lock:
                    if not self._is_ready():
                        return
                    payload = await self._client.read_gatt_char(uuid)
                    if self._is_ready():
                        self._record(uuid, "read", bytes(payload))
        except Exception as exc:
            self._error(uuid, "read", type(exc).__name__)

    async def _unsubscribe(self, uuid: str) -> None:
        try:
            async with asyncio.timeout(OPERATION_TIMEOUT):
                async with self._lock:
                    # Session may be invalidated while still physically
                    # connected. Never unsubscribe on a replacement client.
                    if self._is_current() and self._client.is_connected:
                        await self._client.stop_notify(uuid)
        except Exception as exc:
            self._error(uuid, "unsubscribe", type(exc).__name__)
            self.cleanup_failed = True

    async def run(self) -> None:
        """Capture for at most 60s, plus bounded subscription cleanup."""
        result = "complete"
        try:
            async with asyncio.timeout(CAPTURE_SECONDS):
                if not self._is_ready():
                    return
                service = self._client.services.get_service(SERVICE_UUID)
                for uuid in PROBE_UUIDS:
                    if not self._is_ready():
                        break
                    characteristic = service.get_characteristic(uuid) if service else None
                    if characteristic is None:
                        self._error(uuid, "discover", "missing_characteristic")
                        continue
                    properties = characteristic.properties
                    if "notify" in properties:
                        await self._subscribe(uuid)
                    else:
                        self._error(uuid, "subscribe", "not_supported")
                    if "read" in properties:
                        self._readable.append(uuid)
                    else:
                        self._error(uuid, "read", "not_supported")
                if not self._readable and not self._attempted:
                    result = "unsupported"
                else:
                    while self._is_ready():
                        for uuid in self._readable:
                            await self._read(uuid)
                        # No polling outside the capture. Wait for disconnect
                        # as well as the next poll, without holding the lock.
                        try:
                            async with asyncio.timeout(POLL_SECONDS):
                                await self._session_end.wait()
                            break
                        except TimeoutError:
                            pass
        except TimeoutError:
            pass  # The capture deadline is its normal end.
        except asyncio.CancelledError:
            result = "cancelled"
            raise
        except Exception as exc:
            result = "error"
            self._error(SERVICE_UUID, "capture", type(exc).__name__)
        finally:
            self._accepting = False
            if not self._is_ready():
                result = "session_ended"
            cleanup_cancelled = False
            try:
                for uuid in reversed(self._attempted):
                    try:
                        await self._unsubscribe(uuid)
                    except asyncio.CancelledError:
                        # Give the remaining subscription a cleanup attempt too.
                        self.cleanup_failed = True
                        cleanup_cancelled = True
                        self._error(uuid, "unsubscribe", "CancelledError")
                if cleanup_cancelled:
                    result = "cancelled"
                    raise asyncio.CancelledError
            finally:
                if self.cleanup_failed and self._is_ready():
                    result = "cleanup_failed"
                self.status = result
                self.finished_at = _now()
                _LOGGER.info(
                    "Berbel dimming diagnostics finished: %s (%d events, %d dropped, %d error types)",
                    result, len(self.events), self.dropped_events, len(self.errors),
                )

    def finish_unstarted(self) -> None:
        """A managed task can be cancelled before its coroutine first runs."""
        self._accepting = False
        self.status = "cancelled" if self._is_ready() else "session_ended"
        self.finished_at = _now()

    def snapshot(self) -> dict:
        return {
            "status": self.status, "started_at": self.started_at,
            "finished_at": self.finished_at, "capture_seconds": CAPTURE_SECONDS,
            "events": [event.copy() for event in self.events],
            "dropped_events": self.dropped_events,
            "errors": {key: value.copy() for key, value in self.errors.items()},
        }

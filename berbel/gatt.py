"""Expose the local GATT primary service expected by the hood.

No advertising, no pairing, no spoofing and no local writable characteristics.
Keep the D-Bus connection alive for the lifetime of the BLE session.
"""
import asyncio
import logging
from uuid import uuid4

from dbus_fast import BusType, Variant
from dbus_fast.aio import MessageBus
from dbus_fast.constants import PropertyAccess
from dbus_fast.service import ServiceInterface, dbus_property, method

from .const import DBUS_TIMEOUT, SERVICE_UUID

_LOGGER = logging.getLogger(__name__)
GATT_SERVICE = "org.bluez.GattService1"


class BerbelService(ServiceInterface):
    def __init__(self):
        super().__init__(GATT_SERVICE)

    @dbus_property(access=PropertyAccess.READ)
    def UUID(self) -> "s":
        return SERVICE_UUID

    @dbus_property(access=PropertyAccess.READ)
    def Primary(self) -> "b":
        return True

    @dbus_property(access=PropertyAccess.READ)
    def Includes(self) -> "ao":
        return []


class Application(ServiceInterface):
    def __init__(self, service_path: str):
        super().__init__("org.freedesktop.DBus.ObjectManager")
        self.service_path = service_path

    @method()
    def GetManagedObjects(self) -> "a{oa{sa{sv}}}":
        return {
            self.service_path: {
                GATT_SERVICE: {
                    "UUID": Variant("s", SERVICE_UUID),
                    "Primary": Variant("b", True),
                    "Includes": Variant("ao", []),
                }
            }
        }


class LocalGatt:
    """Session-scoped application on the very adapter used for BLE."""

    def __init__(self, adapter_path: str):
        self.adapter_path = adapter_path
        self.app_path = f"/com/berbel/ha_{uuid4().hex}"
        self.service_path = self.app_path + "/service0"
        self.bus = None
        self.manager = None
        self.registered = False

    async def register(self) -> None:
        # Assign before connecting, so partial setup can also be cleaned up.
        self.bus = MessageBus(bus_type=BusType.SYSTEM)
        async with asyncio.timeout(DBUS_TIMEOUT):
            await self.bus.connect()
            self.bus.export(self.app_path, Application(self.service_path))
            self.bus.export(self.service_path, BerbelService())
            intro = await self.bus.introspect("org.bluez", self.adapter_path)
            proxy = self.bus.get_proxy_object("org.bluez", self.adapter_path, intro)
            self.manager = proxy.get_interface("org.bluez.GattManager1")
            await self.manager.call_register_application(self.app_path, {})
            self.registered = True
        _LOGGER.info("Local Berbel GATT service registered on %s", self.adapter_path)

    async def close(self) -> None:
        if self.bus is None:
            return
        try:
            if self.registered and self.manager is not None:
                async with asyncio.timeout(DBUS_TIMEOUT):
                    await self.manager.call_unregister_application(self.app_path)
        except Exception:
            _LOGGER.debug("Could not unregister Berbel GATT service", exc_info=True)
        finally:
            # Dropping the owner connection also removes its registered services.
            self.registered = False
            try:
                self.bus.disconnect()
            except Exception:
                _LOGGER.debug("Could not close Berbel D-Bus connection", exc_info=True)
            self.bus = None
            self.manager = None

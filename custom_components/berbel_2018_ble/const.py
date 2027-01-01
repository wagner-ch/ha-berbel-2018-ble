"""Constants for the Berbel 2018 smartphone protocol."""
from enum import StrEnum

DOMAIN = "berbel_2018_ble"
CONF_ADAPTER = "adapter"
DEFAULT_ADDRESS = ""
ADAPTER_AUTO = "auto"

SERVICE_UUID = "eb0ebe81-7dd6-489c-b0fc-2ede8e9c37fe"
RX_UUID = "00a12d11-2172-4aae-869e-777e169ea742"
TX_UUID = "69d54653-9e77-440a-8bf7-008f31665cd7"
CF_UUID = "5028feb8-ff3a-4c41-97f2-44d76d01edd9"

EFFECT_TOGGLE = b"\x08"
# Source-derived; independent hardware acceptance needed for B03.
COOKTOP_TOGGLE = b"\x09"
CEILING_TOGGLE = b"\x0d"


class LightChannel(StrEnum):
    """The three independent light state fields in HoodState."""

    EFFECT = "effect"
    COOKTOP = "cooktop"
    CEILING = "ceiling"


LIGHT_TOGGLES = {
    LightChannel.EFFECT: EFFECT_TOGGLE,
    LightChannel.COOKTOP: COOKTOP_TOGGLE,
    LightChannel.CEILING: CEILING_TOGGLE,
}
# CF has no cooktop existence bit; cooktop_dimmer is a different capability.
LIGHT_CAPABILITIES = {
    LightChannel.EFFECT: "effect_light",
    LightChannel.COOKTOP: None,
    LightChannel.CEILING: "ceiling_light",
}

# Ordinary fan commands accepted by the owner on the tested hood.
FAN_OFF = b"\x00"
FAN_LEVEL_1 = b"\x01"
FAN_LEVEL_2 = b"\x02"
FAN_LEVEL_3 = b"\x03"
FAN_LEVEL_4 = b"\x04"
FAN_COMMANDS = (FAN_OFF, FAN_LEVEL_1, FAN_LEVEL_2, FAN_LEVEL_3, FAN_LEVEL_4)
FAN_SPEED_COUNT = len(FAN_COMMANDS) - 1

CONNECT_TIMEOUT = 60
INITIAL_TIMEOUT = 25
COMMAND_TIMEOUT = 10
CONFIRM_TIMEOUT = 12
DBUS_TIMEOUT = 15

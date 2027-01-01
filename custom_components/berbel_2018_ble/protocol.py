"""Decode the 2018 protocol without any Home Assistant dependencies."""
from dataclasses import dataclass
import re

from .const import FAN_SPEED_COUNT, LiftSelection


@dataclass(frozen=True)
class HoodState:
    fan_level: int | None
    cooktop: bool
    coal_filter: bool
    trailing: bool
    circulation: bool
    lift_up: bool
    lift_down: bool
    lift_selection: LiftSelection
    effect: bool
    rgb: bool
    fat_filter: bool
    ceiling: bool
    autorun_reset: bool


def decode_tx(payload: bytes) -> HoodState:
    """The Android app consumes the first three bytes, LSB first."""
    if len(payload) < 3:
        raise ValueError(f"Short TX packet: {len(payload)} bytes")
    value = int.from_bytes(payload[:3], "little")
    level = value & 7
    lift = LiftSelection((value >> 7) & 3)
    return HoodState(
        fan_level=level if level <= 5 else None,
        cooktop=bool(value & (1 << 3)),
        coal_filter=bool(value & (1 << 4)),
        trailing=bool(value & (1 << 5)),
        circulation=bool(value & (1 << 6)),
        lift_up=lift == LiftSelection.UP,
        lift_down=lift == LiftSelection.DOWN,
        lift_selection=lift,
        effect=bool(value & (1 << 9)),
        rgb=bool(value & (1 << 10)),
        fat_filter=bool(value & (1 << 11)),
        ceiling=bool(value & (1 << 19)),
        autorun_reset=bool(value & (1 << 20)),
    )


def decode_cf(payload: bytes) -> dict[str, bool | int | None]:
    """Decode configuration capabilities, not live status."""
    if len(payload) < 3:
        raise ValueError(f"Short CF packet: {len(payload)} bytes")
    value = int.from_bytes(payload[:3], "little")
    curve = (value >> 8) & 7
    return {
        "effect_light": bool(value & 1),
        "circulation": bool(value & 2),
        "ceiling_light": bool(value & 4),
        "lift": bool(value & 8),
        "cooktop_dimmer": bool(value & 16),
        "effect_dimmer": bool(value & 32),
        "auto_trailing": bool(value & 64),
        "automatic": bool(value & 128),
        "fan_curve": curve + 1 if curve <= 4 else None,
        "rgb": bool(value & (1 << 11)),
    }


def local_adapter_path(details: object, address: str) -> str | None:
    """Accept only native BlueZ BLEDevice details, never a remote proxy."""
    if not isinstance(details, dict):
        return None
    path = details.get("path")
    if not isinstance(path, str):
        return None
    match = re.fullmatch(r"(/org/bluez/hci[0-9]+)/dev_([0-9A-Fa-f_]+)", path)
    if not match or match[2].replace("_", ":").upper() != address.upper():
        return None
    return match[1]


def percentage_to_fan_level(percentage: int) -> int:
    """Map HA percentage to ordinary levels, rounding nonzero values up."""
    if type(percentage) is not int or not 0 <= percentage <= 100:
        raise ValueError("Fan percentage must be an integer between 0 and 100")
    return (percentage * FAN_SPEED_COUNT + 99) // 100


def fan_level_to_percentage(level: int | None) -> int | None:
    """Level 5 is only monitored; display it as saturated 100%."""
    if level is None or level not in range(6):
        return None
    return min(level, FAN_SPEED_COUNT) * 100 // FAN_SPEED_COUNT

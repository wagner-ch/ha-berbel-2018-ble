"""Timer-based estimates, NOT measured brightness or protocol feedback."""
from dataclasses import dataclass
from math import floor, isclose

MIN_LEVEL = 1
MAX_LEVEL = 9
DEFAULT_SWEEP_SECONDS = 8.0
MIN_SWEEP_SECONDS = 6.0
MAX_PULSE_SECONDS = 8.0
MIN_PULSE_SECONDS = 0.5
PULSE_GAP_SECONDS = 0.3


def sweep_option(channel: str) -> str:
    return f"{channel}_sweep_seconds"


def level_from_brightness(brightness: int) -> int:
    """Map HA 1–255 to nine nonzero levels; zero means off outside this helper."""
    if type(brightness) is not int or not 1 <= brightness <= 255:
        raise ValueError("Brightness must be an integer from 1 to 255")
    return MIN_LEVEL + floor((brightness - 1) * 8 / 254 + 0.5)


def brightness_from_level(level: int) -> int:
    return 1 + round((level - MIN_LEVEL) * 254 / 8)


@dataclass(frozen=True)
class BrightnessEstimate:
    """Fractional ramp position retains sub-level movement between pulses."""

    position: float = MAX_LEVEL
    next_direction: int = -1

    @property
    def level(self) -> int:
        return min(MAX_LEVEL, max(MIN_LEVEL, floor(self.position + 0.5)))

    @property
    def direction(self) -> int:
        # A continuous hold reverses at an endpoint, so movement is inward.
        if isclose(self.position, MIN_LEVEL):
            return 1
        if isclose(self.position, MAX_LEVEL):
            return -1
        return self.next_direction

    def after_pulse(self, seconds: float, sweep_seconds: float) -> "BrightnessEstimate":
        """Approximate a triangular ramp with reflection at both limits."""
        remaining = seconds * 8 / sweep_seconds
        position, direction = self.position, self.direction
        while remaining > 1e-9:
            endpoint = MAX_LEVEL if direction == 1 else MIN_LEVEL
            distance = abs(endpoint - position)
            if remaining <= distance:
                position += direction * remaining
                break
            position = endpoint
            remaining -= distance
            direction = -direction
        return BrightnessEstimate(
            min(MAX_LEVEL, max(MIN_LEVEL, position)), -direction
        )

    def pulses_to(self, target: int, sweep_seconds: float) -> tuple[float, ...]:
        """Plan at most two bounded pulses. Estimate the priming movement too."""
        if type(target) is not int or not MIN_LEVEL <= target <= MAX_LEVEL:
            raise ValueError("Brightness level must be from 1 to 9")
        if self.level == target:
            return ()
        seconds_per_level = sweep_seconds / 8
        delta = target - self.position
        direction = self.direction

        def bounded(seconds: float) -> float:
            return min(MAX_PULSE_SECONDS, max(MIN_PULSE_SECONDS, seconds))

        if delta * direction > 0:
            return (bounded(abs(delta) * seconds_per_level),)

        endpoint = MAX_LEVEL if direction == 1 else MIN_LEVEL
        to_endpoint = abs(endpoint - self.position) * seconds_per_level
        if to_endpoint < MIN_PULSE_SECONDS:
            # Very close to the limit: let the automatic reversal occur within
            # one hold. Cap even a full traversal at the hardware-tested 8s.
            return (bounded(to_endpoint + abs(endpoint - target) * seconds_per_level),)

        primed = self.after_pulse(MIN_PULSE_SECONDS, sweep_seconds)
        return (
            MIN_PULSE_SECONDS,
            bounded(abs(primed.position - target) * seconds_per_level),
        )

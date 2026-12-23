# SPDX-License-Identifier: MIT
"""Offline model of the observed muyu ABL trial-counter decision only.

No device I/O or partition table output. The caller has already selected
a slot. The model stops at the fallback decision, before switching slots.
"""
from enum import Enum


class Outcome(Enum):
    CONFIRMED = "already successful"
    TRY = "consume one retry"
    EXEMPT = "trial, no decrement"
    ALTERNATE = "consider the successful alternate"
    NO_ALTERNATE = "no confirmed alternate"


def successful(flags):
    return flags & 0xC0 == 0x40


def retries(flags):
    return (flags >> 3) & 7


def decision(current, alternate, *, skip_decrement):
    """Return decision and remaining tries for a non-first-boot device.

    skip_decrement summarizes firmware checks for the download command,
    recovery and other exceptional modes. It does not guarantee boot success.
    """
    if any(type(f) is not int or not 0 <= f <= 255 for f in (current, alternate)):
        raise ValueError("expected two GPT boot attribute bytes")
    if not current & 4 or alternate & 4:
        raise ValueError("ambiguous selected slot")
    if type(skip_decrement) is not bool:
        raise ValueError("unknown retry policy")
    count = retries(current)
    if successful(current):
        return Outcome.CONFIRMED, count
    if current & 0x80 or not count:
        other = Outcome.ALTERNATE if successful(alternate) else Outcome.NO_ALTERNATE
        return other, count
    if skip_decrement:
        return Outcome.EXEMPT, count
    return Outcome.TRY, count - 1


if __name__ == "__main__":
    for flags in (0x37, 0x2F, 0x27, 0x67, 0x07):
        for skip in (False, True):
            action, remaining = decision(flags, 0x72, skip_decrement=skip)
            print(f"B={flags:#04x} skip={skip} -> {action.value}, remaining={remaining}")

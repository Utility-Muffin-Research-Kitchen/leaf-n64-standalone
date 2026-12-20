#!/usr/bin/env python3
"""Keep the packaged Leaf Gamepad autoconfig profile in step with the shipped
defaults and Jawaka's Leaf Gamepad button order.

The N64 controller sections run in full-auto mode so the input plugin can map
each pad by its SDL name -- necessary once a wireless controller can take the
first roster slot and the built-in pad is no longer SDL joystick 0. Auto mode
reads its mapping from InputAutoCfg.ini, so the calibrated Leaf Gamepad layout
lives in two places:

  config/shared/default.cfg        [Input-SDL-Control1], as
                                   config/mlp1/default-cfg.awk changes it
  config/shared/leaf-autocfg.ini   [Leaf Gamepad]

Check both against the raw SDL button/axis/hat indices declared by Jawaka's
internal/platform/leaf_gamepad.h, and verify the baked-in controller defaults.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CFG = ROOT / "config" / "shared" / "default.cfg"
LEAF_DEFAULTS = ROOT / "config" / "mlp1" / "default-cfg.awk"
AUTOCFG = ROOT / "config" / "shared" / "leaf-autocfg.ini"

DEFAULT_SECTION = "Input-SDL-Control1"
CONTROL_SECTIONS = tuple(f"Input-SDL-Control{port}" for port in range(1, 5))

# Raw SDL button, axis, and hat indices from Jawaka's leaf_gamepad.h.
LEAF_PAD_NAME = "Leaf Gamepad"
BTN_SOUTH = 0
BTN_EAST = 1
BTN_NORTH = 2
BTN_WEST = 3
BTN_TL = 4
BTN_TR = 5
BTN_TL2 = 6
BTN_TR2 = 7
BTN_SELECT = 8
BTN_START = 9
BTN_MODE = 10
BTN_THUMBL = 11

AXIS_LX = 0
AXIS_LY = 1
HAT_DPAD = 0

EXPECTED_BINDINGS = {
    "DPad R": f"hat({HAT_DPAD} Right)",
    "DPad L": f"hat({HAT_DPAD} Left)",
    "DPad D": f"hat({HAT_DPAD} Down)",
    "DPad U": f"hat({HAT_DPAD} Up)",
    "Start": f"button({BTN_START})",
    "Z Trig": f"button({BTN_TL2})",
    "B Button": f"button({BTN_SOUTH})",
    "A Button": f"button({BTN_EAST})",
    "C Button R": "",
    "C Button L": "",
    "C Button D": "",
    "C Button U": "",
    "R Trig": f"button({BTN_TR})",
    "L Trig": f"button({BTN_TL})",
    "X Axis": f"axis({AXIS_LX}-,{AXIS_LX}+)",
    "Y Axis": f"axis({AXIS_LY}-,{AXIS_LY}+)",
}

# The mapping keys shared between default.cfg and leaf-autocfg.ini.
COMPARED_KEYS = (
    "AnalogDeadzone",
    "AnalogPeak",
    *EXPECTED_BINDINGS.keys(),
)

# Extra [Input-SDL-Control1] defaults baked into default.cfg.
EXPECTED_CONTROL1_DEFAULTS = {
    "mode": "2",
    "name": LEAF_PAD_NAME,
    "plugin": "5",
    "Select": f"button({BTN_SELECT})",
    "Hotkey": f"button({BTN_MODE})",
}


def parse_ini(text: str) -> dict[str, dict[str, str]]:
    sections: dict[str, dict[str, str]] = {}
    current = ""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            current = stripped[1:-1]
            sections.setdefault(current, {})
        elif "=" in stripped and not stripped.startswith(("#", ";")):
            key, _, value = stripped.partition("=")
            sections.setdefault(current, {})[key.strip()] = value.strip()
    return sections


def normalize(value: str) -> str:
    """default.cfg quotes its values and autoconfig profiles do not; an unset
    button is "" in one and empty in the other."""
    return value.strip().strip('"').strip()


def main() -> int:
    for path in (DEFAULT_CFG, LEAF_DEFAULTS, AUTOCFG):
        if not path.exists():
            print(f"error: missing {path}", file=sys.stderr)
            return 1

    default_sections = parse_ini(
        subprocess.run(
            ["awk", "-f", str(LEAF_DEFAULTS), str(DEFAULT_CFG)],
            check=True, capture_output=True, text=True,
        ).stdout
    )
    shipped = default_sections.get(DEFAULT_SECTION)
    if shipped is None:
        print(f"error: [{DEFAULT_SECTION}] not found in {DEFAULT_CFG}", file=sys.stderr)
        return 1
    autocfg = parse_ini(AUTOCFG.read_text(encoding="utf-8"))

    problems: list[str] = []

    extra_sections = [s for s in autocfg if s and s != LEAF_PAD_NAME]
    if extra_sections:
        problems.append(
            f"unexpected section(s) in {AUTOCFG.name}: {', '.join(extra_sections)}"
        )

    profile = autocfg.get(LEAF_PAD_NAME)
    if profile is None:
        print(f"error: [{LEAF_PAD_NAME}] not found in {AUTOCFG}", file=sys.stderr)
        return 1

    for key, expected in EXPECTED_BINDINGS.items():
        if key not in profile:
            problems.append(f"{key}: missing from [{LEAF_PAD_NAME}]")
            continue
        got = normalize(profile[key])
        if got != expected:
            problems.append(
                f"{key}: [{LEAF_PAD_NAME}] has {got!r}, leaf_gamepad.h expects {expected!r}"
            )

    for key in COMPARED_KEYS:
        if key not in shipped:
            problems.append(f"{key}: missing from [{DEFAULT_SECTION}]")
            continue
        if key not in profile:
            problems.append(f"{key}: missing from [{LEAF_PAD_NAME}]")
            continue
        want = normalize(shipped[key])
        got = normalize(profile[key])
        if want != got:
            problems.append(
                f"{key}: default.cfg has {want!r}, [{LEAF_PAD_NAME}] has {got!r}"
            )

    for key, expected in EXPECTED_CONTROL1_DEFAULTS.items():
        if key not in shipped:
            problems.append(f"{key}: missing from [{DEFAULT_SECTION}]")
            continue
        got = normalize(shipped[key])
        if got != expected:
            problems.append(
                f"{key}: [{DEFAULT_SECTION}] has {got!r}, expected {expected!r}"
            )

    for section in CONTROL_SECTIONS:
        sec = default_sections.get(section)
        if sec is None:
            problems.append(f"[{section}]: missing from {DEFAULT_CFG.name}")
            continue
        got = normalize(sec.get("mode", ""))
        if got != "2":
            problems.append(f"[{section}] mode: has {got!r}, expected '2'")

    if problems:
        print(
            "Leaf Gamepad autoconfig check failed:",
            file=sys.stderr,
        )
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        return 1

    print(f"leaf autoconfig matches leaf_gamepad.h and [{DEFAULT_SECTION}]: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

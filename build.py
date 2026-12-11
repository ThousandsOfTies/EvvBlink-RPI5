"""Resolve the Blink wiring against the pinned Raspberry Pi 5 board profile."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

from embedded_workbench.wiring import connected_endpoint, read_connections

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / ".evv"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def wiring():
    manifest = read(ROOT / "product.json")
    board = ROOT / manifest["components"]["board"]
    profile = read(board / read(board / "board.json")["profiles"][manifest["board_profile"]])
    if (profile["board"], profile["architecture"], profile["abi"]) != ("raspberry-pi-5", "aarch64", "gnu"):
        raise ValueError("Select the Raspberry Pi 5 AArch64 GNU profile")
    selected = [row for row in profile["gpio"] if row["device"] == manifest["hardware"]["gpio_device"]]
    if len(selected) != 1:
        raise ValueError("Product GPIO chip is missing from the board profile")
    chip, = selected
    connections = read_connections(ROOT / manifest["hardware"]["connections"], {"board", "button", "led", "r1"})
    line_pins = {str(pin): int(line) for line, pin in chip["line_pins"].items()}
    lines = {}
    for name, terminal in {"button": ("button", "1.l"), "led": ("r1", "2")}.items():
        peer = connected_endpoint(connections, terminal, name)
        if not peer or peer[0] != "board" or peer[1] not in line_pins:
            raise ValueError(f"{name} must be wired to a GPIO header pin in the selected board profile")
        lines[name] = line_pins[peer[1]]
    if lines["button"] == lines["led"]:
        raise ValueError("Button and LED must use different GPIO lines")
    return manifest, profile, chip, lines


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def verify():
    binary = OUTPUT / "blink"
    with binary.open("rb") as stream:
        header = stream.read(64)
    if not header.startswith(b"\x7fELF\x02\x01") or struct.unpack_from("<H", header, 18)[0] != 183:
        raise ValueError("Blink must be an AArch64 little-endian ELF")
    wanted = f"{digest(binary)}  blink\n"
    if (OUTPUT / "SHA256SUMS").read_text(encoding="ascii") != wanted:
        raise ValueError("Blink failed the SHA-256 check. Rebuild with evv product build.")
    return wanted.strip()


def build():
    manifest, profile, chip, lines = wiring()
    app = ROOT / manifest["components"]["application"]
    OUTPUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUTPUT) as stage:
        stage = Path(stage)
        (stage / "pins.h").write_text(
            "#pragma once\nnamespace pins {\n"
            f"constexpr int button = {lines['button']};\n"
            f"constexpr int led = {lines['led']};\n"
            f"constexpr char device[] = {json.dumps(chip['device'])};\n"
            f"constexpr char label[] = {json.dumps(chip['label'])};\n}}\n",
            encoding="utf-8",
        )
        subprocess.run([
            os.environ.get("CXX", profile["toolchain"]["cxx"]),
            "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror", "-static",
            "-pthread", "-I", str(app / "include"), "-I", str(stage),
            str(ROOT / "src/main.cpp"), "-o", str(stage / "blink"),
        ], check=True)
        with (stage / "gpio.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(("name", "chip", "line", "direction", "role", "active", "pull"))
            writer.writerow(("button", chip["device"], lines["button"], "input", "button", "low", "pull-up"))
            writer.writerow(("led", chip["device"], lines["led"], "output", "led", "high", ""))
        (stage / "SHA256SUMS").write_text(f"{digest(stage / 'blink')}  blink\n", encoding="ascii")
        for name in ("blink", "pins.h", "gpio.csv", "SHA256SUMS"):
            (stage / name).replace(OUTPUT / name)
    print(verify())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", choices=("build", "validate", "verify"), default="build")
    args = parser.parse_args()
    try:
        if args.action == "validate":
            _, _, chip, lines = wiring()
            print(f"{chip['device']} ({chip['label']}): {lines}")
        elif args.action == "verify":
            print(verify())
        else:
            build()
    except (OSError, ValueError, KeyError, struct.error, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Blink Product: {error}")

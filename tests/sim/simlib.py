"""Run firmware in the esp32sim emulator (https://github.com/mikroverk/esp32sim).

Every download is pinned by SHA-256 and kept in tests/sim/.cache (override: SIM_CACHE).
Console logs and screen captures go to tests/sim/out/. Python standard library only.
"""

import hashlib
import os
import platform
import shutil
import struct
import subprocess
import tarfile
import urllib.request
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CACHE = Path(os.environ.get("SIM_CACHE") or HERE / ".cache").resolve()
OUT = HERE / "out"

VERSION = "0.5.0"
RELEASE_URL = f"https://github.com/mikroverk/esp32sim/releases/download/v{VERSION}"
EMULATOR_SHA256 = {
    ("Darwin", "arm64"): ("macos-arm64", "9fe73c6cdfb1bbb704e43cdad1db73c786f6ec7e2a496249d8dc85a632a1a11a"),
    ("Linux", "x86_64"): ("linux-x86_64", "455e2b03bda5f6c7faadc00140fd5000e793d077e708c17e5140743554dbcf14"),
}

ROM_RELEASE = "20260528"
ROM_URL = (
    "https://github.com/espressif/esp-rom-elfs/releases/download/"
    f"{ROM_RELEASE}/esp-rom-elfs-{ROM_RELEASE}.tar.gz"
)
ROM_TARBALL_SHA256 = "caa463d3cbef2430a5a35847c1d9f2f152403b17a802050927ff60c8da54fe46"
ROMS = {
    "esp32": (
        "esp32_rev300_rom.elf",
        "920b70635440517866aab2230964a570d2cf2b676658d93c52fbac108c1cca31",
    ),
    "s3": (
        "esp32s3_rev0_rom.elf",
        "c0ce0f338d1de1bdc6efbef1591779a2a42c1ab7d759d3c6ae8ae63a7dd34cfd",
    ),
    "c3": (
        "esp32c3_rev3_rom.elf",
        "19ac22e08707df926fb0cf4c54795d4067b983fae8635f396ded173a6d78fc3c",
    ),
}


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(url, digest, name=None):
    """Download url into the cache once and refuse anything but the pinned bytes."""
    path = CACHE / (name or url.rsplit("/", 1)[1])
    if path.is_file() and sha256(path) == digest:
        return path
    CACHE.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "firmware-sim-tests"})
    with urllib.request.urlopen(request, timeout=120) as reply, open(part, "wb") as fh:
        shutil.copyfileobj(reply, fh)
    got = sha256(part)
    if got != digest:
        part.unlink()
        raise RuntimeError(f"{url}: SHA-256 is {got}, expected {digest}")
    part.replace(path)
    return path


def emulator():
    key = (platform.system(), platform.machine())
    if key not in EMULATOR_SHA256:
        raise RuntimeError(f"no pinned esp32sim build for {key}")
    target, digest = EMULATOR_SHA256[key]
    name = f"esp32sim-{VERSION}-{target}"
    archive = fetch(f"{RELEASE_URL}/{name}.tar.gz", digest)
    # The release's own checksum list must agree with the pin above.
    sums = CACHE / f"esp32sim-{VERSION}-SHA256SUMS.txt"
    if not sums.is_file():
        urllib.request.urlretrieve(f"{RELEASE_URL}/{sums.name}", sums)
    listed = {line.split()[1]: line.split()[0] for line in sums.read_text().splitlines() if line}
    if listed.get(archive.name) != digest:
        raise RuntimeError(f"{sums.name} does not list {archive.name} with the pinned SHA-256")
    binary = CACHE / name / "esp32sim"
    if not binary.is_file():
        with tarfile.open(archive) as tar:
            member = tar.extractfile(f"{name}/esp32sim")
            binary.parent.mkdir(parents=True, exist_ok=True)
            binary.write_bytes(member.read())
        binary.chmod(0o755)
    return binary


def rom(chip):
    name, digest = ROMS[chip]
    path = CACHE / "roms" / name
    if path.is_file() and sha256(path) == digest:
        return path
    archive = fetch(ROM_URL, ROM_TARBALL_SHA256)
    with tarfile.open(archive) as tar:
        member = next(m for m in tar.getmembers() if Path(m.name).name == name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(tar.extractfile(member).read())
    if sha256(path) != digest:
        raise RuntimeError(f"{name}: SHA-256 mismatch")
    return path


def run(name, chip, *args, seconds=20, timeout=600):
    """Boot from the mask ROM and return the console plus the emulator's report.

    The console is also written to out/<name>.log. `seconds` is emulated time.
    """
    OUT.mkdir(exist_ok=True)
    command = [
        str(emulator()), "--chip", chip, "--boot", "rom", "--rom", str(rom(chip)),
        "--max-seconds", str(seconds), "--no-dump", *map(str, args),
    ]
    done = subprocess.run(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, check=False
    )
    text = done.stdout.decode("utf-8", "replace").replace("\r", "")
    (OUT / f"{name}.log").write_text(text)
    return text


def firmware_output(log):
    """The console without the emulator's own [emu]/[script]/[irq] lines."""
    return "\n".join(
        line for line in log.splitlines() if not line.startswith(("[emu]", "[script]", "[irq]"))
    )


def png_pixels(path):
    """Decode an 8-bit RGB or RGBA PNG (what --tft-png writes) to (width, height, pixels)."""
    data = Path(path).read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path} is not a PNG")
    pos, idat, header = 8, b"", None
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos : pos + 8])
        body = data[pos + 8 : pos + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    width, height, depth, colour = header[:4]
    if depth != 8 or colour not in (2, 6):
        raise ValueError(f"{path}: unsupported PNG format {depth}/{colour}")
    bpp = 3 if colour == 2 else 4
    stride = width * bpp
    raw = zlib.decompress(idat)
    previous = bytearray(stride)
    pixels = []
    for y in range(height):
        start = y * (stride + 1)
        mode = raw[start]
        line = bytearray(raw[start + 1 : start + 1 + stride])
        for i in range(stride):
            left = line[i - bpp] if i >= bpp else 0
            up = previous[i]
            corner = previous[i - bpp] if i >= bpp else 0
            if mode == 1:
                line[i] = (line[i] + left) & 255
            elif mode == 2:
                line[i] = (line[i] + up) & 255
            elif mode == 3:
                line[i] = (line[i] + (left + up) // 2) & 255
            elif mode == 4:
                guess = left + up - corner
                best = min((left, up, corner), key=lambda v: abs(guess - v))
                line[i] = (line[i] + best) & 255
        previous = line
        pixels.extend(tuple(line[i : i + 3]) for i in range(0, stride, bpp))
    return width, height, pixels

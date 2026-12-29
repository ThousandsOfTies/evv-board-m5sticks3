#!/usr/bin/env python3
"""Headless Renode checks for the StickS3. No flashing, radio or WebPanel."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools/simulation"))
from renode.board import Board
from renode.soc.esp32s3.boot import CC, require, instruction, boot


def compile_probes(work, sdk):
    base = [CC + "gcc", "-nostdlib", "-mtext-section-literals"]
    subprocess.run(base + ["-Wl,-e,_start,-Ttext=0x40374000", str(HERE / "uart.S"),
                           "-o", "probe.elf"], cwd=work, check=True)
    headers = [sdk / "include" / module / "esp32s3/include"
               for module in ("soc", "hal", "esp_rom", "xtensa")]
    headers += [sdk / "include" / module / "include" for module in (
        "hal", "soc", "esp_common", "esp_rom", "esp_hw_support", "esp_system",
        "xtensa", "esp32s3", "log", "newlib", "hal/platform_port")]
    headers.append(sdk / "qio_opi/include")
    subprocess.run(base + ["-Os", "-Wall", "-include", "sdkconfig.h", "-DENTRY=exercise"]
                   + ["-I" + str(path) for path in headers]
                   + ["-Wl,-e,_start,-Ttext=0x40370800,-Tdata=0x3fc88000",
                      "-T", str(sdk / "ld/esp32s3.peripherals.ld"),
                      str(HERE / "handoff.S"), str(HERE / "buttons.c"),
                      "-o", "exercise.elf"], cwd=work, check=True)


def run(work, renode, name, steps, timeout=45):
    script = work / (name + ".resc")
    uart = work / (name + ".uart")
    dest = uart.as_posix().replace(" ", "\\ ")
    script.write_text("\n".join([
        'mach create "sticks3"', "machine LoadPlatformDescription @soc.repl",
        f"uart0 CreateFileBackend @{dest} true", *steps, "cpu PC", "quit", ""
    ]), encoding="utf-8")
    log = work / (name + ".log")
    deadline = time.monotonic() + timeout
    stopped = None
    with log.open("wb") as output, log.open("rb") as reader:
        with subprocess.Popen([renode, "--disable-gui", "--plain", "--console",
                               "-e", f"include @{script.name}"], cwd=work,
                              stdin=subprocess.PIPE, stdout=output,
                              stderr=subprocess.STDOUT,
                              env=dict(__import__("os").environ, EVV_BOARD_CONFIG=str(work / "board_config.json"))) as proc:
            try:
                proc.stdin.write(b"quit\n")
                proc.stdin.close()
                while proc.poll() is None:
                    time.sleep(0.1)
                    chunk = reader.read(1024 * 1024)
                    if b"CPU abort" in chunk or b"machine has aborted" in chunk:
                        stopped = "CPU abort"
                    elif reader.tell() > 8 * 1024 * 1024:
                        stopped = "log limit"
                    elif time.monotonic() >= deadline:
                        stopped = "timeout"
                    if stopped:
                        proc.terminate()
                        break
                proc.wait(timeout=2)
            finally:
                if proc.poll() is None:
                    proc.kill()
    text = log.read_text(errors="replace").replace("\r", "")
    require("error executing command" not in text and "Error E" not in text,
            f"Renode monitor error, see {log}")
    require(stopped == "CPU abort" or (not stopped and proc.returncode == 0),
            f"{name}: {stopped or proc.returncode}, see {log}")
    return text, uart.read_bytes().replace(b"\r", b"") if uart.exists() else b""


def peripherals(work, renode):
    text, uart = run(work, renode, "uart", ["sysbus LoadELF @probe.elf", "cpu Step 12"])
    require(uart == b"S3\n" and "[ERROR]" not in text, "ELF/UART mismatch")
    print("PASS  Xtensa ELF -> UART0: S3")
    steps = ["sysbus LoadELF @exercise.elf"]
    for pins in (0x1800, 0x1000, 0x0800, 0, 0x1800):
        steps += [f"sysbus WriteDoubleWord 0x6000403c {pins:#x}", 'emulation RunFor "0.0001"']
    text, uart = run(work, renode, "buttons", steps)
    require(uart == b"0\n1\n2\n3\n0\n", "GPIO input sequence mismatch")
    print("PASS  GPIO A/B -> UART0: 0 1 2 3 0")
    colors = ["00000000", "f8000000", "0000001f", "f800001f", "00000000"]
    frames = [f"{int(i not in (0, 4))} {rgb}" for i, rgb in enumerate(colors)]
    expected = ["0 11", "0 3a", "1 55", "0 29"]
    for rgb in colors:
        expected += ["0 2a", "1 00340035", "0 2b", "1 00280028", "0 2c", "1 " + rgb]
    require("EVV INVALID" not in text and "[ERROR]" not in text, "I/O model error")
    require(re.findall(r"EVV SPI ([01] [0-9a-f]+)", text) == expected, "SPI2 mismatch")
    require(re.findall(r"EVV LCD ([01] [0-9a-f]+)", text) == frames, "BL/LCD mismatch")
    print("PASS  SPI2: 34 transfers; ST7789 RGB565 + BL: 5 states")


def flash(work, args, board):
    steps, images = boot(work, args, board)
    loader = images["bootloader.bin"]
    steps.append('emulation RunFor "3.0"')
    text, uart = run(work, args.renode, "flash", steps, timeout=90)
    hits = list(dict.fromkeys(re.findall(r"EVV HIT (\w+)", text)))
    print("Reached:", ", ".join(hits) or "none")
    require(b"SPI_FAST_FLASH_BOOT" in uart and b"comparison failed" not in uart,
            "ROM boot failed; see flash.uart")
    require("EVV ROM SHA256 " + loader[-32:].hex() in text and "bootloader" in hits,
            "ROM did not validate and enter the bootloader")
    for line in text.splitlines():
        if "CPU abort" in line:
            print(line)
            match = re.search(r"PC=(0x[0-9a-fA-F]+)", line)
            if match:
                pc = int(match[1], 16)
                for name in ("bootloader.bin", "firmware.bin"):
                    code = instruction(images[name], pc)
                    if code:
                        print(f"{name} at {pc:#x}: {code.hex(' ')}")
    # Without symbols, even reaching the application entry is not a setup/loop test.
    if not all(k in hits for k in ("call_start_cpu0", "call_start_cpu1", "vTaskStartScheduler",
                                    "app_main", "_Z5setupv", "_Z4loopv")):
        print("INCOMPLETE  No proof of Arduino setup + loop")
        return 2
    require(not any(msg in text for msg in ("[ERROR]", "EVV INVALID", "CPU abort", "EVV SPI INCOMPLETE",
                                               "EVV SPI OVERFLOW", "EVV HIT panic_abort", "EVV HIT esp_restart")),
            "Peripheral or firmware error during boot")
    require(text.count("EVV HIT _Z4loopv") > 1, "Arduino loop did not repeat")
    print("PASS  Arduino setup + loop reached (UI, radio and physical checks excluded)")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renode", default="renode", help="Renode executable on PATH or full path")
    parser.add_argument("--output", type=Path, help="Parent directory for a new run directory")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--sdk", type=Path, help="Arduino-ESP32 tools/sdk/esp32s3")
    group.add_argument("--probes", type=Path, help="Reuse probe.elf and exercise.elf from a prior run")
    parser.add_argument("--images", type=Path, help="8 MiB Arduino ESP32-S3 flash bundle")
    parser.add_argument("--rom", type=Path, help="Espressif esp32s3_rev0_rom.bin")
    parser.add_argument("--elf", type=Path, help="Matching firmware.elf for additional PC probes")
    parser.add_argument("--sample-rate", type=int, default=24000, help="I2S stereo frames/sec")
    args = parser.parse_args()
    if not (args.sdk or args.probes or args.images):
        parser.error("select --sdk, --probes or --images")
    if bool(args.images) != bool(args.rom) or (args.elf and not args.images):
        parser.error("use --images and --rom together, optionally with --elf")
    args.renode = shutil.which(args.renode)
    require(args.renode, "Renode not found")
    args.renode = str(Path(args.renode).resolve())
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="sticks3-", dir=args.output)).resolve()
    print("Run directory:", work, flush=True)
    board = Board(HERE.parents[1])
    board.prepare(work, args.sample_rate)
    if args.sdk:
        compile_probes(work, args.sdk.resolve())
    if args.probes:
        for name in ("probe.elf", "exercise.elf"):
            shutil.copyfile(args.probes / name, work / name)
    if args.probes or args.sdk:
        peripherals(work, args.renode)
    return flash(work, args, board) if args.images else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"ERROR  {exc}")

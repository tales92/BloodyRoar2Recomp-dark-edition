#!/usr/bin/env python3
"""Prepare Bloody Roar II from BIN/CUE/ISO/CHD and optionally run codegen.

The PSXRecomp runtime mounts ISO and CHD directly. The project's framework
preparation script already converts cooked ISO images, but it does not decode
CHD containers. For CHD input this helper uses MAME's chdman to extract a
temporary CUE/track set, then hands that set to the existing prepare_disc.py.

This keeps the PSXRecomp submodule pinned and avoids duplicating its disc
normalization logic in the game repository.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK_PREP = ROOT / "psxrecomp" / "tools" / "prepare_disc.py"
FRAMEWORK_CLI = ROOT / "psxrecomp" / "psxrecomp_cli.py"


def run_logged(command: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    print("+ " + subprocess.list2cmdline(command), flush=True)
    result = subprocess.run(
        command,
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.stdout:
        print(result.stdout, end="" if result.stdout.endswith("\n") else "\n")
    return result


def resolve_input(path: str) -> Path:
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise SystemExit(f"Disc image not found: {source}")
    if source.suffix.lower() not in {".bin", ".cue", ".iso", ".chd"}:
        raise SystemExit(
            f"Unsupported input: {source.suffix or '(no extension)'}. "
            "Use .bin, .cue, .iso or .chd."
        )
    return source


def resolve_chdman(explicit: Optional[str]) -> str:
    if explicit:
        candidate = Path(explicit).expanduser()
        if candidate.is_file():
            return str(candidate.resolve())
        found = shutil.which(explicit)
        if found:
            return found
        raise SystemExit(f"chdman executable not found: {explicit}")

    found = shutil.which("chdman") or shutil.which("chdman.exe")
    if found:
        return found

    raise SystemExit(
        "CHD preparation requires MAME's chdman. Install chdman and add its "
        "folder to PATH, or pass --chdman C:\\path\\to\\chdman.exe. "
        "Direct CHD mounting in an already-built game does not need this step."
    )


def parse_result_cue(output: str) -> Path:
    marker = "RESULT_CUE="
    for line in output.splitlines():
        if line.startswith(marker):
            cue = Path(line[len(marker):].strip()).expanduser()
            if cue.is_file():
                return cue.resolve()
    raise RuntimeError(
        "The framework preparation tool did not return an existing RESULT_CUE."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="source .bin, .cue, .iso or .chd")
    parser.add_argument(
        "--config",
        default="game.toml",
        help="regional game config (game.toml, game_us.toml or game_japan.toml)",
    )
    parser.add_argument(
        "--project-root",
        default=str(ROOT),
        help="game repository root (default: this repository)",
    )
    parser.add_argument(
        "--chdman",
        default="",
        help="explicit path to chdman/chdman.exe (otherwise searched on PATH)",
    )
    parser.add_argument(
        "--skip-hash-check",
        action="store_true",
        help="skip configured source-image digest checks during preparation",
    )
    parser.add_argument(
        "--generate",
        action="store_true",
        help="run psxrecomp_cli.py generate after the image is prepared",
    )
    args = parser.parse_args()

    source = resolve_input(args.source)
    project_root = Path(args.project_root).expanduser().resolve()
    config = Path(args.config).expanduser()
    if not config.is_absolute():
        config = project_root / config
    config = config.resolve()
    if not config.is_file():
        raise SystemExit(f"Game config not found: {config}")
    if not FRAMEWORK_PREP.is_file() or not FRAMEWORK_CLI.is_file():
        raise SystemExit(
            "PSXRecomp submodule is missing. Run: "
            "git submodule update --init --recursive"
        )

    # A BIN with a sibling CUE should use the CUE so the TOC/audio tracks survive.
    prep_source = source
    if source.suffix.lower() == ".bin":
        sibling_cue = source.with_suffix(".cue")
        if sibling_cue.is_file():
            prep_source = sibling_cue
            print(f"Found companion CUE; preserving its track layout: {sibling_cue}")

    auto_skip_hash = source.suffix.lower() in {".iso", ".chd"}
    skip_hash = args.skip_hash_check or auto_skip_hash

    with tempfile.TemporaryDirectory(prefix="br2-chd-") as temp_name:
        temp_dir = Path(temp_name)
        if source.suffix.lower() == ".chd":
            chdman = resolve_chdman(args.chdman or None)
            extracted_cue = temp_dir / (source.stem + ".cue")
            print(f"Extracting CHD with: {chdman}")
            extract = run_logged(
                [
                    chdman,
                    "extractcd",
                    "-i",
                    str(source),
                    "-o",
                    str(extracted_cue),
                ],
                cwd=temp_dir,
            )
            if extract.returncode != 0:
                return extract.returncode
            if not extracted_cue.is_file():
                raise SystemExit(
                    "chdman finished without creating the expected CUE: "
                    f"{extracted_cue}"
                )
            prep_source = extracted_cue

        command = [
            sys.executable,
            str(FRAMEWORK_PREP),
            "--config",
            str(config),
            "--project-root",
            str(project_root),
        ]
        if skip_hash:
            command.append("--skip-hash-check")
        command.append(str(prep_source))

        prepared = run_logged(command, cwd=project_root)
        if prepared.returncode != 0:
            return prepared.returncode
        cue = parse_result_cue(prepared.stdout or "")

    # Repair the receipt's source pointer after temporary CHD extraction.
    if source.suffix.lower() == ".chd":
        receipt_path = cue.with_suffix(".disc-receipt.json")
        if receipt_path.is_file():
            try:
                receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
                receipt["source_image"] = str(source)
                receipt["source_format"] = "chd"
                data_track = receipt.get("source_data_track")
                if isinstance(data_track, dict):
                    data_track["container_image"] = str(source)
                    data_track.pop("path", None)
                receipt_path.write_text(
                    json.dumps(receipt, indent=2) + "\n", encoding="utf-8"
                )
            except (OSError, ValueError) as exc:
                print(f"Warning: could not update disc receipt: {exc}", file=sys.stderr)

    print(f"Prepared disc: {cue}")
    if not args.generate:
        print(
            "Next: run psxrecomp/psxrecomp_cli.py generate with this CUE, "
            "or repeat this command with --generate."
        )
        return 0

    generate = [
        sys.executable,
        str(FRAMEWORK_CLI),
        "generate",
        "--config",
        str(config),
        "--project-root",
        str(project_root),
        "--disc",
        str(cue),
    ]
    # ISO-to-MODE2 reconstruction changes the raw image digest; CHD extraction
    # can also vary by the dump's sector representation. Preparation already
    # validated the filesystem and PS-X EXE, so use its bootable working CUE.
    if skip_hash:
        generate.append("--skip-hash-check")

    built = run_logged(generate, cwd=project_root)
    return built.returncode


if __name__ == "__main__":
    raise SystemExit(main())

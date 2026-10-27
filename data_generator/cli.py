"""Command line of the synthetic data generator.

    python -m data_generator.cli generate              all sources plus ground truth
    python -m data_generator.cli generate --source tariffs
    python -m data_generator.cli verify                files on disk = expected manifest?
    python -m data_generator.cli update-manifest       after a deliberate change

Output goes only to data/raw/synthetic/ and data/ground_truth/ (both git-ignored).
"generate" without --source first empties these two folders; nothing else is touched.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path

from data_generator.common import PROJECT_ROOT, load_config
from data_generator.manifest import (
    MANIFEST_FILE,
    build_manifest,
    load_manifest,
    manifest_bytes,
)
from data_generator.world import SOURCES, World, build_world


def all_files(world: World) -> dict[str, bytes]:
    """Every generated file keyed by its path relative to the project root."""
    raw_dir = world.cfg["output"]["raw_dir"]
    gt_dir = world.cfg["output"]["ground_truth_dir"]
    files = {}
    for source in SOURCES:
        for path, data in world.raw[source].files.items():
            files[f"{raw_dir}/{path}"] = data
    for path, data in world.ground_truth.files.items():
        files[f"{gt_dir}/{path.removeprefix('ground_truth/')}"] = data
    return files


def write_files(files: dict[str, bytes], root: Path) -> None:
    for rel, data in sorted(files.items()):
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def generate(source: str | None, root: Path = PROJECT_ROOT) -> dict[str, bytes]:
    cfg = load_config()
    world = build_world(cfg)
    files = all_files(world)
    if source is None:
        for folder in (cfg["output"]["raw_dir"], cfg["output"]["ground_truth_dir"]):
            target = root / folder
            if target.exists():
                shutil.rmtree(target)
        selected = files
    else:
        prefix = (
            cfg["output"]["ground_truth_dir"]
            if source == "ground_truth"
            else f"{cfg['output']['raw_dir']}/{source}"
        ) + "/"
        selected = {p: d for p, d in files.items() if p.startswith(prefix)}
    write_files(selected, root)
    return selected


def verify(root: Path = PROJECT_ROOT) -> list[str]:
    """Compare the files on disk with the expected manifest; return the problems."""
    from data_generator.common import sha256_hex

    expected = load_manifest()["files"]
    problems = []
    for rel, info in expected.items():
        path = root / rel
        if not path.is_file():
            problems.append(f"missing: {rel}")
        elif sha256_hex(path.read_bytes()) != info["sha256"]:
            problems.append(f"different: {rel}")
    cfg = load_config()
    for folder in (cfg["output"]["raw_dir"], cfg["output"]["ground_truth_dir"]):
        for path in sorted((root / folder).rglob("*")):
            rel = path.relative_to(root).as_posix()
            if path.is_file() and rel not in expected:
                problems.append(f"unexpected: {rel}")
    return problems


def update_manifest() -> dict:
    cfg = load_config()
    world = build_world(cfg)
    manifest = build_manifest(all_files(world), cfg, world.ref.postcode_file_hash)
    MANIFEST_FILE.write_bytes(manifest_bytes(manifest))
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m data_generator.cli", description="Synthetic data generator (phase 5)"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="generate all sources or one source")
    gen.add_argument("--source", choices=[*SOURCES, "ground_truth"])
    sub.add_parser("verify", help="check the generated files against the expected manifest")
    sub.add_parser("update-manifest", help="rewrite data_generator/expected_manifest.json")
    args = parser.parse_args(argv)

    started = time.perf_counter()
    if args.command == "generate":
        files = generate(args.source)
        size = sum(len(d) for d in files.values())
        print(
            f"Wrote {len(files)} files ({size / 1_000_000:.1f} MB) "
            f"in {time.perf_counter() - started:.1f} s"
        )
        return 0
    if args.command == "verify":
        problems = verify()
        for p in problems:
            print(p)
        print(
            "OK: all files match the expected manifest"
            if not problems
            else f"{len(problems)} problem(s)"
        )
        return 1 if problems else 0
    manifest = update_manifest()
    print(
        f"Manifest written: {manifest['file_count']} files in {time.perf_counter() - started:.1f} s"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

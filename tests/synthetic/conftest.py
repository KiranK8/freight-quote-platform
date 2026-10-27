"""Fixtures for the synthetic data generator tests (marker "db").

The generator reads postcodes and rules from the database, so these tests need it
running. The whole synthetic company is built once per test session, in memory.
"""

import csv
import io

import pytest

from common.db import DatabaseUnavailable
from data_generator.cli import all_files
from data_generator.common import load_config
from data_generator.world import World, build_world


@pytest.fixture(scope="session")
def world() -> World:
    try:
        return build_world(load_config())
    except DatabaseUnavailable as exc:
        pytest.skip(f"Database not reachable, start it with 'docker compose up -d'. {exc}")


@pytest.fixture(scope="session")
def files(world: World) -> dict[str, bytes]:
    """Every generated file: path relative to the project root -> bytes."""
    return all_files(world)


@pytest.fixture(scope="session")
def raw(world: World) -> dict[str, bytes]:
    """Source files only: path relative to data/raw/synthetic/ -> bytes."""
    return {p: d for source in world.raw.values() for p, d in source.files.items()}


@pytest.fixture(scope="session")
def gt(world: World) -> dict[str, list[dict[str, str]]]:
    """Ground truth tables: file name -> rows as dicts."""
    return {
        path.removeprefix("ground_truth/"): list(csv.DictReader(io.StringIO(data.decode("utf-8"))))
        for path, data in world.ground_truth.files.items()
    }

"""Mutation check as a test (marker "acceptance"): every broken rule is noticed by at least
one acceptance case (tests/acceptance/mutations.py). Takes about two minutes."""

import pytest

from common.db import DatabaseUnavailable, connect
from tests.acceptance import mutations

pytestmark = pytest.mark.acceptance


@pytest.mark.parametrize("mutation", mutations.MUTATIONS, ids=lambda m: m.name)
def test_mutation_is_caught(mutation):
    try:
        connect(autocommit=True).close()
    except DatabaseUnavailable as exc:
        pytest.skip(str(exc).splitlines()[0])
    assert mutations.run_mutation(mutation), f"no acceptance case notices: {mutation.name}"

"""Every prior-work claim on a generator card carries a verbatim quote from a saved source
(CLAUDE.md hard rule). Sources were saved with fetch_source and copied to docs/sources/."""
from pathlib import Path

import pytest

from vtf.agents.tools import quote_check
from vtf.generators.registry import REGISTRY

SOURCES = Path(__file__).resolve().parents[1] / "docs" / "sources"
CLAIMS = [(name, pw) for name, cls in REGISTRY.items()
          for pw in getattr(cls, "meta", {}).get("prior_work", [])]


@pytest.mark.parametrize("name,claim", CLAIMS, ids=[f"{n}-{c['source']}" for n, c in CLAIMS])
def test_quote_is_verbatim_in_saved_source(name, claim):
    path = SOURCES / f"{claim['source']}.txt"
    assert path.exists(), f"{name}: source {claim['source']} was never saved"
    assert quote_check(str(path), [claim["quote"]])[claim["quote"]], \
        f"{name}: quote not found in {path.name}"
    assert "—" not in claim["quote"] and "—" not in claim.get("used_for", "")

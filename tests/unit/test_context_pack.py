import ast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ukemi.domain.context_pack import (
    PackTooSmallError,
    SourceFile,
    assemble,
    signatures_only,
    wrap,
)

SOURCE = '''"""Refunds."""
import os
from decimal import Decimal

LIMIT: int = 3
SECRET_FORMULA = 42


@decorated
def refund(amount: Decimal, *, partial: bool = False) -> Decimal:
    """Refund an amount."""
    total = amount * 2
    return total


class Ledger:
    """A ledger."""

    rate: float = 0.5

    def add(self, x):
        return x + 1

    class Inner:
        def deep(self):
            pass
'''


def test_signatures_keep_the_interface_and_drop_bodies():
    out = signatures_only(SOURCE)
    ast.parse(out)
    for kept in (
        '"""Refunds."""',
        "import os",
        "LIMIT: int",
        "@decorated",
        "def refund(amount: Decimal, *, partial: bool=False) -> Decimal:",
        "'Refund an amount.'",
        "class Ledger:",
        "rate: float",
        "def add(self, x):",
        "class Inner:",
        "def deep(self):",
    ):
        assert kept.replace("'", '"') in out.replace("'", '"'), kept
    for dropped in ("total = amount * 2", "return x + 1", "SECRET_FORMULA", "0.5"):
        assert dropped not in out


def test_broken_source_has_no_signatures():
    assert signatures_only("def (:") == ""


def test_priority_order_and_what_does_not_fit():
    target = SourceFile("src/a.py", "x = 1\n")
    tests = [
        SourceFile("tests/test_a.py", "def test_x(): pass\n"),
        SourceFile("tests/test_big.py", "y" * 500),
    ]
    neighbours = [SourceFile("src/b.py", "def b():\n    return 2\n")]
    readme = SourceFile("README.md", "R" * 5000)
    pack = assemble(target, tests, neighbours, readme, ["src/a.py", "src/b.py"], limit=2900)
    assert pack.included == (
        "src/a.py",
        "tests/test_a.py",
        "tests/test_big.py",
        "src/b.py",
        "README.md",
    )
    assert pack.text.index("Module under study") < pack.text.index("Covering test")
    assert pack.text.index("Covering test") < pack.text.index("Signatures")
    assert "R" * 2000 in pack.text
    assert "R" * 2001 not in pack.text
    small = assemble(target, tests, neighbours, None, [], limit=300)
    assert small.included == ("src/a.py", "tests/test_a.py", "src/b.py")
    assert small.omitted == ("tests/test_big.py",)


def test_the_path_list_is_cut_when_the_pack_is_full():
    target = SourceFile("src/a.py", "x = 1\n")
    paths = [f"src/module_{i:03d}.py" for i in range(200)]
    pack = assemble(target, [], [], None, paths, limit=600)
    assert "src/module_000.py" in pack.text
    assert "..." in pack.text
    assert len(pack.text) <= 600


def test_a_target_too_large_is_refused():
    with pytest.raises(PackTooSmallError):
        assemble(SourceFile("src/a.py", "x" * 100), [], [], None, [], limit=50)


@given(
    st.lists(st.text(alphabet="abc/._", min_size=1, max_size=30), max_size=50),
    st.integers(200, 3000),
)
def test_packs_never_exceed_the_limit(paths, limit):
    pack = assemble(SourceFile("src/a.py", "x = 1\n"), [], [], None, paths, limit=limit)
    assert len(pack.text) <= limit


def test_wrap_uses_an_unguessable_nonce():
    pack = assemble(SourceFile("src/a.py", "x = 1\n"), [], [], None, [])
    nonce = "0123456789abcdef0123"
    wrapped = wrap(pack, nonce)
    assert wrapped.startswith(f'<repository_content nonce="{nonce}">')
    assert wrapped.endswith(f'</repository_content nonce="{nonce}">')
    with pytest.raises(ValueError, match="16"):
        wrap(pack, "short")
    with pytest.raises(ValueError, match="appears"):
        wrap(assemble(SourceFile("src/a.py", nonce), [], [], None, []), nonce)

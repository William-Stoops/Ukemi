from datetime import UTC, datetime

import pytest

from tests.fakes import ScriptedScanner
from ukemi.application.analyze import Analysis
from ukemi.application.context import BuildContextPack
from ukemi.config import parse_config
from ukemi.domain.errors import GenerationFailedError, SecurityViolationError
from ukemi.domain.models import RepoSnapshot, TestInventory
from ukemi.ports.scanner import SecretFinding
from ukemi.ports.tests import FileCoverage, PreparedEnvironment

RECIPIENT = "age1jczdyyerzrcnwqrht3lwprgu9nj2h2q5ce27w7wy3yj75vwhmstq54v365"
CONFIG = parse_config(f"""
version: 1
python: "3.12"
install: pip install -e .
sources: [src]
exclude: ["src/pkg/legacy/**"]
exercise_repository: local/x
seal: {{public_key: "{RECIPIENT}"}}
ai: {{provider: anthropic, model: m, price_eur_per_mtok: {{input: 3, output: 15}}}}
""")
NONCE = "a1b2c3d4e5f6a7b8c9d0"
FILES = {
    "src/pkg/mod.py": "from pkg import dep\n\ndef f(x):\n    return dep.g(x) + 1\n",
    "src/pkg/dep.py": 'def g(x):\n    """Double it."""\n    return x * 2\n',
    "src/pkg/user.py": "from pkg import mod\n\ndef h():\n    return mod.f(1)\n",
    "src/pkg/legacy/old.py": "def legacy_internal_name():\n    return 'LEGACY_CANARY'\n",
    "tests/test_mod.py": "def test_f():\n    assert True\n",
    "tests/test_other.py": "def test_o():\n    assert True\n",
    "README.md": "# Shop\n\nA shop.\n",
    ".env": "TOKEN=nope\n",
}


def analysis(tmp_path, imports=None, mod_text=None):
    for path, text in FILES.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text)
    if mod_text is not None:
        (tmp_path / "src/pkg/mod.py").write_text(mod_text)
    coverage = {
        "src/pkg/mod.py": FileCoverage(
            2, frozenset({3, 4}), {4: frozenset({"tests/test_mod.py::test_f"})}
        )
    }
    return Analysis(
        snapshot=RepoSnapshot("a/b", "c" * 40, datetime(2026, 12, 1, tzinfo=UTC), "3.12.8"),
        inventory=TestInventory(("tests/test_mod.py::test_f",), 1.0, frozenset(), frozenset()),
        profiles=(),
        seed="a/b:2026-W51:0",
        chosen=None,
        coverage=coverage,
        tree=tmp_path,
        tracked_files=tuple(sorted(FILES)),
        environment=PreparedEnvironment(tmp_path, "3.12.8", ()),
        created_at=datetime(2026, 12, 1, tzinfo=UTC),
        imports=imports
        if imports is not None
        else {
            "src/pkg/mod.py": frozenset({"src/pkg/dep.py", "src/pkg/legacy/old.py"}),
            "src/pkg/user.py": frozenset({"src/pkg/mod.py"}),
        },
    )


def test_pack_holds_module_tests_and_neighbours_but_never_excluded_paths(tmp_path):
    scanner = ScriptedScanner()
    pack, wrapped = BuildContextPack(scanner).execute(
        analysis(tmp_path), CONFIG, "src/pkg/mod.py", NONCE
    )
    assert pack.included == (
        "src/pkg/mod.py",
        "tests/test_mod.py",
        "src/pkg/dep.py",
        "src/pkg/user.py",
        "README.md",
    )
    assert '"""Double it."""' in pack.text or "'Double it.'" in pack.text
    assert "return x * 2" not in pack.text
    for hidden in ("legacy", "LEGACY_CANARY", ".env", "TOKEN"):
        assert hidden not in pack.text
    assert NONCE in wrapped
    assert scanner.scanned == ["<text>"]


def test_a_secret_in_the_pack_stops_everything(tmp_path):
    scanner = ScriptedScanner((SecretFinding("", 3, "generic-api-key"),))
    with pytest.raises(SecurityViolationError, match="generic-api-key"):
        BuildContextPack(scanner).execute(analysis(tmp_path), CONFIG, "src/pkg/mod.py", NONCE)


def test_a_module_too_large_for_the_pack_fails_generation(tmp_path):
    big = analysis(tmp_path, mod_text="x = 1\n" * 15_000)
    with pytest.raises(GenerationFailedError, match="build_context"):
        BuildContextPack(ScriptedScanner()).execute(big, CONFIG, "src/pkg/mod.py", NONCE)

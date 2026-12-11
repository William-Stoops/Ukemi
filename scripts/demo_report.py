"""Write the report of a synthetic trading desk, close to the mockups (report-design.md, 10).

    uv run python scripts/demo_report.py OUT.html [--keep DIR]

The script builds, in a temporary folder, a git repository named `desk` with a year of history
by fictitious people (`alice@example.com`...), AI agent commits, fixes and a revert, a team file
that lacks the two main authors of `routing`, and made-up drill results. Every date is fixed, so
the page is the same on every run. No real person's name appears.
"""

from __future__ import annotations

import argparse
import shutil
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ukemi import __version__
from ukemi.adapters._process import run_command
from ukemi.adapters.git_history import GitHistory
from ukemi.application.report import BuildReport, ReportRequest, ReportSettings
from ukemi.application.report_page import render_page
from ukemi.domain.measurement import Attempt
from ukemi.domain.team import parse_team

NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)
AGENT = "Co-authored-by: Claude <noreply@anthropic.com>"
PEOPLE = ("alice", "bob", "carol", "dan", "erin", "frank", "gina", "hugo")
TEAM = ("alice", "bob", "carol", "frank", "gina", "hugo")  # dan and erin wrote routing, then left
CRITICAL = ("routing", "payments", "ledger", "auth", "marketdata")
ROUTING_LEFT = 5  # months ago, when the two main authors of routing left
FIX_MONTHS = 3  # fixes land on routing and payments in the last three months


@dataclass(frozen=True, slots=True)
class Package:
    """A package of the desk: its files, who wrote it, and what each of its files imports."""

    files: tuple[str, ...]
    authors: tuple[str, ...]
    imports: tuple[str, ...]


PACKAGES = {
    "shared": Package(("util", "ids"), ("alice",), ()),
    "marketdata": Package(
        ("feeds", "quotes"), ("gina", "hugo"), ("import kafka", "from desk.shared import util")
    ),
    "risk": Package(
        ("limits", "checks"),
        ("frank",),
        ("from desk.marketdata import quotes", "from desk.shared import util"),
    ),
    "ledger": Package(
        ("entries", "balances"), ("bob",), ("import psycopg", "from desk.shared import util")
    ),
    "routing": Package(
        ("orders", "venues", "fills", "smart_router", "throttles", "reconnect", "books"),
        ("dan", "erin"),
        (
            "import quickfix",
            "from desk.risk import limits",
            "from desk.marketdata import quotes",
            "from desk.ledger import entries",
            "from desk.shared import util",
        ),
    ),
    "payments": Package(
        ("charges", "refunds"),
        ("alice", "carol"),
        ("import stripe", "from desk.ledger import entries", "from desk.shared import ids"),
    ),
    "auth": Package(("tokens", "sessions"), ("carol", "frank"), ("from desk.shared import ids",)),
    "backoffice": Package(
        ("admin",), ("hugo",), ("from desk.ledger import balances", "from desk.shared import util")
    ),
    "reporting": Package(
        ("daily",), ("erin",), ("from desk.ledger import balances", "from desk.shared import util")
    ),
    "notifications": Package(
        ("email",), ("gina",), ("import smtplib", "from desk.shared import util")
    ),
}
ROUTES = """from fastapi import APIRouter

from desk.auth import tokens
from desk.payments import charges
from desk.routing import orders
from desk.shared import ids

router = APIRouter()


@router.post("/orders")
def place_order(request):
    tokens.check(request)
    return orders.place(ids.new(), request)


@router.post("/charges")
def charge(request):
    tokens.check(request)
    return charges.create(ids.new(), request)
"""
DRILLS = (  # the area, its module, the exercise, people p0... who took it, passes, days ago
    ("routing", "reconnect", "Stale prices after a reconnect", 4, 0, 79),
    ("routing", "fills", "Partial fills rounded twice", 2, 0, 26),
    ("ledger", "entries", "Entries posted twice on a retry", 3, 1, 58),
    ("auth", "tokens", "Expired tokens accepted for one minute", 6, 2, 46),
    ("payments", "refunds", "Partial refunds rounded twice", 6, 5, 34),
    ("backoffice", "admin", "Admin export misses the last day", 5, 3, 22),
)


class Desk:
    """The repository, written commit by commit at fixed dates."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.functions: dict[str, int] = {}

    def git(self, *args: str, when: datetime | None = None) -> None:
        stamp = (when or NOW).isoformat()
        env = {"GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}
        result = run_command(["git", *args], cwd=self.root, env=env, timeout_s=60)
        if result.returncode != 0:
            raise RuntimeError(f"git {args[0]} failed: {result.stderr}")

    def module(self, package: str, name: str) -> Path:
        return self.root / "src" / "desk" / package / f"{name}.py"

    def write(self, package: str, name: str, lines: int) -> None:
        """Add a function of ``lines`` lines to a module, creating it with its imports."""
        path = self.module(package, name)
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            (path.parent / "__init__.py").touch()
            header = "\n".join(PACKAGES[package].imports)
            path.write_text(f'"""The {name.replace("_", " ")} of {package}."""\n\n{header}\n')
        number = self.functions.get(str(path), 0) + 1
        self.functions[str(path)] = number
        body = "".join(f"    step_{i} = value + {i}\n" for i in range(lines))
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"\n\ndef {name}_{number}(value):\n{body}    return value\n")

    def commit(self, who: str, when: datetime, subject: str, *, agent: bool = False) -> None:
        self.git("add", "--all")
        message = ("-m", subject, "-m", AGENT) if agent else ("-m", subject)
        author = f"--author={who.capitalize()} <{who}@example.com>"
        self.git("commit", "-q", author, *message, when=when)


def build(root: Path) -> None:
    """Write a year of history: packages created, changed by their authors, fixed, reverted."""
    desk = Desk(root)
    desk.git("init", "-q", "--initial-branch=main")
    desk.git("config", "user.email", "demo@example.com")
    desk.git("config", "user.name", "Demo")
    (root / "pyproject.toml").write_text('[project]\nname = "desk"\nversion = "1.0"\n')
    (root / "src" / "desk").mkdir(parents=True)
    (root / "src" / "desk" / "__init__.py").touch()
    for offset, (package, spec) in enumerate(PACKAGES.items()):
        for name in spec.files:
            desk.write(package, name, 18)
        desk.commit(spec.authors[0], _ago(340 - 6 * offset), f"Add {package}")
    api = desk.root / "src" / "desk" / "api"
    api.mkdir()
    (api / "__init__.py").touch()
    (api / "routes.py").write_text(ROUTES)
    desk.commit("alice", _ago(270), "Add the HTTP routes")
    for month in range(10, -1, -1):
        for package, spec in PACKAGES.items():
            authors = _authors(package, spec, month)
            changed = [n for i, n in enumerate(spec.files) if (month + i) % 2 == 0]
            for name in changed or spec.files[:1]:
                desk.write(package, name, 6 + month % 4)
            if month < FIX_MONTHS and package in {"routing", "payments"}:
                desk.commit("bob", _ago(30 * month + 12), f"Tune {package}", agent=True)
                desk.write(package, spec.files[month % len(spec.files)], 3)
                subject = f"fix: {package} rounding on retries"
                desk.commit(authors[0], _ago(30 * month + 5), subject)
            else:
                who = authors[month % len(authors)]
                desk.commit(who, _ago(30 * month + 15), f"Work on {package}")
    desk.write("routing", "reconnect", 4)
    desk.commit("gina", _ago(20), 'Revert "Tune routing"')


def _authors(package: str, spec: Package, month: int) -> tuple[str, ...]:
    """Routing's authors leave five months ago; agents and others carry on."""
    if package == "routing" and month < ROUTING_LEFT:
        return ("gina", "bob")
    return spec.authors


def _ago(days: int) -> datetime:
    return NOW - timedelta(days=days)


def attempts() -> tuple[Attempt, ...]:
    """The made-up drills, within 90 days; logins never reach the page.

    Routing has two: the people of the second fail again, so it stays 0 of 4.
    """
    return tuple(
        Attempt(
            f"src/desk/{package}/{module}.py",
            f"p{person}",
            f"drill-{package}-{module}",
            person < passed,
            _ago(days - person),
            35,
            title,
        )
        for package, module, title, took, passed, days in DRILLS
        for person in range(took)
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path, help="The HTML file to write.")
    parser.add_argument("--keep", type=Path, help="Keep the synthetic repository in this folder.")
    args = parser.parse_args()
    work = Path(tempfile.mkdtemp(prefix="ukemi-demo-"))
    try:
        root = work / "desk"
        root.mkdir()
        build(root)
        team = parse_team("".join(f"{who}@example.com\n" for who in TEAM))
        settings = ReportSettings(
            sources=("src",), critical_paths=tuple(f"src/desk/{p}/**" for p in CRITICAL)
        )
        request = ReportRequest(root, "desk", settings, team, attempts(), NOW)
        report = BuildReport(GitHistory()).execute(request)
        args.out.write_text(render_page(report, __version__), encoding="utf-8")
        print(f"wrote {args.out}")
        if args.keep:
            shutil.copytree(root, args.keep, dirs_exist_ok=True)
    finally:
        shutil.rmtree(work)


if __name__ == "__main__":
    main()

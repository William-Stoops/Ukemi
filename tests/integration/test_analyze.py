"""Analysis on a real repository: AC-ANALYZE-1 and the measured facts."""

from __future__ import annotations

import json

import pytest

from ukemi.adapters.git_cli import GitCli
from ukemi.adapters.pytest_runner import PytestEnvironmentFactory, PytestRunner
from ukemi.adapters.system_clock import SeededRandomSource, SystemClock
from ukemi.application.analyze import AnalyzeRepository, AnalyzeRequest
from ukemi.config import load_config

pytestmark = [pytest.mark.git, pytest.mark.slow]


def analyze(repo, work):
    work.mkdir()
    use_case = AnalyzeRepository(
        GitCli(), PytestEnvironmentFactory(work), PytestRunner(work), SystemClock(),
        SeededRandomSource(), work,
    )  # fmt: skip
    request = AnalyzeRequest(repo, load_config(repo / ".ukemi.yml"), "acme/shop", 2026, 51)
    return use_case.execute(request)


def comparable(analysis) -> dict:
    data = json.loads(analysis.to_contract().to_json())
    del data["created_at"]
    del data["suite"]["duration_s"]
    return data


def test_ac_analyze_1_two_runs_are_identical(shop_repo, tmp_path):
    first = analyze(shop_repo, tmp_path / "one")
    second = analyze(shop_repo, tmp_path / "two")
    assert comparable(first) == comparable(second)
    assert first.chosen is not None


def test_measured_facts(shop_repo, tmp_path):
    analysis = analyze(shop_repo, tmp_path / "work")
    modules = {entry["path"]: entry for entry in comparable(analysis)["modules"]}
    assert set(modules) == {"src/shop/cart.py", "src/shop/discounts.py", "src/shop/pricing.py"}
    pricing, cart = modules["src/shop/pricing.py"], modules["src/shop/cart.py"]
    assert (pricing["agent_share"], pricing["human_touch_30d"], pricing["critical"]) == (
        1.0,
        False,
        True,
    )
    assert (cart["agent_share"], cart["human_touch_30d"], cart["critical"]) == (0.0, True, False)
    assert pricing["fan_in"] == 2
    assert pricing["churn_90d"] == 1
    assert pricing["covering_tests"] >= 10
    assert all(entry["eligible"] for entry in modules.values())
    assert comparable(analysis)["suite"]["tests"] == 31
    assert pricing["score"] > cart["score"]


def test_a_work_directory_behind_a_symlink_measures_the_same_facts(shop_repo, tmp_path):
    # macOS hands out temporary directories under /var, a symlink to /private/var: pytest then
    # sees a working directory that differs from --rootdir, and every test id used to change.
    real = tmp_path / "real"
    real.mkdir()
    (tmp_path / "link").symlink_to(real, target_is_directory=True)
    direct = analyze(shop_repo, tmp_path / "direct")
    linked = analyze(shop_repo, tmp_path / "link" / "work")
    assert comparable(linked) == comparable(direct)
    assert linked.chosen is not None

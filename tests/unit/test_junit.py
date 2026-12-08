from ukemi.adapters.junit import MAX_JUNIT_BYTES, parse_junit
from ukemi.domain.models import TestOutcome

XML = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest">
<testcase classname="tests.test_a" name="test_ok" file="tests/test_a.py" line="1" time="0.01"/>
<testcase classname="tests.test_a.TestX" name="test_fail[1]" file="tests/test_a.py" line="5" time="0.01">
  <failure message="assert HIDDEN_CANARY">HIDDEN_CANARY</failure></testcase>
<testcase classname="tests.test_a" name="test_skip" file="tests/test_a.py" line="9" time="0"><skipped/></testcase>
<testcase classname="tests.test_a" name="test_err" file="tests/test_a.py" line="12" time="0"><error/></testcase>
<testcase classname="tests.test_a" name="test_ok" file="tests/test_a.py" line="1" time="0"><error message="teardown"/></testcase>
</testsuite></testsuites>
"""


def test_parse_outcomes_worst_wins(tmp_path):
    path = tmp_path / "junit.xml"
    path.write_text(XML)
    result = parse_junit(path, duration_s=2.0)
    assert result.as_dict() == {
        "tests/test_a.py::test_ok": TestOutcome.ERROR,
        "tests/test_a.py::TestX::test_fail[1]": TestOutcome.FAILED,
        "tests/test_a.py::test_skip": TestOutcome.SKIPPED,
        "tests/test_a.py::test_err": TestOutcome.ERROR,
    }
    assert "HIDDEN_CANARY" not in repr(result)


def test_missing_file_is_an_empty_result(tmp_path):
    result = parse_junit(tmp_path / "none.xml", duration_s=1.0, timed_out=True)
    assert result.outcomes == ()
    assert result.timed_out


def test_oversized_and_malformed_reports(tmp_path):
    big = tmp_path / "big.xml"
    big.write_bytes(b"<a>" + b"x" * (MAX_JUNIT_BYTES + 1) + b"</a>")
    assert parse_junit(big, duration_s=1.0).output_too_large
    broken = tmp_path / "broken.xml"
    broken.write_text("<testsuite><testcase")
    assert parse_junit(broken, duration_s=1.0).output_too_large


def test_entity_expansion_is_refused(tmp_path):
    bomb = tmp_path / "bomb.xml"
    bomb.write_text('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>')
    assert parse_junit(bomb, duration_s=1.0).output_too_large

from ukemi.application._text import md_code, md_text, render


def test_md_text_escapes_markdown_and_mentions():
    out = md_text("see [link](http://x) @octocat `code` <b>")
    assert "\\[link\\]\\(http://x\\)" in out
    assert "@octocat" not in out
    assert "\\`code\\`" in out
    assert "\\<b\\>" in out


def test_md_text_collapses_newlines():
    assert md_text("a\n\n# title") == "a \\# title"


def test_md_code_cannot_be_closed():
    assert md_code("a`b") == "`a'b`"


def test_ticket_template_escapes_untrusted_symptoms():
    out = render("ticket_injected_bug.md.j2", area="refunds", symptoms=["ping @admin"])
    assert "@admin" not in out
    assert "## Bug report: refunds" in out

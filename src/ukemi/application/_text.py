"""Rendering of the Markdown texts participants read (tickets, issues, comments, debriefs)."""

from __future__ import annotations

import re
import shlex
from typing import Any, Final

from jinja2 import Environment, PackageLoader, StrictUndefined

_MARKDOWN_SPECIAL: Final = re.compile(r"([\\`*_{}\[\]<>()#+!|~])")
_MENTION: Final = re.compile(r"@(?=\w)")


def md_text(value: object) -> str:
    """Escape untrusted text (test names, docstrings) for Markdown.

    Markdown control characters are backslash-escaped and ``@mentions`` are broken with a
    zero-width joiner so repository content cannot ping people or inject links once posted.
    """
    text = " ".join(str(value).split())
    text = _MARKDOWN_SPECIAL.sub(r"\\\1", text)
    return _MENTION.sub("@⁠", text)


def md_code(value: object) -> str:
    """Wrap untrusted text in an inline code span that it cannot close."""
    text = " ".join(str(value).split()).replace("`", "'")
    return f"`{text}`"


_ENV: Final = Environment(
    loader=PackageLoader("ukemi", "templates"),
    autoescape=False,  # noqa: S701 (Markdown, not HTML; untrusted values use md_text/md_code)
    undefined=StrictUndefined,
    keep_trailing_newline=True,
    trim_blocks=True,
    lstrip_blocks=True,
)
_ENV.filters["md_text"] = md_text
_ENV.filters["md_code"] = md_code
_ENV.filters["sh_quote"] = shlex.quote  # values written into the drill's shell script


def render(template: str, **context: Any) -> str:  # noqa: ANN401 (template values are free-form)
    """Render ``templates/<template>`` with ``context``."""
    return _ENV.get_template(template).render(**context)

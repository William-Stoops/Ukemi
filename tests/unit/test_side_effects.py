"""The catalogue of libraries that reach outside the code (knowledge-model.md, 12.8)."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from ukemi.side_effects import SideEffects, side_effects


def test_the_shipped_catalogue_loads_in_its_order():
    catalogue = side_effects()
    assert [c.id for c in catalogue.categories] == [
        "payments", "database", "queue", "http", "cloud", "messages", "fix",
    ]  # fmt: skip
    labels = {c.id: c.label for c in catalogue.categories}
    assert (labels["payments"], labels["fix"]) == ("Payment services", "Trading venues (FIX)")
    database = next(c for c in catalogue.categories if c.id == "database")
    assert {"psycopg", "django.db", "sqlite3"} <= set(database.imports)


def entry(**fields):
    return {"id": "db", "label": "Database", "imports": ["psycopg"]} | fields


@pytest.mark.parametrize(
    "categories",
    [
        [entry(), entry(imports=["redis"])],  # an identifier twice
        [entry(), entry(id="cache", imports=["psycopg"])],  # an import in two categories
        [entry(imports=["psycopg;rm"])],  # not an import name
        [entry(imports=[])],
        [entry(id="Database")],
        [],
    ],
)
def test_a_catalogue_that_breaks_its_rules_is_refused(categories):
    with pytest.raises(ValidationError):
        SideEffects.model_validate_json(json.dumps({"version": 1, "categories": categories}))

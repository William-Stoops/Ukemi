"""The areas of a repository, groups of modules a CTO reads by (knowledge-model.md, 12.1).

A module belongs to the first declared area with a glob that covers it. The others follow the
default rule: below their import root, the first folder, or the first two when every module
sits in one top-level package (`src/desk/…`, `boltons/…`); a module too shallow for that is an
area by itself.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from ukemi.domain.paths import is_within, matches

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

_SLUG_GAP: Final = re.compile(r"[^a-z0-9]+")
_PLAIN_NAME: Final = re.compile(r"^[A-Z][a-z0-9 ]*$")


@dataclass(frozen=True, slots=True)
class DeclaredArea:
    """An area as `.ukemi.yml` declares it: a name and the globs of its modules."""

    name: str
    paths: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Area:
    """A named set of modules, with the forms the page writes it in."""

    key: str  # the folder with a trailing "/", or the module's path
    name: str
    display_path: str  # the key without the import root and the single top-level package
    slug: str
    modules: tuple[str, ...]
    globs: tuple[str, ...]  # the lines that confirm or dismiss it (12.9)

    @property
    def in_sentence(self) -> str:
        """``{area}``: a plain capitalised name in lower case, any other name as written."""
        if _PLAIN_NAME.match(self.name):
            return self.name[0].lower() + self.name[1:]
        return self.name


@dataclass(frozen=True, slots=True)
class Shadowed:
    """A declared glob whose modules an area declared before it keeps."""

    area: str
    glob: str
    kept_by: str


@dataclass(frozen=True, slots=True)
class Areas:
    """Every module in exactly one area, and what the command reports about the declaration."""

    areas: tuple[Area, ...]
    unmatched: tuple[str, ...] = ()  # declared areas that match no module
    shadowed: tuple[Shadowed, ...] = ()

    def by_module(self) -> dict[str, Area]:
        """The area of each module."""
        return {module: area for area in self.areas for module in area.modules}


@dataclass(frozen=True, slots=True)
class _Group:
    key: str
    name: str
    display_path: str
    modules: tuple[str, ...]
    globs: tuple[str, ...]


def assign_areas(
    modules: Iterable[str], roots: Sequence[str], declared: Sequence[DeclaredArea] = ()
) -> Areas:
    """Put every module in one area: the first declared one that covers it, else by default.

    Args:
        modules: The report's modules.
        roots: The import roots (``import_roots`` of the analysis); ``"."`` is the repository.
        declared: The areas of `.ukemi.yml`, in their order.
    """
    every = sorted(set(modules))
    depth = _depth(every, roots)
    owner: dict[str, int] = {}
    shadowed: list[Shadowed] = []
    for index, spec in enumerate(declared):
        for glob in spec.paths:
            covered = [m for m in every if matches(m, glob)]
            earlier = sorted({owner[m] for m in covered if m in owner and owner[m] < index})
            shadowed.extend(Shadowed(spec.name, glob, declared[i].name) for i in earlier)
            for module in covered:
                owner.setdefault(module, index)
    groups = [
        _declared_group(spec, tuple(m for m in every if owner.get(m) == index), roots, depth)
        for index, spec in enumerate(declared)
    ]
    found = [group for group in groups if group.modules]
    found += _default_groups([m for m in every if m not in owner], roots, depth)
    unmatched = tuple(
        spec.name for spec, group in zip(declared, groups, strict=True) if not group.modules
    )
    return Areas(_with_slugs(found), unmatched, tuple(shadowed))


def _root_of(module: str, roots: Sequence[str]) -> str:
    """The longest import root that holds the module; ``""`` for the repository itself."""
    inside = [root.rstrip("/") for root in roots if is_within(module, root)]
    best = max(inside, key=len, default="")
    return "" if best in {"", "."} else best


def _parts(module: str, roots: Sequence[str]) -> list[str]:
    root = _root_of(module, roots)
    return (module[len(root) + 1 :] if root else module).split("/")


def _depth(modules: Sequence[str], roots: Sequence[str]) -> int:
    """1 when every module shares one first part below its root (a single package), else 0."""
    firsts = {_parts(module, roots)[0] for module in modules}
    return 1 if len(firsts) == 1 else 0


def _default_groups(modules: Sequence[str], roots: Sequence[str], depth: int) -> list[_Group]:
    folders: dict[str, list[str]] = defaultdict(list)
    groups: list[_Group] = []
    for module in modules:
        parts = _parts(module, roots)
        if len(parts) > depth + 1:
            root = _root_of(module, roots)
            folder = "/".join(parts[: depth + 1])
            folders[f"{root}/{folder}/" if root else f"{folder}/"].append(module)
        else:
            shown = "/".join(parts[depth:])
            groups.append(_Group(module, parts[-1], shown, (module,), (module,)))
    for key, members in folders.items():
        last = key.rstrip("/").rsplit("/", 1)[-1]
        name = last.replace("_", " ").replace("-", " ")
        shown = _parts(members[0], roots)[depth] + "/"
        groups.append(
            _Group(key, name[:1].upper() + name[1:], shown, tuple(members), (f"{key}**",))
        )
    return sorted(groups, key=lambda group: group.key)


def _declared_group(
    spec: DeclaredArea, modules: tuple[str, ...], roots: Sequence[str], depth: int
) -> _Group:
    """A declared area's key is the folder its modules share, or its module's path."""
    if len(modules) == 1:
        key = modules[0]
        shown = "/".join(_parts(key, roots)[depth:])
    else:
        folders = [module.split("/")[:-1] for module in modules]
        shared: list[str] = []
        for parts in zip(*folders, strict=False):
            if len(set(parts)) != 1:
                break
            shared.append(parts[0])
        key = "/".join(shared) + "/" if shared else ""
        shown = _shown_folder(key, roots, depth)
    return _Group(key, spec.name, shown, modules, spec.paths)


def _shown_folder(key: str, roots: Sequence[str], depth: int) -> str:
    """The key below its import root and the single package; the package itself when that is all."""
    if not key:
        return ""
    below = _parts(key.rstrip("/") + "/x", roots)[:-1]
    kept = below[depth:] if len(below) > depth else below
    return "/".join(kept) + "/" if kept else key


def _with_slugs(groups: Sequence[_Group]) -> tuple[Area, ...]:
    """Slug each name; on a clash, ``-2``, ``-3``… in the order of the keys."""
    seen: dict[str, int] = defaultdict(int)
    slugs: dict[str, str] = {}
    for group in sorted(groups, key=lambda group: group.key):
        base = _SLUG_GAP.sub("-", group.name.lower()).strip("-") or "area"
        seen[base] += 1
        slugs[group.key + "\x00" + group.name] = base if seen[base] == 1 else f"{base}-{seen[base]}"
    return tuple(
        Area(g.key, g.name, g.display_path, slugs[g.key + "\x00" + g.name], g.modules, g.globs)
        for g in groups
    )

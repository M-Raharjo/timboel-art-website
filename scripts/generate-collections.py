#!/usr/bin/env python3
"""Create a Pages CMS-editable collection stub for every taxonomy term.

Terms come from `collection_list` in the product JSON that Hugo's content
adapter reads (assets/data/website-products.json by default). Existing
_index.md files are never overwritten, so staff edits stay intact.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import subprocess
from pathlib import Path


def slugify(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-")


def load_terms(source: Path) -> dict[str, str]:
    items = json.loads(source.read_text(encoding="utf-8"))
    terms: dict[str, str] = {}
    for item in items:
        for raw in item.get("collection_list") or []:
            name = str(raw).strip()
            if not name:
                continue
            slug = slugify(name)
            if not slug:
                continue
            previous = terms.get(slug)
            if previous and previous != name:
                print(
                    f"WARN: {name!r} and {previous!r} both map to slug {slug!r}; "
                    f"keeping {previous!r}"
                )
                continue
            terms.setdefault(slug, name)
    return dict(sorted(terms.items()))


def render_stub(term: str, slug: str, today: str) -> str:
    return (
        "---\n"
        f"slug: {json.dumps(slug)}\n"
        "draft: false\n"
        f"date: {today}\n"
        "---\n"
        f"# {term}\n"
        "\n"
        "Add the collection description here.\n"
    )


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=root / "assets/data/website-products.json",
        help="Product JSON used to derive collection terms.",
    )
    parser.add_argument(
        "--content-dir",
        type=Path,
        default=root / "content/collections",
        help="Directory containing collection term folders.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would be created without writing files.",
    )
    parser.add_argument(
        "--stage-new",
        action="store_true",
        help="Stage only the files created or removed by this run (for git hooks).",
    )
    parser.add_argument(
        "--prune",
        action="store_true",
        help="Remove collection folders that no longer have a matching term.",
    )
    args = parser.parse_args()

    terms = load_terms(args.source)
    today = datetime.date.today().isoformat()
    created_paths: list[Path] = []
    pruned_files: list[Path] = []
    skipped = 0

    for slug, name in terms.items():
        folder = args.content_dir / slug
        target = folder / "_index.md"
        if target.exists():
            skipped += 1
            continue
        if args.dry_run:
            print(f"would create {target} ({name})")
            created_paths.append(target)
            continue
        folder.mkdir(parents=True, exist_ok=True)
        target.write_text(render_stub(name, slug, today), encoding="utf-8")
        print(f"created {target} ({name})")
        created_paths.append(target)

    if args.prune and args.content_dir.is_dir():
        for folder in sorted(args.content_dir.iterdir()):
            if not folder.is_dir() or folder.name in terms:
                continue
            entries = list(folder.iterdir())
            if any(entry.name != "_index.md" for entry in entries):
                print(
                    f"WARN: not pruning {folder}: contains files other than _index.md"
                )
                continue
            if args.dry_run:
                print(f"would prune {folder}")
                continue
            for entry in entries:
                entry.unlink()
                pruned_files.append(entry)
            folder.rmdir()
            print(f"pruned {folder}")

    if args.stage_new and not args.dry_run:
        to_stage = [str(p.resolve().relative_to(root)) for p in created_paths]
        for path in pruned_files:
            relative = str(path.resolve().relative_to(root))
            tracked = subprocess.run(
                ["git", "-C", str(root), "ls-files", "--error-unmatch", "--", relative],
                capture_output=True,
            )
            if tracked.returncode == 0:
                to_stage.append(relative)
        if to_stage:
            subprocess.run(
                ["git", "-C", str(root), "add", "-A", "--", *to_stage],
                check=True,
            )

    print(
        f"Done: {len(created_paths)} created, {skipped} already existed, "
        f"{len(pruned_files)} removed, {len(terms)} terms"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

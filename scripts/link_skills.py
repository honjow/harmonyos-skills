#!/usr/bin/env python3
"""Link this library into an agent's skill discovery directory."""
import argparse
import os
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    codex_home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    parser.add_argument("--dest", type=Path, default=codex_home / "skills",
                        help="skill discovery directory (default: CODEX_HOME/skills)")
    args = parser.parse_args()
    destination = args.dest.expanduser().resolve()
    source_dir = Path(__file__).resolve().parents[1] / "skills"

    links = [(destination / entry.parent.name, entry.parent)
             for entry in sorted(source_dir.glob("*/SKILL.md"))]
    if not links:
        parser.error(f"no skills found in {source_dir}")

    pending = []
    conflicts = []
    for link, source in links:
        if link.is_symlink() and link.resolve() == source:
            continue
        if link.exists() or link.is_symlink():
            conflicts.append(str(link))
        else:
            pending.append((link, source))
    if conflicts:
        parser.error("existing skill paths need to be resolved before linking:\n  " + "\n  ".join(conflicts))

    destination.mkdir(parents=True, exist_ok=True)
    for link, source in pending:
        link.symlink_to(source, target_is_directory=True)
    for link, source in links:
        print(f"{link} -> {source}")


if __name__ == "__main__":
    main()

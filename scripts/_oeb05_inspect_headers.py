"""List live OEB Access-XML element names from the first record of each sample."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path


def local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def first_record_fields(path: Path) -> tuple[str, list[str]]:
    depth = 0
    record_tag = "unknown"
    names: list[str] = []
    for event, elem in ET.iterparse(path, events=("start", "end")):
        tag = local(elem.tag)
        if event == "start":
            depth += 1
            if depth == 2:
                record_tag = tag
                names = []
            elif depth == 3:
                names.append(tag)
            continue
        if depth == 2 and names:
            return record_tag, names
        depth -= 1
        elem.clear()
    return record_tag, names


def main() -> None:
    for path in sorted(Path("tmp_oeb").glob("s*.xml")):
        tag, names = first_record_fields(path)
        print(f"\n==== {path.name} record={tag} n={len(names)}")
        for name in names:
            print(" ", name)


if __name__ == "__main__":
    main()

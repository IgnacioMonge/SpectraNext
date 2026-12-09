"""Keep the public documentation in step with the headers and examples."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DRIVER = ROOT / "driver"
EXAMPLES = ROOT / "examples"
PRIVATE_SUFFIXES = ("_internal.h", "_rom.h", "_packet.h")
DECLARATION = re.compile(r"(?:^|[;}])\s*(?:const\s+)?\w+\s*\**\s*(spx\w+)\s*\(")


def public_functions() -> dict[str, str]:
    """Map each function declared by a public driver header to that header."""
    found = {}
    for header in sorted(DRIVER.glob("spx*.h")):
        if header.name.endswith(PRIVATE_SUFFIXES):
            continue
        text = re.sub(r"/\*.*?\*/", " ", header.read_text(encoding="utf-8"), flags=re.S)
        text = "\n".join(
            line for line in text.splitlines() if not line.lstrip().startswith("#")
        )
        for name in DECLARATION.findall(text):
            found.setdefault(name, header.name)
    return found


def example_names() -> list[str]:
    return sorted(path.parent.name for path in EXAMPLES.glob("*/*.c"))


class ApiReferenceTest(unittest.TestCase):
    def test_every_public_function_is_documented(self) -> None:
        functions = public_functions()
        self.assertGreater(len(functions), 80)
        api = (ROOT / "docs" / "api.md").read_text(encoding="utf-8")
        missing = [
            f"{header}: {name}"
            for name, header in sorted(functions.items())
            if not re.search(rf"`{name}\(", api)
        ]
        self.assertEqual(missing, [], "add these to docs/api.md")

    def test_quick_start_matches_detect_example(self) -> None:
        guide = (ROOT / "docs" / "driver.md").read_text(encoding="utf-8")
        section = guide.split("## Build your first TAP", 1)[1]
        block = re.search(r"```c\n(.*?)```", section, flags=re.S)
        self.assertIsNotNone(block)
        detect = (EXAMPLES / "detect" / "detect.c").read_text(encoding="utf-8")
        self.assertEqual(block.group(1), detect)

    def test_every_example_is_built_and_listed(self) -> None:
        names = example_names()
        self.assertTrue(names)
        makefile = (EXAMPLES / "Makefile").read_text(encoding="utf-8")
        built = re.search(r"^EXAMPLES\s*:=\s*(.*)$", makefile, flags=re.M)
        self.assertIsNotNone(built)
        self.assertEqual(sorted(built.group(1).split()), names)
        readme = (EXAMPLES / "README.md").read_text(encoding="utf-8")
        for name in names:
            self.assertIn(f"({name}/{name}.c)", readme)


if __name__ == "__main__":
    unittest.main()

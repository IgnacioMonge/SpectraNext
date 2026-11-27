"""Publish a z88dk archive or member after the tool has closed its output."""

from pathlib import Path
import subprocess
import sys
import tempfile


def build(output: Path, arguments: list[str]) -> None:
    output = output.resolve()
    settings = output.suffix in (".flags", ".members")
    if settings:
        contents = " ".join(arguments)
        if output.exists() and output.read_text(encoding="utf-8") == contents:
            return
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        candidate = Path(staging) / output.name
        if settings:
            candidate.write_text(contents, encoding="utf-8")
        elif output.suffix == ".lib":
            # Make passes only member basenames to fit Windows command lines.
            subprocess.run(
                ["z88dk-z80asm", f"-x{candidate}", *arguments],
                cwd=output.parent / "obj",
                check=True,
            )
        else:
            subprocess.run([*arguments, "-o", str(candidate)], check=True)
        candidate.replace(output)


if __name__ == "__main__":
    build(Path(sys.argv[1]), sys.argv[2:])

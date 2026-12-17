"""Generate the demo's in-game banner from its text source."""

from pathlib import Path

root = Path(__file__).parent
output = root / "generated" / "banner.txt"
output.parent.mkdir(exist_ok=True)
output.write_text(
    (root / "banner-source.txt").read_text(encoding="utf-8").upper(),
    encoding="utf-8",
    newline="\n",
)

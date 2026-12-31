"""Check the public README entry points against the Git index, including local anchors."""

import re
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
PAGES = ("README.md", "README-EN.md", "docs/README.md", "docs/local-setup.md")
LINK = re.compile(r'\]\(([^)]+)\)|(?:src|href)="([^"]+)"')


def anchors(page: Path) -> set[str]:
    headings = re.findall(r"^#{1,6} (.+)$", page.read_text(encoding="utf-8"), re.M)
    return {re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-") for title in headings}


def main() -> None:
    files = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    tracked = set(files.decode("utf-8").split("\0"))
    errors = []
    images = {}
    count = 0
    for name in PAGES:
        page = ROOT / name
        images[name] = []
        for md, html in LINK.findall(page.read_text(encoding="utf-8")):
            url = urlsplit(md or html)
            if url.scheme or url.netloc:
                continue
            count += 1
            target = (page.parent / unquote(url.path)).resolve() if url.path else page
            relative = target.relative_to(ROOT).as_posix()
            indexed = relative in tracked or (
                target.is_dir() and any(f.startswith(relative + "/") for f in tracked)
            )
            if not target.exists() or not indexed:
                errors.append(f"{name}: missing or untracked {relative}")
            elif url.fragment and unquote(url.fragment) not in anchors(target):
                errors.append(f"{name}: missing anchor {md or html}")
            if target.suffix in {".png", ".svg", ".pdf"}:
                images[name].append(relative)
    if images["README.md"] != images["README-EN.md"]:
        errors.append("The two READMEs reference different visual assets.")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Checked {count} local links across {len(PAGES)} pages.")


if __name__ == "__main__":
    main()

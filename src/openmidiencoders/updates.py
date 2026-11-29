"""Is there a newer release on GitHub? (Settings → About: Check for updates, and once at start when that is on.)

Asks GitHub's releases API for the latest release (no account, nothing about this computer is sent) and compares its
tag (`v1.2.3` or `1.2.3`) with this version.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

OWNER = "ilovecats4606"


@dataclass(frozen=True)
class Release:
    version: str  # "1.2.3"
    url: str  # the release page on GitHub
    notes: str = ""


def parse(version: str) -> tuple[int, ...]:
    """'v1.2.3' -> (1, 2, 3); anything after the numbers (-beta) is ignored."""
    m = re.match(r"\s*v?(\d+(?:\.\d+)*)", version or "")
    return tuple(int(p) for p in m.group(1).split(".")) if m else ()


def newer(candidate: str, current: str) -> bool:
    a, b = parse(candidate), parse(current)
    if not a:
        return False
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def latest(repo: str, timeout: float = 10) -> Release:
    """The latest published release; raises OSError / ValueError when GitHub can't be reached or has none."""
    req = urllib.request.Request(f"https://api.github.com/repos/{OWNER}/{repo}/releases/latest",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": repo})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (fixed https URL)
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise ValueError("No release has been published on GitHub yet.") from None
        raise
    tag = data.get("tag_name") or ""
    if not parse(tag):
        raise ValueError(f"the latest release has no version number ({tag!r})")
    return Release(".".join(map(str, parse(tag))), data.get("html_url") or
                   f"https://github.com/{OWNER}/{repo}/releases/latest", data.get("body") or "")

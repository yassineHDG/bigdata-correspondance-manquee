"""Anti-leakage guard for the ML feature set (complication 2).

The allow list and the deny list live in docs/features-autorisees.md.
This module reads them from that file so there is only one source of truth.
"""

from pathlib import Path
import re

REPO_ROOT = Path(__file__).resolve().parents[2]
POLICY_DOC = REPO_ROOT / "docs" / "features-autorisees.md"

ALLOW_SECTION = "## Liste blanche"
DENY_SECTION = "## Liste noire"

# First table cell that holds a backticked column name, e.g. "| `hub` | ..."
_ROW = re.compile(r"^\|\s*`([a-z0-9_]+)`\s*\|")


class LeakageError(ValueError):
    """Raised when a feature is denied or not declared in the policy doc."""


def _columns_in_section(text, section):
    lines = text.splitlines()
    try:
        start = lines.index(section)
    except ValueError:
        raise LeakageError(f"section {section!r} not found in {POLICY_DOC.name}")
    columns = []
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        match = _ROW.match(line)
        if match:
            columns.append(match.group(1))
    return columns


def load_policy(path=POLICY_DOC):
    """Return (allowed, denied) column names read from the policy doc."""
    text = Path(path).read_text(encoding="utf-8")
    allowed = _columns_in_section(text, ALLOW_SECTION)
    denied = _columns_in_section(text, DENY_SECTION)
    overlap = set(allowed) & set(denied)
    if overlap:
        raise LeakageError(f"columns in both lists: {sorted(overlap)}")
    return allowed, denied


def check_features(columns, path=POLICY_DOC):
    """Raise LeakageError unless every column is in the allow list."""
    allowed, denied = load_policy(path)
    denied_used = sorted(set(columns) & set(denied))
    if denied_used:
        raise LeakageError(f"denied columns used as features: {denied_used}")
    undeclared = sorted(set(columns) - set(allowed))
    if undeclared:
        raise LeakageError(
            f"columns not declared in {POLICY_DOC.name}: {undeclared}"
        )

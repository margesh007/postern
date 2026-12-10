"""Errors raised at Postern's trust boundaries: manifests, bundles and CSV files."""

from __future__ import annotations


class PosternError(Exception):
    """Base class for errors that the command line reports without a traceback."""


class ManifestError(PosternError):
    """The estate manifest is unreadable or invalid. Carries every problem found."""

    def __init__(self, problems: list[str], source: str = "manifest") -> None:
        self.problems = list(problems)
        self.source = source
        count = len(self.problems)
        noun = "problem" if count == 1 else "problems"
        lines = [f"{source}: {count} {noun} found"]
        lines += [f"  - {problem}" for problem in self.problems]
        super().__init__("\n".join(lines))


class BundleError(PosternError):
    """An export bundle cannot be written or read."""


class ReconcileError(PosternError):
    """A CSV file given to reconcile cannot be compared."""

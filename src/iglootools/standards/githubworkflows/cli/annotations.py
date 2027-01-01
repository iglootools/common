"""Print a message as GitHub Actions shows it on the run."""

from iglootools.cliwiring.console import say
from iglootools.standards.githubworkflows.actions import (
    AnnotationLevel,
    format_annotation,
)


def annotate(level: AnnotationLevel, message: str) -> None:
    """Print *message* as an annotation of the run."""
    say(format_annotation(level, message))

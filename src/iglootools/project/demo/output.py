"""Word what publishing the demo did, or why it stopped, for the CLI modules."""

from iglootools.project.demo.upload import DemoError, DemoErrorKind
from iglootools.projectfacts.metadata import DemoSettings


def format_demo_error(error: DemoError, settings: DemoSettings) -> str:
    """Return what stopped publishing the demo, and how to go on."""
    command = " ".join(error.command)
    match error.kind:
        case DemoErrorKind.TOOL_MISSING:
            return (
                f"{error.command[0]} not found. Install it, usually through mise.toml."
            )
        case DemoErrorKind.COMMAND_FAILED:
            return f"{command} failed:\n{error.stderr}"
        case DemoErrorKind.NO_SUCCESSFUL_RUN:
            return (
                f"No successful run of {settings.workflow} found. Trigger one with "
                f"`gh workflow run {settings.workflow}`, or record locally and upload "
                "with `asciinema upload`."
            )
        case DemoErrorKind.NO_CAST_IN_ARTIFACT:
            return (
                f"No {settings.cast} in the {settings.artifact} artifact of run "
                f"{error.run_id}."
            )
        case DemoErrorKind.UPLOAD_FAILED:
            return (
                f"asciinema upload failed:\n{error.stderr}\n"
                "If it timed out, check that this machine can reach asciinema.org: "
                "GitHub-hosted runners cannot, which is why this command exists."
            )

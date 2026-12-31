"""
The fixes a setup rule's finding can carry: what to change, as values.

A rule that knows the one right result attaches the fix to its finding, so an ignore
comment that silences the finding silences the fix too.
iglootools.standards.setup.fixing carries them out, and
iglootools.standards.setup.fixability says why the other findings have none.
"""

from dataclasses import dataclass

type Keys = tuple[str, ...]
"""A key of a TOML or JSON document, table by table: ("tool", "uv", "exclude-newer")."""


@dataclass(frozen=True)
class SetValue:
    """Set *keys* to *value*, adding the key and its table where they are missing."""

    keys: Keys
    value: object


@dataclass(frozen=True)
class AddItem:
    """Add *item* to the list at *keys*, making the list where it is missing."""

    keys: Keys
    item: str


@dataclass(frozen=True)
class ReplaceItem:
    """Put *by* in *item*'s place in the list at *keys*."""

    keys: Keys
    item: str
    by: str


@dataclass(frozen=True)
class RemoveItem:
    """Remove *item* from the list at *keys*."""

    keys: Keys
    item: str


@dataclass(frozen=True)
class Recommend:
    """Recommend *extension* in `.vscode/extensions.json`, whatever file named it."""

    extension: str


@dataclass(frozen=True)
class SyncExtensions:
    """Make the dev container install exactly the extensions *recommended*."""

    recommended: tuple[str, ...]


@dataclass(frozen=True)
class EnablePlugins:
    """Enable *plugins* in `.claude/settings.json`, and drop the retired ones."""

    plugins: tuple[str, ...]


@dataclass(frozen=True)
class MoveToTy:
    """Turn pyright's dev dependency and table into ty's."""


@dataclass(frozen=True)
class SetYamlKey:
    """Set the YAML document's top-level *key* to *value*."""

    key: str
    value: str


@dataclass(frozen=True)
class AddUvUpdates:
    """List the uv ecosystem in `dependabot.yml`."""


@dataclass(frozen=True)
class DisableVersionUpdates:
    """Give every entry of `dependabot.yml` a pull request limit of 0."""


@dataclass(frozen=True)
class AddLine:
    """Add *line* at the end of the file, making the file where it is missing."""

    line: str


@dataclass(frozen=True)
class SetShebang:
    """Replace the script's first line with *shebang*."""

    shebang: str


@dataclass(frozen=True)
class AddAfterHeader:
    """Add *line* under the comments a script opens with."""

    line: str


@dataclass(frozen=True)
class MakeExecutable:
    """Make the file executable."""


type TextFix = (
    SetValue
    | AddItem
    | ReplaceItem
    | RemoveItem
    | Recommend
    | SyncExtensions
    | EnablePlugins
    | MoveToTy
    | SetYamlKey
    | AddUvUpdates
    | DisableVersionUpdates
    | AddLine
    | SetShebang
    | AddAfterHeader
)
"""One change to the text of the file its finding is in, or the one it names."""

type Fix = TextFix | MakeExecutable
"""One change to a file."""

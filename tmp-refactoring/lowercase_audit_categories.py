"""Write the audits' category IDs in lower-case kebab-case, in the files named."""

import re
import sys
from pathlib import Path

NAMES = (
    "BUG|ERR|DATA|SEC|PERF|TEST|ARCH|DEPS|MAINT|OPS|DOC-ACC|DOC-COMP|DOC-CONF|DOC"
    "|GUIDE|HIST|CONFLICT|STALE|DUP|PROMOTE|DIVERGE"
)
ANY = re.compile(rf"(?<![\w$])({NAMES})(?!\w)")

for path in map(Path, sys.argv[1:]):
    text = path.read_text(encoding="utf-8")
    # Bare in these skills' prose, where a lower-case name would read as a word.
    if path.parent.name.startswith("audit-consistency-"):
        text = re.sub(rf"(?<![\w`:,])({NAMES})(?![\w`,])", r"`\1`", text)
    path.write_text(ANY.sub(lambda m: m[0].lower(), text), encoding="utf-8")

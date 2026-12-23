# Encoding and Time

How text and times are stored and compared, in any language. Read it before
writing code that reads or writes text, or stores, compares or prints a time.

## Use UTF-8 and UTC everywhere

Read and write text as UTF-8, naming the encoding rather than relying on the
platform's default, and store and compare times in UTC.

**Why:** a default encoding differs between machines, and local times are
ambiguous.

**Checked by:** `lint-ruff`.

**Not checked:** ruff sees only Python's file and datetime calls; that other
tools write UTF-8, and that a time is in UTC, take a reader.

# Encoding and Time

<!-- toc -->
<!-- tocstop -->


## Use UTF-8 and UTC everywhere

Read and write text as UTF-8, naming the encoding rather than relying on the
platform's default, and store and compare times in UTC.

**Why:** a default encoding differs between machines, and local times are
ambiguous.

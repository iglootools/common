# Cross-Cutting Concerns

The rules for concerns that reach every part of a system, whichever files a
change touches.

| File | Read it when |
|---|---|
| [error-handling.md](error-handling.md) | writing code that can fail, catches an error or reports one, in any language |
| [resilience.md](resilience.md) | writing code that calls over a network, changes the state of another system and then reads it, offers others an operation that changes state, changes data in more than one step, or changes many items in one run |
| [encoding-and-time.md](encoding-and-time.md) | writing code that reads or writes text, or stores, compares or prints a time |
| [security.md](security.md) | writing code that handles a secret (a password, a token, a key), or adding a dependency of any kind (a package, a tool, an action, an image) or changing how one is pinned or updated |
| [overview.md](overview.md) | a change touches a concern no file above covers yet, such as logging, performance or configuration, and you need the principle and the rules so far |

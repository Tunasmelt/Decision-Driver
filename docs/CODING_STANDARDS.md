# Coding standards

Read by `role-verifier` at review only. Never loaded into implementers. One line per standard. `/retro` proposes additions; a human approves them.
Mechanical rules don't belong here: they become a lint rule, test or hook.

- Names use SPEC.md Terminology words, never their listed synonyms.
- Errors are handled or propagated, never swallowed.
- No debug output, dead code or commented-out code in a commit.

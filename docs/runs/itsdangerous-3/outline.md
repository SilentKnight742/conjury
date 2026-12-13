# Questions, outline and decision

## Questions

### Which parts of the repo should I map?

- Why: The library is 7 small modules; tests, docs and CI would add areas you may not need.
- Choices: The library only (src/itsdangerous); Library plus tests; Everything (docs, build and CI too)
- Answer: **Library plus tests**

### What do you want from it?

- Why: Decides whether I lead with the public API or with internals and open issues.
- Choices: Understand how it works, to use it; Contribute or fix an issue; Review its security design
- Answer: **Contribute or fix an issue**

## Outline #4 (initial): approved

Proposed at +3:19.

| # | item | status | note | reason |
|---|---|---|---|---|
| 0 | itsdangerous | approved |  | A small Python library that signs data so it can travel through untrusted hands and come back verified. |
| 1 | Signing | approved |  | The core: Signer turns bytes into value.signature with an HMAC; everything else builds on it. |
| 2 | Timed signing | approved | Show how max_age is checked and what SignatureExpired tells you. | Adds a timestamp and max_age checks on top of Signer; issue #429 (max_age ignored) sits next to it. |
| 3 | Serializers | approved |  | What most users call: dumps/loads of Python objects, URL-safe and compressed; where open issues #429 and #389 live. |
| 4 | Encoding and errors | approved |  | Small helpers every layer uses: base64 without padding, want_bytes, and the BadData exception family. |
| 5 | Tests | approved |  | You want to contribute: every fix needs a test here, and #420 is a test failure on Python 3.15. |

Left out:

- Docs (docs/): Scope is library plus tests.
- Build and CI (.github, pyproject.toml, uv.lock): Scope is library plus tests; I note the test command on the root.
- .devcontainer, pre-commit, readthedocs config: Tooling, outside the scope you chose.

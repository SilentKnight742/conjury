# Questions, outline and decision

## Questions

## Outline #2 (initial): approved

Proposed at +7:11.

| # | item | status | note | reason |
|---|---|---|---|---|
| 0 | itsdangerous | approved |  | The space itself: a small Python library that signs data so it can travel through untrusted places and come back tamper-proof. |
| 1 | Signing core | approved |  | Everything else builds on Signer: start here to understand how a signature is made and checked. |
| 2 | Serializers | approved |  | The API most people use: dumps/loads turn Python objects into signed strings and back. |
| 3 | Timed signing | approved | Show how max_age is checked and what SignatureExpired tells you. | Adds a timestamp and max_age so tokens can expire (password resets, sessions). |
| 4 | URL-safe serializers | approved |  | The compact, compressed form shown in the README example, safe in URLs and cookies. |
| 5 | Encoding and errors | removed |  | The base64 helpers and the exception tree (BadSignature, SignatureExpired…) you catch when a token fails. |
| 6 | Tests | approved |  | One test file per module: the quickest way to see each class used for real. |
| 7 | Docs | approved |  | The Sphinx docs, including concepts.rst which explains the ideas in plain words. |
| 8 | Build and CI | approved |  | How the package is built, tested across Python versions and published. |

Left out:

- .devcontainer, .editorconfig, .pre-commit-config.yaml: Editor and contributor tooling: nothing about how the library works.
- uv.lock: Generated dependency lock file.

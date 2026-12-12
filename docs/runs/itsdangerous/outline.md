# Questions, outline and decision

## Questions

### itsdangerous is a small library: six source files (signer, serializer, timed, url_safe, encoding, exc) plus a test suite and docs. Should I map the tests and docs as their own areas, or fold them into the source areas they cover?

- Why: Decides how many top-level areas the outline has.
- Choices: Map tests and docs as their own areas; Fold them into the source areas they test/document
- Answer: **Fold them into the source areas they test/document**

### What matters most to you right now?

- Why: Shapes which parts get the fuller profile and canvas detail.
- Choices: How signing and serialization work internally; How to use it in my own project (the public API); Both about equally
- Answer: **Both about equally**

## Outline #5 (initial): approved

Proposed at +13:08.

| # | item | status | note | reason |
|---|---|---|---|---|
| 0 | itsdangerous | approved |  | The repo itself: a small library for cryptographically signing data passed through untrusted channels. |
| 1 | Encoding & exceptions | approved |  | The low-level helpers (base64, int<->bytes) and the exception hierarchy (BadData, BadSignature, ...) every other area raises from; foundation, no internal dependencies. |
| 2 | Signer | approved | Show the HMAC sign-and-verify flow step by step. | The core primitive: HMAC-signs and verifies bytes with a secret key and salt; what Serializer wraps, per docs/concepts.rst. |
| 3 | Serializer | approved |  | Wraps Signer to sign and load arbitrary Python data (JSON by default); the entry point the README's example uses. |
| 4 | Timed | removed |  | TimestampSigner and TimedSerializer add an expiring timestamp to the signature, checked automatically on load. |
| 5 | URL-safe | approved |  | URLSafeSerializer and URLSafeTimedSerializer combine Serializer/TimedSerializer with URL-safe base64 and optional zlib compression; the two classes most people reach for first (the README example). |

Left out:

- Build & packaging (pyproject.toml, uv.lock, .pre-commit-config.yaml, .devcontainer, .github): Plumbing, not behavior — doesn't help understand how the library works.
- Open issues as their own area: Only 3 open issues; I'll note counts on the areas they concern instead of a separate layer.

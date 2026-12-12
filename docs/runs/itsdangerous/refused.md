# Refused writes

11 refused events.

| code | count |
|---|---|
| node.kind_nesting | 6 |
| cell.kind | 5 |

## Event 10 at +30:53 (agent:1)

- Code: `node.kind_nesting` (operation 0)
- Message: a code.repo cannot sit inside a core.node

```json
[
 {
  "op": "create_node",
  "parent": 1,
  "title": "untitled",
  "kind": "code.repo"
 }
]
```

## Event 11 at +30:53 (agent:1)

- Code: `node.kind_nesting` (operation 0)
- Message: a code.area cannot sit inside a core.node

```json
[
 {
  "op": "create_node",
  "ref": "n",
  "parent": 1,
  "title": "Encoding & exceptions",
  "kind": "code.area",
  "explored": "light"
 },
 {
  "op": "link",
  "kind": "core.built",
  "from": {
   "type": "node",
   "id": "$n"
  },
  "to": {
   "type": "record",
   "id": 7
  },
  "source": "self",
  "derived_from": []
 }
]
```

## Event 12 at +30:54 (agent:1)

- Code: `node.kind_nesting` (operation 0)
- Message: a code.area cannot sit inside a core.node

```json
[
 {
  "op": "create_node",
  "ref": "n",
  "parent": 1,
  "title": "Signer",
  "kind": "code.area",
  "explored": "light"
 },
 {
  "op": "link",
  "kind": "core.built",
  "from": {
   "type": "node",
   "id": "$n"
  },
  "to": {
   "type": "record",
   "id": 8
  },
  "source": "self",
  "derived_from": []
 }
]
```

## Event 13 at +30:55 (agent:1)

- Code: `node.kind_nesting` (operation 0)
- Message: a code.area cannot sit inside a core.node

```json
[
 {
  "op": "create_node",
  "ref": "n",
  "parent": 1,
  "title": "Serializer",
  "kind": "code.area",
  "explored": "light"
 },
 {
  "op": "link",
  "kind": "core.built",
  "from": {
   "type": "node",
   "id": "$n"
  },
  "to": {
   "type": "record",
   "id": 9
  },
  "source": "self",
  "derived_from": []
 }
]
```

## Event 14 at +30:55 (agent:1)

- Code: `node.kind_nesting` (operation 0)
- Message: a code.area cannot sit inside a core.node

```json
[
 {
  "op": "create_node",
  "ref": "n",
  "parent": 1,
  "title": "URL-safe",
  "kind": "code.area",
  "explored": "light"
 },
 {
  "op": "link",
  "kind": "core.built",
  "from": {
   "type": "node",
   "id": "$n"
  },
  "to": {
   "type": "record",
   "id": 11
  },
  "source": "self",
  "derived_from": []
 }
]
```

## Event 16 at +31:15 (agent:1)

- Code: `node.kind_nesting` (operation 0)
- Message: a code.repo cannot sit inside a code.repo

```json
[
 {
  "op": "create_node",
  "parent": 1,
  "title": "untitled",
  "kind": "code.repo"
 }
]
```

## Event 21 at +31:49 (agent:1)

- Code: `cell.kind` (operation 0)
- Message: as_of: must be an ISO date-time with a time zone

```json
[
 {
  "op": "create_record",
  "node": 1,
  "shape": "code.profile",
  "cells": {
   "short": "Python",
   "summary": "Signs data so it can be trusted again after a round trip through something untrusted.",
   "purpose": "Cryptographically sign data passed through untrusted channels (URLs, cookies, forms) so tampering is detectable on the way back.",
   "core_idea": "A Signer HMACs a value with a secret key + salt. A Serializer wraps a Signer to sign arbitrary Python objects via JSON. Timed and URL-safe variants layer an expiry and URL/cookie-safe encoding on top.",
   "how_used": "Most code reaches for URLSafeSerializer or URLSafeTimedSerializer directly: dumps() mints a token, loads() verifies and recovers the data.",
   "count": 6,
   "count_unit": "modules",
   "language": "Python",
   "path": "src/itsdangerous/",
   "activity": "3 open issues",
   "as_of": "2026-12-12"
  },
  "source": "github:pallets/itsdangerous/README.md",
  "derived_from": []
 }
]
```

## Event 22 at +31:51 (agent:1)

- Code: `cell.kind` (operation 0)
- Message: as_of: must be an ISO date-time with a time zone

```json
[
 {
  "op": "create_record",
  "node": 2,
  "shape": "code.profile",
  "cells": {
   "short": "Utilities",
   "summary": "Byte/text helpers and the exception hierarchy every other module raises.",
   "purpose": "Give the rest of the library safe byte<->text conversion, URL-safe base64, and one exception tree to raise and catch.",
   "core_idea": "want_bytes() normalizes str/bytes; base64_encode/decode wrap urlsafe base64 (stripping/restoring '=' padding). BadData is the root exception; BadSignature and BadPayload are its two branches.",
   "how_used": "Imported by every other module here; you mostly meet it through the exceptions it raises (BadSignature, BadPayload, SignatureExpired) rather than calling it directly.",
   "count": 2,
   "count_unit": "files",
   "language": "Python",
   "path": "src/itsdangerous/encoding.py, exc.py",
   "activity": "stable, no open issues",
   "as_of": "2026-12-12"
  },
  "source": "github:pallets/itsdangerous/src/itsdangerous/encoding.py",
  "derived_from": []
 }
]
```

## Event 23 at +31:54 (agent:1)

- Code: `cell.kind` (operation 0)
- Message: as_of: must be an ISO date-time with a time zone

```json
[
 {
  "op": "create_record",
  "node": 3,
  "shape": "code.profile",
  "cells": {
   "short": "Core primitive",
   "summary": "HMAC-signs and verifies bytes with a secret key and salt.",
   "purpose": "The base signing primitive: turn a bytes value into value+sep+signature and back, detecting tampering.",
   "core_idea": "sign() appends a base64-encoded HMAC-SHA1 signature after a separator; unsign() recomputes the signature with hmac.compare_digest and raises BadSignature on mismatch. Accepts a list of secret_keys for key rotation (newest first).",
   "how_used": "Rarely used directly — Serializer builds one internally via make_signer(). Use Signer yourself only to sign raw bytes with no serialization.",
   "count": 1,
   "count_unit": "file",
   "language": "Python",
   "path": "src/itsdangerous/signer.py",
   "activity": "stable, no open issues",
   "as_of": "2026-12-12"
  },
  "source": "github:pallets/itsdangerous/src/itsdangerous/signer.py",
  "derived_from": []
 }
]
```

## Event 24 at +31:57 (agent:1)

- Code: `cell.kind` (operation 0)
- Message: as_of: must be an ISO date-time with a time zone

```json
[
 {
  "op": "create_record",
  "node": 4,
  "shape": "code.profile",
  "cells": {
   "short": "Entry point",
   "summary": "Wraps Signer to sign and load arbitrary Python data, JSON by default.",
   "purpose": "Add serialization (object <-> bytes) on top of Signer's raw byte signing, so you can sign dicts, lists and the like.",
   "core_idea": "dumps() JSON-encodes the object then Signer.sign()s the bytes; loads() reverses it: Signer.unsign() first (raises BadSignature on tamper), then JSON-decodes (raises BadPayload on bad JSON). loads_unsafe() returns (valid, payload) instead of raising.",
   "how_used": "s = Serializer(key); s.dumps(obj) to mint a token, s.loads(token) to get the object back or raise.",
   "count": 2,
   "count_unit": "files",
   "language": "Python",
   "path": "src/itsdangerous/serializer.py, _json.py",
   "activity": "1 open issue (#389)",
   "as_of": "2026-12-12"
  },
  "source": "github:pallets/itsdangerous/src/itsdangerous/serializer.py",
  "derived_from": []
 }
]
```

## Event 25 at +31:59 (agent:1)

- Code: `cell.kind` (operation 0)
- Message: as_of: must be an ISO date-time with a time zone

```json
[
 {
  "op": "create_record",
  "node": 5,
  "shape": "code.profile",
  "cells": {
   "short": "Most-used API",
   "summary": "URLSafeSerializer / URLSafeTimedSerializer: Serializer output made URL/cookie-safe, compressed when it helps.",
   "purpose": "Make a Serializer's token safe to put in a URL or cookie, and optionally make it expire.",
   "core_idea": "Overrides dump_payload/load_payload to base64-url-encode the JSON (zlib-compressing first if that comes out shorter, marked with a leading '.'). URLSafeTimedSerializer additionally mixes in TimedSerializer so the token carries and checks a timestamp.",
   "how_used": "The README's own example: URLSafeSerializer(key, salt).dumps(dict) / .loads(token) — the class most users reach for first.",
   "count": 1,
   "count_unit": "file",
   "language": "Python",
   "path": "src/itsdangerous/url_safe.py",
   "activity": "stable, no open issues",
   "as_of": "2026-12-12"
  },
  "source": "github:pallets/itsdangerous/src/itsdangerous/url_safe.py",
  "derived_from": []
 }
]
```

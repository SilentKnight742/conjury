# Chat thread

**#63 action** at +14:45

> Read README, pyproject.toml, signer.py, timed.py, url_safe.py, exc.py, the test and docs trees, and the open issues. Built 7 areas, plus canvases for the root and each area.

**#64 reply** at +14:47

> The map is ready. Start with "How a token is made" on this page: four steps that run Serializers → URL-safe → Timed → Signing core. Timed signing answers your note: how max_age is checked, and what SignatureExpired carries (date_signed, payload). Enter any area to map its parts.

**#67 user** at +16:45

> How does key rotation work here?

**#70 action** at +16:59

> Read signer.py: mapped 3 parts (Signing algorithms, Key derivation and rotation, Sign and unsign).

**#71 reply** at +17:05 (reply to #67)

> Pass a list as secret_key, oldest to newest [1]. sign() always uses the last key. verify_signature walks reversed(secret_keys), derives a key from each, and accepts the first match, so tokens signed with an older key keep working until you drop that key from the list. unsign [2] only raises BadSignature once every key has failed. Detail is in the "Key derivation and rotation" part.

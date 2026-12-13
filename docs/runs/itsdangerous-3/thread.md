# Chat thread

**#64 reply** at +7:50

> The map is built: the root plus 5 areas (Signing, Timed signing, Serializers, Encoding and errors, Tests), each with a profile and a canvas. Your note on Timed signing is answered on that canvas: the max_age steps, the code that checks it, and what SignatureExpired carries. Since you want to contribute, the open issues are #429 and #389 (Serializers) and #420 (Tests), which already has an open fix PR, #428. On #429 and #389, maintainers have closed several low-effort PRs, so start with a careful test. Enter an area to map its parts.

**#69 action** at +101:55

> Mapped Signing from signer.py: 3 parts (Signer, Signing algorithms, Key handling), placed beside the sections they relate to.

**#70 user** at +103:53

> How does key rotation work here?

**#71 reply** at +103:58 (reply to #70)

> You pass `secret_key` as a list, oldest first. The newest key (the last one) signs every new token. When checking a token, `verify_signature` derives a key from each secret, newest first, and accepts the token if any of them matches (1, 2). To rotate, add the new key to the end of the list, then remove the old one once tokens signed with it have expired. Serializers pass the whole list down through `make_signer`, so this works the same way for `dumps`/`loads`.

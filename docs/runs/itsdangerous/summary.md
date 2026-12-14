# Summary

- Brief: I'm new to itsdangerous. Map it so I understand how it works and where things are. I know Python.
- Repo field as stored: `https://pallets/itsdangerous`
- Events: 129 from 11:36:51 to 12:25:04 UTC (48 min)

## Agent connections

| id | label | task | created | last seen | paused | calls | writes | outlines | messages | gaps |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Claude Code | - | +0:00 | +47:14 | +47:17 | 127 | 153 | 1 | 6 | 0 |

## Events by actor

| actor | applied | refused |
|---|---|---|
| agent:1 | 104 | 11 |
| user:2 | 14 | 0 |

## Applied operations

| op | count |
|---|---|
| create_record | 65 |
| place | 27 |
| link | 21 |
| create_node | 12 |
| create_section | 12 |
| set_cell | 10 |
| set_node | 7 |
| place_node_card | 4 |
| grant | 2 |
| create_space | 1 |

## Records by shape

| shape | count |
|---|---|
| code.profile | 13 |
| code.step | 11 |
| code.code_reference | 10 |
| core.message | 8 |
| core.visit | 7 |
| core.outline_item | 6 |
| code.guide | 3 |
| core.question | 2 |
| core.outline | 1 |
| core.brief | 1 |
| code.snippet | 1 |
| code.list | 1 |
| code.explanation | 1 |

## Node tree

```
itsdangerous  (code.repo, mapped, #1)
  Encoding & exceptions  (code.area, mapped, #2)
    Encoding helpers  (code.part, light, #6)
    Exceptions  (code.part, light, #7)
  Signer  (code.area, mapped, #3)
    Signing algorithms  (code.part, light, #8)
    Signer class  (code.part, light, #9)
  Serializer  (code.area, mapped, #4)
    Serializer class  (code.part, light, #10)
    _CompactJSON  (code.part, light, #11)
  URL-safe  (code.area, mapped, #5)
    URLSafeSerializerMixin  (code.part, mapped, #12)
    URLSafeSerializer / URLSafeTimedSerializer  (code.part, light, #13)
```

## Timeline

| # | at | actor | status | operations |
|---|---|---|---|---|
| 1 | +0:00 | user:2 | applied | create_space, grant, create_record |
| 2 | +0:00 | user:2 | applied | grant |
| 3 | +11:12 | agent:1 | applied | create_record, create_record |
| 4 | +12:35 | user:2 | applied | set_cell |
| 5 | +12:35 | user:2 | applied | set_cell |
| 6 | +12:35 | user:2 | applied | create_record |
| 7 | +13:08 | agent:1 | applied | create_record, create_record, create_record, create_record, create_record, create_record, create_record |
| 8 | +29:09 | user:2 | applied | set_cell, set_cell, set_cell, set_cell, set_cell, set_cell, set_cell, set_cell |
| 9 | +30:50 | agent:1 | applied | create_record |
| 10 | +30:53 | agent:1 | refused | create_node |
| 11 | +30:53 | agent:1 | refused | create_node, link |
| 12 | +30:54 | agent:1 | refused | create_node, link |
| 13 | +30:55 | agent:1 | refused | create_node, link |
| 14 | +30:55 | agent:1 | refused | create_node, link |
| 15 | +31:12 | agent:1 | applied | set_node |
| 16 | +31:15 | agent:1 | refused | create_node |
| 17 | +31:21 | agent:1 | applied | create_node, link |
| 18 | +31:24 | agent:1 | applied | create_node, link |
| 19 | +31:25 | agent:1 | applied | create_node, link |
| 20 | +31:25 | agent:1 | applied | create_node, link |
| 21 | +31:49 | agent:1 | refused | create_record |
| 22 | +31:51 | agent:1 | refused | create_record |
| 23 | +31:54 | agent:1 | refused | create_record |
| 24 | +31:57 | agent:1 | refused | create_record |
| 25 | +31:59 | agent:1 | refused | create_record |
| 26 | +32:02 | user:2 | applied | create_record |
| 27 | +32:05 | agent:1 | applied | create_record |
| 28 | +32:08 | agent:1 | applied | create_record |
| 29 | +32:11 | agent:1 | applied | create_record |
| 30 | +32:12 | user:2 | applied | create_record |
| 31 | +32:14 | agent:1 | applied | create_record |
| 32 | +32:18 | agent:1 | applied | create_record |
| 33 | +32:20 | user:2 | applied | create_record |
| 34 | +32:20 | agent:1 | applied | link |
| 35 | +32:21 | user:2 | applied | create_record |
| 36 | +32:22 | agent:1 | applied | link |
| 37 | +32:23 | agent:1 | applied | link |
| 38 | +32:24 | agent:1 | applied | link |
| 39 | +32:25 | agent:1 | applied | link |
| 40 | +32:31 | agent:1 | applied | create_record |
| 41 | +32:32 | agent:1 | applied | create_record |
| 42 | +32:33 | agent:1 | applied | create_record |
| 43 | +32:34 | agent:1 | applied | create_record |
| 44 | +32:37 | agent:1 | applied | create_section |
| 45 | +32:40 | agent:1 | applied | place, place, place, place |
| 46 | +32:44 | agent:1 | applied | create_record |
| 47 | +32:45 | agent:1 | applied | create_record |
| 48 | +32:46 | agent:1 | applied | create_record |
| 49 | +32:47 | agent:1 | applied | create_record |
| 50 | +32:49 | agent:1 | applied | create_section |
| 51 | +32:52 | agent:1 | applied | place, place, place, place |
| 52 | +33:03 | agent:1 | applied | create_record |
| 53 | +33:03 | agent:1 | applied | create_record |
| 54 | +33:04 | agent:1 | applied | create_record |
| 55 | +33:07 | agent:1 | applied | create_section |
| 56 | +33:09 | agent:1 | applied | place, place, place |
| 57 | +33:13 | agent:1 | applied | place_node_card |
| 58 | +33:13 | agent:1 | applied | place_node_card |
| 59 | +33:14 | agent:1 | applied | place_node_card |
| 60 | +33:14 | agent:1 | applied | place_node_card |
| 61 | +33:16 | agent:1 | applied | set_node |
| 62 | +33:26 | agent:1 | applied | create_record |
| 63 | +33:27 | agent:1 | applied | create_record |
| 64 | +33:29 | agent:1 | applied | create_record |
| 65 | +33:31 | agent:1 | applied | create_section |
| 66 | +33:33 | agent:1 | applied | place, place |
| 67 | +33:36 | agent:1 | applied | create_section |
| 68 | +33:38 | agent:1 | applied | place |
| 69 | +33:43 | agent:1 | applied | create_record |
| 70 | +33:44 | agent:1 | applied | create_record |
| 71 | +33:45 | agent:1 | applied | create_record |
| 72 | +33:47 | agent:1 | applied | create_record |
| 73 | +33:48 | agent:1 | applied | create_record |
| 74 | +33:50 | agent:1 | applied | create_section |
| 75 | +33:52 | agent:1 | applied | place |
| 76 | +33:55 | agent:1 | applied | create_section |
| 77 | +33:57 | agent:1 | applied | place, place, place, place |
| 78 | +34:01 | agent:1 | applied | create_record |
| 79 | +34:02 | agent:1 | applied | create_record |
| 80 | +34:03 | agent:1 | applied | create_record |
| 81 | +34:04 | user:2 | applied | create_record |
| 82 | +34:05 | agent:1 | applied | create_record |
| 83 | +34:06 | agent:1 | applied | create_record |
| 84 | +34:11 | agent:1 | applied | create_section |
| 85 | +34:15 | agent:1 | applied | place, place |
| 86 | +34:18 | agent:1 | applied | create_section |
| 87 | +34:20 | agent:1 | applied | place, place, place |
| 88 | +34:25 | agent:1 | applied | create_record |
| 89 | +34:27 | agent:1 | applied | create_record |
| 90 | +34:28 | user:2 | applied | create_record |
| 91 | +34:29 | agent:1 | applied | create_section |
| 92 | +34:31 | agent:1 | applied | place |
| 93 | +34:34 | agent:1 | applied | create_section |
| 94 | +34:36 | agent:1 | applied | place |
| 95 | +34:42 | agent:1 | applied | create_record |
| 96 | +35:24 | agent:1 | applied | create_node, link |
| 97 | +35:25 | agent:1 | applied | create_node, link |
| 98 | +35:26 | agent:1 | applied | create_node, link |
| 99 | +35:27 | agent:1 | applied | create_node, link |
| 100 | +35:27 | agent:1 | applied | create_node, link |
| 101 | +35:28 | agent:1 | applied | create_node, link |
| 102 | +35:29 | agent:1 | applied | create_node, link |
| 103 | +35:29 | agent:1 | applied | create_node, link |
| 104 | +36:03 | agent:1 | applied | create_record |
| 105 | +36:05 | agent:1 | applied | create_record |
| 106 | +36:07 | agent:1 | applied | create_record |
| 107 | +36:10 | agent:1 | applied | create_record |
| 108 | +36:12 | agent:1 | applied | create_record |
| 109 | +36:14 | agent:1 | applied | create_record |
| 110 | +36:17 | agent:1 | applied | create_record |
| 111 | +36:19 | agent:1 | applied | create_record |
| 112 | +36:22 | agent:1 | applied | link |
| 113 | +36:23 | agent:1 | applied | link |
| 114 | +36:24 | agent:1 | applied | link |
| 115 | +36:25 | agent:1 | applied | link |
| 116 | +36:29 | user:2 | applied | create_record |
| 117 | +36:29 | agent:1 | applied | set_node |
| 118 | +36:29 | agent:1 | applied | set_node |
| 119 | +36:30 | agent:1 | applied | set_node |
| 120 | +36:30 | agent:1 | applied | set_node |
| 121 | +36:37 | agent:1 | applied | create_record |
| 122 | +36:38 | agent:1 | applied | create_record |
| 123 | +36:39 | agent:1 | applied | create_record |
| 124 | +36:40 | agent:1 | applied | create_record |
| 125 | +37:08 | agent:1 | applied | create_record |
| 126 | +37:12 | agent:1 | applied | create_section |
| 127 | +37:14 | agent:1 | applied | place |
| 128 | +37:17 | agent:1 | applied | set_node |
| 129 | +48:12 | user:2 | applied | create_record |

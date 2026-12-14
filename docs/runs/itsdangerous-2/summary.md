# Summary

- Brief: I'm new to itsdangerous. Map it so I understand how it works and where things are. I know Python.
- Repo field as stored: `https://github.com/pallets/itsdangerous`
- Events: 139 from 15:41:29 to 15:58:35 UTC (17 min)

## Agent connections

| id | label | task | created | last seen | paused | calls | writes | outlines | messages | gaps |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Claude Code | - | +0:00 | +27:01 | +27:05 | 142 | 177 | 1 | 4 | 0 |

## Events by actor

| actor | applied | refused |
|---|---|---|
| agent:1 | 134 | 0 |
| user:4 | 5 | 0 |

## Applied operations

| op | count |
|---|---|
| create_record | 71 |
| place | 44 |
| link | 31 |
| create_section | 20 |
| set_cell | 11 |
| create_node | 10 |
| place_node_card | 3 |
| grant | 2 |
| create_space | 1 |
| set_node | 1 |

## Records by shape

| shape | count |
|---|---|
| code.code_reference | 15 |
| code.profile | 11 |
| core.outline_item | 9 |
| code.step | 8 |
| core.message | 5 |
| code.guide | 4 |
| code.snippet | 3 |
| code.list | 3 |
| code.issue | 3 |
| code.explanation | 3 |
| code.change | 3 |
| core.visit | 1 |
| core.outline | 1 |
| core.brief | 1 |
| code.person | 1 |

## Node tree

```
itsdangerous  (code.repo, mapped, #1)
  Signing core  (code.area, mapped, #2)
    Signing algorithms  (code.part, light, #9)
    Key derivation and rotation  (code.part, light, #10)
    Sign and unsign  (code.part, light, #11)
  Serializers  (code.area, light, #3)
  Timed signing  (code.area, light, #4)
  URL-safe serializers  (code.area, light, #5)
  Tests  (code.area, light, #6)
  Docs  (code.area, light, #7)
  Build and CI  (code.area, light, #8)
```

## Timeline

| # | at | actor | status | operations |
|---|---|---|---|---|
| 1 | +0:00 | user:4 | applied | create_space, grant, create_record |
| 2 | +0:00 | user:4 | applied | grant |
| 3 | +7:11 | agent:1 | applied | create_record, create_record, create_record, create_record, create_record, create_record, create_record, create_record, create_record, create_record |
| 4 | +11:00 | user:4 | applied | set_cell, set_cell, set_cell, set_cell, set_cell, set_cell, set_cell, set_cell, set_cell, set_cell, set_cell |
| 5 | +11:10 | agent:1 | applied | create_node, link |
| 6 | +11:11 | agent:1 | applied | create_node, link |
| 7 | +11:12 | agent:1 | applied | create_node, link |
| 8 | +11:12 | agent:1 | applied | create_node, link |
| 9 | +11:13 | agent:1 | applied | create_node, link |
| 10 | +11:14 | agent:1 | applied | create_node, link |
| 11 | +11:14 | agent:1 | applied | create_node, link |
| 12 | +11:21 | agent:1 | applied | create_record |
| 13 | +11:25 | agent:1 | applied | create_record |
| 14 | +11:28 | agent:1 | applied | create_record |
| 15 | +11:32 | agent:1 | applied | create_record |
| 16 | +11:36 | agent:1 | applied | create_record |
| 17 | +11:39 | agent:1 | applied | create_record |
| 18 | +11:41 | agent:1 | applied | create_record |
| 19 | +11:45 | agent:1 | applied | create_record |
| 20 | +11:49 | agent:1 | applied | link |
| 21 | +11:50 | agent:1 | applied | link |
| 22 | +11:51 | agent:1 | applied | link |
| 23 | +11:53 | agent:1 | applied | link |
| 24 | +11:54 | agent:1 | applied | link |
| 25 | +11:55 | agent:1 | applied | link |
| 26 | +11:56 | agent:1 | applied | link |
| 27 | +11:58 | agent:1 | applied | link |
| 28 | +11:59 | agent:1 | applied | link |
| 29 | +12:00 | agent:1 | applied | link |
| 30 | +12:02 | agent:1 | applied | link |
| 31 | +12:03 | agent:1 | applied | link |
| 32 | +12:07 | agent:1 | applied | create_section |
| 33 | +12:09 | agent:1 | applied | create_section |
| 34 | +12:11 | agent:1 | applied | create_section |
| 35 | +12:12 | agent:1 | applied | create_section |
| 36 | +12:14 | agent:1 | applied | create_section |
| 37 | +12:15 | agent:1 | applied | create_section |
| 38 | +12:20 | agent:1 | applied | create_record |
| 39 | +12:21 | agent:1 | applied | create_record |
| 40 | +12:23 | agent:1 | applied | create_record |
| 41 | +12:24 | agent:1 | applied | create_record |
| 42 | +12:25 | agent:1 | applied | create_record |
| 43 | +12:26 | agent:1 | applied | create_record |
| 44 | +12:28 | agent:1 | applied | create_record |
| 45 | +12:29 | agent:1 | applied | create_record |
| 46 | +12:30 | agent:1 | applied | create_record |
| 47 | +12:32 | agent:1 | applied | create_record |
| 48 | +12:33 | agent:1 | applied | create_record |
| 49 | +12:34 | agent:1 | applied | create_record |
| 50 | +12:35 | agent:1 | applied | create_record |
| 51 | +12:36 | agent:1 | applied | create_record |
| 52 | +12:38 | agent:1 | applied | create_record |
| 53 | +12:40 | agent:1 | applied | create_record |
| 54 | +12:41 | agent:1 | applied | create_record |
| 55 | +12:43 | agent:1 | applied | place |
| 56 | +12:45 | agent:1 | applied | place, place, place, place |
| 57 | +12:46 | agent:1 | applied | place, place, place, place, place |
| 58 | +12:47 | agent:1 | applied | place, place, place, place |
| 59 | +12:48 | agent:1 | applied | place, place, place |
| 60 | +12:49 | agent:1 | applied | place |
| 61 | +12:52 | agent:1 | applied | link |
| 62 | +12:54 | agent:1 | applied | link |
| 63 | +12:55 | agent:1 | applied | link |
| 64 | +12:56 | agent:1 | applied | link |
| 65 | +13:14 | agent:1 | applied | create_section |
| 66 | +13:16 | agent:1 | applied | create_record |
| 67 | +13:17 | agent:1 | applied | create_record |
| 68 | +13:19 | agent:1 | applied | create_record |
| 69 | +13:20 | agent:1 | applied | create_record |
| 70 | +13:23 | agent:1 | applied | create_record |
| 71 | +13:25 | agent:1 | applied | create_record |
| 72 | +13:27 | agent:1 | applied | create_record |
| 73 | +13:30 | agent:1 | applied | place, place, place, place |
| 74 | +13:31 | agent:1 | applied | create_section |
| 75 | +13:32 | agent:1 | applied | create_record |
| 76 | +13:34 | agent:1 | applied | create_record |
| 77 | +13:36 | agent:1 | applied | place, place, place |
| 78 | +13:37 | agent:1 | applied | create_section |
| 79 | +13:40 | agent:1 | applied | place, place |
| 80 | +13:41 | agent:1 | applied | create_record |
| 81 | +13:42 | agent:1 | applied | create_record |
| 82 | +13:45 | agent:1 | applied | create_record |
| 83 | +13:47 | agent:1 | applied | create_record |
| 84 | +13:49 | agent:1 | applied | create_section |
| 85 | +13:51 | agent:1 | applied | place, place |
| 86 | +13:52 | agent:1 | applied | create_section |
| 87 | +13:54 | agent:1 | applied | place, place |
| 88 | +13:58 | agent:1 | applied | create_record |
| 89 | +13:59 | agent:1 | applied | create_record |
| 90 | +14:00 | agent:1 | applied | create_record |
| 91 | +14:02 | agent:1 | applied | create_record |
| 92 | +14:03 | agent:1 | applied | create_record |
| 93 | +14:05 | agent:1 | applied | create_record |
| 94 | +14:07 | agent:1 | applied | create_record |
| 95 | +14:09 | agent:1 | applied | create_record |
| 96 | +14:11 | agent:1 | applied | create_record |
| 97 | +14:12 | agent:1 | applied | create_record |
| 98 | +14:15 | agent:1 | applied | create_record |
| 99 | +14:16 | agent:1 | applied | create_record |
| 100 | +14:17 | agent:1 | applied | create_record |
| 101 | +14:20 | agent:1 | applied | create_section |
| 102 | +14:21 | agent:1 | applied | create_section |
| 103 | +14:22 | agent:1 | applied | create_section |
| 104 | +14:23 | agent:1 | applied | create_section |
| 105 | +14:24 | agent:1 | applied | create_section |
| 106 | +14:26 | agent:1 | applied | place, place, place |
| 107 | +14:27 | agent:1 | applied | place |
| 108 | +14:28 | agent:1 | applied | place |
| 109 | +14:28 | agent:1 | applied | place |
| 110 | +14:29 | agent:1 | applied | place, place |
| 111 | +14:33 | agent:1 | applied | create_section |
| 112 | +14:34 | agent:1 | applied | create_section |
| 113 | +14:35 | agent:1 | applied | create_section |
| 114 | +14:37 | agent:1 | applied | create_section |
| 115 | +14:38 | agent:1 | applied | place |
| 116 | +14:39 | agent:1 | applied | place, place |
| 117 | +14:39 | agent:1 | applied | place |
| 118 | +14:40 | agent:1 | applied | link |
| 119 | +14:41 | agent:1 | applied | link |
| 120 | +14:44 | agent:1 | applied | place |
| 121 | +14:45 | agent:1 | applied | create_record |
| 122 | +14:47 | agent:1 | applied | create_record |
| 123 | +16:33 | user:4 | applied | create_record |
| 124 | +16:38 | agent:1 | applied | create_node, link |
| 125 | +16:38 | agent:1 | applied | create_node, link |
| 126 | +16:39 | agent:1 | applied | create_node, link |
| 127 | +16:44 | agent:1 | applied | create_record |
| 128 | +16:45 | user:4 | applied | create_record |
| 129 | +16:47 | agent:1 | applied | create_record |
| 130 | +16:50 | agent:1 | applied | create_record |
| 131 | +16:51 | agent:1 | applied | link |
| 132 | +16:52 | agent:1 | applied | link |
| 133 | +16:53 | agent:1 | applied | link |
| 134 | +16:57 | agent:1 | applied | place_node_card |
| 135 | +16:57 | agent:1 | applied | place_node_card |
| 136 | +16:57 | agent:1 | applied | place_node_card |
| 137 | +16:58 | agent:1 | applied | set_node |
| 138 | +16:59 | agent:1 | applied | create_record |
| 139 | +17:05 | agent:1 | applied | create_record |

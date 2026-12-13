# Summary

- Brief: I'm new to itsdangerous. Map it so I understand how it works and where things are. I know Python.
- Repo field as stored: `https://github.com/pallets/itsdangerous`
- Events: 147 from 16:29:56 to 18:13:54 UTC (103 min)

## Agent connections

| id | label | task | created | last seen | paused | calls | writes | outlines | messages | gaps |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Claude Code | - | +0:00 | +113:53 | +113:58 | 155 | 182 | 1 | 3 | 0 |

## Events by actor

| actor | applied | refused |
|---|---|---|
| agent:1 | 140 | 0 |
| user:1 | 7 | 0 |

## Applied operations

| op | count |
|---|---|
| create_record | 71 |
| place | 48 |
| link | 33 |
| create_section | 21 |
| set_cell | 10 |
| create_node | 8 |
| place_node_card | 3 |
| grant | 2 |
| create_space | 1 |
| set_node | 1 |

## Records by shape

| shape | count |
|---|---|
| code.step | 16 |
| code.code_reference | 16 |
| code.profile | 9 |
| core.outline_item | 6 |
| core.message | 4 |
| code.explanation | 4 |
| code.issue | 3 |
| core.question | 2 |
| code.guide | 2 |
| code.change | 2 |
| core.visit | 1 |
| core.outline | 1 |
| core.brief | 1 |
| code.snippet | 1 |
| code.pull_request | 1 |
| code.person | 1 |
| code.list | 1 |

## Node tree

```
itsdangerous  (code.repo, mapped, #1)
  Signing  (code.area, mapped, #2)
    Signer  (code.part, light, #7)
    Signing algorithms  (code.part, light, #8)
    Key handling  (code.part, light, #9)
  Timed signing  (code.area, light, #3)
  Serializers  (code.area, light, #4)
  Encoding and errors  (code.area, light, #5)
  Tests  (code.area, light, #6)
```

## Timeline

| # | at | actor | status | operations |
|---|---|---|---|---|
| 1 | +0:00 | user:1 | applied | create_space, grant, create_record |
| 2 | +0:00 | user:1 | applied | grant |
| 3 | +2:41 | agent:1 | applied | create_record, create_record |
| 4 | +3:03 | user:1 | applied | set_cell |
| 5 | +3:03 | user:1 | applied | set_cell |
| 6 | +3:19 | agent:1 | applied | create_record, create_record, create_record, create_record, create_record, create_record, create_record |
| 7 | +3:42 | user:1 | applied | set_cell, set_cell, set_cell, set_cell, set_cell, set_cell, set_cell, set_cell |
| 8 | +3:46 | agent:1 | applied | create_node, link |
| 9 | +3:47 | agent:1 | applied | create_node, link |
| 10 | +3:48 | agent:1 | applied | create_node, link |
| 11 | +3:48 | agent:1 | applied | create_node, link |
| 12 | +3:49 | agent:1 | applied | create_node, link |
| 13 | +4:00 | agent:1 | applied | create_record |
| 14 | +4:04 | agent:1 | applied | create_record |
| 15 | +4:07 | agent:1 | applied | create_record |
| 16 | +4:11 | agent:1 | applied | create_record |
| 17 | +4:15 | agent:1 | applied | create_record |
| 18 | +4:18 | agent:1 | applied | create_record |
| 19 | +4:22 | agent:1 | applied | link |
| 20 | +4:24 | agent:1 | applied | link |
| 21 | +4:25 | agent:1 | applied | link |
| 22 | +4:26 | agent:1 | applied | link |
| 23 | +4:28 | agent:1 | applied | link |
| 24 | +4:29 | agent:1 | applied | link |
| 25 | +4:30 | agent:1 | applied | link |
| 26 | +4:31 | agent:1 | applied | link |
| 27 | +4:33 | agent:1 | applied | link |
| 28 | +4:34 | agent:1 | applied | link |
| 29 | +4:40 | agent:1 | applied | create_record |
| 30 | +4:41 | agent:1 | applied | create_record |
| 31 | +4:43 | agent:1 | applied | create_record |
| 32 | +4:44 | agent:1 | applied | create_record |
| 33 | +4:46 | agent:1 | applied | create_record |
| 34 | +4:47 | agent:1 | applied | create_record |
| 35 | +4:48 | agent:1 | applied | create_record |
| 36 | +4:50 | agent:1 | applied | create_record |
| 37 | +4:51 | agent:1 | applied | create_record |
| 38 | +4:52 | agent:1 | applied | create_record |
| 39 | +4:53 | agent:1 | applied | create_record |
| 40 | +4:55 | agent:1 | applied | create_record |
| 41 | +4:56 | agent:1 | applied | create_record |
| 42 | +4:58 | agent:1 | applied | create_section |
| 43 | +5:00 | agent:1 | applied | place |
| 44 | +5:01 | agent:1 | applied | create_section |
| 45 | +5:04 | agent:1 | applied | place, place, place, place |
| 46 | +5:05 | agent:1 | applied | create_section |
| 47 | +5:08 | agent:1 | applied | place, place, place, place |
| 48 | +5:09 | agent:1 | applied | create_section |
| 49 | +5:10 | agent:1 | applied | create_section |
| 50 | +5:11 | agent:1 | applied | create_section |
| 51 | +5:13 | agent:1 | applied | place, place |
| 52 | +5:14 | agent:1 | applied | place, place |
| 53 | +5:14 | agent:1 | applied | place |
| 54 | +5:29 | agent:1 | applied | create_record |
| 55 | +5:32 | agent:1 | applied | create_record |
| 56 | +5:34 | agent:1 | applied | create_record |
| 57 | +5:35 | agent:1 | applied | create_record |
| 58 | +5:37 | agent:1 | applied | create_record |
| 59 | +5:38 | agent:1 | applied | create_record |
| 60 | +5:39 | agent:1 | applied | create_record |
| 61 | +5:41 | agent:1 | applied | create_record |
| 62 | +5:42 | agent:1 | applied | create_record |
| 63 | +5:45 | agent:1 | applied | create_section |
| 64 | +5:48 | agent:1 | applied | place, place, place, place |
| 65 | +5:49 | agent:1 | applied | create_section |
| 66 | +5:51 | agent:1 | applied | place, place, place |
| 67 | +5:52 | agent:1 | applied | create_section |
| 68 | +5:55 | agent:1 | applied | place, place |
| 69 | +5:56 | agent:1 | applied | link |
| 70 | +5:57 | agent:1 | applied | link |
| 71 | +5:58 | agent:1 | applied | link |
| 72 | +6:11 | agent:1 | applied | create_record |
| 73 | +6:13 | agent:1 | applied | create_record |
| 74 | +6:14 | agent:1 | applied | create_record |
| 75 | +6:16 | agent:1 | applied | create_record |
| 76 | +6:17 | agent:1 | applied | create_record |
| 77 | +6:19 | agent:1 | applied | create_record |
| 78 | +6:21 | agent:1 | applied | create_record |
| 79 | +6:22 | agent:1 | applied | create_record |
| 80 | +6:25 | agent:1 | applied | create_section |
| 81 | +6:28 | agent:1 | applied | place, place, place, place |
| 82 | +6:29 | agent:1 | applied | create_section |
| 83 | +6:30 | agent:1 | applied | create_section |
| 84 | +6:31 | agent:1 | applied | create_section |
| 85 | +6:33 | agent:1 | applied | place |
| 86 | +6:34 | agent:1 | applied | place, place |
| 87 | +6:35 | agent:1 | applied | place |
| 88 | +6:35 | agent:1 | applied | link |
| 89 | +6:39 | agent:1 | applied | create_record |
| 90 | +6:40 | agent:1 | applied | create_record |
| 91 | +6:41 | agent:1 | applied | create_record |
| 92 | +6:43 | agent:1 | applied | create_record |
| 93 | +6:44 | agent:1 | applied | create_record |
| 94 | +6:46 | agent:1 | applied | create_record |
| 95 | +6:48 | agent:1 | applied | create_record |
| 96 | +6:52 | agent:1 | applied | create_section |
| 97 | +6:56 | agent:1 | applied | place, place, place, place |
| 98 | +6:57 | agent:1 | applied | create_section |
| 99 | +6:58 | agent:1 | applied | create_section |
| 100 | +7:00 | agent:1 | applied | place, place |
| 101 | +7:01 | agent:1 | applied | place |
| 102 | +7:03 | agent:1 | applied | create_record |
| 103 | +7:04 | agent:1 | applied | create_record |
| 104 | +7:06 | agent:1 | applied | create_record |
| 105 | +7:08 | agent:1 | applied | create_record |
| 106 | +7:11 | agent:1 | applied | create_section |
| 107 | +7:13 | agent:1 | applied | place, place |
| 108 | +7:14 | agent:1 | applied | create_section |
| 109 | +7:15 | agent:1 | applied | create_section |
| 110 | +7:18 | agent:1 | applied | place |
| 111 | +7:19 | agent:1 | applied | place |
| 112 | +7:20 | agent:1 | applied | link |
| 113 | +7:22 | agent:1 | applied | create_record |
| 114 | +7:23 | agent:1 | applied | create_record |
| 115 | +7:25 | agent:1 | applied | create_record |
| 116 | +7:27 | agent:1 | applied | create_record |
| 117 | +7:29 | agent:1 | applied | create_record |
| 118 | +7:30 | agent:1 | applied | create_record |
| 119 | +7:34 | agent:1 | applied | create_section |
| 120 | +7:36 | agent:1 | applied | place, place, place, place, place |
| 121 | +7:37 | agent:1 | applied | create_section |
| 122 | +7:38 | agent:1 | applied | link |
| 123 | +7:39 | agent:1 | applied | link |
| 124 | +7:41 | agent:1 | applied | link |
| 125 | +7:42 | agent:1 | applied | link |
| 126 | +7:43 | agent:1 | applied | link |
| 127 | +7:44 | agent:1 | applied | link |
| 128 | +7:45 | agent:1 | applied | link |
| 129 | +7:48 | agent:1 | applied | place |
| 130 | +7:50 | agent:1 | applied | create_record |
| 131 | +9:32 | user:1 | applied | create_record |
| 132 | +101:34 | agent:1 | applied | create_node, link |
| 133 | +101:35 | agent:1 | applied | create_node, link |
| 134 | +101:36 | agent:1 | applied | create_node, link |
| 135 | +101:40 | agent:1 | applied | create_record |
| 136 | +101:43 | agent:1 | applied | create_record |
| 137 | +101:46 | agent:1 | applied | create_record |
| 138 | +101:47 | agent:1 | applied | link |
| 139 | +101:49 | agent:1 | applied | link |
| 140 | +101:50 | agent:1 | applied | link |
| 141 | +101:52 | agent:1 | applied | place_node_card |
| 142 | +101:53 | agent:1 | applied | place_node_card |
| 143 | +101:53 | agent:1 | applied | place_node_card |
| 144 | +101:54 | agent:1 | applied | set_node |
| 145 | +101:55 | agent:1 | applied | create_record |
| 146 | +103:53 | user:1 | applied | create_record |
| 147 | +103:58 | agent:1 | applied | create_record |

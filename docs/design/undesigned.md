# Screens without a design

Screens the app shows that `docs/design/` doesn't draw, built from the kit
and `rules.md` (CLAUDE.md, "Screens without a design"). The G3 list is in
`archive/undesigned-g3.md`.

| Screen | Where it appears | Notes |
|---|---|---|
| New space, brief, connect, questions, outline | `/new`, `/spaces/:id` before an outline is approved | Carried over from G3 with its own styles (`frontend/src/legacy.css`, G3 tokens). Restyled with the IDE frame later. Screenshots: `docs/screenshots/g3/01`–`03`. |
| Home (your spaces) | `/` | Carried over from G3. |
| Delete requests | over the frame when the agent asks to delete something | Carried over from G3 (`canvas/Overlays.tsx`); its place in the frame comes with the info cards at checkpoint 2. |
| Gap log, event inspector | `/spaces/:id/dev/gaps`, `/spaces/:id/dev/events` | Developer screens: plain but tidy. |
| "Not possible yet" object | a canvas object whose block the app doesn't have | A card with "?" and the missing block's key; `blocks/blocks.tsx`. |
| Fold bar | a section you sized when what's in it doesn't fit | "+N objects · sized by you · Grow to fit". The design's text says "+N from Claude Code"; the app counts every object that doesn't fit, whoever added it. |

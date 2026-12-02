# Undesigned screens and differences from the design

Screens built without a design (from the kit, following `rules.md`) are
listed here with a screenshot and where they appear. Places where the build
departs from the designed screens are listed too, with the reason.

## Differences from the design

### Connect an agent: address and command (screen 1, `01-new-space.png`)

Decided in G2 (2026-12-03); the card is built in G3.

- **Port.** The design shows `http://localhost:4317/mcp`. Conjury serves MCP
  on the API's own port: `http://127.0.0.1:8000/mcp`. Port 4317 is the
  OpenTelemetry collector's (OTLP gRPC) port, so it is not used.
- **Host.** `127.0.0.1` rather than `localhost`: the server binds to
  `127.0.0.1` only.
- **The command carries a token.** Each connection belongs to one space and
  has its own token, shown once. The command in the card becomes:

  ```
  claude mcp add --transport http conjury http://127.0.0.1:8000/mcp \
    --header "Authorization: Bearer cj_…"
  ```

  The card should say that Claude Code stores this header in plain text in
  its config, and that removing the connection in Conjury revokes the token.
  It needs a "Remove connection" control next to the status.

## Undesigned screens

None yet (G3 adds the developer screens here).

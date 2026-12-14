# Server log

The API server ran from `backend/run-itsdangerous-2.log` (1754 lines; nothing in it is secret: no tokens or visitor ids are logged).

| status | requests |
|---|---|
| 200 | 1739 |
| 201 | 3 |
| 404 | 5 |

Every line that is not a success. The 404s on `/` and `/favicon.ico` are the browser pane opening the API port; the two `layer-canvas` 404s are a wrong URL typed while checking the run (the route is `/layer/canvas`). No request from the app or from Claude Code failed.

```
INFO:     127.0.0.1:51166 - "GET / HTTP/1.1" 404 Not Found
INFO:     127.0.0.1:51182 - "HEAD / HTTP/1.1" 404 Not Found
INFO:     127.0.0.1:51166 - "GET /favicon.ico HTTP/1.1" 404 Not Found
INFO:     127.0.0.1:41198 - "GET /api/nodes/1/layer-canvas HTTP/1.1" 404 Not Found
INFO:     127.0.0.1:41202 - "GET /api/nodes/4/layer-canvas HTTP/1.1" 404 Not Found
```

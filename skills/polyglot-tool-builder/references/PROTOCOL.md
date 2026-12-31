# Polyglot tool protocol (Octopussy, Mercury-compatible)

## tool.json

| Field | Required | Meaning |
|---|---|---|
| name | yes | `^[a-zA-Z0-9_-]{1,64}$` |
| description | yes | What the tool does and when to use it (the model reads it) |
| parameters | no | JSON Schema object; default `{"type":"object","properties":{}}` |
| command | yes | argv list, e.g. `["python3", "main.py"]` or `["./main"]` |
| build | no | argv list run once when `command[0]` (a `./` path) is missing |
| risk | no | `safe`, `moderate` (default) or `dangerous` (needs approval) |
| timeoutMs | no | 100 to 600000, default 30000 |
| requires | no | programs that must be on PATH |
| untrustedOutput | no | true when the output contains third-party text |
| maxOutputChars | no | output limit, default 20000 |

## Call
- stdin: the arguments as one JSON object, validated against `parameters`.
- stdout: `{"content": "<text>", "isError": false, "data": {...}}` or plain text.
- exit code other than 0: error; stderr becomes the error text.
- working directory: the tool folder; `OCTOPUSSY_WORKDIR` names the agent workspace.

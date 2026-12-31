---
name: polyglot-tool-builder
description: Build a new Octopussy tool in Python, JavaScript, Bash, C or any other language (tool.json plus executable). Use when the user asks for a new tool, a tool in a specific programming language, or a Mercury-compatible tool folder.
license: MIT
compatibility: Needs the interpreter or compiler of the chosen language on PATH.
metadata:
  author: octopussy
  version: "1.0"
allowed-tools: file_write file_read file_list
---
# Build a polyglot tool

## When to use
The user wants a capability that no registered tool offers, or asks for a tool in a
particular language.

## Steps
1. Pick a name: lowercase letters, digits, `_` or `-`, at most 64 characters.
2. Read `references/PROTOCOL.md` (read_skill_resource) for the manifest fields and the
   stdin/stdout protocol.
3. Write `tools/<name>/tool.json`: name, description (what it does and when to use it),
   `parameters` as a JSON Schema object with a description per property, `command` as an
   argv list, `risk` (`safe` only for read-only tools), `timeoutMs`, `requires`.
4. Write the program next to the manifest. It reads one JSON object from stdin and prints
   `{"content": "...", "isError": false}` or plain text.
5. Tell the user to check the tool and load it with `octopussy tools --dir tools`.
   Octopussy pins the folder by SHA-256; a changed file needs a reload.

## Pitfalls
- No shell pipelines in `command`; it runs without a shell.
- The tool gets no API keys from the environment.
- Never mark a tool `safe` when it writes files or contacts the network.

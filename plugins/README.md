# plugins/

Python files in this folder are loaded automatically when Octopussy starts
(`octopussy ui`, `serve`, `run`, `agent`, `team`, `mcp`). Set `plugins_enabled: false`
to switch this off, or `plugins_dir` / `OCTOPUSSY_PLUGINS_DIR` to use another folder.

A plugin file may export:

| Attribute | Content | Effect |
|---|---|---|
| `octopussy_tools` | list of `@tool` functions or `BaseTool` objects | tools for every agent, checked by the harness like built-in tools |
| `octopussy_providers` | `{"name": BaseLLMProvider subclass}` | selectable with `llm.provider: "name"` (constructor gets `model`, `base_url`, `api_key` if it accepts them) |
| `octopussy_channels` | `{"name": BaseChannelAdapter object}` | registered in the channel gateway; the background listener answers its messages |

A plugin that fails to import is skipped and reported (`octopussy doctor`, start log);
the other plugins still load. Plugins are Python code with the rights of the Octopussy
process: only put files here that you trust.

Example: `cp examples/plugins/text_stats_plugin.py plugins/`.

Everything in this folder except this README is ignored by git.

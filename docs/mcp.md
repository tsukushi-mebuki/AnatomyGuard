# Local MCP Server Guide

AnatomyGuard includes a **zero-cost, offline, read-only local MCP server** (stdio transport) so AI agents and IDE assistants (Claude Desktop, Cursor, Antigravity, etc.) can validate and self-correct poses directly.

---

## 1. Installation

Install AnatomyGuard with the optional `mcp` extra:

```bash
pip install -e ".[mcp]"
```

This exposes both:
* `anatomy-guard-mcp` (dedicated entrypoint)
* `anatomy-guard mcp` (CLI subcommand)

---

## 2. Client Configuration

Add AnatomyGuard to your MCP client configuration (e.g., `claude_desktop_config.json`, Cursor MCP settings, or Antigravity MCP config):

```json
{
  "mcpServers": {
    "anatomy-guard": {
      "command": "anatomy-guard-mcp"
    }
  }
}
```

If running from a local virtual environment (Windows example):

```json
{
  "mcpServers": {
    "anatomy-guard": {
      "command": "C:/Users/tsukushi/develop/AnatomyGuard/.venv/Scripts/anatomy-guard-mcp.exe"
    }
  }
}
```

### Opting Into Custom Rules (`--rules-dir`)

By default, only verified built-in rules (`spec/rules/`) are exposed. To also expose custom YAML rulesets (e.g., stylized anime proportions), pass an explicit sandbox directory:

```json
{
  "mcpServers": {
    "anatomy-guard": {
      "command": "anatomy-guard-mcp",
      "args": ["--rules-dir", "/path/to/my-custom-rules"]
    }
  }
}
```

---

## 3. Exposed Tools

| Tool | Purpose |
| :--- | :--- |
| `list_rulesets()` | Lists all permitted ruleset IDs, versions, and joint/constraint counts. |
| `describe_ruleset(ruleset="human_standard")` | Returns exact joint keys (`left_*` / `right_*`), axis sign conventions (`positive`/`negative`), hard & comfort limits, and active dynamic constraints. |
| `validate_pose(joints, ruleset="human_standard", strict=False, pose_id=None)` | Validates joint angles (in degrees) and returns `status`, `passed`, `violations` (with anatomical `rationale`), and a clamped `suggested_pose` for immediate self-correction. |

### Recommended Agent Loop

1. Call `describe_ruleset` once to learn the exact joint/axis names and signs.
2. Generate candidate joint angles and call `validate_pose`.
3. If `passed` is `false`, inspect `violations[].rationale` or adopt `suggested_pose`, then re-validate.

---

## 4. Security Model

Because the server runs locally on the user's machine, it follows a strict minimal-privilege design:

* **No network access**: Runs 100% offline; pose data never leaves the local machine.
* **No shell execution or file writes**: Pure, stateless validation math only.
* **No arbitrary file paths**: Tool arguments only accept strict ruleset IDs (`^[a-z][a-z0-9_-]*$`). Path traversal (`../`, absolute paths, drive letters) is rejected immediately.
* **Sandboxed `extends` / `includes`**: Even when `--rules-dir` is enabled, every transitively referenced YAML file must resolve inside either the built-in `spec/rules/` directory or the explicitly permitted `--rules-dir`.
* **Payload bounds**: Limits joint and axis counts per request to prevent malformed oversized inputs.

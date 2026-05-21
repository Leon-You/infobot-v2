# Infobot v2

LangGraph-based CLI agent skeleton with extension points for skills and MCP tools.

## Layout

```text
app/
├── cli.py              # CLI conversation loop
├── config.py           # env and config loading
├── agent/              # LangGraph orchestration
├── llm/                # chat model factory
├── skills/             # skill loader and registry
├── mcp/                # MCP config and adapter layer
├── tools/              # local tools
└── memory/             # conversation memory implementations
```

## Run

Set the model environment in `.env`:

```bash
OPENROUTER_API_KEY=...
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
INFOBOT_MODEL=openai/gpt-5.2
```

Start the CLI:

```bash
uv run infobot
```

or:

```bash
uv run python main.py
```

## Skills

Built-in skills live under:

```text
app/skills/builtin/<skill-name>/SKILL.md
```

Each `SKILL.md` must use YAML frontmatter with `name` and `description`,
followed by Markdown instructions:

```markdown
---
name: web_research
description: Use this skill when current, source-backed information is needed.
---

# Web Research

## Workflow

Prefer primary sources and cite important claims.
```

At runtime, the model sees a catalog of skill names and descriptions through
`SkillRegistry`. When it decides a skill is needed, it calls the
`load_skill_body` tool to load the Markdown body before applying that skill.

## MCP

MCP server configuration lives in:

```text
config/mcp.json
```

Copy `config/mcp.example.json` to `config/mcp.json` for local setup. The local
`config/mcp.json` file is git-ignored so each environment can enable or disable
servers independently.

Each server supports an `enabled` flag. Omitted means enabled.

```json
{
  "mcpServers": {
    "playwright": {
      "enabled": false,
      "transport": "http",
      "url": "http://localhost:8931/mcp"
    }
  }
}
```

The current `app/mcp` package is a placeholder integration layer. Add concrete MCP client wiring in `app/mcp/loader.py` and conversion to agent tools in `app/mcp/adapter.py`.

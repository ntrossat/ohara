---
covers: [ntrossat/ohara:frontend/src/styles.css, ntrossat/ohara:backend/ohara/mcp_server.py, ntrossat/ohara:backend/ohara/freshness.py, ntrossat/ohara:backend/ohara/appdocs.py]
verified: 2026-11-25
---

# Customize

Most of Ohara is configured through GitHub, with no code change: the docs repository's layout, the app's installation, and `.ohara.yml` in code repositories. This page covers the changes that need code, for a fork or a contribution.

## Look and feel

The website's design lives in `frontend/src/styles.css`. Its first block defines the design tokens as CSS custom properties, mirroring `design/tokens.css` in the docs repository, with phone sizes under 860px:

| Token | Role |
|---|---|
| `--bg`, `--bg-2`, `--tint`, `--soft` | Background, panels, code blocks, and small filled shapes |
| `--line`, `--line-soft`, `--line-strong` | Borders, the top bar's edge, and the borders of inputs and secondary buttons |
| `--ink`, `--text`, `--muted`, `--faint` | Titles, body text, secondary text, and borders on hover |
| `--clay`, `--clay-hover`, `--clay-soft`, `--link`, `--on-clay` | The accent color, for buttons and the current page, its soft shade for selected text, the link color, and text on the accent |
| `--clay-tint`, `--clay-line`, `--clay-ink` | The background and border of the blocks a change adds, and text on the soft shade |
| `--error` | Error messages |
| `--sans`, `--mono` | Interface and code typefaces |
| `--size-*`, `--space-*` | Type sizes and the 4px spacing scale |
| `--radius-*`, `--border`, `--shadow-card` | Shapes |
| `--topbar-height`, `--menu-width`, `--page-max` | Layout |
| `--ease`, `--duration` | Motion |

Change the tokens to rebrand the whole site. The logo is drawn in `Mark.tsx`. Fonts are bundled with `@fontsource` packages, so the site makes no request to a font service.

## Assistant instructions

The `/ohara:*` commands are MCP prompts in `backend/ohara/mcp_server.py`: `INIT_PROMPT`, `UPDATE_PROMPT`, `REVIEW_PROMPT`, and `INGEST_PROMPT`. Each is plain text, with `{url}` and `{repo}` filled in for the instance. Edit them to change what an assistant does, such as what `/ohara:init` writes in `.claude/rules/ohara.md`.

To add a command, write a new prompt, such as `ONBOARD_PROMPT`, and register it:

```python
@server.prompt(name="onboard", title="Onboard a new engineer")
def onboard() -> str:
    """Walk a new engineer through the docs that matter for this project."""
    return fill(ONBOARD_PROMPT)
```

It appears as `/ohara:onboard` in Claude Code.

## MCP tools

Tools are functions decorated with `@server.tool()` in `mcp_server.py`. The docstring is the description assistants read, so write it for them. Return a Pydantic model for structured output. Read the caller from `ctx.request_context.request.state.caller` when the tool needs a signed-in user, and raise `ToolError` with a message that says how to fix the problem.

```python
@server.tool()
async def owners(ctx: Context) -> list[dict]:
    """List each page owner and the pages they own."""
    caller: Caller | None = ctx.request_context.request.state.caller
    if not caller:
        raise ToolError("Sign in required: connect with a GitHub token that can read the docs repository")
    ...
```

`Context` comes from `mcp.server.mcpserver` and `ToolError` from `mcp.server.mcpserver.exceptions`, both already imported in `mcp_server.py`. For a public docs repository, `caller` is `None` when the client sent no token.

Access is enforced before any tool runs: for a private docs repository, only callers who can read it reach the tools. For a public one, add a tool that acts as the caller to `SIGNED_IN_TOOLS`, so an anonymous call gets `401` and the client signs in.

## Limits and intervals

Each one is in the backend, most as a constant.

| Rule | Where |
|---|---|
| **Docs repository** | |
| Folder index file names | `INDEX_NAMES` in `docs.py` |
| Ignore file name | `IGNORE_FILE` in `docs.py` |
| Search results | `SEARCH_LIMIT` in `mcp_server.py` for agents, and in `main.py` for the website |
| **Freshness** | |
| Stale after 180 days | `STALE_AFTER_DAYS` in `freshness.py` |
| Stale flags kept per page | `MAX_CHANGES` in `freshness.py` |
| How long stale flags from code changes last | `DRIFT_TTL` in `freshness.py` |
| **Code repositories** | |
| Synced folder | `REPOSITORIES` in `docs.py` |
| Synced file types, size, and count | `TYPES`, `MAX_SIZE`, `MAX_FILES` in `appdocs.py` |
| `.ohara.yml` format and layout | `appconfig.py` |
| **Changes** | |
| Pages of a change shown with their text | `MAX_PAGES` in `changes.py` |
| How long the list of changes is kept | `LIST_TTL` in `changes.py` |
| Length kept of an agent's name | `AGENT_LENGTH` in `changes.py` |
| **Sign-in and access** | |
| Session length without use | `TTL` in `sessions.py` |
| Access check interval | `CHECK_INTERVAL` in `sessions.py` |
| MCP token, refresh token, and sign-in lifetimes | `ACCESS_TTL`, `REFRESH_TTL`, `PENDING_TTL` in `oauth.py` |
| Registered MCP clients kept | `MAX_CLIENTS` in `oauth.py` |
| Visibility check interval, for missed webhooks, and how often an app without a webhook asks for new commits | `REFRESH_INTERVAL` in `main.py` |

## Deployment

The CD workflow runs any deploy script set in the repository variable `DEPLOY_COMMAND`, so a fork deploys anywhere without changing the code. See [Operate](../install/operate.md#continuous-deployment).

## Keep it open source

A fork for one company should keep that company's details in configuration: `OHARA_URL`, the GitHub App, repository settings, and variables. That way, upstream changes merge without conflicts.

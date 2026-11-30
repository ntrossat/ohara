<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.png">
  <img src="docs/logo-light.png" alt="Ohara" width="180">
</picture>

# Write your docs your way. Ohara handles the rest.

**One source of truth for your company's documentation**, kept up to date without effort,<br>
and served to your team and to your agents.

[![Release](https://img.shields.io/github/v/release/ntrossat/ohara)](https://github.com/ntrossat/ohara/releases)
[![CI](https://github.com/ntrossat/ohara/actions/workflows/ci.yml/badge.svg)](https://github.com/ntrossat/ohara/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/ntrossat/ohara)](LICENSE)

**[Documentation and live demo](https://documentation.oharadocs.app) · [Quick start](#quick-start) · [Hosted](#hosted)**

<img src="docs/banner.png" alt="A doc page updated after its code changed: the outdated sentence is struck, the fix is highlighted, and one button approves it" width="830">

When the source changes, an agent proposes the doc update, and a human approves it. [Watch the full video (1 min)](https://github.com/ntrossat/ohara/releases/download/v0.1.0/ohara-demo.mp4)

</div>

Ohara is an open-source, docs-as-code enterprise documentation manager. AI agents import your docs from Confluence, Jira, Google Drive, or Markdown into one GitHub repository, and keep them in sync with your sources, through an approval workflow. Ohara serves them to your team on a website, and to your agents over MCP.

## Why Ohara

| Documentation is scattered | Docs fall behind their sources | Decisions take weeks to reach the code |
|---|---|---|
| It lives across Confluence, Jira, Google Drive, and Markdown files. AI agents import it into one repository. | Agents update the docs in the same change as the code, and stale pages are flagged. | With Ohara, a decision is one merged pull request: every agent, in every project, follows it in minutes. |

## What it does

1. **Collects.** AI agents import pages from your tools and repositories.
2. **Centralizes.** One GitHub repository, one search, one source of truth.
3. **Formalizes.** Clean Markdown, with an owner and a verified date on each page.
4. **Keeps it current.** Docs change with their code, stale pages are flagged, and the fix is proposed.
5. **Serves.** To people on a website, and to AI agents over MCP.

## How it works

![How Ohara works](docs/overview.svg)

<table>
  <tr><td><strong>Live guidelines</strong></td><td>Agents read the guidelines from Ohara when they work, not from copies in each repository. A merged change reaches every project on its next task.</td></tr>
  <tr><td><strong>Docs as code</strong></td><td>Plain Markdown in a GitHub repository. Folders become the menu. Every change is a pull request.</td></tr>
  <tr><td><strong>One docs pull request per code branch</strong></td><td>Linked from the code pull request, so reviewers see both.</td></tr>
  <tr><td><strong>Review on the website</strong></td><td>Every proposed change reads like the page, with what it removes and adds, the agent that wrote it, and a link to its code. One button approves it.</td></tr>
  <tr><td><strong>One search</strong></td><td>The website searches every page's text as you type, and agents search the same pages over MCP.</td></tr>
  <tr><td><strong>Freshness</strong></td><td>Pages name their owner and their last verified date. Ohara flags them after six months, or when code they cover changes.</td></tr>
  <tr><td><strong>Docs next to the code</strong></td><td>A code repository with a <code>.ohara.yml</code> keeps its own docs, and Ohara syncs them on each push.</td></tr>
  <tr><td><strong>Access mirrors GitHub</strong></td><td>A public repository makes a public website. A private one requires GitHub sign-in, and only people who can read the repository can read the docs.</td></tr>
  <tr><td><strong>Self-hosted</strong></td><td>One Docker container, and your docs stay in your GitHub repository.</td></tr>
</table>

## Commands

From Claude Code, once connected to Ohara's MCP server:

| Command | What it does |
|---|---|
| `/ohara:init` | Sets up a project: the GitHub App, `.mcp.json`, and the guidelines in `.claude/rules/ohara.md` |
| `/ohara:update` | Proposes doc updates from the project's latest code changes |
| `/ohara:review` | Reviews the project against the guidelines and docs |
| `/ohara:ingest` | Imports existing docs from Confluence, Jira, Google Drive, or Markdown, as pull requests |

## Quick start

1. Start Ohara:

   ```sh
   curl -fsSLO https://raw.githubusercontent.com/ntrossat/ohara/main/compose.yml && docker compose up -d
   ```

2. Open `http://localhost:8000`. The setup page creates a GitHub App: install it on your docs repository and your code repositories.
3. Connect your coding assistant with the command setup ends on, then run `/ohara:init` in each project:

   ```sh
   claude mcp add --transport http ohara <OHARA_URL>/mcp
   ```

For a public address, set `OHARA_URL` in a `.env` file next to `compose.yml` before you start. Cursor and any other MCP client connect to the same address: see [Coding assistants](docs/use/coding-assistants.md).

The full documentation is at [documentation.oharadocs.app](https://documentation.oharadocs.app): install, configure, use, and how it works inside.

## Hosted

Ohara is free to self-host, any day. Hosted, we run it for you, with nothing to install: sign in with GitHub, name your library, subscribe, and install the GitHub App. It runs in the United States, Europe, or Asia, at one price for the whole team, with no fees per user or per reader. Get started at [oharadocs.com](https://oharadocs.com) and see the [pricing](https://oharadocs.com/pricing).

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md), the [code of conduct](CODE_OF_CONDUCT.md), and the [roadmap](docs/roadmap.md), and report security issues as described in [SECURITY.md](SECURITY.md). The [changelog](CHANGELOG.md) lists what changed in each version.

If Ohara is useful to you, star the repository: it helps other teams find it.

## License

[Apache-2.0](LICENSE)

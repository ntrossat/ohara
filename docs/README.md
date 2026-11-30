---
covers: [ntrossat/ohara:backend/ohara/docs.py, ntrossat/ohara:backend/ohara/freshness.py, ntrossat/ohara:backend/ohara/appdocs.py]
---

# Ohara

Ohara is an open-source, docs-as-code enterprise documentation manager: one source of truth for your company's documentation, kept up to date without effort. It serves the Markdown docs of one GitHub repository to your team on a website and to AI agents over MCP. AI agents propose every change as a pull request, and a human merges it.

It does five things:

1. **Collects.** AI agents import pages from your tools and repositories. See [Chat apps](use/chat-apps.md) and the `/ohara:ingest` command in [Coding assistants](use/coding-assistants.md).
2. **Centralizes.** One GitHub repository, one search, one source of truth.
3. **Formalizes.** Clean Markdown, with an owner and a verified date on each page.
4. **Keeps it current.** Docs change with their code, stale pages are flagged, and the fix is proposed.
5. **Serves.** To people on a website, and to AI agents over MCP.

## How it works

![How Ohara works](overview.svg)

1. **Docs repository.** Plain Markdown files in one GitHub repository are the source of truth. The folder tree is the menu, and a page's first heading is its title. See [Docs repository](configure/docs-repository.md).
2. **Two ways to read.** The website at `OHARA_URL` is for people. The MCP server at `OHARA_URL/mcp` is for AI agents. Both serve the same pages with the same access rules, and both search their text.
3. **Proposals.** AI never edits the docs directly. An agent calls `propose_change`, and Ohara's GitHub App opens a pull request on the docs repository. All the proposals from one code branch go to one docs pull request, which the code pull request links to. See [Coding assistants](use/coding-assistants.md#propose-changes).
4. **Review.** People review each proposal on the website, under **Changes**. Every page reads as it will, with what the change removes and adds, the agent that wrote it, and a link to its code. **Approve change** merges it. See [Team workflow](use/team-workflow.md#review-changes-on-the-website).
5. **Freshness.** Front matter says who owns a page and when a human last verified it. A page is stale 180 days after that date, or when a push changes the code it covers. Merging a proposal verifies the page. See [Docs repository](configure/docs-repository.md#freshness).

   ```yaml
   ---
   owner: ada
   verified: 2026-03-01
   ---
   ```

6. **Docs that live with the code.** A code repository with a `.ohara.yml` keeps its docs next to the code. Ohara syncs them into `repositories/<repository>/` on each push, without committing them to the docs repository. See [Code repositories](configure/code-repositories.md).

## The GitHub App

Each instance creates its own GitHub App during setup, and you install it on the docs repository and on the code repositories Ohara should follow. The app signs people in, downloads the docs repository, learns of pushes and repository changes through a webhook, and opens the pull requests that agents propose.

## Access

Access mirrors the docs repository. A public repository makes a public website. A private one requires GitHub sign-in, and only people who can read the repository can read the docs, checked again every 5 minutes. The MCP server follows the same rules. See [Access](configure/access.md).

## Glossary

| Term | Meaning |
|---|---|
| Docs repository | The GitHub repository Ohara reads its pages from |
| Code repository | Any other repository the GitHub App is installed on |
| Snapshot | Ohara's local copy of the docs repository's default branch |
| Proposal | A change sent through `propose_change`, which becomes a pull request |
| Change | An open pull request of the docs repository, as the website shows it for review |
| Stale page | A page verified more than 180 days ago, or whose covered code changed since it last changed |
| Synced page | A page under `repositories/`, copied from a code repository |
| Guideline | A page that sets engineering rules, such as the API style or the design system |

## Where to go next

| I want to | Read |
|---|---|
| Install Ohara | [Install](install/README.md) |
| Deploy on Fly.io | [Fly.io](install/fly-io.md) |
| Run it in production | [Operate](install/operate.md) |
| Lay out the docs repository | [Docs repository](configure/docs-repository.md) |
| Connect code repositories | [Code repositories](configure/code-repositories.md) |
| Control who reads the docs | [Access](configure/access.md) |
| Connect a coding assistant | [Coding assistants](use/coding-assistants.md) |
| Ask questions from claude.ai or ChatGPT | [Chat apps](use/chat-apps.md) |
| Set up the team workflow | [Team workflow](use/team-workflow.md) |
| Understand the internals | [Architecture](developers/architecture.md) |
| Change or extend Ohara | [Customize](developers/customize.md) |
| See what is planned | [Roadmap](roadmap.md) |
| Contribute | [Development](developers/development.md) |

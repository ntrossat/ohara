---
covers: [ntrossat/ohara:backend/ohara/appdocs.py, ntrossat/ohara:backend/ohara/appconfig.py, ntrossat/ohara:backend/ohara/freshness.py]
verified: 2026-10-09
---

# Code repositories

Code repositories are the repositories that hold your applications. Connect them to Ohara so that:

- their own docs, if they keep some, appear in Ohara next to the docs repository;
- pushes flag the pages of the docs repository that describe the changed code.

## Connect a repository

Install the GitHub App on it: at setup, next to the docs repository, or later in the app's installation settings on GitHub. `/ohara:init` checks this for a project and opens those settings when the app is missing.

The app is private to the account that created it, so only that account's repositories can be connected.

A host can limit the number of code repositories with `OHARA_MAX_CODE_REPOSITORIES` (see [Settings](../install/README.md#settings)). Ohara then works with the first ones the app is installed on, in GitHub's order: pushes to the others flag nothing, their docs aren't synced, and `check_repository` says the repository is past the limit. Removing a repository from the installation makes room for the next one.

In code repositories, Ohara only reads which files changed and the docs of those that opt in to the sync. It never writes to them.

## Docs pull requests from a code branch

A coding assistant proposes doc updates from a code branch, such as `feature/billing` in the `api` repository. Ohara commits them on the `api/feature/billing` branch of the docs repository, in one pull request. Later proposals from the same branch add to it.

- The assistant puts the docs pull request link in the code pull request's description, so reviewers see the code and its docs together.
- A human reviews and merges the docs pull request. Ohara never merges or closes it.
- A branch left from a closed pull request starts again from the default branch on the next proposal.
- Characters other than letters, digits, `.`, `_`, and `-` become `-` in the branch name, so `fix/a b` gives `api/fix/a-b`. Dots stay, so `release/v1.2` gives `api/release/v1.2`, except doubled or at either end of a name.

## Sync docs from a code repository

A code repository can keep its own docs next to the code, so they change in the same pull request. It opts in with a `.ohara.yml` at its root:

```yaml
docs:
  - docs
```

Ohara then shows those docs under `repositories/<repository name>/` on the website and through MCP. It downloads them into its own copy of the docs, and never commits them to the docs repository. It syncs them:

- on each push to the default branch that changes them or `.ohara.yml`;
- when the app is added to the repository, when the docs repository is chosen at setup, and on each Ohara start.

| `.ohara.yml` | Synced |
|---|---|
| Missing | Nothing. Removing the file removes the synced folder |
| Empty, or without a `docs` key | `docs/` |
| `docs: [...]` | The listed folders and files. `.` is ignored: list folders and files by name |
| `docs:` with no value, or `docs: []` | Nothing |

### Where the docs appear

- The contents of a listed folder go to the root of `repositories/<repository name>/`: `docs/billing.md` becomes `repositories/api/billing.md`.
- A listed file goes to the root by its name: `README.md` becomes `repositories/api/README.md`, the folder's page.
- When two entries land on the same path, the first one in the list wins.
- Each synced page gets a `source` field, such as `source: "acme/api:docs/billing.md"`. The website's edit link goes to that file, and coding assistants edit it in the code repository.
- `repositories/` belongs to Ohara: files under `repositories/` in the docs repository are ignored.

### What is synced

- **Synced:** Markdown files and images (`png`, `jpg`, `jpeg`, `gif`, `svg`, `webp`), up to 1 MB each and 500 files per repository.
- **Skipped, without a warning:** other files, such as videos and PDFs, larger files, files past the 500th, hidden files, and symbolic links.

Paths are normalized, so `./docs/` is `docs`. Absolute paths and paths that leave the repository root are ignored.

If `.ohara.yml` isn't valid YAML, isn't a mapping, or has a `docs` value that isn't a list, Ohara keeps the last synced copy and logs the error.

To read a repository's docs, Ohara downloads the whole repository at the commit.

### Private code

Synced docs follow the docs repository's access: everyone who can read it can read them. Ohara never syncs a private code repository when the docs repository is public. When a private docs repository is made public, Ohara removes the folders of private code repositories. When a code repository is made private while the docs repository is public, Ohara removes its folder. Both happen within 5 minutes, also without a webhook.

## Flag pages when code changes

Docs synced from a code repository change in the same pull request as the code, so they need nothing more. A page in the docs repository that describes code can name it with `covers` in its front matter:

```yaml
---
covers: [acme/api:src/billing/*]
---
```

When a push to the default branch of `acme/api` changes a matching file, Ohara flags the page with the date, the changed files, and a compare link. Coding assistants see the flag through `stale_pages` and propose an update. The flag stays until the page changes, or for a year. Patterns follow the rules in [Docs repository](docs-repository.md#freshness).

When the app was created without a webhook, as on a local run, Ohara asks GitHub for new commits every 5 minutes, and flags pages from what changed since the last one it saw. A push that changes more than 300 files may flag only part of them.

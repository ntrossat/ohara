---
covers: [ntrossat/ohara:backend/ohara/*, ntrossat/ohara:frontend/src/*]
verified: 2026-10-09
---

# Architecture

Ohara is one FastAPI process that serves the React website, a JSON API, and an MCP server, and talks to GitHub through one GitHub App. All state is in a data volume.

![Ohara architecture](architecture.svg)

## Backend modules

| Module | Responsibility |
|---|---|
| `main.py` | Routes: setup, sign-in, docs API, the webhook, `robots.txt` and `sitemap.xml`, and the React app. Startup and background tasks |
| `github.py` | Every GitHub call, through one shared client with a timeout, keeping only the fields Ohara uses: the app manifest, installation tokens, repository contents and tarballs, pull requests and their merge, user sign-in, webhook signatures |
| `docs.py` | The snapshot: tarball extraction, navigation, page lookup, and the pages it puts in the search index |
| `freshness.py` | Owners, verified dates, `covers`, stale flags, and front matter edits |
| `appdocs.py` | The sync of code repositories' docs into `repositories/<repository>/` of the snapshot |
| `appconfig.py` | Reading and validating `.ohara.yml` |
| `changes.py` | The changes to review on the website: the docs repository's open pull requests, each page's text before and after, the signature that names who proposed a change and with which agent, and the code pull request a change comes with |
| `mcp_server.py` | MCP tools and prompts, and the bearer-token guard on `/mcp`, which also asks anonymous callers of public docs to sign in for the tools that act as them |
| `oauth.py` | The OAuth authorization server for MCP clients |
| `sessions.py` | Sign-in sessions and the 5-minute access check |
| `store.py` | Instance settings: app credentials and the docs repository |
| `db.py` | The SQLite database: JSON records by kind and key, with expiry, and the search table and its queries. No other module runs SQL |
| `config.py` | All environment configuration: `OHARA_URL`, its path, the data directory, the React app directory, the optional setup token (`OHARA_SETUP_TOKEN`), and the optional limit of code repositories (`OHARA_MAX_CODE_REPOSITORIES`) |

## Frontend

| File | Screen |
|---|---|
| `main.tsx` | Loads the fonts and styles, and mounts the app under the path from `<meta name="ohara-base">` |
| `App.tsx` | Reads `/api/status` and picks the screen |
| `api.ts` | API types, the base path, and `get` and `post`, which reload the page on 401 or 403 so the sign-in screen shows |
| `Setup.tsx` | The setup page, and the page it ends on, which connects a coding assistant |
| `Gate.tsx` | Sign-in and "no access" screens, and `Unreachable` when the server doesn't answer |
| `Consent.tsx` | Approving an MCP client |
| `Docs.tsx` | The docs reader: menu with a search by title and text (`/`, ⌘K, or Ctrl K) and the count of changes to review, breadcrumbs, page, previous and next links, edit link, and sign out |
| `Markdown.tsx` | Renders Markdown: links, images, code blocks with a copy button, Mermaid diagrams |
| `Changes.tsx` | The list of changes to review, at `/-/changes` |
| `Change.tsx` | One change, at `/-/changes/<number>`: each page with what the change removes and adds, and its approval |
| `diff.ts` | Compares two versions of a page, block by block, then line by line and word by word, and marks the result for `Markdown.tsx` |
| `nav.ts` | The reading order for previous and next links, and the breadcrumb trail |
| `links.ts` | Resolves relative Markdown links to site routes and file URLs |
| `Mark.tsx` | The Ohara logo |
| `styles.css` | Design tokens and styles |

The server adds `<meta name="ohara-base">` to the page with the path of `OHARA_URL`, so the app works under a path. For a public docs repository, it also fills the page's head for search engines and link previews: the title, the first paragraph as the description, the canonical link, and the Open Graph tags of the docs page at that path.

## State

Nothing is kept in process memory apart from caches. `ohara.db` holds JSON records keyed by kind and key, each with an optional expiry:

| Kind | Content | Expires |
|---|---|---|
| `settings` | App credentials, installation, docs repository | Never |
| `session` | Signed-in users and their GitHub tokens | 30 days without use |
| `client` | Registered MCP clients, the newest 1,000 kept | Never |
| `pending`, `code`, `consent` | Pending MCP sign-ins, authorization codes, and consent requests | 10 minutes |
| `access` | Hashes of `oha_` access tokens | 1 hour |
| `refresh` | Hashes of refresh tokens | 30 days |
| `setup` | The `state` of a pending app creation | 10 minutes, or once used |
| `check` | Cached access checks for GitHub bearer tokens | 5 minutes |
| `drift` | Stale flags from code changes, per page file | 1 year |
| `app` | The last sync of each code repository | Never |

The `pages` table is an SQLite FTS5 index of the snapshot, rebuilt on each update. It uses the Porter stemmer and weighs titles ten times more than the text. Pages hidden by `.oharaignore` are not indexed. The website's menu filters by title at once, then adds the pages that match by their text (`GET /api/search`). MCP clients use the same index through `search`.

## Docs updates

1. A push to the docs repository's default branch sends a webhook. Ohara checks its signature with the app's webhook secret.
2. Ohara downloads the branch as a tarball with the installation token, extracts it next to the snapshot, carries over the snapshot's `repositories/` folder (files under `repositories/` in the docs repository are ignored), and swaps the folders, so readers never see a half-written snapshot. One lock serializes every write to the snapshot.
3. It rebuilds the search index.

The same runs on each start and on `repository` events, which also refresh the repository's visibility and default branch.

Every 5 minutes, Ohara also reads the docs repository's visibility and default branch, in case a webhook never arrived. On a change, it syncs the docs and every code repository. With public docs, it also removes the folders of code repositories that became private.

When the app has no webhook secret, as on a local run, the same check reads the latest commit of each default branch and remembers it. A new commit on the docs repository runs the docs update, and one on a code repository is handled like its push, from the last commit seen to the new one. The first commit seen of a repository is only remembered.

## Authentication

### Setup

When `OHARA_SETUP_TOKEN` is set, every setup route answers `403` until the admin opens `/api/setup/start?token=<token>`, which sets the HttpOnly `ohara_setup` cookie for a day. With an `org` parameter, even empty, the setup page it leads to goes straight to GitHub to create the app, under that organization or under the admin's personal account. `/api/status` reports `locked`, and the setup page says to open the link.

1. Ohara posts a manifest to GitHub with the app's callback URLs, webhook, events, and permissions. The admin confirms on GitHub.
2. GitHub redirects to `/api/setup/callback`. Ohara checks the `state` it sent, which works once and for 10 minutes, and exchanges the code for the app's credentials (ID, slug, client ID and secret, webhook secret, private key).
3. The admin installs the app. GitHub redirects to `/api/setup/installed`, and Ohara saves the installation.
4. The admin picks the docs repository, or Ohara picks it when the installation has only one. Ohara downloads the docs before it answers, and syncs the code repositories after, so a proxy timeout can't cut setup short. Then the setup routes lock, and the admin lands on `/setup?connected`, which shows how to connect a coding assistant.

### Website sign-in

GitHub OAuth with a random `state` in a short-lived cookie. The callback exchanges the code for a user token and a refresh token, creates a session, and sets the `ohara_session` cookie. Every Ohara cookie is HttpOnly and SameSite=Lax, Secure when `OHARA_URL` starts with `https://`, and scoped to the path of `OHARA_URL`. Each use renews the cookie, so a session ends after 30 days without use.

### MCP sign-in

Ohara is an OAuth authorization server. The client registers at `/register` and sends the user to `/authorize`. The user signs in with GitHub, then approves the client on the consent page. The consent cookie only exists in the browser that signed in, so a link from someone else can't silently hand them a token. The client gets Ohara tokens (`oha_`, 1 hour, refresh 30 days). Each grant is backed by its own session, so the GitHub token stays on the server. Ohara stores only hashes of its tokens, and keeps the newest 1,000 registered clients, since registration is open.

OAuth needs `OHARA_URL` to start with `https://` or to use a loopback address: `localhost`, `127.0.0.1`, or `[::1]`. Otherwise Ohara logs a warning, disables MCP sign-in, and only GitHub tokens work.

### Access check

To check access, Ohara reads the docs repository with the user's own token. A user token only sees repositories both the user and the app can access, so success means the user can read the docs. The result is cached for 5 minutes. When a token expires, Ohara uses the refresh token once, then ends the session.

### Tokens

| Token | Belongs to | Used for |
|---|---|---|
| Installation token | The app | Downloading docs, reading repositories and pull requests, and opening pull requests |
| User token | Each user | Checking what that user may read or write, and merging the changes they approve. Never leaves the server |
| `oha_` tokens | Each MCP grant | Calling `/mcp` |
| GitHub token as bearer | CI and headless agents | Calling `/mcp`, with the same checks as a user token |

## Proposals

`propose_change` maps each page path to a file, refuses synced pages under `repositories/` (naming their `source`), stamps `verified`, checks the caller's write access to the docs repository, then commits on the branch with the installation token and opens or updates the pull request. See [API](api.md#mcp-server).

| Branch | Holds |
|---|---|
| `<project>/<branch>` | Docs repository pages proposed from that code branch |
| The branch of the `pull_request` argument | A revision of an open pull request, when no project and branch are given. A closed pull request, or one from a fork, gets a new branch instead |
| `ohara/<slug>-<random>` | Every other proposal. The slug is the title in lowercase, other characters as `-`, cut to 40 characters |

In `<project>/<branch>`, characters other than letters, digits, `.`, `_` and `-` become `-`, and dots are dropped where git refuses them: doubled, or at either end of a name. When a branch has an open pull request, the commits go to it with a comment that holds the title and description. A branch left from a closed pull request is reset to the default branch first, so it holds only the new change.

## Review on the website

The website lists the docs repository's open pull requests at `/-/changes`, a path no page can have. `changes.py` reads them with the installation token, so every reader of the docs sees them, and keeps the list for a minute. For one pull request, it compares the last commit with the commit the branch started from, and loads each changed page at both, without front matter. The browser computes the differences (`diff.ts`) and renders them as the page, with removed text struck and added text tinted. Code and HTML blocks show whole, as removed or added.

Approving merges the pull request with the approver's own token, so GitHub applies their rights and the repository's rules, and the merge carries their name. Ohara sends the last commit the approver saw: GitHub refuses when the pull request changed since. Ohara uses the first merge method the repository allows: merge commit, squash, then rebase. After the merge, the snapshot updates as for any push.

## Freshness flags

When a code repository pushes to its default branch, the webhook lists the changed files with GitHub's compare API (or the push's commits, for a new branch), syncs the repository's docs when they changed, and matches the files against each page's `covers`. Each match records a flag with the date, the files, and a compare link, up to 20 per page. A flag holds a hash of the page's file: once the page changes, its flags no longer count, and the next matching push starts a new list. Flags expire after a year.

## App docs sync

`appdocs.sync` writes only to Ohara's snapshot, never to a repository:

1. Read the code repository. A private one with a public docs repository syncs nothing, and its folder is removed.
2. Read `.ohara.yml` at the commit. Without it, nothing is synced.
3. Download the repository at the commit as a tarball. A failed download stops the sync and keeps the last copy.
4. Lay out the files under `repositories/<repository>/` and add `source` to each Markdown file.
5. Write them next to the folder, swap the folders, and rebuild the search index.

On start and on `repository` events, Ohara syncs every repository on the installation and removes `repositories/` folders that belong to none of them.

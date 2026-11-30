---
covers: [ntrossat/ohara:Dockerfile, ntrossat/ohara:compose.yml, ntrossat/ohara:Makefile, ntrossat/ohara:backend/ohara/config.py, ntrossat/ohara:frontend/src/Setup.tsx]
verified: 2026-10-09
---

# Install

Ohara runs as one Docker container. Setup takes about five minutes and happens in the browser.

## Requirements

- Docker with Docker Compose.
- A GitHub account or organization on github.com that owns the docs repository, and permission to create a GitHub App there. GitHub Enterprise Server is not supported.
- A docs repository on GitHub. It can be empty: Ohara shows how to start.
- For a team: an `https://` address that GitHub can reach, for webhooks, sign-in for coding assistants and chat apps, and secure cookies. To try Ohara on your computer, `http://localhost:8000` is enough, with the limits in [Local runs](#local-runs).

Ohara is light: a small server and a SQLite database. It holds each repository download in memory while it reads it, so give it memory for the largest repository it reads, plus a margin.

### Limits

- One instance serves one docs repository, from one GitHub App installation on one account.
- Run one container per instance. The database and the docs snapshot live in its volume, so replicas don't share them.

## Quick start

1. Download the Compose file, which runs the published image:

   ```bash
   curl -fsSLO https://raw.githubusercontent.com/ntrossat/ohara/main/compose.yml
   ```

2. Set the address people will use to open Ohara, in a `.env` file next to `compose.yml`. Skip this step to try Ohara at `http://localhost:8000`:

   ```bash
   echo "OHARA_URL=https://docs.acme.com" > .env
   ```

3. Start Ohara:

   ```bash
   docker compose up -d
   ```

4. Open `OHARA_URL`. Ohara shows the setup page.

To build the image from source instead, clone the repository and run `make dev`: see [Development](../developers/development.md).

## Settings

`OHARA_URL` is the only required setting. Everything else is configured in the browser and saved in the data volume.

| Variable | Default | Meaning |
|---|---|---|
| `OHARA_URL` | `http://localhost:8000` | The public address of Ohara, without a trailing slash. It can include a path |
| `OHARA_DATA_DIR` | `/data` | Where Ohara keeps its data. For a run outside Docker |
| `OHARA_SETUP_TOKEN` | Unset | Locks setup to the link `OHARA_URL/api/setup/start?token=<token>`, so a visitor can't claim a new instance first. With `&org=<organization>`, the link goes straight to GitHub to create the app, under that organization, or under the admin's personal account when `org` is empty. For hosts that create instances for others |
| `OHARA_MAX_CODE_REPOSITORIES` | Unset: no limit | The most [code repositories](../configure/code-repositories.md) Ohara works with: the first ones the GitHub App is installed on, in GitHub's order. Pushes to the others flag nothing, and their docs aren't synced. For hosts that limit instances |
| `OHARA_STATIC_DIR` | The built React app in the image | Where the React app lives. For a run outside Docker |

Docker Compose reads `OHARA_URL` from `.env` and passes only that variable to the container. Outside Docker, set the variables in the shell: nothing reads `.env`.

## Setup

1. **Create the GitHub App.** Enter the organization that owns the docs repository, or leave the field empty for a personal account, then click **Create GitHub App**. GitHub shows the app's name, `Ohara // ` followed by the host, and its permissions. You can rename it, then confirm.
2. **Install the app.** GitHub asks where to install it. Pick the docs repository and the code repositories that Ohara should follow. You can add more later.
3. **Choose the docs repository.** Back in Ohara, pick the repository that holds the docs and click **Use this repository**. When the app has a single repository, Ohara picks it and skips this step.
4. **Connect your coding assistant.** Ohara downloads the repository, then shows the command that adds it to Claude Code and the `/ohara:init` command to run in each project. **Open the docs** opens the website. The code repositories' docs follow in the background.

If step 3 doesn't go as planned:

| What happens | What to do |
|---|---|
| GitHub doesn't send you back to Ohara | Open `OHARA_URL` and click **Check again** |
| The app has no repository | Click **Create a repository** and create the docs repository on GitHub. Ohara checks every 5 seconds and goes on by itself once the app has it |

The app asks for these permissions:

| Permission | Why |
|---|---|
| Metadata: read | List the repositories and read their visibility |
| Contents: write | Download the docs and code repositories' docs, and open proposal branches |
| Pull requests: write | Open docs pull requests |

The app subscribes to `push` and `repository` events, unless `OHARA_URL` is a local address (see [Local runs](#local-runs)). The app is private: only the account that created it can install it.

GitHub App names are unique across GitHub. The name is cut to 34 characters, so with a long host, rename the app on GitHub's confirmation page.

## Serve Ohara over HTTPS

Put Ohara behind a reverse proxy that terminates TLS and forwards to port `8000`. Ohara trusts the proxy's `X-Forwarded-*` headers. With an `https://` address, Ohara marks its cookies `Secure` and enables sign-in for coding assistants.

Ohara trusts those headers from any address, so only the proxy should reach port `8000`. Docker Compose publishes it on every interface: on a shared host, publish it on `127.0.0.1:8000:8000` instead, or block it with a firewall.

For a health check, use `GET OHARA_URL/api/status`. It answers `200` without sign-in, also before setup.

## Serve Ohara under a path

`OHARA_URL` can include a path, such as `https://acme.com/docs`. Ohara then serves the website, the API, and the MCP server under that path, and redirects the rest of the host there. OAuth discovery for coding assistants stays at the root of the host, where clients look for it: `/.well-known/oauth-authorization-server/docs` and `/.well-known/oauth-protected-resource/docs/mcp`. When another app serves the rest of the host, the proxy must forward these two paths to Ohara too. Ohara's cookies stay under the path, so other apps on the host, including other Ohara instances under their own paths, never see them.

To move an existing instance to a path, update the app's settings on GitHub: the callback URL to `OHARA_URL/api/auth/callback`, the Setup URL to `OHARA_URL/api/setup/installed`, and the webhook URL to `OHARA_URL/api/github/webhook`. Coding assistants and chat apps reconnect at `OHARA_URL/mcp`: their earlier sign-ins stop working.

## Local runs

With `OHARA_URL=http://localhost:8000`, Ohara works for trying it out, with these limits:

| Feature | Local run |
|---|---|
| Website and setup | Works |
| Webhooks | None: Ohara asks GitHub for new commits every 5 minutes instead. A merge updates the docs, and a push to a code repository syncs its docs and flags pages, within 5 minutes instead of seconds |
| Sign-in for coding assistants | Works on `localhost` |
| App name | Gets a random suffix, such as `Ohara // localhost#be8c07`, since GitHub App names are unique |

### Which addresses count as local

Ohara creates the app without a webhook when the host of `OHARA_URL` is:

- `localhost`, or an IP address that isn't public;
- a name without a dot;
- a name ending in `.local`, `.localhost`, or `.internal`.

Any other host gets a webhook, even if GitHub can't reach it. An intranet host with another name is a trap: GitHub's deliveries fail, and Ohara only updates on restart, since it asks GitHub for new commits only when the app has no webhook.

### Move a local instance to a public address

An app created without a webhook keeps working at a public address, with updates every 5 minutes. To get them within seconds, start over:

1. Delete the old app on GitHub.
2. Remove the data: `docker compose down -v`.
3. Set the new `OHARA_URL` in `.env`.
4. Start Ohara, `docker compose up -d`, and follow the setup, which creates a new app.

Adding the webhook URL and the events to the old app in GitHub's settings doesn't work. Ohara checks each delivery against the webhook secret it saved when it created the app: an app created without a webhook has none, so Ohara answers `401`.

## Next steps

- [Lay out the docs repository](../configure/docs-repository.md).
- [Connect code repositories](../configure/code-repositories.md).
- [Connect a coding assistant](../use/coding-assistants.md).
- [Deploy on Fly.io](fly-io.md).
- [Operate Ohara in production](operate.md).

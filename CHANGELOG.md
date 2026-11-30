# Changelog

What changed in each version of Ohara. The [releases](https://github.com/ntrossat/ohara/releases) hold the full list of pull requests.

## 1.0.0 (November 30, 2026)

- The website shows a page's owner and last verified date.
- The setup page says what to do when the GitHub App has no repository, and waits for one.
- Public docs get page titles, descriptions, link previews, `robots.txt`, and `sitemap.xml`.
- The Docker image is published for arm64 as well as amd64.
- Simpler setup, with a "connect your coding assistant" step.
- Updates arrive without a webhook: Ohara checks GitHub every 5 minutes.
- Imported pages can be refreshed from their source.
- A page shows that a change is waiting for review, or why it may be out of date.
- `OHARA_MAX_CODE_REPOSITORIES` limits the number of code repositories.
- The website searches the docs by their text.
- A proposed change names the agent that wrote it and the code it follows.

## 0.5.0 (November 27, 2026)

- Review and approve the docs repository's open pull requests on the website.

## 0.4.0 (November 26, 2026)

- New look for the website, and an ordered menu.
- `apps/` is renamed `repositories/`.

## 0.3.0 (November 25, 2026)

- The setup link can name the GitHub account and go straight to GitHub.

## 0.2.0 (November 20, 2026)

- `OHARA_SETUP_TOKEN` locks the setup behind a link.
- A guide to deploy on Fly.io.
- The slash key focuses the docs search.
- Cookies are scoped to the path Ohara is served under.

## 0.1.0 (October 13, 2026)

- First release: a one-command quick start with the published image.

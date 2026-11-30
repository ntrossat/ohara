"""Ohara web server: setup, sign-in, the docs API, the changes to review, GitHub webhooks, the MCP server's mount,
and the React app."""

import asyncio
import functools
import html
import json
import logging
import re
import secrets
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import quote

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.types import ASGIApp, Receive, Scope, Send

from ohara import appdocs, changes, config, db, docs, freshness, github, mcp_server, oauth, sessions, store

logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(message)s")
log = logging.getLogger("ohara")
SESSION_COOKIE = "ohara_session"
STATE_COOKIE = "ohara_state"
CONSENT_COOKIE = "ohara_consent"
SETUP_COOKIE = "ohara_setup"
SETUP_LOCKED = "Setup is locked: open the setup link that came with this instance"
SETUP_TTL = 600  # seconds to come back from GitHub with the new app
SETUP_COOKIE_TTL = 86400  # seconds the setup link keeps setup unlocked in this browser
SIGN_IN_TTL = 600  # seconds to come back from the GitHub sign-in
SEARCH_LIMIT = 8  # pages the website's search lists
REFRESH_INTERVAL = sessions.CHECK_INTERVAL  # a visibility change reaches readers as fast as an access change
AUTH_METADATA = "/.well-known/oauth-authorization-server"
RESOURCE_METADATA = "/.well-known/oauth-protected-resource"


async def sync() -> None:
    """Refresh repository metadata and replace the docs snapshot with the default branch."""
    async with docs.lock:
        settings = store.load()
        app, repo = settings.get("app"), settings.get("repo")
        if not app or not repo:
            return
        token = await github.installation_token(app, settings["installation_id"])
        repo = github.repo_summary(await github.get_repo(token, repo["full_name"]))
        store.update(repo=repo)
        data = await github.tarball(token, repo["full_name"], repo["default_branch"])
        await asyncio.to_thread(docs.extract, data, config.docs_dir())
        await asyncio.to_thread(docs.index, config.docs_dir())
        log.info("synced %s@%s", repo["full_name"], repo["default_branch"])


async def safe_sync() -> None:
    try:
        await sync()
    except Exception:
        log.exception("sync failed")


async def startup() -> None:
    await safe_sync()
    await safe_sync_repositories()


async def sync_repositories() -> None:
    """Sync the docs of every connected code repository, and remove the synced folders of those that no longer are."""
    settings = store.load()
    token = await github.installation_token(settings["app"], settings["installation_id"])
    repos = appdocs.connected(await github.installation_repos(token), settings["repo"]["full_name"])
    for repo in repos:
        await safe_sync_app(repo["full_name"])
    owner = settings["repo"]["full_name"].split("/")[0]
    for name in appdocs.orphans(config.docs_dir(), {repo["name"] for repo in repos}):
        await appdocs.remove(f"{owner}/{name}")


async def safe_sync_repositories() -> None:
    try:
        await sync_repositories()
    except Exception:
        log.exception("app docs sync failed")


async def safe_sync_app(full_name: str, ref: str | None = None) -> None:
    try:
        await appdocs.sync(store.load(), full_name, ref)
    except Exception:
        log.exception("app docs sync of %s failed", full_name)


async def refresh() -> None:
    """Catch the repository changes whose webhook never arrived, as on an address GitHub can't reach: the docs
    repository's visibility and default branch, and code repositories made private while the docs are public.
    Without a webhook at all, also the new commits."""
    settings = store.load()
    token = await github.installation_token(settings["app"], settings["installation_id"])
    repo = github.repo_summary(await github.get_repo(token, settings["repo"]["full_name"]))
    if repo != settings["repo"]:
        await safe_sync()
        await safe_sync_repositories()
        return
    repos = await github.installation_repos(token) if polls(settings) or not repo["private"] else []
    if not repo["private"]:
        for code in repos:
            record = appdocs.state(code["full_name"])
            if code["private"] and record and not record.get("skipped"):
                await safe_sync_app(code["full_name"])
    if polls(settings):
        await poll(settings, token, repos)


def polls(settings: dict) -> bool:
    """An app created without a webhook, as on a local run, gets no events: Ohara asks GitHub for new commits."""
    return not settings["app"].get("webhook_secret")


async def poll(settings: dict, token: str, repos: list[dict]) -> None:
    """What the push webhook does, from each default branch's latest commit: a new one on the docs repository
    rebuilds the site, and a new one on a code repository syncs its docs and flags the pages that cover its
    changes. The first commit seen of a repository is only remembered: the start already synced it."""
    repo = settings["repo"]
    for found in [repo, *appdocs.connected(repos, repo["full_name"])]:
        key = found["full_name"].lower()
        before, after = db.get("head", key), await github.head(token, found["full_name"], found["default_branch"])
        if not after or after == before:
            continue
        db.put("head", key, after)
        if not before:
            continue
        if found["full_name"] == repo["full_name"]:
            await safe_sync()
        else:
            push = {"repository": {"full_name": found["full_name"]}, "before": before, "after": after}
            await safe_check_code(push | {"installation": {"id": settings["installation_id"]}})


async def refresh_loop() -> None:
    while True:
        await asyncio.sleep(REFRESH_INTERVAL)
        if store.configured():
            try:
                await refresh()
            except Exception:
                log.exception("refresh failed")


async def safe_remove_app(full_name: str) -> None:
    try:
        await appdocs.remove(full_name)
    except Exception:
        log.exception("removing the app docs of %s failed", full_name)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if store.configured():
        await asyncio.to_thread(docs.index, config.docs_dir())  # search works even if GitHub is unreachable
        starting = asyncio.create_task(startup())  # kept, as asyncio drops a task nothing refers to
    refreshing = asyncio.create_task(refresh_loop())
    async with mcp_server.run():
        log.info("Ohara is running at %s", config.base_url())
        yield
    refreshing.cancel()
    await github.close()


app = FastAPI(title="Ohara", lifespan=lifespan, docs_url=None, redoc_url=None)


def secure_cookies() -> bool:
    return config.base_url().startswith("https://")


def cookie_path() -> str:
    """Cookies stay under the path Ohara is served under, so other apps and instances on the host never see them."""
    return config.base_path() or "/"


def set_cookie(response: Response, name: str, value: str, max_age: int | None = None) -> None:
    response.set_cookie(
        name, value, max_age=max_age, path=cookie_path(), httponly=True, secure=secure_cookies(), samesite="lax"
    )


def clear_cookie(response: Response, name: str) -> None:
    response.delete_cookie(name, path=cookie_path())


async def viewer(request: Request, response: Response, settings: dict) -> sessions.Session | None:
    """Each use renews the session cookie, so a session ends only after `sessions.TTL` without use."""
    sid = request.cookies.get(SESSION_COOKIE)
    session = await sessions.current(sid, settings["app"], settings["repo"]["full_name"])
    if session:
        set_cookie(response, SESSION_COOKIE, sid, max_age=sessions.TTL)
    return session


def can_read(settings: dict, session: sessions.Session | None) -> bool:
    """Public repository: open to everyone. Private: signed in and allowed to read the repository."""
    return not settings["repo"]["private"] or bool(session and session.allowed)


def require_configured() -> dict:
    settings = store.load()
    if not store.configured(settings):
        raise HTTPException(503, "Ohara is not set up yet: an admin finishes setup on the setup page")
    return settings


async def require_reader(request: Request, response: Response, settings: dict = Depends(require_configured)) -> None:
    session = await viewer(request, response, settings) if settings["repo"]["private"] else None
    if not can_read(settings, session):
        raise HTTPException(403, sessions.NO_ACCESS) if session else HTTPException(401, "Sign in with GitHub to read the documentation")


def setup_unlocked(request: Request) -> bool:
    """Without OHARA_SETUP_TOKEN, anyone can set Ohara up. With it, only the browser that opened the setup link."""
    token = config.setup_token()
    return not token or secrets.compare_digest(request.cookies.get(SETUP_COOKIE, ""), token)


def require_setup_access(request: Request) -> None:
    if not setup_unlocked(request):
        raise HTTPException(403, SETUP_LOCKED)


def require_unconfigured(request: Request) -> dict:
    if store.configured():
        raise HTTPException(409, "Ohara is already configured")
    require_setup_access(request)
    return store.load()


# Status


@app.get("/api/status")
async def status(request: Request, response: Response) -> dict:
    settings = store.load()
    if not store.configured(settings):
        return {
            "configured": False,
            "url": config.base_url(),
            "install_url": github.install_url(settings["app"]) if settings.get("app") else None,
            "installed": bool(settings.get("installation_id")),
            "locked": not setup_unlocked(request),
        }
    repo = settings["repo"]
    session = await viewer(request, response, settings)
    return {
        "configured": True,
        "repo": repo["full_name"],
        "branch": repo["default_branch"],
        "private": repo["private"],
        "user": {"login": session.login, "avatar": session.avatar} if session else None,
        "allowed": can_read(settings, session),
    }


# Setup: GitHub App manifest flow


@app.get("/api/setup/start")
def setup_start(token: str, org: str | None = None) -> RedirectResponse:
    """The setup link given to the admin when OHARA_SETUP_TOKEN is set: it unlocks setup in this browser for a day.
    With `org`, the setup page goes straight to GitHub to create the app, under that organization, or under the
    admin's personal account when it is empty."""
    expected = config.setup_token()
    if not expected or not secrets.compare_digest(token, expected):
        raise HTTPException(403, SETUP_LOCKED)
    target = f"{config.base_path()}/setup" + ("" if org is None else f"?org={quote(org.strip(), safe='')}")
    response = RedirectResponse(target, 303)
    set_cookie(response, SETUP_COOKIE, token, max_age=SETUP_COOKIE_TTL)
    return response


@app.get("/api/setup/manifest", dependencies=[Depends(require_unconfigured)])
def setup_manifest(org: str = "") -> dict[str, str]:
    state = secrets.token_urlsafe(24)
    db.put("setup", state, True, time.time() + SETUP_TTL)
    return {
        "action": f"{github.creation_url(org.strip() or None)}?state={state}",
        "manifest": json.dumps(github.manifest(config.base_url())),
    }


@app.get("/api/setup/callback")
async def setup_callback(code: str, state: str, settings: dict = Depends(require_unconfigured)) -> RedirectResponse:
    """Each state works once: popping it means two callbacks can't both create an app."""
    if not db.pop("setup", state):
        raise HTTPException(400, "This setup link expired or was already used, start setup again from the setup page")
    app_credentials = await github.convert_manifest(code)
    store.update(app=app_credentials)
    return RedirectResponse(github.install_url(app_credentials), 303)


def require_app() -> dict:
    settings = store.load()
    if not settings.get("app"):
        raise HTTPException(400, "Create the GitHub App first, from the setup page")
    return settings


@app.get("/api/setup/installed")
async def setup_installed(
    request: Request,
    background: BackgroundTasks,
    installation_id: int | None = None,
    settings: dict = Depends(require_app),
) -> RedirectResponse:
    """GitHub redirects here after an install or a change of repositories; without an id, the setup page checks again.
    Once Ohara is configured, an admin who added a code repository returns to the website."""
    if store.configured(settings):
        return RedirectResponse(f"{config.base_path()}/", 303)
    require_setup_access(request)
    if installation_id is None:
        # The app is private, so it has at most one installation: on the account that owns it.
        installations = await github.app_installations(settings["app"])
        if not installations:
            return RedirectResponse(f"{config.base_path()}/setup", 303)
        installation_id = installations[0]["id"]
    else:
        try:
            await github.get_installation(settings["app"], installation_id)  # must belong to this app
        except httpx.HTTPStatusError:
            raise HTTPException(400, "This installation isn't one of Ohara's GitHub App: install the app from the setup page")
    store.update(installation_id=installation_id)
    repos = await installed_repos(settings["app"], installation_id)
    if len(repos) == 1:
        await choose_repository(repos[0], background)
        return RedirectResponse(f"{config.base_path()}/setup?connected", 303)
    return RedirectResponse(f"{config.base_path()}/setup", 303)


async def installed_repos(app_credentials: dict, installation_id: int) -> list[dict]:
    token = await github.installation_token(app_credentials, installation_id)
    return await github.installation_repos(token)


async def choose_repository(repo: dict, background: BackgroundTasks) -> None:
    """Download the docs before answering, so the website opens with them. The code repositories picked in the
    same installation sync after the answer, as they can take longer than a proxy waits."""
    store.update(repo=github.repo_summary(repo))
    await safe_sync()
    background.add_task(safe_sync_repositories)


def require_installed(settings: dict = Depends(require_unconfigured)) -> dict:
    if not settings.get("app") or not settings.get("installation_id"):
        raise HTTPException(400, "Install the GitHub App first, from the setup page")
    return settings


@app.get("/api/setup/repositories")
async def setup_repositories(settings: dict = Depends(require_installed)) -> list[dict]:
    """The repositories the app is installed on, for the admin to choose the docs repository."""
    repos = await installed_repos(settings["app"], settings["installation_id"])
    return sorted(({"full_name": r["full_name"], "private": r["private"]} for r in repos), key=lambda r: r["full_name"].lower())


class Choice(BaseModel):
    full_name: str


@app.post("/api/setup/repository")
async def setup_repository(
    choice: Choice, background: BackgroundTasks, settings: dict = Depends(require_installed)
) -> dict[str, str]:
    repos = await installed_repos(settings["app"], settings["installation_id"])
    repo = next((r for r in repos if r["full_name"] == choice.full_name), None)
    if not repo:
        raise HTTPException(400, "The app isn't installed on this repository: add it to the installation on GitHub, or pick another")
    await choose_repository(repo, background)
    return {"repo": repo["full_name"]}


# Sign-in


def safe_next(path: str) -> str:
    return path if path.startswith("/") and not path.startswith("//") else f"{config.base_path()}/"


@app.get("/api/auth/login")
def login(next: str = "/", mcp: str = "", settings: dict = Depends(require_configured)) -> RedirectResponse:
    """`mcp` carries a pending MCP client authorization, finished by the callback instead of a website session."""
    state = secrets.token_urlsafe(24)
    response = RedirectResponse(github.authorize_url(settings["app"], github.auth_callback_url(config.base_url()), state))
    set_cookie(response, STATE_COOKIE, json.dumps({"state": state, "next": safe_next(next), "mcp": mcp}), max_age=SIGN_IN_TTL)
    return response


@app.get("/api/auth/callback")
async def auth_callback(request: Request, state: str, code: str = "") -> RedirectResponse:
    """Without a code, the user cancelled on GitHub: return to the page, or deny the MCP client."""
    settings = store.load()
    try:
        saved = json.loads(request.cookies.get(STATE_COOKIE, "{}"))
    except ValueError:
        saved = {}
    if not store.configured(settings) or not saved.get("state") or not secrets.compare_digest(state, saved["state"]):
        raise HTTPException(400, "This sign-in link expired or was already used: sign in again")
    if not code:
        if saved.get("mcp"):
            denied = oauth.complete(saved["mcp"], None, "The user cancelled the GitHub sign-in")
            if not denied:
                raise HTTPException(400, "Authorization request expired, connect again from your coding assistant")
            response = RedirectResponse(denied, 303)
        else:
            response = RedirectResponse(safe_next(saved.get("next", "/")), 303)
        clear_cookie(response, STATE_COOKIE)
        return response
    app_credentials = settings["app"]
    try:
        tokens = await github.exchange_code(app_credentials, code, github.auth_callback_url(config.base_url()))
        user = await github.get_user(tokens["access_token"])
    except github.Unauthorized:
        raise HTTPException(400, "GitHub sign-in failed: sign in again")
    sid = sessions.create(tokens, user)
    if saved.get("mcp"):
        if not oauth.describe(saved["mcp"]):
            sessions.drop(sid)
            raise HTTPException(400, "Authorization request expired, connect again from your coding assistant")
        session = await sessions.current(sid, app_credentials, settings["repo"]["full_name"])
        if not can_read(settings, session):
            response = RedirectResponse(oauth.complete(saved["mcp"], sid, sessions.NO_ACCESS), 303)
        else:
            # The user approves the client on the consent page, in this browser only.
            consent = secrets.token_urlsafe(24)
            db.put("consent", consent, {"request": saved["mcp"], "session": sid, "login": user["login"]}, time.time() + oauth.PENDING_TTL)
            response = RedirectResponse(f"{config.base_path()}/oauth/consent", 303)
            set_cookie(response, CONSENT_COOKIE, consent, max_age=oauth.PENDING_TTL)
    else:
        response = RedirectResponse(safe_next(saved.get("next", "/")), 303)
        set_cookie(response, SESSION_COOKIE, sid, max_age=sessions.TTL)
    clear_cookie(response, STATE_COOKIE)
    return response


def pending_consent(request: Request) -> tuple[str, dict]:
    consent = request.cookies.get(CONSENT_COOKIE, "")
    found = consent and db.get("consent", consent)
    if not found or not oauth.describe(found["request"]):
        raise HTTPException(404, "Authorization request expired, connect again from your coding assistant")
    return consent, found


@app.get("/api/auth/consent")
def consent_details(pending: tuple[str, dict] = Depends(pending_consent)) -> dict:
    _, found = pending
    return oauth.describe(found["request"]) | {"login": found["login"]}


class Answer(BaseModel):
    approve: bool


@app.post("/api/auth/consent")
def consent_answer(answer: Answer, pending: tuple[str, dict] = Depends(pending_consent)) -> JSONResponse:
    """The consent cookie is SameSite, so only a page on Ohara's own site can approve a client."""
    consent, found = pending
    redirect = db.pop("consent", consent) and oauth.complete(
        found["request"], found["session"], None if answer.approve else "The user denied access"
    )
    if not redirect:
        raise HTTPException(404, "Authorization request expired, connect again from your coding assistant")
    response = JSONResponse({"redirect": redirect})
    clear_cookie(response, CONSENT_COOKIE)
    return response


@app.post("/api/auth/logout")
def logout(request: Request) -> RedirectResponse:
    sessions.drop(request.cookies.get(SESSION_COOKIE))
    response = RedirectResponse(f"{config.base_path()}/", 303)
    clear_cookie(response, SESSION_COOKIE)
    return response


# Docs


@app.get("/api/nav", dependencies=[Depends(require_reader)])
def nav() -> list[dict]:
    return docs.nav(config.docs_dir())


@app.get("/api/page", dependencies=[Depends(require_reader)])
def page(path: str = "") -> dict:
    found = docs.read_page(config.docs_dir(), path)
    if not found:
        raise HTTPException(404, "Page not found")
    fresh = freshness.status(config.docs_dir(), found)
    return {key: found[key] for key in ("title", "file", "markdown")} | {
        "source": source_of(found),
        "owner": fresh["owner"],
        "verified": fresh["verified"],
        "stale": fresh["stale"],
    }


@app.get("/api/search", dependencies=[Depends(require_reader)])
def search(q: str = "") -> list[dict]:
    """The pages whose title or text match what a reader types: the last word may be unfinished."""
    return docs.search(q, SEARCH_LIMIT, prefix=True)


def source_of(page: dict) -> dict | None:
    """Where a synced page lives in its code repository, for the website's edit link."""
    repo, _, path = str(page["meta"].get("source") or "").partition(":")
    if not appdocs.synced(page["file"]) or not repo or not path:
        return None
    branch = (appdocs.state(repo) or {}).get("branch") or "HEAD"
    return {"repo": repo, "path": path, "edit_url": f"{github.WEB}/{repo}/edit/{branch}/{path}"}


@app.get("/api/files/{path:path}", dependencies=[Depends(require_reader)])
def file(path: str) -> FileResponse:
    found = docs.resolve_file(config.docs_dir(), path)
    if not found:
        raise HTTPException(404, "File not found")
    return FileResponse(found, headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})


# Changes: the docs repository's open pull requests, reviewed and approved on the website


async def docs_token(settings: dict = Depends(require_configured)) -> str:
    return await github.installation_token(settings["app"], settings["installation_id"])


@app.get("/api/changes", dependencies=[Depends(require_reader)])
async def change_list(settings: dict = Depends(require_configured), token: str = Depends(docs_token)) -> list[dict]:
    return await changes.listed(token, settings["repo"]["full_name"])


@app.get("/api/changes/{number}", dependencies=[Depends(require_reader)])
async def change(
    number: int, request: Request, response: Response, settings: dict = Depends(require_configured), token: str = Depends(docs_token)
) -> dict:
    """`can_approve` tells the website whether to offer the approval. The approval itself checks again."""
    repo = settings["repo"]["full_name"]
    found = await changes.read(token, repo, number, settings["repo"]["private"])
    if not found:
        raise HTTPException(404, "Change not found: it may belong to another repository")
    session = await viewer(request, response, settings)
    try:
        can_approve = bool(session) and await github.user_can_write(session.token, repo)
    except github.Unauthorized:
        can_approve = False
    return found | {"can_approve": can_approve}


async def require_user(request: Request, response: Response, settings: dict = Depends(require_configured)) -> sessions.Session:
    session = await viewer(request, response, settings)
    if not session:
        raise HTTPException(401, "Sign in with GitHub to approve changes")
    if not can_read(settings, session):
        raise HTTPException(403, sessions.NO_ACCESS)
    return session


class Approval(BaseModel):
    sha: str  # the last commit the approver saw


@app.post("/api/changes/{number}/approve")
async def approve_change(
    number: int,
    approval: Approval,
    background: BackgroundTasks,
    session: sessions.Session = Depends(require_user),
    settings: dict = Depends(require_configured),
) -> dict[str, bool]:
    """Merge the pull request as the signed-in user. The session cookie is SameSite, and the body is JSON, so only
    a page on Ohara's own site can approve."""
    repo = settings["repo"]["full_name"]
    try:
        methods = await github.merge_methods(session.token, repo)
        if not methods:
            raise HTTPException(403, "Approving a change needs write access to the docs repository: ask an admin for it on GitHub")
        await github.merge_pull(session.token, repo, number, approval.sha, methods[0])
    except github.Unauthorized:
        raise HTTPException(401, "Your GitHub sign-in expired: sign in again")
    except github.Refused as refused:
        raise HTTPException(409, str(refused))
    changes.forget()
    background.add_task(safe_sync)  # the webhook does it too, when GitHub can reach Ohara
    return {"merged": True}


# GitHub webhooks


@app.post("/api/github/webhook")
async def webhook(request: Request, background: BackgroundTasks) -> dict:
    """Pushes to the docs repository rebuild the site. Pushes to other repositories the app is
    installed on flag the pages that cover the changed code."""
    settings = store.load()
    body = await request.body()
    secret = (settings.get("app") or {}).get("webhook_secret")
    if not secret or not github.valid_signature(secret, body, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(401, "Invalid signature: check the webhook secret of the GitHub App")
    repo = settings.get("repo")
    payload = json.loads(body)
    event = request.headers.get("X-GitHub-Event")
    if repo and event == "installation_repositories" and payload.get("installation", {}).get("id") == settings.get("installation_id"):
        if config.max_code_repositories() is not None:  # an added or removed repository changes which ones are connected
            background.add_task(safe_sync_repositories)
            return {"synced": False, "repositories": True}
        for added in payload.get("repositories_added", []):
            background.add_task(safe_sync_app, added["full_name"])
        for removed in payload.get("repositories_removed", []):
            background.add_task(safe_remove_app, removed["full_name"])
        return {"synced": False, "repositories": True}
    source = payload.get("repository") or {}
    if not repo or not source.get("full_name"):
        return {"synced": False}
    if source["full_name"] != repo["full_name"]:
        if event == "push" and payload.get("ref") == f"refs/heads/{source.get('default_branch')}" and payload.get("installation"):
            background.add_task(safe_check_code, payload)
            return {"synced": False, "checked": True}
        return {"synced": False}
    if event == "push" and payload.get("ref") == f"refs/heads/{repo['default_branch']}":
        background.add_task(safe_sync)
        return {"synced": True}
    if event == "repository":
        background.add_task(safe_sync)
        background.add_task(safe_sync_repositories)  # a change of visibility changes which code repositories sync
        return {"synced": True}
    return {"synced": False}


async def check_code(payload: dict) -> None:
    """Sync the app docs a push changed, and flag the docs pages that cover the changed code. A repository past
    `OHARA_MAX_CODE_REPOSITORIES` is left alone."""
    settings = store.load()
    full_name, before, after = payload["repository"]["full_name"], payload["before"], payload["after"]
    if config.max_code_repositories() is not None:
        token = await github.installation_token(settings["app"], settings["installation_id"])
        repos = appdocs.connected(await github.installation_repos(token), settings["repo"]["full_name"])
        if full_name not in {repo["full_name"] for repo in repos}:
            return
    if set(before) == {"0"}:  # a new branch: no previous commit to compare with
        commits = payload.get("commits", [])
        files = sorted({name for commit in commits for key in ("added", "modified", "removed") for name in commit.get(key, [])})
    else:
        token = await github.installation_token(settings["app"], payload["installation"]["id"])
        files = await github.changed_files(token, full_name, before, after)
    if appdocs.needs_sync(full_name, files):
        await safe_sync_app(full_name, after)
    compare = f"{github.WEB}/{full_name}/compare/{before[:12]}...{after[:12]}"
    flagged = await asyncio.to_thread(freshness.record_push, config.docs_dir(), full_name, files, compare)
    if flagged:
        log.info("code change in %s flagged %s", full_name, ", ".join(flagged))


async def safe_check_code(payload: dict) -> None:
    try:
        await check_code(payload)
    except Exception:
        log.exception("code change check failed")


# MCP server


app.router.add_route("/mcp", mcp_server.app, methods=["GET", "POST", "DELETE"], include_in_schema=False)
app.router.routes.extend(mcp_server.oauth_routes())


# Search engines and link previews: public docs only


def public_repo() -> str | None:
    """The docs repository's name when anyone can read the docs, which search engines and link previews then can too."""
    settings = store.load()
    return settings["repo"]["full_name"] if store.configured(settings) and not settings["repo"]["private"] else None


def page_url(path: str) -> str:
    return f"{config.base_url()}/{quote(path)}"


@app.get("/robots.txt", include_in_schema=False)
def robots() -> PlainTextResponse:
    if not public_repo():
        return PlainTextResponse("User-agent: *\nDisallow: /\n")
    return PlainTextResponse(f"User-agent: *\nDisallow: {config.base_path()}/api/\n\nSitemap: {page_url('sitemap.xml')}\n")


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap() -> Response:
    if not public_repo():
        raise HTTPException(404, "No sitemap: the docs are private")
    urls = "".join(f"  <url><loc>{html.escape(page_url(path))}</loc></url>\n" for path, _, _ in docs.pages(config.docs_dir()))
    xml = f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n'
    return Response(xml, media_type="application/xml")


# React app


static = config.static_dir()
if (static / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> Response:
        if path.startswith("api/"):
            raise HTTPException(404, "No such API route: check the path")
        candidate = (static / path).resolve()
        if path and candidate.is_relative_to(static.resolve()) and candidate.is_file():
            return FileResponse(candidate)
        return HTMLResponse(page_html(path))


@functools.cache
def index_html() -> str:
    """The React app's page, with its assets and routes moved under the base path."""
    base = config.base_path()
    page = (static / "index.html").read_text().replace('="./', f'="{base}/')
    return page.replace("<head>", f'<head>\n    <meta name="ohara-base" content="{base}" />', 1)


def page_html(path: str) -> str:
    """The React app's page, with the title, description, and link preview tags of the public docs page at `path`.
    Private docs, and any other path, keep the app's own title and nothing else."""
    repo = public_repo()
    found = docs.read_page(config.docs_dir(), path) if repo else None
    if not found:
        return index_html()
    texts = (f"{found['title']} – {repo}", docs.summary(found["markdown"]), page_url(path.strip("/")))
    title, description, url = (html.escape(text) for text in texts)
    tags = [
        f'<link rel="canonical" href="{url}" />',
        f'<meta property="og:site_name" content="{html.escape(repo)}" />',
        f'<meta property="og:title" content="{title}" />',
        f'<meta property="og:url" content="{url}" />',
        '<meta property="og:type" content="article" />',
        '<meta name="twitter:card" content="summary" />',
    ]
    if description:
        tags += [f'<meta name="description" content="{description}" />', f'<meta property="og:description" content="{description}" />']
    page = re.sub(r"<title>.*?</title>", lambda _: f"<title>{title}</title>", index_html(), count=1)
    return page.replace("</head>", "".join(f"  {tag}\n  " for tag in tags) + "</head>", 1)


class BasePath:
    """Serve Ohara under the path of OHARA_URL, such as https://acme.com/docs, and send the rest of the host there.

    OAuth discovery stays at the host's root, as clients look for it there (RFC 8414 and RFC 9728).
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        base = config.base_path()
        if scope["type"] != "http" or not base:
            return await self.app(scope, receive, send)
        path = scope["path"]
        if path == f"{AUTH_METADATA}{base}":
            path = f"{base}{AUTH_METADATA}"
        if path.startswith(f"{base}/"):
            return await self.app({**scope, "path": path, "root_path": base}, receive, send)
        if path.startswith(f"{RESOURCE_METADATA}{base}/"):
            return await self.app(scope, receive, send)
        if scope["method"] in ("GET", "HEAD"):
            query = scope["query_string"].decode()
            target = f"{base}/" if path in ("/", base) else f"{base}{path}"
            return await RedirectResponse(f"{target}?{query}" if query else target, 308)(scope, receive, send)
        await PlainTextResponse("Not found", 404)(scope, receive, send)


app.add_middleware(BasePath)

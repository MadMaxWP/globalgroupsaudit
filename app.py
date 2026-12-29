import gzip
import hashlib
import os
import re
from pathlib import Path

from flask import Flask, abort, jsonify, redirect, render_template, request, send_from_directory, url_for
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from audit import live, site

folder = Path(__file__).parent
cdn = os.environ.get("AUDIT_CDN", "https://tools-static.wmflabs.org/cdnjs/ajax/libs")
assets = {
    "vue": f"{cdn}/vue/3.5.44/vue.esm-browser.prod.min.js",
    "codex": f"{cdn}/codex/2.7.0/codex.min.js",
    "icons": f"{cdn}/codex-icons/2.7.0/codex-icons.min.js",
    "codex_css": f"{cdn}/codex/2.7.0/codex.style.css",
    "tokens": f"{cdn}/codex-design-tokens/2.7.0/theme-wikimedia-ui.css",
    "dark": f"{cdn}/codex-design-tokens/2.7.0/theme-wikimedia-ui-mode-dark.css",
}

app = Flask(__name__, static_folder=None)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)


def make_version():
    # the build service sets every file time to 1980, so go by what's in the files
    found = hashlib.sha1()
    for path in sorted((folder / "static").rglob("*")):
        if path.is_file():
            found.update(path.read_bytes())
    return found.hexdigest()[:10]


version = make_version()


def find_commit():
    # the build service keeps the .git folder, so the running commit can be read from it
    try:
        head = (folder / ".git/HEAD").read_text().strip()
        if head.startswith("ref: "):
            head = (folder / ".git" / head[5:]).read_text().strip()
    except OSError:
        return ""
    return head if re.fullmatch("[0-9a-f]{40}", head) else ""


commit = find_commit()


# the version is in the path, so after a deploy browsers get all files new
@app.get(f"/static/{version}/<path:name>")
def static_file(name):
    return send_from_directory(folder / "static", name, max_age=31536000, etag=version, last_modified=0)


def page():
    return render_template("index.html", assets=assets, static=f"/static/{version}", commit=commit), 200, {"Cache-Control": "no-cache"}


def answer(data):
    if data is None:
        abort(404)
    return pack(jsonify(data), "public, max-age=60")


def pack(response, cache):
    response.headers["Cache-Control"] = cache
    response.vary.add("Accept-Encoding")
    # the full list is 300 kb, about a tenth of that when packed
    if "gzip" in request.accept_encodings and len(response.data) > 2000:
        response.data = gzip.compress(response.data, 6)
        response.headers["Content-Encoding"] = "gzip"
    return response


@app.get("/")
@app.get("/requests")
@app.get("/about")
def simple_page():
    return page()


@app.get("/user/")
def find_user():
    # pressing enter in the search box lands here
    name = request.args.get("search", "").strip()
    return redirect(url_for("user_page", name=name)) if name else page()


@app.get("/user/<path:name>")
def user_page(name):
    return page()


@app.get("/api/people")
def api_people():
    return answer(site.everyone())


@app.get("/api/user/<path:name>")
def api_user(name):
    found = site.user(name)
    return answer(found and found | {"live": live.enabled})


# post, so crawlers don't start one. only for people in the groups, so it can't be used for everyone
@app.post("/api/check/<path:name>")
def api_check(name):
    name = site.tidy(name)
    if not live.enabled or not site.is_member(name):
        abort(404)
    try:
        return pack(jsonify(live.check(name)), "no-store")
    except live.Busy:
        abort(503)


@app.get("/api/search")
def api_search():
    return answer(site.search(request.args.get("q", "")[:100]))


@app.get("/api/about")
def api_about():
    return answer(site.about())


@app.get("/healthz")
def healthz():
    return "ok", 200, {"Content-Type": "text/plain", "Cache-Control": "no-store"}


@app.errorhandler(Exception)
def on_error(error):
    code = error.code if isinstance(error, HTTPException) else 500
    if code == 500:
        # the real error goes to the log, not to people
        app.logger.exception("error on %s", request.path)
    if isinstance(error, HTTPException) and not request.path.startswith("/api/"):
        return error
    text = {404: "Not found.", 503: "Too many checks are running. Please try again in a moment.", 500: "The data could not be read. Please try again in a moment."}.get(code, "Request failed.")
    return (jsonify(error=text) if request.path.startswith("/api/") else text), code

from pathlib import Path

from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

# Written by "npm run build" in the frontend folder.
WEB_FOLDER = Path(__file__).parent / "web_build"
WEB_PAGE = WEB_FOLDER / "index.html"

# Speech goes straight from the browser to Google, with a key that works once.
CONTENT_POLICY = (
    "default-src 'self'; connect-src 'self' wss://generativelanguage.googleapis.com; "
    "img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)
PAGE_HEADERS = {
    "Cache-Control": "no-cache",
    # Kept close to the user, so the page opens while the server is still starting.
    # Vercel drops it with each new version of the site.
    "Vercel-CDN-Cache-Control": "public, max-age=31536000",
    "Content-Security-Policy": CONTENT_POLICY,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "camera=(), geolocation=(self), microphone=(self)",
}


class WebAssets(StaticFiles):
    """Built files have a hash in their name, so browsers and the CDN may keep them."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response

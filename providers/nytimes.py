import base64
import os
import re
import threading
from html import escape

import demjson3
from http_client import http
from bs4 import BeautifulSoup

from .exceptions import DataDomeBlockedError, UpstreamResponseError, sentry_block_error
from .common import Article, add_figure, decode_id, fix_links
from metrics import upstream_request_timer

_URL_ID_PATTERN = re.compile(r"https:\/\/(?:www\.)?nytimes\.com(\/.+\.html)")

_PAGE_DATA_PATTERN = re.compile(r"<script>window.__preloadedData = ({.+});<\/script>")

# DataDome (NYT's anti-bot) only lets requests through when they look like a
# full browser: a Chrome user agent plus the standard Accept headers. A bare
# user agent or a Firefox one gets a 403 challenge page.
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Host": "www.nytimes.com",
}

# When DataDome escalates to a JavaScript challenge (which plain `requests`
# cannot solve), we fall back to a headless browser that runs the challenge
# and reads the rendered page. No manual cookie/token required: the browser
# acquires its own `datadome` cookie bound to the server IP and re-solves it
# automatically whenever it expires. Set NYTIMES_DATADOME_COOKIE only to force
# a specific cookie instead of letting the browser handle it.
_COOKIES = {}

# Headless-browser settings that make Chromium look like a real desktop
# browser so DataDome's JS challenge resolves instead of hard-blocking.
# Flags are tuned light for low-end hardware (old CPUs): no GPU, no shared
# memory, no background noise.
_BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
_BROWSER_ARGS = [
    "--disable-blink-features=AutomationControlled",
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--disable-gpu",
    "--disable-extensions",
    "--disable-background-networking",
    "--no-first-run",
    "--disable-translate",
]
_STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
window.chrome = { runtime: {} };
Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
"""

# We only read the article's JSON payload, not its pixels, so heavy resources
# can be skipped to speed up page load on slow hardware.
_BLOCKED_RESOURCE_TYPES = {"image", "stylesheet", "font", "media"}


_thread_state = threading.local()


def _get_context():
    """Return a per-thread headless Chromium browser + context, created lazily
    on first use and reused across requests in that thread.

    Reusing the browser avoids paying Chromium's start-up cost per request, and
    reusing the *context* keeps its cookie jar, so a `datadome` cookie earned on
    one request is still valid for the next: warm requests skip the DataDome
    interstitial and load the article in a single navigation.
    """
    from playwright.sync_api import sync_playwright

    if getattr(_thread_state, "context", None) is None:
        pw = sync_playwright().start()
        browser = pw.chromium.launch(headless=True, args=_BROWSER_ARGS)
        ctx = browser.new_context(
            user_agent=_BROWSER_UA,
            viewport={"width": 1366, "height": 768},
            locale="en-US",
        )
        ctx.add_init_script(_STEALTH_JS)
        # Skip heavy resources: we only need the JSON payload, not pixels.
        ctx.route(
            "**/*",
            lambda route: route.abort()
            if route.request.resource_type in _BLOCKED_RESOURCE_TYPES
            else route.continue_(),
        )
        _thread_state.pw = pw
        _thread_state.browser = browser
        _thread_state.context = ctx
    return _thread_state.context


def _fetch_with_browser(article_path):
    """Render an NYT article in a headless browser so DataDome's JS challenge
    can resolve, and return ``(html, datadome_cookie_value)``.

    The browser and context are reused per thread (see `_get_context`); only a
    throwaway page is created and closed per call. Returns ``(None, None)`` if
    the page never loads usable content.
    """
    try:
        from playwright.sync_api import (
            TimeoutError as PWTimeout,
            Error as PWError,
        )
    except ImportError:
        return None, None

    url = f"https://www.nytimes.com{article_path}"
    ctx = _get_context()
    page = ctx.new_page()

    html = None
    for _ in range(3):
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            # The article page defines window.__preloadedData inline, so it is
            # present right after domcontentloaded. The DataDome interstitial
            # never defines it and never resolves on its own, so keep this wait
            # short: a long timeout would just burn time on a page that will
            # never match.
            page.wait_for_function(
                "() => window.__preloadedData !== undefined", timeout=1500
            )
            html = page.content()
            break
        except (PWTimeout, PWError):
            # Interstitial (cookie expired/missing): give its JS a moment to set
            # the cookie, then reload on the next loop (the reload passes with it).
            page.wait_for_timeout(700)

    datadome = (
        next((c["value"] for c in ctx.cookies() if c["name"] == "datadome"), None)
        if html
        else None
    )
    page.close()  # keep browser + context alive for the next request
    return html, datadome


def _build_inline(inline):
    content = escape(inline.get("text", ""))

    for text_format in inline.get("formats", []):
        typename = text_format["__typename"]

        if typename == "LinkFormat":
            url = escape(text_format.get("url", ""), quote=True)
            id = NYTimesArticle.get_id_from_url(url)
            if id != None:
                url = f"/{NYTimesArticle.SLUG}/{id}"
                
            title = text_format.get("title")
            title = f' title="{escape(title, quote=True)}"' if title else ""
            content = f'<a target="_blank" href="{url}"{title}>{content}</a>'
        elif typename in ("BoldFormat", "StrongFormat"):
            content = f"<strong>{content}</strong>"
        elif typename in ("ItalicFormat", "EmphasisFormat"):
            content = f"<em>{content}</em>"
        elif typename == "UnderlineFormat":
            content = f"<u>{content}</u>"
        
        sentry_block_error("inline:"+typename)

    return content


def _build_content(content):
    return "".join(
        _build_inline(item)
        if item.get("__typename") == "TextInline"
        else _build_block(item)
        for item in content or []
    )


def _get_image_url(media):
    crops = media.get("crops") or []
    renditions = crops[0].get("renditions") if crops else []
    return renditions[-1].get("url") if renditions else media.get("url")


def _build_image(media):
    if not media:
        return ""

    url = _get_image_url(media)
    if not url:
        return ""

    caption = media.get("caption") or {}
    if isinstance(caption, dict):
        caption = caption.get("text", "")

    return add_figure(
        escape(url, quote=True),
        caption=escape(media.get("credit", ""), quote=True),
        title=escape(caption),
    )


def _build_block(block):
    if not block:
        return ""

    typename = block["__typename"]
    
    if typename == "Heading1Block":
        return f"<h1>{_build_content(block.get('content'))}</h1>"
    elif typename == "Heading2Block":
        return f"<h2>{_build_content(block.get('content'))}</h2>"
    elif typename in ("ParagraphBlock", "SummaryBlock", "DetailBlock"):
        return f"<p>{_build_content(block.get('content'))}</p>"
    elif typename == "TextOnlyDocumentBlock":
        return _build_content(block.get("content"))
    elif typename == "ListItemBlock":
        return f"<li>{_build_content(block.get('content'))}</li>"
    elif typename == "ListBlock":
        style = str(
            block.get("listType")
            or block.get("listStyle")
            or block.get("style")
            or block.get("type")
            or ""
        ).upper()
        tag = "ul" if "UNORDERED" in style else "ol"
        items = block.get("items") or block.get("content") or []
        content = "".join(
            _build_block(item)
            if item.get("__typename") == "ListItemBlock"
            else f"<li>{_build_block(item)}</li>"
            for item in items
        )
        return f"<{tag}>{content}</{tag}>"
    elif typename == "GridBlock":
        content = "".join(_build_image(media) for media in block.get("gridMedia", []))
        caption = block.get("caption") or ""
        if isinstance(caption, dict):
            caption = caption.get("text", "")
        caption = f"<figcaption>{escape(caption)}</figcaption>" if caption else ""
        return f'<div class="gallery">{content}{caption}</div>'
    elif typename == "ImageBlock":
        return _build_image(block.get("media"))
    elif typename == "InteractiveBlock":
        interactive = block.get("media") or block
        html = interactive.get("html") or interactive.get("embedCode")
        if html:
            return f'<div class="interactive">{html}</div>'

        url = interactive.get("url")
        if url:
            return (
                '<iframe class="interactive" '
                f'src="{escape(url, quote=True)}" loading="lazy"></iframe>'
            )
    elif typename == "Dropzone":
        # Ad / layout placeholder, no readable content
        return ""
    elif typename == "HeaderBasicBlock":
        return ""
    elif typename == "RelatedLinksBlock":
        title = _build_content(block.get("title"))
        links = []
        for related in block.get("related", []):
            headline = related.get("promotionalHeadline") or (related.get("headline") or {}).get("default") or ""
            url = escape(related.get("url", ""), quote=True)
            links.append(f'<li><a href="{url}">{escape(headline)}</a></li>')

        title_html = f"<h2>{title}</h2>" if title else ""
        return f'<div class="related-links">{title_html}<ul>{"".join(links)}</ul></div>'

    sentry_block_error(typename)

    return None


class NYTimesArticle(Article):
    SLUG = "nyt"
    PROVIDER = "New York Times"
    FAVICON = "https://static01.nyt.com/vi-assets/static-assets/assets/favicon-BfpYO4zl.svg"
    LISTED = False

    def __init__(self, article_id: str):
        data = NYTimesArticle.get_data(article_id)

        report = []
        content = ""
        for block in data["sprinkledBody"]["content"]:
            built = _build_block(block)
            if built == None:
                report.append(f"- Unhandled `{block['__typename']}` block")
            else:
                content += built

        report = list(set(report))
        image = data["promotionalImage"]["socialMediaRendition"]["rendition"]["url"]
        caption = " &copy; ".join(filter(None, [((data["promotionalImage"]["image"].get("caption") or {}).get("text") or "").strip(), (data["promotionalImage"]["image"].get("credit") or "").strip()]))
        content = add_figure(image, caption) + content

        soup = BeautifulSoup(content, features="html.parser")
        fix_links(soup)
        content = soup.decode_contents()

        content = "<!--\n" + "\n".join(report) + "\n-->" + content

        super().__init__(
            id=article_id,
            headline=data["headline"]["default"],
            subheadline=data["summary"],
            content=content,
            url=data["url"],
            image=image
        )

    def get_id_from_url(url: str):
        match = _URL_ID_PATTERN.search(url)
        if match is None:
            return None

        return base64.b64encode(match.group(1).encode()).decode("ascii")

    def _get_data(content):
        match = _PAGE_DATA_PATTERN.search(content)
        if match is None:
            return None

        return demjson3.decode(match.group(1))
    
    @classmethod
    @upstream_request_timer
    def get_data(cls, id):
        article_path = decode_id(id)
        r = http.get(
            f"https://www.nytimes.com{article_path}",
            headers=_HEADERS,
            cookies=_COOKIES,
            raise_for_status=False,
        )

        if r.status_code == 403:
            # DataDome threw a JS challenge: let a headless browser solve it.
            html, datadome = _fetch_with_browser(article_path)
            if html is None:
                raise DataDomeBlockedError(
                    "New York Times is behind DataDome and the headless browser "
                    "could not load the article."
                )
            # Reuse the cookie the browser earned (bound to this server IP) so
            # subsequent plain `requests` calls stay fast until it expires.
            if datadome:
                http.session.cookies.set("datadome", datadome, domain="www.nytimes.com")
        else:
            r.raise_for_status()
            html = r.content.decode()

        page = NYTimesArticle._get_data(html)
        # NYT moved the payload from `initialData` to Remix's `loaderData`
        loader = (page or {}).get("loaderData") or (page or {}).get("initialData")
        article = (loader or {}).get("data", {}).get("article")
        if article is None:
            raise UpstreamResponseError(
                "New York Times returned a page without article data"
            )
        return article


if __name__ == "__main__":
    article = NYTimesArticle.get_from_url(
        "https://www.nytimes.com/2026/07/25/opinion/boy-scouts-girls-gender.html"
    )

    print(article)

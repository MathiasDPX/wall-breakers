import base64
import re
from urllib.parse import urlparse, urlunparse
from datetime import datetime

from http_client import http
from bs4 import BeautifulSoup

from .exceptions import sentry_block_error
from .common import Article, add_figure, decode_id, fix_link, fix_links
from metrics import upstream_request_timer

_URL_ID_PATTERN = re.compile(r"(https:\/\/www\.washingtonpost\.com/.+)")


def _sanitize_html(html):
    soup = BeautifulSoup(html, features="html.parser")
    
    fix_links(soup)
    for link in soup.find_all("a", href=True):        
        if link["href"].startswith("FTS_"):
            link.unwrap()
            continue
        
        if link["href"].startswith("https://www.amazon."):
            # Remove marketing/tracking parameters
            parsed = urlparse(link["href"])
            clean_url = urlunparse((
                parsed.scheme,
                parsed.netloc,
                parsed.path,
                "",  # params
                "",  # query
                ""   # fragment
            ))
            link["href"] = clean_url
            
    return soup.decode_contents()

def _build_video(block):
    mp4s = block.get("streams", {}).get("mp4") or []
    best = max(mp4s, key=lambda stream: stream.get("bitrate", 0), default={})
    url = best.get("url") or block.get("mediaURL")

    if not url:
        return add_figure(block.get("imageURL", ""), caption=block.get("fullcaption", ""))

    return add_figure(url, caption=block.get("fullcaption", ""), title=block.get("blurb", ""))

def _build_list(block):
    tag = "ol" if block.get("subtype") == "ordered" else "ul"
    items = "".join(f"<li>{_sanitize_html(item)}</li>" for item in block.get("content", []) if item)

    return f"<{tag}>{items}</{tag}>"

def _build_context_box(block):
    headline = block.get("headline")
    content = f"<h3>{headline}</h3>" if headline else ""

    for page in block.get("content_pages", []):
        for element in page.get("content_elements", []):
            content += _build_block(element)

    return f"<aside>{content}</aside>"

def _build_block(block):
    typename = block.get("type")
    
    if typename == "image":
        return add_figure(block['imageURL'], caption=block.get('fullcaption', ''), title=block.get("blurb", ""))
    elif typename == "sanitized_html":
        return "<p>" + _sanitize_html(block["content"]) + "</p>"
    elif typename == "audio":
        return f"<audio controls src=\"{block['rawUrl']}\"></audio>"
    elif typename == "video":
        return _build_video(block)
    elif typename == "list":
        return _build_list(block)
    elif typename == "context_box":
        return _build_context_box(block)
    elif typename == "element_group":
        return "".join(_build_block(element) for element in block.get("content_elements", []))
    elif typename == "correction":
        return f"<aside><em>{block.get('content', '')}</em></aside>"
    elif typename == "interstitial_link":
        return f'<p><a target="_blank" href="{fix_link(block["url"])}">{block.get("content", block["url"])}</a></p>'
    elif typename == "web_embed":
        oembed = block.get("oembed")
        if oembed:
            return oembed
        url = block.get("url")
        return f'<p><a target="_blank" href="{url}">{url}</a></p>' if url else ""
    elif typename == "divider":
        return "<hr>"
    elif typename == "podcast":
        caption = block.get("episodeName") or block.get("seriesName") or ""
        caption = f"<figcaption>{caption}</figcaption>" if caption else ""
        return f"<figure><audio controls src=\"{block['completeUrl']}\"></audio>{caption}</figure>"
    elif typename == "block_quote":
        return "<blockquote>" + _sanitize_html(block.get("content", "")) + "</blockquote>"
    elif typename in ["ad", "elevated_byline", "kicker", "title", "deck", "date", "byline", "toggle", "autorecirc_carousel", "author_info", "expand_card", "sub_nav"]:
        return ""
    elif typename == "link":
        # Anchors and the comments section carry no readable content
        return ""
    elif typename == "pdf":
        url = block.get("url", "")
        return f"<a href=\"{url}\" target=\"_blank\">Read PDF</a>"
    elif typename == "pin":
        return ""
    
    sentry_block_error(typename)
    
    return ""


class WashingtonPostArticle(Article):
    SLUG = "wp"
    PROVIDER = "Washington Post"
    FAVICON = "https://www.washingtonpost.com/favicon.svg"
    
    def __init__(self, article_id: str):
        article_path = decode_id(article_id)
        data = WashingtonPostArticle.get_data(article_id)

        content = ""
        
        # Invert the audio block with its next block (hopefully the article audio with the first figure)
        for i, block in enumerate(data["items"][:-1]):
            if block["type"] == "audio":
                data["items"][i], data["items"][i + 1] = data["items"][i + 1], data["items"][i]
                break
        
        for block in data["items"]:
            content += _build_block(block)

        first_publish = data.get("first_published")

        super().__init__(
            id=article_id,
            headline=data["title"],
            subheadline=data["blurb"],
            content=content,
            url=article_path,
            image=data["socialImage"],
            publication_date=datetime.fromtimestamp(first_publish/1000) if first_publish else None
        )
    
    def get_id_from_url(url: str):
        match = _URL_ID_PATTERN.search(url)
        if match is None:
            return None

        return base64.b64encode(match.group(1).encode()).decode("ascii")
    
    @classmethod
    @upstream_request_timer
    def get_data(cls, id):
        article_path = decode_id(id)
        r = http.get("https://rainbowapi-a.wpdigital.net/rainbow-data-service/rainbow/content-by-url.json", params={"url": article_path+"&platform=iphoneclassic&followLinks=false"}, timeout=30)
        
        r.raise_for_status()
        return r.json()


if __name__ == "__main__":
    article = WashingtonPostArticle.get_from_url("https://www.washingtonpost.com/opinions/2026/07/26/christopher-nolan-odyssey-shows-cost-online-rage/")

    print(article)

import re
from datetime import datetime
from html import escape
from http_client import http
from bs4 import BeautifulSoup

from .exceptions import sentry_block_error
from .common import Article, fix_links, add_figure, make_figcaption
from metrics import upstream_request_timer

_URL_ID_PATTERN = re.compile(
    r"https:\/\/www\.ft\.com\/content\/([a-z0-9]{8}-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{12}).*"
)

_FLOURISH_ID_PATTERN = re.compile(r"flourish\.studio(?:%2F|/)visualisation(?:%2F|/)(\d+)")

def _picture_url(picture):
    image = picture["images"][0]
    source_set = image.get("sourceSet")

    if source_set:
        return source_set[len(source_set) // 2]["url"]

    return image.get("url") or picture["fallbackImage"]["url"]

def _build_block(block, references):
    # All subblocks are build with unsafe set to True cuz the body blocks will be builds safely
    typename = block["type"]
    
    if typename == "text":
        return block["value"]
    elif typename == "break":
        return "<br>"
    elif typename == "emphasis":
        content = _build_blocks(block["children"], unsafe=True, references=references)
        return f"<i>{content}</i>"
    elif typename == "strong":
        content = _build_blocks(block["children"], unsafe=True, references=references)
        return f"<strong>{content}</strong>"
    elif typename == "link":
        content = _build_blocks(block["children"], unsafe=True, references=references)
        return f"<a href=\"{block['url']}\" title=\"{block['title']}\">{content}</a>"
    elif typename == "paragraph":
        return "<p>" + _build_blocks(block["children"], unsafe=True, references=references) + "</p>"
    elif typename == "image-set":
        ref = references[block["data"]["referenceIndex"]]
        picture = ref["picture"]
        if picture is None:
            return ""
        
        return add_figure(_picture_url(picture), make_figcaption(picture["caption"], picture["credit"]))
    elif typename == "video":
        ref = references[block["data"]["referenceIndex"]]
        
        r = http.get("https://next-media-api.ft.com/v1/" + ref["id"])
        r.raise_for_status()
        return _add_video(r.json())
    elif typename == "clip-set":
        ref = references[block["data"]["referenceIndex"]]

        return _add_clip_set(ref)
    elif typename == "flourish":
        ref = references[block["data"]["referenceIndex"]]
        
        return _add_flourish(block, ref)
    elif typename == "recommended":
        ref = references[block["data"]["referenceIndex"]]
        teaser = ref.get("teaser") or {}
        url = teaser.get("url")
        title = block.get("teaserTitleOverride") or teaser.get("title")

        if not url:
            return ""

        return f'<aside><p><a href="{url}">{title}</a></p></aside>'
    elif typename in ["main-image", "info-pair"]:
        return ""
    elif typename == "heading":
        return "<h2>" + _build_blocks(block["children"], unsafe=True, references=references) + "</h2>"
    elif typename == "pullquote":
        source = block.get("source")
        citation = f"<br>- {source}" if source else ""
        return f"<blockquote>{block.get('text', '')}{citation}</blockquote>"
    elif typename == "image-pair":
        return "<div class=\"image-pair\">" + _build_blocks(block["children"], unsafe=True, references=references) + "</div>"
    elif typename == "thematic-break":
        return "<hr>"
    elif typename == "info-box":
        return "<aside>" + _build_blocks(block["children"], unsafe=True, references=references) + "</aside>"
    elif typename == "card":
        title = block.get("title")
        heading = f"<h3>{title}</h3>" if title else ""
        return heading + _build_blocks(block["children"], unsafe=True, references=references)
    elif typename == "table":
        footers = [child for child in block["children"] if child["type"] == "table-footer"]
        rows = [child for child in block["children"] if child["type"] != "table-footer"]
        return (
            "<table>" + _build_blocks(rows, unsafe=True, references=references) + "</table>"
            + _build_blocks(footers, unsafe=True, references=references)
        )
    elif typename == "table-header":
        return "<th>" + _build_blocks(block["children"], unsafe=True, references=references) + "</th>"
    elif typename == "table-caption":
        return "<caption>" + _build_blocks(block["children"], unsafe=True, references=references) + "</caption>"
    elif typename == "table-body":
        return "<tbody>" + _build_blocks(block["children"], unsafe=True, references=references) + "</tbody>"
    elif typename == "table-row":
        return "<tr>" + _build_blocks(block["children"], unsafe=True, references=references) + "</tr>"
    elif typename == "table-cell":
        tag = "th" if block.get("heading") else "td"
        return f"<{tag}>" + _build_blocks(block["children"], unsafe=True, references=references) + f"</{tag}>"
    elif typename == "table-footer":
        return "<p><small>" + _build_blocks(block["children"], unsafe=True, references=references) + "</small></p>"
    elif typename == "list":
        tag = "ol" if block.get("ordered") else "ul"
        return f"<{tag}>" + _build_blocks(block["children"], unsafe=True, references=references) + f"</{tag}>"
    elif typename == "list-item":
        return "<li>" + _build_blocks(block["children"], unsafe=True, references=references) + "</li>"
    elif typename == "in-numbers":
        title = block.get("title")
        heading = f"<h3>{title}</h3>" if title else ""
        return "<aside>" + heading + "<dl>" + _build_blocks(block["children"], unsafe=True, references=references) + "</dl></aside>"
    elif typename == "strikethrough":
        return "<s>" + _build_blocks(block["children"], unsafe=True, references=references) + "</s>"
    elif typename == "definition":
        return f"<dt>{block.get('term', '')}</dt><dd>{block.get('description', '')}</dd>"
    elif typename in ["scrolly-block", "scrolly-section", "scrolly-copy"]:
        return _build_blocks(block["children"], unsafe=True, references=references)
    elif typename == "scrolly-image":
        picture = references[block["data"]["referenceIndex"]]["picture"]
        if picture is None:
            return None
        return add_figure(_picture_url(picture), make_figcaption(picture["caption"], picture["credit"]))
    elif typename == "youtube-video":
        ytb_id = block["url"].split("?v=")[-1]
        return f'<div style="left: 0; width: 100%; height: 0; position: relative; padding-bottom: 56.25%;"><iframe src="https://www.youtube.com/embed/{ytb_id}?rel=0" style="top: 0; left: 0; width: 100%; height: 100%; position: absolute; border: 0;" allowfullscreen scrolling="no" allow="accelerometer *; clipboard-write *; encrypted-media *; gyroscope *; picture-in-picture *; web-share *;" referrerpolicy="strict-origin"></iframe></div>'
    elif typename == "timeline":
        return "<h2>" + block.get("title", "") + "</h2>" + _build_blocks(block.get("children", []), unsafe=True, references=references)
    elif typename == "timeline-event":
        return "<h4>" + block.get("title", "") + "</h4>" + _build_blocks(block.get("children", []), unsafe=True, references=references)
    
    
    sentry_block_error(typename)
    
    return ""

def _build_blocks(blocks, references, unsafe=False):
    content = ""
    for block in blocks:
        content += _build_block(block, references)
        
    if unsafe is False:
        soup = BeautifulSoup(content, features="html.parser")
        fix_links(soup)
        content = soup.decode_contents()
        
    return content


def _add_video(data):
    max_quality = None
    for quality in data["renditions"]:
        if max_quality is None:
            max_quality = quality
            continue
        
        if quality["pixelWidth"] * quality["pixelHeight"] < max_quality["pixelWidth"] * max_quality["pixelHeight"]:
            continue
        
        max_quality = quality
    
    if max_quality is None:
        return ""
    
    posterUrl = data.get("mainImageUrl")
    title = data.get("title")
    captionsUrl = data.get("captionsUrl")
    
    poster_tag = ""
    if posterUrl is not None:
        poster_tag = f" poster=\"{posterUrl}\""
    
    captions_tag = ""
    if captionsUrl is not None:
        captions_tag = f" <track kind=\"captions\" src=\"{captionsUrl}\" />"
        
    title_tag = ""
    if title is not None:
        title_tag = f" title=\"{title}\""
        
    return f"<video controls><source src=\"{max_quality['url']}\"{poster_tag}{title_tag}>{captions_tag}</video>"


def _add_clip_set(ref):
    sources = [
        source
        for clip in ref.get("clips", [])
        for source in clip.get("dataSource", [])
        if source.get("binaryUrl")
    ]

    if not sources:
        return ""

    # Audio sources come with null dimensions
    best = max(sources, key=lambda source: (source.get("pixelWidth") or 0) * (source.get("pixelHeight") or 0))

    return add_figure(best["binaryUrl"], make_figcaption(ref.get("caption"), ref.get("credits")))


def _add_flourish(block, ref):
    fallback_image = ref.get("fallbackImage") or {}

    visualisation_id = str(block.get("id") or "")
    if not visualisation_id.isdigit():
        match = _FLOURISH_ID_PATTERN.search(fallback_image.get("url", ""))
        visualisation_id = match.group(1) if match else ""

    if not visualisation_id:
        fallback_url = fallback_image.get("url")
        return add_figure(fallback_url) if fallback_url else ""

    width = fallback_image.get("width")
    height = fallback_image.get("height")
    ratio = f"{width} / {height}" if width and height else "16 / 9"

    title = escape(block.get("description") or "Flourish visualisation", quote=True)

    return (
        f'<figure><iframe src="https://public.flourish.studio/visualisation/{visualisation_id}/embed"'
        f' frameborder="0" loading="lazy" title="{title}" style="aspect-ratio: {ratio};"></iframe></figure>'
    )

class FinancialTimesArticle(Article):
    SLUG = "ft"
    PROVIDER = "Financial Times"
    FAVICON = "https://images.ft.com/v3/image/raw/ftlogo-v1%3Abrand-ft-logo-square-coloured?source=page-kit&format=svg"

    def __init__(self, article_id: str):
        data = FinancialTimesArticle.get_data(article_id)
        
        main_image = data.get("mainImage")
        image = main_image["url"] if main_image else "static/images/thumbnail.jpg"

        body = data["body"]["structured"]["tree"]
        content = ""
        if main_image:
            content = add_figure(image, make_figcaption(main_image["caption"], main_image["credit"]))
        content += _build_blocks(body["children"], data["body"]["structured"]["references"])

        unixts = data.get("publishedTimestamp")

        super().__init__(
            id=article_id,
            headline=data["title"],
            subheadline=data["standfirst"],
            content=content,
            url=data["url"],
            image=image,
            publication_date=datetime.fromtimestamp(unixts/1000) if unixts else None
        )

    def get_id_from_url(url: str):
        match = _URL_ID_PATTERN.search(url)
        if match is None:
            return None

        return match.group(1)
    
    @classmethod
    @upstream_request_timer
    def get_data(cls, id):
        headers = {
            "Host": "app-api.ft.com",
            "User-Agent": "Mozilla/5.0 (Linux; Android 14; OXF-AN10 Build/UQ1A.240205.07131809; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/124.0.6367.82 Mobile Safari/537.36 ft-app-android/2.297.0-snapshot.86.13390707531003.9209+5a63db4 fruitcake/2142297000 2.297.0-snapshot.86.13390707531003.9209+5a63db4 (640/640dpi ; 1440x2560 ; Build/UQ1A.240205.07131809 ; handset ; model: OXF-AN10 Build/UQ1A.240205.07131809 ; AndroidVersion: Android 14 ; manufacturer: Honor) sencha"
        }
        
        r = http.get(
            f"https://app-api.ft.com/__content/v6/article/{id}?useVanities=false",
            headers=headers
        )
        r.raise_for_status()
        return r.json()["data"]["content"]


if __name__ == "__main__":
    article = FinancialTimesArticle.get_from_url("https://www.ft.com/content/32a70a3c-7d28-40b4-808e-36edb58c7d01")
    
    print(article)

import re
from datetime import datetime

from http_client import http
from bs4 import BeautifulSoup

from .exceptions import sentry_block_error
from .common import Article, add_figure, fix_links, make_figcaption
from metrics import upstream_request_timer

_URL_ID_PATTERN = re.compile(
    r"https:\/\/www\.liberation\.fr\/.+_([A-Z0-9]+)(?:.+)?"
)

_DAILYMOTION_ID_PATTERN = re.compile(r"(?:dai\.ly/|dailymotion\.com/(?:embed/)?video/)([a-zA-Z0-9]+)")

_HEADERS = {"x-api-key": "a7X29mBvQeP1Ld98CgF2rK5uTzWY4h"}  # Mobile app apikey


def get_audio_url(article_url):
    data = {
        "forceRegeneration": False,
        "loadProduction": False,
        "parseOnly": False,
        "templateName": "liberation_random_voice",
        "url": article_url,
    }

    r = http.post(
        "https://api.podle.io/v1/player/read",
        json=data,
        headers={
            "Authorization": "Bearer f253235592a3c380ef007b488dc879852d7418c2170cf1dc67343babf5ddcd6d"
        },
    )
    r.raise_for_status()

    return r.json()


def _sanitize_html(html):
    soup = BeautifulSoup(html, features="html.parser")

    fix_links(soup)

    return soup.decode_contents()


def _build_block(block):
    typename = block["type"]

    if typename == "text":
        return "<p>" + _sanitize_html(block["content"]) + "</p>"
    elif typename == "header":
        if block["level"] == 6:
            return ""

        return (
            f"<h{block['level']}>"
            + _sanitize_html(block["content"])
            + f"</h{block['level']}>"
        )
    elif typename == "link_list":
        # read also
        return ""
    elif typename == "custom_embed":
        subtype = block.get("subtype")
        config = block.get("embed", {}).get("config", {})

        if subtype == "live-timestamp":
            date = datetime.fromisoformat(config["displayTimestamp"])
            return "<h2>" + date.strftime("Le %d/%m à %Hh%M") + "</h2>"
        elif subtype == "encadre":
            title = config.get("title")
            heading = f"<h3>{title}</h3>" if title else ""
            return f"<aside>{heading}<p>{_sanitize_html(config.get('content', ''))}</p></aside>"
        elif subtype == "claimreview":
            claim = config.get("claimReviewed", {})
            conclusion = config.get("alternateName", {})
            content = ""
            if claim.get("value"):
                content += f"<p><strong>{claim.get('label', '')}</strong><br>{claim['value']}</p>"
            if conclusion.get("value"):
                content += f"<p><strong>{conclusion.get('label', '')}</strong><br>{conclusion['value']}</p>"
            return f"<aside>{content}</aside>"
        elif subtype == "dailymotion":
            url = config.get("url", "")
            match = _DAILYMOTION_ID_PATTERN.search(url)
            if match is None:
                return f'<p><a target="_blank" href="{url}">{url}</a></p>' if url else ""

            return f'<figure><iframe src="https://www.dailymotion.com/embed/video/{match.group(1)}" allowfullscreen frameborder="0" loading="lazy"></iframe></figure>'

        sentry_block_error(f"{typename}/{subtype}")

        return ""
    elif typename == "list":
        tag = "ol" if block.get("list_type") == "ordered" else "ul"
        items = "".join(f"<li>{_build_block(item)}</li>" for item in block.get("items", []))
        return f"<{tag}>{items}</{tag}>"
    elif typename == "oembed_response":
        return block.get("raw_oembed", {}).get("html", "")
    elif typename == "reference":
        # An oembed the API didn't resolve, we only get the source URL
        url = block.get("referent", {}).get("id")
        return f'<p><a target="_blank" href="{url}">{url}</a></p>' if url else ""
    elif typename == "image":
        return add_figure(block["url"], make_figcaption(block.get("copyright"), block.get("caption")))
    elif typename == "raw_html":
        return block["content"]
    elif typename == "quote":
        return "<blockquote>" + "".join([_build_block(block) for block in block["content_elements"]]) + "</blockquote>"
    elif typename == "correction":
        return "<p>" + block["text"] + "</p>"

    sentry_block_error(typename)
    
    return ""


class LiberationArticle(Article):
    SLUG = "lib"
    PROVIDER = "Libération"
    FAVICON = "https://www.liberation.fr/pf/resources/images/liberation/favicon.ico?d=249"

    def __init__(self, article_id: str):
        data = LiberationArticle.get_data(article_id)

        content = ""
        for block in data["content_elements"]:
            content += _build_block(block)
            
        url = "https://www.liberation.fr" + data["canonical_url"]
        
        try:
            audio = get_audio_url(url)
            if audio.get("status") == "DONE":
                content = f"<audio controls src=\"{audio['audio_url']}\"></audio>" + content
        except:
            pass

            
        image = "static/images/thumbnail.jpg"
        # Some articles come with a lead art instead of a basic promo item
        promo_items = data.get("promo_items") or {}
        promo_item = promo_items.get("basic") or promo_items.get("lead_art") or {}
        promo_url = (promo_item.get("additional_properties") or {}).get("originalUrl")

        if promo_url:
            image = promo_url
            copyright = promo_item.get("copyright")
            caption = promo_item.get("caption")
            
            content = (
                add_figure(image, make_figcaption(caption, copyright))
                + content
            )

        publish_date = data.get("first_publish_date")

        super().__init__(
            id=article_id,
            headline=data["headlines"]["basic"],
            subheadline=data["subheadlines"]["basic"],
            content=content,
            url=url,
            image=image,
            publication_date=datetime.fromisoformat(publish_date) if publish_date else None
        )

    def get_id_from_url(url: str):
        match = _URL_ID_PATTERN.search(url)
        if match is None:
            return None

        return match.group(1)
    
    @classmethod
    @upstream_request_timer
    def get_data(cls, id):
        params = {
            "website": "liberation",
            "_id": id,
        }
        r = http.get(
            "https://arc.api.liberation.fr/content/v4/", headers=_HEADERS, params=params
        )
        r.raise_for_status()
        return r.json()


if __name__ == "__main__":
    article = LiberationArticle.get_from_url(
        "https://www.liberation.fr/sports/football/zidane-nouveau-selectionneur-de-lequipe-de-france-une-oeuvre-de-patience-et-un-effet-retard-20260728_XJNJUDMOGNHT3MBMVYYJU374XE/"
    )
    
    print(article)

import re

from datetime import datetime
from html import escape

from http_client import http
from bs4 import BeautifulSoup
from flask import abort

from .exceptions import sentry_block_error
from .common import Article, add_figure, fix_link, fix_links
from metrics import upstream_request_timer

_URL_ID_PATTERN = re.compile(r"https:\/\/www\.lequipe\.fr\/(?!explore\/video\/).+\/(\d+)")
_COLOR_PATTERN = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def _build_block(block):
    typename = block["__type"]

    if typename == "article_paragraph":
        if block["layout"] != "text":
            return ""

        return "<p>" + _sanitize_html(block.get("content", "")) + "</p>"
    elif typename == "article_paragraph_media":
        media = block["media"]

        if media.get("__type") == "video":
            return _build_video(media)

        return add_figure(_build_media(media, 1000), media.get("legende"))
    elif typename == "article_paragraph_citation":
        content = block.get("content")

        # Some citations come without any text
        if not content:
            return ""

        caption = block.get('caption')
        if caption is None:
            caption = ""
        else:
            caption = f"<br>- {caption}"
            
        return f"<blockquote>{content}{caption}</blockquote>"
    elif typename == "article_paragraph_focus":
        return f"<blockquote><h3>{block.get('subtitle', '')}</h3><p>{block.get('content', '')}</p></blockquote>"
    elif typename == "article_paragraph_note":
        return _build_note(block)
    elif typename == "article_paragraph_picto":
        # ignore picto cause they usually doesn't work on darkmode
        return f'<h2>{block.get("title", "")}</h2>'
    elif typename == "article_paragraph_poll":
        poll = block["poll"]
        if poll["__type"] == "poll_question":
            answers = poll.get("answers")
            if answers is None:
                return ""
            
            answers_count = sum([answer.get('hits', 0) for answer in answers])
            
            table = f"<table class=\"poll\">"
            table += "".join([
                f'<tr><td class="title">{answer.get("text", "")}</td><td class="hits" style="width:{round((answer.get("hits", 0) / answers_count) * 100)}%">{round((answer.get("hits", 0) / answers_count) * 100)}</td></tr>'
                for answer in answers
            ])
            table += "</table>"
            
            return f"<h3>{poll.get('question', '')}</h3>{table}"
    elif typename in ["article_paragraph_pub", "article_paragraph_widget", "article_paragraph_placeholder_widget", "article_paragraph_playing_field", "article_paragraph_provider", "article_paragraph_source"]:
        return ""

    sentry_block_error(typename)

    return ""


def _build_note_picture(note, block, size=100):
    picture = note.get("picture") or block.get("image") or {}
    url = picture.get("url", "")

    if not url:
        return ""

    url = url.replace("{width}", str(size)).replace("{height}", str(size)).replace("{quality}", "80")

    return f'<img class="note-picture" src="{escape(url, quote=True)}" alt="">'


def _build_note(block):
    note = block.get("note") or {}

    color = note.get("background_color", "")
    if not _COLOR_PATTERN.match(color):
        color = ""

    rating = note.get("rating") or 0
    rating = f'<span class="note-rating">{rating}/10</span>' if rating > 0 else ""

    header = (
        '<div class="note-header">'
        f'{_build_note_picture(note, block)}'
        f'<strong class="note-label">{escape(note.get("label", ""))}</strong>'
        f"{rating}"
        "</div>"
    )

    style = f' style="--note-color:{color}"' if color else ""
    content = block.get("content")

    if not content:
        return f'<div class="note note-team"{style}>{header}</div>'

    return f'<div class="note"{style}>{header}{_sanitize_html(content)}</div>'


def _get_item(items, layout):
    for item in items:
        if item["layout"] == layout:
            return item

    return None


def _sanitize_html(html):
    soup = BeautifulSoup(html, features="html.parser")

    fix_links(soup)
    for a in soup.find_all("a", href=True):
        if a["href"].startswith("/"):
            a["href"] = fix_link(f"https://www.lequipe.fr{a['href']}")

    return soup.decode_contents()


def _build_media(media, height):
    image = media["url"].replace("{width}", str(int(height * media["ratio"])))
    image = image.replace("{height}", str(height))
    image = image.replace("{quality}", "80")

    return image


def _build_video(media):
    provider = media.get("provider")
    video_id = media.get("token") or media.get("id")

    if provider != "DAILYMOTION" or not video_id:
        sentry_block_error(provider or "video")

        return ""

    legend = media.get("legend")
    caption = f"<figcaption>{legend}</figcaption>" if legend else ""

    return (
        "<figure>"
        '<div class="video-wrapper">'
        '<iframe allowfullscreen frameborder="0" width="100%"'
        f' src="https://www.dailymotion.com/embed/video/{escape(video_id, quote=True)}">'
        "</iframe>"
        "</div>"
        f"{caption}"
        "</figure>"
    )


class EquipeArticle(Article):
    SLUG = "ekip"
    PROVIDER = "L'Équipe"
    FAVICON = "https://www.lequipe.fr/favicons/favicon.svg"

    def __init__(self, article_id: str):
        data = EquipeArticle.get_data(article_id)

        content = ""
        body = _get_item(data["items"], "article_body")
        features = _get_item(data["items"], "article_feature")
        
        if body is None or features is None:
            return abort(404)

        for block in body["objet"]["paragraphs"]:
            content += _build_block(block)

        image = None
        if "sharing_image" in data["metas"]:
            if data["metas"]["sharing_image"]["ratio"] != -1:
                if data["metas"]["sharing_image"].get("formats") is None:
                    image = data["metas"]["sharing_image"]["url"].replace("{width}", str(int(1000 * data["metas"]["sharing_image"]["ratio"])))
                    image = image.replace("{height}", str(1000))
                    image = image.replace("{quality}", "80")
                else:  
                    image = _build_media(
                        data["metas"]["sharing_image"]["formats"]["landscape"], 1000
                    )
                content = (
                    add_figure(image, data["metas"]["sharing_image"].get("legende"))
                    + content
                )

        date = features["objet"].get("date")

        super().__init__(
            id=article_id,
            headline=features["objet"].get("long_title", features["objet"]["title"]),
            subheadline=data["metas"].get("description", ""),
            content=content,
            url=data.get("urls", {}).get("web", ""),
            image=image,
            publication_date=datetime.fromisoformat(date) if date else None
        )

    def get_id_from_url(url: str):
        match = _URL_ID_PATTERN.search(url)
        if match is None:
            return None

        return match.group(1)
    
    @classmethod
    @upstream_request_timer
    def get_data(cls, id):
        r = http.get("https://dwh.lequipe.fr/api/v9/efr/news/" + id)

        r.raise_for_status()
        return r.json()


if __name__ == "__main__":
    article = EquipeArticle.get_from_url(
        "https://www.lequipe.fr/Football/Article/-il-montre-que-tout-le-monde-peut-reussir-dans-le-nord-de-marseille-la-castellane-est-fiere-de-zinedine-zidane-le-nouveau-selectionneur-des-bleus/1707695"
    )

    print(article)

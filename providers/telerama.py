from datetime import datetime
import base64
import re
from html import escape
from urllib.parse import unquote, urljoin

from http_client import http
from bs4 import BeautifulSoup

from .common import Article, decode_id, fix_links
from metrics import upstream_request_timer

_URL_ID_PATTERN = re.compile(
    r"https:\/\/www\.telerama\.fr(.+)"
)

_URI_ID_PATTERN = re.compile(
    r"tlrm:\/\/element\?id=(.+).*"
)

_PUBLICATION_DATE_PATTERN = re.compile(
    r"publishedAt: \"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+\d{2}:\d{2})\""
)


def _build_notation(label: str, image: str) -> str:
    if not label and not image:
        return ""

    stars = (
        f'<img class="notation-stars" src="{escape(image, quote=True)}" alt="">'
        if image
        else ""
    )

    return (
        '<div class="notation">'
        f"{stars}"
        f'<span class="notation-label">{escape(label)}</span>'
        "</div>"
    )


class TeleramaArticle(Article):
    SLUG = "tr"
    PROVIDER = "Telerama"
    FAVICON = "https://www.telerama.fr/dist/assets/img/logos/pwa-180.png"
    
    def __init__(self, article_id: str):
        data = TeleramaArticle.get_data(article_id)

        soup = BeautifulSoup(data["templates"]["raw_content"]["content"], features="html.parser")
        subheadline = soup.select_one("p.article__chapeau")
        if subheadline:
            subheadline = subheadline.decode_contents()
        else:
            subheadline = ""

        notation_container = soup.select_one("ul.sheet__notation-container")
        if notation_container is not None:
            notation_label = notation_container.select_one(".sheet__notation-label")
            notation_image = notation_container.select_one(".sheet__notation img")
            notation_label = notation_label.get_text(strip=True) if notation_label else ""
            notation_image = (
                urljoin("https://www.telerama.fr", notation_image["src"])
                if notation_image and notation_image.get("src")
                else ""
            )
        else:
            notation_label = ""
            notation_image = ""

        if soup.find_all("article", attrs={"class": "article__page-content"}):
            soup = soup.find("article", attrs={"class": "article__page-content"})

        illustration = soup.select_one("header.article-header figure img")
        image = illustration.get("src") if illustration else None

        for container in soup.select("noscript, style, script, link, section.article__page-header, p.article__chapeau, ul.sheet__notation-container, section.article__details, section.hide, section.video, section.edito"):
            container.decompose()
            
        for link in soup.select("section.media__lighbox a"):
            link.unwrap()

        for tag in soup.find_all():
            # Keep only allowed attributes
            tag.attrs = {
                key: value
                for key, value in tag.attrs.items()
                if key in ("href", "src", "srcset", "fetchpriority", "alt", "aria-label",)
            }
            
            if (
                not tag.get_text(strip=True)
                and not tag.find()
                and tag.name not in ["img", "br", "hr", "input"]
            ):
                tag.decompose()
        
        fix_links(soup)

        figure = soup.find("figure")
        if figure:
            img = figure.find("img")
            if img and image is None:
                image = img.get("src")

        notation = _build_notation(notation_label, notation_image)
        if notation:
            notation = BeautifulSoup(notation, features="html.parser")
            if figure:
                figure.insert_after(notation)
            else:
                soup.insert(0, notation)

        content = soup.decode_contents()
        content = content.replace("{{{ scripts_bottom }}}", "")

        timestamp = _PUBLICATION_DATE_PATTERN.search(data["templates"]["raw_content"]["content"])
        if timestamp:
            timestamp = timestamp.group(1)
        else:
            timestamp = None

        super().__init__(
            id=article_id,
            headline=data["template_vars"]["share_title"],
            subheadline=subheadline,
            content=content,
            url=data["template_vars"]["share_link"],
            image=image,
            publication_date=datetime.fromisoformat(timestamp) if timestamp else None
        )
    
    def get_id_from_url(url: str):
        match = _URL_ID_PATTERN.search(url)
        if match is not None:
            return base64.b64encode(match.group(1).encode()).decode("ascii")
        
        match = _URI_ID_PATTERN.search(url)
        if match is not None:
            return base64.b64encode(unquote(match.group(1)).encode()).decode("ascii")
        
        return None
    
    @classmethod
    @upstream_request_timer
    def get_data(cls, id):
        article_path = decode_id(id)
        r = http.get(
            "https://apps.telerama.fr/tlr/v1/premium-android-phone/element",
            params={"id": article_path}
        )
        r.raise_for_status()
        return r.json()
    
    def get_readable_data(id):
        data = TeleramaArticle.get_data(id)
        return data["templates"]["raw_content"]["content"]


if __name__ == "__main__":
    article = TeleramaArticle.get_from_url("https://www.telerama.fr/series-tv/alley-cats-sur-netflix-ricky-gervais-aux-manettes-d-une-serie-animee-feline-et-chat-nous-plait-bien_cri-7045364.php")

    print(article)

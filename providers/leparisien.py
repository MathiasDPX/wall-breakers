import re
from datetime import datetime

from http_client import http
from bs4 import BeautifulSoup

from .exceptions import ArticleNotFoundError, UpstreamResponseError
from .common import Article, add_figure, fix_links
from metrics import upstream_request_timer

_URL_ID_PATTERN = re.compile(
    r".+leparisien\.fr\/.+-\d{2}-\d{2}-\d{4}-([A-Z0-9]{26})\.php"
)

_DAILYMOTION_ID_PATTERN = re.compile(
    r"dailymotion-embed-player[\s\S]*?video:\s*[\"']([^\"']+)[\"']"
)

class LeParisienArticle(Article):
    SLUG = "lp"
    PROVIDER = "Le Parisien"
    FAVICON = "https://play-lh.googleusercontent.com/wPtP28sF4PWzfC1_AbxNuykHRK179Z_ow05tGcJxJqyUWhVreosptmK9oxVGWF1lbIHmVAO0Cnhq3Y8Uuurlug=w240-h480-rw"

    def __init__(self, article_id: str):
        data = LeParisienArticle.get_data(article_id)
        
        content = data["bodyContent"]
        
        soup = BeautifulSoup(content, features="html.parser")
        
        # Remove See Also
        for container in soup.select("div.article-read-also_container"):
            container.decompose()
            
        for video in soup.select("div.oembed-video_dm"):
            dm_id_match = _DAILYMOTION_ID_PATTERN.search(video.decode_contents())
            if dm_id_match is None:
                continue
            dm_id = dm_id_match.group(1)
            
            video.replace_with(BeautifulSoup(f'<div class="video-wrapper"><iframe allowfullscreen frameborder="0" width="100%" src="//www.dailymotion.com/embed/video/{dm_id}"></iframe></div>', features="html.parser"))
        
        for tag in soup.find_all():
            # Obliterate unwanted tags
            if tag.name in ("script", "style", "link"):
                tag.decompose()
                continue
            
            # Keep only allowed tags
            if tag.name not in ("figure", "figcaption", "p", "em", "a", "img", "h1", "h2", "h3", "h4", "h5", "h6", "b", "ul", "li", "iframe"):
                tag.unwrap()
                continue
            
            if tag.name == "iframe":
                continue
            
            # Keep only allowed attributes
            tag.attrs = {
                key: value
                for key, value in tag.attrs.items()
                if key in ("href", "src", "srcset", "fetchpriority", "alt", "aria-label",)
            }
            
        fix_links(soup)
            
        content = soup.decode_contents()

        # Add image, the promo item isn't always a resolved image (can be an
        # unresolved reference without a url, e.g. for video-led articles) and
        # promo_items is an empty list when there's none
        promo_items = data.get("promo_items") or {}
        promo_image = promo_items.get("basic") or {}
        image = promo_image.get("url")

        if image:
            content = add_figure(image, promo_image.get("caption")) + content
        else:
            image = "static/images/thumbnail.jpg"

        created_date = data.get("created_date")

        super().__init__(
            id=data["_id"],
            headline=data["headlines"]["basic"],
            subheadline=data["subheadlines"]["basic"],
            content=content,
            url="https://www.leparisien.fr"+data["canonical_url"],
            image=image,
            publication_date=datetime.fromisoformat(created_date) if created_date else None
        )
    
    def get_id_from_url(url: str):
        match = _URL_ID_PATTERN.search(url)
        if match is None:
            return None
        
        return match.group(1)
        
    @classmethod
    @upstream_request_timer
    def get_data(cls, id):
        r = http.get(
            f"https://gateway-api.leparisien.fr/v1/contents/articles/{id}",
            timeout=30
        )
        r.raise_for_status()

        body = r.json()
        if not isinstance(body, dict) or "story" not in body:
            raise UpstreamResponseError(f"Le Parisien returned no story for `{id}`")

        # Unknown articles come with an empty story
        if not body["story"]:
            raise ArticleNotFoundError(f"Le Parisien has no article for `{id}`")

        return body["story"]


if __name__ == "__main__":
    article = LeParisienArticle.get_from_url(
        "https://www.leparisien.fr/sports/football/coupe-du-monde/france-angleterre-la-composition-probable-des-bleus-avec-zaire-emery-cherki-olise-et-mbappe-18-07-2026-ZMLNSNIHBVGEPALOLJ3KGMBQAI.php"
    )

    print(article)

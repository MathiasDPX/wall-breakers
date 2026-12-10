import re

from datetime import datetime
from http_client import http
from bs4 import BeautifulSoup

from .common import Article, add_figure, fix_links, make_figcaption
from metrics import upstream_request_timer

_URL_ID_PATTERN = re.compile(
    r".+lesechos.fr\/.+-(\d+)"
)


class LesEchosArticle(Article):
    SLUG = "le"
    PROVIDER = "Les Echos"
    FAVICON = "https://play-lh.googleusercontent.com/JprLe9HZQzrOEqTZ7-x8nWQone0MRVEIc-ilvB4v106usxh4LODZhav8UtyM2IZbHz2xzX7ypBAs3vDv-lu4=w240-h480-rw"
    
    def __init__(self, article_id: str):
        data = LesEchosArticle.get_data(article_id)

        # Dossiers come without a description
        soup = BeautifulSoup(data.get("description") or "", features="html.parser")

        # Remove See Also
        for container in soup.select("div.encadre-lire-aussi"):
            container.decompose()
        
        fix_links(soup)

        content = soup.decode_contents()

        picture = data.get("image")
        if picture:
            image = f"https://media.lesechos.com/api/v1/images/view/{picture['id']}/976x549-webp/{picture['filename']}"
            content = add_figure(image, make_figcaption(picture['caption'], picture['credits'])) + content
        else:
            image = "static/images/thumbnail.jpg"

        date = data.get("publicationDate")

        super().__init__(
            id=article_id,
            headline=data["title"],
            subheadline=data["lead"],
            content=content,
            url="https://www.lesechos.fr"+data["path"],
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
        r = http.get(
            f"https://api.lesechos.fr/api/v2/posts/{id}",
            headers={
                "Host": "api.lesechos.fr",
                "User-Agent": "Mozilla/5.0 (Linux; Android 14; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Mobile Safari/537.36"
            }
        )
        r.raise_for_status()
        return r.json()


if __name__ == "__main__":
    article = LesEchosArticle.get_from_url("https://www.lesechos.fr/monde/etats-unis/lespagne-gagne-la-coupe-du-monde-de-foot-et-la-fifa-empoche-un-pactole-2243070")

    print(article)

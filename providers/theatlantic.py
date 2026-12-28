import re

from datetime import datetime

from bs4 import BeautifulSoup
from http_client import http

from .common import Article, add_figure, fix_links, make_figcaption
from .exceptions import UpstreamResponseError, sentry_block_error
from metrics import upstream_request_timer

_URL_ID_PATTERN = re.compile(
    r"https:\/\/www\.theatlantic\.com\/.+\/\d{4}\/\d{2}\/.+\/(\d+)"
)

_IMAGE_BLOCKS = (
    "ArticleInlineImage",
    "ArticleWellInlineImage",
    "ArticleOverflowInlineImage",
    "ArticleFullBleedInlineImage",
)

_SKIPPED_BLOCKS = (
    "ArticleAdPlaceholder",
    "ArticleContentSection",
    "ArticleRelatedContentModule",
    "ArticleBasicPinnedMedia",
    "ArticleAnchoredPinnedMedia",
    "ArticleWellImageGroup",
    "ArticleOverflowImageGroup",
    "ArticleFullBleedImageGroup",
    "ArticleInlineReviews",
    "ArticleInlineTrivia",
    "ArticleRelatedContentLink"
)

_ALLOWED_TAGS = ("blockquote", "div", "h2", "h3", "h4", "ol", "ul", "p", "table")


def _sanitize_html(html):
    soup = BeautifulSoup(html or "", features="html.parser")

    fix_links(soup)

    for tag in soup.find_all():
        tag.attrs = {
            key: value
            for key, value in tag.attrs.items()
            if key in ("href", "src", "srcset", "alt", "target")
        }

    return soup.decode_contents()


def _build_image(block):
    url = block.get("url")
    if not url:
        return ""

    return add_figure(
        url,
        caption=make_figcaption(block.get("captionText"), block.get("attributionText")),
        title=block.get("altText") or "",
    )


def _build_block(block):
    typename = block.get("__typename")

    if typename == "ArticleParagraphContent":
        return f"<p>{_sanitize_html(block.get('innerHtml'))}</p>"
    elif typename == "ArticleHeading":
        level = str(block.get("headingLevel") or "2").lower().lstrip("h")
        level = level if level in ("2", "3", "4") else "2"
        return f"<h{level}>{_sanitize_html(block.get('innerHtml'))}</h{level}>"
    elif typename == "ArticlePullquote":
        return f"<blockquote>{_sanitize_html(block.get('innerHtml'))}</blockquote>"
    elif typename in _IMAGE_BLOCKS:
        return _build_image(block)
    elif typename == "ArticleInlineVideo":
        # The video file itself isn't exposed by the API, only its poster frame
        return _build_image(block.get("poster") or {})
    elif typename == "ArticleLegacyHtml":
        tag = (block.get("tagName") or "").lower()
        if tag not in _ALLOWED_TAGS:
            tag = "div"

        return f"<{tag}>{_sanitize_html(block.get('innerHtml'))}</{tag}>"
    elif typename in _SKIPPED_BLOCKS:
        return ""

    sentry_block_error(typename)

    return ""


def _get_image(data):
    audio = data.get("audio") or {}

    for image in (data.get("playerImage"), data.get("thumbnailImage"), audio.get("playerImage")):
        if image and image.get("url"):
            return image["url"]

    return "static/images/thumbnail.jpg"


class TheAtlanticArticle(Article):
    SLUG = "atl"
    PROVIDER = "The Atlantic"
    FAVICON = "https://cdn.theatlantic.com/_next/static/images/apple-touch-icon-152x152-aafde20dd981a38fcd549b29b2b3b785.png"
    
    def __init__(self, article_id: str):
        data = TheAtlanticArticle.get_data(article_id)


        content = add_figure(data["leadArt"]["image"]["url"], data["thumbnailImage"]["attributionText"])
        content += f'<audio controls src="{data["audio"]["urlAdfree"]}"></audio>'
        content += "".join(_build_block(block) for block in data.get("content") or [])

        date = data.get("datePublished")

        super().__init__(
            id=article_id,
            headline=data["title"],
            subheadline=data.get("dek") or "",
            content=content,
            url=data["url"],
            image=_get_image(data),
            publication_date=datetime.fromisoformat(date.replace("Z", "+00:00")) if date else None
        )
    
    def get_id_from_url(url: str):
        match = _URL_ID_PATTERN.search(url)
        if match is None:
            return None

        return match.group(1)
    
    @classmethod
    @upstream_request_timer
    def get_data(cls, id):
        query = 'query getArticleFull($id: ID!, $preview: String) { article(id: $id, preview: $preview) { __typename id dek title url datePublished ...AudioFields ... on PromoItem { thumbnailImage: riverImage(width: 90, height: 90, sizes: ["1x", "2x", "3x"]) { ...ImageFields } } leadArt { __typename ... on LeadArtImage { image(width: 1280, height: 853, sizes: ["1x", "2x"]) { id width height url originalUrl srcSet } } ... on LeadArtImageLarge { image(width: 1280, height: 853, sizes: ["1x", "2x"]) { id width height url originalUrl srcSet } } ... on LeadArtImageVertical { image(width: 853, height: 1280, sizes: ["1x", "2x"]) { id width height url originalUrl srcSet } } ... on Cinemagraph { id width height poster(width: 1280, height: 853) { id url originalUrl srcSet } } ... on LeadArtEmbed { embedSrc: src embedWidth: width embedHeight: height embedCaption: caption } } shareImage(width: 1280, height: 853, sizes: ["1x", "2x"]) { id width height url originalUrl srcSet } layout htmlContentSections { main hasRailAd } content { __typename ... on ArticleParagraphContent { idAttr paragraphSubtype: subtype innerHtml } ... on ArticleHeading { idAttr headingLevel: subtype innerHtml } ... on ArticlePullquote { idAttr innerHtml } ... on ArticleRelatedContentLink { idAttr index innerHtml article { id title url } } ... on ArticleInlineImage { id url width height altText captionText attributionText attributionUrl srcSet imageAlignment: alignment } ... on ArticleWellInlineImage { id url width height altText captionText srcSet } ... on ArticleOverflowInlineImage { id url width height altText captionText srcSet } ... on ArticleFullBleedInlineImage { id url width height altText captionText srcSet } ... on ArticleLegacyHtml { tagName idAttr className style innerHtml } ... on ArticleAdPlaceholder { adPlacement: subtype } ... on ArticleContentSection { sectionType: type sectionContent: content { __typename } sectionData: data { key value } } ... on ArticleInlineVideo { altText captionText attributionText width height poster(width: 640, height: 360) { id url srcSet } } ... on ArticleWellImageGroup { idAttr captionText attributionText groupAlignment: alignment images { __typename } } ... on ArticleOverflowImageGroup { idAttr captionText attributionText groupAlignment: alignment images { __typename } } ... on ArticleFullBleedImageGroup { idAttr captionText attributionText groupAlignment: alignment images { __typename } } ... on ArticleBasicPinnedMedia { idAttr pinnedAlignment: alignment contentAlignment } ... on ArticleAnchoredPinnedMedia { idAttr pinnedAlignment: alignment contentAlignment } ... on ArticleInlineReviews { reviews { __typename } } ... on ArticleInlineTrivia { questions { __typename } } } } } fragment AudioFields on Article { playerImage: shareImage(width: 405, height: 297, sizes: ["1x", "2x", "3x"]) { id url srcSet width height altText } hasAudioRights audio { podcastSeries { id displayName seasonCount } url urlAdfree title duration externalId vendor category: type } } fragment ImageFields on BasicImage { id width height url srcSet altText attributionText }'
        
        payload = {
            "query": query,
            "variables": {
                "id": str(id),
                "preview": None
            }
        }
        
        r = http.post(
            "https://graphql.theatlantic.com/",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Accept-Language": "en-US,en;q=0.9",
                "X-API-Key": "JakhyMEXwa9odtB8gBxFI63ITyKqDGkn7ciGVIJf", # their public API key
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
            },
            json=payload
        )
        r.raise_for_status()

        body = r.json()
        article = (body.get("data") or {}).get("article")
        if article is None:
            raise UpstreamResponseError(
                f"The Atlantic returned no article for id `{id}`: {body.get('errors')}"
            )

        return article


if __name__ == "__main__":
    article = TheAtlanticArticle.get_from_url("https://www.theatlantic.com/ideas/2026/12/ai-regulation-shoppers-consumer-protections/689935/")

    print(article)

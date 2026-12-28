from base64 import b64encode
import os

import pytest
from http_client import http

from providers.common import get_article_from_url
from providers.registry import *

IN_GITHUB_ACTIONS = os.getenv("GITHUB_ACTIONS") == "true"

ARTICLES = [
    (
        LeParisienArticle,
        "https://www.leparisien.fr/sports/football/coupe-du-monde/france-angleterre-la-composition-probable-des-bleus-avec-zaire-emery-cherki-olise-et-mbappe-18-07-2026-ZMLNSNIHBVGEPALOLJ3KGMBQAI.php",
        "ZMLNSNIHBVGEPALOLJ3KGMBQAI",
    ),
    (
        LeMondeArticle,
        "https://www.lemonde.fr/planete/article/2026/07/18/au-canada-les-feux-a-repetition-bouleversent-la-foret-boreale_6724998_3244.html",
        "6724998",
    ),
    (
        LeTelegrammeArticle,
        "https://www.letelegramme.fr/finistere/landerneau-29800/a-landerneau-une-journee-pour-celebrer-la-culture-bretonne-le-25-juillet-avec-fest-e-landerne-7086034.php",
        "7086034",
    ),
    (
        LesEchosArticle,
        "https://www.lesechos.fr/monde/etats-unis/lespagne-gagne-la-coupe-du-monde-de-foot-et-la-fifa-empoche-un-pactole-2243070",
        "2243070"
    ),
    (
        TheAthleticArticle,
        "https://www.nytimes.com/athletic/7444334/2026/07/16/gianni-infantino-fifa-president-future/",
        "7444334"
    ),
    (
        NYTimesArticle,
        "https://www.nytimes.com/2026/07/25/opinion/boy-scouts-girls-gender.html",
        b64encode(b"/2026/07/25/opinion/boy-scouts-girls-gender.html").decode() # The Article ID is the path after https://www.nytimes.com
    ),
    (
        WashingtonPostArticle,
        "https://www.washingtonpost.com/opinions/2026/07/26/christopher-nolan-odyssey-shows-cost-online-rage/",
        b64encode(b"https://www.washingtonpost.com/opinions/2026/07/26/christopher-nolan-odyssey-shows-cost-online-rage/").decode() # The Article ID is the whole URL due to how Rainbow API is made
    ),
    (
        JDDArticle,
        "https://www.lejdd.fr/culture/expositions-la-france-au-fil-de-lart-179928",
        "179928"
    ),
    (
        FigaroArticle,
        "https://sante.lefigaro.fr/psychologie/complice-d-un-systeme-monstrueux-hans-asperger-le-psychiatre-qui-triait-les-enfants-pour-le-reich-20260728",
        b64encode(b"https://sante.lefigaro.fr/psychologie/complice-d-un-systeme-monstrueux-hans-asperger-le-psychiatre-qui-triait-les-enfants-pour-le-reich-20260728").decode() # The Article ID is the whole URL due to how Figaro's GraphQL is made
    ),
    (
        LiberationArticle,
        "https://www.liberation.fr/sports/football/zidane-nouveau-selectionneur-de-lequipe-de-france-une-oeuvre-de-patience-et-un-effet-retard-20260728_XJNJUDMOGNHT3MBMVYYJU374XE/",
        "XJNJUDMOGNHT3MBMVYYJU374XE"
    ),
    (
        EquipeArticle,
        "https://www.lequipe.fr/Football/Article/-il-montre-que-tout-le-monde-peut-reussir-dans-le-nord-de-marseille-la-castellane-est-fiere-de-zinedine-zidane-le-nouveau-selectionneur-des-bleus/1707695",
        "1707695"
    ),
    (
        OuestFranceArticle,
        "https://www.ouest-france.fr/societe/ruralites/tu-es-un-peu-le-maire-sans-lecharpe-les-secretaires-de-mairie-espece-en-voie-de-disparition-1b28e6b2-66d4-11f0-bb8e-c5b2af864a8a",
        "1b28e6b2-66d4-11f0-bb8e-c5b2af864a8a"
    ),
    (
        CourrierInternationalArticle,
        "https://www.courrierinternational.com/article/sciences-les-animaux-revent-ils-aussi_198382_1",
        "198382"
    ),
    (
        MediapartArticle,
        "https://www.mediapart.fr/journal/international/020826/les-jours-comptes-de-gianni-infantino-la-tete-du-football-mondial",
        b64encode(b"https://www.mediapart.fr/journal/international/020826/les-jours-comptes-de-gianni-infantino-la-tete-du-football-mondial").decode()
    ),
    (
        ActuArticle,
        "https://actu.fr/monde/deux-morts-et-18-000-cas-ce-que-l-on-sait-de-cette-epidemie-de-diarrhees-explosives-qui-sevit-aux-etats-unis_64626347.html",
        "64626347"
    ),
    (
        CharenteLibreArticle,
        "https://www.charentelibre.fr/charente/champagne-mouton/cette-annee-on-va-s-interesser-au-theme-du-jardin-le-7e-festival-du-film-franco-britannique-de-champagne-mouton-cultive-son-originalite-30126109.php",
        "30126109"
    ),
    (
        ExpressArticle,
        "https://www.lexpress.fr/monde/proche-moyen-orient/leurope-a-besoin-du-maroc-pour-controler-sa-frontiere-sud-lanalyse-de-nando-sigona-ZR2OSRZ5Q5F3ZCKA6MBBI3WZOY/",
        "ZR2OSRZ5Q5F3ZCKA6MBBI3WZOY"
    ),
    (
        ParisMatchArticle,
        "https://www.parismatch.com/kylian-mbappe-dans-tourmente-footballeur-boycotte-en-chine-lache-par-plusieurs-marques-361f4jvWBAZp3DMblOb9HQ",
        "361f4jvWBAZp3DMblOb9HQ"
    ),
    (
        NouvelObsArticle,
        "https://www.nouvelobs.com/monde/20260807.OBS117259/sur-les-traces-d-ulysse-de-troie-a-djerba-nous-reprenons-la-mer-l-ame-navree.html",
        "20260807.OBS117259"
    ),
    (
        TeleramaArticle,
        "https://www.telerama.fr/series-tv/alley-cats-sur-netflix-ricky-gervais-aux-manettes-d-une-serie-animee-feline-et-chat-nous-plait-bien_cri-7045364.php",
        b64encode(b"/series-tv/alley-cats-sur-netflix-ricky-gervais-aux-manettes-d-une-serie-animee-feline-et-chat-nous-plait-bien_cri-7045364.php").decode()
    ),
    (
        JDCArticle,
        "https://www.lejdc.fr/nevers-58000/sports/triathlon-de-nevers-vingtieme-de-la-course-alice-chevasson-finit-premiere-feminine-du-duathlon-m_15030796/",
        "5030796"
    ),
    (
        FinancialTimesArticle,
        "https://www.ft.com/content/63a28eea-9d73-487b-bb46-34530e215fce?syn-25a6b1a6=1",
        "63a28eea-9d73-487b-bb46-34530e215fce"
    ),
    (
        NikkeiAsiaArticle,
        "https://asia.nikkei.com/spotlight/policy-asia/can-takaichi-s-2.3tn-bet-on-industrial-policy-revive-growth-in-japan",
        b64encode(b"/spotlight/policy-asia/can-takaichi-s-2.3tn-bet-on-industrial-policy-revive-growth-in-japan").decode()
    ),
    (
        SCMPArticle,
        "https://www.scmp.com/news/china/military/article/3365081/mainland-chinas-ship-activity-near-taiwan-hits-record-third-month-row?module=top_story&pgtype=homepage",
        "46e392c0-adbb-445c-afc6-0ee9645d70cc" # entityUuid returned by the search API for the article id
    ),
    (
        CanardEnchaineArticle,
        "https://www.lecanardenchaine.fr/environnement/54711-mais-qui-donc-aurait-pu-predire-toutes-ces-catastrophes",
        b64encode(b"/environnement/54711-mais-qui-donc-aurait-pu-predire-toutes-ces-catastrophes").decode()
    ),
    (
        CharlieHebdoArticle,
        "https://charliehebdo.fr/2026/08/societe/faire-le-mont-blanc-pour-exister-comment-les-nouveaux-alpinistes-ruinent-la-montagne/",
        "300558"
    ),
    (
        ScienceEtVieArticle,
        "https://www.science-et-vie.com/corps-et-sante/cancer/une-seule-boisson-sucree-par-jour-pourrait-augmenter-de-145-le-risque-de-cancer-de-lestomac-257643.html",
        "257643"
    ),
    (
        SudOuestArticle,
        "https://www.sudouest.fr/gironde/bordeaux/info-sud-ouest-romain-dupuy-de-retour-a-cadillac-dans-une-unite-fermee-apres-trois-ans-a-l-hopital-psychiatrique-de-bordeaux-30653312.php",
        "30653312"
    ),
    (
        RepubliquePyreneesArticle,
        "https://www.larepubliquedespyrenees.fr/economie/transports/train/pyrenees-atlantiques-panne-d-electricite-geante-a-la-sncf-la-galere-des-usagers-video-30653617.php",
        "30653617"
    ),
    (
        SocialterArticle,
        "https://www.socialter.fr/article/christophe-cassou-pourquoi-il-faut-politiser-les-canicules-climat-ete-rassurisme-adaptation",
        b64encode(b"christophe-cassou-pourquoi-il-faut-politiser-les-canicules-climat-ete-rassurisme-adaptation").decode()
    ),
    (
        VDNArticle,
        "https://www.lavoixdunord.fr/1743127/article/2026-10-04/il-faut-compter-deux-heures-pour-faire-nos-courses-mais-au-moins-fait-des",
        "1743127"
    ),
    (
        LeMessagerArticle,
        "https://www.lemessager.fr/649358523/article/2026-10-04/secheresse-un-terrain-de-foot-impraticable-met-en-difficulte-ce-club-de-haute",
        "649358523"
    ),
    (
        LeSoirArticle,
        "https://www.lesoir.be/774467/article/2026-10-02/gisele-pelicot-lart-de-se-reconstruire-sur-un-champ-de-ruines",
        "774467"
    ),
    (
        NordLittArticle,
        "https://www.nordlittoral.fr/299972/article/2026-10-03/basketball-n2-le-cauchemar-du-calais-basket-continue",
        "299972"
    ),
    (
        ParisNormandieArticle,
        "https://www.paris-normandie.fr/id749777/article/2026-10-04/cout-des-carburants-infirmiere-agriculteur-plombier-transporteur-taxi-ces",
        "749777"
    ),
    (
        SudInfoArticle,
        "https://www.sudinfo.be/id1203718/article/2026-10-04/incendie-rue-des-houilleurs-la-louviere-les-pompiers-rappeles-deux-fois-le-feu",
        "1203718"
    ),
    (
        CourrierPicardArticle,
        "https://www.courrier-picard.fr/id749515/article/2026-10-02/amiens-la-grande-rederie-de-ce-dimanche-affiche-complet",
        "749515"
    ),
    (
        AisneNouvelleArticle,
        "https://www.aisnenouvelle.fr/id749783/article/2026-10-04/tergnier-la-ferme-pedagogique-ouvre-et-recoit-un-premier-bel-accueil-des",
        "749783"
    ),
    (
        ArdennaisArticle,
        "https://www.lardennais.fr/id831742/article/2026-10-04/video-photos-octobre-rose-le-defile-du-baraboobs-lapotheose-dune-journee-forte",
        "831742"
    ),
    (
        EstEclairArticle,
        "https://www.lest-eclair.fr/id831579/article/2026-10-03/huguier-freres-un-magasin-pilote-pour-le-boucher-charcutier-traiteur-aux",
        "831579"
    ),
    (
        LibChampagneArticle,
        "https://www.liberation-champagne.fr/id831634/article/2026-10-03/une-defense-de-gamins-qui-ne-sont-meme-pas-leur-poste-quand-les-minots-de-lestac",
        "831634"
    ),
    (
        UnionArticle,
        "https://www.lunion.fr/id831720/article/2026-10-04/curieux-de-voir-comment-ca-va-se-passer-ils-sont-prets-pour-le-premier",
        "831720"
    ),
    (
        CapitalArticle,
        "https://www.capital.bg/politika_i_ikonomika/bulgaria/2026/11/24/4983801_koaliciiata_zad_prevrata_sreshtu_blagomir_kocev/",
        "4983801"
    ),
    (
        TheAtlanticArticle,
        "https://www.theatlantic.com/ideas/2026/12/ai-regulation-shoppers-consumer-protections/689935/",
        "689935"
    )
]

if not IN_GITHUB_ACTIONS:
    ARTICLES.extend([
        (
            JSLArticle,
            "https://www.lejsl.com/economie/2026/08/24/un-duo-mere-fille-ouvre-une-boutique-de-seconde-main-pour-enfants",
            "0a3fae4b-f4f0-48d7-bb26-779ce2b93f21"
        ),
        (
            DNAArticle,
            "https://www.dna.fr/faits-divers-justice/2022/12/16/la-charte-des-dna",
            "c549facd-967f-4030-b24b-c8e19847010e"
        ),
        (
            DaupineArticle,
            "https://www.ledauphine.com/societe/2023/03/27/la-charte-editoriale-des-faits-divers-justice",
            "b8597164-5077-43c5-bff0-6bedbd547c27"
        ),
        (
            EstRepuArticle,
            "https://www.estrepublicain.fr/societe/2021/01/31/les-grandes-histoires-de-l-est-le-podcast-des-grands-evenements-historiques-de-lorraine-et-de-franche-comte",
            "ab72fda6-c75c-49af-b7ce-35e3d08c06f3"
        ),
        (
            RepuLorrainArticle,
            "https://www.republicain-lorrain.fr/sport/2026/08/26/je-donne-le-biberon-en-rentrant-la-preparation-pas-comme-les-autres-de-quentin-fillon-maillet",
            "93e86080-f0f9-4690-8cf9-a741f7ec96f0"
        ),
        (
            BienPublicArticle,
            "https://www.bienpublic.com/sport/2026/08/26/claire-tomaselli-dijon-a-un-savoir-faire",
            "88c2d900-d1d8-470e-a287-8b0953b382f6"
        ),
        (
            AlsaceArticle,
            "https://www.lalsace.fr/economie/2026/08/26/le-kougelhopf-d-or-pour-francis-jamm-decroche-lors-de-la-foire-aux-vins",
            "f7f4c8c2-c725-443e-9a6e-a4bdc7b6325d"
        ),
        (
            VosgesMatinArticle,
            "https://www.vosgesmatin.fr/economie/2026/08/26/gerardmer-face-a-l-afflux-de-touristes-les-agents-des-dechets-redoublent-d-efforts-tout-l-ete",
            "f99fc7b9-a501-459f-ada5-c3bef56dbed8"
        ),
        (
            ProgresArticle,
            "https://www.leprogres.fr/economie/2026/08/26/agriculture-et-secheresse-la-pire-annee-depuis-quarante-ans",
            "ccef0b3e-a543-4eaa-a468-03462999800c"
        )
    ])


@pytest.mark.parametrize("cls,url,expected_id", ARTICLES)
def test_article_regex(cls, url, expected_id):
    assert cls.get_id_from_url(url) == expected_id

    for other in PROVIDERS:
        if other != cls:
            assert other.get_id_from_url(url) is None


@pytest.mark.parametrize("cls,url,expected_id", ARTICLES)
def test_get_article_from_url(cls, url, expected_id):
    assert get_article_from_url(url) == (cls, expected_id)

@pytest.mark.parametrize("cls", [ARTICLE[0] for ARTICLE in ARTICLES])
def test_favicon(cls):
    if getattr(cls, "FAVICON", None):
        headers = {
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:153.0) Gecko/20100101 Firefox/153.0"
        }
        r = http.get(cls.FAVICON, headers=headers, timeout=5)
        assert r.status_code == 200
        
    assert True
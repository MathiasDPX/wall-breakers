import os

import pytest
from dotenv import load_dotenv

from main import app
from providers.registry import *

load_dotenv()

IN_GITHUB_ACTIONS = os.getenv("GITHUB_ACTIONS") == "true"

OUESTFRANCE_ENABLED = os.getenv("OUESTFRANCE_REFRESH_TOKEN", None) != None
MEDIAPART_ENABLED = os.getenv("ENABLE_MP", "false").lower() == "true"
SOCIALTER_ENABLED = os.getenv("ENABLE_SA", "false").lower() == "true"

URLS = [
    "https://www.leparisien.fr/sports/football/coupe-du-monde/france-angleterre-la-composition-probable-des-bleus-avec-zaire-emery-cherki-olise-et-mbappe-18-07-2026-ZMLNSNIHBVGEPALOLJ3KGMBQAI.php",
    "https://www.lemonde.fr/planete/article/2026/07/18/au-canada-les-feux-a-repetition-bouleversent-la-foret-boreale_6724998_3244.html",
    "https://www.letelegramme.fr/finistere/landerneau-29800/a-landerneau-une-journee-pour-celebrer-la-culture-bretonne-le-25-juillet-avec-fest-e-landerne-7086034.php",
    "https://www.lesechos.fr/monde/etats-unis/lespagne-gagne-la-coupe-du-monde-de-foot-et-la-fifa-empoche-un-pactole-2243070",
    #"https://www.nytimes.com/athletic/7444334/2026/07/16/gianni-infantino-fifa-president-future/", # disabled cuz they added a captcha
    #"https://www.nytimes.com/2026/07/25/opinion/boy-scouts-girls-gender.html",
    "https://www.washingtonpost.com/opinions/2026/07/26/christopher-nolan-odyssey-shows-cost-online-rage/",
    "https://www.lejdd.fr/culture/expositions-la-france-au-fil-de-lart-179928",
    "https://sante.lefigaro.fr/psychologie/complice-d-un-systeme-monstrueux-hans-asperger-le-psychiatre-qui-triait-les-enfants-pour-le-reich-20260728",
    "https://www.liberation.fr/sports/football/zidane-nouveau-selectionneur-de-lequipe-de-france-une-oeuvre-de-patience-et-un-effet-retard-20260728_XJNJUDMOGNHT3MBMVYYJU374XE/",
    "https://www.lequipe.fr/Football/Article/-il-montre-que-tout-le-monde-peut-reussir-dans-le-nord-de-marseille-la-castellane-est-fiere-de-zinedine-zidane-le-nouveau-selectionneur-des-bleus/1707695",
    "https://www.lequipe.fr/Football/Article/Decryptage-on-a-compare-le-milieu-de-terrain-du-barca-de-pep-guardiola-a-celui-du-psg-de-luis-enrique/1598017", # has a Dailymotion video
    "https://www.ouest-france.fr/societe/ruralites/tu-es-un-peu-le-maire-sans-lecharpe-les-secretaires-de-mairie-espece-en-voie-de-disparition-1b28e6b2-66d4-11f0-bb8e-c5b2af864a8a",
    "https://www.courrierinternational.com/article/sciences-les-animaux-revent-ils-aussi_198382_1",
    "https://www.mediapart.fr/journal/international/020826/les-jours-comptes-de-gianni-infantino-la-tete-du-football-mondial",
    "https://actu.fr/monde/deux-morts-et-18-000-cas-ce-que-l-on-sait-de-cette-epidemie-de-diarrhees-explosives-qui-sevit-aux-etats-unis_64626347.html",
    "https://www.charentelibre.fr/charente/champagne-mouton/cette-annee-on-va-s-interesser-au-theme-du-jardin-le-7e-festival-du-film-franco-britannique-de-champagne-mouton-cultive-son-originalite-30126109.php",
    "https://www.lexpress.fr/monde/proche-moyen-orient/leurope-a-besoin-du-maroc-pour-controler-sa-frontiere-sud-lanalyse-de-nando-sigona-ZR2OSRZ5Q5F3ZCKA6MBBI3WZOY/",
    "https://www.parismatch.com/kylian-mbappe-dans-tourmente-footballeur-boycotte-en-chine-lache-par-plusieurs-marques-361f4jvWBAZp3DMblOb9HQ",
    "https://www.nouvelobs.com/monde/20260807.OBS117259/sur-les-traces-d-ulysse-de-troie-a-djerba-nous-reprenons-la-mer-l-ame-navree.html",
    "https://www.telerama.fr/series-tv/alley-cats-sur-netflix-ricky-gervais-aux-manettes-d-une-serie-animee-feline-et-chat-nous-plait-bien_cri-7045364.php",
    "https://www.lejdc.fr/nevers-58000/sports/triathlon-de-nevers-vingtieme-de-la-course-alice-chevasson-finit-premiere-feminine-du-duathlon-m_15030796/",
    "https://www.ft.com/content/63a28eea-9d73-487b-bb46-34530e215fce",
    "https://asia.nikkei.com/spotlight/policy-asia/can-takaichi-s-2.3tn-bet-on-industrial-policy-revive-growth-in-japan",
    "https://www.scmp.com/news/china/military/article/3365081/mainland-chinas-ship-activity-near-taiwan-hits-record-third-month-row?module=top_story&pgtype=homepage",
    "https://www.lecanardenchaine.fr/environnement/54711-mais-qui-donc-aurait-pu-predire-toutes-ces-catastrophes",
    "https://charliehebdo.fr/2026/08/societe/faire-le-mont-blanc-pour-exister-comment-les-nouveaux-alpinistes-ruinent-la-montagne/",
    "https://www.science-et-vie.com/corps-et-sante/cancer/une-seule-boisson-sucree-par-jour-pourrait-augmenter-de-145-le-risque-de-cancer-de-lestomac-257643.html",
    "https://www.sudouest.fr/gironde/bordeaux/info-sud-ouest-romain-dupuy-de-retour-a-cadillac-dans-une-unite-fermee-apres-trois-ans-a-l-hopital-psychiatrique-de-bordeaux-30653312.php",
    "https://www.larepubliquedespyrenees.fr/economie/transports/train/pyrenees-atlantiques-panne-d-electricite-geante-a-la-sncf-la-galere-des-usagers-video-30653617.php",
    "https://www.lemonde.fr/en/france/article/2026/10/02/high-school-student-protests-spread-across-france-as-tensions-escalate_6758168_7.html",
    "https://www.socialter.fr/article/christophe-cassou-pourquoi-il-faut-politiser-les-canicules-climat-ete-rassurisme-adaptation",
    "https://www.capital.bg/politika_i_ikonomika/bulgaria/2026/11/24/4983801_koaliciiata_zad_prevrata_sreshtu_blagomir_kocev/",
    "https://www.theatlantic.com/ideas/2026/12/ai-regulation-shoppers-consumer-protections/689935/",
    
    # Groupe Rossel
    "https://www.lavoixdunord.fr/1743127/article/2026-10-04/il-faut-compter-deux-heures-pour-faire-nos-courses-mais-au-moins-fait-des",
    "https://www.lemessager.fr/649358523/article/2026-10-04/secheresse-un-terrain-de-foot-impraticable-met-en-difficulte-ce-club-de-haute",
    "https://www.lesoir.be/774467/article/2026-10-02/gisele-pelicot-lart-de-se-reconstruire-sur-un-champ-de-ruines",
    "https://www.nordlittoral.fr/299972/article/2026-10-03/basketball-n2-le-cauchemar-du-calais-basket-continue",
    "https://www.paris-normandie.fr/id749777/article/2026-10-04/cout-des-carburants-infirmiere-agriculteur-plombier-transporteur-taxi-ces",
    "https://www.sudinfo.be/id1203718/article/2026-10-04/incendie-rue-des-houilleurs-la-louviere-les-pompiers-rappeles-deux-fois-le-feu",
    "https://www.lunion.fr/id831720/article/2026-10-04/curieux-de-voir-comment-ca-va-se-passer-ils-sont-prets-pour-le-premier",
    "https://www.liberation-champagne.fr/id831634/article/2026-10-03/une-defense-de-gamins-qui-ne-sont-meme-pas-leur-poste-quand-les-minots-de-lestac",
    "https://www.lest-eclair.fr/id831579/article/2026-10-03/huguier-freres-un-magasin-pilote-pour-le-boucher-charcutier-traiteur-aux",
    "https://www.lardennais.fr/id831742/article/2026-10-04/video-photos-octobre-rose-le-defile-du-baraboobs-lapotheose-dune-journee-forte",
    "https://www.aisnenouvelle.fr/id749783/article/2026-10-04/tergnier-la-ferme-pedagogique-ouvre-et-recoit-un-premier-bel-accueil-des",
    "https://www.courrier-picard.fr/id749515/article/2026-10-02/amiens-la-grande-rederie-de-ce-dimanche-affiche-complet"
]

if not IN_GITHUB_ACTIONS:
    URLS.extend([
        "https://www.lejsl.com/economie/2026/08/24/un-duo-mere-fille-ouvre-une-boutique-de-seconde-main-pour-enfants",
        "https://www.dna.fr/faits-divers-justice/2022/12/16/la-charte-des-dna",
        "https://www.estrepublicain.fr/societe/2021/01/31/les-grandes-histoires-de-l-est-le-podcast-des-grands-evenements-historiques-de-lorraine-et-de-franche-comte",
        "https://www.republicain-lorrain.fr/sport/2026/08/26/je-donne-le-biberon-en-rentrant-la-preparation-pas-comme-les-autres-de-quentin-fillon-maillet",
        "https://www.bienpublic.com/sport/2026/08/26/claire-tomaselli-dijon-a-un-savoir-faire",
        "https://www.vosgesmatin.fr/economie/2026/08/26/gerardmer-face-a-l-afflux-de-touristes-les-agents-des-dechets-redoublent-d-efforts-tout-l-ete",
        "https://www.leprogres.fr/economie/2026/08/26/agriculture-et-secheresse-la-pire-annee-depuis-quarante-ans",
        "https://www.lalsace.fr/economie/2026/08/26/le-kougelhopf-d-or-pour-francis-jamm-decroche-lors-de-la-foire-aux-vins",    
    ])


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client

@pytest.mark.parametrize("url", URLS)
def test_article_pages(client, url):
    id_response = client.get("/api/getId?url="+url)
    assert id_response.status_code == 200
    
    data = id_response.get_json()
    assert data['success'] is True

    # We doesn't care if it's the correct ID/provider as it's test by test_article_regex in test_common.py
    slug = data['data']['provider']['slug']
    provider = ARTICLES[slug]
    
    if not provider.is_enabled():
        assert True
        return

    page_response = client.get(data['data']['page_url'])

    api_response = client.get(data['data']['api_url'])
    assert api_response.status_code in (200, 402, 429, 500, 501, 502, 503)

    if slug == OuestFranceArticle.SLUG and not OUESTFRANCE_ENABLED:
        # If Ouest-France is disabled and the URL is Ouest-France, expect a 501 Not Implemented
        assert page_response.status_code == 501
    elif slug == MediapartArticle.SLUG and not MEDIAPART_ENABLED:
        # If Mediapart is disabled and the URL is Mediapart, expect a 501 Not Imtplemented
        assert page_response.status_code == 501
    elif slug == SocialterArticle.SLUG and not SOCIALTER_ENABLED:
        # If Socialter is disabled and the URL is Socialter, expect a 501 Not Implemented
        assert page_response.status_code == 501
    else:
        print(slug, OUESTFRANCE_ENABLED)
        assert page_response.status_code == 200
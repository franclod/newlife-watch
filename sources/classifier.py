"""Geographic zone and technical domain classification for job offers."""

from __future__ import annotations

import re

from .models import JobOffer, strip_accents

DEFAULT_ZONE_ORDER = [
    "🇫🇷 France (Métropole)",
    "🏝️ Îles françaises & ZNI",
    "🇪🇺 Europe & Institutions",
    "🌏 Asie & Océanie",
    "🌎 Amérique du Nord",
    "🌍 Afrique, Moyen-Orient & Autres",
    "🌐 Remote / International",
]

DEFAULT_DOMAIN_ORDER = [
    "🎛️ Automatique / Commande Moteur / Simulink",
    "⚡ Électronique de Puissance & Convertisseurs",
    "💻 Systèmes Embarqués, Firmware & FPGA",
    "📐 Modélisation & R&D Physique",
    "🤖 Robotique, Drones & Mécatronique",
    "🔋 Énergie, BESS, Hydrogène & E-Mobilité",
    "🔌 Automatisme Industriel / Armoires (Îles & ZNI)",
]

ZONE_RULES: list[tuple[str, tuple[str, ...]]] = [
    (
        "🏝️ Îles françaises & ZNI",
        (
            "reunion", "guadeloupe", "martinique", "corse", "ajaccio", "bastia",
            "polynesie", "nouvelle-caledonie", "mayotte", "guyane", "matoury",
            "cayenne", "fort-de-france", "baie-mahault", "pointe-a-pitre",
            "saint-denis", "noumea", "papeete", "antilles", "outre-mer",
            "maurice", "mauritius", "malte", "malta", "chypre", "cyprus",
        ),
    ),
    (
        "🇫🇷 France (Métropole)",
        (
            "france", "fr", "ile-de-france", "auvergne-rhone-alpes", "auvergne",
            "rhone-alpes", "occitanie", "nouvelle-aquitaine", "hauts-de-france",
            "provence-alpes", "bretagne", "pays de la loire", "grand est", "normandie",
            "paris", "toulouse", "grenoble", "lyon", "bordeaux", "nantes", "lille",
            "croix", "marseille", "aix-en-provence", "sophia antipolis", "nice",
            "rennes", "strasbourg", "montpellier", "massy", "saclay", "palaiseau",
            "velizy", "dunkerque", "bourbourg", "aubervilliers", "merignac",
            "blagnac", "labege", "clermont-ferrand", "nancy", "metz", "rouen",
            "caen", "brest", "tours", "orleans", "dijon", "besancon", "annecy",
            "toulon", "pau", "boulogne-billancourt", "issy-les-moulineaux",
            "courbevoie", "nanterre", "clichy", "saint-ouen", "meudon", "elancourt",
            "guyancourt", "les ulis", "versailles", "amiens", "reims", "angers",
        ),
    ),
    (
        "🌎 Amérique du Nord",
        (
            "etats-unis", "united states", "usa", "(us)", ", us",
            "canada", "montreal", "toronto", "vancouver", "quebec",
            "california", "los angeles", "el segundo", "san francisco",
            "seattle", "new york", "boston", "texas", "austin", "florida",
            "sarasota", "atlanta", "chicago", "denver", "arizona", "nevada",
            "north carolina", "michigan", "newark", "palo alto", "sunnyvale",
            "south san francisco", "redwood", "sparks", "corvallis", "portland",
            "cambridge, ma", "washington, dc", "dallas", "miami",
        ),
    ),
    (
        "🌏 Asie & Océanie",
        (
            "singapour", "singapore", "japon", "japan", "tokyo", "coree",
            "korea", "suwon", "seoul", "australie", "australia", "sydney",
            "melbourne", "brisbane", "nouvelle-zelande", "new zealand",
            "auckland", "taiwan", "inde", "india", "chine", "china",
            "malaisie", "malaysia", "vietnam", "thailande", "indonesie",
            "philippines", "hong kong", "asia", "asie",
        ),
    ),
    (
        "🇪🇺 Europe & Institutions",
        (
            "suisse", "switzerland", "geneva", "geneve", "zurich", "lausanne", "basel", "bern", "ch",
            "allemagne", "germany", "munich", "berlin", "cologne", "frankfurt", "stuttgart", "hamburg",
            "dresden", "augsburg", "karlsruhe", "aachen", "bavaria", "parsdorf", "de",
            "belgique", "belgium", "bruxelles", "brussels", "liege", "ottignies",
            "espagne", "spain", "barcelone", "barcelona", "madrid", "nigran", "valencia", "bilbao",
            "royaume-uni", "united kingdom", "uk", "london", "londres", "manchester", "cambridge", "oxford", "bristol",
            "pays-bas", "netherlands", "amsterdam", "noordwijk", "eindhoven", "delft", "rotterdam",
            "suede", "sweden", "stockholm", "gothenburg", "danemark", "denmark", "copenhagen",
            "norvege", "norway", "oslo", "moss", "finlande", "finland", "helsinki",
            "italie", "italy", "milan", "frascati", "ispra", "turin", "rome",
            "portugal", "porto", "lisbon", "irlande", "ireland", "dublin",
            "autriche", "austria", "vienna", "graz", "luxembourg", "pologne", "poland", "roumanie",
            "europe", "ue",
        ),
    ),
    (
        "🌍 Afrique, Moyen-Orient & Autres",
        (
            "maroc", "casablanca", "tunisie", "tunis", "senegal", "dakar",
            "afrique", "africa", "rwanda", "ghana", "kenya", "nigeria",
            "emirats", "dubai", "arabie", "saudi", "qatar", "bresil", "brazil",
            "mexique", "mexico", "chili", "colombie", "argentine",
        ),
    ),
]

ZONE_HASHTAGS = {
    "🇫🇷 France (Métropole)": "#France",
    "🏝️ Îles françaises & ZNI": "#IlesZNI",
    "🌎 Amérique du Nord": "#AmeriqueDuNord",
    "🌏 Asie & Océanie": "#AsieOceanie",
    "🇪🇺 Europe & Institutions": "#Europe",
    "🌍 Afrique, Moyen-Orient & Autres": "#AfriqueMO",
    "🌐 Remote / International": "#Remote",
}

US_STATE_RE = re.compile(
    r"(?:,\s*|-\s*)(ca|ny|tx|fl|ga|il|co|wa|ma|nv|az|or|nc|mi|nj|pa|oh|va|ut|md)(?:\b|-|$)",
    re.I,
)

# Domaines techniques. "plc_islands" = identifiant interne historique de la catégorie
# Automatisme industriel / PLC (désormais toutes zones, plus seulement les îles).
DOMAIN_RULES: list[tuple[str, str, str, tuple[str, ...]]] = [
    (
        "plc_islands",
        "🔌 Automatisme Industriel / PLC & Armoires",
        "#AutomatismePLC",
        (
            "automatisme zni", "sncc", "plc", "siemens s7", "s7-1500", "s7-1200", "tia portal", "step 7",
            "scada", "armoire electrique", "armoires electriques", "automate programmable",
            "automates programmables", "automaticien", "projet automatisme", "grafcet", "twincat",
            "rockwell", "allen-bradley", "schneider unity", "controle-commande industriel",
            "industrial control systems",
        ),
    ),
    (
        "auto_simulink",
        "🎛️ Automatique / Commande Moteur / Simulink",
        "#AutomatiqueSimulink",
        (
            "simulink", "matlab", "model-based design", "mbd", "scade",
            "commande moteur", "motor control", "mtpa", "mtpv", "flux weakening",
            "commande vectorielle", "field oriented control", "foc", "synrm", "pmsm", "bldc",
            "electric drive", "loi de commande", "lois de commande", "control law",
            "control theory", "automatic control", "pid", "mpc", "lqr", "kalman",
            "state-space", "gnc", "flight control", "vehicle dynamics", "hil",
            "hardware-in-the-loop", "hardware in the loop", "sil",
        ),
    ),
    (
        "power",
        "⚡ Électronique de Puissance & Convertisseurs",
        "#ElectroniqueDePuissance",
        (
            "power electronics", "electronique de puissance", "power converter",
            "power converters", "convertisseur de puissance", "pulsed power",
            "inverter", "onduleur", "dc/dc", "ac/dc", "powertrain", "bms", "battery management",
        ),
    ),
    (
        "embedded",
        "💻 Systèmes Embarqués & Firmware",
        "#Embarque",
        (
            "embedded", "embedded software", "logiciel embarque", "systemes embarques",
            "firmware", "rtos", "bare-metal", "fpga", "vhdl", "verilog", "dsp", "stm32", "pcb",
        ),
    ),
    (
        "modeling",
        "📐 Modélisation & R&D Physique",
        "#ModelisationRD",
        (
            "modelisation", "modeling", "modelling", "simulation engineer",
            "elements finis", "finite element",
            "cfd", "research scientist", "ingenieur de recherche", "plecs", "psim",
            "modelica", "dymola", "amesim", "signal processing", "traitement du signal",
        ),
    ),
    (
        "robotics",
        "🤖 Robotique, Drones & Mécatronique",
        "#Robotique",
        ("robotics", "robotique", "ros2", "mechatronics", "mecatronique", "actuation", "actuator"),
    ),
    (
        "energy",
        "🔋 Énergie, BESS, Hydrogène & E-Mobilité",
        "#EnergieBESS",
        (
            "bess", "energy storage", "stockage d'energie", "microgrid", "smart grid",
            "fuel cell", "pile a combustible", "pemfc", "hydrogen", "hydrogene",
            "mobilite electrique", "electric vehicle", "solaire", "photovoltaique",
        ),
    ),
]


def classify_zone(offer: JobOffer) -> str:
    """Assign a human-readable geographic zone to an offer."""
    if offer.track == "islands":
        return "🏝️ Îles françaises & ZNI"
    loc = strip_accents(offer.location)
    for zone_label, tokens in ZONE_RULES:
        for tok in tokens:
            if len(tok) <= 2:
                if f"({tok})" in loc or f", {tok}" in loc or loc.endswith(f" {tok}"):
                    return zone_label
            elif tok in loc:
                return zone_label
        if zone_label == "🌎 Amérique du Nord" and US_STATE_RE.search(loc):
            return zone_label
    if offer.track == "eu":
        return "🇪🇺 Europe & Institutions"
    if "remote" in loc or offer.remote:
        return "🌐 Remote / International"
    return "🌍 Afrique, Moyen-Orient & Autres"


def classify_domains(offer: JobOffer) -> tuple[str, list[str], set[str]]:
    """Return (primary_domain_label, tags, matched_filter_keys)."""
    haystack = strip_accents(
        " ".join([offer.title, offer.company_tag, offer.summary, " ".join(offer.matched_keywords)])
    )
    primary_label = ""
    hashtags: list[str] = []
    keys: set[str] = set()

    for key, label, tag, keywords in DOMAIN_RULES:
        hit = False
        for kw in keywords:
            if len(kw) <= 3:
                if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", haystack):
                    hit = True
                    break
            elif kw in haystack:
                hit = True
                break
        if hit:
            keys.add(key)
            if tag not in hashtags:
                hashtags.append(tag)
            if not primary_label:
                primary_label = label

    if offer.track == "eu":
        keys.add("eu")
        if "#EuropeUE" not in hashtags:
            hashtags.append("#EuropeUE")
        if not primary_label:
            primary_label = "🇪🇺 Institutions & Recherche UE"

    if not primary_label:
        primary_label = "📐 Modélisation & R&D Physique"

    track_tag = {"vie": "#VIE", "islands": "#IlesZNI", "eu": "#EuropeUE", "startups": "#France"}.get(offer.track)
    if track_tag and track_tag not in hashtags:
        hashtags.append(track_tag)
    zone_tag = ZONE_HASHTAGS.get(classify_zone(offer))
    if zone_tag and zone_tag not in hashtags:
        hashtags.append(zone_tag)
    if offer.remote and "#Teletravail" not in hashtags:
        hashtags.append("#Teletravail")

    return primary_label, hashtags, keys

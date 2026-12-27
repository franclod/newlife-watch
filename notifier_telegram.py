"""Telegram Bot API notifier with geographic & domain sorting + clickable hashtags."""

from __future__ import annotations

import html
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections import defaultdict

from sources.models import JobOffer, strip_accents

TELEGRAM_MAX_LEN = 3900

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
    """Return (primary_domain_label, clickable_hashtags, matched_filter_keys)."""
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


def format_offer_card(offer: JobOffer, number: int | None = None) -> str:
    """Format a single JobOffer as a clean, scannable Telegram HTML card with clickable hashtags.

    `number` (optionnel) préfixe la carte : c'est le numéro repris sur les boutons 👍 / 👎.
    """
    title = html.escape(offer.title)
    company = html.escape(offer.company)
    location = html.escape(offer.location)
    url = html.escape(offer.url, quote=True)
    _, hashtags, _ = classify_domains(offer)

    meta_parts = [f"<b>{company}</b>"]
    if offer.company_tag:
        meta_parts.append(html.escape(offer.company_tag))
    meta_line = " · ".join(meta_parts)

    details = [f"📍 {location}"]
    if offer.duration_or_contract:
        details.append(html.escape(offer.duration_or_contract))
    if offer.compensation:
        details.append(f"💶 {html.escape(offer.compensation)}")
    if offer.remote:
        details.append("🏠 Télétravail")

    lines = [
        (f"<b>{number}.</b> " if number is not None else "") + f"{offer.track_label}  <b>[Score {offer.score}]</b>",
        f'<b><a href="{url}">{title}</a></b>',
        meta_line,
        " | ".join(details),
    ]
    if offer.matched_keywords:
        kws = ", ".join(html.escape(k) for k in offer.matched_keywords[:6])
        lines.append(f"🔧 <i>{kws}</i>")
    if offer.warnings:
        warns = ", ".join(html.escape(w) for w in offer.warnings)
        lines.append(f"⚠️ <i>{warns}</i>")
    if hashtags:
        lines.append(" ".join(hashtags[:7]))

    return "\n".join(lines)


_HTML_TAG_RE = re.compile(r"<[^>]+>")


def utf16_len(text: str) -> int:
    """Count UTF-16 code units as Telegram Bot API does for message length limits."""
    return len(text.encode("utf-16-le")) // 2


def utf16_visible_len(html_text: str) -> int:
    """Count UTF-16 code units of visible text after Telegram parses HTML entities."""
    plain = html.unescape(_HTML_TAG_RE.sub("", html_text))
    return utf16_len(plain)


def build_telegram_messages(
    offers: list[JobOffer],
    header: str,
    group_by: str = "zone",
    zone_order: list[str] | None = None,
    domain_order: list[str] | None = None,
) -> list[str]:
    """Group offers by geographic zone OR technical domain and pack into Telegram chunks (UTF-16 safe)."""
    return [
        text
        for text, _ in build_telegram_messages_with_offers(
            offers, header, group_by=group_by, zone_order=zone_order, domain_order=domain_order
        )
    ]


def build_telegram_messages_with_offers(
    offers: list[JobOffer],
    header: str,
    group_by: str = "zone",
    zone_order: list[str] | None = None,
    domain_order: list[str] | None = None,
    numbered: bool = False,
) -> list[tuple[str, list[tuple[int, JobOffer]]]]:
    """Comme build_telegram_messages, mais renvoie aussi les offres (numérotées) de chaque message.

    Avec `numbered=True`, chaque carte porte un numéro (1, 2, 3…) repris sur les boutons 👍 / 👎.
    """
    if not offers:
        return []

    grouped: dict[str, list[JobOffer]] = defaultdict(list)
    if group_by == "domain":
        for offer in offers:
            dom, _, _ = classify_domains(offer)
            grouped[dom].append(offer)
        order = list(domain_order or DEFAULT_DOMAIN_ORDER)
    else:
        for offer in offers:
            grouped[classify_zone(offer)].append(offer)
        order = list(zone_order or DEFAULT_ZONE_ORDER)

    for k in grouped:
        if k not in order:
            order.append(k)

    # (texte du bloc, offre numérotée ou None pour un titre de groupe)
    blocks: list[tuple[str, tuple[int, JobOffer] | None]] = []
    counter = 0
    for group_name in order:
        group_offers = grouped.get(group_name)
        if not group_offers:
            continue
        group_offers.sort(key=lambda o: (-o.score, strip_accents(o.location)))
        blocks.append((f"━━ <b>{html.escape(group_name)} ({len(group_offers)})</b> ━━", None))
        for offer in group_offers:
            counter += 1
            num = counter if numbered else None
            blocks.append((format_offer_card(offer, number=num), (counter, offer)))

    messages: list[tuple[str, list[tuple[int, JobOffer]]]] = []
    current = header.strip() + "\n\n"
    current_offers: list[tuple[int, JobOffer]] = []
    for block, item in blocks:
        sep = "\n\n" if current and not current.endswith("\n\n") else ""
        candidate = current + sep + block
        if utf16_visible_len(candidate) > TELEGRAM_MAX_LEN:
            if current.strip():
                messages.append((current.strip(), current_offers))
            current = block
            current_offers = []
        else:
            current = candidate
        if item is not None:
            current_offers.append(item)

    if current.strip():
        messages.append((current.strip(), current_offers))
    return messages


def send_telegram_message(
    token: str,
    chat_id: str,
    text_html: str,
    timeout: int = 15,
    app_url: str | None = None,
    max_retries: int = 3,
    sleep_fn=time.sleep,
    reply_markup: dict | None = None,
) -> dict:
    """Send an HTML Telegram message with HTTP 429 retry_after handling and token redaction."""
    from sources.http_client import redact_secrets

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    body_obj: dict[str, object] = {
        "chat_id": chat_id,
        "text": text_html,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if reply_markup:
        body_obj["reply_markup"] = reply_markup
    elif app_url:
        body_obj["reply_markup"] = {
            "inline_keyboard": [[
                {
                    "text": "🌐 Ouvrir la Web App NewLife",
                    "url": app_url,
                }
            ]]
        }
    payload = json.dumps(body_obj).encode("utf-8")

    attempt = 0
    while True:
        attempt += 1
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if not data.get("ok"):
                    raise RuntimeError(f"Erreur Telegram API: {redact_secrets(str(data))}")
                return data.get("result") or {}
        except urllib.error.HTTPError as exc:
            body_txt = exc.read().decode("utf-8", errors="ignore")
            if exc.code == 429 and attempt < max_retries:
                wait_s = 2.0
                try:
                    err_json = json.loads(body_txt)
                    ra = err_json.get("parameters", {}).get("retry_after")
                    if ra is not None:
                        wait_s = float(ra) + 0.5
                except Exception:
                    pass
                sleep_fn(min(wait_s, 60.0))
                continue
            if exc.code in (500, 502, 503, 504) and attempt < max_retries:
                sleep_fn(1.5 * attempt)
                continue
            raise RuntimeError(f"Telegram HTTP {exc.code}: {redact_secrets(body_txt)}") from None
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt < max_retries:
                sleep_fn(1.5 * attempt)
                continue
            raise RuntimeError(f"Telegram network error: {redact_secrets(str(exc))}") from None


def notify_offers(
    offers: list[JobOffer],
    header: str,
    dry_run: bool = False,
    group_by: str = "zone",
    zone_order: list[str] | None = None,
    domain_order: list[str] | None = None,
    app_url: str | None = None,
    vote_index: dict | None = None,
    chance_by_uid: dict[str, int] | None = None,
    llm_by_uid: dict[str, dict] | None = None,
) -> int:
    """Envoie le récap. Si `vote_index` est fourni, chaque offre est numérotée et reçoit
    ses boutons 👍 / 👎, et l'index mémorise quelle offre se cache derrière chaque bouton."""
    from sources.feedback import register_sent_message, vote_key, vote_keyboard

    votes_enabled = vote_index is not None
    messages = build_telegram_messages_with_offers(
        offers,
        header=header,
        group_by=group_by,
        zone_order=zone_order,
        domain_order=domain_order,
        numbered=votes_enabled,
    )
    if not messages:
        return 0

    if dry_run:
        print("\n" + "=" * 60)
        print("MODE DRY-RUN — Aperçu des messages Telegram :")
        print("=" * 60)
        for i, (msg, numbered) in enumerate(messages, 1):
            print(f"\n--- Message {i}/{len(messages)} ({utf16_visible_len(msg)} UTF-16 units) ---\n")
            print(msg)
            if votes_enabled and numbered:
                print("[Boutons] " + "  ".join(f"👍 {n} / 👎 {n}" for n, _ in numbered))
        return len(messages)

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        raise RuntimeError(
            "Variables TELEGRAM_BOT_TOKEN et TELEGRAM_CHAT_ID requises (ou lancer avec --dry-run)."
        )

    sent = 0
    for idx, (msg, numbered) in enumerate(messages):
        is_last = idx == len(messages) - 1
        msg_app_url = app_url if is_last else None
        markup = None
        if votes_enabled and numbered:
            markup = vote_keyboard([(n, vote_key(o.uid)) for n, o in numbered], app_url=msg_app_url)
        result = send_telegram_message(token, chat_id, msg, app_url=msg_app_url, reply_markup=markup)
        if votes_enabled and numbered and result.get("message_id") is not None:
            register_sent_message(
                vote_index,
                result["message_id"],
                numbered,
                chance_by_uid,
                app_url=msg_app_url,
                llm_by_uid=llm_by_uid,
            )
        sent += 1
        if not is_last:
            # Respect Telegram's ~1 message/second per-chat flood guidance
            time.sleep(1.05)
    return sent

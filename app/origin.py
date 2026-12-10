"""Декларация за преференциален произход по споразуменията на ЕС.

Всяко споразумение има свой текст и свои изисквания (номер на износителя,
подпис, критерий за произход). Текстовете са по официалните приложения:
- Корея: Протокол за произход, чл. 16 и Приложение III (OJ L 127, 14.5.2011);
- Великобритания: TCA чл. ORIG.19 и Приложение ORIG-4 (OJ L 149, 30.4.2021);
- Япония: EPA чл. 3.17 и Приложение 3-D (ръководство на ЕК, 2019);
- PEM (Швейцария, Норвегия, Западните Балкани, Украйна...): моделът на
  декларацията по фактура от Регионалната конвенция PEM;
- Канада: CETA, Протокол за произход, Приложение 2.
Преди окончателна употреба текстът може да се провери в Access2Markets.
"""

THRESHOLD_EUR = 6000  # над тази стойност е нужен номер на одобрен износител / REX

STD_TEXT = ("The exporter of the products covered by this document{paren} declares that, "
            "except where otherwise clearly indicated, these products are of "
            "{origin} preferential origin.")

# code -> описание
# number_label - текстът в скобите преди номера; number_key - коя настройка е номерът;
# signature - изисква ли се саморъчен подпис; name_label - етикет на името;
# criteria - нужен ли е критерий за произход (Япония)
AGREEMENTS = {
    "": {"label": "Без декларация за преференциален произход"},
    "kr": {
        "label": "Южна Корея (споразумение ЕС–Корея)",
        "agreement": "EU–Republic of Korea Free Trade Agreement",
        "title": "ORIGIN DECLARATION",
        "number_label": "customs authorisation No", "number_key": "approved_exporter_no",
        "origin": "EU", "signature": True,
        "name_label": "Name of the signatory (in clear script)",
        "countries": {"korea", "south korea", "republic of korea", "korea, republic of",
                      "корея", "южна корея", "република корея"},
        "note": "Подписът трябва да е оригинален, на ръка (чл. 16, ал. 5 от Протокола). "
                "Декларацията важи 12 месеца; копие и документите за произхода се пазят 5 години.",
    },
    "pem": {
        "label": "PEM: Швейцария, Норвегия, Исландия, Западни Балкани, Украйна, Молдова, Грузия, Израел, Северна Африка…",
        "agreement": "Pan-Euro-Mediterranean (PEM) preferential rules of origin",
        "title": "ORIGIN DECLARATION",
        "number_label": "customs or competent governmental authorisation No",
        "number_key": "approved_exporter_no",
        "origin": "EU", "signature": True,
        "name_label": "Name of the signatory (in clear script)",
        "countries": {
            "switzerland", "швейцария", "liechtenstein", "лихтенщайн", "norway", "норвегия",
            "iceland", "исландия", "faroe islands", "фарьорски острови",
            "israel", "израел", "palestine", "палестина", "jordan", "йордания",
            "lebanon", "ливан", "egypt", "египет", "morocco", "мароко", "tunisia", "тунис",
            "algeria", "алжир", "albania", "албания", "bosnia and herzegovina",
            "босна и херцеговина", "north macedonia", "macedonia", "северна македония",
            "македония", "montenegro", "черна гора", "serbia", "сърбия", "kosovo", "косово",
            "georgia", "грузия", "moldova", "молдова", "ukraine", "украйна",
        },
        "note": "Подписът трябва да е оригинален, на ръка (освен за одобрен износител с "
                "писмено поемане на отговорност). Над 6000 EUR - номер на одобрен износител.",
    },
    "uk": {
        "label": "Великобритания (TCA ЕС–Обединено кралство)",
        "agreement": "EU–UK Trade and Cooperation Agreement",
        "title": "STATEMENT ON ORIGIN",
        "number_label": "Exporter Reference No", "number_key": "rex_no",
        "origin": "EU", "signature": False,
        "name_label": "Name of the exporter",
        "countries": {"united kingdom", "uk", "great britain", "england", "scotland", "wales",
                      "великобритания", "обединено кралство", "обединеното кралство",
                      "англия", "шотландия", "уелс"},
        "note": "Без подпис. Над 6000 EUR е нужен REX номер. Важи 12 месеца; "
                "копие и документите за произхода се пазят 4 години.",
    },
    "jp": {
        "label": "Япония (EPA ЕС–Япония)",
        "agreement": "EU–Japan Economic Partnership Agreement",
        "title": "STATEMENT ON ORIGIN",
        "number_label": "Exporter Reference No", "number_key": "rex_no",
        "origin": "European Union", "signature": False, "criteria": True,
        "name_label": "Printed name of the exporter",
        "countries": {"japan", "япония"},
        "note": "Без подпис. Задължителен е критерият за произход (обикновено C1 - смяна "
                "на тарифната позиция: стъкло гл. 70 → огледало 9001). Над 6000 EUR - REX номер. "
                "Документите се пазят 4 години.",
    },
    "ca": {
        "label": "Канада (CETA)",
        "agreement": "EU–Canada Comprehensive Economic and Trade Agreement (CETA)",
        "title": "ORIGIN DECLARATION",
        "number_label": "customs or competent governmental authorisation No",
        "number_key": "rex_no",
        "origin": "EU", "signature": False,
        "name_label": "Printed name of the exporter",
        "countries": {"canada", "канада"},
        "note": "Без подпис. Над 6000 EUR - REX номер. Текстът е по модела на CETA - "
                "при първа пратка го сверете с вносителя.",
    },
    "tr": {
        "label": "Турция - митнически съюз (нужен е A.TR, не декларация)",
        "countries": {"turkey", "türkiye", "turkiye", "турция"},
        "note": "Огледалата (промишлени стоки, гл. 90) пътуват с удостоверение за движение "
                "A.TR, издавано от митницата (чрез спедитора). Декларация по фактура не "
                "важи. Country of origin в Commercial Invoice остава.",
    },
    "other": {
        "label": "Друго споразумение (ръчен текст)",
        "agreement": "",
        "title": "ORIGIN DECLARATION",
        "number_label": "", "number_key": "",
        "origin": "EU", "signature": True,
        "name_label": "Name of the signatory (in clear script)",
        "note": "Сингапур, Виетнам, Нова Зеландия, Чили, Мексико и др. - проверете точния "
                "текст в Access2Markets (trade.ec.europa.eu/access-to-markets) и го "
                "въведете ръчно.",
    },
}

# споразумения, при които има текст на декларация
DECLARATION_CODES = ("kr", "pem", "uk", "jp", "ca", "other")


def agreement(code: str) -> dict:
    return AGREEMENTS.get(code or "", AGREEMENTS[""])


def suggest_agreement(country: str) -> str:
    """Споразумението според държавата на получателя ('' = няма)."""
    c = (country or "").strip().lower()
    for code, a in AGREEMENTS.items():
        if c and c in a.get("countries", ()):
            return code
    return ""


def exporter_number(code: str, cfg) -> str:
    key = agreement(code).get("number_key")
    return (cfg.get(key) or "").strip() if key else ""


def declaration_text(code: str, cfg) -> str:
    """Предписаният текст на декларацията за споразумението (с номера на
    износителя, ако е зададен в Настройки)."""
    a = agreement(code)
    if code not in DECLARATION_CODES or code == "other":
        return ""
    number = exporter_number(code, cfg)
    paren = f' ({a["number_label"]} {number})' if number else ""
    return STD_TEXT.format(paren=paren, origin=a["origin"])


def needs_number(code: str, total_eur: float, cfg) -> bool:
    """Над 6000 EUR без номер на одобрен износител/REX декларацията не е валидна."""
    return (code in DECLARATION_CODES and code != "other"
            and total_eur > THRESHOLD_EUR and not exporter_number(code, cfg))


def effective_code(inv) -> str:
    """Кодът на споразумението за документа; стари документи с текст, но без
    избрано споразумение, се показват като „друго“ (с място за подпис)."""
    keys = inv.keys()
    code = (inv["origin_agreement"] if "origin_agreement" in keys else "") or ""
    if not code and inv["origin_declaration"]:
        return "other"
    return code

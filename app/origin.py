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
    "ms": {
        "label": "Меркосур: Аржентина, Бразилия, Парагвай, Уругвай (ITA ЕС–Меркосур)",
        "agreement": "EU–Mercosur Interim Agreement on Trade",
        "title": "STATEMENT ON ORIGIN",
        "number_label": "exporter reference No", "number_key": "rex_no",
        "origin": "EU", "signature": False,
        "name_label": "Name of the exporter",
        "countries": {"argentina", "аржентина", "brazil", "бразилия", "paraguay", "парагвай",
                      "uruguay", "уругвай"},
        "note": "Временно прилагано от 1.05.2026 (Приложение 3-C). Без подпис. ЕК препоръчва "
                "винаги REX номер; без REX - само до 6000 EUR на пратка. Важи 12 месеца, "
                "за една пратка.",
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

# декларация за НЕпреференциален произход - за държави без (действащо)
# споразумение, за ЕС и Турция: по желание, ако клиентът я поиска
AGREEMENTS["np"] = {
    "label": "Непреференциален произход (без споразумение)",
    "agreement": "Non-preferential origin",
    "title": "DECLARATION OF ORIGIN",
    "number_label": "", "number_key": "",
    "origin": "European Union", "signature": True,
    "name_label": "Name of the signatory (in clear script)",
}
# държавата на произход е България (САЩ не приемат „European Union“ като държава)
NP_TEXT = ("The exporter of the products covered by this document declares that these "
           "products were manufactured in Bulgaria by the exporter and that their country "
           "of origin is Bulgaria. This is a declaration of non-preferential origin.")

# споразумения, при които има текст на декларация
DECLARATION_CODES = ("kr", "pem", "uk", "jp", "ca", "ms", "np", "other")

# ---------- избор по държава ----------
# Потребителят избира държавата, а програмата - споразумението.
# (български, английски, код на споразумението, вид при код "")
# вид (при код np): eu - ЕС; none - няма споразумение с ЕС; tr - Турция (A.TR);
# pending - споразумението е договорено, но още не е в сила
_EU = [
    ("Австрия", "Austria"), ("Белгия", "Belgium"), ("България", "Bulgaria"),
    ("Гърция", "Greece"), ("Германия", "Germany"), ("Дания", "Denmark"),
    ("Естония", "Estonia"), ("Ирландия", "Ireland"), ("Испания", "Spain"),
    ("Италия", "Italy"), ("Кипър", "Cyprus"), ("Латвия", "Latvia"), ("Литва", "Lithuania"),
    ("Люксембург", "Luxembourg"), ("Малта", "Malta"), ("Нидерландия", "Netherlands"),
    ("Полша", "Poland"), ("Португалия", "Portugal"), ("Румъния", "Romania"),
    ("Словакия", "Slovakia"), ("Словения", "Slovenia"), ("Унгария", "Hungary"),
    ("Финландия", "Finland"), ("Франция", "France"), ("Хърватия", "Croatia"),
    ("Чехия", "Czech Republic"), ("Швеция", "Sweden"),
]
_PEM = [
    ("Албания", "Albania"), ("Алжир", "Algeria"), ("Босна и Херцеговина", "Bosnia and Herzegovina"),
    ("Грузия", "Georgia"), ("Египет", "Egypt"), ("Израел", "Israel"), ("Исландия", "Iceland"),
    ("Йордания", "Jordan"), ("Косово", "Kosovo"), ("Ливан", "Lebanon"),
    ("Лихтенщайн", "Liechtenstein"), ("Мароко", "Morocco"), ("Молдова", "Moldova"),
    ("Норвегия", "Norway"), ("Палестина", "Palestine"), ("Северна Македония", "North Macedonia"),
    ("Сърбия", "Serbia"), ("Тунис", "Tunisia"), ("Украйна", "Ukraine"),
    ("Фарьорски острови", "Faroe Islands"), ("Черна гора", "Montenegro"),
    ("Швейцария", "Switzerland"),
]
_OTHER = [
    ("Виетнам", "Vietnam"), ("Еквадор", "Ecuador"), ("Колумбия", "Colombia"),
    ("Мексико", "Mexico"), ("Нова Зеландия", "New Zealand"), ("Перу", "Peru"),
    ("Сингапур", "Singapore"), ("Чили", "Chile"), ("Южна Африка", "South Africa"),
]
_NONE = [("САЩ", "USA"), ("Китай", "China"), ("Тайван", "Taiwan"), ("Хонконг", "Hong Kong")]
_MERCOSUR = [("Аржентина", "Argentina"), ("Бразилия", "Brazil"), ("Парагвай", "Paraguay"),
             ("Уругвай", "Uruguay")]
# договорени, но още не в сила (проверено 10.12.2026): Австралия - договорено
# 24.03.2026, в сила се очаква края на 2027; Индия - подписване 16.12.2026,
# в сила се очаква първата половина на 2027
_PENDING = [("Австралия", "Australia"), ("Индия", "India")]

# държавите от ЕС са един ред „ЕС“ (не се изброяват в менюто)
EU_ITEM = ("ЕС", "European Union", "np", "eu")
COUNTRIES = [EU_ITEM] + sorted(
    [(bg, en, "pem", "") for bg, en in _PEM]
    + [(bg, en, "other", "") for bg, en in _OTHER]
    + [(bg, en, "np", "none") for bg, en in _NONE]
    + [(bg, en, "ms", "") for bg, en in _MERCOSUR]
    + [(bg, en, "np", "pending") for bg, en in _PENDING]
    + [("Великобритания", "United Kingdom", "uk", ""), ("Южна Корея", "South Korea", "kr", ""),
       ("Япония", "Japan", "jp", ""), ("Канада", "Canada", "ca", ""),
       ("Турция", "Turkey", "np", "tr")],
    key=lambda c: c[0])

KIND_NOTES = {
    "eu": "Доставка в рамките на ЕС - декларация не е задължителна. Ако клиентът я поиска, "
          "се издава декларация за непреференциален произход.",
    "none": "Няма търговско споразумение с ЕС - декларация не е задължителна (мито не се "
            "намалява). Ако клиентът я поиска - декларация за непреференциален произход.",
    "tr": "За намалено мито огледалата пътуват с A.TR от митницата (чрез спедитора). "
          "Ако клиентът поиска декларация - за непреференциален произход.",
    "pending": "Споразумението с ЕС е договорено, но още не е в сила (очаква се през 2027) - "
               "засега няма намалено мито. Ако клиентът поиска декларация - за "
               "непреференциален произход. Когато влезе в сила, програмата трябва да се обнови.",
    "unknown": "Проверете в Access2Markets (trade.ec.europa.eu/access-to-markets) дали има "
               "споразумение с ЕС - ако има, изберете „Друго споразумение (ръчен текст)“. "
               "Иначе - декларация за непреференциален произход.",
}


def find_country(text: str):
    """Държавата от списъка по име (български или английски) или None."""
    t = (text or "").strip().lower()
    if not t:
        return None
    if t in ("eu", "ес", "european union", "европейски съюз") or any(
            t in (bg.lower(), en.lower()) for bg, en in _EU):
        return EU_ITEM
    for c in COUNTRIES:
        if t in (c[0].lower(), c[1].lower()):
            return c
    code = suggest_agreement(t)   # синоними: UK, Korea, United States...
    if t in ("us", "united states", "united states of america", "america"):
        return next(c for c in COUNTRIES if c[1] == "USA")
    if code:
        same = [c for c in COUNTRIES if c[2] == code]
        if len(same) == 1:
            return same[0]
    return None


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
    if code == "np":
        return NP_TEXT
    number = exporter_number(code, cfg)
    paren = f' ({a["number_label"]} {number})' if number else ""
    return STD_TEXT.format(paren=paren, origin=a["origin"])


def needs_number(code: str, total_eur: float, cfg) -> bool:
    """Над 6000 EUR без номер на одобрен износител/REX декларацията не е валидна."""
    return (code in DECLARATION_CODES and code not in ("other", "np")
            and total_eur > THRESHOLD_EUR and not exporter_number(code, cfg))


def effective_code(inv) -> str:
    """Кодът на споразумението за документа; стари документи с текст, но без
    избрано споразумение, се показват като „друго“ (с място за подпис)."""
    keys = inv.keys()
    code = (inv["origin_agreement"] if "origin_agreement" in keys else "") or ""
    if not code and inv["origin_declaration"]:
        return "other"
    return code

"""Данни на фирмата, видове документи, ДДС режими и сума словом."""

COMPANY_DEFAULTS = {
    "company_name": "", "company_name_en": "",
    "address": "", "address_en": "",
    "city": "", "city_en": "",
    "country": "България", "country_en": "Bulgaria",
    "eik": "", "vat_number": "", "eori": "",
    "approved_exporter_no": "", "rex_no": "",
    "mol": "", "mol_en": "",
    "phone": "", "email": "", "website": "",
    "bank": "", "bank_en": "", "iban": "", "bic": "",
    "issued_by": "", "issued_by_en": "",
    "place_of_issue": "", "place_of_issue_en": "",
    "logo_path": "",
    "signature_path": "",
    "signature_copy_path": "",
    "signature_on_invoices": "1",
    "signature_height_mm": "30",
    "next_invoice_number": "1",
    "next_proforma_number": "1",
    "next_commercial_number": "1",
    "default_vat_rate": "20",
    "default_currency": "EUR",
    "payment_terms_days": "7",
    "copies": "2",
    "hs_code": "9001.90.00",
    "origin": "BG",
    "default_incoterms": "DAP",
    "invoice_footer": "",
}

DOC_TYPES = {
    "invoice": ("Фактура", "Invoice"),
    "proforma": ("Проформа фактура", "Proforma invoice"),
    "credit_note": ("Кредитно известие", "Credit note"),
    "debit_note": ("Дебитно известие", "Debit note"),
    "commercial": ("Commercial Invoice", "Commercial Invoice"),
}

LANGUAGES = {"bg": "Български", "en": "English", "bgen": "Двуезична BG / EN"}

CURRENCIES = ["EUR", "USD", "GBP", "CHF"]

PAYMENT_METHODS = {
    "bank": ("По банков път", "Bank transfer"),
    "cash": ("В брой", "Cash"),
    "card": ("С карта", "Card"),
    "paypal": ("PayPal", "PayPal"),
    "cod": ("Наложен платеж", "Cash on delivery"),
}

INCOTERMS = ["EXW", "FCA", "CPT", "CIP", "DAP", "DPU", "DDP"]

# Incoterms = международните условия на доставка: кой плаща транспорта,
# застраховката и митото. На документа се пише само кодът (напр. "DAP").
INCOTERMS_BG = {
    "": "",
    "EXW": "клиентът взима стоката от вас и плаща всичко - транспорт, мита, данъци",
    "FCA": "вие предавате стоката на превозвача на клиента; транспорта плаща клиентът",
    "CPT": "вие плащате транспорта до страната на клиента; митото плаща клиентът",
    "CIP": "като CPT, но вие плащате и застраховката",
    "DAP": "вие плащате транспорта до адреса на клиента; митото и данъците плаща клиентът "
           "(най-често при куриер)",
    "DPU": "като DAP, но вие плащате и разтоварването",
    "DDP": "вие плащате всичко, включително митото и данъците в страната на клиента",
}

EXPORT_REASONS = ["Sale", "Sample", "Gift", "Repair / return", "Warranty replacement"]

# код -> (етикет в програмата, ставка, основание BG, основание EN)
VAT_REGIMES = {
    "domestic": ("България - ДДС 20%", 20, "", ""),
    "eu_b2b": (
        "ЕС фирма с ДДС № - вътреобщностна доставка", 0,
        "чл. 53, ал. 1 от ЗДДС - вътреобщностна доставка",
        "VAT exempt intra-Community supply, Art. 138 Directive 2006/112/EC",
    ),
    "export": (
        "Износ извън ЕС", 0,
        "чл. 28, ал. 1 от ЗДДС - износ",
        "VAT exempt export, Art. 146 Directive 2006/112/EC",
    ),
    "eu_b2c": ("Физическо лице в ЕС - ДДС 20%", 20, "", ""),
    # услуги (рефигуриране = работа върху движима вещ на клиента): при фирма
    # мястото на изпълнение е при получателя (чл. 21, ал. 2 ЗДДС); при
    # физическо лице - където е извършена работата, т.е. ДДС 20%
    "eu_b2b_service": (
        "ЕС фирма с ДДС № - услуга (обратно начисляване)", 0,
        "чл. 21, ал. 2 от ЗДДС - обратно начисляване",
        "Reverse charge, Art. 196 Directive 2006/112/EC",
    ),
    "export_service": (
        "Фирма извън ЕС - услуга", 0,
        "чл. 21, ал. 2 от ЗДДС - мястото на изпълнение е извън България",
        "Not subject to EU VAT, place of supply outside the EU, Art. 44 Directive 2006/112/EC",
    ),
    "other": ("Друго (ръчно)", 0, "", ""),
}

ORIGIN_DECLARATION_TEMPLATE = (
    "The exporter of the products covered by this document declares that, except "
    "where otherwise clearly indicated, these products are of EU preferential origin."
)

EU_COUNTRIES = {
    "austria", "belgium", "bulgaria", "croatia", "cyprus", "czechia", "czech republic",
    "denmark", "estonia", "finland", "france", "germany", "greece", "hungary",
    "ireland", "italy", "latvia", "lithuania", "luxembourg", "malta", "netherlands",
    "poland", "portugal", "romania", "slovakia", "slovenia", "spain", "sweden",
    "австрия", "белгия", "българия", "хърватия", "кипър", "чехия", "дания",
    "естония", "финландия", "франция", "германия", "гърция", "унгария",
    "ирландия", "италия", "латвия", "литва", "люксембург", "малта",
    "нидерландия", "холандия", "полша", "португалия", "румъния", "словакия",
    "словения", "испания", "швеция",
}


def is_bulgaria(country: str) -> bool:
    return (country or "").strip().lower() in ("bulgaria", "българия", "bg", "")


def is_eu(country: str) -> bool:
    return (country or "").strip().lower() in EU_COUNTRIES


def suggest_vat_regime(country: str, vat_number: str, service: bool = False) -> str:
    if is_bulgaria(country):
        return "domestic"
    if is_eu(country):
        if (vat_number or "").strip():
            return "eu_b2b_service" if service else "eu_b2b"
        return "eu_b2c"
    return "export_service" if service else "export"


def suggest_language(country: str) -> str:
    return "bg" if is_bulgaria(country) else "bgen"


# ---------- сума словом ----------

_BG_UNITS = {
    "m": ["", "един", "два", "три", "четири", "пет", "шест", "седем", "осем", "девет"],
    "f": ["", "една", "две", "три", "четири", "пет", "шест", "седем", "осем", "девет"],
    "n": ["", "едно", "две", "три", "четири", "пет", "шест", "седем", "осем", "девет"],
}
_BG_TEENS = ["десет", "единадесет", "дванадесет", "тринадесет", "четиринадесет",
             "петнадесет", "шестнадесет", "седемнадесет", "осемнадесет", "деветнадесет"]
_BG_TENS = ["", "", "двадесет", "тридесет", "четиридесет", "петдесет", "шестдесет",
            "седемдесет", "осемдесет", "деветдесет"]
_BG_HUNDREDS = ["", "сто", "двеста", "триста", "четиристотин", "петстотин",
                "шестстотин", "седемстотин", "осемстотин", "деветстотин"]


def _bg_group(n: int, gender: str) -> list:
    """Части на число 1..999; 'и' се слага пред последната част."""
    parts = []
    h, rest = divmod(n, 100)
    if h:
        parts.append(_BG_HUNDREDS[h])
    if 10 <= rest < 20:
        parts.append(_BG_TEENS[rest - 10])
    else:
        t, u = divmod(rest, 10)
        if t:
            parts.append(_BG_TENS[t])
        if u:
            parts.append(_BG_UNITS[gender][u])
    if len(parts) > 1:
        parts.insert(len(parts) - 1, "и")
    return parts


def _bg_simple(n: int) -> bool:
    """Група от една дума (напр. 5, 20, 100, 15) - пред нея идва 'и'."""
    return len(_bg_group(n, "m")) == 1


def number_to_words_bg(n: int, gender: str = "m") -> str:
    if n == 0:
        return "нула"
    millions, rest = divmod(n, 1_000_000)
    thousands, units = divmod(rest, 1000)
    chunks = []
    if millions:
        chunks.append("един милион" if millions == 1
                      else " ".join(_bg_group(millions, "m")) + " милиона")
    if thousands:
        chunks.append("хиляда" if thousands == 1
                      else " ".join(_bg_group(thousands, "f")) + " хиляди")
    if units:
        words = " ".join(_bg_group(units, gender))
        if chunks and _bg_simple(units):
            words = "и " + words
        chunks.append(words)
    elif len(chunks) == 2 and _bg_simple(thousands):
        chunks.insert(1, "и")
    return " ".join(chunks)


_EN_ONES = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
            "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
            "seventeen", "eighteen", "nineteen"]
_EN_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty",
            "ninety"]


def _en_group(n: int) -> str:
    h, rest = divmod(n, 100)
    words = []
    if h:
        words.append(_EN_ONES[h] + " hundred")
    if rest:
        if rest < 20:
            tail = _EN_ONES[rest]
        else:
            t, u = divmod(rest, 10)
            tail = _EN_TENS[t] + ("-" + _EN_ONES[u] if u else "")
        words.append(("and " if h else "") + tail)
    return " ".join(words)


def number_to_words_en(n: int) -> str:
    if n == 0:
        return "zero"
    parts = []
    for value, name in ((1_000_000, "million"), (1000, "thousand"), (1, "")):
        chunk, n = divmod(n, value)
        if chunk:
            parts.append((_en_group(chunk) + " " + name).strip())
    return " ".join(parts)


# валута -> (род, единствено BG, множествено BG, единствено EN, множествено EN, цент BG, цент EN)
_CURRENCY_WORDS = {
    "EUR": ("n", "евро", "евро", "euro", "euro", "цента", "cents"),
    "USD": ("m", "щатски долар", "щатски долара", "US dollar", "US dollars", "цента", "cents"),
    "GBP": ("m", "британски паунд", "британски паунда", "pound sterling", "pounds sterling",
            "пенса", "pence"),
    "CHF": ("m", "швейцарски франк", "швейцарски франка", "Swiss franc", "Swiss francs",
            "сантима", "centimes"),
}


def amount_in_words(amount: float, currency: str, lang: str) -> str:
    gender, bg1, bgn, en1, enn, cbg, cen = _CURRENCY_WORDS.get(
        currency, ("m", currency, currency, currency, currency, "цента", "cents"))
    whole = int(round(abs(amount) * 100)) // 100
    cents = int(round(abs(amount) * 100)) % 100
    if lang == "en":
        text = f"{number_to_words_en(whole)} {en1 if whole == 1 else enn}"
        return f"{text} and {cents:02d} {cen}".capitalize()
    text = f"{number_to_words_bg(whole, gender)} {bg1 if whole == 1 else bgn}"
    return f"{text} и {cents:02d} {cbg}".capitalize()

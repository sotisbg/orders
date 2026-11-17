"""Редове за фактура от огледала и пълното (митническо) описание на стоката."""
import re

# митническата част от описанието (материал + "оптически обработено,
# немонтирано") - нужна е за HS кода; във фактурата извън износ се изпуска
CUSTOMS_PART_RE = re.compile(
    r", [^,]*(?:стъкло|glass)[^,]*, (?:оптически обработено, немонтирано|optically worked, unmounted)")

MIRROR_PREFIX_BG = "Параболично огледало за телескоп"
MIRROR_PREFIX_EN = "Parabolic telescope mirror"

# рефигуриране - във фактурата е услуга; в Commercial Invoice стоката е
# самото огледало на клиента, което се връща (HS кодът е същият 9001.90)
REFIGURE_PREFIX_BG = "Рефигуриране (полиране и параболизиране) на огледало за телескоп на клиента"
REFIGURE_PREFIX_EN = "Refiguring (polishing and parabolizing) of customer's telescope mirror"
RETURNED_PREFIX_EN = "Customer's own telescope mirror"


def strip_customs_part(text: str) -> str:
    return CUSTOMS_PART_RE.sub("", text or "", count=1)


def material_text(material) -> tuple:
    material = (material or "").strip()
    if material.lower() == "fused silica":
        return "кварцово стъкло (Fused Silica)", "fused silica glass"
    if material:
        return f"стъкло {material}", f"{material} glass"
    return "стъкло", "glass"


def mirror_line(mirror, cfg, customs: bool = True) -> dict:
    """Ред за фактура от огледало в поръчката (цената се попълва ръчно).
    Описанието е на оптичен елемент от HS 9001.90 (немонтирано огледало) -
    по Забележка 2(а) към гл. 90 той има предимство пред "части за телескоп"
    (9005.90), затова в описанието не трябва да пише "част за телескоп".
    customs=False (не е износ) - без материала и "оптически обработено,
    немонтирано"; двата варианта се пазят в реда, за да се сменят при смяна
    на ДДС режима."""
    d = mirror["diameter_mm"]
    t = mirror["thickness_mm"]
    size_bg = f" Ø{d:g} мм" if d else ""
    size_en = f" Ø{d:g} mm" if d else ""
    mat_bg, mat_en = material_text(mirror["material"])
    bg = [f"{MIRROR_PREFIX_BG}{size_bg}, {mat_bg}, оптически обработено, немонтирано"]
    en = [f"{MIRROR_PREFIX_EN}{size_en}, {mat_en}, optically worked, unmounted"]
    if t:
        bg.append(f"дебелина {t:g} мм")
        en.append(f"thickness {t:g} mm")
    spec = ", ".join(p.strip(" ,") for p in (mirror["spec_text"] or "").splitlines() if p.strip(" ,"))
    if spec:
        bg.append(spec)
        en.append(spec)
    if mirror["coating_type"]:
        bg.append(f"покритие {mirror['coating_type']}")
        en.append(f"{mirror['coating_type']} coating")
    full = (", ".join(bg), ", ".join(en))
    short = (strip_customs_part(full[0]), strip_customs_part(full[1]))
    desc = full if customs else short
    return {
        "description": desc[0], "description_en": desc[1],
        "unit": "бр.", "qty": 1, "unit_price": 0,
        "hs_code": cfg.get("hs_code", ""), "origin": cfg.get("origin", "BG"),
        "mirror_id": mirror["id"], "variants": {"full": full, "short": short},
    }


def _mirror_details(mirror) -> tuple:
    """Дебелина, спецификация и покритие като части от описанието (BG, EN)."""
    bg, en = [], []
    if mirror["thickness_mm"]:
        bg.append(f"дебелина {mirror['thickness_mm']:g} мм")
        en.append(f"thickness {mirror['thickness_mm']:g} mm")
    spec = ", ".join(p.strip(" ,") for p in (mirror["spec_text"] or "").splitlines() if p.strip(" ,"))
    if spec:
        bg.append(spec)
        en.append(spec)
    if mirror["coating_type"]:
        bg.append(f"покритие {mirror['coating_type']}")
        en.append(f"{mirror['coating_type']} coating")
    return bg, en


def refigure_line(mirror, cfg) -> dict:
    """Ред за фактура за рефигуриране - услуга върху огледало на клиента.
    Произходът остава празен: огледалото не е наш продукт и рефигурирането
    не му сменя произхода - попълва се ръчно, ако е известен."""
    d = mirror["diameter_mm"]
    bg = [REFIGURE_PREFIX_BG + (f" Ø{d:g} мм" if d else "")]
    en = [REFIGURE_PREFIX_EN + (f" Ø{d:g} mm" if d else "")]
    more_bg, more_en = _mirror_details(mirror)
    text = (", ".join(bg + more_bg), ", ".join(en + more_en))
    return {
        "description": text[0], "description_en": text[1],
        "unit": "услуга", "qty": 1, "unit_price": 0,
        "hs_code": cfg.get("hs_code", ""), "origin": "",
        "mirror_id": mirror["id"], "variants": {"full": text, "short": text},
    }


def returned_description(line, mirror) -> str:
    """Описание в Commercial Invoice за огледало, върнато след рефигуриране."""
    d = mirror["diameter_mm"] if mirror else None
    _mat_bg, mat_en = material_text(mirror["material"] if mirror else "")
    parts = [RETURNED_PREFIX_EN + (f" Ø{d:g} mm" if d else ""), mat_en,
             "optically worked, unmounted"]
    if mirror:
        parts += _mirror_details(mirror)[1]
    return (", ".join(parts) + ", returned after refiguring (polishing and parabolizing) "
            "- value = refiguring service only, the mirror is the customer's property")


def mirror_lines(mirrors, cfg, customs: bool = True, refigure: bool = False) -> list:
    """Редове за фактура от огледалата в поръчката: еднаквите огледала
    (същото описание) се събират в един ред с бройка; отказаните се пропускат."""
    lines = []
    by_desc = {}
    for m in mirrors:
        if m["status"] == "cancelled":
            continue
        line = refigure_line(m, cfg) if refigure else mirror_line(m, cfg, customs)
        key = line["variants"]["full"][0]
        same = by_desc.get(key)
        if same is not None:
            same["qty"] += 1
            same["mirror_id"] = None
        else:
            by_desc[key] = line
            lines.append(line)
    return lines


def _insert_customs_part(text: str, prefix: str, part: str) -> str:
    """'Параболично огледало за телескоп Ø200 мм, дебелина ...' ->
    'Параболично огледало за телескоп Ø200 мм, <part>, дебелина ...'."""
    if not text.startswith(prefix):
        return text
    head, sep, tail = text.partition(", ")
    return f"{head}, {part}" + (f", {tail}" if sep else "")


def full_description(line, mirrors, cfg) -> tuple:
    """Пълното описание (BG, EN) на ред за Commercial Invoice - с материала и
    "оптически обработено, немонтирано", както го изисква HS кодът, дори ако
    във фактурата редът е записан с краткото описание."""
    bg, en = line["description"] or "", line["description_en"] or ""
    if en.startswith(REFIGURE_PREFIX_EN) or bg.startswith(REFIGURE_PREFIX_BG):
        candidates = [m for m in mirrors if m["status"] != "cancelled"]
        mirror = next((m for m in candidates if m["id"] == line["mirror_id"]), None)
        if mirror is None:
            mirror = next((m for m in candidates if m["diameter_mm"]
                           and f"Ø{m['diameter_mm']:g} m" in en), None)
        text = returned_description(line, mirror)
        return text, text
    if CUSTOMS_PART_RE.search(en) or CUSTOMS_PART_RE.search(bg):
        return bg, en
    candidates = [m for m in mirrors if m["status"] != "cancelled"]
    for m in candidates:
        variants = mirror_line(m, cfg)["variants"]
        if (bg, en) == variants["short"]:
            return variants["full"]
    # описанието е редактирано ръчно - вмъква се само митническата част;
    # материалът е от огледалото на реда или от огледало със същия диаметър
    mirror = next((m for m in candidates if m["id"] == line["mirror_id"]), None)
    if mirror is None:
        mirror = next((m for m in candidates if m["diameter_mm"]
                       and f"Ø{m['diameter_mm']:g} m" in en), None)
    mat_bg, mat_en = material_text(mirror["material"] if mirror else "")
    return (_insert_customs_part(bg, MIRROR_PREFIX_BG, f"{mat_bg}, оптически обработено, немонтирано"),
            _insert_customs_part(en, MIRROR_PREFIX_EN, f"{mat_en}, optically worked, unmounted"))


def price_key(text: str) -> str:
    """Ключ за съпоставяне на ред с цена: описанието без митническата част."""
    return " ".join(strip_customs_part(text or "").split()).lower()


def apply_prices(lines: list, prices, extras: bool = True) -> list:
    """Слага цените от поръчката (потвърждение/проформа/фактура) на редовете,
    направени от огледалата: първо по еднакво описание, после - останалите
    редове-огледала по ред. extras - добавя и другите ценови редове
    (транспорт и т.н.), които ги няма сред огледалата; нулевите се пропускат."""
    if not prices or not prices.get("lines"):
        return lines
    quote = list(prices["lines"])
    used = set()
    unmatched = []
    for line in lines:
        key = price_key(line["description"])
        for i, q in enumerate(quote):
            if i not in used and price_key(q["description"]) == key:
                line["unit_price"] = q["unit_price"]
                used.add(i)
                break
        else:
            unmatched.append(line)
    prefixes = (MIRROR_PREFIX_BG, REFIGURE_PREFIX_BG)
    for line in unmatched:
        for i, q in enumerate(quote):
            if i not in used and (q["description"] or "").startswith(prefixes):
                line["unit_price"] = q["unit_price"]
                used.add(i)
                break
    result = list(lines)
    if extras:
        for i, q in enumerate(quote):
            if i not in used and (q["unit_price"] or 0) > 0:
                result.append({"description": q["description"],
                               "description_en": q["description_en"], "unit": "услуга",
                               "qty": q["qty"] or 1, "unit_price": q["unit_price"],
                               "hs_code": "", "origin": ""})
    return result

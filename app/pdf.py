"""Генериране на PDF документи: фактури (BG / EN / двуезични), проформи,
кредитни известия, Commercial Invoice и справки. Без външни библиотеки -
HTML се рендира през QTextDocument и се печата в PDF чрез QPrinter."""
import base64
import csv
import os
import re
from datetime import date
from html import escape

from PySide6.QtCore import QBuffer, QIODevice, QMarginsF, QSizeF, QUrl
from PySide6.QtGui import (
    QFont, QGuiApplication, QImage, QImageReader, QPageLayout, QPageSize,
    QFontMetricsF, QTextDocument,
)
from PySide6.QtPrintSupport import QPrinter

from app import models, origin, settings
from app.invoice_lines import (
    RETURNED_PREFIX_EN, apply_prices, full_description, mirror_line, mirror_lines,
    REFIGURE_PREFIX_BG, price_key, refigure_line,
)
from app.company import (
    DOC_TYPES, EXPORT_REASONS, PAYMENT_METHODS, VAT_REGIMES, amount_in_words,
    suggest_language, suggest_vat_regime,
)
from app.statuses import STATUS_LABELS

BORDER = "#9e9e9e"
PDF_FONT = "Arial"
PDF_FONT_SIZE = 9
SHADE = "#eef2f6"
SIGNATURE_HEIGHT_MM = 30      # подпис + печат (кръглият печат е ~30-40 мм)
SIGNATURE_MAX_WIDTH_MM = 80


# ---------- общи помощни ----------

def load_image(path: str) -> QImage:
    """Картинка от файл; форматът се познава по съдържанието, не само по
    разширението (напр. PNG, записан като .jpg). Празна QImage при грешка."""
    if not path or not os.path.isfile(path):
        return QImage()
    reader = QImageReader(path)
    reader.setDecideFormatFromContent(True)
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        # резервно: през байтове (пътища с особени символи, неразпознато разширение)
        try:
            with open(path, "rb") as f:
                image = QImage.fromData(f.read())
        except OSError:
            image = QImage()
    return image


def image_to_data(image: QImage) -> str:
    """Картинката като PNG в base64 - за пазене в базата."""
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    return base64.b64encode(bytes(buffer.data())).decode("ascii")


def settings_image(cfg, key: str) -> QImage:
    """Лого/подпис от Настройки: от файла, ако се чете, иначе от копието в
    базата (базата е обща за няколко компютъра, а пътят - не винаги)."""
    image = load_image((cfg.get(key + "_path") or "").strip())
    if image.isNull() and cfg.get(key + "_data"):
        try:
            image = QImage.fromData(base64.b64decode(cfg[key + "_data"]))
        except ValueError:
            image = QImage()
    return image


def backfill_settings_images() -> None:
    """При стартиране: ако файлът на логото/подписа се чете, а копие в базата
    още няма (или е остаряло), го записва - за другите компютри."""
    cfg = models.get_settings()
    values = {}
    for key in ("logo", "signature", "signature_copy"):
        path = (cfg.get(key + "_path") or "").strip()
        if not path:
            continue
        image = load_image(path)
        if image.isNull():
            continue
        data = image_to_data(image)
        if data != cfg.get(key + "_data"):
            values[key + "_data"] = data
    if values:
        models.save_settings(values)


# Картинките (лого, подпис) се вграждат като ресурси в документа, а не като
# file:/// връзки - така не зависят от пътя и от разширението на файла.
_IMAGES: dict = {}


def _mm_to_px(mm: float) -> int:
    """Милиметри в пикселите, в които QTextDocument реди страницата (виж render_pdf)."""
    screen = QGuiApplication.primaryScreen()
    dpi = screen.logicalDotsPerInchX() if screen else 96
    return round(mm / 25.4 * dpi)


def _image_tag(image: QImage, name: str, height: int, max_width: int = 0) -> str:
    if image.isNull():
        return ""
    if image.hasAlphaChannel():
        # прозрачността се запазва (PDF-ът получава soft mask) - печатът и
        # подписът не трябва да са в бял правоъгълник
        image = image.convertToFormat(QImage.Format_ARGB32)
    _IMAGES[name] = image
    width = round(image.width() * height / image.height()) if image.height() else height
    if max_width and width > max_width:
        height = round(height * max_width / width)
        width = max_width
    return f'<img src="{name}" width="{width}" height="{height}">'


def render_pdf(html: str, path: str, landscape: bool = False) -> str:
    printer = QPrinter(QPrinter.HighResolution)
    printer.setOutputFormat(QPrinter.PdfFormat)
    printer.setOutputFileName(path)
    printer.setPageLayout(QPageLayout(
        QPageSize(QPageSize.A4),
        QPageLayout.Landscape if landscape else QPageLayout.Portrait,
        QMarginsF(12, 10, 12, 10), QPageLayout.Millimeter,
    ))
    doc = QTextDocument()
    doc.setDefaultFont(QFont(PDF_FONT, PDF_FONT_SIZE))
    doc.setDocumentMargin(0)
    for name, image in _IMAGES.items():
        doc.addResource(QTextDocument.ImageResource, QUrl(name), image)
    doc.setHtml(html)
    # QTextDocument реди в екранни пиксели (шрифтът в pt се смята по
    # екранния DPI), затова ширината на листа също трябва да е в екранни
    # пиксели - иначе текстът излиза едър и не се побира на страница.
    screen = QGuiApplication.primaryScreen()
    dpi = screen.logicalDotsPerInchX() if screen else 96
    doc.setPageSize(QSizeF(printer.pageRect(QPrinter.Point).size()) * (dpi / 72))
    doc.print_(printer)
    if not os.path.isfile(path):
        # QPrinter не дава грешка, ако не може да запише файла
        raise OSError(f"PDF не беше записан: {path}")
    return path


def open_file(path: str) -> None:
    try:
        os.startfile(path)  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        pass


def fmt_money(x) -> str:
    x = x or 0
    sign = "-" if x < 0 else ""
    return sign + f"{abs(x):,.2f}".replace(",", " ")


def fmt_qty(x) -> str:
    x = x or 0
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


def fmt_date(iso: str) -> str:
    if not iso:
        return ""
    try:
        y, m, d = iso[:10].split("-")
        return f"{d}.{m}.{y}"
    except ValueError:
        return iso


def safe_filename(text: str) -> str:
    # нови редове/табулации (напр. име на клиент на два реда) правят пътя невалиден
    text = re.sub(r"\s+", " ", text or "")
    return re.sub(r'[\\/:*?"<>|]+', "_", text).strip(" ._") or "document"


def _e(text) -> str:
    return escape(str(text or "")).replace("\n", "<br>")


class Lang:
    """Избира текст според езика на документа: bg, en или двуезично."""

    def __init__(self, lang: str):
        self.lang = lang if lang in ("bg", "en", "bgen") else "bg"

    def __call__(self, bg: str, en: str) -> str:
        if self.lang == "bg":
            return bg
        if self.lang == "en":
            return en
        return f"{bg} / <i>{en}</i>" if bg != en else bg

    def pick(self, bg: str, en: str, sep: str = "<br>") -> str:
        """Стойност от настройките/данните, налична на двата езика."""
        if self.lang == "en":
            return en or bg
        if self.lang == "bgen" and en and en != bg:
            return f"{bg}{sep}<i>{en}</i>" if bg else en
        return bg or en


UNITS_EN = {"бр.": "pcs", "бр": "pcs", "к-т": "set", "комплект": "set",
            "услуга": "service", "кг": "kg", "м": "m"}


def unit_text(unit: str, lang: str) -> str:
    unit = unit or ""
    en = UNITS_EN.get(unit.strip().lower(), unit)
    if lang == "en":
        return en
    if lang == "bgen" and en != unit:
        return f"{unit} / {en}"
    return unit


def vat_reason_text(inv, lang: str) -> str:
    """Основанието се пази на български; английският текст идва от ДДС режима."""
    bg = inv["vat_reason"] or ""
    regime = VAT_REGIMES.get(inv["vat_regime"] or "")
    en = regime[3] if regime and regime[2] and bg == regime[2] else ""
    if lang == "en":
        return en or bg
    if lang == "bgen" and en:
        return f"{bg} / <i>{en}</i>"
    return bg


def _page_break(html_parts):
    return '<p style="page-break-before: always; margin:0;"></p>'.join(html_parts)


def _signature(cfg, enabled: bool = True, copy: bool = False) -> str:
    """Подпис-картинка от Настройки (или празно, ако няма/не е включен).
    copy - за екземпляр КОПИЕ: само подписът без печата, ако е зададен
    (картинката е със същия размер като подписа с печат - пада на същото място)."""
    if not enabled:
        return ""
    try:
        height_mm = float(cfg.get("signature_height_mm") or SIGNATURE_HEIGHT_MM)
    except ValueError:
        height_mm = SIGNATURE_HEIGHT_MM
    key = "signature"
    if copy and not settings_image(cfg, "signature_copy").isNull():
        key = "signature_copy"
    return _image_tag(settings_image(cfg, key), "res-" + key.replace("_", "-"),
                      _mm_to_px(height_mm), _mm_to_px(SIGNATURE_MAX_WIDTH_MM))


def _logo(cfg) -> str:
    return _image_tag(settings_image(cfg, "logo"), "res-logo", 55)


def buyer_address_text(inv) -> str:
    """Адресът на купувача на отделни редове: улица (до два реда), после
    град с пощенски код и държава."""
    lines = [l for l in (inv["buyer_address"] or "").splitlines() if l.strip()]
    tail = ", ".join(x for x in (inv["buyer_city"], inv["buyer_country"]) if x)
    return "\n".join(lines + ([tail] if tail else []))


def _to_eur(amount: float, inv) -> float:
    if (inv["currency"] or "EUR") == "EUR":
        return amount
    return round(amount * (inv["exchange_rate"] or 0), 2)


# ---------- фактура / проформа / известие ----------

def _fit_width(headers, values) -> int:
    """Ширина на колона (в пиксели на документа), в която най-дългият
    заглавен ред (удебелен) и най-дългата стойност се побират без пренасяне."""
    font = QFont(PDF_FONT, PDF_FONT_SIZE)
    bold = QFont(font)
    bold.setBold(True)
    parts = [p for v in values for p in str(v or "").split(" / ")]
    widest = max([QFontMetricsF(bold).horizontalAdvance(h) for h in headers]
                 + [QFontMetricsF(font).horizontalAdvance(p) for p in parts] + [0])
    return int(widest) + 12  # cellpadding 3 от двете страни + рамка + резерв


def contact_html(text) -> str:
    """Телефон, имейл и т.н. - всеки на отделен ред, за да не се пренасят
    по средата (в базата са записани като "имейл / телефон")."""
    parts = [p.strip() for p in re.split(r"\s+/\s+|[;\n]", text or "") if p.strip()]
    return "<br>".join(_e(p) for p in parts)


def _party_block(title: str, rows) -> str:
    # всички редове се показват (и празните), за да са еднакви при двете страни
    body = "".join(
        f'<tr><td style="color:#555;" width="30%">{label}</td><td><b>{value or "&nbsp;"}</b></td></tr>'
        for label, value in rows
    )
    return (f'<table width="100%" cellspacing="0" cellpadding="3" '
            f'style="border:1px solid {BORDER};">'
            f'<tr><td colspan="2" bgcolor="{SHADE}"><b>{title}</b></td></tr>{body}</table>')


def is_advance(inv) -> bool:
    return "invoice_kind" in inv.keys() and (inv["invoice_kind"] or "") == "advance"


def advance_percent(inv) -> float:
    """Процент авансово плащане - само при проформа."""
    if inv["doc_type"] != "proforma" or "advance_percent" not in inv.keys():
        return 0
    return inv["advance_percent"] or 0


def advance_terms(inv, total: float, currency: str, L: Lang) -> str:
    """Текст за авансово плащане по проформа (празно, ако няма аванс)."""
    percent = advance_percent(inv)
    if not percent:
        return ""
    advance = round(total * percent / 100, 2)
    rest = round(total - advance, 2)
    p = fmt_qty(percent)
    if percent >= 100:
        return L.pick(f"<b>За потвърждаване на поръчката е необходимо да заплатите цялата сума "
                      f"от {fmt_money(total)} {currency} авансово.</b>",
                      f"<b>To confirm the order, please pay the full amount of "
                      f"{fmt_money(total)} {currency} in advance.</b>")
    return L.pick(
        f"<b>За потвърждаване на поръчката е необходимо авансово плащане в размер на {p}% "
        f"от стойността – {fmt_money(advance)} {currency}.</b> Остатъкът от "
        f"{fmt_money(rest)} {currency} се заплаща непосредствено преди изпращането.",
        f"<b>To confirm the order, an advance payment of {p}% of the total amount – "
        f"{fmt_money(advance)} {currency} – is required.</b> The remaining balance of "
        f"{fmt_money(rest)} {currency} is payable immediately before shipment.")


def proforma_customs_columns(inv) -> tuple:
    """Кои митнически колони да има в PDF на проформата: ("hs", "origin").
    Само за проформа; фактурата/известията никога не ги показват."""
    if inv["doc_type"] != "proforma":
        return ()
    keys = inv.keys()
    return tuple(col for col, field in (("hs", "show_hs_code"), ("origin", "show_origin"))
                 if field in keys and inv[field])


def client_po(inv) -> str:
    """№ на поръчката (PO) при клиента - от поръчката (стари документи/речници без него - "")."""
    keys = inv.keys()
    return (inv["client_po"] or "").strip() if "client_po" in keys else ""


def invoice_html(inv, lines, cfg: dict, copy_label: str = "", is_copy: bool = False) -> str:
    L = Lang(inv["language"])
    doc_type = inv["doc_type"]
    title_bg, title_en = DOC_TYPES[doc_type]
    title = L(title_bg.upper(), title_en.upper())
    if is_advance(inv):
        title += '<br><span style="font-size:11pt;">' + L(
            "за авансово плащане", "for advance payment") + "</span>"
    currency = inv["currency"] or "EUR"
    totals = models.invoice_totals(inv, lines)

    # горна част: лого + фирма | заглавие + номер
    seller_name = L.pick(cfg["company_name"], cfg["company_name_en"])
    head = (
        '<table width="100%" cellspacing="0" cellpadding="0"><tr>'
        f'<td width="55%" valign="top">{_logo(cfg)}'
        f'<div style="font-size:13pt;"><b>{seller_name}</b></div></td>'
        '<td width="45%" align="right" valign="top">'
        f'<div style="font-size:17pt; color:#1f3b5a;"><b>{title}</b></div>'
        f'<div style="font-size:12pt;">№ <b>{_e(inv["number"])}</b></div>'
        f'<div style="font-size:10pt; color:#555;">{copy_label}</div>'
        '</td></tr></table>'
    )

    dates = [(L("Дата на издаване", "Date of issue"), fmt_date(inv["issue_date"]))]
    if doc_type != "proforma":
        dates.append((L("Дата на данъчното събитие", "Date of supply"), fmt_date(inv["tax_date"])))
    if inv["due_date"]:
        dates.append((L("Срок за плащане", "Payment due"), fmt_date(inv["due_date"])))
    place = L.pick(cfg["place_of_issue"], cfg["place_of_issue_en"], " / ")
    if place:
        dates.append((L("Място на издаване", "Place of issue"), place))
    # нашият № на поръчка НЕ се печата (по желание на потребителя, 15.12.2026):
    # проформата е със същия номер, а клиентът се ориентира по своя PO №
    po = client_po(inv)
    if po:
        dates.append((L("Ваша поръчка (PO) №", "Your PO No"), _e(po)))
    if doc_type in ("credit_note", "debit_note") and inv["related_number"]:
        dates.append((L("Към фактура №", "To invoice No"),
                      f'{_e(inv["related_number"])} / {fmt_date(inv["related_date"])}'))
    dates_html = '<table cellspacing="0" cellpadding="2">' + "".join(
        f'<tr><td style="color:#555;">{k}:</td><td><b>{v}</b></td></tr>' for k, v in dates
    ) + "</table>"

    buyer = _party_block(L("ПОЛУЧАТЕЛ", "BUYER"), [
        (L("Име", "Name"), _e(inv["buyer_name"])),
        (L("Адрес", "Address"), _e(buyer_address_text(inv))),
        (L("ЕИК / ID №", "Company ID"), _e(inv["buyer_eik"])),
        (L("ДДС №", "VAT No"), _e(inv["buyer_vat"])),
        (L("МОЛ", "Represented by"), _e(inv["buyer_mol"])),
        (L("Тел. / e-mail", "Phone / e-mail"), contact_html(inv["buyer_contact"])),
    ])
    seller = _party_block(L("ДОСТАВЧИК", "SUPPLIER"), [
        (L("Име", "Name"), seller_name),
        (L("Адрес", "Address"), L.pick(
            _e(", ".join(x for x in (cfg["address"], cfg["city"], cfg["country"]) if x)),
            _e(", ".join(x for x in (cfg["address_en"] or cfg["address"],
                                     cfg["city_en"] or cfg["city"],
                                     cfg["country_en"] or cfg["country"]) if x)))),
        (L("ЕИК", "Company ID"), _e(cfg["eik"])),
        (L("ДДС №", "VAT No"), _e(cfg["vat_number"])),
        (L("МОЛ", "Represented by"), L.pick(cfg["mol"], cfg["mol_en"])),
        (L("Тел. / e-mail", "Phone / e-mail"), contact_html(" / ".join(
            x for x in (cfg["phone"], cfg["email"]) if x))),
    ])
    parties = ('<table width="100%" cellspacing="0" cellpadding="0"><tr>'
               f'<td width="49%" valign="top">{buyer}</td><td width="2%"></td>'
               f'<td width="49%" valign="top">{seller}</td></tr></table>')

    # редове
    th = f'bgcolor="{SHADE}" style="border:1px solid {BORDER};"'
    td = f'style="border:1px solid {BORDER};"'
    # описанието взима цялото свободно място (за да е на един ред), а
    # останалите колони са точно колкото най-дългата им стойност - Qt не
    # спазва nowrap, затова ширината се смята по шрифта
    columns = [
        (("№",), [str(i) for i in range(1, len(lines) + 1)]),
        ((L.lang != "en" and "Мярка", L.lang != "bg" and "Unit"),
         [unit_text(l["unit"], L.lang) for l in lines]),
        ((L.lang != "en" and "К-во", L.lang != "bg" and "Qty"),
         [fmt_qty(l["qty"]) for l in lines]),
        ((L.lang != "en" and "Ед. цена", L.lang != "bg" and "Unit price"),
         [fmt_money(l["unit_price"]) for l in lines]),
        ((L.lang != "en" and "Стойност", L.lang != "bg" and "Amount"),
         [fmt_money((l["qty"] or 0) * (l["unit_price"] or 0)) for l in lines]),
    ]
    # проформа: по избор колони HS код / произход веднага след описанието
    customs_cols = proforma_customs_columns(inv)
    if "origin" in customs_cols:
        columns.insert(1, ((L.lang != "en" and "Произход", L.lang != "bg" and "Origin"),
                           [l["origin"] or "" for l in lines]))
    if "hs" in customs_cols:
        columns.insert(1, ((L.lang != "en" and "HS код", L.lang != "bg" and "HS code"),
                           [l["hs_code"] or "" for l in lines]))
    widths = [_fit_width([h for h in heads if h], values) for heads, values in columns]
    column_title = lambda heads: "<br>".join(
        f"<i>{h}</i>" if k == 1 and L.lang == "bgen" else h for k, h in enumerate(heads) if h)
    num = f'{td} align="right"'
    rows_html = (
        f'<tr><th {th} width="{widths[0]}">№</th>'
        f'<th {th} align="left">{L.pick("Описание на стоката / услугата", "Description")}</th>'
        + "".join(f'<th {th} width="{w}">{column_title(heads)}</th>'
                  for w, (heads, _v) in zip(widths[1:], columns[1:]))
        + "</tr>"
    )
    for i, line in enumerate(lines, start=1):
        amount = (line["qty"] or 0) * (line["unit_price"] or 0)
        desc = L.pick(_e(line["description"]), _e(line["description_en"]))
        unit = _e(unit_text(line["unit"], L.lang)).replace(" / ", "<br>")
        customs = "".join(f'<td {td} align="center">{_e(line[key])}</td>'
                          for col, key in (("hs", "hs_code"), ("origin", "origin"))
                          if col in customs_cols)
        rows_html += (
            f'<tr><td {td} align="center">{i}</td>'
            f'<td style="border:1px solid {BORDER}; font-size:8pt;">{desc}</td>'
            f'{customs}'
            f'<td {td} align="center">{unit}</td>'
            f'<td {num}>{fmt_qty(line["qty"])}</td>'
            f'<td {num}>{fmt_money(line["unit_price"])}</td>'
            f'<td {num}>{fmt_money(amount)}</td></tr>'
        )
    items = (f'<table width="100%" cellspacing="0" cellpadding="3" '
             f'style="border-collapse:collapse;">{rows_html}</table>')

    # суми
    rate = inv["vat_rate"] or 0
    sums = [
        (L("Данъчна основа", "Tax base"), fmt_money(totals["base"])),
        (L(f"ДДС {fmt_qty(rate)}%", f"VAT {fmt_qty(rate)}%"), fmt_money(totals["vat"])),
        (f'<b>{L("Сума за плащане", "Total amount")}</b>',
         f'<b>{fmt_money(totals["total"])} {currency}</b>'),
    ]
    if currency != "EUR" and inv["exchange_rate"]:
        sums += [
            (L("Курс", "Exchange rate"), f'1 {currency} = {inv["exchange_rate"]:g} EUR'),
            (L("Данъчна основа в EUR", "Tax base in EUR"), fmt_money(_to_eur(totals["base"], inv))),
            (L("ДДС в EUR", "VAT in EUR"), fmt_money(_to_eur(totals["vat"], inv))),
        ]
    percent = advance_percent(inv)
    if percent and percent < 100:
        sums.append((L(f"Авансово плащане {fmt_qty(percent)}%", f"Advance payment {fmt_qty(percent)}%"),
                     f'<b>{fmt_money(round(totals["total"] * percent / 100, 2))} {currency}</b>'))
    sums_html = ('<table cellspacing="0" cellpadding="3" align="right">' + "".join(
        f'<tr><td align="right">{k}:</td><td align="right" width="120">{v}</td></tr>'
        for k, v in sums) + "</table>")

    info = []
    if rate == 0:
        reason = vat_reason_text(inv, L.lang)
        if reason:
            info.append((L("Основание за неначисляване на ДДС", "VAT exemption"), reason))
    if L.lang == "bgen":
        info.append(("Словом", amount_in_words(totals["total"], currency, "bg")))
        info.append(("<i>In words</i>", amount_in_words(totals["total"], currency, "en")))
    else:
        info.append((L("Словом", "In words"),
                     amount_in_words(totals["total"], currency, L.lang)))
    method = PAYMENT_METHODS.get(inv["payment_method"] or "")
    if method:
        info.append((L("Начин на плащане", "Payment method"), L(*method)))
        if inv["payment_method"] == "bank" and cfg["iban"]:
            bank = L.pick(cfg["bank"], cfg["bank_en"], " / ")
            info.append(("IBAN", f'<b>{_e(cfg["iban"])}</b>'
                         + (f' &nbsp; BIC: <b>{_e(cfg["bic"])}</b>' if cfg["bic"] else "")
                         + (f"<br>{bank}" if bank else "")))
    advance = advance_terms(inv, totals["total"], currency, L)
    if advance:
        info.append((L("Условия на плащане", "Payment terms"), advance))
    if inv["notes"]:
        info.append((L("Забележка", "Notes"), _e(inv["notes"])))
    info_html = '<table cellspacing="0" cellpadding="2" width="100%">' + "".join(
        f'<tr><td valign="top" style="color:#555;" width="30%">{k}:</td><td>{v}</td></tr>'
        for k, v in info) + "</table>"

    notice = ""
    if doc_type == "proforma":
        notice = L("Проформата не е данъчен документ. Фактура се издава след плащане.",
                   "This proforma invoice is not a tax document. "
                   "The invoice will be issued upon payment.")
    issued_by = L.pick(cfg["issued_by"], cfg["issued_by_en"])
    signature = _signature(cfg, cfg.get("signature_on_invoices") == "1", copy=is_copy)
    # с печат подписите са в по-тясна колона вляво от него - по-къса линия
    dots = "." * (22 if signature else 31)
    left_w = 58 if signature else 50
    signatures = (
        '<table width="100%" cellspacing="0" cellpadding="2"><tr>'
        f'<td width="{left_w}%" valign="bottom">{L("Получател", "Received by")}: '
        # човекът, който получава: МОЛ на фирмата, а при физическо лице - самият купувач
        + (f'<b>{_e(inv["buyer_mol"] or inv["buyer_name"])}</b> '
           if (inv["buyer_mol"] or inv["buyer_name"]) else "")
        + f'{dots}</td>'
        f'<td width="{100 - left_w}%" align="right" valign="bottom">{L("Съставил", "Issued by")}: '
        # двуезично с печат колоната е тясна - името е на отделен ред
        + ("<br>" if signature and L.lang == "bgen" else "")
        + f'<b>{issued_by}</b> {"" if signature else "..............................."}</td></tr></table>'
    )
    if signature:
        # страницата е почти пълна - подписът/печатът е вдясно до данните за
        # плащане и подписите, долният му край е на реда на "Съставил"
        bottom = ('<table width="100%" cellspacing="0" cellpadding="0"><tr>'
                  f'<td width="80%" valign="top">{info_html}<br>{signatures}</td>'
                  f'<td width="20%" align="right" valign="bottom">{signature}</td></tr></table>')
    else:
        bottom = f"{info_html}<br><br>{signatures}"
    footer_lines = [x for x in (notice, _e(cfg.get("invoice_footer") or "")) if x]
    footer = (f'<p style="font-size:7pt; color:#777;">{"<br>".join(footer_lines)}</p>'
              if footer_lines else "")

    return (f"{head}<br>{dates_html}<br>{parties}<br>{items}<br>{sums_html}"
            f'<br clear="all"><br>{bottom}{footer}')


def invoice_copies_html(inv, lines, cfg) -> str:
    L = Lang(inv["language"])
    if inv["doc_type"] == "proforma":
        return invoice_html(inv, lines, cfg)
    try:
        copies = max(1, int(cfg.get("copies") or 2))
    except ValueError:
        copies = 2
    labels = [L("ОРИГИНАЛ", "ORIGINAL")] + [L("КОПИЕ", "COPY")] * (copies - 1)
    if inv["status"] == "cancelled":
        labels = [f'<span style="color:#c62828;"><b>{L("АНУЛИРАНА", "CANCELLED")}</b></span>']
    # оригиналът е с печат и подпис, копията - само с подпис
    return _page_break([invoice_html(inv, lines, cfg, label, is_copy=i > 0)
                        for i, label in enumerate(labels)])


# ---------- Commercial Invoice ----------

def commercial_html(inv, lines, cfg: dict, mirrors=()) -> str:
    currency = inv["currency"] or "EUR"
    # приспаднатият аванс не намалява митническата стойност на стоката
    lines = [l for l in lines if (l["unit_price"] or 0) >= 0]
    totals = models.invoice_totals(inv, lines)
    title = "COMMERCIAL INVOICE"
    exporter = _exporter_block(cfg)
    consignee_addr = inv["ship_to"] or buyer_address_text(inv)
    consignee = _party_block("CONSIGNEE / BUYER", [
        ("Name", _e(inv["buyer_name"])),
        ("Address", _e(consignee_addr)),
        ("Company ID", _e(inv["buyer_eik"])),
        ("VAT No", _e(inv["buyer_vat"])),
        ("EORI No", ""),
        ("Contact person", _e(inv["buyer_mol"])),
        ("Phone / e-mail", contact_html(inv["buyer_contact"])),
    ])
    if inv["ship_to"]:
        consignee += "<br>" + _party_block("BILL TO", [
            ("Address", _e(buyer_address_text(inv))),
        ])

    # огледало на клиента, върнато след рефигуриране, не е с български
    # произход - тогава произходът е по редове (колона Origin)
    returned = any(full_description(l, mirrors, cfg)[1].startswith(RETURNED_PREFIX_EN)
                   for l in lines)
    origins = {(l["origin"] or "").strip() for l in lines}
    origin_text = "Bulgaria (EU)" if not returned and origins <= {"BG", ""} else "See items"
    ref = inv["number"]
    details = [
        ("Invoice No", _e(ref)),
        ("Date", fmt_date(inv["issue_date"])),
        *([("Buyer's PO No", _e(client_po(inv)))] if client_po(inv) else []),
        ("Country of origin", origin_text),
        ("Country of destination", _e(inv["buyer_country"])),
        ("Incoterms® 2020", _e(" ".join(x for x in (inv["incoterms"], inv["incoterms_place"]) if x))),
        ("Transport / carrier", _e(inv["transport"])),
        ("Tracking / AWB No", _e(inv["tracking"])),
        ("Number of packages", _e(inv["packages"] or "")),
        ("Gross weight", f'{inv["gross_kg"]:g} kg' if inv["gross_kg"] else ""),
        ("Net weight", f'{inv["net_kg"]:g} kg' if inv["net_kg"] else ""),
        ("Dimensions", _e(inv["dimensions"])),
        ("Reason for export", _e(inv["export_reason"] or EXPORT_REASONS[0])),
        ("Currency", currency),
    ]
    half = (len(details) + 1) // 2
    det_rows = ""
    for left, right in zip(details[:half], details[half:] + [("", "")]):
        det_rows += (f'<tr><td style="color:#555;">{left[0]}:</td><td><b>{left[1]}</b></td>'
                     f'<td style="color:#555;">{right[0] + ":" if right[0] else ""}</td>'
                     f'<td><b>{right[1]}</b></td></tr>')
    det_html = f'<table width="100%" cellspacing="0" cellpadding="2">{det_rows}</table>'

    th = f'bgcolor="{SHADE}" style="border:1px solid {BORDER};"'
    td = f'style="border:1px solid {BORDER};"'
    rows_html = (
        f'<tr><th {th} width="4%">#</th><th {th} align="left">Full description of goods</th>'
        f'<th {th} width="11%">HS code</th><th {th} width="7%">Origin</th>'
        f'<th {th} width="6%">Qty</th><th {th} width="7%">Unit</th>'
        f'<th {th} width="12%">Unit value</th><th {th} width="13%">Total value</th></tr>'
    )
    total_qty = 0
    for i, line in enumerate(lines, start=1):
        amount = (line["qty"] or 0) * (line["unit_price"] or 0)
        total_qty += line["qty"] or 0
        # пълното описание, както го изисква HS кодът (във фактурата може да е краткото)
        desc_bg, desc_en = full_description(line, mirrors, cfg)
        rows_html += (
            f'<tr><td {td} align="center">{i}</td>'
            f'<td {td}>{_e(desc_en or desc_bg)}</td>'
            f'<td {td} align="center">{_e(line["hs_code"])}</td>'
            f'<td {td} align="center">{_e(line["origin"])}</td>'
            f'<td {td} align="right">{fmt_qty(line["qty"])}</td>'
            f'<td {td} align="center">{_e("pcs" if desc_en.startswith(RETURNED_PREFIX_EN) else unit_text(line["unit"], "en"))}</td>'
            f'<td {td} align="right">{fmt_money(line["unit_price"])}</td>'
            f'<td {td} align="right">{fmt_money(amount)}</td></tr>'
        )
    rows_html += (
        f'<tr><td {td} colspan="4" align="right"><b>Total</b></td>'
        f'<td {td} align="right"><b>{fmt_qty(total_qty)}</b></td><td {td}></td><td {td}></td>'
        f'<td {td} align="right"><b>{fmt_money(totals["base"])}</b></td></tr>'
    )
    items = (f'<table width="100%" cellspacing="0" cellpadding="4" '
             f'style="border-collapse:collapse;">{rows_html}</table>')
    # стойност -> ДДС -> общо под таблицата вдясно, както във фактурата
    sums = [("Total value", fmt_money(totals["base"])),
            (f'VAT {fmt_qty(inv["vat_rate"] or 0)}%', fmt_money(totals["vat"])),
            ("<b>Total amount</b>", f'<b>{fmt_money(totals["total"])} {currency}</b>')]
    items += ('<br><table cellspacing="0" cellpadding="3" align="right">' + "".join(
        f'<tr><td align="right">{k}:</td><td align="right" width="120">{v}</td></tr>'
        for k, v in sums) + '</table><br clear="all">')

    extra = (f'<p><b>Total value in words:</b> '
              f'{amount_in_words(totals["total"], currency, "en")}</p>')
    if inv["vat_reason"] and not totals["vat"]:
        extra += f'<p><b>VAT:</b> {vat_reason_text(inv, "en")}</p>'
    if inv["notes"]:
        extra += f'<p><b>Notes:</b> {_e(inv["notes"])}</p>'
    signer = cfg["issued_by_en"] or cfg["issued_by"]
    signature = _signature(cfg)
    # подписът/печатът е вдясно от декларацията и подписите, долният му край
    # е на реда на "Signature / stamp"; без картинка - празни редове за подпис
    declaration = (
        # плътно след данните отгоре, а под текста - място за подпис и печат
        '<p style="margin-top:4px;">I hereby certify that the information '
        "on this invoice is true and correct and that the contents of this shipment are as "
        f'stated above.{"" if signature else "<br><br><br>"}</p>'
        f'<table width="100%" cellspacing="0" cellpadding="3"><tr>'
        f'<td valign="bottom">Name: <b>{_e(signer)}</b></td>'
        f'<td valign="bottom">Place / date: <b>{_e(", ".join(x for x in (cfg["place_of_issue_en"] or cfg["city_en"] or cfg["city"], fmt_date(inv["issue_date"])) if x))}</b></td>'
        f'<td align="right" valign="bottom">Signature / stamp{"" if signature else ": ..............................."}</td>'
        "</tr></table>"
    )
    if signature:
        declaration = ('<table width="100%" cellspacing="0" cellpadding="0"><tr>'
                       f'<td width="80%" valign="bottom">{extra}{declaration}</td>'
                       f'<td width="20%" align="right" valign="bottom">{signature}</td></tr></table>')
        extra = ""  # вече е в колоната до печата
    head = (
        '<table width="100%" cellspacing="0" cellpadding="0"><tr>'
        f'<td valign="top">{_logo(cfg)}</td>'
        f'<td align="right" valign="top"><div style="font-size:18pt; color:#1f3b5a;">'
        f'<b>{title}</b></div><div style="font-size:11pt;">No <b>{_e(ref)}</b></div></td>'
        "</tr></table>"
    )
    parties = ('<table width="100%" cellspacing="0" cellpadding="0"><tr>'
               f'<td width="49%" valign="top">{exporter}</td><td width="2%"></td>'
               f'<td width="49%" valign="top">{consignee}</td></tr></table>')
    # декларацията за произход НЕ е в CI - тя е отделен документ (origin_declaration_html)
    return f"{head}<br>{parties}<br>{det_html}<br>{items}{extra}{declaration}"


# ---------- декларация за преференциален произход ----------

def _exporter_block(cfg) -> str:
    return _party_block("EXPORTER / SHIPPER", [
        ("Name", _e(cfg["company_name_en"] or cfg["company_name"])),
        ("Address", _e(_exporter_address(cfg))),
        ("Company ID", _e(cfg["eik"])),
        ("VAT No", _e(cfg["vat_number"])),
        ("EORI No", _e(cfg["eori"])),
        ("Contact person", _e(cfg["mol_en"] or cfg["mol"])),
        ("Phone / e-mail", contact_html(" / ".join(x for x in (cfg["phone"], cfg["email"]) if x))),
    ])


def _exporter_address(cfg) -> str:
    return ", ".join(x for x in (
        cfg["address_en"] or cfg["address"], cfg["city_en"] or cfg["city"],
        cfg["country_en"] or "Bulgaria") if x)


def origin_block_html(inv, cfg) -> str:
    """Декларацията за произход според споразумението (app/origin.py):
    предписаният текст, място и дата, име и - където се изисква - място за
    саморъчен подпис. Подписът НЕ се слага като картинка: по споразуменията
    ЕС-Корея и PEM той трябва да е оригинален, на ръка."""
    code = origin.effective_code(inv)
    text = (inv["origin_declaration"] or "").strip()
    if code not in origin.DECLARATION_CODES or not text:
        return ""
    a = origin.agreement(code)
    title = a["title"] + (f' &ndash; {_e(a["agreement"])}' if a.get("agreement") else "")
    body = f'<p style="margin:4px 0;">{_e(text)}</p>'
    if a.get("criteria"):
        crit = (inv["origin_criteria"] if "origin_criteria" in inv.keys() else "") or ""
        body += f'<p style="margin:4px 0;">(Origin criteria used: <b>{_e(crit)}</b>)</p>'
    place = cfg["place_of_issue_en"] or cfg["city_en"] or cfg["city"]
    if not a.get("signature") and not origin.exporter_number(code, cfg):
        # без номер на износителя (до 6000 EUR) износителят се посочва с пълния адрес
        place = _exporter_address(cfg)
    rows = [("Place and date", ", ".join(x for x in (place, fmt_date(inv["issue_date"])) if x))]
    if a.get("signature"):
        signer = cfg["issued_by_en"] or cfg["mol_en"] or cfg["issued_by"] or cfg["mol"]
        rows.append((a["name_label"], _e((signer or "").upper())))
        rows.append(("Signature of the exporter<br>(original, in ink)",
                     "<br><br>.............................................."))
    else:
        rows.append((a["name_label"], _e(cfg["company_name_en"] or cfg["company_name"])))
    rows_html = "".join(
        f'<tr><td style="color:#555;" width="32%" valign="bottom">{k}:</td>'
        f'<td valign="bottom"><b>{v}</b></td></tr>' for k, v in rows)
    return (f'<table width="100%" cellspacing="0" cellpadding="4" '
            f'style="border:1px solid {BORDER};">'
            f'<tr><td colspan="2" bgcolor="{SHADE}"><b>{title}</b></td></tr>'
            f'<tr><td colspan="2">{body}</td></tr>{rows_html}</table>')


def serial_label(number) -> str:
    """Номер на заготовката като сериен номер на огледалото: 2624 -> AR2624."""
    n = str(number or "").strip()
    return f"AR{n}" if n.isdigit() else n


def line_serials(line, mirrors, cfg) -> list:
    """Серийните номера на огледалата в реда: по mirror_id, а за събран ред
    (няколко еднакви огледала) - огледалата със същото описание."""
    live = [m for m in mirrors if m["status"] != "cancelled"]
    mirror_id = line["mirror_id"] if "mirror_id" in line.keys() else None
    if mirror_id is not None:
        found = [m for m in live if m["id"] == mirror_id]
    else:
        key = price_key(line["description"])
        if not key:
            return []
        found = []
        for m in live:
            refigure = (line["description"] or "").startswith(REFIGURE_PREFIX_BG)
            ml = refigure_line(m, cfg) if refigure else mirror_line(m, cfg)
            if price_key(ml["description"]) == key:
                found.append(m)
    return [serial_label(m["blank_number"]) for m in found if m["blank_number"]]


_ORIGIN_BUYER_KEYS = ("buyer_name", "buyer_address", "buyer_city", "buyer_country",
                      "buyer_vat", "buyer_eik", "buyer_mol", "buyer_contact", "ship_to")


def _origin_buyer(inv) -> dict:
    """Данните за купувача в декларацията за произход: от документа, а
    празните полета (стари фактури, документ от поръчката) - от картона на
    клиента."""
    keys = inv.keys()
    buyer = {k: ((inv[k] if k in keys else "") or "") for k in _ORIGIN_BUYER_KEYS}
    client_id = inv["client_id"] if "client_id" in keys else None
    if client_id is None and "order_id" in keys and inv["order_id"] is not None:
        order = models.get_order(inv["order_id"])[0]
        client_id = order["client_id"] if order else None
    client = models.get_client(client_id) if client_id is not None else None
    if not client:
        return buyer
    c = {k: (client[k] or "") for k in client.keys()}
    city = " ".join(x for x in (c.get("postcode", ""), c.get("city", "")) if x)
    contact = "\n".join(x for x in (c.get("email", ""), c.get("phone", "")) if x) \
        or c.get("contact", "")
    fallback = {
        "buyer_name": " ".join(c.get("name", "").split()),
        "buyer_address": c.get("address", ""), "buyer_city": city,
        "buyer_country": c.get("country", ""), "buyer_vat": c.get("vat_number", ""),
        "buyer_eik": c.get("eik", ""), "buyer_mol": c.get("mol", ""),
        "buyer_contact": contact,
    }
    # адресът (улица + град) се взема заедно, за да не се смесят двата източника
    if not buyer["buyer_address"].strip() and not buyer["buyer_city"].strip():
        buyer["buyer_address"], buyer["buyer_city"] = fallback["buyer_address"], city
    for k, v in fallback.items():
        if k not in ("buyer_address", "buyer_city") and not str(buyer[k]).strip():
            buyer[k] = v
    return buyer


def origin_declaration_html(inv, lines, cfg: dict, mirrors=()) -> str:
    """Самостоятелен документ с декларацията за произход: описва стоките
    достатъчно подробно (описание, HS код, количество, стойност) и сочи
    фактурата, към която е - валиден като „друг търговски документ“."""
    code = origin.effective_code(inv)
    a = origin.agreement(code)
    currency = inv["currency"] or "EUR"
    lines = [l for l in lines if (l["unit_price"] or 0) >= 0]
    totals = models.invoice_totals(inv, lines)
    doc_name = DOC_TYPES.get(inv["doc_type"], ("", "Invoice"))[1]
    # документ без фактура (направен направо от поръчката) сочи поръчката
    if inv["number"]:
        ref = f'{doc_name} No <b>{_e(inv["number"])}</b> of {fmt_date(inv["issue_date"])}'
        commercial_doc = f'{doc_name} No {_e(inv["number"])} of {fmt_date(inv["issue_date"])}'
    else:
        ref = f'Order No <b>{_e(inv["order_number"])}</b>'
        commercial_doc = ""
    head = (
        '<table width="100%" cellspacing="0" cellpadding="0"><tr>'
        f'<td valign="top">{_logo(cfg)}</td>'
        f'<td align="right" valign="top"><div style="font-size:16pt; color:#1f3b5a;">'
        f'<b>{a.get("title", "ORIGIN DECLARATION")}</b></div>'
        f'<div style="font-size:10pt;">to {ref}</div></td>'
        "</tr></table>"
    )
    buyer = _origin_buyer(inv)
    consignee = _party_block("CONSIGNEE / BUYER", [
        ("Name", _e(buyer["buyer_name"])),
        ("Address", _e(buyer["ship_to"] or buyer_address_text(buyer))),
        ("Company ID", _e(buyer["buyer_eik"])),
        ("VAT No", _e(buyer["buyer_vat"])),
        ("Contact person", _e(buyer["buyer_mol"])),
        ("Phone / e-mail", contact_html(buyer["buyer_contact"])),
    ])
    if buyer["ship_to"]:
        consignee += "<br>" + _party_block("BILL TO", [
            ("Address", _e(buyer_address_text(buyer))),
        ])
    parties = ('<table width="100%" cellspacing="0" cellpadding="0"><tr>'
               f'<td width="49%" valign="top">{_exporter_block(cfg)}</td><td width="2%"></td>'
               f'<td width="49%" valign="top">{consignee}</td></tr></table>')
    details = [
        ("Commercial document", commercial_doc),
        ("Buyer's PO No", _e(client_po(inv))),
        ("Country of destination", _e(buyer["buyer_country"])),
        ("Agreement", _e(a.get("agreement") or "")),
    ]
    det_html = '<table cellspacing="0" cellpadding="2">' + "".join(
        f'<tr><td style="color:#555;">{k}:</td><td><b>{v}</b></td></tr>' for k, v in details if v
    ) + "</table>"
    th = f'bgcolor="{SHADE}" style="border:1px solid {BORDER};"'
    td = f'style="border:1px solid {BORDER};"'
    rows_html = (
        f'<tr><th {th} width="4%">#</th><th {th} align="left">Description of goods</th>'
        f'<th {th} width="12%">HS code</th><th {th} width="8%">Origin</th>'
        f'<th {th} width="7%">Qty</th><th {th} width="14%">Value ({currency})</th></tr>'
    )
    for i, line in enumerate(lines, start=1):
        desc_bg, desc_en = full_description(line, mirrors, cfg)
        line_origin = (line["origin"] or "").strip()
        if line_origin == "BG":
            # непреференциален произход - държавата (за САЩ не важи „EU“)
            line_origin = "Bulgaria" if code == "np" else "EU (BG)"
        serials = line_serials(line, mirrors, cfg)
        desc = _e(desc_en or desc_bg)
        if serials:
            desc += f'<br>Serial No: <b>{_e(", ".join(serials))}</b>'
        rows_html += (
            f'<tr><td {td} align="center">{i}</td><td {td}>{desc}</td>'
            f'<td {td} align="center">{_e(line["hs_code"])}</td>'
            f'<td {td} align="center">{_e(line_origin)}</td>'
            f'<td {td} align="right">{fmt_qty(line["qty"])}</td>'
            f'<td {td} align="right">{fmt_money((line["qty"] or 0) * (line["unit_price"] or 0))}</td></tr>'
        )
    rows_html += (f'<tr><td {td} colspan="5" align="right"><b>Total</b></td>'
                  f'<td {td} align="right"><b>{fmt_money(totals["base"])}</b></td></tr>')
    items = (f'<table width="100%" cellspacing="0" cellpadding="4" '
             f'style="border-collapse:collapse;">{rows_html}</table>')
    block = origin_block_html(inv, cfg)
    return f"{head}<br>{parties}<br>{det_html}<br>{items}<br><br>{block}"


def order_origin_source(order_id: int) -> tuple:
    """Данните за декларация за произход направо от поръчката, без фактура:
    (документ като dict, редове, огледала). Редовете са огледалата с пълното
    митническо описание, HS кода и произхода; цените - от поръчката
    (потвърждение/проформа/фактура), без транспорта."""
    order, mirrors = models.get_order(order_id)
    cfg = models.get_settings()
    client = models.get_client(order["client_id"])
    refigure = order["order_type"] == "refigure"
    prices = models.order_prices(order_id)
    lines = apply_prices(mirror_lines(mirrors, cfg, customs=True, refigure=refigure),
                         prices, extras=False)
    city = " ".join(x for x in (client["postcode"], client["city"]) if x)
    inv = {
        "id": None, "doc_type": "", "number": "", "order_id": order_id,
        "client_id": order["client_id"],
        "order_number": order["order_number"] or "",
        "client_po": order["client_po"] or "",
        "issue_date": date.today().isoformat(),
        "buyer_name": " ".join((client["name"] or "").split()),
        "buyer_address": client["address"] or "", "buyer_city": city,
        "buyer_country": client["country"] or "", "buyer_vat": client["vat_number"] or "",
        "ship_to": "",
        "currency": (prices or {}).get("currency") or cfg.get("default_currency") or "EUR",
        "exchange_rate": 0, "vat_rate": 0,
        "origin_agreement": "", "origin_declaration": "", "origin_criteria": "",
    }
    return inv, lines, mirrors


def save_origin_pdf(inv, lines, mirrors=(), path: str = "") -> str:
    """Декларация за произход PDF от готови данни (фактура или поръчка)."""
    cfg = models.get_settings()
    html = origin_declaration_html(inv, lines, cfg, mirrors)
    if not path:
        ref = inv["number"] or f'Order{inv["order_number"]}'
        name = safe_filename(f'OriginDeclaration_{ref}_{inv["buyer_name"]}') + ".pdf"
        path = os.path.join(settings.pdf_dir(), name)
    return render_pdf(html, path)


# ---------- потвърждение на поръчка (Order confirmation) ----------

TRANSPORT_LINE = {"description": "Транспорт и застраховка",
                  "description_en": "Shipping and insurance"}


def order_confirmation_data(order_id: int, lang: str = "") -> dict:
    """Начални данни на потвърждението - те се показват в диалога за
    редакция преди PDF. Еднаквите огледала са един ред с бройка; ако към
    поръчката има проформа/фактура, редовете и цените са от нея."""
    order, mirrors = models.get_order(order_id)
    cfg = models.get_settings()
    client = models.get_client(order["client_id"])
    refigure = order["order_type"] == "refigure"
    country = client["country"] or ""
    tail = ", ".join(x for x in (" ".join(x for x in (client["postcode"], client["city"]) if x),
                                 country) if x)
    address = "\n".join(x for x in ((client["address"] or "").strip(), tail) if x)
    contact = "\n".join(x for x in (client["email"], client["phone"]) if x) or (client["contact"] or "")

    regime = suggest_vat_regime(country, client["vat_number"], service=refigure)
    rate = VAT_REGIMES[regime][1]
    currency = cfg.get("default_currency") or "EUR"
    advance = 0
    # цените са общи за потвърждението, проформата и фактурата
    prices = models.order_prices(order_id)
    generated = mirror_lines(mirrors, cfg, customs=False, refigure=refigure)
    if prices:
        regime = prices["vat_regime"] or regime
        rate = prices["vat_rate"] or 0
        currency = prices["currency"] or currency
        advance = prices["advance_percent"] or 0
        generated = apply_prices(generated, prices)
    lines = [{"description": l["description"], "description_en": l["description_en"],
              "qty": l["qty"] or 0, "unit_price": l["unit_price"] or 0} for l in generated]
    if not any(l["description"].startswith("Транспорт") for l in lines):
        lines.append({**TRANSPORT_LINE, "qty": 1, "unit_price": 0})
    return {
        "order_id": order_id,
        "lang": lang or suggest_language(country),
        "order_number": order["order_number"] or "",
        "client_po": order["client_po"] or "",
        "order_date": fmt_date(order["order_date"]),
        "confirm_date": date.today().strftime("%d.%m.%Y"),
        "deadline": fmt_date(order["deadline_date"]),
        "buyer_name": " ".join((client["name"] or "").split()),
        "buyer_address": address,
        "buyer_eik": client["eik"] or "",
        "buyer_vat": client["vat_number"] or "",
        "buyer_mol": client["mol"] or "",
        "buyer_contact": contact,
        "currency": currency,
        "vat_regime": regime,
        "vat_rate": rate,
        "advance_percent": advance,
        "lines": lines,
        "notes": order["notes"] or "",
    }


def order_confirmation_html(data: dict, cfg: dict) -> str:
    L = Lang(data["lang"])
    lang = L.lang
    seller_name = L.pick(cfg["company_name"], cfg["company_name_en"])
    head = (
        '<table width="100%" cellspacing="0" cellpadding="0"><tr>'
        f'<td width="45%" valign="top">{_logo(cfg)}'
        f'<div style="font-size:13pt;"><b>{seller_name}</b></div></td>'
        '<td width="55%" align="right" valign="top">'
        f'<div style="font-size:14pt; color:#1f3b5a;"><b>'
        f'{L("ПОТВЪРЖДЕНИЕ НА ПОРЪЧКА", "ORDER CONFIRMATION").upper()}</b></div>'
        f'<div style="font-size:12pt;">{L("Поръчка №", "Order No")} <b>{_e(data["order_number"])}</b></div>'
        '</td></tr></table>'
    )
    dates = [(L("Дата на поръчката", "Order date"), _e(data["order_date"])),
             (L("Дата на потвърждение", "Confirmation date"), _e(data["confirm_date"]))]
    if data.get("client_po"):
        dates.insert(0, (L("Ваша поръчка (PO) №", "Your PO No"), _e(data["client_po"])))
    if data["deadline"]:
        dates.append((L("Срок за изпълнение", "Estimated completion"), _e(data["deadline"])))
    dates_html = '<table cellspacing="0" cellpadding="2">' + "".join(
        f'<tr><td style="color:#555;">{k}:</td><td><b>{v}</b></td></tr>' for k, v in dates
    ) + "</table>"

    buyer = _party_block(L("КЛИЕНТ", "CUSTOMER"), [
        (L("Име", "Name"), _e(data["buyer_name"])),
        (L("Адрес", "Address"), _e(data["buyer_address"])),
        (L("ЕИК / ID №", "Company ID"), _e(data["buyer_eik"])),
        (L("ДДС №", "VAT No"), _e(data["buyer_vat"])),
        (L("МОЛ", "Represented by"), _e(data["buyer_mol"])),
        (L("Тел. / e-mail", "Phone / e-mail"), contact_html(data["buyer_contact"])),
    ])
    seller = _party_block(L("ДОСТАВЧИК", "SUPPLIER"), [
        (L("Име", "Name"), seller_name),
        (L("Адрес", "Address"), L.pick(
            _e(", ".join(x for x in (cfg["address"], cfg["city"], cfg["country"]) if x)),
            _e(", ".join(x for x in (cfg["address_en"] or cfg["address"],
                                     cfg["city_en"] or cfg["city"],
                                     cfg["country_en"] or cfg["country"]) if x)))),
        (L("ЕИК", "Company ID"), _e(cfg["eik"])),
        (L("ДДС №", "VAT No"), _e(cfg["vat_number"])),
        (L("МОЛ", "Represented by"), L.pick(cfg["mol"], cfg["mol_en"])),
        (L("Тел. / e-mail", "Phone / e-mail"), contact_html(" / ".join(
            x for x in (cfg["phone"], cfg["email"]) if x))),
    ])
    parties = ('<table width="100%" cellspacing="0" cellpadding="0"><tr>'
               f'<td width="49%" valign="top">{buyer}</td><td width="2%"></td>'
               f'<td width="49%" valign="top">{seller}</td></tr></table>')

    currency = data["currency"] or "EUR"
    lines = [l for l in data["lines"]
             if (l["description"] or l["description_en"]) or l["unit_price"]]
    th = f'bgcolor="{SHADE}" style="border:1px solid {BORDER};"'
    td = f'style="border:1px solid {BORDER};"'
    num = f'{td} align="right"'
    rows = (f'<tr><th {th} width="5%">№</th>'
            f'<th {th} align="left">{L.pick("Описание", "Description")}</th>'
            f'<th {th} width="8%">{L("К-во", "Qty")}</th>'
            f'<th {th} width="14%">{L("Ед. цена", "Unit price")}</th>'
            f'<th {th} width="14%">{L("Стойност", "Amount")}</th></tr>')
    for i, l in enumerate(lines, start=1):
        amount = (l["qty"] or 0) * (l["unit_price"] or 0)
        desc = L.pick(_e(l["description"]), _e(l["description_en"]))
        rows += (f'<tr><td {td} align="center">{i}</td><td {td}>{desc}</td>'
                 f'<td {td} align="center">{fmt_qty(l["qty"])}</td>'
                 f'<td {num}>{fmt_money(l["unit_price"])}</td>'
                 f'<td {num}>{fmt_money(amount)}</td></tr>')
    items = (f'<table width="100%" cellspacing="0" cellpadding="4" '
             f'style="border-collapse:collapse;">{rows}</table>')

    base = round(sum((l["qty"] or 0) * (l["unit_price"] or 0) for l in lines), 2)
    rate = data["vat_rate"] or 0
    vat = round(base * rate / 100, 2)
    total = round(base + vat, 2)
    sums = [(L("Данъчна основа", "Tax base"), fmt_money(base)),
            (L(f"ДДС {fmt_qty(rate)}%", f"VAT {fmt_qty(rate)}%"), fmt_money(vat)),
            (f'<b>{L("Обща сума", "Total amount")}</b>', f'<b>{fmt_money(total)} {currency}</b>')]
    sums_html = '<br><table cellspacing="0" cellpadding="3" align="right">' + "".join(
        f'<tr><td align="right">{k}:</td><td align="right" width="120">{v}</td></tr>'
        for k, v in sums) + '</table><br clear="all">'

    info = []
    regime = VAT_REGIMES.get(data["vat_regime"] or "")
    if rate == 0 and regime and regime[2]:
        reason_inv = {"vat_reason": regime[2], "vat_regime": data["vat_regime"]}
        info.append((L("Основание за неначисляване на ДДС", "VAT exemption"),
                     vat_reason_text(reason_inv, lang)))
    if data["advance_percent"]:
        advance = advance_terms({"doc_type": "proforma", "advance_percent": data["advance_percent"]},
                                total, currency, L)
        info.append((L("Условия на плащане", "Payment terms"), advance))
    if data["notes"]:
        info.append((L("Забележка", "Notes"), _e(data["notes"])))
    info_html = ('<table cellspacing="0" cellpadding="2" width="100%">' + "".join(
        f'<tr><td valign="top" style="color:#555;" width="30%">{k}:</td><td>{v}</td></tr>'
        for k, v in info) + "</table>") if info else ""

    thanks = L.pick("Благодарим Ви за поръчката! С настоящото потвърждаваме приемането ѝ.",
                    "Thank you for your order! We hereby confirm that it has been accepted.")
    signature = _signature(cfg)
    issued_by = L.pick(cfg["issued_by"], cfg["issued_by_en"])
    sign_html = (
        '<table width="100%" cellspacing="0" cellpadding="0"><tr>'
        f'<td width="80%" valign="bottom">{L("Съставил", "Issued by")}: '
        f'<b>{issued_by}</b> {"" if signature else "..............................."}</td>'
        f'<td width="20%" align="right" valign="bottom">{signature}</td></tr></table>')
    return (f"{head}<br>{dates_html}<br>{parties}<br>"
            f'<p style="margin-top:6px;">{thanks}</p>{items}{sums_html}'
            f"<br>{info_html}<br>{sign_html}")


def save_order_confirmation_pdf(data: dict, path: str = "") -> str:
    cfg = models.get_settings()
    html = order_confirmation_html(data, cfg)
    if not path:
        name = safe_filename(f'OrderConfirmation_{data["order_number"]}_{data["buyer_name"]}') + ".pdf"
        path = os.path.join(settings.pdf_dir(), name)
    return render_pdf(html, path)


# ---------- запис на документ ----------

def save_invoice_pdf(invoice_id: int, kind: str = "invoice", path: str = "") -> str:
    inv, lines = models.get_invoice(invoice_id)
    cfg = models.get_settings()
    if kind in ("commercial", "origin"):
        mirrors = models.get_order(inv["order_id"])[1] if inv["order_id"] is not None else []
        if kind == "origin":
            html = origin_declaration_html(inv, lines, cfg, mirrors)
            prefix = "OriginDeclaration"
        else:
            html = commercial_html(inv, lines, cfg, mirrors)
            prefix = "CommercialInvoice"
    else:
        html = invoice_copies_html(inv, lines, cfg)
        prefix = {"invoice": "Faktura", "proforma": "Proforma", "credit_note": "KreditnoIzvestie",
                  "debit_note": "DebitnoIzvestie", "commercial": "CommercialInvoice"}[inv["doc_type"]]
    if not path:
        name = safe_filename(f'{prefix}_{inv["number"]}_{inv["buyer_name"]}') + ".pdf"
        path = os.path.join(settings.pdf_dir(), name)
    return render_pdf(html, path)


# ---------- справки ----------

def _report_head(title: str, date_from: str, date_to: str, cfg) -> str:
    return (f'<div style="font-size:14pt;"><b>{escape(title)}</b></div>'
            f'<div style="color:#555;">Период: {fmt_date(date_from)} – {fmt_date(date_to)}'
            f' &nbsp; | &nbsp; {escape(cfg.get("company_name") or "")}'
            f' &nbsp; | &nbsp; изготвена на {date.today().strftime("%d.%m.%Y")}</div><br>')


def _parse_amount(text) -> float | None:
    m = re.search(r"-?\d[\d\s]*(?:[.,]\d+)?", str(text or ""))
    if not m:
        return None
    try:
        return float(m.group().replace(" ", "").replace(",", "."))
    except ValueError:
        return None


def orders_report_html(date_from: str, date_to: str, by: str = "order_date") -> str:
    cfg = models.get_settings()
    orders = sorted(models.list_orders_in_period(date_from, date_to, by),
                    key=lambda o: o["order"][by] or "")
    th = f'bgcolor="{SHADE}" style="border:1px solid {BORDER};"'
    td = f'style="border:1px solid {BORDER};"'
    rows = (f"<tr><th {th}>№</th><th {th}>Дата на заявка</th><th {th}>Клиент</th>"
            f"<th {th}>Държава</th><th {th} align='left'>Огледала (статус)</th>"
            f"<th {th}>Краен срок</th><th {th}>Фактура</th><th {th}>Сума</th>"
            f"<th {th}>Плащане</th></tr>")
    n_mirrors = 0
    total = 0.0
    for entry in orders:
        o = entry["order"]
        mirrors = entry["mirrors"]
        n_mirrors += len(mirrors)
        groups = {}
        for m in mirrors:
            if m["diameter_mm"] is None:
                continue
            label = (f'Ø{m["diameter_mm"]:g}' + (f'×{m["thickness_mm"]:g}' if m["thickness_mm"] else "")
                     + f' – {STATUS_LABELS.get(m["status"], m["status"])}')
            groups[label] = groups.get(label, 0) + 1
        mirror_text = "<br>".join(f"{n}× {label}" if n > 1 else label
                                  for label, n in groups.items())
        amount = _parse_amount(o["invoice_amount"])
        if amount and "%" not in str(o["invoice_amount"]):
            total += amount
        rows += (
            f'<tr><td {td}>{_e(o["order_number"])}</td><td {td}>{fmt_date(o["order_date"])}</td>'
            f'<td {td}>{_e(o["client_name"])}</td><td {td}>{_e(o["client_country"])}</td>'
            f'<td {td}>{mirror_text}</td><td {td}>{fmt_date(o["deadline_date"])}</td>'
            f'<td {td}>{_e(o["invoice_number"])}</td>'
            f'<td {td} align="right">{_e(o["invoice_amount"])}</td>'
            f'<td {td}>{_e(o["payment_status"])}</td></tr>'
        )
    label = "краен срок" if by == "deadline_date" else "дата на заявка"
    summary = (f"<p>Поръчки: <b>{len(orders)}</b> &nbsp; Огледала: <b>{n_mirrors}</b>"
               f" &nbsp; Сума по фактури (числови стойности): <b>{fmt_money(total)}</b></p>")
    return (_report_head(f"Справка за поръчки (по {label})", date_from, date_to, cfg)
            + f'<table width="100%" cellspacing="0" cellpadding="3" '
              f'style="border-collapse:collapse;">{rows}</table>' + summary)


SALES_DOC_TYPES = ["invoice", "credit_note", "debit_note"]


def sales_rows(date_from: str, date_to: str):
    """Редове за дневник на продажбите в EUR; кредитните известия са с минус,
    анулираните - с нулеви суми."""
    result = []
    for entry in sorted(models.list_invoices(date_from, date_to, SALES_DOC_TYPES),
                        key=lambda e: (e["invoice"]["issue_date"] or "", e["invoice"]["number"])):
        inv = entry["invoice"]
        sign = -1 if inv["doc_type"] == "credit_note" else 1
        cancelled = inv["status"] == "cancelled"
        k = 0 if cancelled else sign
        result.append({
            "number": inv["number"],
            "type": DOC_TYPES[inv["doc_type"]][0] + (" (анулирана)" if cancelled else ""),
            "date": fmt_date(inv["issue_date"]),
            "client": inv["buyer_name"] or "",
            "country": inv["buyer_country"] or "",
            "vat_no": inv["buyer_vat"] or "",
            "regime": VAT_REGIMES.get(inv["vat_regime"] or "", ("",))[0],
            "currency": inv["currency"] or "EUR",
            "total_cur": k * entry["total"],
            "base_eur": k * _to_eur(entry["base"], inv),
            "vat_eur": k * _to_eur(entry["vat"], inv),
            "total_eur": k * _to_eur(entry["total"], inv),
            "paid": entry["paid"],
            "regime_code": inv["vat_regime"] or "",
        })
    return result


def sales_report_html(date_from: str, date_to: str) -> str:
    cfg = models.get_settings()
    data = sales_rows(date_from, date_to)
    th = f'bgcolor="{SHADE}" style="border:1px solid {BORDER};"'
    td = f'style="border:1px solid {BORDER};"'
    rows = (f"<tr><th {th}>Документ №</th><th {th}>Вид</th><th {th}>Дата</th>"
            f"<th {th}>Клиент</th><th {th}>Държава</th><th {th}>ДДС № на клиента</th>"
            f"<th {th}>Режим</th><th {th}>Основа EUR</th><th {th}>ДДС EUR</th>"
            f"<th {th}>Общо EUR</th><th {th}>Платено</th></tr>")
    by_regime = {}
    for r in data:
        rows += (f'<tr><td {td}>{_e(r["number"])}</td><td {td}>{_e(r["type"])}</td>'
                 f'<td {td}>{r["date"]}</td><td {td}>{_e(r["client"])}</td>'
                 f'<td {td}>{_e(r["country"])}</td><td {td}>{_e(r["vat_no"])}</td>'
                 f'<td {td}>{_e(r["regime"])}</td>'
                 f'<td {td} align="right">{fmt_money(r["base_eur"])}</td>'
                 f'<td {td} align="right">{fmt_money(r["vat_eur"])}</td>'
                 f'<td {td} align="right">{fmt_money(r["total_eur"])}</td>'
                 f'<td {td} align="right">{fmt_money(r["paid"])} {r["currency"]}</td></tr>')
        agg = by_regime.setdefault(r["regime"], [0.0, 0.0, 0.0, 0])
        agg[0] += r["base_eur"]
        agg[1] += r["vat_eur"]
        agg[2] += r["total_eur"]
        agg[3] += 1
    summary = (f'<br><b>Обобщение по ДДС режим</b><table cellspacing="0" cellpadding="3" '
               f'style="border-collapse:collapse;"><tr><th {th}>Режим</th><th {th}>Бр.</th>'
               f'<th {th}>Основа EUR</th><th {th}>ДДС EUR</th><th {th}>Общо EUR</th></tr>')
    grand = [0.0, 0.0, 0.0, 0]
    for regime, (b, v, t, n) in by_regime.items():
        summary += (f'<tr><td {td}>{_e(regime)}</td><td {td} align="right">{n}</td>'
                    f'<td {td} align="right">{fmt_money(b)}</td>'
                    f'<td {td} align="right">{fmt_money(v)}</td>'
                    f'<td {td} align="right">{fmt_money(t)}</td></tr>')
        grand = [grand[0] + b, grand[1] + v, grand[2] + t, grand[3] + n]
    summary += (f'<tr><td {td}><b>Общо</b></td><td {td} align="right"><b>{grand[3]}</b></td>'
                f'<td {td} align="right"><b>{fmt_money(grand[0])}</b></td>'
                f'<td {td} align="right"><b>{fmt_money(grand[1])}</b></td>'
                f'<td {td} align="right"><b>{fmt_money(grand[2])}</b></td></tr></table>')
    return (_report_head("Справка за продажбите (фактури и известия)", date_from, date_to, cfg)
            + f'<table width="100%" cellspacing="0" cellpadding="3" '
              f'style="border-collapse:collapse;">{rows}</table>' + summary)


def export_sales_csv(date_from: str, date_to: str, path: str) -> str:
    """CSV за счетоводителя - ';' и UTF-8 с BOM, за да се отваря директно в Excel."""
    columns = [("number", "Документ №"), ("type", "Вид"), ("date", "Дата"),
               ("client", "Клиент"), ("country", "Държава"), ("vat_no", "ДДС № на клиента"),
               ("regime", "ДДС режим"), ("currency", "Валута"),
               ("total_cur", "Общо във валута"), ("base_eur", "Данъчна основа EUR"),
               ("vat_eur", "ДДС EUR"), ("total_eur", "Общо EUR"), ("paid", "Платено")]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow([label for _k, label in columns])
        for r in sales_rows(date_from, date_to):
            writer.writerow([
                f"{r[k]:.2f}".replace(".", ",") if isinstance(r[k], float) else r[k]
                for k, _label in columns
            ])
    return path

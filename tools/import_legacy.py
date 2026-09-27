"""Еднократен импорт на съществуващите поръчки от стария Word файл
(таблица във формат 'AR Поръчки - 2026.docx'). Импортът е нарочно
консервативен: при неяснота суровият текст се пази в бележките, за да
не се губи информация - потребителят преглежда и почиства в приложението.

Пуска се РЪЧНО, еднократно, от команден ред - не е част от самото
приложение:

    python tools/import_legacy.py <път до старата .docx таблица>
"""
import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from docx import Document

from app import db, models

DATE_RE = re.compile(r"(\d{1,2})[.](\d{1,2})[.](\d{4})")
PAID_KEYWORDS = ["платено", "платени"]
UNPAID_KEYWORDS = ["не е платено", "неплатено"]
LOST_KEYWORDS = ["изгубени"]
ADVANCE_KEYWORDS = ["авансово"]


def _parse_date(text: str):
    m = DATE_RE.search(text or "")
    if not m:
        return ""
    d, mo, y = m.groups()
    try:
        return datetime(int(y), int(mo), int(d)).date().isoformat()
    except ValueError:
        return ""


def _guess_payment_status(text: str) -> str:
    low = (text or "").lower()
    if any(k in low for k in LOST_KEYWORDS):
        return "Изгубени от куриера"
    if any(k in low for k in ADVANCE_KEYWORDS):
        return "Издадена фактура за авансово плащане"
    if "50%" in low and any(k in low for k in PAID_KEYWORDS):
        return "Платено 50%"
    if any(k in low for k in PAID_KEYWORDS):
        return "Платено 100%"
    if any(k in low for k in UNPAID_KEYWORDS):
        return "Неплатено"
    return "Неплатено"


def _guess_invoice_number(text: str) -> str:
    m = re.search(r"\b\d{4}-\d{4,}\b", text or "")
    return m.group(0) if m else ""


def _guess_invoice_amount(text: str) -> str:
    m = re.search(r"\b\d+\s*(euro|eur|лв\.?|%)", text or "", re.IGNORECASE)
    return m.group(0) if m else ""


def _parse_diameter(spec: str):
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*mm", spec or "", re.IGNORECASE)
    if m:
        return float(m.group(1).replace(",", "."))
    return None


DIAM_SPEC_RE = re.compile(r"^\d+(?:[.,]\d+)?\s*mm\s*,\s*f\s*/", re.IGNORECASE)


def _nonblank_lines(text: str):
    return [l.strip() for l in (text or "").splitlines() if l.strip()]


COLOR_TO_STATUS = {
    "YELLOW": "blank_ordered",
    "GRAY_50": "hollowed",
    "GRAY_25": "hollowed",
    "PINK": "ground",
    "BLUE": "figured_waiting_send",
    "TURQUOISE": "figured_sent",
    "TEAL": "ready_waiting_ship",
    "BRIGHT_GREEN": "shipped_done",
}


def _paragraph_status(paragraph) -> str:
    """Статусът на огледалото в стария файл е кодиран като highlight цвят
    върху диаметър/f-спецификацията в клетка 'вид' (виж легендата в самия
    документ). Липса на цвят = 'Няма поръчана заготовка'."""
    for run in paragraph.runs:
        if not run.text.strip():
            continue
        hl = run.font.highlight_color
        if hl is None:
            continue
        name = str(hl).split(" (")[0]
        status = COLOR_TO_STATUS.get(name)
        if status:
            return status
    return "no_blank"


def _parse_blank_field(blank_lines):
    """Заготовъчните номера могат да са разделени по ред или със запетая,
    примесени с бележки като 'двойно покритие'. Разделя ги на числа + бележки."""
    numbers = []
    note_bits = []
    for line in blank_lines:
        for tok in line.split(","):
            tok = tok.strip()
            if not tok:
                continue
            if tok.isdigit():
                numbers.append(int(tok))
            else:
                note_bits.append(tok)
    return numbers, note_bits


def import_from_docx(path: str) -> dict:
    """Импортира втората таблица (индекс 1) от подадения .docx файл.
    Връща обобщение { orders: n, mirrors: n, stock: n }."""
    doc = Document(path)
    table = doc.tables[1]
    rows = table.rows

    summary = {"orders": 0, "mirrors": 0, "stock": 0, "skipped": 0}

    # ---- ред 0 е заглавен ред, данните за поръчки текат до реда с "Да поръчам" ----
    data_end = len(rows)
    for i, row in enumerate(rows):
        if "Да поръчам" in row.cells[0].text:
            data_end = i
            break

    # първо минаване: намираме максималния изричен пореден номер на поръчка в
    # целия лист, за да не се сблъскат автоматично назначените номера (за
    # редове без номер, напр. вътрешни поръчки) с по-късен изричен номер.
    max_explicit_id = 100
    for ri in range(1, data_end):
        cells = [c.text for c in rows[ri].cells]
        invoice_col = (cells + [""] * 8)[:8][6]
        if invoice_col.strip().isdigit():
            max_explicit_id = max(max_explicit_id, int(invoice_col.strip()))
    next_auto_id = max_explicit_id + 1

    for ri in range(1, data_end):
        cells = [c.text for c in rows[ri].cells]
        if not any(c.strip() for c in cells):
            continue
        client_raw, brој, vid, n_col, req_date, client_req, invoice_col, deadline = (
            cells + [""] * 8
        )[:8]
        vid_cell = rows[ri].cells[2]
        vid_paragraphs = [p for p in vid_cell.paragraphs if p.text.strip()]

        client_lines = [l.strip() for l in client_raw.splitlines() if l.strip()]
        if not client_lines:
            summary["skipped"] += 1
            continue
        client_name = client_lines[0]
        client_country = ""
        extra_client_notes = []
        for extra in client_lines[1:]:
            low = extra.lower()
            if any(k in low for k in PAID_KEYWORDS + UNPAID_KEYWORDS):
                extra_client_notes.append(extra)
            elif not client_country:
                client_country = extra
            else:
                extra_client_notes.append(extra)

        client_id = models.find_or_create_client(client_name, client_country)

        order_date = _parse_date(req_date)
        deadline_date = _parse_date(deadline)
        payment_status = _guess_payment_status(client_req)
        invoice_number = _guess_invoice_number(client_req)
        invoice_amount = _guess_invoice_amount(client_req)

        raw_order_id = invoice_col.strip()
        legacy_label = ""
        if raw_order_id.isdigit():
            order_number = raw_order_id
        else:
            if raw_order_id:
                legacy_label = raw_order_id
            order_number = str(next_auto_id)
            next_auto_id += 1

        notes_parts = []
        if legacy_label:
            notes_parts.append(f"Стар № от файла: {legacy_label}")
        if extra_client_notes:
            notes_parts.append("Клиент - бел.: " + "; ".join(extra_client_notes))
        if client_req.strip():
            notes_parts.append("Клиентска заявка (суров текст): " + client_req.strip().replace("\n", " / "))
        notes = "\n".join(notes_parts)

        order_id = models.create_order(
            order_number, client_id, order_date, deadline_date,
            invoice_number, invoice_amount, payment_status, notes,
        )
        summary["orders"] += 1

        count_lines = _nonblank_lines(brој)
        spec_lines = [p.text.strip() for p in vid_paragraphs]
        blank_lines = _nonblank_lines(n_col)
        core_spec_lines = [l for l in spec_lines if DIAM_SPEC_RE.match(l)]

        if len(core_spec_lines) > 1 and len(core_spec_lines) == len(spec_lines):
            # няколко различни огледала (различни диаметри/спецификации) на
            # един ред от поръчката - всеки със собствен брой, заготовка(и)
            # и (потенциално) собствен статус, взет от highlight цвета
            for i2, spec in enumerate(spec_lines):
                count_s = count_lines[i2] if i2 < len(count_lines) else "1"
                try:
                    count = int(count_s)
                except ValueError:
                    count = 1
                blank_group = blank_lines[i2] if i2 < len(blank_lines) else ""
                blank_numbers = [b.strip() for b in blank_group.split(",") if b.strip().isdigit()]
                diameter = _parse_diameter(spec)
                status = _paragraph_status(vid_paragraphs[i2])
                for k in range(max(count, 1)):
                    bn = int(blank_numbers[k]) if k < len(blank_numbers) else None
                    models.add_mirror(order_id, bn, diameter, spec, "", status=status)
                    summary["mirrors"] += 1
        else:
            # едно огледало (или няколко еднакви) с описание на няколко реда;
            # статусът се взима от реда, съдържащ диаметър+f спецификацията
            try:
                count = int(count_lines[0]) if count_lines else 1
            except ValueError:
                count = 1
            spec = ", ".join(spec_lines)
            diameter = _parse_diameter(spec)
            status = "no_blank"
            for p, line in zip(vid_paragraphs, spec_lines):
                if DIAM_SPEC_RE.match(line):
                    status = _paragraph_status(p)
                    break
            blank_numbers, note_bits = _parse_blank_field(blank_lines)
            coating_note = "; ".join(note_bits)
            for k in range(max(count, 1)):
                bn = int(blank_numbers[k]) if k < len(blank_numbers) else None
                models.add_mirror(order_id, bn, diameter, spec, "", status=status, notes=coating_note)
                summary["mirrors"] += 1

    # ---- склад на заготовки ----
    diam_rows = {
        205: 51, 255: 52, 300: 53, 355: 54, 400: 55,
        460: 56, 510: 57, 560: 58, 600: 59,
    }
    for diameter, ridx in diam_rows.items():
        if ridx >= len(rows):
            continue
        cells = [c.text.strip() for c in rows[ridx].cells]
        cells = (cells + [""] * 8)[:8]
        ordered = int(cells[1]) if cells[1].isdigit() else 0
        spare = int(cells[6]) if cells[6].isdigit() else 0
        models.upsert_stock(float(diameter), spare, ordered)
        summary["stock"] += 1

    return summary


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Употреба: python tools/import_legacy.py <път до .docx>")
        sys.exit(1)
    db.init_db()
    if not db.is_empty():
        answer = input(
            "Базата вече съдържа данни - импортът ще добави още едно копие "
            "отгоре (не презаписва). Продължавам ли? (y/N): "
        )
        if answer.strip().lower() != "y":
            print("Прекратено.")
            sys.exit(0)
    result = import_from_docx(sys.argv[1])
    print(f"Внесени: {result['orders']} поръчки, {result['mirrors']} огледала, "
          f"{result['stock']} записа за склад (пропуснати редове: {result['skipped']}).")
    print(f"База данни: {db.db_path()}")

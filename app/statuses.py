"""Статуси на огледалата (kanban поток) и цветовете им."""

STATUS_ORDER = [
    "no_blank",
    "blank_ordered",
    "hollowed",
    "ground",
    "figured_waiting_send",
    "figured_sent",
    "ready_waiting_ship",
    "shipped_done",
    "cancelled",
]

STATUS_LABELS = {
    "no_blank": "Няма бланка",
    "blank_ordered": "Налична",
    "hollowed": "Вдълбано",
    "ground": "Шлифовано",
    "figured_waiting_send": "Фигурирано",
    "figured_sent": "Очаквано",
    "ready_waiting_ship": "Алуминизирано",
    "shipped_done": "Приключено",
    "cancelled": "Отказана",
}

STATUS_LABELS_LONG = {
    "no_blank": "Няма поръчана заготовка",
    "blank_ordered": "Заготовка налична, чака изработка",
    "hollowed": "Вдълбано, чака шлифоване",
    "ground": "Шлифовано, чака фигуриране",
    "figured_waiting_send": "Фигурирано, чака изпращане за алуминизация",
    "figured_sent": "Изпратено за алуминизация, очаква се връщане",
    "ready_waiting_ship": "Алуминизирано, чака изпращане до клиента",
    "shipped_done": "Изпратено до клиента, приключено",
    "cancelled": "Отказана поръчка",
}

STATUS_COLORS = {
    "no_blank": "#e0e0e0",
    "blank_ordered": "#fff2b2",
    "hollowed": "#ffd8a8",
    "ground": "#b3e5fc",
    "figured_waiting_send": "#c5cae9",
    "figured_sent": "#b2dfdb",
    "ready_waiting_ship": "#dcedc8",
    "shipped_done": "#a5d6a7",
    "cancelled": "#ffcdd2",
}

COATING_TYPES = ["", "SAP", "SAP-EH"]

# Материал на заготовката; полето е редактируемо, списъкът е само за избор.
MATERIALS = ["", "Supremax", "Borofloat 33", "Fused Silica"]

PAYMENT_STATUSES = [
    "Неплатено",
    "Платено 50%",
    "Платено 100%",
]


def next_status(status: str) -> str:
    if status == "cancelled" or status == "shipped_done":
        return status
    idx = STATUS_ORDER.index(status)
    return STATUS_ORDER[min(idx + 1, len(STATUS_ORDER) - 2)]


def prev_status(status: str) -> str:
    if status == "cancelled":
        return status
    idx = STATUS_ORDER.index(status)
    return STATUS_ORDER[max(idx - 1, 0)]

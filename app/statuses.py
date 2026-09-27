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
    "blank_ordered": "Поръчана бланка",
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
    "blank_ordered": "Заготовка поръчана, чака изработка",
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
    "blank_ordered": "#ffe066",
    "hollowed": "#ffb84d",
    "ground": "#66d9ef",
    "figured_waiting_send": "#4d79ff",
    "figured_sent": "#20b2aa",
    "ready_waiting_ship": "#8bc34a",
    "shipped_done": "#2e7d32",
    "cancelled": "#e53935",
}

COATING_TYPES = ["", "SAP", "SAP-EH"]

PAYMENT_STATUSES = [
    "Неплатено",
    "Платено 50%",
    "Платено 100%",
    "Издадена фактура за авансово плащане",
    "Изгубени от куриера",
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

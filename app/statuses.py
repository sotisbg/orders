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
    "no_blank": "#ececec",
    "blank_ordered": "#fff7d1",
    "hollowed": "#ffe8cb",
    "ground": "#d1effd",
    "figured_waiting_send": "#dcdff2",
    "figured_sent": "#d1ece9",
    "ready_waiting_ship": "#eaf4de",
    "shipped_done": "#c9e6ca",
    "cancelled": "#ffe1e4",
}

# Вид поръчка: изработка на ново огледало или рефигуриране (полиране и
# параболизиране) на огледало, което клиентът изпраща и получава обратно.
ORDER_TYPES = {"sale": "Изработка", "refigure": "Рефигуриране"}

# Огледалото за рефигуриране влиза в общия поток от по-късен етап: няма
# заготовка, вдълбаване и шлифоване - получено е готово за полиране.
REFIGURE_START = "ground"
REFIGURE_STATUSES = STATUS_ORDER[STATUS_ORDER.index(REFIGURE_START):]
REFIGURE_LABELS = {REFIGURE_START: "Получено"}
REFIGURE_LABELS_LONG = {
    REFIGURE_START: "Огледалото на клиента е получено, чака полиране и параболизиране",
}


def is_refigure(order_type) -> bool:
    return (order_type or "") == "refigure"


def status_label(status: str, order_type=None, long: bool = False) -> str:
    if is_refigure(order_type):
        own = (REFIGURE_LABELS_LONG if long else REFIGURE_LABELS).get(status)
        if own:
            return own
    return (STATUS_LABELS_LONG if long else STATUS_LABELS)[status]


def statuses_for(order_type) -> list:
    return REFIGURE_STATUSES if is_refigure(order_type) else STATUS_ORDER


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


def prev_status(status: str, order_type=None) -> str:
    if status == "cancelled":
        return status
    idx = STATUS_ORDER.index(status)
    first = STATUS_ORDER.index(REFIGURE_START) if is_refigure(order_type) else 0
    return STATUS_ORDER[max(idx - 1, min(first, idx))]

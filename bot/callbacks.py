from aiogram.filters.callback_data import CallbackData


class MenuCB(CallbackData, prefix="menu"):
    action: str


class ServiceCB(CallbackData, prefix="svc"):
    id: int


class MasterCB(CallbackData, prefix="mst"):
    id: int


class DayCB(CallbackData, prefix="day"):
    date: int


class SlotCB(CallbackData, prefix="slot"):
    date: int
    start: int


class ConfirmCB(CallbackData, prefix="cfm"):
    action: str


class FlowCB(CallbackData, prefix="flow"):
    action: str


class AdminCB(CallbackData, prefix="adm"):
    action: str
    id: int

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from aiogram import Bot, Router
from aiogram.types import CallbackQuery

from bot.callbacks import AdminCB
from bot.config import Settings
from db.repository import Repository
from services.notifications import notify_client_cancelled

logger = logging.getLogger(__name__)
router = Router(name="admin")


@router.callback_query(AdminCB.filter())
async def admin_cancel_booking(
    callback: CallbackQuery,
    callback_data: AdminCB,
    repo: Repository,
    config: Settings,
    bot: Bot,
) -> None:
    if callback.from_user is None or not config.is_admin(callback.from_user.id):
        await callback.answer(
            "Ten przycisk jest dla administracji salonu.", show_alert=True
        )
        return
    if callback_data.action != "cancel":
        await callback.answer()
        return
    booking = await repo.cancel_booking(callback_data.id)
    if booking is None:
        await callback.answer("Ta wizytacja nie jest już aktywna.", show_alert=True)
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:
            logger.debug("Could not remove admin keyboard", exc_info=True)
        return
    await callback.answer("Wizytacja odwołana.")
    try:
        await callback.message.edit_text(
            f"{callback.message.html_text}\n\n<b>Odwołana w salonie.</b>",
            reply_markup=None,
        )
    except Exception:
        logger.debug("Could not update admin message", exc_info=True)
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
    today = datetime.now(ZoneInfo(config.timezone)).date()
    await notify_client_cancelled(bot, booking, today)

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramForbiddenError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import BotCommand, CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import delete, select

from app.bot import texts
from app.config import settings
from app.db.models import District, Feedback, Subscription
from app.db.session import SessionLocal, init_db
from app.db.seed import seed
from app.services import aggregator as agg
from app.services.notify import decide

log = logging.getLogger(__name__)
router = Router()


async def _districts() -> list[dict]:
    async with SessionLocal() as s:
        return await agg.districts_current(s)


def _district_kb(prefix: str, districts: list[dict]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for d in districts:
        kb.button(text=f"{texts.aqi_emoji(d['aqi'])} {d['name']}", callback_data=f"{prefix}:{d['slug']}")
    kb.adjust(2)
    return kb.as_markup()


@router.message(CommandStart())
async def start(m: Message):
    await m.answer(texts.HELP)
    await m.answer("Выберите район:", reply_markup=_district_kb("d", await _districts()))


@router.message(Command("help"))
async def help_(m: Message):
    await m.answer(texts.HELP)


@router.message(Command("air"))
async def air(m: Message):
    await m.answer(texts.city_summary(await _districts()))


@router.message(Command("district"))
async def district(m: Message):
    await m.answer("Выберите район:", reply_markup=_district_kb("d", await _districts()))


@router.callback_query(F.data.startswith("d:"))
async def district_cb(c: CallbackQuery):
    slug = c.data.split(":", 1)[1]
    d = next((x for x in await _districts() if x["slug"] == slug), None)
    if not d:
        return await c.answer("Район не найден", show_alert=True)
    kb = InlineKeyboardBuilder()
    kb.button(text="🔔 Подписаться", callback_data=f"sub:{slug}")
    kb.button(text="🕒 История", callback_data=f"h:{slug}")
    await c.message.answer(texts.district_card(d), reply_markup=kb.as_markup())
    await c.answer()


@router.message(Command("history"))
async def history(m: Message):
    await m.answer("История по какому району?", reply_markup=_district_kb("h", await _districts()))


@router.callback_query(F.data.startswith("h:"))
async def history_cb(c: CallbackQuery):
    slug = c.data.split(":", 1)[1]
    async with SessionLocal() as s:
        h = await agg.district_history(s, slug, 48)
        d = (await s.execute(select(District).where(District.slug == slug))).scalar_one_or_none()
    if not d or not h:
        return await c.answer("Нет данных", show_alert=True)
    await c.message.answer(texts.history_text(d.name, agg.day_night_stats(h)))
    await c.answer()


@router.message(Command("subscribe"))
async def subscribe(m: Message):
    await m.answer("Район для оповещений:", reply_markup=_district_kb("sub", await _districts()))


@router.callback_query(F.data.startswith("sub:"))
async def sub_cb(c: CallbackQuery):
    slug = c.data.split(":", 1)[1]
    kb = InlineKeyboardBuilder()
    kb.button(text="🟠 от 101 (вредно для чувствительных)", callback_data=f"th:{slug}:101")
    kb.button(text="🔴 от 151 («Чёрное небо»)", callback_data=f"th:{slug}:151")
    kb.adjust(1)
    await c.message.answer("Когда оповещать?", reply_markup=kb.as_markup())
    await c.answer()


@router.callback_query(F.data.startswith("th:"))
async def threshold_cb(c: CallbackQuery):
    _, slug, th = c.data.split(":")
    async with SessionLocal() as s:
        d = (await s.execute(select(District).where(District.slug == slug))).scalar_one_or_none()
        if not d:
            return await c.answer("Район не найден", show_alert=True)
        sub = (await s.execute(select(Subscription).where(
            Subscription.chat_id == c.message.chat.id, Subscription.district_id == d.id))).scalar_one_or_none()
        if sub:
            sub.threshold, sub.last_level = int(th), 0
        else:
            s.add(Subscription(chat_id=c.message.chat.id, district_id=d.id, threshold=int(th)))
        await s.commit()
    await c.message.answer(f"Готово! Сообщу, когда AQI в районе «{d.name}» достигнет {th}.")
    await c.answer()


@router.message(Command("mysubs"))
async def mysubs(m: Message):
    async with SessionLocal() as s:
        rows = (await s.execute(select(Subscription, District).join(District).where(
            Subscription.chat_id == m.chat.id))).all()
    if not rows:
        return await m.answer("Подписок нет. Команда /subscribe.")
    await m.answer("Ваши подписки:\n" + "\n".join(f"• {d.name} — от AQI {sub.threshold}" for sub, d in rows))


@router.message(Command("unsubscribe"))
async def unsubscribe(m: Message):
    async with SessionLocal() as s:
        res = await s.execute(delete(Subscription).where(Subscription.chat_id == m.chat.id))
        await s.commit()
    await m.answer("Подписки удалены." if res.rowcount else "Активных подписок не было.")


@router.message(Command("map"))
async def map_(m: Message):
    await m.answer(f"Интерактивная карта: {settings.web_base_url}")


@router.message(Command("feedback"))
async def feedback(m: Message, command: CommandObject):
    if not command.args or len(command.args.strip()) < 3:
        return await m.answer("Напишите отзыв после команды: /feedback Хорошо бы добавить …")
    async with SessionLocal() as s:
        s.add(Feedback(text=command.args.strip()[:2000], channel="bot"))
        await s.commit()
    await m.answer("Спасибо за отзыв!")


async def check_subscriptions(bot: Bot) -> int:
    """Проверяет подписки и рассылает оповещения. Возвращает число отправленных сообщений."""
    sent = 0
    async with SessionLocal() as s:
        by_slug = {d["slug"]: d for d in await agg.districts_current(s)}
        rows = (await s.execute(select(Subscription, District).join(District))).all()
        for sub, dist in rows:
            d = by_slug.get(dist.slug)
            action = decide(sub.last_level, d["aqi"] if d else None, sub.threshold)
            if not action:
                continue
            text = texts.alert_text(d, sub.threshold) if action == "alert" else texts.clear_text(d)
            try:
                await bot.send_message(sub.chat_id, text)
                sent += 1
            except TelegramForbiddenError:
                await s.delete(sub)
                continue
            except Exception:  # noqa: BLE001
                log.exception("send failed to %s", sub.chat_id)
                continue
            sub.last_level = 1 if action == "alert" else 0
            sub.last_notified_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await s.commit()
    return sent


async def notifier(bot: Bot) -> None:
    while True:
        try:
            await check_subscriptions(bot)
        except Exception:  # noqa: BLE001
            log.exception("notifier failed")
        await asyncio.sleep(settings.poll_interval_min * 60)


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    dp.include_router(router)
    return dp


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    if not settings.bot_token:
        raise SystemExit("Не задан BOT_TOKEN (см. .env.example)")
    await init_db()
    async with SessionLocal() as s:
        await seed(s)
    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await bot.set_my_commands([
        BotCommand(command="air", description="Сводка по районам"),
        BotCommand(command="district", description="Подробности по району"),
        BotCommand(command="history", description="День и ночь за 48 ч"),
        BotCommand(command="subscribe", description="Оповещения о превышении"),
        BotCommand(command="mysubs", description="Мои подписки"),
        BotCommand(command="map", description="Открыть карту"),
        BotCommand(command="feedback", description="Отправить отзыв"),
    ])
    task = asyncio.create_task(notifier(bot))
    try:
        await build_dispatcher().start_polling(bot)
    finally:
        task.cancel()


if __name__ == "__main__":
    asyncio.run(main())

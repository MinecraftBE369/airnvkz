import os
import tempfile
from datetime import datetime

os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{tempfile.mkdtemp()}/bot.db"
os.environ["DATA_MODE"] = "simulator"

import pytest  # noqa: E402
from aiogram import Bot  # noqa: E402
from aiogram.client.session.base import BaseSession  # noqa: E402
from aiogram.methods import TelegramMethod  # noqa: E402
from aiogram.types import Chat, Message, Update, User, CallbackQuery  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.bot import main as botmod  # noqa: E402
from app.db.models import Subscription  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.notify import decide  # noqa: E402
from app.services.pipeline import bootstrap  # noqa: E402


class FakeSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.sent: list[tuple[str, dict]] = []

    async def close(self): ...
    async def stream_content(self, *a, **k): ...

    async def make_request(self, bot, method: TelegramMethod, timeout=None):
        self.sent.append((type(method).__name__, method.model_dump()))
        if method.__returning__ is bool:
            return True
        return Message(message_id=len(self.sent), date=datetime.now(), chat=Chat(id=42, type="private"), text="ok")


def test_decide_hysteresis():
    assert decide(0, 160, 151) == "alert"
    assert decide(1, 160, 151) is None
    assert decide(1, 145, 151) is None  # внутри гистерезиса
    assert decide(1, 130, 151) == "clear"
    assert decide(0, None, 151) is None


def _msg(text):
    return Message(message_id=1, date=datetime.now(), chat=Chat(id=42, type="private"),
                   from_user=User(id=42, is_bot=False, first_name="T"), text=text,
                   entities=[{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}])


@pytest.mark.asyncio
async def test_bot_flow():
    await bootstrap()
    fake = FakeSession()
    bot = Bot("123456:TEST", session=fake)
    dp = botmod.build_dispatcher()

    await dp.feed_update(bot, Update(update_id=1, message=_msg("/air")))
    assert "Новокузнецке" in fake.sent[-1][1]["text"]

    msg = Message(message_id=5, date=datetime.now(), chat=Chat(id=42, type="private"), text="x")
    cb = CallbackQuery(id="1", from_user=User(id=42, is_bot=False, first_name="T"),
                       chat_instance="x", message=msg, data="th:kuibyshevsky:20")
    await dp.feed_update(bot, Update(update_id=2, callback_query=cb))
    async with SessionLocal() as s:
        subs = (await s.execute(select(Subscription))).scalars().all()
        assert len(subs) == 1 and subs[0].threshold == 20

    # Куйбышевский вечером выше 101 → алерт один раз
    n1 = await botmod.check_subscriptions(bot)
    n2 = await botmod.check_subscriptions(bot)
    assert n1 == 1 and n2 == 0

    await dp.feed_update(bot, Update(update_id=3, message=_msg("/feedback Отлично работает")))
    assert "Спасибо" in fake.sent[-1][1]["text"]

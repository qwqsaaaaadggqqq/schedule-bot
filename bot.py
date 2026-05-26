import asyncio
import logging
import json
import os
from datetime import datetime, time, timedelta
import pytz
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from aiohttp import web

from config import TELEGRAM_TOKEN, PAIR_TIMES, GROUP_NAME
from scraper import get_schedule_for_date

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Часовой пояс МСК
MSK = pytz.timezone("Europe/Moscow")

# Файлы для хранения данных
CHATS_FILE = "chats.json"
SENT_MESSAGES_FILE = "sent_messages.json"

def load_data(filename):
    if os.path.exists(filename):
        try:
            with open(filename, "r") as f:
                return set(json.load(f))
        except:
            pass
    return set()

def save_data(filename, data):
    try:
        with open(filename, "w") as f:
            json.dump(list(data), f)
    except:
        pass

chats = load_data(CHATS_FILE)
sent_messages = load_data(SENT_MESSAGES_FILE)

# Инициализация бота
bot = Bot(token=TELEGRAM_TOKEN)
dp = Dispatcher()
scheduler = AsyncIOScheduler(timezone=MSK)

def format_lesson(l):
    room = f" (каб. {l['room']})" if l['room'] else " (каб. ?)"
    subgroup = f" [Подгр. {l['subgroup']}]" if l.get('subgroup') and l['subgroup'] != "0" else ""
    teacher = f" {l['teacher']}" if l['teacher'] else ""
    # Итоговый формат: 1 пара: БЖД (каб. 222) Симоненко С.И.
    return f"{l['pair_number']} пара: {l['subject']}{subgroup}{room}{teacher}"

async def delete_old_messages():
    global sent_messages
    logger.info("Удаление вчерашних сообщений...")
    for chat_msg in list(sent_messages):
        try:
            chat_id, message_id = map(int, chat_msg.split(":"))
            await bot.delete_message(chat_id, message_id)
        except:
            pass
    sent_messages = set()
    save_data(SENT_MESSAGES_FILE, sent_messages)

async def send_full_schedule():
    now_msk = datetime.now(MSK)
    lessons = get_schedule_for_date(now_msk.date())
    if not lessons:
        return

    msg = f"Расписание на сегодня ({now_msk.strftime('%d.%m.%Y')}):\n\n"
    msg += "\n".join([format_lesson(l) for l in lessons])
    
    for chat_id in chats:
        try:
            sent_msg = await bot.send_message(chat_id, msg)
            sent_messages.add(f"{chat_id}:{sent_msg.message_id}")
            save_data(SENT_MESSAGES_FILE, sent_messages)
        except Exception as e:
            logger.error(f"Ошибка отправки: {e}")

async def schedule_daily_jobs():
    now_msk = datetime.now(MSK)
    lessons = get_schedule_for_date(now_msk.date())
    
    for job in scheduler.get_jobs():
        if job.id == "daily_schedule":
            scheduler.remove_job(job.id)
            
    if not lessons:
        return

    first_lesson = lessons[0]
    pair_time_str = PAIR_TIMES.get(first_lesson['pair_number'])
    if not pair_time_str:
        return
            
    pair_time = datetime.strptime(pair_time_str, "%H:%M").time()
    # Уведомление за 30 минут до начала первой пары
    notification_dt = MSK.localize(datetime.combine(now_msk.date(), pair_time)) - timedelta(minutes=30)
    
    if notification_dt > now_msk:
        scheduler.add_job(send_full_schedule, "date", run_date=notification_dt, id="daily_schedule")
        logger.info(f"Запланировано уведомление на {notification_dt}")

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    chats.add(message.chat.id)
    save_data(CHATS_FILE, chats)
    await message.answer(f"Бот запущен! Расписание группы {GROUP_NAME} будет приходить за 30 минут до начала первой пары.")

@dp.message(Command("today"))
async def cmd_today(message: types.Message):
    now_msk = datetime.now(MSK)
    lessons = get_schedule_for_date(now_msk.date())
    if not lessons:
        await message.answer("На сегодня пар нет!")
        return
    response = f"Расписание на сегодня ({now_msk.strftime('%d.%m.%Y')}):\n\n"
    response += "\n".join([format_lesson(l) for l in lessons])
    await message.answer(response)

# Функция для создания веб-сервера
async def handle_health_check(request):
    return web.Response(text="Bot is running!")

async def main():
    # Запуск планировщика задач
    scheduler.add_job(schedule_daily_jobs, "cron", hour=0, minute=1)
    scheduler.add_job(delete_old_messages, "cron", hour=20, minute=0)
    await schedule_daily_jobs()
    scheduler.start()
    
    # Создание и запуск веб-сервера (критично для Render)
    app = web.Application()
    app.router.add_get("/", handle_health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    
    logger.info(f"Веб-сервер запущен на порту {port}")
    
    # Запуск бота
    logger.info("Бот начинает опрос Telegram...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

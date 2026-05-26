import asyncio
import logging
import json
import os
from datetime import datetime, time, timedelta
import pytz
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import TELEGRAM_TOKEN, PAIR_TIMES, GROUP_NAME
from scraper import get_schedule_for_date

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# MSK Timezone
MSK = pytz.timezone("Europe/Moscow")

# Chat and Message storage
CHATS_FILE = "chats.json"
SENT_MESSAGES_FILE = "sent_messages.json"

def load_data(filename):
    if os.path.exists(filename):
        with open(filename, "r") as f:
            return set(json.load(f))
    return set()

def save_data(filename, data):
    with open(filename, "w") as f:
        json.dump(list(data), f)

chats = load_data(CHATS_FILE)
# Store (chat_id, message_id) to delete later
sent_messages = load_data(SENT_MESSAGES_FILE)

# Bot and Dispatcher
bot = Bot(token=TELEGRAM_TOKEN)
dp = Dispatcher()
scheduler = AsyncIOScheduler(timezone=MSK)

def format_lesson(l):
    room = f" (каб. {l['room']})" if l['room'] else " (каб. ?)"
    subgroup = f" [Подгр. {l['subgroup']}]" if l.get('subgroup') and l['subgroup'] != "0" else ""
    teacher = f" {l['teacher']}" if l['teacher'] else ""
    
    # Format requested: 1 пара: БЖД (каб. 222) Симоненко С.И.
    return f"{l['pair_number']} пара: {l['subject']}{subgroup}{room}{teacher}"

async def delete_old_messages():
    global sent_messages
    logger.info("Starting cleanup of today's messages...")
    for chat_msg in list(sent_messages):
        try:
            chat_id, message_id = map(int, chat_msg.split(":"))
            await bot.delete_message(chat_id, message_id)
        except Exception as e:
            logger.debug(f"Could not delete message {chat_msg}: {e}")
    
    sent_messages = set()
    save_data(SENT_MESSAGES_FILE, sent_messages)

async def send_full_schedule(lessons):
    now_msk = datetime.now(MSK)
    # Re-fetch for potential updates
    fresh_lessons = get_schedule_for_date(now_msk.date())
    if not fresh_lessons:
        return

    msg = f"Расписание на сегодня ({now_msk.strftime('%d.%m.%Y')}):\n\n"
    msg += "\n".join([format_lesson(l) for l in fresh_lessons])
    
    for chat_id in chats:
        try:
            sent_msg = await bot.send_message(chat_id, msg)
            sent_messages.add(f"{chat_id}:{sent_msg.message_id}")
            save_data(SENT_MESSAGES_FILE, sent_messages)
        except Exception as e:
            logger.error(f"Failed to send schedule to {chat_id}: {e}")

async def schedule_daily_jobs():
    now_msk = datetime.now(MSK)
    lessons = get_schedule_for_date(now_msk.date())
    
    # Remove old jobs
    for job in scheduler.get_jobs():
        if job.id.startswith("daily_schedule"):
            scheduler.remove_job(job.id)
            
    if not lessons:
        logger.info("No lessons found for today.")
        return

    # Find the first lesson of the day
    first_lesson = lessons[0]
    pair_time_str = PAIR_TIMES.get(first_lesson['pair_number'])
    if not pair_time_str:
        return
            
    pair_time = datetime.strptime(pair_time_str, "%H:%M").time()
    first_lesson_dt = datetime.combine(now_msk.date(), pair_time)
    first_lesson_dt = MSK.localize(first_lesson_dt)
    
    notification_dt = first_lesson_dt - timedelta(minutes=30)
    
    if notification_dt > now_msk:
        scheduler.add_job(
            send_full_schedule, 
            "date", 
            run_date=notification_dt, 
            args=[lessons],
            id="daily_schedule"
        )
        logger.info(f"Scheduled full schedule for {notification_dt}")
    else:
        logger.info("First lesson notification time has already passed for today.")

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    chats.add(message.chat.id)
    save_chats(chats)
    await message.answer(f"Привет! Я буду присылать полное расписание группы {GROUP_NAME} за 30 минут до начала первой пары.")

@dp.message(Command("today"))
async def cmd_today(message: types.Message):
    now_msk = datetime.now(MSK)
    lessons = get_schedule_for_date(now_msk.date())
    
    if not lessons:
        await message.answer("На сегодня пар не найдено!")
        return
        
    response = f"Расписание на сегодня ({now_msk.strftime('%d.%m.%Y')}):\n\n"
    response += "\n".join([format_lesson(l) for l in lessons])
    await message.answer(response)

async def main():
    # Schedule daily check at 00:01 MSK
    scheduler.add_job(schedule_daily_jobs, "cron", hour=0, minute=1)
    # Schedule cleanup at 20:00 MSK
    scheduler.add_job(delete_old_messages, "cron", hour=20, minute=0)
    
    # Run initial check
    await schedule_daily_jobs()
    
    scheduler.start()
    
    logger.info("Bot started...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

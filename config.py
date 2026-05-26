import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
GROUP_NAME = "24290907/3093"
BASE_URL = "https://polytech-shedule.ru"
XML_DATA_URL = f"{BASE_URL}/data/{{week}}.xml"

# Pair start times (MSK)
PAIR_TIMES = {
    1: "09:00",
    2: "10:45",
    3: "12:50",
    4: "14:30",
    5: "16:10"
}

# Campuses
CAMPUSES = {
    "Э": "пр. Энгельса, 23",
    "П": "Приморский пр., 63",
    "О": "Онлайн"
}

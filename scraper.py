import requests
import xml.etree.ElementTree as ET
from datetime import datetime, date
from config import XML_DATA_URL, GROUP_NAME, CAMPUSES

def calculate_week_number(current_date, start_date):
    current = datetime(current_date.year, current_date.month, current_date.day, 12, 0, 0)
    start = datetime(start_date.year, start_date.month, start_date.day, 12, 0, 0)
    diff_days = (current - start).days
    weeks_since_start = diff_days // 7
    # Each XML file contains 2 weeks (numerator/denominator)
    # Week 37-38 are in data/19.xml -> (37+1)//2 = 19
    double_week = (weeks_since_start + 1) // 2
    return max(1, min(20, double_week))

def calculate_current_week():
    now = datetime.now()
    current_year = now.year
    
    if now.month >= 9: # September (month 9, index 8 in JS)
        academic_year_start = datetime(current_year, 9, 1)
        academic_year_end = datetime(current_year + 1, 7, 3)
    else:
        academic_year_start = datetime(current_year - 1, 9, 1)
        academic_year_end = datetime(current_year, 7, 3)
        
    if now < academic_year_start or now > academic_year_end:
        return 1
        
    # Holidays Jan 5 - Jan 11
    holidays_start = datetime(current_year, 1, 5)
    holidays_end = datetime(current_year, 1, 11)
    
    if holidays_start <= now <= holidays_end:
        return calculate_week_number(holidays_start, academic_year_start)
        
    return calculate_week_number(now, academic_year_start)

def get_schedule_for_date(target_date: date):
    week = calculate_current_week()
    url = XML_DATA_URL.format(week=week)
    
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        root = ET.fromstring(response.content)
        
        lessons = []
        target_date_str = target_date.strftime("%Y-%m-%d")
        
        for my in root.findall(".//My"):
            group = my.findtext("SPGRUP.NAIM")
            if group != GROUP_NAME:
                continue
            
            lesson_date_raw = my.findtext("DAT")
            if not lesson_date_raw or target_date_str not in lesson_date_raw:
                continue
                
            zam = my.findtext("ZAM")
            if zam == "2": # Excluded in XSL
                continue
                
            lesson = {
                "id": my.findtext("ID"),
                "pair_number": int(my.findtext("UR")),
                "subject": my.findtext("SPPRED.NAIM"),
                "teacher": my.findtext("FAMIO"),
                "subgroup": my.findtext("IDGG"),
                "room": my.findtext("AUD"),
                "campus_code": my.findtext("CAMPUS"),
                "zam": zam
            }
            lesson["campus"] = CAMPUSES.get(lesson["campus_code"], "")
            lessons.append(lesson)
            
        # Sort by pair number
        lessons.sort(key=lambda x: x["pair_number"])
        return lessons
    except Exception as e:
        print(f"Error fetching schedule: {e}")
        return []

if __name__ == "__main__":
    # Test for a known date
    test_date = date(2026, 5, 26)
    print(f"Schedule for {test_date}:")
    for l in get_schedule_for_date(test_date):
        print(l)

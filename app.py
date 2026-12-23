import os
import io
from datetime import date, datetime

import pandas as pd
from flask import Flask, jsonify, render_template_string, request, send_file, send_from_directory

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics, ttfonts
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


# ---------------------------------------------------------------------------
# APPLICATION SETUP & DATASET LOADING
# ---------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=os.path.join(BASE_DIR, "static"))


def find_csv_path():
    """Locate the original 2027 calendar CSV without modifying it."""
    candidates = [
        os.path.join(BASE_DIR, "data", "calendar_2027.csv"),
        os.path.join(BASE_DIR, "calendar_2027.csv"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    raise FileNotFoundError("Could not find calendar_2027.csv in data/ or project root.")


def load_calendar_data():
    """Load calendar_2027.csv safely using Pandas, preserving all 365 rows."""
    csv_path = find_csv_path()
    df = pd.read_csv(csv_path, dtype={"English_Date": str})

    # Replace missing text values with empty strings while keeping every row intact
    text_columns = [
        "English_Month",
        "English_Day",
        "Malayalam_Day",
        "Malayalam_Month",
        "Festival_or_Event",
        "Is_Holiday",
        "Holiday_or_Event_Type",
    ]
    for col in text_columns:
        df[col] = df[col].fillna("").astype(str).str.strip()

    df["Year"] = df["Year"].astype(int)
    df["Month_Number"] = df["Month_Number"].astype(int)
    df["Malayalam_Date"] = df["Malayalam_Date"].astype(int)
    df["Kollavarsham_Year"] = df["Kollavarsham_Year"].astype(int)
    df["Parsed_Date"] = pd.to_datetime(df["English_Date"]).dt.date
    return df


CALENDAR_DF = load_calendar_data()

ENGLISH_MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December"
]

MALAYALAM_MONTH_ORDER = [
    "ചിങ്ങം", "കന്നി", "തുലാം", "വൃശ്ചികം", "ധനു", "മകരം",
    "കുംഭം", "മീനം", "മേടം", "ഇടവം", "മിഥുനം", "കർക്കടകം"
]

MALAYALAM_MONTH_ENGLISH = {
    "ചിങ്ങം": "Chingam",
    "കന്നി": "Kanni",
    "തുലാം": "Thulam",
    "വൃശ്ചികം": "Vrischikam",
    "ധനു": "Dhanu",
    "മകരം": "Makaram",
    "കുംഭം": "Kumbham",
    "മീനം": "Meenam",
    "മേടം": "Medam",
    "ഇടവം": "Edavam",
    "മിഥുനം": "Mithunam",
    "കർക്കടകം": "Karkidakam",
}

WEEKDAYS_SUNDAY_START = [
    ("Sun", "ഞായർ"),
    ("Mon", "തിങ്കൾ"),
    ("Tue", "ചൊവ്വ"),
    ("Wed", "ബുധൻ"),
    ("Thu", "വ്യാഴം"),
    ("Fri", "വെള്ളി"),
    ("Sat", "ശനി"),
]

KERALA_DISTRICTS = [
    "Kasaragod", "Kannur", "Wayanad", "Kozhikode", "Malappuram",
    "Palakkad", "Thrissur", "Ernakulam", "Idukki", "Kottayam",
    "Alappuzha", "Pathanamthitta", "Kollam", "Thiruvananthapuram"
]


# ---------------------------------------------------------------------------
# CURATED BILINGUAL FESTIVAL MAPPING & CULTURAL INFORMATION
# Keyed strictly by exact Festival_or_Event values in calendar_2027.csv
# ---------------------------------------------------------------------------
FESTIVAL_CATALOG = {
    "മന്നം ജയന്തി": {
        "english_name": "Mannam Jayanthi",
        "search_aliases": "mannam jayanthi mannathu padmanabhan nss",
        "category": "Cultural & Social Reformer Day",
        "short_description": "Birth anniversary of Mannathu Padmanabhan, a prominent social reformer and founder of the Nair Service Society (NSS).",
        "cultural_significance": "Observed across Kerala as a state holiday with floral tributes, community gatherings, and remembrance of his contributions to education and social reform.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": False,
        "locations": [
            {
                "district": "Kottayam",
                "specific_location": "Mannam Samadhi, Perunna (Changanassery)",
                "note": "Commemorative prayers and floral tributes are held at his memorial in Perunna, Kottayam."
            }
        ],
    },
    "മകരവിളക്ക്; മകരസംക്രാന്തി; പൊങ്കൽ": {
        "english_name": "Makaravilakku, Makara Sankranti & Pongal",
        "search_aliases": "makaravilakku makara sankranti pongal sabarimala makaram 1",
        "category": "Temple & Harvest Festival",
        "short_description": "Marks the first day of Makaram in the Malayalam calendar, coinciding with the Makaravilakku pilgrimage climax at Sabarimala, Makara Sankranti, and Pongal.",
        "cultural_significance": "Thousands of devotees gather for the Makarajyothi sighting at Sabarimala while families and border communities celebrate the sun's northward transition and harvest traditions.",
        "image": "/static/images/temple_festival.jpg",
        "is_solar_marker": False,
        "locations": [
            {
                "district": "Pathanamthitta",
                "specific_location": "Sabarimala Sannidhanam",
                "note": "The sacred Makaravilakku festival and Thiruvabharanam procession culminate at Sabarimala Temple in Pathanamthitta."
            }
        ],
    },
    "തൈപ്പൂയം": {
        "english_name": "Thaipusam (Thaipooyam)",
        "search_aliases": "thaipusam thaipooyam murugan subramanya kavadi",
        "category": "Temple Festival",
        "short_description": "A Hindu festival dedicated to Lord Murugan (Subramanya), observed on the Pooyam star day in the solar month of Makaram.",
        "cultural_significance": "Devotees carry ceremonial Kavadi and offer prayers at Murugan temples across Kerala, including Haripad and Palani-linked shrines.",
        "image": "/static/images/temple_festival.jpg",
        "is_solar_marker": False,
        "locations": [
            {
                "district": "Alappuzha",
                "specific_location": "Haripad Sree Subrahmanya Swamy Temple",
                "note": "One of Kerala's major Subrahmanya temples where Thaipooyam kavadi processions are prominently celebrated."
            }
        ],
    },
    "റിപ്പബ്ലിക് ദിനം": {
        "english_name": "Republic Day",
        "search_aliases": "republic day india national holiday january 26",
        "category": "National Observance",
        "short_description": "Commemorates the adoption of the Constitution of India on January 26, 1950.",
        "cultural_significance": "Celebrated across all districts of Kerala with flag hoisting, ceremonial parades, and civic programs.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": False,
        "locations": [],
    },
    "ആറ്റുകാൽ പൊങ്കാല": {
        "english_name": "Attukal Pongala",
        "search_aliases": "attukal pongala thiruvananthapuram temple women festival",
        "category": "Temple Festival",
        "short_description": "A renowned annual festival of the Attukal Bhagavathy Temple where lakhs of women prepare sweet rice offerings in earthen pots.",
        "cultural_significance": "Recognized globally as one of the largest gatherings of women for a religious offering, turning Thiruvananthapuram's streets into rows of ceremonial hearths.",
        "image": "/static/images/temple_festival.jpg",
        "is_solar_marker": False,
        "locations": [
            {
                "district": "Thiruvananthapuram",
                "specific_location": "Attukal Bhagavathy Temple, Thiruvananthapuram",
                "note": "Devotees gather around Attukal Temple and across city neighborhoods to offer Pongala to Attukal Amma."
            }
        ],
    },
    "മഹാശിവരാത്രി": {
        "english_name": "Maha Shivaratri",
        "search_aliases": "maha shivaratri shivarathri shiva aluva manappuram",
        "category": "Spiritual & Temple Festival",
        "short_description": "An auspicious night of prayers, fasting, and vigil dedicated to Lord Shiva.",
        "cultural_significance": "In Kerala, Maha Shivaratri is famously observed with night-long vigils, cultural programs, and Bali Tharpanam rituals along sacred riverbanks.",
        "image": "/static/images/temple_festival.jpg",
        "is_solar_marker": False,
        "locations": [
            {
                "district": "Ernakulam",
                "specific_location": "Aluva Manappuram (Periyar Riverbank)",
                "note": "Aluva Sivarathri draws vast crowds to the Periyar sandbanks for overnight worship and morning ancestral offerings."
            }
        ],
    },
    "ഈദുൽ ഫിത്ർ (റംസാൻ)": {
        "english_name": "Eid-ul-Fitr (Ramzan)",
        "search_aliases": "eid ul fitr ramzan ramadan muslim festival cheriyaperunnal",
        "category": "Islamic Festival",
        "short_description": "Celebrates the conclusion of the holy month of Ramadan with morning prayers, charity (Zakat al-Fitr), and family feasts.",
        "cultural_significance": "Known in Malayalam as Cheriyaperunnal, it is marked across Kerala by community Eidgah prayers, traditional Malabar delicacies, and warm hospitality. (Subject to moon sighting.)",
        "image": "/static/images/islamic_festival.svg",
        "is_solar_marker": False,
        "locations": [],
    },
    "മൗണ്ടി വ്യാഴം": {
        "english_name": "Maundy Thursday (Pesaha)",
        "search_aliases": "maundy thursday pesaha vyazham christian easter week",
        "category": "Christian Festival",
        "short_description": "Commemorates the Last Supper of Jesus Christ on the Thursday before Easter.",
        "cultural_significance": "In Kerala's Christian households, families observe Pesaha with traditional unleavened Pesaha Appam and sweet Paal (coconut-jaggery milk) prayers.",
        "image": "/static/images/christian_festival.jpg",
        "is_solar_marker": False,
        "locations": [],
    },
    "ദുഃഖവെള്ളി": {
        "english_name": "Good Friday",
        "search_aliases": "good friday dukha velli christian holiday",
        "category": "Christian Festival",
        "short_description": "Solemn Christian observance remembering the crucifixion of Jesus Christ.",
        "cultural_significance": "Churches across Kerala hold Way of the Cross processions, liturgical readings, and prayer services.",
        "image": "/static/images/christian_festival.jpg",
        "is_solar_marker": False,
        "locations": [],
    },
    "ഈസ്റ്റർ": {
        "english_name": "Easter",
        "search_aliases": "easter sunday christian resurrection",
        "category": "Christian Festival",
        "short_description": "Celebrates the resurrection of Jesus Christ, concluding Holy Week and Lent.",
        "cultural_significance": "Marked by midnight and dawn church services across Kerala followed by festive family meals.",
        "image": "/static/images/christian_festival.jpg",
        "is_solar_marker": False,
        "locations": [],
    },
    "ഡോ. ബി. ആർ. അംബേദ്കർ ജയന്തി": {
        "english_name": "Dr. B. R. Ambedkar Jayanthi",
        "search_aliases": "ambedkar jayanthi babasaheb constitution",
        "category": "National & Social Reform Observance",
        "short_description": "Birth anniversary of Dr. Bhimrao Ramji Ambedkar, chief architect of the Indian Constitution and champion of equality.",
        "cultural_significance": "Observed as a Kerala Government holiday with commemorative lectures and tributes.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": False,
        "locations": [],
    },
    "വിഷു; ശ്രീരാമനവമി": {
        "english_name": "Vishu & Sree Rama Navami",
        "search_aliases": "vishu vishukkani kaineettam medam 1 sree rama navami",
        "category": "Harvest & Cultural Festival",
        "short_description": "Vishu marks the astronomical spring equinox and traditional agricultural New Year on Medam 1, coinciding in 2027 with Sree Rama Navami.",
        "cultural_significance": "Families wake at dawn to view the auspicious Vishukkani (Konna flowers, uruli, fruits, mirror, and Nilavilakku), share Vishukkaineettam gifts, and enjoy the Vishu Sadya.",
        "image": "/static/images/vishu.jpg",
        "is_solar_marker": False,
        "locations": [],
    },
    "തൃശ്ശൂർ പൂരം": {
        "english_name": "Thrissur Pooram",
        "search_aliases": "thrissur pooram vadakkunnathan elephants kudamattam ilanjithara melam",
        "category": "Temple Festival",
        "short_description": "Kerala's grandest temple festival, featuring caparisoned elephants, Kudamattam parasol exchanges, and traditional percussion ensembles.",
        "cultural_significance": "Instituted by Sakthan Thampuran, Thrissur Pooram brings together participating temples in an iconic display of Panchavadyam, Ilanjithara Melam, and fireworks.",
        "image": "/static/images/thrissur_pooram.jpg",
        "is_solar_marker": False,
        "locations": [
            {
                "district": "Thrissur",
                "specific_location": "Vadakkunnathan Temple & Thekkinkadu Maidan, Thrissur",
                "note": "Held around Thekkinkadu Maidan in the heart of Thrissur city with Paramekkavu and Thiruvambady temples leading the celebrations."
            }
        ],
    },
    "മേയ് ദിനം": {
        "english_name": "May Day (International Workers' Day)",
        "search_aliases": "may day labour day workers",
        "category": "Public Observance",
        "short_description": "International Workers' Day honoring the contributions and rights of working people.",
        "cultural_significance": "Observed across Kerala as a public holiday with rallies and cultural programs.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": False,
        "locations": [],
    },
    "ബക്രീദ്": {
        "english_name": "Bakrid (Eid-ul-Adha)",
        "search_aliases": "bakrid eid ul adha baliyaperunnal islamic festival",
        "category": "Islamic Festival",
        "short_description": "Festival of Sacrifice commemorating Prophet Ibrahim's devotion, observed with prayers and sharing with family and those in need.",
        "cultural_significance": "Known in Kerala as Valiyaperunnal, celebrated with morning mosque prayers and community charity. (Subject to moon sighting.)",
        "image": "/static/images/islamic_festival.svg",
        "is_solar_marker": False,
        "locations": [],
    },
    "മിഥുനം സംക്രാന്തി (സൗരമാസാരംഭം അടുത്ത ദിവസം)": {
        "english_name": "Mithunam Sankranti (Solar Month Transition)",
        "search_aliases": "mithunam sankranti solar calendar marker",
        "category": "Solar Calendar Marker",
        "short_description": "Astronomical transition marker indicating the onset of the Malayalam solar month of Mithunam on the following day.",
        "cultural_significance": "Reflects Kerala's traditional solar Kollavarsham calendar calculation based on the sun's entry into the zodiac sign.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": True,
        "locations": [],
    },
    "മുഹറം": {
        "english_name": "Muharram",
        "search_aliases": "muharram islamic new year ashura",
        "category": "Islamic Observance",
        "short_description": "Marks the beginning of the Islamic Hijri calendar year and remembrance of Ashura.",
        "cultural_significance": "Observed as a Kerala Government holiday with prayers and solemn reflection. (Subject to moon sighting.)",
        "image": "/static/images/islamic_festival.svg",
        "is_solar_marker": False,
        "locations": [],
    },
    "കർക്കടക മാസം ആരംഭം അടുത്ത ദിവസം": {
        "english_name": "Karkidakam Eve (Solar Month Transition)",
        "search_aliases": "karkidakam eve ramayana masam solar marker",
        "category": "Solar Calendar Marker",
        "short_description": "Marks the eve of the monsoon month of Karkidakam in the Kollavarsham calendar.",
        "cultural_significance": "Traditionally preceded by house-cleaning (Chettaye Kalayal) before entering the spiritual and Ayurvedic monsoon season of Karkidakam.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": True,
        "locations": [],
    },
    "കർക്കടക വാവ്": {
        "english_name": "Karkidaka Vavu",
        "search_aliases": "karkidaka vavu bali tharpanam vavubali",
        "category": "Spiritual Observance",
        "short_description": "New moon day in the month of Karkidakam dedicated to honoring ancestors through Vavu Bali rituals.",
        "cultural_significance": "Thousands gather at sacred riverbanks and seashores across Kerala at dawn to perform ancestral offerings.",
        "image": "/static/images/temple_festival.jpg",
        "is_solar_marker": False,
        "locations": [
            {
                "district": "Ernakulam",
                "specific_location": "Aluva Manappuram",
                "note": "Major gathering along the Periyar riverbank for Karkidaka Vavu Bali rituals."
            },
            {
                "district": "Thiruvananthapuram",
                "specific_location": "Varkala Papanasam Beach & Thiruvallam Parasurama Temple",
                "note": "Historic coastal and temple sites in Thiruvananthapuram renowned for Karkidaka Vavu rituals."
            },
            {
                "district": "Malappuram",
                "specific_location": "Thirunavaya Navamukunda Temple (Bharathapuzha)",
                "note": "Traditional riverbank site on the Bharathapuzha for ancestral Vavu Bali offerings."
            }
        ],
    },
    "സ്വാതന്ത്ര്യദിനം": {
        "english_name": "Independence Day",
        "search_aliases": "independence day august 15 india",
        "category": "National Observance",
        "short_description": "Celebrates India's independence on August 15, 1947.",
        "cultural_significance": "Observed across Kerala with flag hoisting ceremonies, cultural programs, and patriotic tributes.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": False,
        "locations": [],
    },
    "അവണി അവിട്ടം": {
        "english_name": "Avani Avittam",
        "search_aliases": "avani avittam upakarma restricted holiday",
        "category": "Spiritual Observance",
        "short_description": "Observed on the Shravana nakshatra full moon with Vedic recitations and renewal of the sacred thread (Upakarma).",
        "cultural_significance": "Marked as a restricted holiday and traditional scholarly observance in parts of Kerala.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": False,
        "locations": [],
    },
    "മലയാള പുതുവർഷം; ചിങ്ങം 1": {
        "english_name": "Malayalam New Year (Chingam 1)",
        "search_aliases": "malayalam new year chingam 1 kollavarsham 1203 karshaka dinam",
        "category": "Cultural & Calendar Milestone",
        "short_description": "The first day of the month of Chingam, ushering in the Kollavarsham New Year (1203) and celebrated as Farmers' Day (Karshaka Dinam).",
        "cultural_significance": "Marks the beginning of the harvest season and the countdown to Onam after the monsoon month of Karkidakam.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": False,
        "locations": [],
    },
    "ശ്രീകൃഷ്ണ ജയന്തി; അഷ്ടമി രോഹിണി": {
        "english_name": "Sreekrishna Jayanthi (Ashtami Rohini)",
        "search_aliases": "sreekrishna jayanthi ashtami rohini janmashtami krishna",
        "category": "Temple & Cultural Festival",
        "short_description": "Celebrates the birth of Lord Krishna on the Rohini star day in the month of Chingam.",
        "cultural_significance": "Children dress as Krishna and Radha in colorful Shobhayatra processions, and special prayers are offered at Guruvayur, Ambalappuzha, and Aranmula.",
        "image": "/static/images/temple_festival.jpg",
        "is_solar_marker": False,
        "locations": [
            {
                "district": "Thrissur",
                "specific_location": "Guruvayur Sri Krishna Temple",
                "note": "Ashtami Rohini is celebrated with special rituals, Kazhcha Sribali, and Appam offerings at Guruvayur."
            }
        ],
    },
    "അയ്യങ്കാളി ജയന്തി": {
        "english_name": "Ayyankali Jayanthi",
        "search_aliases": "ayyankali jayanthi mahatma ayyankali venganoor",
        "category": "Cultural & Social Reformer Day",
        "short_description": "Birth anniversary of Mahatma Ayyankali, pioneer of social justice, education, and human dignity in Kerala.",
        "cultural_significance": "Observed as a Kerala Government holiday honoring his historic Villuvandi agitation and educational movement.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": False,
        "locations": [
            {
                "district": "Thiruvananthapuram",
                "specific_location": "Venganoor (Ayyankali Memorial), Thiruvananthapuram",
                "note": "Commemorative tributes are offered at his birthplace and memorial in Venganoor."
            }
        ],
    },
    "ഒന്നാം ഓണം; ഉത്രാടം": {
        "english_name": "Onnam Onam (Uthradam)",
        "search_aliases": "onnam onam uthradam uthrada pachil onam",
        "category": "Harvest & Cultural Festival",
        "short_description": "First Onam (Uthradam), the vibrant eve of Thiruvonam dedicated to final festival preparations and markets (Uthradappachil).",
        "cultural_significance": "Families prepare traditional dishes, lay elaborate Pookalam floral carpets, and welcome the spirit of King Mahabali.",
        "image": "/static/images/onam.jpg",
        "is_solar_marker": False,
        "locations": [],
    },
    "തിരുവോണം": {
        "english_name": "Thiruvonam (Onam)",
        "search_aliases": "onam thiruvonam pookalam sadya mahabali",
        "category": "Harvest & Cultural Festival",
        "short_description": "The pinnacle of Kerala's ten-day state harvest festival, welcoming the mythical benevolent King Mahabali.",
        "cultural_significance": "Celebrated across all communities with intricate floral Pookalam, new Kasavu attire (Onakkodi), the grand vegetarian Onasadya on banana leaves, and Pulikali and Vallamkali festivities.",
        "image": "/static/images/onam.jpg",
        "is_solar_marker": False,
        "locations": [],
    },
    "മൂന്നാം ഓണം": {
        "english_name": "Moonnam Onam (Third Onam)",
        "search_aliases": "moonnam onam third onam avittam",
        "category": "Harvest & Cultural Festival",
        "short_description": "The third day of the core Onam celebrations following Thiruvonam.",
        "cultural_significance": "Marked as a Kerala Government holiday with family visits, boat races, and community cultural events.",
        "image": "/static/images/onam.jpg",
        "is_solar_marker": False,
        "locations": [],
    },
    "നാലാം ഓണം": {
        "english_name": "Naalam Onam (Fourth Onam)",
        "search_aliases": "naalam onam fourth onam chathayam",
        "category": "Harvest & Cultural Festival",
        "short_description": "The fourth day of Onam celebrations, coinciding with Chathayam.",
        "cultural_significance": "Marked as a Kerala Government holiday featuring traditional arts, Pulikali in Thrissur, and concluding Onam festivities.",
        "image": "/static/images/onam.jpg",
        "is_solar_marker": False,
        "locations": [],
    },
    "ശ്രീനാരായണ ഗുരു ജയന്തി": {
        "english_name": "Sree Narayana Guru Jayanthi",
        "search_aliases": "sree narayana guru jayanthi chempazhanthy sivagiri chathayam",
        "category": "Cultural & Social Reformer Day",
        "short_description": "Birth anniversary of Sree Narayana Guru, Kerala's revered philosopher and social reformer who championed 'One Caste, One Religion, One God for Humanity'.",
        "cultural_significance": "Observed statewide as a public holiday with processions, prayers, and discourses.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": False,
        "locations": [
            {
                "district": "Thiruvananthapuram",
                "specific_location": "Chempazhanthy Gurukulam & Sivagiri Mutt, Varkala",
                "note": "Major Guru Jayanthi gatherings take place at Guru's birthplace in Chempazhanthy and at Sivagiri Mutt."
            }
        ],
    },
    "വിശ്വകർമ്മ ദിനം": {
        "english_name": "Vishwakarma Day",
        "search_aliases": "vishwakarma day artisans restricted holiday",
        "category": "Cultural Observance",
        "short_description": "Celebrates Lord Vishwakarma, revered as the divine architect and patron of artisans, engineers, and craftspeople.",
        "cultural_significance": "Tools and workplaces are honored with floral offerings and prayers.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": False,
        "locations": [],
    },
    "ശ്രീനാരായണ ഗുരു സമാധി": {
        "english_name": "Sree Narayana Guru Samadhi",
        "search_aliases": "sree narayana guru samadhi sivagiri varkala",
        "category": "Cultural & Social Reformer Day",
        "short_description": "Commemorates the Mahasamadhi of Sree Narayana Guru in the month of Kanni.",
        "cultural_significance": "Observed as a Kerala Government holiday with silent prayers, community feasts, and spiritual remembrance.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": False,
        "locations": [
            {
                "district": "Thiruvananthapuram",
                "specific_location": "Sivagiri Mutt, Varkala",
                "note": "Devotees gather at Sivagiri Mutt in Varkala for Samadhi Day prayers and Gurupuja."
            }
        ],
    },
    "ഗാന്ധി ജയന്തി": {
        "english_name": "Gandhi Jayanthi",
        "search_aliases": "gandhi jayanthi mahatma gandhi october 2",
        "category": "National Observance",
        "short_description": "Birth anniversary of Mahatma Gandhi, observed across India as a national holiday and International Day of Non-Violence.",
        "cultural_significance": "Marked by prayer meetings, community cleanliness drives, and tributes.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": False,
        "locations": [],
    },
    "മഹാനവമി": {
        "english_name": "Mahanavami",
        "search_aliases": "mahanavami navaratri ayutha puja pooja veppu",
        "category": "Cultural & Spiritual Festival",
        "short_description": "The ninth day of Navaratri when books, musical instruments, and tools are placed for worship (Pooja Veppu / Ayudha Pooja).",
        "cultural_significance": "Observed warmly across Kerala homes, schools, and temples ahead of Vidyarambham.",
        "image": "/static/images/temple_festival.jpg",
        "is_solar_marker": False,
        "locations": [],
    },
    "വിജയദശമി; വിദ്യാരംഭം": {
        "english_name": "Vijayadashami & Vidyarambham",
        "search_aliases": "vijayadashami vidyarambham ezhuthiniruthu panachikkad thunchan parambu",
        "category": "Cultural & Educational Festival",
        "short_description": "Marks the culmination of Navaratri with Vidyarambham—the cherished Kerala tradition of initiating young children into letters and learning.",
        "cultural_significance": "Children write their first Malayalam letters in raw rice platters guided by elders, scholars, and writers at temples and cultural centers.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": False,
        "locations": [
            {
                "district": "Kottayam",
                "specific_location": "Panachikkad Dakshina Mookambika Saraswathi Temple",
                "note": "Famous Saraswathi temple in Kottayam where thousands participate in Vidyarambham."
            },
            {
                "district": "Malappuram",
                "specific_location": "Thunchan Parambu, Tirur",
                "note": "Birthplace of Thunchathu Ezhuthachan, iconic literary center for Vidyarambham initiations."
            }
        ],
    },
    "ദീപാവലി": {
        "english_name": "Deepavali (Diwali)",
        "search_aliases": "deepavali diwali festival of lights",
        "category": "Cultural & Spiritual Festival",
        "short_description": "The festival of lights symbolizing the triumph of light over darkness and wisdom over ignorance.",
        "cultural_significance": "Observed as a Kerala Government holiday with clay oil lamps, sweets, and celebratory gatherings.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": False,
        "locations": [],
    },
    "കേരളപ്പിറവി": {
        "english_name": "Kerala Piravi (Kerala Formation Day)",
        "search_aliases": "kerala piravi keralappiravi november 1 formation day malayalam",
        "category": "State Heritage Day",
        "short_description": "Marks the formation of the state of Kerala on November 1, 1956, uniting Malayalam-speaking regions.",
        "cultural_significance": "Celebrated across schools, offices, and cultural venues with traditional Kerala attire, Malayalam literary events, and heritage programs.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": False,
        "locations": [],
    },
    "ഗുരുവായൂർ ഏകാദശി": {
        "english_name": "Guruvayur Ekadashi",
        "search_aliases": "guruvayur ekadashi chembai sangeetholsavam thrissur temple",
        "category": "Temple Festival",
        "short_description": "Sacred Ekadashi festival celebrated in the Malayalam month of Vrischikam at the Guruvayur Sri Krishna Temple.",
        "cultural_significance": "Highlighted by the iconic Chembai Sangeetholsavam classical music festival, elephant processions, and deep spiritual devotion.",
        "image": "/static/images/temple_festival.jpg",
        "is_solar_marker": False,
        "locations": [
            {
                "district": "Thrissur",
                "specific_location": "Guruvayur Sri Krishna Temple, Guruvayur",
                "note": "Devotees and classical musicians gather at Guruvayur for the month-long Ekadashi Vilakku and Chembai festival."
            }
        ],
    },
    "ക്രിസ്മസ്": {
        "english_name": "Christmas",
        "search_aliases": "christmas xmas december 25 carols star",
        "category": "Christian Festival",
        "short_description": "Celebrates the birth of Jesus Christ with illuminated stars, nativity cribs, carol singing, and midnight Mass.",
        "cultural_significance": "Celebrated joyfully across Kerala's diverse communities with plum cakes, traditional appam-stew feasts, and festive paper stars.",
        "image": "/static/images/christian_festival.jpg",
        "is_solar_marker": False,
        "locations": [],
    },
}


# ---------------------------------------------------------------------------
# HELPER FUNCTIONS FOR CALENDAR DATA & FEATURES
# ---------------------------------------------------------------------------
def get_festival_details(festival_text):
    """Return curated metadata for a CSV Festival_or_Event string, or safe defaults."""
    if not festival_text:
        return None

    info = FESTIVAL_CATALOG.get(festival_text)
    if info:
        return {
            "malayalam_name": festival_text,
            "english_name": info["english_name"],
            "category": info["category"],
            "short_description": info["short_description"],
            "cultural_significance": info["cultural_significance"],
            "image": info["image"],
            "is_solar_marker": info["is_solar_marker"],
            "locations": info["locations"],
        }

    return {
        "malayalam_name": festival_text,
        "english_name": "Information not yet added",
        "category": "Cultural / Calendar Event",
        "short_description": "Detailed description for this entry has not yet been added.",
        "cultural_significance": "Cultural background information has not yet been added.",
        "image": "/static/images/kerala_heritage.svg",
        "is_solar_marker": False,
        "locations": [],
    }


def serialize_day_row(row):
    """Convert one DataFrame row into a clean dictionary for JSON and UI rendering."""
    fest_text = row["Festival_or_Event"]
    fest_details = get_festival_details(fest_text)
    is_sunday = row["English_Day"] == "Sunday"
    is_holiday = row["Is_Holiday"] == "Yes"
    mal_month = row["Malayalam_Month"]

    return {
        "english_date": row["English_Date"],
        "year": int(row["Year"]),
        "month_number": int(row["Month_Number"]),
        "english_month": row["English_Month"],
        "day_number": int(row["English_Date"].split("-")[2]),
        "english_day": row["English_Day"],
        "malayalam_day": row["Malayalam_Day"],
        "malayalam_month": mal_month,
        "malayalam_month_en": MALAYALAM_MONTH_ENGLISH.get(mal_month, ""),
        "malayalam_date": int(row["Malayalam_Date"]),
        "kollavarsham_year": int(row["Kollavarsham_Year"]),
        "festival_or_event": fest_text,
        "has_festival": bool(fest_text),
        "is_holiday": is_holiday,
        "is_sunday": is_sunday,
        "holiday_or_event_type": row["Holiday_or_Event_Type"],
        "festival_details": fest_details,
    }


FEATURED_MONTH_FESTIVALS = {
    1: "മകരവിളക്ക്; മകരസംക്രാന്തി; പൊങ്കൽ",
    2: "ആറ്റുകാൽ പൊങ്കാല",
    3: "ഈസ്റ്റർ",
    4: "വിഷു; ശ്രീരാമനവമി",
    5: "ബക്രീദ്",
    6: "മുഹറം",
    7: "കർക്കടക മാസം ആരംഭം അടുത്ത ദിവസം",
    8: "മലയാള പുതുവർഷം; ചിങ്ങം 1",
    9: "തിരുവോണം",
    10: "വിജയദശമി; വിദ്യാരംഭം",
    11: "കേരളപ്പിറവി",
    12: "ഗുരുവായൂർ ഏകാദശി",
}


def get_festival_of_the_month(month_num, days):
    """Select a curated featured festival from the given month's CSV rows."""
    preferred_name = FEATURED_MONTH_FESTIVALS.get(month_num, "")
    month_festivals = [d for d in days if d["has_festival"]]
    if not month_festivals:
        return None
    for d in month_festivals:
        if d["festival_or_event"] == preferred_name:
            return d
    return month_festivals[0]


def get_month_calendar_data(month_num):
    """Build complete Sunday-start calendar grid data for a given 2027 month."""
    month_df = CALENDAR_DF[CALENDAR_DF["Month_Number"] == month_num].copy()
    days = [serialize_day_row(row) for _, row in month_df.iterrows()]

    first_date = date(2027, month_num, 1)
    # Python weekday(): Monday=0..Sunday=6 -> convert to Sunday=0..Saturday=6
    leading_empty = (first_date.weekday() + 1) % 7

    mal_months_seen = []
    kollam_years_seen = []
    for d in days:
        ml_label = f"{d['malayalam_month']} ({d['malayalam_month_en']})"
        if ml_label not in mal_months_seen:
            mal_months_seen.append(ml_label)
        if str(d["kollavarsham_year"]) not in kollam_years_seen:
            kollam_years_seen.append(str(d["kollavarsham_year"]))

    return {
        "year": 2027,
        "month_number": month_num,
        "english_month": ENGLISH_MONTHS[month_num - 1],
        "leading_empty": leading_empty,
        "malayalam_months_span": " – ".join(mal_months_seen),
        "kollavarsham_span": " / ".join(kollam_years_seen),
        "days": days,
        "festival_of_the_month": get_festival_of_the_month(month_num, days),
    }


def get_all_festivals(include_solar_markers=True):
    """Return all festival/event rows from calendar_2027.csv with curated details."""
    fest_df = CALENDAR_DF[CALENDAR_DF["Festival_or_Event"] != ""]
    items = []
    for _, row in fest_df.iterrows():
        day_obj = serialize_day_row(row)
        if not include_solar_markers and day_obj["festival_details"]["is_solar_marker"]:
            continue
        items.append(day_obj)
    return items


def search_festivals(query_text):
    """Search festivals by partial match in either English or Malayalam."""
    q = (query_text or "").strip().lower()
    all_items = get_all_festivals(include_solar_markers=True)
    if not q:
        return all_items

    results = []
    for item in all_items:
        fest_text = item["festival_or_event"]
        catalog_entry = FESTIVAL_CATALOG.get(fest_text, {})
        searchable_fields = [
            fest_text.lower(),
            catalog_entry.get("english_name", "").lower(),
            catalog_entry.get("search_aliases", "").lower(),
            catalog_entry.get("category", "").lower(),
            item["malayalam_month"].lower(),
            item["malayalam_month_en"].lower(),
            item["english_month"].lower(),
        ]
        if any(q in field for field in searchable_fields):
            results.append(item)
    return results


def get_upcoming_festivals(reference_date=None, limit=8):
    """Compute chronological upcoming festivals with live day countdowns."""
    ref = reference_date or date.today()
    festivals = get_all_festivals(include_solar_markers=False)
    upcoming = []
    for item in festivals:
        fest_date = datetime.strptime(item["english_date"], "%Y-%m-%d").date()
        delta = (fest_date - ref).days
        if delta >= 0:
            item["days_remaining"] = delta
            upcoming.append(item)
    return upcoming[:limit]


def get_on_this_day_info(reference_date=None):
    """Get 'On This Day in Kerala' summary using exact dataset + live countdown."""
    ref = reference_date or date.today()
    ref_str = ref.strftime("%Y-%m-%d")
    match = CALENDAR_DF[CALENDAR_DF["English_Date"] == ref_str]
    upcoming = get_upcoming_festivals(reference_date=ref, limit=1)
    next_festival = upcoming[0] if upcoming else None

    if not match.empty:
        row_data = serialize_day_row(match.iloc[0])
        return {
            "in_dataset": True,
            "reference_date": ref_str,
            "formatted_date": ref.strftime("%B %d, %Y"),
            "weekday": ref.strftime("%A"),
            "day_data": row_data,
            "next_festival": next_festival,
        }

    return {
        "in_dataset": False,
        "reference_date": ref_str,
        "formatted_date": ref.strftime("%B %d, %Y"),
        "weekday": ref.strftime("%A"),
        "message": (
            f"Today is {ref.strftime('%B %d, %Y')}. Exact Malayalam date lookup in this "
            "application covers the 2027 dataset (Jan 1 – Dec 31, 2027)."
        ),
        "next_festival": next_festival,
    }


def get_location_explorer_data(district_filter=""):
    """Return verified district-specific festival locations and district summaries."""
    festivals = get_all_festivals(include_solar_markers=False)
    district_entries = []
    statewide_entries = []
    district_counts = {d: 0 for d in KERALA_DISTRICTS}

    for item in festivals:
        locs = item["festival_details"]["locations"]
        if not locs:
            statewide_entries.append(item)
            continue
        for loc in locs:
            d_name = loc["district"]
            if d_name in district_counts:
                district_counts[d_name] += 1
            if not district_filter or district_filter == "ALL" or district_filter == d_name:
                district_entries.append({
                    "festival": item,
                    "district": d_name,
                    "specific_location": loc["specific_location"],
                    "note": loc["note"],
                })

    return {
        "districts": KERALA_DISTRICTS,
        "district_counts": district_counts,
        "selected_district": district_filter,
        "entries": district_entries,
        "statewide_festivals": statewide_entries,
    }


# ---------------------------------------------------------------------------
# REPORTLAB PDF GENERATION WITH MALAYALAM UNICODE SHAPING
# ---------------------------------------------------------------------------
def register_pdf_fonts():
    """Register a Malayalam-capable Unicode font with HarfBuzz shaping enabled."""
    font_candidates = [
        ("KeralaFont", "C:/Windows/Fonts/NIRMALA.TTF", "C:/Windows/Fonts/NIRMALAB.TTF"),
        ("KeralaFont", "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Regular.ttf", "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Bold.ttf"),
    ]
    for name, reg_path, bold_path in font_candidates:
        if os.path.exists(reg_path):
            if name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(ttfonts.TTFont(name, reg_path, shapable=True))
            bold_name = f"{name}Bold"
            if os.path.exists(bold_path) and bold_name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(ttfonts.TTFont(bold_name, bold_path, shapable=True))
            elif bold_name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(ttfonts.TTFont(bold_name, reg_path, shapable=True))
            return name, bold_name
    return "Helvetica", "Helvetica-Bold"


def build_month_pdf_bytes(month_num):
    """Create a printable landscape A4 Kerala monthly calendar PDF using ReportLab."""
    cal_data = get_month_calendar_data(month_num)
    font_reg, font_bold = register_pdf_fonts()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title=f"KERALYA | കേരള്യ — {cal_data['english_month']} 2027",
    )

    title_style = ParagraphStyle(
        "PdfTitle",
        fontName=font_bold,
        fontSize=17,
        leading=21,
        textColor=colors.HexColor("#183A28"),
        alignment=TA_CENTER,
    )
    subtitle_style = ParagraphStyle(
        "PdfSub",
        fontName=font_reg,
        fontSize=10.5,
        leading=14,
        textColor=colors.HexColor("#8C6715"),
        alignment=TA_CENTER,
    )
    header_style = ParagraphStyle(
        "PdfHead",
        fontName=font_bold,
        fontSize=9,
        leading=11,
        textColor=colors.HexColor("#FFFDF8"),
        alignment=TA_CENTER,
    )
    cell_eng_style = ParagraphStyle(
        "CellEng",
        fontName=font_bold,
        fontSize=12,
        leading=14,
        textColor=colors.HexColor("#2B2118"),
        alignment=TA_LEFT,
    )
    cell_sunday_style = ParagraphStyle(
        "CellSun",
        parent=cell_eng_style,
        textColor=colors.HexColor("#8C3B2B"),
    )
    cell_mal_style = ParagraphStyle(
        "CellMal",
        fontName=font_reg,
        fontSize=8.2,
        leading=10.5,
        textColor=colors.HexColor("#183A28"),
        alignment=TA_LEFT,
    )
    cell_fest_style = ParagraphStyle(
        "CellFest",
        fontName=font_bold,
        fontSize=7.4,
        leading=9.6,
        textColor=colors.HexColor("#24523A"),
        alignment=TA_LEFT,
    )
    legend_style = ParagraphStyle(
        "PdfLegend",
        fontName=font_reg,
        fontSize=8.3,
        leading=11,
        textColor=colors.HexColor("#4A3C31"),
        alignment=TA_LEFT,
    )

    elements = []
    elements.append(Paragraph(f"KERALYA | കേരള്യ — {cal_data['english_month']} 2027", title_style))
    elements.append(Paragraph(
        f"{cal_data['malayalam_months_span']} • Kollavarsham {cal_data['kollavarsham_span']}",
        subtitle_style
    ))
    elements.append(Spacer(1, 5 * mm))

    # Build 7-column calendar table
    table_rows = []
    header_row = [
        Paragraph(f"{en}<br/><font size='8'>{ml}</font>", header_style)
        for en, ml in WEEKDAYS_SUNDAY_START
    ]
    table_rows.append(header_row)

    slots = [None] * cal_data["leading_empty"] + cal_data["days"]
    while len(slots) % 7 != 0:
        slots.append(None)

    cell_styles = [
        ("GRID", (0, 0), (-1, -1), 0.75, colors.HexColor("#C59B38")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#183A28")),
        ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#7A2E21")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]

    num_weeks = len(slots) // 7
    row_heights = [11 * mm] + [24 * mm] * num_weeks
    col_widths = [38.4 * mm] * 7

    for week_idx in range(num_weeks):
        week_cells = []
        for col_idx in range(7):
            day_obj = slots[week_idx * 7 + col_idx]
            row_idx = week_idx + 1
            if day_obj is None:
                week_cells.append("")
                cell_styles.append(("BACKGROUND", (col_idx, row_idx), (col_idx, row_idx), colors.HexColor("#F7F1E2")))
                continue

            # Color coding matching the website
            if day_obj["is_holiday"] and day_obj["has_festival"]:
                bg = "#FBF1D4"
            elif day_obj["is_holiday"]:
                bg = "#FBF1D4"
            elif day_obj["has_festival"]:
                bg = "#E9F1EA"
            elif day_obj["is_sunday"]:
                bg = "#FDF3EC"
            else:
                bg = "#FFFDF8"
            cell_styles.append(("BACKGROUND", (col_idx, row_idx), (col_idx, row_idx), colors.HexColor(bg)))

            num_style = cell_sunday_style if day_obj["is_sunday"] else cell_eng_style
            holiday_tag = " [Holiday]" if day_obj["is_holiday"] and not day_obj["is_sunday"] else ""
            cell_parts = [
                Paragraph(f"{day_obj['day_number']}<font size='7' color='#8C6715'>{holiday_tag}</font>", num_style),
                Paragraph(f"{day_obj['malayalam_month']} {day_obj['malayalam_date']}", cell_mal_style),
            ]
            if day_obj["has_festival"]:
                cell_parts.append(Paragraph(day_obj["festival_or_event"], cell_fest_style))

            week_cells.append(cell_parts)
        table_rows.append(week_cells)

    cal_table = Table(table_rows, colWidths=col_widths, rowHeights=row_heights)
    cal_table.setStyle(TableStyle(cell_styles))
    elements.append(cal_table)
    elements.append(Spacer(1, 4 * mm))

    # Month festivals summary below calendar
    month_festivals = [d for d in cal_data["days"] if d["has_festival"]]
    if month_festivals:
        summary_lines = [
            f"<b>{d['english_date']} ({d['malayalam_month']} {d['malayalam_date']})</b>: "
            f"{d['festival_or_event']} — {d['festival_details']['english_name']}"
            + (" (Holiday)" if d["is_holiday"] else "")
            for d in month_festivals
        ]
        elements.append(Paragraph(
            "<b>Festivals & Observances:</b> " + " &nbsp;|&nbsp; ".join(summary_lines),
            legend_style
        ))
    else:
        elements.append(Paragraph("No major festivals listed for this month in calendar_2027.csv.", legend_style))

    elements.append(Spacer(1, 2 * mm))
    elements.append(Paragraph(
        "Legend: Cream/Gold = Holiday • Soft Green = Festival • Blush = Sunday • Source: calendar_2027.csv",
        legend_style
    ))

    doc.build(elements)
    buffer.seek(0)
    return buffer


# ---------------------------------------------------------------------------
# FLASK ROUTES
# ---------------------------------------------------------------------------
@app.route("/style.css")
def serve_css():
    """Serve the separate CSS stylesheet from the project root."""
    return send_from_directory(BASE_DIR, "style.css")


@app.route("/api/month/<int:month_num>")
def api_month(month_num):
    """Return monthly calendar data for 2027 (months 1-12)."""
    if month_num < 1 or month_num > 12:
        return jsonify({"error": "Month must be between 1 and 12."}), 400
    return jsonify(get_month_calendar_data(month_num))


@app.route("/api/search")
def api_search():
    """Bilingual festival search supporting partial English and Malayalam queries."""
    query = request.args.get("q", "")
    results = search_festivals(query)
    return jsonify({"query": query, "count": len(results), "results": results})


@app.route("/api/upcoming")
def api_upcoming():
    """Return upcoming festivals with live days-remaining countdown."""
    upcoming = get_upcoming_festivals(limit=12)
    return jsonify({"today": date.today().strftime("%Y-%m-%d"), "upcoming": upcoming})


@app.route("/api/on-this-day")
def api_on_this_day():
    """Return On This Day in Kerala details."""
    return jsonify(get_on_this_day_info())


@app.route("/api/convert/to-malayalam")
def api_convert_to_malayalam():
    """Convert an English date (YYYY-MM-DD in 2027) using the exact CSV dataset."""
    date_str = request.args.get("date", "").strip()
    if not date_str:
        return jsonify({"error": "Please select an English date."}), 400

    match = CALENDAR_DF[CALENDAR_DF["English_Date"] == date_str]
    if match.empty:
        return jsonify({
            "found": False,
            "error": "Selected date is outside the 2027 dataset (2027-01-01 to 2027-12-31)."
        }), 404

    return jsonify({"found": True, "result": serialize_day_row(match.iloc[0])})


@app.route("/api/convert/to-english")
def api_convert_to_english():
    """Convert Malayalam month + day (+ optional Kollavarsham year) using the CSV dataset."""
    mal_month = request.args.get("month", "").strip()
    mal_day_raw = request.args.get("day", "").strip()
    kollam_year_raw = request.args.get("year", "").strip()

    if not mal_month or not mal_day_raw:
        return jsonify({"error": "Please choose a Malayalam month and day number."}), 400

    try:
        mal_day = int(mal_day_raw)
    except ValueError:
        return jsonify({"error": "Malayalam day must be a valid number."}), 400

    matches = CALENDAR_DF[
        (CALENDAR_DF["Malayalam_Month"] == mal_month) &
        (CALENDAR_DF["Malayalam_Date"] == mal_day)
    ]

    if kollam_year_raw and kollam_year_raw != "ALL":
        try:
            k_year = int(kollam_year_raw)
            matches = matches[matches["Kollavarsham_Year"] == k_year]
        except ValueError:
            pass

    if matches.empty:
        return jsonify({
            "found": False,
            "error": f"No 2027 calendar record found for {mal_month} {mal_day}."
        }), 404

    results = [serialize_day_row(row) for _, row in matches.iterrows()]
    return jsonify({"found": True, "results": results})


@app.route("/api/locations")
def api_locations():
    """Return verified Kerala festival location data filtered by district."""
    district = request.args.get("district", "ALL").strip()
    return jsonify(get_location_explorer_data(district))


@app.route("/download/pdf/<int:month_num>")
def download_pdf(month_num):
    """Download printable ReportLab PDF for the chosen 2027 month."""
    if month_num < 1 or month_num > 12:
        return "Invalid month number (1-12 expected).", 400
    pdf_buffer = build_month_pdf_bytes(month_num)
    filename = f"KERALYA_2027_{ENGLISH_MONTHS[month_num - 1]}.pdf"
    return send_file(
        pdf_buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename,
    )


# ---------------------------------------------------------------------------
# HTML TEMPLATE (RENDERED VIA FLASK render_template_string)
# ---------------------------------------------------------------------------
HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>KERALYA | കേരള്യ — 2027 Bilingual Calendar &amp; Festival Explorer</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@600;700&family=Noto+Sans+Malayalam:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="/style.css" />
</head>
<body>
  <!-- Top Navigation Bar -->
  <header class="top-nav">
    <div class="nav-inner">
      <div class="brand-mark" onclick="switchView('home')">
        <div class="brand-emblem" aria-hidden="true">🪔</div>
        <div>
          <div class="brand-title">KERALYA <span class="brand-sep">|</span> <span class="ml-text">കേരള്യ</span></div>
          <div class="brand-sub ml-text">കേരളത്തിന്റെ കാലവും സംസ്കാരവും • 2027</div>
        </div>
      </div>

      <nav class="nav-links" aria-label="Main Navigation">
        <button class="nav-btn active" data-view="home" onclick="switchView('home')">Home</button>
        <button class="nav-btn" data-view="search" onclick="switchView('search')">Festival Search</button>
        <button class="nav-btn" data-view="explorer" onclick="switchView('explorer')">Festival Explorer</button>
        <button class="nav-btn" data-view="converter" onclick="switchView('converter')">Date Converter</button>
        <button class="nav-btn" data-view="locations" onclick="switchView('locations')">Festival Locations</button>
      </nav>

      <a id="navPdfBtn" class="btn-pdf-nav" href="/download/pdf/1" title="Download currently selected month as PDF">
        <span>⬇</span> Download PDF
      </a>
    </div>
  </header>

  <main class="page-wrapper">
    <!-- ==================== VIEW 1: HOME ==================== -->
    <section id="view-home" class="view-section active">
      <!-- Cultural Banner -->
      <div class="hero-banner">
        <img class="hero-banner-img" src="/static/images/kerala_banner.jpg" alt="Traditional Kerala cultural banner featuring Nilavilakku, Kathakali artwork, palms, and floral garlands" />
        <div class="hero-banner-overlay"></div>
        <div class="hero-banner-content">
          <div class="hero-pill">✦ Kollavarsham 1202 – 1203 • Bilingual 2027 Edition ✦</div>
          <h1 class="hero-title">KERALYA <span class="brand-sep">|</span> <span class="ml-text">കേരള്യ</span></h1>
          <p class="hero-ml-sub ml-text">കേരളത്തിന്റെ കാലവും സംസ്കാരവും</p>
          <p class="hero-tagline">A Celebration of Kerala's Time &amp; Traditions</p>
        </div>
      </div>

      <!-- Quick Bilingual Festival Search Bar -->
      <div class="card quick-search-card">
        <div class="search-box-wrap">
          <label for="homeSearchInput" style="font-weight:700; color:var(--primary-green); white-space:nowrap;">
            Bilingual Festival Search:
          </label>
          <input
            type="text"
            id="homeSearchInput"
            class="search-input ml-text"
            placeholder="Search in English or Malayalam (e.g., Onam, Vishu, വിഷു, തിരുവോണം, Pooram)..."
            autocomplete="off"
          />
          <button class="btn-primary" onclick="openSearchViewWithQuery()">View All Results</button>
          <div id="homeSuggestions" class="suggestions-dropdown"></div>
        </div>
      </div>

      <!-- Central Calendar + Compact Right Sidebar -->
      <div class="home-grid">
        <!-- Left/Central Main Column: Monthly Calendar + Bottom Cultural Row -->
        <div class="left-main-stack">
          <div class="card card-gold-top">
            <div class="calendar-toolbar">
              <div class="calendar-title-group">
                <h2 id="calMonthHeading">January 2027</h2>
                <div id="calMalayalamSpan" class="calendar-ml-span ml-text">ധനു – മകരം • 1202</div>
              </div>

              <div class="calendar-controls">
                <button class="btn-secondary" onclick="changeMonth(-1)">◀ Prev</button>
                <select id="monthSelect" class="month-select" aria-label="Select Month" onchange="loadMonth(parseInt(this.value, 10))">
                  {% for idx, name in enumerate(english_months, start=1) %}
                  <option value="{{ idx }}">{{ name }} 2027</option>
                  {% endfor %}
                </select>
                <button class="btn-secondary" onclick="changeMonth(1)">Next ▶</button>
                <button class="btn-primary" onclick="goToToday()">Today</button>
              </div>
            </div>

            <div id="todayStatusNote" class="today-status-note"></div>

            <div id="calendarGrid" class="calendar-grid"></div>

            <div class="calendar-legend">
              <span class="legend-item"><span class="legend-swatch swatch-ordinary"></span> Ordinary Date</span>
              <span class="legend-item"><span class="legend-swatch swatch-sunday"></span> Sunday</span>
              <span class="legend-item"><span class="legend-swatch swatch-festival"></span> Festival / Observance</span>
              <span class="legend-item"><span class="legend-swatch swatch-holiday"></span> Public / Govt Holiday</span>
            </div>
          </div>

          <!-- Below Calendar: On This Day in Kerala + Festival of the Month -->
          <div class="cal-bottom-row">
            <!-- On This Day in Kerala -->
            <div class="card card-gold-top">
              <div class="section-heading">
                <h2>On This Day in Kerala</h2>
                <span class="badge badge-festival" id="onThisDayBadge">Live</span>
              </div>
              <div id="onThisDayContent"></div>
            </div>

            <!-- Festival of the Month -->
            <div class="card card-green-top">
              <div class="section-heading">
                <h2>Festival of the Month</h2>
                <span class="badge badge-holiday" id="featuredMonthBadge">January</span>
              </div>
              <div id="festivalOfMonthContent" class="featured-month-body"></div>
            </div>
          </div>
        </div>

        <!-- Right Sidebar: Selected Date Details + Compact Upcoming Festivals -->
        <div class="sidebar-stack">
          <!-- Selected Date Details -->
          <div class="card card-green-top date-detail-box" id="selectedDateCard">
            <div class="section-heading">
              <h2>Selected Date</h2>
              <span class="section-subtitle">Click any date</span>
            </div>
            <div id="selectedDateContent"></div>
          </div>

          <!-- Upcoming Festivals Countdown -->
          <div class="card card-gold-top">
            <div class="section-heading">
              <h2>Upcoming Festivals</h2>
              <span class="section-subtitle">Auto countdown</span>
            </div>
            <div id="upcomingList" class="upcoming-list"></div>
            <button class="btn-secondary" style="width:100%; margin-top:0.75rem;" onclick="switchView('explorer')">Browse All 2027 Festivals →</button>
          </div>
        </div>
      </div>
    </section>

    <!-- ==================== VIEW 2: BILINGUAL FESTIVAL SEARCH ==================== -->
    <section id="view-search" class="view-section">
      <div class="card card-gold-top">
        <div class="section-heading">
          <h2>Bilingual Festival Search (English &amp; മലയാളം)</h2>
          <button class="btn-secondary" onclick="switchView('home')">← Back to Calendar</button>
        </div>
        <p class="section-subtitle" style="margin-bottom:0.9rem;">
          Type any festival name in English or Malayalam — partial matches work in both languages (e.g., <strong>Vishu</strong>, <strong>വിഷു</strong>, <strong>Onam</strong>, <strong>തിരുവോണം</strong>, <strong>Pongala</strong>, <strong>ഈസ്റ്റർ</strong>).
        </p>
        <div class="search-box-wrap" style="margin-bottom:1.1rem;">
          <input
            type="text"
            id="fullSearchInput"
            class="search-input ml-text"
            placeholder="Search 2027 festivals in English or Malayalam..."
            autocomplete="off"
          />
          <button class="btn-secondary" onclick="document.getElementById('fullSearchInput').value=''; runFullSearch('');">Clear</button>
        </div>
        <div id="searchResultsInfo" class="section-subtitle" style="margin-bottom:0.85rem;"></div>
        <div id="searchResultsGrid" class="festival-grid"></div>
      </div>
    </section>

    <!-- ==================== VIEW 3: FESTIVAL EXPLORER & DETAILS ==================== -->
    <section id="view-explorer" class="view-section">
      <!-- Detailed Spotlight Panel -->
      <div class="card card-gold-top" style="margin-bottom:1.35rem;" id="festivalDetailPanel">
        <div class="section-heading">
          <h2>Festival Information</h2>
          <button class="btn-secondary" onclick="switchView('home')">← Back to Calendar</button>
        </div>
        <div id="festivalDetailBody"></div>
      </div>

      <!-- Browse All Festivals -->
      <div class="card">
        <div class="section-heading">
          <h2>Explore All 2027 Kerala Festivals &amp; Observances</h2>
          <span class="section-subtitle" id="explorerCountLabel"></span>
        </div>
        <div class="filter-bar">
          <select id="explorerCategoryFilter" class="month-select" onchange="renderExplorerGrid()">
            <option value="ALL">All Categories</option>
          </select>
          <select id="explorerMonthFilter" class="month-select" onchange="renderExplorerGrid()">
            <option value="ALL">All Months (2027)</option>
            {% for idx, name in enumerate(english_months, start=1) %}
            <option value="{{ idx }}">{{ name }}</option>
            {% endfor %}
          </select>
        </div>
        <div id="explorerGrid" class="festival-grid"></div>
      </div>
    </section>

    <!-- ==================== VIEW 4: MALAYALAM DATE CONVERTER ==================== -->
    <section id="view-converter" class="view-section">
      <div class="card card-gold-top" style="margin-bottom:1.25rem;">
        <div class="section-heading">
          <h2>Malayalam Date Converter (2027 Dataset)</h2>
          <button class="btn-secondary" onclick="switchView('home')">← Back to Calendar</button>
        </div>
        <p class="section-subtitle">
          Exact bidirectional conversion powered directly by <code>calendar_2027.csv</code> (no approximate formulas).
        </p>
      </div>

      <div class="converter-grid">
        <!-- English -> Malayalam -->
        <div class="card card-green-top">
          <h3 style="color:var(--primary-green); margin-bottom:0.85rem;">English Date → Malayalam Date</h3>
          <div class="form-group">
            <label for="convEnglishDate">Select 2027 English Date</label>
            <input type="date" id="convEnglishDate" class="form-control" min="2027-01-01" max="2027-12-31" value="2027-04-15" />
          </div>
          <button class="btn-primary" onclick="convertEnglishToMalayalam()">Convert to Malayalam Date</button>
          <div id="engToMalResult" class="conversion-result"></div>
        </div>

        <!-- Malayalam -> English -->
        <div class="card card-green-top">
          <h3 style="color:var(--primary-green); margin-bottom:0.85rem;">Malayalam Date → English Date</h3>
          <div class="form-group">
            <label for="convMalMonth">Malayalam Month (മലയാള മാസം)</label>
            <select id="convMalMonth" class="form-control ml-text">
              {% for m in malayalam_months %}
              <option value="{{ m }}" {% if m == 'ചിങ്ങം' %}selected{% endif %}>{{ m }} ({{ malayalam_month_english[m] }})</option>
              {% endfor %}
            </select>
          </div>
          <div style="display:grid; grid-template-columns:1fr 1fr; gap:0.75rem;">
            <div class="form-group">
              <label for="convMalDay">Malayalam Day (1–32)</label>
              <input type="number" id="convMalDay" class="form-control" min="1" max="32" value="1" />
            </div>
            <div class="form-group">
              <label for="convKollamYear">Kollavarsham Year</label>
              <select id="convKollamYear" class="form-control">
                <option value="ALL">Any (1202 / 1203)</option>
                <option value="1202">1202</option>
                <option value="1203">1203</option>
              </select>
            </div>
          </div>
          <button class="btn-primary" onclick="convertMalayalamToEnglish()">Find English Date</button>
          <div id="malToEngResult" class="conversion-result"></div>
        </div>
      </div>
    </section>

    <!-- ==================== VIEW 5: KERALA FESTIVAL LOCATION EXPLORER ==================== -->
    <section id="view-locations" class="view-section">
      <div class="card card-gold-top" style="margin-bottom:1.25rem;">
        <div class="section-heading">
          <h2>Kerala Festival Location Explorer</h2>
          <button class="btn-secondary" onclick="switchView('home')">← Back to Calendar</button>
        </div>
        <p class="section-subtitle">
          Click any district on the Kerala map or use the filter below to explore verified festival locations. Districts without a specific venue entry in the dataset are shown honestly.
        </p>
      </div>

      <div class="locations-layout">
        <!-- Interactive SVG Kerala District Map -->
        <div class="kerala-map-box">
          <h3 style="color:var(--primary-green); font-size:1.05rem; margin-bottom:0.5rem;">Interactive Kerala Districts Map</h3>
          <p style="font-size:0.78rem; color:var(--text-muted); margin-bottom:0.75rem;">
            Darker green districts have verified location-specific 2027 festival entries.
          </p>
          <svg class="kerala-svg" viewBox="0 0 260 520" role="img" aria-label="Interactive map of Kerala's 14 districts">
            <!-- Kasaragod -->
            <polygon class="district-shape" data-district="Kasaragod" points="35,14 78,12 92,45 48,54" onclick="selectDistrict('Kasaragod')" />
            <text class="district-label" x="50" y="36">Kasaragod</text>
            <!-- Kannur -->
            <polygon class="district-shape" data-district="Kannur" points="48,54 92,45 112,86 78,108 58,92" onclick="selectDistrict('Kannur')" />
            <text class="district-label" x="66" y="79">Kannur</text>
            <!-- Wayanad -->
            <polygon class="district-shape" data-district="Wayanad" points="112,86 154,78 164,114 122,126 98,106" onclick="selectDistrict('Wayanad')" />
            <text class="district-label" x="112" y="106">Wayanad</text>
            <!-- Kozhikode -->
            <polygon class="district-shape" data-district="Kozhikode" points="78,108 112,86 122,126 116,158 84,154" onclick="selectDistrict('Kozhikode')" />
            <text class="district-label" x="85" y="135">Kozhikode</text>
            <!-- Malappuram -->
            <polygon class="district-shape" data-district="Malappuram" points="84,154 116,158 144,154 148,198 102,202 88,180" onclick="selectDistrict('Malappuram')" />
            <text class="district-label" x="95" y="180">Malappuram</text>
            <!-- Palakkad -->
            <polygon class="district-shape" data-district="Palakkad" points="144,154 198,162 212,218 164,242 148,198" onclick="selectDistrict('Palakkad')" />
            <text class="district-label" x="155" y="200">Palakkad</text>
            <!-- Thrissur -->
            <polygon class="district-shape" data-district="Thrissur" points="102,202 148,198 164,242 152,272 108,266" onclick="selectDistrict('Thrissur')" />
            <text class="district-label" x="114" y="238">Thrissur</text>
            <!-- Ernakulam -->
            <polygon class="district-shape" data-district="Ernakulam" points="108,266 152,272 164,314 116,324 106,296" onclick="selectDistrict('Ernakulam')" />
            <text class="district-label" x="114" y="298">Ernakulam</text>
            <!-- Idukki -->
            <polygon class="district-shape" data-district="Idukki" points="152,272 204,254 222,326 184,364 164,314" onclick="selectDistrict('Idukki')" />
            <text class="district-label" x="174" y="310">Idukki</text>
            <!-- Kottayam -->
            <polygon class="district-shape" data-district="Kottayam" points="116,324 164,314 176,356 134,368 122,348" onclick="selectDistrict('Kottayam')" />
            <text class="district-label" x="128" y="346">Kottayam</text>
            <!-- Alappuzha -->
            <polygon class="district-shape" data-district="Alappuzha" points="106,324 122,348 134,368 126,408 106,398 102,354" onclick="selectDistrict('Alappuzha')" />
            <text class="district-label" x="103" y="376">Alappuzha</text>
            <!-- Pathanamthitta -->
            <polygon class="district-shape" data-district="Pathanamthitta" points="134,368 184,364 198,402 144,412" onclick="selectDistrict('Pathanamthitta')" />
            <text class="district-label" x="139" y="392">Pathanamthitta</text>
            <!-- Kollam -->
            <polygon class="district-shape" data-district="Kollam" points="126,408 144,412 192,402 190,446 136,448" onclick="selectDistrict('Kollam')" />
            <text class="district-label" x="144" y="432">Kollam</text>
            <!-- Thiruvananthapuram -->
            <polygon class="district-shape" data-district="Thiruvananthapuram" points="136,448 190,446 204,496 164,504" onclick="selectDistrict('Thiruvananthapuram')" />
            <text class="district-label" x="132" y="480">Thiruvananthapuram</text>
          </svg>
          <button class="btn-secondary" style="margin-top:0.85rem; width:100%;" onclick="selectDistrict('ALL')">Show All Verified Locations</button>
        </div>

        <!-- District Filter & Location Results -->
        <div class="card">
          <div class="filter-bar">
            <label for="districtSelect" style="font-weight:700; color:var(--primary-green);">Filter by District:</label>
            <select id="districtSelect" class="month-select" onchange="selectDistrict(this.value)">
              <option value="ALL">All Districts with Verified Venues</option>
              {% for d in districts %}
              <option value="{{ d }}">{{ d }}</option>
              {% endfor %}
            </select>
          </div>
          <div id="locationResultsContainer"></div>
        </div>
      </div>
    </section>
  </main>

  <footer class="site-footer">
    <strong>KERALYA | കേരള്യ</strong> — Bilingual Calendar &amp; Festival Explorer (2027) • Built with Python, Flask, Pandas &amp; ReportLab •
    Data strictly preserved from <code>calendar_2027.csv</code>
  </footer>

  <script>
    const INITIAL_MONTH = {{ initial_month }};
    const INITIAL_MONTH_DATA = {{ initial_month_data_json | safe }};
    const TODAY_STR = "{{ today_str }}";
    const ALL_FESTIVALS = {{ all_festivals_json | safe }};

    let currentMonth = INITIAL_MONTH;
    let currentMonthData = null;
    let selectedDateStr = null;

    // ---------------------------------------------------------------------
    // VIEW SWITCHING
    // ---------------------------------------------------------------------
    function switchView(viewName) {
      document.querySelectorAll('.view-section').forEach(sec => sec.classList.remove('active'));
      document.getElementById('view-' + viewName).classList.add('active');

      document.querySelectorAll('.nav-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.view === viewName);
      });

      if (viewName === 'search') {
        runFullSearch(document.getElementById('fullSearchInput').value || '');
      } else if (viewName === 'explorer') {
        renderExplorerGrid();
      } else if (viewName === 'locations') {
        selectDistrict(document.getElementById('districtSelect').value || 'ALL');
      }
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }

    // ---------------------------------------------------------------------
    // CENTRAL MONTHLY CALENDAR & FESTIVAL OF THE MONTH
    // ---------------------------------------------------------------------
    function applyMonthData(data, targetDateStr = null) {
      currentMonthData = data;
      currentMonth = data.month_number;
      document.getElementById('monthSelect').value = String(data.month_number);
      document.getElementById('navPdfBtn').href = '/download/pdf/' + data.month_number;

      document.getElementById('calMonthHeading').textContent = data.english_month + ' ' + data.year;
      document.getElementById('calMalayalamSpan').textContent =
        data.malayalam_months_span + ' • Kollavarsham ' + data.kollavarsham_span;

      renderCalendarGrid(data);
      renderFestivalOfMonth(data);

      // Select requested date, or today if in this month, or first day of month
      let defaultDay = data.days[0];
      if (targetDateStr) {
        const found = data.days.find(d => d.english_date === targetDateStr);
        if (found) defaultDay = found;
      } else {
        const todayMatch = data.days.find(d => d.english_date === TODAY_STR);
        if (todayMatch) defaultDay = todayMatch;
      }
      if (defaultDay) {
        selectCalendarDate(defaultDay.english_date);
      }
    }

    async function loadMonth(monthNum, targetDateStr = null) {
      const res = await fetch('/api/month/' + monthNum);
      const data = await res.json();
      applyMonthData(data, targetDateStr);
    }

    function renderFestivalOfMonth(monthData) {
      const badgeEl = document.getElementById('featuredMonthBadge');
      const box = document.getElementById('festivalOfMonthContent');
      badgeEl.textContent = monthData.english_month;

      const fest = monthData.festival_of_the_month;
      if (!fest) {
        box.innerHTML = '<p class="section-subtitle">No featured festival listed for this month.</p>';
        return;
      }
      const fd = fest.festival_details;
      box.innerHTML = `
        <div class="featured-month-media">
          <img class="featured-month-img" src="${fd.image}" alt="${escapeHtml(fd.english_name)}" />
          <div style="min-width:0;">
            <div style="font-weight:700; font-size:1rem; color:var(--primary-green); line-height:1.25;">${escapeHtml(fd.english_name)}</div>
            <div class="ml-text" style="font-weight:700; color:var(--kerala-gold-dark); font-size:0.9rem; margin-top:0.15rem;">${escapeHtml(fest.festival_or_event)}</div>
            <div style="font-size:0.8rem; color:var(--text-muted); margin-top:0.2rem;">
              ${fest.english_date} • <span class="ml-text">${fest.malayalam_month} ${fest.malayalam_date}</span>
            </div>
          </div>
        </div>
        <p style="font-size:0.85rem; color:var(--text-main); line-height:1.45;">${escapeHtml(fd.short_description)}</p>
        <div style="display:flex; gap:0.5rem; margin-top:auto;">
          <button class="btn-primary" style="flex:1;" onclick="openFestivalDetail('${fest.english_date}')">Read More</button>
          <button class="btn-secondary" onclick="selectCalendarDate('${fest.english_date}')">Highlight Date</button>
        </div>
      `;
    }

    function changeMonth(delta) {
      let next = currentMonth + delta;
      if (next < 1) next = 12;
      if (next > 12) next = 1;
      document.getElementById('todayStatusNote').classList.remove('visible');
      loadMonth(next);
    }

    function goToToday() {
      const noteEl = document.getElementById('todayStatusNote');
      if (TODAY_STR.startsWith('2027-')) {
        const monthPart = parseInt(TODAY_STR.split('-')[1], 10);
        noteEl.classList.remove('visible');
        loadMonth(monthPart, TODAY_STR);
      } else {
        noteEl.textContent =
          'Today (' + TODAY_STR + ') is outside the 2027 dataset. Showing January 2027 — all 365 dates of 2027 are available.';
        noteEl.classList.add('visible');
        loadMonth(1, '2027-01-01');
      }
    }

    function renderCalendarGrid(data) {
      const grid = document.getElementById('calendarGrid');
      const headers = [
        ['Sun', 'ഞായർ', true],
        ['Mon', 'തിങ്കൾ', false],
        ['Tue', 'ചൊവ്വ', false],
        ['Wed', 'ബുധൻ', false],
        ['Thu', 'വ്യാഴം', false],
        ['Fri', 'വെള്ളി', false],
        ['Sat', 'ശനി', false],
      ];

      let html = '';
      for (const [en, ml, isSun] of headers) {
        html += `<div class="weekday-header ${isSun ? 'sunday-head' : ''}">
          ${en}<span class="weekday-ml ml-text">${ml}</span>
        </div>`;
      }

      for (let i = 0; i < data.leading_empty; i++) {
        html += `<div class="cal-cell empty" aria-hidden="true"></div>`;
      }

      for (const day of data.days) {
        const classes = ['cal-cell'];
        if (day.is_sunday) classes.push('is-sunday');
        if (day.has_festival) classes.push('is-festival');
        if (day.is_holiday) classes.push('is-holiday');
        if (day.english_date === selectedDateStr) classes.push('selected');

        const isToday = day.english_date === TODAY_STR;
        const dots = [];
        if (day.has_festival) dots.push('<span class="ind-dot dot-festival" title="Festival/Event"></span>');
        if (day.is_holiday) dots.push('<span class="ind-dot dot-holiday" title="Holiday"></span>');
        if (day.is_sunday) dots.push('<span class="ind-dot dot-sunday" title="Sunday"></span>');

        html += `
          <button type="button" class="${classes.join(' ')}" data-date="${day.english_date}" onclick="selectCalendarDate('${day.english_date}')">
            <div class="cell-top">
              <span class="eng-day-num">${day.day_number}</span>
              <span class="mal-date-badge ml-text">${day.malayalam_month} ${day.malayalam_date}</span>
            </div>
            ${day.has_festival ? `<div class="cell-festival ml-text" title="${escapeHtml(day.festival_or_event)}">${escapeHtml(day.festival_or_event)}</div>` : '<div></div>'}
            <div class="cell-indicators">
              <div class="dot-group">${dots.join('')}</div>
              ${isToday ? '<span class="today-chip">Today</span>' : ''}
            </div>
          </button>
        `;
      }

      const totalCells = data.leading_empty + data.days.length;
      const trailing = (7 - (totalCells % 7)) % 7;
      for (let i = 0; i < trailing; i++) {
        html += `<div class="cal-cell empty" aria-hidden="true"></div>`;
      }

      grid.innerHTML = html;
    }

    function selectCalendarDate(dateStr) {
      selectedDateStr = dateStr;
      document.querySelectorAll('.cal-cell[data-date]').forEach(el => {
        el.classList.toggle('selected', el.dataset.date === dateStr);
      });
      if (!currentMonthData) return;
      const day = currentMonthData.days.find(d => d.english_date === dateStr);
      if (!day) return;

      const badge = day.has_festival
        ? `<span class="badge badge-festival">Festival / Event</span>`
        : day.is_holiday
        ? `<span class="badge badge-holiday">Holiday</span>`
        : `<span class="badge badge-ordinary">Ordinary Date</span>`;

      let festBox = '';
      if (day.has_festival) {
        const fd = day.festival_details;
        festBox = `
          <div style="margin-top:0.8rem; padding:0.75rem; background:#FFFDF9; border:1px solid var(--kerala-gold); border-radius:10px;">
            <div style="font-weight:700; color:var(--primary-green); font-size:0.95rem;">${escapeHtml(fd.english_name)}</div>
            <div class="ml-text" style="font-weight:600; color:var(--kerala-gold-dark); font-size:0.92rem;">${escapeHtml(day.festival_or_event)}</div>
            <p style="font-size:0.82rem; color:var(--text-muted); margin:0.4rem 0 0.6rem;">${escapeHtml(fd.short_description)}</p>
            <button class="btn-primary" style="width:100%;" onclick="openFestivalDetail('${day.english_date}')">View Full Festival Details</button>
          </div>
        `;
      }

      document.getElementById('selectedDateContent').innerHTML = `
        <div class="detail-date-hero">
          <div>
            <div class="eng-big">${day.english_month} ${day.day_number}, ${day.year}</div>
            <div style="font-size:0.84rem; opacity:0.9;">${day.english_day}</div>
          </div>
          <div style="text-align:right;">
            <div class="mal-big ml-text">${day.malayalam_month} ${day.malayalam_date}</div>
            <div class="ml-text" style="font-size:0.82rem; color:#FFFDF8;">${day.malayalam_day} • ${day.kollavarsham_year}</div>
          </div>
        </div>
        <div style="margin-bottom:0.65rem;">${badge}</div>
        <div class="detail-row"><span class="detail-label">English Date</span><span class="detail-val">${day.english_date}</span></div>
        <div class="detail-row"><span class="detail-label">Malayalam Month</span><span class="detail-val ml-text">${day.malayalam_month} (${day.malayalam_month_en})</span></div>
        <div class="detail-row"><span class="detail-label">Kollavarsham</span><span class="detail-val">${day.kollavarsham_year}</span></div>
        <div class="detail-row"><span class="detail-label">Holiday Status</span><span class="detail-val">${day.is_holiday ? 'Yes' : 'No'}${day.holiday_or_event_type ? ' (' + escapeHtml(day.holiday_or_event_type) + ')' : ''}</span></div>
        ${festBox}
      `;
    }

    // ---------------------------------------------------------------------
    // ON THIS DAY & UPCOMING FESTIVALS
    // ---------------------------------------------------------------------
    async function loadOnThisDay() {
      const res = await fetch('/api/on-this-day');
      const data = await res.json();
      const box = document.getElementById('onThisDayContent');

      let html = '';
      if (data.in_dataset) {
        const d = data.day_data;
        html += `
          <div class="detail-row"><span class="detail-label">English Date</span><span class="detail-val">${data.formatted_date} (${data.weekday})</span></div>
          <div class="detail-row"><span class="detail-label">Malayalam Date</span><span class="detail-val ml-text">${d.malayalam_date} (${d.malayalam_day})</span></div>
          <div class="detail-row"><span class="detail-label">Malayalam Month</span><span class="detail-val ml-text">${d.malayalam_month} (${d.malayalam_month_en})</span></div>
          <div class="detail-row"><span class="detail-label">Kollavarsham Year</span><span class="detail-val">${d.kollavarsham_year}</span></div>
          <div class="detail-row"><span class="detail-label">Festival / Event</span><span class="detail-val ml-text">${d.has_festival ? escapeHtml(d.festival_or_event) : 'No festival listed today'}</span></div>
        `;
      } else {
        document.getElementById('onThisDayBadge').textContent = '2027 Dataset';
        html += `
          <div class="detail-row"><span class="detail-label">Current English Date</span><span class="detail-val">${data.formatted_date} (${data.weekday})</span></div>
          <div class="detail-row"><span class="detail-label">Malayalam Date</span><span class="detail-val">Not in 2027 dataset</span></div>
          <div class="detail-row"><span class="detail-label">Malayalam Month</span><span class="detail-val">2027 calendar begins <span class="ml-text">ധനു</span> 17</span></div>
          <div class="detail-row"><span class="detail-label">Kollavarsham Year</span><span class="detail-val">2027 covers 1202 – 1203</span></div>
          <div class="detail-row"><span class="detail-label">Festival Info</span><span class="detail-val">See upcoming 2027 festival below</span></div>
        `;
      }

      if (data.next_festival) {
        const nf = data.next_festival;
        const daysLabel = nf.days_remaining === 0 ? 'Today' : nf.days_remaining === 1 ? '1 day remaining' : nf.days_remaining + ' days remaining';
        html += `
          <div style="margin-top:0.65rem; padding:0.6rem 0.75rem; background:var(--kerala-gold-soft); border:1px solid var(--kerala-gold); border-radius:10px; cursor:pointer;"
               onclick="openFestivalDetail('${nf.english_date}')">
            <div style="font-size:0.72rem; font-weight:700; color:var(--kerala-gold-dark); text-transform:uppercase;">Next Upcoming Festival</div>
            <div style="font-weight:700; color:var(--primary-green); font-size:0.92rem;">${escapeHtml(nf.festival_details.english_name)}</div>
            <div class="ml-text" style="font-size:0.82rem;">${escapeHtml(nf.festival_or_event)} • ${nf.english_date} (${daysLabel})</div>
          </div>
        `;
      }
      box.innerHTML = html;
    }

    async function loadUpcomingFestivals() {
      const res = await fetch('/api/upcoming');
      const data = await res.json();
      const container = document.getElementById('upcomingList');

      if (!data.upcoming.length) {
        container.innerHTML = '<p class="section-subtitle">No upcoming 2027 festivals remaining after today.</p>';
        return;
      }

      container.innerHTML = data.upcoming.slice(0, 5).map(item => {
        const daysText = item.days_remaining === 0 ? 'Today' : item.days_remaining === 1 ? '1 day left' : item.days_remaining + ' days left';
        return `
          <div class="upcoming-item" onclick="openFestivalDetail('${item.english_date}')">
            <div style="min-width:0;">
              <div class="upcoming-title">${escapeHtml(item.festival_details.english_name)}</div>
              <div class="upcoming-ml ml-text">${escapeHtml(item.festival_or_event)}</div>
              <div class="upcoming-meta">${item.english_date} • <span class="ml-text">${item.malayalam_month} ${item.malayalam_date}</span></div>
            </div>
            <span class="countdown-pill">${daysText}</span>
          </div>
        `;
      }).join('');
    }

    // ---------------------------------------------------------------------
    // BILINGUAL FESTIVAL SEARCH
    // ---------------------------------------------------------------------
    const homeSearchInput = document.getElementById('homeSearchInput');
    const homeSuggestions = document.getElementById('homeSuggestions');

    homeSearchInput.addEventListener('input', async function () {
      const q = this.value.trim();
      if (!q) {
        homeSuggestions.classList.remove('open');
        homeSuggestions.innerHTML = '';
        return;
      }
      const res = await fetch('/api/search?q=' + encodeURIComponent(q));
      const data = await res.json();
      if (!data.results.length) {
        homeSuggestions.innerHTML = '<div class="suggestion-item"><span>No matching 2027 festivals found.</span></div>';
        homeSuggestions.classList.add('open');
        return;
      }
      homeSuggestions.innerHTML = data.results.slice(0, 8).map(item => `
        <div class="suggestion-item" onclick="selectSearchSuggestion('${item.english_date}')">
          <div>
            <div style="font-weight:700; color:var(--primary-green);">${escapeHtml(item.festival_details.english_name)}</div>
            <div class="ml-text" style="font-size:0.85rem; color:var(--text-muted);">${escapeHtml(item.festival_or_event)}</div>
          </div>
          <div style="text-align:right; font-size:0.8rem;">
            <div><strong>${item.english_date}</strong></div>
            <div class="ml-text">${item.malayalam_month} ${item.malayalam_date}</div>
          </div>
        </div>
      `).join('');
      homeSuggestions.classList.add('open');
    });

    document.addEventListener('click', (e) => {
      if (!e.target.closest('.search-box-wrap')) {
        homeSuggestions.classList.remove('open');
      }
    });

    function selectSearchSuggestion(dateStr) {
      homeSuggestions.classList.remove('open');
      openFestivalDetail(dateStr);
    }

    function openSearchViewWithQuery() {
      const q = homeSearchInput.value.trim();
      document.getElementById('fullSearchInput').value = q;
      switchView('search');
      runFullSearch(q);
    }

    document.getElementById('fullSearchInput').addEventListener('input', function () {
      runFullSearch(this.value.trim());
    });

    async function runFullSearch(q) {
      const res = await fetch('/api/search?q=' + encodeURIComponent(q));
      const data = await res.json();
      document.getElementById('searchResultsInfo').textContent =
        q ? `Found ${data.count} matching festival/event(s) for "${q}"` : `Showing all ${data.count} festivals & events in 2027`;

      const grid = document.getElementById('searchResultsGrid');
      if (!data.results.length) {
        grid.innerHTML = '<p class="section-subtitle">No matching festivals found. Try another English or Malayalam keyword.</p>';
        return;
      }
      grid.innerHTML = data.results.map(renderFestivalCard).join('');
    }

    // ---------------------------------------------------------------------
    // FESTIVAL EXPLORER & DETAILS
    // ---------------------------------------------------------------------
    function renderFestivalCard(item) {
      const fd = item.festival_details;
      return `
        <article class="festival-card" onclick="openFestivalDetail('${item.english_date}')">
          <img src="${fd.image}" alt="${escapeHtml(fd.english_name)}" loading="lazy" />
          <div class="festival-card-body">
            <div style="display:flex; justify-content:space-between; gap:0.5rem; align-items:center;">
              <span class="badge badge-festival">${escapeHtml(fd.category)}</span>
              ${item.is_holiday ? '<span class="badge badge-holiday">Holiday</span>' : ''}
            </div>
            <h3 style="color:var(--primary-green); font-size:1.05rem; margin-top:0.2rem;">${escapeHtml(fd.english_name)}</h3>
            <div class="ml-text" style="font-weight:700; color:var(--kerala-gold-dark); font-size:0.92rem;">${escapeHtml(item.festival_or_event)}</div>
            <div style="font-size:0.82rem; color:var(--text-muted); margin-top:auto; padding-top:0.4rem;">
              📅 ${item.english_date} (${item.english_day})<br/>
              🌴 <span class="ml-text">${item.malayalam_month} ${item.malayalam_date}, ${item.kollavarsham_year}</span>
            </div>
          </div>
        </article>
      `;
    }

    function openFestivalDetail(dateStr) {
      const item = ALL_FESTIVALS.find(f => f.english_date === dateStr);
      if (!item) return;
      const fd = item.festival_details;

      let locHtml = '<span style="color:var(--text-muted);">Observed statewide / no single district-specific venue listed.</span>';
      if (fd.locations && fd.locations.length) {
        locHtml = fd.locations.map(l =>
          `<div><strong>${escapeHtml(l.district)}</strong> — ${escapeHtml(l.specific_location)}</div>`
        ).join('');
      }

      document.getElementById('festivalDetailBody').innerHTML = `
        <div class="festival-spotlight">
          <img class="festival-artwork" src="${fd.image}" alt="${escapeHtml(fd.english_name)}" />
          <div>
            <div style="display:flex; flex-wrap:wrap; gap:0.45rem; margin-bottom:0.5rem;">
              <span class="badge badge-festival">${escapeHtml(fd.category)}</span>
              ${item.is_holiday ? '<span class="badge badge-holiday">Holiday</span>' : '<span class="badge badge-ordinary">Observance / Working Day</span>'}
            </div>
            <h3 style="font-family:'Cormorant Garamond', Georgia, serif; font-size:1.8rem; color:var(--primary-green); line-height:1.15;">
              ${escapeHtml(fd.english_name)}
            </h3>
            <div class="ml-text" style="font-size:1.15rem; font-weight:700; color:var(--kerala-gold-dark); margin:0.25rem 0 0.75rem;">
              ${escapeHtml(item.festival_or_event)}
            </div>
            <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(180px, 1fr)); gap:0.6rem; background:var(--bg-ivory); padding:0.75rem; border-radius:10px; border:1px solid var(--border-soft); margin-bottom:0.85rem; font-size:0.86rem;">
              <div><strong>English Date:</strong><br/>${item.english_date} (${item.english_day})</div>
              <div><strong>Malayalam Date:</strong><br/><span class="ml-text">${item.malayalam_month} ${item.malayalam_date} (${item.malayalam_month_en})</span></div>
              <div><strong>Kollavarsham:</strong><br/>${item.kollavarsham_year}</div>
              <div><strong>Type:</strong><br/>${escapeHtml(item.holiday_or_event_type || 'Festival')}</div>
            </div>
            <p style="margin-bottom:0.65rem;"><strong>Overview:</strong> ${escapeHtml(fd.short_description)}</p>
            <p style="margin-bottom:0.65rem;"><strong>Cultural Significance:</strong> ${escapeHtml(fd.cultural_significance)}</p>
            <div style="margin-bottom:0.85rem; font-size:0.9rem;"><strong>Notable Location(s):</strong> ${locHtml}</div>
            <button class="btn-secondary" onclick="jumpToCalendarDate('${item.english_date}', ${item.month_number})">Show on Monthly Calendar</button>
          </div>
        </div>
      `;
      switchView('explorer');
    }

    function jumpToCalendarDate(dateStr, monthNum) {
      switchView('home');
      loadMonth(monthNum, dateStr);
    }

    function populateExplorerCategories() {
      const catSelect = document.getElementById('explorerCategoryFilter');
      const categories = [...new Set(ALL_FESTIVALS.map(f => f.festival_details.category))];
      categories.forEach(cat => {
        const opt = document.createElement('option');
        opt.value = cat;
        opt.textContent = cat;
        catSelect.appendChild(opt);
      });
    }

    function renderExplorerGrid() {
      const cat = document.getElementById('explorerCategoryFilter').value;
      const mon = document.getElementById('explorerMonthFilter').value;
      const filtered = ALL_FESTIVALS.filter(item => {
        const catOk = cat === 'ALL' || item.festival_details.category === cat;
        const monOk = mon === 'ALL' || String(item.month_number) === mon;
        return catOk && monOk;
      });
      document.getElementById('explorerCountLabel').textContent = `${filtered.length} item(s)`;
      document.getElementById('explorerGrid').innerHTML = filtered.length
        ? filtered.map(renderFestivalCard).join('')
        : '<p class="section-subtitle">No festivals match the selected filter.</p>';
    }

    // ---------------------------------------------------------------------
    // MALAYALAM DATE CONVERTER
    // ---------------------------------------------------------------------
    async function convertEnglishToMalayalam() {
      const dateVal = document.getElementById('convEnglishDate').value;
      const out = document.getElementById('engToMalResult');
      if (!dateVal) {
        out.innerHTML = '<span style="color:#8C3B2B;">Please select a date in 2027.</span>';
        return;
      }
      const res = await fetch('/api/convert/to-malayalam?date=' + encodeURIComponent(dateVal));
      const data = await res.json();
      if (!data.found) {
        out.innerHTML = `<span style="color:#8C3B2B;">${escapeHtml(data.error)}</span>`;
        return;
      }
      const d = data.result;
      out.innerHTML = `
        <div class="detail-row"><span class="detail-label">English Date</span><span class="detail-val">${d.english_date} (${d.english_day})</span></div>
        <div class="detail-row"><span class="detail-label">Malayalam Date</span><span class="detail-val ml-text">${d.malayalam_month} ${d.malayalam_date}</span></div>
        <div class="detail-row"><span class="detail-label">Malayalam Weekday</span><span class="detail-val ml-text">${d.malayalam_day}</span></div>
        <div class="detail-row"><span class="detail-label">Malayalam Month</span><span class="detail-val ml-text">${d.malayalam_month} (${d.malayalam_month_en})</span></div>
        <div class="detail-row"><span class="detail-label">Kollavarsham Year</span><span class="detail-val">${d.kollavarsham_year}</span></div>
        ${d.has_festival ? `<div class="detail-row"><span class="detail-label">Festival / Event</span><span class="detail-val ml-text">${escapeHtml(d.festival_or_event)}</span></div>` : ''}
      `;
    }

    async function convertMalayalamToEnglish() {
      const month = document.getElementById('convMalMonth').value;
      const day = document.getElementById('convMalDay').value;
      const year = document.getElementById('convKollamYear').value;
      const out = document.getElementById('malToEngResult');

      const res = await fetch(
        '/api/convert/to-english?month=' + encodeURIComponent(month) +
        '&day=' + encodeURIComponent(day) +
        '&year=' + encodeURIComponent(year)
      );
      const data = await res.json();
      if (!data.found) {
        out.innerHTML = `<span style="color:#8C3B2B;">${escapeHtml(data.error)}</span>`;
        return;
      }
      out.innerHTML = data.results.map(d => `
        <div style="padding:0.55rem 0; border-bottom:1px dashed var(--border-soft);">
          <div class="detail-row"><span class="detail-label">English Date</span><span class="detail-val"><strong>${d.english_date}</strong> (${d.english_day})</span></div>
          <div class="detail-row"><span class="detail-label">Malayalam</span><span class="detail-val ml-text">${d.malayalam_month} ${d.malayalam_date} (${d.malayalam_day}) • ${d.kollavarsham_year}</span></div>
          ${d.has_festival ? `<div class="detail-row"><span class="detail-label">Festival / Event</span><span class="detail-val ml-text">${escapeHtml(d.festival_or_event)}</span></div>` : ''}
        </div>
      `).join('');
    }

    // ---------------------------------------------------------------------
    // KERALA FESTIVAL LOCATION EXPLORER
    // ---------------------------------------------------------------------
    async function selectDistrict(districtName) {
      document.getElementById('districtSelect').value = districtName;
      const res = await fetch('/api/locations?district=' + encodeURIComponent(districtName));
      const data = await res.json();

      // Highlight SVG districts
      document.querySelectorAll('.district-shape').forEach(shape => {
        const dName = shape.dataset.district;
        const count = data.district_counts[dName] || 0;
        shape.classList.toggle('has-festival', count > 0);
        shape.classList.toggle('selected', dName === districtName);
      });

      const container = document.getElementById('locationResultsContainer');
      if (!data.entries.length) {
        container.innerHTML = `
          <div style="padding:1rem; background:var(--bg-ivory); border:1px solid var(--kerala-gold); border-radius:12px;">
            <h3 style="color:var(--primary-green); margin-bottom:0.35rem;">${escapeHtml(districtName)}</h3>
            <p style="color:var(--text-muted); font-size:0.9rem;">
              Location-specific festival venue information for <strong>${escapeHtml(districtName)}</strong> is not yet available in our verified 2027 dataset.
              Statewide Kerala celebrations such as <strong>Vishu</strong>, <strong>Onam (Thiruvonam)</strong>, and <strong>Kerala Piravi</strong> are celebrated across ${escapeHtml(districtName)} as well.
            </p>
          </div>
        `;
        return;
      }

      container.innerHTML = `
        <h3 style="color:var(--primary-green); margin-bottom:0.75rem;">
          ${districtName === 'ALL' ? 'Verified District-Specific Festival Locations (2027)' : escapeHtml(districtName) + ' — Verified Festival Locations'}
        </h3>
        <div class="festival-grid">
          ${data.entries.map(entry => {
            const f = entry.festival;
            const fd = f.festival_details;
            return `
              <article class="festival-card" onclick="openFestivalDetail('${f.english_date}')">
                <img src="${fd.image}" alt="${escapeHtml(fd.english_name)}" loading="lazy" />
                <div class="festival-card-body">
                  <span class="badge badge-holiday">${escapeHtml(entry.district)}</span>
                  <h4 style="color:var(--primary-green); font-size:1.05rem;">${escapeHtml(fd.english_name)}</h4>
                  <div class="ml-text" style="font-weight:700; color:var(--kerala-gold-dark); font-size:0.9rem;">${escapeHtml(f.festival_or_event)}</div>
                  <div style="font-size:0.84rem;"><strong>📍 Location:</strong> ${escapeHtml(entry.specific_location)}</div>
                  <p style="font-size:0.82rem; color:var(--text-muted);">${escapeHtml(entry.note)}</p>
                  <div style="font-size:0.8rem; margin-top:auto; color:var(--primary-green); font-weight:600;">
                    📅 ${f.english_date} • <span class="ml-text">${f.malayalam_month} ${f.malayalam_date}</span>
                  </div>
                </div>
              </article>
            `;
          }).join('')}
        </div>
      `;
    }

    function escapeHtml(str) {
      return String(str || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }

    // ---------------------------------------------------------------------
    // INITIALIZE APPLICATION
    // ---------------------------------------------------------------------
    document.addEventListener('DOMContentLoaded', () => {
      populateExplorerCategories();
      if (ALL_FESTIVALS.length) {
        // Pre-populate Festival Detail view with Thiruvonam or Vishu by default
        const vishu = ALL_FESTIVALS.find(f => f.english_date === '2027-04-15') || ALL_FESTIVALS[0];
        const fd = vishu.festival_details;
        document.getElementById('festivalDetailBody').innerHTML = `
          <div class="festival-spotlight">
            <img class="festival-artwork" src="${fd.image}" alt="${escapeHtml(fd.english_name)}" />
            <div>
              <span class="badge badge-festival">${escapeHtml(fd.category)}</span>
              <h3 style="font-family:'Cormorant Garamond', Georgia, serif; font-size:1.75rem; color:var(--primary-green); margin-top:0.35rem;">${escapeHtml(fd.english_name)}</h3>
              <div class="ml-text" style="font-weight:700; color:var(--kerala-gold-dark); margin-bottom:0.6rem;">${escapeHtml(vishu.festival_or_event)} • ${vishu.english_date}</div>
              <p style="margin-bottom:0.5rem;">${escapeHtml(fd.short_description)}</p>
              <p style="color:var(--text-muted); font-size:0.9rem;">Select any festival card below to inspect its full details.</p>
            </div>
          </div>
        `;
      }
      applyMonthData(INITIAL_MONTH_DATA);
      loadOnThisDay();
      loadUpcomingFestivals();
      convertEnglishToMalayalam();
      convertMalayalamToEnglish();
      selectDistrict('ALL');
    });
  </script>
</body>
</html>
"""


@app.route("/")
def index():
    """Render the KERALYA (കേരള്യ) Bilingual Calendar & Festival Explorer homepage."""
    import json
    today = date.today()
    initial_month = today.month if today.year == 2027 else 1
    initial_month_data = get_month_calendar_data(initial_month)
    all_festivals = get_all_festivals(include_solar_markers=True)

    return render_template_string(
        HTML_TEMPLATE,
        english_months=ENGLISH_MONTHS,
        malayalam_months=MALAYALAM_MONTH_ORDER,
        malayalam_month_english=MALAYALAM_MONTH_ENGLISH,
        districts=KERALA_DISTRICTS,
        initial_month=initial_month,
        initial_month_data_json=json.dumps(initial_month_data, ensure_ascii=False),
        today_str=today.strftime("%Y-%m-%d"),
        all_festivals_json=json.dumps(all_festivals, ensure_ascii=False),
        enumerate=enumerate,
    )


if __name__ == "__main__":
    app.run(debug=True)

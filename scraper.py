#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Fakt Mobile Code Scraper
Monitoruje forum telepolis.pl i wysyła nowe kody na Telegram.
Obsługuje wielu odbiorców (TELEGRAM_CHAT_IDS).
"""

import requests
import re
import time
import sqlite3
from bs4 import BeautifulSoup
from datetime import datetime
import logging
import sys
import os

# ══════════════════════════════════════════
# KONFIGURACJA (z config.py)
# ══════════════════════════════════════════
try:
    from config import TELEGRAM_BOT_TOKEN
except ImportError:
    print("❌ Brak pliku config.py")
    print("   Uruchom: python3 configure.py")
    print("   lub: cp config.example.py config.py i uzupełnij dane")
    sys.exit(1)

try:
    from config import TELEGRAM_CHAT_IDS
except ImportError:
    TELEGRAM_CHAT_IDS = None

try:
    from config import TELEGRAM_CHAT_ID
except ImportError:
    TELEGRAM_CHAT_ID = None

try:
    # Nowy format: interwał w godzinach
    from config import CHECK_INTERVAL_HOURS
except ImportError:
    CHECK_INTERVAL_HOURS = None

try:
    # Stary format: interwał w sekundach (nadal obsługiwany)
    from config import CHECK_INTERVAL as CONFIG_CHECK_INTERVAL
except ImportError:
    CONFIG_CHECK_INTERVAL = None

# ══════════════════════════════════════════
# KONFIGURACJA DOMYŚLNA
# ══════════════════════════════════════════
FORUM_URL = "https://www.telepolis.pl/forum/viewtopic.php?f=76&t=82383&start="
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "codes.db")
LOG_FILE = os.path.join(BASE_DIR, "scraper.log")
STATE_FILE = os.path.join(BASE_DIR, "last_run.txt")
DEFAULT_CHECK_INTERVAL_HOURS = 6


def get_check_interval_seconds():
    """Interwał sprawdzania w sekundach.

    Priorytet: CHECK_INTERVAL_HOURS (godziny) → CHECK_INTERVAL (sekundy, legacy)
    → domyślnie 6 godzin.
    """
    if CHECK_INTERVAL_HOURS:
        try:
            hours = float(CHECK_INTERVAL_HOURS)
            if hours > 0:
                return int(hours * 3600)
        except (TypeError, ValueError):
            pass
    if CONFIG_CHECK_INTERVAL:
        try:
            seconds = int(CONFIG_CHECK_INTERVAL)
            if seconds > 0:
                return seconds
        except (TypeError, ValueError):
            pass
    return DEFAULT_CHECK_INTERVAL_HOURS * 3600


CHECK_INTERVAL = get_check_interval_seconds()


def format_interval(seconds):
    """Czytelny zapis interwału: 6 h, 90 min, 30 s."""
    seconds = int(seconds)
    if seconds >= 3600 and seconds % 3600 == 0:
        return f"{seconds // 3600} h"
    if seconds >= 3600:
        return f"{seconds / 3600:.1f} h"
    if seconds >= 60:
        return f"{seconds // 60} min"
    return f"{seconds} s"


def get_last_run():
    """Timestamp (epoch) ostatniego sprawdzenia albo 0.0, jeśli brak."""
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return float(f.read().strip())
    except (OSError, ValueError):
        return 0.0


def save_last_run():
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            f.write(str(time.time()))
    except OSError as e:
        logging.warning(f"Nie mogę zapisać {STATE_FILE}: {e}")


def seconds_since_last_run():
    last = get_last_run()
    if last <= 0:
        return float("inf")  # nigdy nie sprawdzano → sprawdź teraz
    return max(0.0, time.time() - last)


def is_due():
    """Czy minął już interwał od ostatniego sprawdzenia?"""
    return seconds_since_last_run() >= CHECK_INTERVAL

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)


def get_chat_ids():
    """Zwraca listę chat_id odbiorców (obsługa starego i nowego formatu config)."""
    ids = []

    # Nowy format: TELEGRAM_CHAT_IDS = [...]
    if TELEGRAM_CHAT_IDS:
        if isinstance(TELEGRAM_CHAT_IDS, (list, tuple, set)):
            for x in TELEGRAM_CHAT_IDS:
                s = str(x).strip()
                if s and "WPISZ" not in s and s not in ids:
                    ids.append(s)
        elif isinstance(TELEGRAM_CHAT_IDS, str):
            s = TELEGRAM_CHAT_IDS.strip()
            if s and "WPISZ" not in s:
                ids.append(s)

    # Stary format: TELEGRAM_CHAT_ID = "12345" (dla kompatybilności wstecznej)
    if TELEGRAM_CHAT_ID:
        s = str(TELEGRAM_CHAT_ID).strip()
        if s and "WPISZ" not in s and s not in ids:
            ids.append(s)

    return ids


FALSE_POSITIVES = frozenset({
    # ── techniczne / angielskie ──
    'USSD', 'FAKT', 'HTTP', 'HTML', 'PLAY', 'PLUS',
    'CODE', 'PROMO', 'ZERO', 'FREE', 'HOME', 'WORK',
    'CALL', 'TEXT', 'DATA', 'TIME', 'GOLD', 'SPEC',
    'MINI', 'NANO', 'CARD', 'FILE', 'EDIT', 'VIEW',
    'POST', 'USER', 'RANK', 'ABCD', 'EFGH', 'IJKL',
    'MNOP', 'QRST', 'UVWX',
    'THIS', 'THAT', 'WITH', 'FROM', 'HAVE', 'BEEN',
    'WILL', 'WHEN', 'WHAT', 'YOUR', 'THEY', 'THEM',
    'WEEK', 'YEAR', 'DAYS', 'HOUR', 'ONLY', 'MORE',
    # ── polskie 4-literowe słowa z wątku ──
    'DNIA', 'DNIU', 'DZIE', 'BRAK', 'KODU', 'KODY',
    'KODA', 'KODEM', 'KODOM', 'MACIE', 'TEGO', 'JEST',
    'ORAZ', 'BYŁO', 'BYŁA', 'MOŻE', 'MOGĘ', 'ABYM',
    'TAKŻE', 'TYLKO', 'GDYŻ', 'PRZY', 'SAMO', 'JEGO',
    'KTÓR', 'TUTAJ', 'PROSZ', 'PODAN', 'GAZET', 'FAKT',
    'JAKI', 'GDZI', 'SOBOT',
    'DOSTĘ', 'MINUT', 'SMSÓW', 'SMSEM', 'SMSY', 'WYŚL',
    'WYSŁ', 'DARM', 'PAKI', 'INTE', 'MOBI',
    'KART', 'OFERT', 'WAŻN',
    'OKRES', 'DZIS', 'WCZOR', 'JUTR',
    'NIKT', 'KAŻD', 'INNE', 'INNY', 'WSZY', 'TAMT',
})


class CodeScraper:
    def __init__(self):
        self.init_db()
        self.scrape_ok = True  # czy ostatnie sprawdzanie się powiodło
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': (
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                'AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36'
            )
        })

    def init_db(self):
        with sqlite3.connect(DB_FILE) as conn:
            conn.execute('''
                CREATE TABLE IF NOT EXISTS sent_codes (
                    code TEXT PRIMARY KEY,
                    date_sent TEXT,
                    post_date TEXT
                )
            ''')

    def is_code_sent(self, code):
        with sqlite3.connect(DB_FILE) as conn:
            return conn.execute(
                "SELECT 1 FROM sent_codes WHERE code=?", (code,)
            ).fetchone() is not None

    def mark_code_sent(self, code, post_date=""):
        with sqlite3.connect(DB_FILE) as conn:
            try:
                conn.execute(
                    "INSERT INTO sent_codes (code, date_sent, post_date) "
                    "VALUES (?, ?, ?)",
                    (code, datetime.now().isoformat(), post_date)
                )
            except sqlite3.IntegrityError:
                pass

    # ──────────────────────────────────────
    # WYKRYWANIE KODÓW
    # ──────────────────────────────────────
    def extract_description(self, context):
        """Wyciąga opis typu: 10 SMS, 10 minut, 50 MB."""
        patterns = [
            (r'(\d+)\s*(?:MB|mb)', lambda m: f"🌐 {m.group(1)} MB internetu"),
            (r'(\d+)\s*(?:GB|gb)', lambda m: f"🌐 {m.group(1)} GB internetu"),
            (r'(\d+)\s*(?:minut|MIN|min)', lambda m: f"📞 {m.group(1)} minut"),
            (r'(\d+)\s*(?:sms|SMS)', lambda m: f"📱 {m.group(1)} SMS"),
        ]
        for pattern, formatter in patterns:
            m = re.search(pattern, context)
            if m:
                return formatter(m)
        return "🎫 Kod"

    def extract_codes(self, post_element):
        content = post_element.find('div', class_='content') or post_element
        text = content.get_text()
        codes = []
        seen = set()

        for match in re.finditer(r'\b([A-Za-z]{4})\b', text):
            original = match.group(1)
            code = original.upper()

            if code in FALSE_POSITIVES or code in seen:
                continue

            line_start = text.rfind('\n', 0, match.start()) + 1
            line_end = text.find('\n', match.end())
            if line_end == -1:
                line_end = len(text)
            context = text[line_start:line_end]
            context_lower = context.lower()

            # ── FILTR KONTEKSTU ──
            before = context[:match.start() - line_start].lower()

            is_ok = False
            if re.search(r'\bto\s+$', before):
                is_ok = True
            elif re.search(r'[:\-–—]\s*$', before) and 'kod' in before:
                is_ok = True
            elif re.search(r'\bkod\s+$', before):
                is_ok = True

            if not is_ok:
                continue

            keywords = [
                'kod', 'sms', 'min', 'mb', 'gb',
                'wyślij', 'wyslij', '4949',
                'internet', 'minut', 'darmow', 'pakiet',
                'to ', '->', '>>'
            ]
            if any(kw in context_lower for kw in keywords):
                seen.add(code)
                codes.append({
                    'code': code,
                    'description': self.extract_description(context),
                })

        return codes

    # ──────────────────────────────────────
    # SCRAPING
    # ──────────────────────────────────────
    def get_last_page_number(self):
        try:
            resp = self.session.get(FORUM_URL + "0", timeout=30)
            soup = BeautifulSoup(resp.text, 'html.parser')

            # Nie polegamy na klasie CSS — szukamy każdego linku z start=
            max_start = 0
            for link in soup.find_all('a', href=True):
                m = re.search(r'start=(\d+)', link['href'])
                if m:
                    max_start = max(max_start, int(m.group(1)))

            if max_start > 0:
                logging.info(f"Paginacja: max_start={max_start} → strona {max_start // 20}")
                return max_start // 20

            # Brak start= w linkach → wątek ma < 20 postów, strona 1 jest ostatnia
            logging.info("Paginacja: brak linków start=, zakładam stronę 1")
            return 0

        except Exception as e:
            logging.error(f"Błąd paginacji: {e}")
            return 86  # awaryjnie: oryginalny fallback

    def scrape_latest(self):
        page_num = self.get_last_page_number()
        url = f"{FORUM_URL}{page_num * 20}"
        logging.info(f"Scrapuję: {url}")

        try:
            resp = self.session.get(url, timeout=30)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, 'html.parser')

            posts = soup.find_all('div', class_='postbody')
            if not posts:
                posts = soup.find_all('div', {'id': re.compile(r'^p\d+')})

            new_codes = []

            for post in reversed(posts):
                text = post.get_text(strip=True)
                if len(text) < 20:
                    continue

                post_date = ""
                date_el = post.find('div', class_='timepost')
                if date_el:
                    dm = re.search(
                        r'(\d{1,2}\s+\w+\s+\d{4})', date_el.get_text()
                    )
                    if dm:
                        post_date = dm.group(1)

                for item in self.extract_codes(post):
                    code = item['code']
                    if not self.is_code_sent(code):
                        item['date'] = post_date
                        new_codes.append(item)
                        self.mark_code_sent(code, post_date)
                        logging.info(f"✅ {code} → {item['description']}")

            self.scrape_ok = True
            return new_codes

        except Exception as e:
            self.scrape_ok = False
            logging.error(f"Błąd: {e}")
            return []

    # ──────────────────────────────────────
    # TELEGRAM - INLINE BUTTON DO KOPIOWANIA
    # ──────────────────────────────────────
    def send_code(self, code_info):
        """
        Wysyła kod z przyciskiem COPY.
        Przycisk copy_text kopiuje jednym kliknięciem na telefonie.
        """
        text = (
            f"{code_info['description']}\n"
            f"{'─' * 22}\n"
            f"Wyślij SMS na 4949 z treścią:\n\n"
            f"<b>{code_info['code']}</b>\n"
        )
        if code_info.get('date'):
            text += f"\n📅 {code_info['date']}"

        # copy_text button - kopiuje jednym kliknięciem
        keyboard = {
            "inline_keyboard": [[
                {
                    "text": f"📋 Kopiuj {code_info['code']}",
                    "copy_text": {"text": code_info['code']}
                }
            ]]
        }

        self._send_telegram(text, keyboard)

    def send_multiple(self, codes):
        """Wysyła wiele kodów - każdy z osobnym przyciskiem."""
        now = datetime.now().strftime("%H:%M")

        text = f"🔔 <b>Nowe kody ({now})</b>\nSMS na <b>4949</b>\n{'─' * 22}\n\n"

        buttons = []

        for c in codes:
            text += f"{c['description']}: <b>{c['code']}</b>\n"
            if c.get('date'):
                text += f"  📅 {c['date']}\n"
            text += "\n"

            buttons.append([{
                "text": f"📋 Kopiuj {c['code']} ({c['description']})",
                "copy_text": {"text": c['code']}
            }])

        keyboard = {"inline_keyboard": buttons}
        self._send_telegram(text, keyboard)

    def _send_telegram(self, text, reply_markup=None):
        chat_ids = get_chat_ids()

        if not chat_ids:
            clean = re.sub(r'<[^>]+>', '', text)
            print(f"\n⚠️ Brak odbiorców Telegram (TELEGRAM_CHAT_IDS pusty) — wiadomość nie wysłana:")
            print(clean)
            print("\nDodaj odbiorcę: python3 configure.py --add-chat TWOJ_CHAT_ID")
            return

        if "WPISZ" in TELEGRAM_BOT_TOKEN:
            clean = re.sub(r'<[^>]+>', '', text)
            print(f"\n{clean}")
            return

        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"

        for chat_id in chat_ids:
            data = {
                'chat_id': chat_id,
                'text': text,
                'parse_mode': 'HTML',
                'disable_web_page_preview': True,
            }
            if reply_markup:
                data['reply_markup'] = reply_markup

            try:
                resp = requests.post(url, json=data, timeout=30)
                resp.raise_for_status()
                logging.info(f"✅ Wysłano do {chat_id}")
            except Exception as e:
                logging.error(f"Telegram błąd ({chat_id}): {e}")
                # Fallback bez przycisków
                if reply_markup:
                    logging.info(f"Próbuję bez przycisków dla {chat_id}...")
                    data.pop('reply_markup', None)
                    try:
                        resp2 = requests.post(url, json=data, timeout=30)
                        resp2.raise_for_status()
                        logging.info(f"✅ Wysłano (bez przycisków) do {chat_id}")
                    except Exception as e2:
                        logging.error(f"Telegram fallback błąd ({chat_id}): {e2}")

    # ──────────────────────────────────────
    # PĘTLA
    # ──────────────────────────────────────
    def run_once(self):
        logging.info(f"Sprawdzam... (interwał: {format_interval(CHECK_INTERVAL)})")
        codes = self.scrape_latest()
        if self.scrape_ok:
            save_last_run()
        else:
            # nie przesuwamy znacznika — następne uruchomienie spróbuje od razu
            logging.warning("Sprawdzanie nie udało się — ponowna próba przy kolejnym "
                            "uruchomieniu, bez czekania całego interwału")

        if codes:
            if len(codes) == 1:
                self.send_code(codes[0])
            else:
                self.send_multiple(codes[:5])
            logging.info(f"Wysłano {len(codes)} kodów")
        else:
            logging.info("Brak nowych")

    def run_continuous(self):
        logging.info(f"Start monitorowania (co {format_interval(CHECK_INTERVAL)})")
        while True:
            try:
                self.run_once()
                nap = CHECK_INTERVAL if self.scrape_ok else min(1800, CHECK_INTERVAL)
                logging.info(f"Śpię {format_interval(nap)}...")
                time.sleep(nap)
            except KeyboardInterrupt:
                break
            except Exception as e:
                logging.error(f"Błąd: {e}")
                time.sleep(60)


def main():
    scraper = CodeScraper()
    arg = sys.argv[1] if len(sys.argv) > 1 else None

    if arg == "--once":
        # ręczne sprawdzenie — zawsze, bez względu na interwał
        scraper.run_once()

    elif arg == "--cron":
        # tryb dla crona (odpalanego co godzinę): sprawdza tylko, gdy minął interwał
        if not is_due():
            left = CHECK_INTERVAL - seconds_since_last_run()
            logging.info(
                f"Pomijam — następne sprawdzenie za {format_interval(left)} "
                f"(interwał: {format_interval(CHECK_INTERVAL)})"
            )
            return
        scraper.run_once()

    elif arg == "--status":
        last = get_last_run()
        print(f"Interwał sprawdzania: co {format_interval(CHECK_INTERVAL)}")
        if last <= 0:
            print("Ostatnie sprawdzenie: nigdy (pierwsze uruchomienie wykona się od razu)")
        else:
            when = datetime.fromtimestamp(last).strftime("%Y-%m-%d %H:%M:%S")
            print(f"Ostatnie sprawdzenie: {when}")
            print(f"Od ostatniego: {format_interval(seconds_since_last_run())}")
            print(f"Status: {'⏰ wypada sprawdzić' if is_due() else '✅ jeszcze nie teraz'}")

    elif arg == "--test-telegram":
        chat_ids = get_chat_ids()
        if not chat_ids:
            print("❌ Brak odbiorców. Dodaj: python3 configure.py --add-chat CHAT_ID")
            sys.exit(1)
        print(f"📤 Wysyłam test do {len(chat_ids)} odbiorców: {', '.join(chat_ids)}")
        scraper._send_telegram("✅ <b>Test konfiguracji</b>\nFakt Mobile Scraper działa poprawnie!")
    elif arg == "--list-chats":
        chat_ids = get_chat_ids()
        if chat_ids:
            print("Odbiorcy Telegram:")
            for i, cid in enumerate(chat_ids, 1):
                print(f"  {i}. {cid}")
        else:
            print("Brak odbiorców. Dodaj: python3 configure.py --add-chat CHAT_ID")
    else:
        scraper.run_continuous()


if __name__ == "__main__":
    main()

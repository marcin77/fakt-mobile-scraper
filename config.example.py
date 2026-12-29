# Konfiguracja Fakt Mobile Scraper
# Skopiuj jako config.py: cp config.example.py config.py
# lub uruchom konfigurator: python3 configure.py

TELEGRAM_BOT_TOKEN = "WPISZ_TOKEN"

# Lista odbiorców — kody wysyłane są do KAŻDEGO z nich
# Dodaj/usuń przez: python3 configure.py --add-chat ID / --remove-chat ID
TELEGRAM_CHAT_IDS = [
    # "WPISZ_CHAT_ID",  # np. "123456789"
]

# Kompatybilność wsteczna (pierwszy odbiorca) — scraper używa TELEGRAM_CHAT_IDS
TELEGRAM_CHAT_ID = "WPISZ_CHAT_ID"

# Co ile GODZIN sprawdzać forum.
# Kody pojawiają się zwykle raz dziennie, więc 6 h w zupełności wystarcza.
# Zmiana: python3 configure.py --interval 6
CHECK_INTERVAL_HOURS = 6

# (Przestarzałe) interwał w sekundach — używany tylko, gdy brak CHECK_INTERVAL_HOURS
# CHECK_INTERVAL = 300

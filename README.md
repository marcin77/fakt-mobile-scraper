# 📱 Fakt Mobile Code Scraper

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://python.org)

Monitoruje forum [telepolis.pl](https://www.telepolis.pl/forum/viewtopic.php?f=76&t=82383)
i wysyła nowe kody Fakt Mobile na Telegram — do **wielu odbiorców naraz**.

Kody dotyczą darmowych pakietów:
- 📱 SMS
- 📞 Minuty
- 🌐 Internet (MB/GB)

## Szybki start

```bash
git clone https://github.com/marcin77/fakt-mobile-scraper.git
cd fakt-mobile-scraper
chmod +x install.sh
./install.sh
```

`install.sh` **nie klonuje** repozytorium — trzeba je najpierw pobrać powyższym
poleceniem. Skrypt instaluje zależności (w razie potrzeby w `venv/`), uruchamia
**konfigurator** (token + odbiorcy), pyta **co ile godzin sprawdzać** i — jeśli
chcesz — włącza automatyczne sprawdzanie (cron).

Odinstalowanie: `./uninstall.sh` (usuwa crona, pyta o dane).

### „Username for 'https://github.com'” przy klonowaniu

Repo jest **publiczne**, więc do klonowania nie trzeba się logować. Jeśli git
pyta o `Username`, prawie zawsze oznacza to **zły adres** — najczęściej z
placeholderem `USER` skopiowanym z dokumentacji:

```bash
git clone https://github.com/USER/fakt-mobile-scraper.git   # ❌ nie istnieje → git pyta o login
git clone https://github.com/marcin77/fakt-mobile-scraper.git   # ✅
```

GitHub odpowiada wtedy `401` (brak autoryzacji zamiast `404`), więc git prosi o
dane logowania — to nie znaczy, że repo jest prywatne.

Gdybyś klonował **własny fork jako prywatny**, wtedy potrzebne jest logowanie
(token jako hasło lub SSH):

Najprościej przez `gh` (logowanie przez przeglądarkę, bez wpisywania tokenu):

```bash
gh auth login                     # GitHub.com → HTTPS → Login with a web browser
gh repo clone marcin77/fakt-mobile-scraper
```

Alternatywy:

```bash
# SSH (wymaga klucza dodanego do GitHub: Settings → SSH and GPG keys)
git clone git@github.com:marcin77/fakt-mobile-scraper.git

# HTTPS z tokenem (scope "repo") — token podajesz jako hasło
git clone https://github.com/marcin77/fakt-mobile-scraper.git
git config --global credential.helper store   # zapamięta dane na przyszłość
```

⚠️ Tokenu nie wklejaj do czatu, zgłoszeń ani do plików w repo.

## Ręczna instalacja

```bash
pip3 install -r requirements.txt      # jeśli pip odmówi (PEP 668):
                                     # python3 -m venv venv && ./venv/bin/pip install -r requirements.txt
cp config.example.py config.py
python3 configure.py   # konfigurator (token + odbiorcy) — albo ./venv/bin/python configure.py
```

## Konfiguracja Telegram

1. Napisz do @BotFather → /newbot
2. Skopiuj token do konfiguratora (`python3 configure.py` → opcja 1)
3. Napisz do @userinfobot → skopiuj chat ID
4. Napisz cokolwiek do swojego bota (żeby aktywować czat)
5. Dodaj chat ID w konfiguratorze (opcja 2) lub CLI:

```bash
python3 configure.py --set-token 123456789:AAE...
python3 configure.py --add-chat 123456789
```

## Zarządzanie odbiorcami (dodawanie / usuwanie)

Kody wysyłane są do **każdego** numeru z listy `TELEGRAM_CHAT_IDS`.

```bash
# Lista odbiorców
python3 configure.py --list

# Dodaj odbiorcę (można podać kilka naraz)
python3 configure.py --add-chat 123456789
python3 configure.py --add-chat 123456789 --add-chat 987654321
python3 configure.py --add-chat 123456789,987654321

# Usuń odbiorcę (po chat_id lub numerze z listy)
python3 configure.py --remove-chat 123456789
python3 configure.py --remove-chat 2

# Testowa wiadomość do wszystkich odbiorców
python3 configure.py --test

# Menu interaktywne (wszystko powyższe w jednym miejscu)
python3 configure.py
```

Dozwolone formaty chat_id:
- `123456789` — użytkownik (z @userinfobot)
- `-987654321` — grupa (ujemny)
- `@kanal` — kanał (bot musi być adminem)

Konfiguracja zapisywana jest w `config.py` (pole `TELEGRAM_CHAT_IDS`).
Stary format `TELEGRAM_CHAT_ID` nadal działa (migracja automatyczna).

## Częstotliwość sprawdzania (w godzinach)

Kody pojawiają się zwykle **raz dziennie**, w podobnych godzinach — sprawdzanie
co kilka minut nie ma sensu. Domyślnie forum sprawdzane jest **co 6 godzin**.

```bash
python3 configure.py --interval 6    # co 6 h (domyślnie)
python3 configure.py --interval 12   # co 12 h
python3 configure.py --interval 24   # raz na dobę
python3 configure.py --status        # interwał + kiedy ostatnio sprawdzano
```

Interwał ustawisz też w menu konfiguratora (opcja 4). Wartość trafia do
`config.py` jako `CHECK_INTERVAL_HOURS`.

### Jak to działa z cronem

Cron budzi scraper **co godzinę** (`0 * * * *`), ale `scraper.py --cron` sam
sprawdza, czy minął ustawiony interwał:

- minął → pobiera forum,
- nie minął → loguje „Pomijam — następne sprawdzenie za 5 h” i kończy w sekundę.

Dzięki temu zmiana interwału **nie wymaga edycji crontaba** — zmieniasz liczbę
w konfiguratorze i tyle. Jeśli sprawdzanie się nie powiedzie (np. brak internetu),
znacznik czasu nie jest przesuwany i kolejna próba wypada przy następnym
uruchomieniu crona, bez czekania pełnych 6 godzin.

`scraper.py --once` zawsze sprawdza natychmiast (ręcznie, bez względu na interwał).

## Włączanie, wyłączanie, odinstalowanie

```bash
python3 configure.py --disable   # PAUZA: usuwa crona (sprawdzanie wstrzymane)
python3 configure.py --enable    # wznów automatyczne sprawdzanie
python3 configure.py --status    # stan: konfiguracja + cron + ostatnie sprawdzenie

./uninstall.sh                   # odinstalowanie (pyta o cron, dane, venv, katalog)
./uninstall.sh --purge           # usuwa też config.py, codes.db, logi
./uninstall.sh --purge --yes     # bez pytań (dane tak, katalog/pliki NIE)
./uninstall.sh --purge --yes --remove-dir   # usuwa wszystko wraz z katalogiem
```

Wyłączenie crona nie kasuje danych — po `--enable` wszystko wraca do działania.
Usunięcie katalogu wymaga wpisania słowa `USUŃ`, żeby nie skasować repo przez pomyłkę.

## Użycie

```bash
# Jednorazowe sprawdzenie (natychmiast, bez względu na interwał)
python3 scraper.py --once

# Sprawdzenie tylko jeśli minął interwał (tryb dla crona)
python3 scraper.py --cron

# Stan: interwał, ostatnie sprawdzenie
python3 scraper.py --status

# Ciągłe monitorowanie w pętli (bez crona)
python3 scraper.py

# Testowa wiadomość Telegram
python3 scraper.py --test-telegram

# Lista odbiorców
python3 scraper.py --list-chats
```

## Cron (zalecane)

Najprościej: `python3 configure.py --enable` (albo odpowiedź „tak” w instalatorze).
Ręcznie:

```bash
crontab -e
```

```cron
0 * * * * cd /home/user/fakt-mobile-scraper && /usr/bin/python3 scraper.py --cron >> /home/user/fakt-mobile-scraper/cron.log 2>&1
```

Cron chodzi co godzinę celowo — decyzję „czy już sprawdzać” podejmuje
`scraper.py --cron` na podstawie `CHECK_INTERVAL_HOURS`, więc interwał możesz
zmieniać bez ruszania crontaba. Uwaga: jeśli korzystasz z `venv/`, w cronie musi
być pełna ścieżka do interpretera (`/sciezka/do/venv/bin/python`) — `configure.py
--enable` wpisuje ją automatycznie.

### Jak działa

1. Pobiera najnowszą stronę wątku na forum
2. Szuka kodów w kontekście słów kluczowych (filtr linii: `to KOD`, `kod: KOD`, `kod KOD`)
3. Nowe kody wysyła na Telegram do wszystkich odbiorców, z przyciskiem kopiowania
4. Zapisuje wysłane kody w SQLite żeby nie powtarzać

### Przykład wiadomości

```text
📞 10 minut
──────────────────────
Wyślij SMS na 4949 z treścią:

XKMP

📅 15 stycznia 2025

┌──────────────────────┐
│  📋 Kopiuj XKMP      │
└──────────────────────┘
```

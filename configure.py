#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Konfigurator Fakt Mobile Scraper
- ustawianie tokenu bota Telegram
- dodawanie / usuwanie numerów (chat_id) odbiorców
- częstotliwość sprawdzania (w godzinach, domyślnie 6 h)
- włączanie / wyłączanie automatycznego sprawdzania (cron)
- testowa wiadomość
- tryb interaktywny (menu) i CLI
"""

import argparse
import os
import re
import shutil
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "config.py")
EXAMPLE_FILE = os.path.join(BASE_DIR, "config.example.py")

DEFAULT_INTERVAL_HOURS = 6
MIN_INTERVAL_HOURS = 1
MAX_INTERVAL_HOURS = 168  # tydzień


# ──────────────────────────────────────
# WALIDACJA
# ──────────────────────────────────────
def validate_token(token):
    token = (token or "").strip()
    if not token or "WPISZ" in token:
        return None
    # Format: 123456789:AAE... (cyfry : litery)
    if not re.match(r'^\d{8,12}:[A-Za-z0-9_-]{30,}$', token):
        # łagodna walidacja — akceptujemy, ale ostrzegamy
        if ":" not in token or len(token) < 20 or " " in token:
            return None
    return token


def validate_chat_id(raw):
    """Normalizuje chat_id. Akceptuje: 123456789, -123456789 (grupa), @kanal."""
    s = (raw or "").strip().replace(" ", "")
    if not s:
        return None
    # @username kanału/grupy
    if re.match(r'^@[A-Za-z0-9_]{5,}$', s):
        return s
    # numeryczny chat_id (dodatni = user, ujemny = grupa)
    if re.match(r'^-?\d{5,15}$', s):
        return s
    return None


def validate_interval_hours(raw):
    """Zwraca liczbę godzin (int) albo None, jeśli wartość jest bezsensowna."""
    s = str(raw).strip().lower().replace(",", ".")
    s = s.replace("godzin", "").replace("godz", "").replace("h", "").replace("g", "").strip()
    if not s:
        return None
    try:
        value = float(s)
    except ValueError:
        return None
    if value < MIN_INTERVAL_HOURS or value > MAX_INTERVAL_HOURS:
        return None
    return int(value) if value == int(value) else round(value, 1)


def format_interval(hours):
    """Czytelny zapis interwału w godzinach."""
    if hours is None:
        return "?"
    if float(hours) == int(hours):
        h = int(hours)
        if h == 24:
            return "24 h (raz na dobę)"
        return f"{h} h"
    return f"{hours} h"


# ──────────────────────────────────────
# WCZYTYWANIE / ZAPISYWANIE config.py
# ──────────────────────────────────────
def load_config():
    """Wczytuje config.py (obsługuje stary i nowy format). Zwraca dict."""
    cfg = {
        "token": "",
        "chat_ids": [],
        "interval_hours": DEFAULT_INTERVAL_HOURS,
        "interval_from_config": False,
        "interval_legacy_seconds": None,
    }

    if not os.path.exists(CONFIG_FILE):
        return cfg

    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        print(f"⚠️ Nie mogę odczytać config.py: {e}")
        return cfg

    # Próbujemy wykonać plik w izolowanym namespace (bezpieczniej niż import)
    ns = {}
    try:
        exec(content, ns)
    except Exception:
        # Fallback: parsowanie regexami
        m = re.search(r'TELEGRAM_BOT_TOKEN\s*=\s*["\']([^"\']*)["\']', content)
        if m:
            cfg["token"] = m.group(1)
        m = re.search(r'TELEGRAM_CHAT_IDS\s*=\s*\[(.*?)\]', content, re.DOTALL)
        if m:
            cfg["chat_ids"] = re.findall(r'["\']([^"\']+)["\']', m.group(1))
        m = re.search(r'TELEGRAM_CHAT_ID\s*=\s*["\']([^"\']*)["\']', content)
        if m and m.group(1) and "WPISZ" not in m.group(1) and m.group(1) not in cfg["chat_ids"]:
            cfg["chat_ids"].append(m.group(1))
        m = re.search(r'CHECK_INTERVAL_HOURS\s*=\s*([\d.]+)', content)
        if m:
            value = validate_interval_hours(m.group(1))
            if value:
                cfg["interval_hours"] = value
                cfg["interval_from_config"] = True
        m = re.search(r'CHECK_INTERVAL\s*=\s*(\d+)', content)
        if m:
            cfg["interval_legacy_seconds"] = int(m.group(1))
        return _finalize_interval(cfg)

    token = ns.get("TELEGRAM_BOT_TOKEN", "")
    if token and "WPISZ" not in str(token):
        cfg["token"] = str(token).strip()

    chat_ids = ns.get("TELEGRAM_CHAT_IDS")
    if chat_ids:
        if isinstance(chat_ids, (list, tuple, set)):
            for x in chat_ids:
                s = str(x).strip()
                if s and "WPISZ" not in s and s not in cfg["chat_ids"]:
                    cfg["chat_ids"].append(s)
        elif isinstance(chat_ids, str):
            s = chat_ids.strip()
            if s and "WPISZ" not in s:
                cfg["chat_ids"].append(s)

    # Migracja starego formatu TELEGRAM_CHAT_ID
    old_id = ns.get("TELEGRAM_CHAT_ID")
    if old_id:
        s = str(old_id).strip()
        if s and "WPISZ" not in s and s not in cfg["chat_ids"]:
            cfg["chat_ids"].append(s)

    hours = ns.get("CHECK_INTERVAL_HOURS")
    if hours is not None:
        value = validate_interval_hours(hours)
        if value:
            cfg["interval_hours"] = value
            cfg["interval_from_config"] = True

    legacy = ns.get("CHECK_INTERVAL")
    if isinstance(legacy, int) and legacy > 0:
        cfg["interval_legacy_seconds"] = legacy

    return _finalize_interval(cfg)


def _finalize_interval(cfg):
    """Stary CHECK_INTERVAL (sekundy) → godziny, gdy brak nowego ustawienia."""
    legacy = cfg.get("interval_legacy_seconds")
    if legacy and not cfg.get("interval_from_config"):
        hours = validate_interval_hours(max(MIN_INTERVAL_HOURS, round(legacy / 3600, 1)))
        if hours:
            cfg["interval_hours"] = hours
    return cfg


def save_config(token, chat_ids, interval_hours=DEFAULT_INTERVAL_HOURS):
    """Zapisuje config.py w nowym formacie (z zachowaniem kompatybilności)."""
    # dedup + zachowanie kolejności
    seen = set()
    clean_ids = []
    for cid in chat_ids:
        s = str(cid).strip()
        if s and s not in seen:
            seen.add(s)
            clean_ids.append(s)

    token = (token or "").strip()
    first_id = clean_ids[0] if clean_ids else "WPISZ_CHAT_ID"
    interval_hours = interval_hours or DEFAULT_INTERVAL_HOURS

    lines = [
        "# Konfiguracja Fakt Mobile Scraper",
        "# Wygenerowano przez configure.py — możesz edytować ręcznie",
        "",
        f'TELEGRAM_BOT_TOKEN = "{token if token else "WPISZ_TOKEN"}"',
        "",
        "# Lista odbiorców (chat_id) — kody wysyłane są do każdego z nich",
        "# Dodaj/usuń przez: python3 configure.py --add-chat ID / --remove-chat ID",
        "TELEGRAM_CHAT_IDS = [",
    ]
    for cid in clean_ids:
        lines.append(f'    "{cid}",')
    if not clean_ids:
        lines.append('    # "WPISZ_CHAT_ID",  # odkomentuj i wpisz swój chat_id')
    lines.append("]")
    lines.append("")
    lines.append("# Kompatybilność wsteczna (pierwszy odbiorca) — nie musisz tego edytować")
    lines.append(f'TELEGRAM_CHAT_ID = "{first_id}"')
    lines.append("")
    lines.append("# Co ile godzin sprawdzać forum (kody pojawiają się ~raz dziennie)")
    lines.append("# Zmiana: python3 configure.py --interval 6")
    lines.append(f"CHECK_INTERVAL_HOURS = {interval_hours}")
    lines.append("")

    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return clean_ids


def ensure_config_exists():
    if not os.path.exists(CONFIG_FILE):
        if os.path.exists(EXAMPLE_FILE):
            shutil.copy(EXAMPLE_FILE, CONFIG_FILE)
            print(f"📄 Utworzono {CONFIG_FILE} z config.example.py")
        else:
            save_config("", [])
            print(f"📄 Utworzono {CONFIG_FILE}")


# ──────────────────────────────────────
# CRON — automatyczne sprawdzanie
# ──────────────────────────────────────
CRON_MARK = "scraper.py"
CRON_LOG = os.path.join(BASE_DIR, "cron.log")


def _crontab_available():
    return shutil.which("crontab") is not None


def _read_crontab():
    """Zwraca listę linii crontaba albo None, jeśli crontab niedostępny."""
    if not _crontab_available():
        return None
    try:
        out = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
        if out.returncode != 0:
            return []
        return out.stdout.splitlines()
    except Exception:
        return None


def _write_crontab(lines):
    try:
        payload = ("\n".join(lines) + "\n") if lines else ""
        subprocess.run(["crontab", "-"], input=payload, text=True, check=True,
                       capture_output=True)
        return True
    except Exception as e:
        print(f"❌ Nie mogę zapisać crontaba: {e}")
        return False


def _our_cron_lines(lines):
    return [ln for ln in lines if CRON_MARK in ln and not ln.strip().startswith("#")]


def cron_line():
    return (
        f"0 * * * * cd {BASE_DIR} && {sys.executable} scraper.py --cron "
        f">> {CRON_LOG} 2>&1"
    )


def cron_status():
    """Zwraca (zainstalowany: bool, linia: str|None). None = brak crona w systemie."""
    lines = _read_crontab()
    if lines is None:
        return None
    ours = _our_cron_lines(lines)
    if ours:
        return True, ours[0]
    return False, None


def install_cron(quiet=False):
    """Dodaje/aktualizuje wpis crona. Zwraca True, jeśli sukces."""
    lines = _read_crontab()
    if lines is None:
        print("❌ Brak polecenia `crontab` w systemie — nie mogę włączyć automatycznego sprawdzania.")
        print("   Możesz uruchamiać ręcznie: python3 scraper.py --once")
        print("   Albo trzymać proces w tle: python3 scraper.py")
        return False

    cleaned = [ln for ln in lines if not (CRON_MARK in ln and not ln.strip().startswith("#"))]
    cleaned.append(cron_line())
    if not _write_crontab(cleaned):
        return False

    if not quiet:
        print("✅ Automatyczne sprawdzanie WŁĄCZONE")
        print(f"   {cron_line()}")
        print(f"   Cron budzi się co godzinę, ale forum sprawdza tylko raz na "
              f"{format_interval(load_config()['interval_hours'])}.")
    return True


def remove_cron(quiet=False):
    """Usuwa wpis crona (wyłącza automatyczne sprawdzanie)."""
    lines = _read_crontab()
    if lines is None:
        print("❌ Brak polecenia `crontab` w systemie — nic do wyłączenia.")
        return False

    if not _our_cron_lines(lines):
        if not quiet:
            print("ℹ️  Automatyczne sprawdzanie i tak było wyłączone.")
        return True

    cleaned = [ln for ln in lines if not (CRON_MARK in ln and not ln.strip().startswith("#"))]
    if not _write_crontab(cleaned):
        return False

    if not quiet:
        print("⏸️  Automatyczne sprawdzanie WYŁĄCZONE (cron usunięty).")
        print("   Ręcznie nadal możesz: python3 scraper.py --once")
        print("   Włączyć ponownie: python3 configure.py --enable")
    return True


# ──────────────────────────────────────
# OPERACJE
# ──────────────────────────────────────
def show_config(cfg, show_cron=True):
    print("\n📋 Aktualna konfiguracja:")
    print(f"   Token: {'••••••••' + cfg['token'][-4:] if cfg['token'] else '(nie ustawiony)'}")
    print(f"   Odbiorcy ({len(cfg['chat_ids'])}):")
    if cfg["chat_ids"]:
        for i, cid in enumerate(cfg["chat_ids"], 1):
            print(f"     {i}. {cid}")
    else:
        print("     (brak — dodaj przez --add-chat lub menu)")
    print(f"   Sprawdzanie: co {format_interval(cfg.get('interval_hours'))}")
    if show_cron:
        status = cron_status()
        if status is None:
            print("   Automatyczne: ? (brak `crontab` w systemie)")
        elif status[0]:
            print("   Automatyczne: ✅ włączone (cron)")
        else:
            print("   Automatyczne: ⏸️  wyłączone")
    print()


def add_chat(cfg, raw_id):
    cid = validate_chat_id(raw_id)
    if not cid:
        print(f"❌ Nieprawidłowy chat_id: {raw_id!r}")
        print("   Dozwolone: cyfry (np. 123456789), ujemne dla grup (-123456789), @kanal")
        return False
    if cid in cfg["chat_ids"]:
        print(f"ℹ️  {cid} już jest na liście odbiorców")
        return False
    cfg["chat_ids"].append(cid)
    save_config(cfg["token"], cfg["chat_ids"], cfg.get("interval_hours"))
    print(f"✅ Dodano odbiorcę: {cid} (łącznie {len(cfg['chat_ids'])})")
    return True


def remove_chat(cfg, raw_id):
    cid = validate_chat_id(raw_id) or (raw_id or "").strip()
    if cid in cfg["chat_ids"]:
        cfg["chat_ids"].remove(cid)
        save_config(cfg["token"], cfg["chat_ids"], cfg.get("interval_hours"))
        print(f"✅ Usunięto odbiorcę: {cid} (pozostało {len(cfg['chat_ids'])})")
        return True
    # próba usunięcia po numerze z listy (np. "2")
    if cid.isdigit() and 1 <= int(cid) <= len(cfg["chat_ids"]):
        removed = cfg["chat_ids"].pop(int(cid) - 1)
        save_config(cfg["token"], cfg["chat_ids"], cfg.get("interval_hours"))
        print(f"✅ Usunięto odbiorcę #{cid}: {removed} (pozostało {len(cfg['chat_ids'])})")
        return True
    print(f"❌ Nie znaleziono odbiorcy: {raw_id!r}")
    if cfg["chat_ids"]:
        print("   Aktualna lista:")
        for i, c in enumerate(cfg["chat_ids"], 1):
            print(f"     {i}. {c}")
    return False


def set_token(cfg, raw_token):
    token = validate_token(raw_token)
    if not token:
        print("❌ Nieprawidłowy token. Format: 123456789:AAE... (z @BotFather)")
        return False
    cfg["token"] = token
    save_config(cfg["token"], cfg["chat_ids"], cfg.get("interval_hours"))
    print("✅ Zapisano token bota")
    return True


def set_interval(cfg, raw_hours):
    hours = validate_interval_hours(raw_hours)
    if not hours:
        print(f"❌ Nieprawidłowy interwał: {raw_hours!r}")
        print(f"   Podaj liczbę godzin od {MIN_INTERVAL_HOURS} do {MAX_INTERVAL_HOURS} (np. 6)")
        return False
    cfg["interval_hours"] = hours
    cfg["interval_from_config"] = True
    save_config(cfg["token"], cfg["chat_ids"], hours)
    print(f"⏱️  Ustawiono sprawdzanie co {format_interval(hours)}")
    status = cron_status()
    if status and status[0]:
        install_cron(quiet=True)
        print("   (cron zaktualizowany — nie musisz nic więcej robić)")
    return True


def test_telegram(cfg):
    if not cfg["token"]:
        print("❌ Brak tokenu — ustaw go najpierw (--set-token lub menu)")
        return False
    if not cfg["chat_ids"]:
        print("❌ Brak odbiorców — dodaj przez --add-chat")
        return False

    try:
        import requests
    except ImportError:
        print("❌ Brak biblioteki requests — zainstaluj: pip3 install -r requirements.txt")
        return False

    url = f"https://api.telegram.org/bot{cfg['token']}/sendMessage"
    text = "✅ <b>Test konfiguracji</b>\nFakt Mobile Scraper działa poprawnie!"
    ok = 0
    for cid in cfg["chat_ids"]:
        try:
            r = requests.post(url, json={
                "chat_id": cid,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }, timeout=15)
            r.raise_for_status()
            print(f"✅ Wysłano test do {cid}")
            ok += 1
        except Exception as e:
            print(f"❌ Błąd wysyłki do {cid}: {e}")
            print("   Sprawdź: czy napisałeś do bota (/start), czy token i chat_id są poprawne")
    print(f"\nWysłano {ok}/{len(cfg['chat_ids'])}")
    return ok > 0


# ──────────────────────────────────────
# TRYB INTERAKTYWNY
# ──────────────────────────────────────
def interactive():
    ensure_config_exists()
    cfg = load_config()

    print("=" * 50)
    print("  ⚙️  KONFIGURATOR — Fakt Mobile Scraper")
    print("=" * 50)

    while True:
        show_config(cfg)
        print("Menu:")
        print("  1) Ustaw token bota Telegram")
        print("  2) Dodaj numer Telegram (chat_id) odbiorcy")
        print("  3) Usuń numer Telegram (chat_id) odbiorcy")
        print(f"  4) Częstotliwość sprawdzania  (teraz: co {format_interval(cfg.get('interval_hours'))})")
        print("  5) Włącz / wyłącz automatyczne sprawdzanie")
        print("  6) Wyślij testową wiadomość")
        print("  7) Pokaż pomoc — jak znaleźć chat_id")
        print("  0) Zakończ")
        print()
        try:
            choice = input("Wybierz opcję: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nPrzerwano.")
            break

        if choice == "1":
            print("\nToken uzyskasz od @BotFather (/newbot). Wklej go poniżej.")
            try:
                token = input("Token bota: ").strip()
            except (EOFError, KeyboardInterrupt):
                continue
            if token:
                set_token(cfg, token)
            print()

        elif choice == "2":
            print("\nChat_id znajdziesz przez @userinfobot (pole Id).")
            print("Możesz dodać kilka naraz, oddzielając przecinkami.")
            try:
                raw = input("Chat_id do dodania: ").strip()
            except (EOFError, KeyboardInterrupt):
                continue
            if raw:
                for part in raw.split(","):
                    add_chat(cfg, part.strip())
            print()

        elif choice == "3":
            if not cfg["chat_ids"]:
                print("\nLista odbiorców jest pusta — nic do usunięcia.\n")
                continue
            print("\nAktualni odbiorcy:")
            for i, c in enumerate(cfg["chat_ids"], 1):
                print(f"  {i}. {c}")
            try:
                raw = input("Podaj chat_id lub numer z listy do usunięcia: ").strip()
            except (EOFError, KeyboardInterrupt):
                continue
            if raw:
                remove_chat(cfg, raw)
            print()

        elif choice == "4":
            print("\nKody pojawiają się zwykle raz dziennie, więc sprawdzanie co kilka")
            print("minut nie ma sensu. Podaj, co ile GODZIN sprawdzać forum.")
            print(f"Domyślnie: {DEFAULT_INTERVAL_HOURS} h, zakres {MIN_INTERVAL_HOURS}-{MAX_INTERVAL_HOURS}.")
            print("Przykłady: 3, 6, 12, 24")
            try:
                raw = input(f"Co ile godzin? [{cfg.get('interval_hours')}]: ").strip()
            except (EOFError, KeyboardInterrupt):
                continue
            if not raw:
                raw = cfg.get("interval_hours")
            set_interval(cfg, raw)
            print()

        elif choice == "5":
            status = cron_status()
            if status is None:
                print("\n❌ Brak polecenia `crontab` — automatyczne sprawdzanie niedostępne.")
                print("   Możesz uruchamiać ręcznie: python3 scraper.py --once\n")
                continue
            installed = status[0]
            print(f"\nAutomatyczne sprawdzanie jest teraz: "
                  f"{'✅ włączone' if installed else '⏸️  wyłączone'}")
            prompt = "Wyłączyć? [t/N]: " if installed else "Włączyć? [t/N]: "
            try:
                answer = input(prompt).strip().lower()
            except (EOFError, KeyboardInterrupt):
                continue
            if answer in ("t", "tak", "y", "yes"):
                if installed:
                    remove_cron()
                else:
                    install_cron()
            else:
                print("Bez zmian.")
            print()

        elif choice == "6":
            print()
            test_telegram(cfg)
            print()

        elif choice == "7":
            print("""
📖 Jak znaleźć chat_id:
   1. Napisz do @userinfobot na Telegramie
   2. Skopiuj pole "Id" (np. 123456789)
   3. Napisz cokolwiek do swojego bota (żeby aktywować czat)
   4. Wróć tutaj i dodaj ten numer

   Dla grupy: dodaj bota do grupy, wyślij wiadomość,
   a chat_id grupy jest ujemny (np. -987654321).
   Dla kanału: użyj @nazwa_kanalu (bot musi być adminem).

🗑️  Odinstalowanie: ./uninstall.sh  (usuwa crona; pyta o pliki)
""")

        elif choice == "0":
            print("\n👋 Zakończono konfigurację.")
            break

        else:
            print("\n❌ Nieznana opcja — wybierz 0-7.\n")


# ──────────────────────────────────────
# CLI
# ──────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Konfigurator Fakt Mobile Scraper — token, odbiorcy, częstotliwość",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Przykłady:
  python3 configure.py                              # menu interaktywne
  python3 configure.py --set-token 123:ABC...       # ustaw token
  python3 configure.py --add-chat 123456789         # dodaj odbiorcę
  python3 configure.py --remove-chat 123456789      # usuń odbiorcę
  python3 configure.py --interval 6                 # sprawdzaj co 6 godzin
  python3 configure.py --enable                     # włącz cron
  python3 configure.py --disable                    # wyłącz cron (pauza)
  python3 configure.py --status                     # stan konfiguracji
  python3 configure.py --test                       # testowa wiadomość
  ./uninstall.sh                                    # odinstalowanie
        """,
    )
    parser.add_argument("--set-token", metavar="TOKEN", help="Ustaw token bota Telegram")
    parser.add_argument("--add-chat", action="append", metavar="CHAT_ID",
                        help="Dodaj odbiorcę (można podać wielokrotnie)")
    parser.add_argument("--remove-chat", action="append", metavar="CHAT_ID",
                        help="Usuń odbiorcę (można podać wielokrotnie)")
    parser.add_argument("--interval", metavar="GODZINY",
                        help="Co ile godzin sprawdzać forum (domyślnie 6)")
    parser.add_argument("--enable", action="store_true", help="Włącz automatyczne sprawdzanie (cron)")
    parser.add_argument("--disable", action="store_true", help="Wyłącz automatyczne sprawdzanie (cron)")
    parser.add_argument("--status", action="store_true", help="Pokaż stan konfiguracji i crona")
    parser.add_argument("--list", action="store_true", help="Pokaż odbiorców i token")
    parser.add_argument("--test", action="store_true", help="Wyślij testową wiadomość do wszystkich odbiorców")
    parser.add_argument("--interactive", action="store_true", help="Tryb interaktywny (menu)")

    args = parser.parse_args()

    # Brak argumentów → menu interaktywne
    if not any([args.set_token, args.add_chat, args.remove_chat, args.interval,
                args.enable, args.disable, args.status, args.list, args.test,
                args.interactive]):
        interactive()
        return

    if args.interactive:
        interactive()
        return

    ensure_config_exists()
    cfg = load_config()

    if args.set_token:
        set_token(cfg, args.set_token)

    if args.add_chat:
        for cid in args.add_chat:
            # obsługa listy oddzielonej przecinkami
            for part in cid.split(","):
                if part.strip():
                    add_chat(cfg, part.strip())

    if args.remove_chat:
        for cid in args.remove_chat:
            remove_chat(cfg, cid)

    if args.interval:
        set_interval(cfg, args.interval)

    if args.enable:
        install_cron()

    if args.disable:
        remove_cron()

    if args.test:
        test_telegram(cfg)

    if args.status or args.list or args.set_token or args.add_chat or args.remove_chat \
            or args.interval:
        show_config(cfg, show_cron=args.status or args.list)


if __name__ == "__main__":
    main()

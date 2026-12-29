#!/bin/bash
# Uruchamiaj: ./install.sh   (albo: bash install.sh)
set -e

# Gdy ktoś uruchomi przez `sh install.sh` — przełącz na bash
if [ -z "${BASH_VERSION:-}" ]; then
    exec bash "$0" "$@"
fi

echo "📦 Instalacja Fakt Mobile Scraper"
echo "══════════════════════════════════"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# ── Kontrola: czy to katalog repozytorium? ──
if [ ! -f scraper.py ] || [ ! -f config.example.py ]; then
    echo "❌ Nie widzę plików projektu (scraper.py, config.example.py)."
    echo "   Uruchom instalator w katalogu repozytorium:"
    echo "     git clone https://github.com/marcin77/fakt-mobile-scraper.git"
    echo "     cd fakt-mobile-scraper && ./install.sh"
    exit 1
fi

# ── Zależności ──
PYTHON="$(command -v python3)"
echo "📚 Instaluję zależności..."
PIP_LOG="$(mktemp)"
if pip3 install -q -r requirements.txt >"$PIP_LOG" 2>&1; then
    echo "✅ Zależności zainstalowane (systemowo)"
    PY_CMD="python3"
else
    echo "⚠️  Instalacja systemowa zablokowana (PEP 668) — tworzę środowisko venv/"
    echo "   (PEP 668 — to normalne na Debianie/Ubuntu/Raspberry Pi OS)"
    if "$PYTHON" -m venv venv && ./venv/bin/pip install -q -r requirements.txt; then
        PYTHON="$SCRIPT_DIR/venv/bin/python"
        PY_CMD="./venv/bin/python"
        echo "✅ Zależności w venv/ → $PYTHON"
    else
        echo "❌ Nie udało się zainstalować zależności."
        echo "--- log pip ---"
        tail -20 "$PIP_LOG"
        echo "   Spróbuj ręcznie:"
        echo "     python3 -m venv venv && ./venv/bin/pip install -r requirements.txt"
        echo "     (potem uruchamiaj wszystko przez ./venv/bin/python)"
        exit 1
    fi
fi
rm -f "$PIP_LOG"

# ── Config ──
if [ ! -f config.py ]; then
    cp config.example.py config.py
    echo ""
    echo "📄 Utworzono config.py"
fi

# ── Konfigurator (interaktywny, jeśli terminal dostępny) ──
echo ""
echo "⚙️  Konfigurator"
echo "──────────────────"
if [ -t 0 ]; then
    "$PYTHON" configure.py || true
else
    echo "Brak terminalu — uruchom ręcznie: python3 configure.py"
    echo "lub: python3 configure.py --set-token TOKEN --add-chat CHAT_ID"
fi

# ── Częstotliwość sprawdzania ──
echo ""
echo "⏱️  Częstotliwość sprawdzania"
echo "────────────────────────────"
echo "Kody pojawiają się zwykle raz dziennie, w podobnych godzinach —"
echo "sprawdzanie co kilka minut nie ma sensu. Domyślnie: co 6 godzin."
answer=""
if [ -t 0 ]; then
    read -p "Co ile GODZIN sprawdzać? [6]: " answer || true
fi
if [ -n "$answer" ]; then
    "$PYTHON" configure.py --interval "$answer" || "$PYTHON" configure.py --interval 6
else
    "$PYTHON" configure.py --interval 6
fi

# ── Testy ──
echo ""
echo "🧪 Test wysyłki Telegram:"
"$PYTHON" configure.py --test || echo "⚠️  Test nie powiódł się — sprawdź token i chat_id (python3 configure.py)"

echo ""
echo "🧪 Test scrapowania (pierwsze sprawdzenie uruchamiam teraz):"
"$PYTHON" scraper.py --once || echo "⚠️  Scrapowanie zwróciło błąd — zobacz scraper.log"

# ── Automatyczne sprawdzanie (cron) ──
echo ""
echo "🤖 Automatyczne sprawdzanie (cron)"
echo "──────────────────────────────────"
if ! command -v crontab >/dev/null 2>&1; then
    echo "ℹ️  Brak polecenia 'crontab' — automatyczne sprawdzanie niedostępne."
    echo "   Możesz uruchamiać ręcznie: python3 scraper.py --once"
elif [ ! -t 0 ]; then
    echo "Brak terminalu — włącz później: python3 configure.py --enable"
else
    read -p "Włączyć automatyczne sprawdzanie (cron, sprawdza co ustawiony interwał)? [T/n] " cron_answer || true
    cron_answer=${cron_answer:-t}
    case "$cron_answer" in
        n|N|nie|no) echo "Pominięto. Włączysz później: python3 configure.py --enable" ;;
        *) "$PYTHON" configure.py --enable ;;
    esac
fi

echo ""
echo "✅ Gotowe!"
echo ""
echo "Zarządzanie:"
echo "  $PY_CMD configure.py                        # menu konfiguratora"
echo "  $PY_CMD configure.py --interval 6           # sprawdzaj co 6 godzin"
echo "  $PY_CMD configure.py --enable               # włącz automatyczne sprawdzanie"
echo "  $PY_CMD configure.py --disable              # wyłącz (pauza)"
echo "  $PY_CMD configure.py --status               # stan i ostatnie sprawdzenie"
echo "  $PY_CMD configure.py --add-chat 123456789   # dodaj odbiorcę"
echo "  $PY_CMD configure.py --remove-chat 123456789 # usuń odbiorcę"
echo "  $PY_CMD configure.py --test                 # testowa wiadomość"
echo "  $PY_CMD scraper.py --once                   # sprawdź teraz (ręcznie)"
echo "  ./uninstall.sh                              # odinstaluj (usuwa cron)"

#!/bin/bash
# Odinstalowanie Fakt Mobile Scraper
#   ./uninstall.sh            # pyta o wszystko (usuwa cron, zostawia pliki)
#   ./uninstall.sh --purge    # usuwa też config.py, codes.db, logi
#   ./uninstall.sh --yes      # bez pytań (razem z --purge usuwa wszystko)
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

PURGE=0
ASSUME_YES=0
REMOVE_DIR=0

for arg in "$@"; do
    case "$arg" in
        --purge) PURGE=1 ;;
        --yes|-y) ASSUME_YES=1 ;;
        --remove-dir) REMOVE_DIR=1 ;;
        -h|--help)
            echo "Użycie: ./uninstall.sh [--purge] [--yes] [--remove-dir]"
            echo "  --purge       usuń także config.py, codes.db, logi i last_run.txt"
            echo "  --yes         nie pytaj o potwierdzenie"
            echo "  --remove-dir  usuń cały katalog (tylko gdy pusty po --purge)"
            exit 0
            ;;
        *)
            echo "❌ Nieznany argument: $arg"
            echo "   Użyj --help"
            exit 1
            ;;
    esac
done

ask() {
    # $1 = pytanie, $2 = domyślna odpowiedź (t/n)
    local prompt="$1" default="$2" answer=""
    if [ "$ASSUME_YES" -eq 1 ]; then
        echo "$prompt (--yes → $default)"
        echo "$default"
        return
    fi
    read -r -p "$prompt " answer || true
    [ -z "$answer" ] && answer="$default"
    echo "$answer"
}

echo "🗑️  Odinstalowanie Fakt Mobile Scraper"
echo "══════════════════════════════════════"

# ── 1. Cron ──
echo ""
CRON_RESULT="nieznany"
STEP=0
step() { STEP=$((STEP + 1)); echo "$STEP) $1"; }

step "Automatyczne sprawdzanie (cron)"
if command -v crontab >/dev/null 2>&1; then
    if crontab -l 2>/dev/null | grep -q "scraper.py"; then
        if [ "$ASSUME_YES" -eq 1 ]; then
            python3 configure.py --disable || true
            CRON_RESULT="usunięty (sprawdzanie wyłączone)"
        else
            answer=$(ask "Usunąć wpis crona (wyłączyć automatyczne sprawdzanie)? [T/n]" "t")
            case "$answer" in
                n|N|nie|no) echo "   Pominięto — cron nadal działa."; CRON_RESULT="zostawiony (nadal działa)" ;;
                *) python3 configure.py --disable || {
                        # fallback bez Pythona: czyszczenie crontaba ręcznie
                        crontab -l 2>/dev/null | grep -v "scraper.py" | crontab - || true
                        echo "   ⏸️  Wpis crona usunięty."
                   }
               CRON_RESULT="usunięty (sprawdzanie wyłączone)" ;;
            esac
        fi
    else
        echo "   ℹ️  Brak wpisu crona — nic do usunięcia."
        CRON_RESULT="brak wpisu — nic do usunięcia"
    fi
else
    echo "   ℹ️  Brak polecenia 'crontab' — nic do usunięcia."
    CRON_RESULT="brak crona w systemie"
fi

# ── 2. Pliki z danymi ──
echo ""
step "Pliki z danymi"
if [ "$PURGE" -eq 1 ]; then
    answer="t"
else
    answer=$(ask "Usunąć dane (config.py z tokenem, codes.db, logi)? [t/N]" "n")
fi

case "$answer" in
    t|T|tak|y|yes)
        rm -f config.py codes.db last_run.txt
        rm -f scraper.log cron.log
        rm -rf __pycache__
        echo "   ✅ Usunięto config.py, codes.db, last_run.txt, logi"
        ;;
    *)
        echo "   Zachowano: config.py, codes.db, logi"
        echo "   (usuniesz je później: ./uninstall.sh --purge)"
        ;;
esac

# ── 3. Środowisko venv (jeśli instalator je utworzył) ──
if [ -d venv ]; then
    echo ""
    step "Środowisko Python (venv/)"
    answer=$(ask "Usunąć venv/ (zainstalowane w nim biblioteki)? [t/N]" "n")
    case "$answer" in
        t|T|tak|y|yes) rm -rf venv; echo "   ✅ Usunięto venv/" ;;
        *) echo "   Zachowano venv/" ;;
    esac
fi

# ── 4. Program / katalog ──
echo ""
step "Pliki programu"
if [ "$REMOVE_DIR" -eq 1 ]; then
    answer="t"
    if [ "$PURGE" -ne 1 ]; then
        echo "   ⚠️  Katalog zawiera jeszcze dane (config.py / codes.db) — pomijam usuwanie katalogu."
        answer="n"
    fi
else
    # Usunięcie katalogu wymaga wpisania słowa — łatwo o pomyłkę
    answer=$(ask "Usunąć CAŁY katalog programu (scraper.py, configure.py, repo git)? Wpisz USUŃ, aby potwierdzić:" "")
fi

case "$answer" in
    USUŃ|USUN|usuń|usun|u)
        cd ..
        rm -rf "$SCRIPT_DIR"
        echo "   ✅ Usunięto katalog: $SCRIPT_DIR"
        echo ""
        echo "👋 Gotowe — wszystko usunięte."
        exit 0
        ;;
    *)
        echo "   Zachowano pliki programu w: $SCRIPT_DIR (bezpiecznie)"
        ;;
esac

echo ""
echo "✅ Odinstalowano."
echo ""
echo "Co dalej:"
echo "  • automatyczne sprawdzanie: $CRON_RESULT"
echo "  • zainstalowane pakiety Python możesz usunąć: pip3 uninstall requests beautifulsoup4"
if [ -f config.py ]; then
    echo "  • config.py nadal istnieje — pełne czyszczenie: ./uninstall.sh --purge"
fi
if [ "$CRON_RESULT" != "usunięty (sprawdzanie wyłączone)" ] && [ "$CRON_RESULT" != "brak wpisu — nic do usunięcia" ] && [ "$CRON_RESULT" != "brak crona w systemie" ]; then
    echo "  • ⚠️  cron nadal aktywny — wyłącz go: python3 configure.py --disable"
fi

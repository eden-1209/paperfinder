#!/bin/sh
# European Football Injuries (2020-2025) filter installer for macOS & Linux (POSIX sh).
# Runs in strict order:
#   1. Bootstrap runtime prerequisites (uv + Python 3.12, or system Python + venv + pip).
#   2. Install EVERY tool requirement first (numpy, pandas, kagglehub) and verify imports.
#   3. Only after requirements succeed, install the `football-injuries` CLI and smoke-test it.
#   4. Launch `football-injuries` immediately (pass extra args via `sh -s -- ...`).
set -eu

main() {
    REPO_ARCHIVE_URL="${FOOTBALL_INJURIES_ARCHIVE_URL:-https://github.com/eden-1209/paperfinder/archive/refs/heads/feat/kaggle-football-injury-filter.zip}"
    PY_TARGET="${FOOTBALL_INJURIES_PYTHON:-3.12}"
    BIN_DIR="${FOOTBALL_INJURIES_BIN_DIR:-${HOME}/.local/bin}"
    VENV_DIR="${FOOTBALL_INJURIES_VENV_DIR:-${XDG_DATA_HOME:-${HOME}/.local/share}/football-injuries/venv}"
    REQUIREMENTS="numpy pandas kagglehub"

    say() {
        printf '%s\n' "$*"
    }

    err() {
        printf 'Error: %s\n' "$*" >&2
    }

    have() {
        command -v "$1" >/dev/null 2>&1
    }

    fetch() {
        _url="$1"
        if have curl; then
            curl -fsSL "$_url"
        elif have wget; then
            wget -qO- "$_url"
        else
            return 127
        fi
    }

    ensure_local_path() {
        case ":${PATH}:" in
            *":${BIN_DIR}:"*) ;;
            *) PATH="${BIN_DIR}:${PATH}" ;;
        esac
        if [ -d "${HOME}/.cargo/bin" ]; then
            case ":${PATH}:" in
                *":${HOME}/.cargo/bin:"*) ;;
                *) PATH="${HOME}/.cargo/bin:${PATH}" ;;
            esac
        fi
        export PATH
    }

    python_ok() {
        _py="$1"
        [ -n "$_py" ] && "$_py" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1
    }

    find_python() {
        for _cand in python3.13 python3.12 python3.11 python3.10 python3 python; do
            if have "$_cand" && python_ok "$_cand"; then
                command -v "$_cand"
                return 0
            fi
        done
        return 1
    }

    install_uv() {
        ensure_local_path
        if have uv; then
            return 0
        fi
        if ! have curl && ! have wget; then
            return 1
        fi
        say "  Installing uv (manages standalone Python and environments without sudo)..."
        if ! fetch "https://astral.sh/uv/install.sh" | sh; then
            return 1
        fi
        ensure_local_path
        have uv
    }

    try_install_system_python() {
        if have brew; then
            say "  Installing Python ${PY_TARGET} via Homebrew..."
            brew install "python@${PY_TARGET}" || return 1
            return 0
        fi
        _sudo=""
        if [ "$(id -u)" -ne 0 ] && have sudo; then
            _sudo="sudo"
        fi
        if have apt-get; then
            say "  Installing python3, python3-venv, and python3-pip via apt-get..."
            $_sudo apt-get update && $_sudo apt-get install -y python3 python3-venv python3-pip || return 1
            return 0
        fi
        if have dnf; then
            say "  Installing python3 and python3-pip via dnf..."
            $_sudo dnf install -y python3 python3-pip || return 1
            return 0
        fi
        if have pacman; then
            say "  Installing python and python-pip via pacman..."
            $_sudo pacman -Sy --noconfirm python python-pip || return 1
            return 0
        fi
        return 1
    }

    verify_requirements() {
        _vpy="$1"
        "$_vpy" -c "import numpy, pandas, kagglehub; print(f'  Verified requirements: numpy {numpy.__version__}, pandas {pandas.__version__}, kagglehub {kagglehub.__version__}')"
    }

    setup_with_uv() {
        say "[1/4] Checking runtime prerequisites (uv + Python ${PY_TARGET})..."
        install_uv || return 1

        say "[2/4] Creating isolated environment and installing ALL requirements first (${REQUIREMENTS})..."
        mkdir -p "$(dirname "$VENV_DIR")" "$BIN_DIR"
        uv venv --clear --python "$PY_TARGET" "$VENV_DIR" || return 1
        _vpy="${VENV_DIR}/bin/python"
        # shellcheck disable=SC2086
        uv pip install --python "$_vpy" --upgrade $REQUIREMENTS || return 1
        verify_requirements "$_vpy" || return 1

        say "[3/4] Installing football-injuries CLI (requirements already satisfied)..."
        uv pip install --python "$_vpy" --no-deps --force-reinstall "paperfinder @ ${REPO_ARCHIVE_URL}" || return 1
        ln -sf "${VENV_DIR}/bin/football-injuries" "${BIN_DIR}/football-injuries"
        return 0
    }

    setup_with_venv_pip() {
        say "[1/4] Falling back to system Python >= 3.10 + venv + pip..."
        _py="$(find_python || true)"
        if [ -z "$_py" ]; then
            try_install_system_python || {
                err "Could not install Python >= 3.10 automatically. Install Python 3.10+ from https://www.python.org/downloads/ and re-run."
                exit 1
            }
            _py="$(find_python || true)"
        fi
        if [ -z "$_py" ]; then
            err "Python >= 3.10 was still not found on PATH."
            exit 1
        fi
        say "  Using Python: $_py"

        mkdir -p "$(dirname "$VENV_DIR")" "$BIN_DIR"
        if ! "$_py" -m venv "$VENV_DIR" >/dev/null 2>&1; then
            say "  Python venv module missing; attempting to install system prerequisites..."
            try_install_system_python || true
            "$_py" -m venv "$VENV_DIR"
        fi

        _vpy="${VENV_DIR}/bin/python"
        if ! "$_vpy" -m pip --version >/dev/null 2>&1; then
            say "  Bootstrapping pip via ensurepip..."
            "$_vpy" -m ensurepip --upgrade
        fi

        say "[2/4] Installing ALL requirements first (${REQUIREMENTS})..."
        "$_vpy" -m pip install --upgrade pip
        # shellcheck disable=SC2086
        "$_vpy" -m pip install --upgrade $REQUIREMENTS
        verify_requirements "$_vpy"

        say "[3/4] Installing football-injuries CLI (requirements already satisfied)..."
        "$_vpy" -m pip install --no-deps --force-reinstall "paperfinder @ ${REPO_ARCHIVE_URL}"
        ln -sf "${VENV_DIR}/bin/football-injuries" "${BIN_DIR}/football-injuries"
    }

    say "=== European Football Injuries Filter Installer ==="
    ensure_local_path

    if ! setup_with_uv; then
        say "  uv setup did not complete; switching to Python venv + pip fallback..."
        setup_with_venv_pip
    fi

    _tool_bin="${BIN_DIR}/football-injuries"
    if [ ! -x "$_tool_bin" ]; then
        err "Installation finished, but executable was not found at ${_tool_bin}."
        exit 1
    fi

    "$_tool_bin" --help >/dev/null 2>&1 || {
        err "Smoke test failed: ${_tool_bin} --help"
        exit 1
    }

    say ""
    say "Installed football-injuries successfully!"
    say "  Binary: ${_tool_bin}"
    say "  Re-run anytime: football-injuries"
    say "  (If not found in a new shell, add ${BIN_DIR} to PATH.)"

    if [ "${FOOTBALL_INJURIES_NO_LAUNCH:-0}" = "1" ]; then
        say "[4/4] Skipping launch (FOOTBALL_INJURIES_NO_LAUNCH=1)."
        return 0
    fi

    say ""
    say "[4/4] Launching football-injuries..."
    "$_tool_bin" "$@"
}

main "$@"

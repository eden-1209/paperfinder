#!/bin/sh
# Paperfinder cross-platform installer for macOS and Linux (POSIX sh).
# Bootstraps all prerequisites automatically (uv, standalone Python 3.12, pip
# fallback only if uv is unavailable, isolated environment, and PATH setup),
# requiring neither pre-installed pip, git, nor sudo for the default path.
set -eu

main() {
    REPO_ARCHIVE_URL="${PAPERFINDER_ARCHIVE_URL:-https://github.com/eden-1209/paperfinder/archive/refs/heads/main.zip}"
    PY_TARGET="${PAPERFINDER_PYTHON:-3.12}"
    BIN_DIR="${HOME}/.local/bin"
    VENV_DIR="${XDG_DATA_HOME:-${HOME}/.local/share}/paperfinder/venv"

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

    # Check if a Python interpreter meets >= 3.10.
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
        if have uv; then
            return 0
        fi
        ensure_local_path
        if have uv; then
            return 0
        fi
        say "Installing uv (manages Python and isolated environments without pip or sudo)..."
        if ! fetch "https://astral.sh/uv/install.sh" | sh; then
            return 1
        fi
        ensure_local_path
        have uv
    }

    install_with_uv() {
        say "Installing Paperfinder and dependencies using uv (Python ${PY_TARGET})..."
        if uv tool install --force --reinstall --python "$PY_TARGET" "paperfinder[embed] @ ${REPO_ARCHIVE_URL}"; then
            uv tool update-shell >/dev/null 2>&1 || true
            return 0
        fi
        say "Optional model2vec extra failed on this platform; installing base Paperfinder (uses built-in NumPy TF-IDF)..."
        if uv tool install --force --reinstall --python "$PY_TARGET" "paperfinder @ ${REPO_ARCHIVE_URL}"; then
            uv tool update-shell >/dev/null 2>&1 || true
            return 0
        fi
        return 1
    }

    try_install_system_python() {
        if have brew; then
            say "Installing Python ${PY_TARGET} via Homebrew..."
            brew install "python@${PY_TARGET}" || return 1
            return 0
        fi
        _sudo=""
        if [ "$(id -u)" -ne 0 ] && have sudo; then
            _sudo="sudo"
        fi
        if have apt-get; then
            say "Installing python3, python3-venv, and python3-pip via apt-get..."
            $_sudo apt-get update && $_sudo apt-get install -y python3 python3-venv python3-pip || return 1
            return 0
        fi
        if have dnf; then
            say "Installing python3 and python3-pip via dnf..."
            $_sudo dnf install -y python3 python3-pip || return 1
            return 0
        fi
        if have pacman; then
            say "Installing python and python-pip via pacman..."
            $_sudo pacman -Sy --noconfirm python python-pip || return 1
            return 0
        fi
        return 1
    }

    append_path_hint() {
        say ""
        say "Add ${BIN_DIR} to your PATH if 'paperfinder' is not found in a new terminal:"
        say "  export PATH=\"${BIN_DIR}:\$PATH\""
    }

    install_with_venv_pip() {
        say "Falling back to isolated Python venv + pip..."
        _py="$(find_python || true)"
        if [ -z "$_py" ]; then
            try_install_system_python || {
                err "Could not install Python >= 3.10 automatically. Install Python 3.10+ from https://www.python.org/downloads/ and re-run."
                return 1
            }
            _py="$(find_python || true)"
        fi
        if [ -z "$_py" ]; then
            err "Python >= 3.10 was still not found on PATH."
            return 1
        fi
        say "Using Python: $_py"

        # Ensure venv and pip exist.
        mkdir -p "$(dirname "$VENV_DIR")" "$BIN_DIR"
        if ! "$_py" -m venv "$VENV_DIR" >/dev/null 2>&1; then
            say "Python venv module missing; attempting to install system prerequisites..."
            try_install_system_python || true
            "$_py" -m venv "$VENV_DIR"
        fi

        _vpy="${VENV_DIR}/bin/python"
        if ! "$_vpy" -m pip --version >/dev/null 2>&1; then
            say "Bootstrapping pip via ensurepip..."
            "$_vpy" -m ensurepip --upgrade
        fi

        "$_vpy" -m pip install --upgrade pip
        if ! "$_vpy" -m pip install --upgrade "paperfinder[embed] @ ${REPO_ARCHIVE_URL}"; then
            say "Optional model2vec extra failed; installing base Paperfinder (uses built-in NumPy TF-IDF)..."
            "$_vpy" -m pip install --upgrade "paperfinder @ ${REPO_ARCHIVE_URL}"
        fi

        ln -sf "${VENV_DIR}/bin/paperfinder" "${BIN_DIR}/paperfinder"
        ensure_local_path
        append_path_hint
        return 0
    }

    say "=== Paperfinder Installer ==="
    ensure_local_path

    if ! have curl && ! have wget; then
        say "Neither curl nor wget found; trying fallback Python installer..."
        install_with_venv_pip
    elif install_uv && install_with_uv; then
        :
    else
        say "uv installation path did not complete; switching to Python venv + pip fallback..."
        install_with_venv_pip
    fi

    # Verify installation.
    _tool_bin=""
    if [ -n "${UV_TOOL_BIN_DIR:-}" ] && [ -x "${UV_TOOL_BIN_DIR}/paperfinder" ]; then
        _tool_bin="${UV_TOOL_BIN_DIR}/paperfinder"
    elif have paperfinder; then
        _tool_bin="$(command -v paperfinder)"
    elif [ -x "${BIN_DIR}/paperfinder" ]; then
        _tool_bin="${BIN_DIR}/paperfinder"
    fi

    if [ -z "$_tool_bin" ]; then
        err "Paperfinder installed but executable was not found. Check ${BIN_DIR}."
        exit 1
    fi

    "$_tool_bin" --help >/dev/null 2>&1 || {
        err "Paperfinder executable failed smoke test: ${_tool_bin} --help"
        exit 1
    }

    say ""
    say "Paperfinder is installed!"
    say "  Binary: ${_tool_bin}"
    say "  Run:    paperfinder"
    say ""
    say "If your current terminal says 'command not found: paperfinder', open a new terminal window or run:"
    say "  export PATH=\"${BIN_DIR}:\$PATH\""
}

main "$@"

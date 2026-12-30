#!/usr/bin/env bash

# Exit immediately if a command exits with a non-zero status.
set -e

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
VENV_DIR="$PROJECT_DIR/.venv"

# ---------------------------------------------------------
# OS Detection and System Dependency Management
# ---------------------------------------------------------

detect_os() {
    if [ -f /etc/os-release ]; then
        . /etc/os-release
        OS=$ID
    else
        OS=$(uname -s)
    fi
    echo "$OS"
}

install_system_deps() {
    local os=$(detect_os)
    echo "Detected OS: $os"
    echo "System is missing 'python3-venv' or 'python3'. Attempting to install..."

    read -p "Do you want to automatically install missing system dependencies? (y/N) " -n 1 -r
    echo ""
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        echo "Please install python3 and python3-venv manually and run this script again."
        exit 1
    fi

    case "$os" in
        opensuse*|sles)
            echo "Running: sudo zypper --non-interactive in python3 python3-pip"
            # In openSUSE, venv is usually part of the main python3 package, but pip might be separate
            sudo zypper --non-interactive in python3 python3-pip
            ;;
        fedora|rhel|centos)
            echo "Running: sudo dnf install -y python3 python3-pip"
            sudo dnf install -y python3 python3-pip
            ;;
        ubuntu|debian)
            echo "Running: sudo apt-get update && sudo apt-get install -y python3 python3-venv python3-pip"
            sudo apt-get update
            sudo apt-get install -y python3 python3-venv python3-pip
            ;;
        arch|manjaro)
            echo "Running: sudo pacman -S --noconfirm python python-pip"
            sudo pacman -S --noconfirm python python-pip
            ;;
        *)
            echo "Unsupported OS or unable to determine package manager. Please install Python 3 and venv manually."
            exit 1
            ;;
    esac
}

# Discover a working Python binary (handles broken symlinks on some distros)
PYTHON_CMD=""
find_python() {
    for py in python3 python3.13 python3.12 python3.11 python3.10 python; do
        if command -v "$py" >/dev/null 2>&1 && "$py" -c "import venv" >/dev/null 2>&1; then
            echo "$py"
            return 0
        fi
    done
    return 1
}

PYTHON_CMD=$(find_python || true)

if [ -z "$PYTHON_CMD" ]; then
    install_system_deps
    # Re-evaluate after install
    PYTHON_CMD=$(find_python || true)
fi

if [ -z "$PYTHON_CMD" ]; then
    echo "Fatal error: Could not find a working Python 3 installation with venv support. Please fix your Python installation."
    exit 1
fi

# ---------------------------------------------------------
# Virtual Environment and Python Dependencies
# ---------------------------------------------------------

echo "Checking Python virtual environment..."

# Verify the venv is functional (prevents issues if .venv was copied from another machine)
if [ -d "$VENV_DIR" ]; then
    if [ ! -x "$VENV_DIR/bin/python3" ] || ! "$VENV_DIR/bin/python3" -c "pass" >/dev/null 2>&1; then
        echo "Virtual environment at $VENV_DIR appears broken (likely copied from another machine). Recreating..."
        rm -rf "$VENV_DIR"
    fi
fi

if [ ! -d "$VENV_DIR" ]; then
    echo "Virtual environment not found. Creating one at $VENV_DIR using $PYTHON_CMD..."
    "$PYTHON_CMD" -m venv "$VENV_DIR"
    echo "Virtual environment created."
fi

# Activate the virtual environment
source "$VENV_DIR/bin/activate"

# Check if requirements need to be installed (simple check if langchain is installed)
echo "Checking Python dependencies..."
if ! python3 -c "import langchain" 2>/dev/null; then
    echo "Dependencies missing or import failed. Installing from requirements.txt..."
    # Removing silent flags so the user can see pip errors if they happen
    python3 -m pip install --upgrade pip
    python3 -m pip install -r "$PROJECT_DIR/requirements.txt"
    echo "Python dependencies installed."
else
    echo "Python dependencies are already satisfied."
fi

# ---------------------------------------------------------
# Execute the Application
# ---------------------------------------------------------

echo "Launching Agentic openQA Job Fixer..."
# Pass all arguments to the main python script
python3 "$PROJECT_DIR/openqa_fixer/main.py" "$@"

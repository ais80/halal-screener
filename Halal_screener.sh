#!/bin/bash
cd "$(dirname "$0")"
.venv/bin/python3 halal_screen.py "$@"
read -p "Press Enter to continue..."

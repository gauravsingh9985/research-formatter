#!/bin/zsh
# Start the Research Paper Formatter in your browser.
cd "$(dirname "$0")"
exec .venv/bin/streamlit run app.py --browser.gatherUsageStats false

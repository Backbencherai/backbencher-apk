"""Vercel entry point: the same terminal in compact mode. Live data only; there is no simulated mode here."""
import os

os.environ["TERMINAL_COMPACT"] = "1"
os.environ["TERMINAL_DATA_PROVIDER"] = "yahoo"

from terminal.api import create_app  # noqa: E402

app = create_app()

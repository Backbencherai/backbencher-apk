"""Small stand-ins for the very large libraries, for hosts with a size limit on Python (Vercel allows 500 MB).

Compact mode never changes where data comes from. Each stand-in solves the same problem as the library it
replaces, and tests/test_compact.py checks the two against each other."""
import os

COMPACT = os.environ.get("TERMINAL_COMPACT", "").lower() in ("1", "true", "yes") or bool(os.environ.get("VERCEL"))

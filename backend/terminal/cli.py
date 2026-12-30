"""Operator commands: serve, create-user, fetch-models, import-*, refresh-master, resolve-forecasts."""
from __future__ import annotations

import argparse
import getpass
import io
import logging
import os
import sys
import zipfile
from pathlib import Path

from .config import get_settings
from .util import TerminalError

STOPWORDS_URL = "https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/stopwords.zip"


def fetch_models() -> int:
    """Download every language model ahead of time, so that the running service never has to."""
    import requests

    from .engines.nlp import NLP
    s = get_settings()
    d = s.data_dir / "nltk_data" / "corpora"
    if not (d / "stopwords" / "english").exists():
        d.mkdir(parents=True, exist_ok=True)
        r = requests.get(STOPWORDS_URL, timeout=30)
        r.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            (d / "stopwords").mkdir(exist_ok=True)
            (d / "stopwords" / "english").write_bytes(z.read("stopwords/english"))
    n = NLP(s)
    _ = n.finbert, n.embedder, n.spacy, n.stopwords
    for k, v in n.status().items():
        print(f"{k:22} {v}")
    return 0 if all(v == "ready" for v in n.status().values()) else 1


def main() -> None:
    p = argparse.ArgumentParser(prog="terminal", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("serve"); a.add_argument("--host", default="127.0.0.1"); a.add_argument("--port", type=int, default=8000)
    a = sub.add_parser("create-user"); a.add_argument("username"); a.add_argument("--role", choices=["analyst", "trainer", "admin"], default="analyst")
    sub.add_parser("fetch-models"); sub.add_parser("refresh-master"); sub.add_parser("resolve-forecasts")
    for k in ("import-bhavcopy", "import-bonds"):
        sub.add_parser(k).add_argument("file", type=Path)
    x = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if x.cmd == "serve":
        import uvicorn

        from .api import create_app
        # One worker on purpose: the live hub and caches are held in memory.
        uvicorn.run(create_app(), host=x.host, port=x.port, workers=1, proxy_headers=True, ws_max_size=65536)
        return
    if x.cmd == "fetch-models":
        sys.exit(fetch_models())
    from .instruments import reference as ref
    from .services import Services
    sv = Services(get_settings())
    try:
        if x.cmd == "create-user":
            pw = os.environ.get("TERMINAL_NEW_PASSWORD") or getpass.getpass("Password (12 characters or more): ")
            sv.auth.create_user(x.username, pw, x.role)
            print(f"Created {x.role} {x.username}")
        elif x.cmd == "refresh-master":
            print(ref.import_nse_master(sv.db), "equities")
        elif x.cmd == "resolve-forecasts":
            print(sv.vol.resolve_forecasts(), "forecasts resolved")
        elif x.cmd == "import-bhavcopy":
            print(ref.import_bhavcopy(sv.db, x.file.read_bytes()))
        else:
            print(ref.import_bonds(sv.db, x.file.read_bytes(), x.file.name))
    except TerminalError as e:
        sys.exit(f"{e.message} {e.detail or ''}")


if __name__ == "__main__":
    main()

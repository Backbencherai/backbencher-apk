"""Instrument master and end-of-day reference imports.

Yahoo has no NSE F&O contracts and no Indian bonds. Those come from files the firm already has access to:
the NSE F&O bhavcopy (UDiFF CSV or its zip) and a bond price sheet. Imports are all-or-nothing."""
from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import requests

from ..db import Database
from ..util import DataUnavailable, InvalidInput, iso, num, utcnow

SEED = Path(__file__).parent.parent / "seed" / "equities.csv"
NSE_MASTER_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
BHAVCOPY_URL = "https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{:%Y%m%d}_F_0000.csv.zip"
MAX_ROWS = 400_000
FO_TYPES = {"STF": "future", "IDF": "future", "STO": "option", "IDO": "option"}


def seed_equities(db: Database) -> int:
    rows = list(csv.DictReader(SEED.open(encoding="utf-8")))
    with db.tx() as c:
        for r in rows:
            c.execute("""INSERT INTO equities(symbol,name,sector,industry,aliases,adr,source,updated_at) VALUES(?,?,?,?,?,?,'seed',?)
                ON CONFLICT(symbol) DO UPDATE SET sector=excluded.sector, industry=excluded.industry, aliases=excluded.aliases, adr=excluded.adr""",
                      (r["symbol"], r["name"], r["sector"], r["industry"], json.dumps([a for a in r["aliases"].split("|") if a]), r["adr"] or None, iso(utcnow())))
    return len(rows)


def import_nse_master(db: Database, content: bytes | None = None) -> int:
    """Load the full NSE equity list. Curated sector, industry and alias fields are kept."""
    if content is None:
        try:
            r = requests.get(NSE_MASTER_URL, timeout=20, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/csv"})
            r.raise_for_status()
            content = r.content
        except requests.RequestException as e:
            raise DataUnavailable("NSE did not return its equity list. Download EQUITY_L.csv and upload it instead.") from e
    df = _csv(content)
    if not {"SYMBOL", "NAME OF COMPANY", "ISIN NUMBER"} <= set(df.columns) or len(df) < 100:
        raise InvalidInput("This is not the NSE EQUITY_L.csv file")
    with db.tx() as c:
        c.executemany("""INSERT INTO equities(symbol,name,isin,aliases,source,updated_at) VALUES(?,?,?,'[]','nse',?)
            ON CONFLICT(symbol) DO UPDATE SET name=excluded.name, isin=excluded.isin, source='nse', updated_at=excluded.updated_at""",
                      [(r["SYMBOL"].strip(), r["NAME OF COMPANY"].strip(), r["ISIN NUMBER"].strip(), iso(utcnow())) for _, r in df.iterrows()])
    return len(df)


def _csv(content: bytes) -> pd.DataFrame:
    try:
        df = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False, nrows=MAX_ROWS + 1, encoding="utf-8-sig")
    except (ValueError, UnicodeDecodeError) as e:
        raise InvalidInput("The file could not be read as CSV") from e
    if len(df) > MAX_ROWS:
        raise InvalidInput(f"The file has more than {MAX_ROWS:,} rows")
    df.columns = [c.strip() for c in df.columns]
    return df


def fetch_bhavcopy(db: Database, day: date) -> dict | None:
    """Load a session's F&O file from NSE. Returns None if it is already loaded or not published yet."""
    have = db.one("SELECT MAX(trade_date) d FROM contracts")["d"]
    if have and have >= day.isoformat():
        return None
    try:
        r = requests.get(BHAVCOPY_URL.format(day), timeout=40, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code == 404:
            return None
        r.raise_for_status()
    except requests.RequestException as e:
        raise DataUnavailable("NSE did not return the F&O bhavcopy. Download it and upload it on the System page instead.") from e
    return import_bhavcopy(db, r.content)


def import_bhavcopy(db: Database, content: bytes) -> dict:
    if content[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            m = [i for i in z.infolist() if i.filename.lower().endswith(".csv")]
            if len(m) != 1 or m[0].file_size > 200_000_000:
                raise InvalidInput("The zip must contain exactly one CSV under 200 MB")
            content = z.read(m[0])
    df = _csv(content)
    need = {"TradDt", "FinInstrmTp", "FinInstrmId", "TckrSymb", "XpryDt", "StrkPric", "OptnTp", "ClsPric", "SttlmPric", "UndrlygPric", "OpnIntrst",
            "ChngInOpnIntrst", "TtlTradgVol", "NewBrdLotQty"}
    if miss := need - set(df.columns):
        raise InvalidInput("This is not a UDiFF F&O bhavcopy", missing_columns=sorted(miss))
    dates = {d.strip() for d in df["TradDt"]}
    if len(dates) != 1:
        raise InvalidInput("The bhavcopy must cover exactly one trade date")
    trade = date.fromisoformat(dates.pop())
    if trade > utcnow().date():
        raise InvalidInput("The bhavcopy trade date is in the future")
    prev = db.one("SELECT MAX(trade_date) d FROM contracts")["d"]
    if prev and trade.isoformat() < prev:
        raise InvalidInput(f"A newer bhavcopy ({prev}) is already loaded")
    rows = []
    for i, r in df.iterrows():
        kind = FO_TYPES.get(r["FinInstrmTp"].strip())
        if not kind:
            continue
        strike, ot, lot = num(r["StrkPric"]), r["OptnTp"].strip().upper(), num(r["NewBrdLotQty"])
        if kind == "option" and (not strike or strike <= 0 or ot not in ("CE", "PE")):
            raise InvalidInput(f"Row {i + 2}: an option needs a strike and CE or PE")
        exp = date.fromisoformat(r["XpryDt"].strip())
        rows.append((f"NFO:{r['FinInstrmId'].strip()}", r["TckrSymb"].strip(), kind, exp.isoformat(), strike if kind == "option" else None, ot if kind == "option" else None,
                     num(r["ClsPric"]), num(r["SttlmPric"]), num(r["UndrlygPric"]), num(r["OpnIntrst"]), num(r["ChngInOpnIntrst"]), num(r["TtlTradgVol"]),
                     int(lot) if lot else None, trade.isoformat(),
                     f"{r['TckrSymb'].strip()} {exp:%d %b %Y} " + (f"{strike:g} {ot}" if kind == "option" else "FUT")))
    if not rows:
        raise InvalidInput("The bhavcopy has no futures or options rows")
    with db.tx() as c:
        c.execute("DELETE FROM contracts")
        c.executemany(f"INSERT INTO contracts VALUES({','.join('?' * 15)})", rows)
    return {"trade_date": trade.isoformat(), "contracts": len(rows)}


ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")


def valid_isin(s: str) -> bool:
    if not ISIN.match(s):
        return False
    digits = "".join(str(int(ch, 36)) for ch in s)
    t = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch) * (2 if i % 2 else 1)
        t += d // 10 + d % 10
    return t % 10 == 0


BOND_COLS = ["isin", "issuer", "symbol", "name", "coupon_pct", "coupon_freq", "maturity", "face_value", "clean_price", "price_date", "rating", "day_count"]


def import_bonds(db: Database, content: bytes, source: str) -> dict:
    df = _csv(content)
    if miss := set(BOND_COLS) - set(df.columns):
        raise InvalidInput("The bond sheet lacks columns", missing_columns=sorted(miss))
    rows, errs = [], []
    for i, r in df.iterrows():
        try:
            isin = r["isin"].strip().upper()
            cpn, freq, face, px = float(r["coupon_pct"]), int(r["coupon_freq"]), float(r["face_value"]), float(r["clean_price"])
            mat, pd_ = date.fromisoformat(r["maturity"].strip()), date.fromisoformat(r["price_date"].strip())
            for ok, why in ((valid_isin(isin), "invalid ISIN check digit"), (0 <= cpn < 50, "coupon_pct outside 0 to 50"), (freq in (1, 2, 4, 12), "coupon_freq must be 1, 2, 4 or 12"),
                            (face > 0, "face_value must be positive"), (5 < px < 300, "clean_price must be quoted per 100"), (mat > pd_, "maturity is before price_date"),
                            (pd_ <= utcnow().date(), "price_date is in the future"), (r["day_count"] in ("30/360", "ACT/ACT", "ACT/365"), "day_count must be 30/360, ACT/ACT or ACT/365")):
                if not ok:
                    raise ValueError(why)
            rows.append((isin, r["issuer"].strip(), r["symbol"].strip().upper() or None, r["name"].strip(), cpn, freq, mat.isoformat(), face, px, pd_.isoformat(), r["rating"].strip() or None, r["day_count"], source))
        except ValueError as e:
            errs.append({"row": i + 2, "error": str(e)})
    if errs or not rows:
        raise InvalidInput("The bond sheet was not imported", errors=errs[:50])
    with db.tx() as c:
        c.executemany(f"INSERT OR REPLACE INTO bonds VALUES({','.join('?' * 13)})", rows)
    return {"bonds": len(rows)}


def days_old(d: str) -> int:
    return (utcnow().date() - datetime.fromisoformat(d).date()).days

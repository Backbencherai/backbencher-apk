import io
from datetime import timedelta

import pytest

from terminal.config import Settings
from terminal.services import Services
from terminal.util import utcnow

PW = "correct horse battery"


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path, data_provider="simulated", enable_transformers=False, cookie_secure=False, _env_file=None)


@pytest.fixture
def sv(settings):
    s = Services(settings)
    yield s
    s.bg.shutdown(wait=True, cancel_futures=True)


def bhavcopy(symbol="RELIANCE", spot=1000.0, step=20, day=None, lot=250) -> bytes:
    """Black-Scholes priced UDiFF rows at 25% volatility, so implied volatility has a known answer."""
    from terminal.engines.derivatives import option_price
    day = day or utcnow().date() - timedelta(days=1)
    exp = utcnow().date() + timedelta(days=45)
    t = (exp - day).days
    cols = "TradDt,BizDt,Sgmt,Src,FinInstrmTp,FinInstrmId,ISIN,TckrSymb,SctySrs,XpryDt,FininstrmActlXpryDt,StrkPric,OptnTp,FinInstrmNm,OpnPric,HghPric,LwPric,ClsPric,LastPric,PrvsClsgPric,UndrlygPric,SttlmPric,OpnIntrst,ChngInOpnIntrst,TtlTradgVol,TtlTrfVal,TtlNbOfTxsExctd,SsnId,NewBrdLotQty"
    rows = [cols]

    def add(tp, i, k, ot, px):
        rows.append(f"{day},{day},FO,NSE,{tp},{i},,{symbol},,{exp},{exp},{k},{ot},X,,,,{px:.4f},,,{spot},{px:.4f},{10000 + i},100,500,,,F1,{lot}")
    add("STF", 1, "", "", spot * 1.008)
    i = 2
    for j in range(-6, 7):
        for ot in ("CE", "PE"):
            k = round(spot / step) * step + j * step
            add("STO", i, k, ot, option_price(spot, k, t, 0.065, 0.25, ot)["price"])
            i += 1
    return "\n".join(rows).encode()


BONDS = b"""isin,issuer,symbol,name,coupon_pct,coupon_freq,maturity,face_value,clean_price,price_date,rating,day_count
INE002A08534,Reliance Industries Limited,RELIANCE,RIL 7.79% 2033,7.79,1,2033-11-10,100000,101.5,2026-12-01,AAA,ACT/ACT
"""


def workbook(sheets: dict[str, list[list]]) -> bytes:
    from openpyxl import Workbook
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()

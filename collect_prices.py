"""全上場銘柄の月次株価（約12年分）を yfinance で集める。
出力: out/prices_monthly.csv.gz, out/splits.csv, out/stock_list.csv
"""
import io, os, time
import pandas as pd, requests, yfinance as yf

JPX_URL = "https://www.jpx.co.jp/markets/statistics-equities/misc/tvdivq0000001vg2-att/data_j.xls"
START = "2014-01-01"
CHUNK = 100
os.makedirs("out", exist_ok=True)

def stock_list():
    r = requests.get(JPX_URL, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    df = pd.read_excel(io.BytesIO(r.content), dtype=str)
    df = df[df["市場・商品区分"].str.contains("プライム|スタンダード|グロース", na=False)]
    df = df[df["市場・商品区分"].str.contains("内国", na=False)]
    df["Code"] = df["コード"].str.strip().str[:4]
    df[["Code", "銘柄名", "市場・商品区分", "33業種区分", "17業種区分"]].to_csv("out/stock_list.csv", index=False)
    return df["Code"].tolist()

def main():
    codes = stock_list()
    tickers = [c + ".T" for c in codes] + ["^N225", "1306.T", "1321.T"]
    print(f"{len(tickers)} 銘柄を取得します")
    rows, splits = [], []
    for i in range(0, len(tickers), CHUNK):
        part = tickers[i:i + CHUNK]
        for attempt in range(4):
            try:
                d = yf.download(part, start=START, auto_adjust=False, actions=True,
                                group_by="column", threads=True, progress=False)
                break
            except Exception as e:
                print("retry", e); time.sleep(30 * (attempt + 1)); d = None
        if d is None or d.empty:
            continue
        close, adj, vol = d["Close"], d["Adj Close"], d["Volume"]
        m = pd.DataFrame({
            "Close": close.resample("ME").last().stack(),
            "AdjClose": adj.resample("ME").last().stack(),
            "TradingValue": (close * vol).resample("ME").mean().stack(),
        }).reset_index()
        m.columns = ["Date", "Ticker", "Close", "AdjClose", "TradingValue"]
        rows.append(m)
        if "Stock Splits" in d:
            s = d["Stock Splits"].stack()
            s = s[s > 0].reset_index(); s.columns = ["Date", "Ticker", "Ratio"]
            splits.append(s)
        print(f"{min(i + CHUNK, len(tickers))}/{len(tickers)}")
        time.sleep(3)
    out = pd.concat(rows)
    out["Code"] = out["Ticker"].str.replace(".T", "", regex=False)
    out.drop(columns="Ticker").to_csv("out/prices_monthly.csv.gz", index=False)
    if splits:
        sp = pd.concat(splits); sp["Code"] = sp["Ticker"].str.replace(".T", "", regex=False)
        sp.drop(columns="Ticker").to_csv("out/splits.csv", index=False)
    print("完了:", out["Ticker"].nunique(), "銘柄", len(out), "行")

if __name__ == "__main__":
    main()

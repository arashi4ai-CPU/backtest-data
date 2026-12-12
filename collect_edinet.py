"""指定した年に提出された有価証券報告書の数字を EDINET API から集める。
使い方: python collect_edinet.py 2020   出力: out/edinet_2020.csv.gz
"""
import datetime as dt, io, os, sys, time, zipfile
import pandas as pd, requests

BASE = "https://api.edinet-fsa.go.jp/api/v2"
KEY = os.environ["EDINET_API_KEY"]
DEADLINE = time.time() + 5.3 * 3600   # GitHubの上限6時間の前に自分で止めて保存する
CTX = {"CurrentYearInstant", "CurrentYearDuration", "Prior1YearInstant", "Prior1YearDuration"}
KEEP = {  # 貸借対照表・損益計算書の主要項目（日本基準とIFRS）
    "CurrentAssets", "Assets", "Liabilities", "CurrentLiabilities", "NetAssets",
    "CashAndDeposits", "InvestmentSecurities", "ShortTermInvestmentSecurities",
    "NotesAndAccountsReceivableTrade", "Inventories", "ShortTermLoansPayable", "LongTermLoansPayable",
    "BondsPayable", "NetSales", "OperatingRevenue1", "GrossProfit", "OperatingIncome", "OrdinaryIncome",
    "ProfitLossAttributableToOwnersOfParent", "ProfitLoss", "DepreciationAndAmortizationOpeCF",
    "NetCashProvidedByUsedInOperatingActivities", "PurchaseOfPropertyPlantAndEquipmentInvCF",
    "CurrentAssetsIFRS", "AssetsIFRS", "LiabilitiesIFRS", "CurrentLiabilitiesIFRS", "EquityIFRS",
    "EquityAttributableToOwnersOfParentIFRS", "CashAndCashEquivalentsIFRS", "OtherFinancialAssetsNCAIFRS",
    "InventoriesIFRS", "RevenueIFRS", "GrossProfitIFRS", "OperatingProfitLossIFRS",
    "ProfitLossAttributableToOwnersOfParentIFRS", "NetCashProvidedByUsedInOperatingActivitiesIFRS",
    "NumberOfIssuedSharesAsOfFiscalYearEndIssuedSharesTotalNumberOfSharesEtc",
    "TotalNumberOfIssuedSharesSummaryOfBusinessResults",
    "NumberOfSharesHeldInOwnNameTreasurySharesEtc", "TotalNumberOfSharesHeldTreasurySharesEtc",
}

def get(url, params, tries=6):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, timeout=120)
            if r.status_code == 200:
                return r
        except requests.RequestException:
            pass
        time.sleep(5 * (i + 1))
    return None

def num(v):
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return None

def parse_csv_zip(content):
    """EDINETのCSV(zip)から必要な数字だけを {列名: 値} で返す。連結を優先し、なければ単体。"""
    z = zipfile.ZipFile(io.BytesIO(content))
    files = [n for n in z.namelist() if n.endswith(".csv") and os.path.basename(n).startswith("jpcrp")]
    if not files:
        return {}
    text = z.read(files[0]).decode("utf-16")
    df = pd.read_csv(io.StringIO(text), sep="\t", dtype=str)
    elem, ctx, val = df.iloc[:, 0], df.iloc[:, 2], df.iloc[:, -1]
    cons, solo = {}, {}
    for e, c, v in zip(elem, ctx, val):
        local = str(e).split(":")[-1]
        if local not in KEEP and not local.endswith("SummaryOfBusinessResults"):
            continue
        base = str(c).replace("_NonConsolidatedMember", "")
        if base not in CTX or (base != c and not c.endswith("_NonConsolidatedMember")):
            continue
        x = num(v)
        if x is None:
            continue
        key = f"{local}|{base}"
        (solo if c.endswith("_NonConsolidatedMember") else cons).setdefault(key, x)
    for k, x in solo.items():
        cons.setdefault(k, x)
    return cons

def main(year):
    os.makedirs("out", exist_ok=True)
    day, end = dt.date(year, 1, 1), min(dt.date(year, 12, 31), dt.date.today())
    docs = []
    while day <= end:
        r = get(f"{BASE}/documents.json", {"date": day.isoformat(), "type": 2, "Subscription-Key": KEY})
        for x in (r.json().get("results") or []) if r else []:
            if x.get("docTypeCode") == "120" and x.get("secCode") and x.get("withdrawalStatus") == "0" \
                    and x.get("csvFlag") == "1":
                docs.append(x)
        day += dt.timedelta(days=1)
        time.sleep(0.1)
    print(f"{year}年: 有価証券報告書 {len(docs)} 件")
    rows = []
    for i, x in enumerate(docs):
        if time.time() > DEADLINE:
            print("時間切れのため、ここまでを保存します"); break
        r = get(f"{BASE}/documents/{x['docID']}", {"type": 5, "Subscription-Key": KEY})
        if not r or not r.content[:2] == b"PK":
            continue
        try:
            vals = parse_csv_zip(r.content)
        except Exception as e:
            print("skip", x["docID"], e); continue
        rows.append({"Code": x["secCode"][:4], "DocID": x["docID"], "Filer": x.get("filerName"),
                     "Submitted": x.get("submitDateTime"), "PeriodStart": x.get("periodStart"),
                     "PeriodEnd": x.get("periodEnd"), **vals})
        if i % 200 == 0:
            print(f"  {i}/{len(docs)}")
        time.sleep(0.2)
    pd.DataFrame(rows).to_csv(f"out/edinet_{year}.csv.gz", index=False)
    print(f"保存: {len(rows)} 件")

if __name__ == "__main__":
    main(int(sys.argv[1]))

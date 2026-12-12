import glob, pandas as pd
fs = sorted(glob.glob("parts/**/edinet_*.csv.gz", recursive=True))
df = pd.concat([pd.read_csv(f, low_memory=False) for f in fs], ignore_index=True)
df.to_csv("final/fundamentals.csv.gz", index=False)
print(len(fs), "年分", len(df), "件")

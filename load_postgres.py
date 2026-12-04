from glob import glob
import json
import pandas as pd
from pandas import DataFrame
from sqlalchemy import create_engine, text

engine = create_engine("postgresql://root:root@localhost:5433/ny_taxi")

files = glob("data/raw/page_*.json")
page_list = []
for file in files:
    json_data = json.load(open(file, "r"))
    df = pd.DataFrame(json_data["results"])
    page_list.append(df)
df = pd.concat(page_list, ignore_index=True)

df["snapshot_month"] = pd.to_datetime(df["processing_date"])

if df["snapshot_month"].unique().size > 1:
    raise ValueError(f"Error: Multiple processing dates found in the DataFrame: {df['snapshot_month'].unique()}.")
elif df["snapshot_month"].unique().size == 0:
    raise ValueError("Error: No processing date found in the DataFrame.")

print(df.shape, df.columns)
df.to_sql("provider_info_raw", engine, if_exists="replace", index=False)
count = pd.read_sql("SELECT COUNT(*) FROM provider_info_raw", engine)
if count.iloc[0, 0] == len(df):
    print(f"Successfully loaded all pages into the database. Total rows: {count.iloc[0, 0]}.")
else:
    print(f"Row count mismatch after loading all pages: DataFrame has {len(df)} rows, but the database has {count.iloc[0, 0]} rows.")

cound_distinct = pd.read_sql("SELECT COUNT(DISTINCT cms_certification_number_ccn) FROM provider_info_raw;", engine )

if cound_distinct.iloc[0, 0] == len(df):
    print(f"Distinct cms_certification_number_ccn count: {cound_distinct.iloc[0, 0]}.")
else:
    print(f"Distinct count mismatch: DataFrame has {len(df['cms_certification_number_ccn'].unique())} distinct cms_certification_number_ccn, but the database has {cound_distinct.iloc[0, 0]} distinct cms_certification_number_ccn.")


set_clause = []
for i in df.columns:
    if i == "snapshot_month" or i == "cms_certification_number_ccn":
        continue
    set_clause.append(f"{i} = EXCLUDED.{i}")
set_clause_str = ", ".join(set_clause)

sql = f"""
INSERT INTO provider_info
SELECT * FROM provider_info_raw
ON CONFLICT (cms_certification_number_ccn, snapshot_month)
DO UPDATE SET {set_clause_str};
"""
with engine.begin() as conn:
    conn.execute(text(sql))
print("Upsert done.")

with open(f'data/raw/page_{0}.json', 'r') as f:
    data = json.load(f)
print(f'API Count: {data["count"]}')
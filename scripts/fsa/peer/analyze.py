"""Build the tidy capital dataset and peer metrics from records.csv."""
import csv, json, yaml
import pandas as pd

cfg = yaml.safe_load(open("../../../config/peer_capital.yaml"))

META = {
 # ticker: (name, sector, peer_group)
 "ABBANK": ("AB Bank", "Bank", "Private conventional"),
 "ALARABANK": ("Al-Arafah Islami Bank", "Bank", "Islamic"),
 "BANKASIA": ("Bank Asia", "Bank", "Private conventional"),
 "BRACBANK": ("BRAC Bank", "Bank", "Private conventional"),
 "DUTCHBANGL": ("Dutch-Bangla Bank", "Bank", "Private conventional"),
 "CITYBANK": ("City Bank", "Bank", "Private conventional"),
 "DHAKABANK": ("Dhaka Bank", "Bank", "Private conventional"),
 "EBL": ("Eastern Bank", "Bank", "Private conventional"),
 "EXIMBANK": ("EXIM Bank", "Bank", "Islamic (merged into Sammilito Islami Bank)"),
 "FIRSTSBANK": ("First Security Islami Bank", "Bank", "Islamic (merged into Sammilito Islami Bank)"),
 "ICBIBANK": ("ICB Islamic Bank", "Bank", "Islamic"),
 "IFIC": ("IFIC Bank", "Bank", "Private conventional"),
 "ISLAMIBANK": ("Islami Bank Bangladesh", "Bank", "Islamic"),
 "JAMUNABANK": ("Jamuna Bank", "Bank", "Private conventional"),
 "MERCANBANK": ("Mercantile Bank", "Bank", "Private conventional"),
 "MIDLANDBNK": ("Midland Bank", "Bank", "Private conventional"),
 "MTB": ("Mutual Trust Bank", "Bank", "Private conventional"),
 "NBL": ("National Bank", "Bank", "Private conventional"),
 "NCCBANK": ("NCC Bank", "Bank", "Private conventional"),
 "NRBBANK": ("NRB Bank", "Bank", "Private conventional"),
 "ONEBANKPLC": ("ONE Bank", "Bank", "Private conventional"),
 "PREMIERBAN": ("Premier Bank", "Bank", "Private conventional"),
 "PRIMEBANK": ("Prime Bank", "Bank", "Private conventional"),
 "RUPALIBANK": ("Rupali Bank", "Bank", "State-owned"),
 "SBACBANK": ("SBAC Bank", "Bank", "Private conventional"),
 "SIBL": ("Social Islami Bank", "Bank", "Islamic (merged into Sammilito Islami Bank)"),
 "STANDBANKL": ("Standard Islami Bank", "Bank", "Islamic"),
 "TRUSTBANK": ("Trust Bank", "Bank", "Private conventional"),
 "UCB": ("United Commercial Bank", "Bank", "Private conventional"),
 "UTTARABANK": ("Uttara Bank", "Bank", "Private conventional"),
 "BAYLEASING": ("Bay Leasing", "NBFI", "NBFI - other"),
 "BDFINANCE": ("Bangladesh Finance", "NBFI", "NBFI - other"),
 "BIFC": ("Bangladesh Industrial Finance", "NBFI", "NBFI - other"),
 "DBH": ("DBH Finance", "NBFI", "NBFI - IDLC core peer"),
 "FAREASTFIN": ("Fareast Finance", "NBFI", "NBFI - other"),
 "FASFIN": ("FAS Finance", "NBFI", "NBFI - other"),
 "FIRSTFIN": ("First Finance", "NBFI", "NBFI - other"),
 "GSPFINANCE": ("GSP Finance", "NBFI", "NBFI - other"),
 "IDLC": ("IDLC Finance", "NBFI", "IDLC"),
 "IPDC": ("IPDC Finance", "NBFI", "NBFI - IDLC core peer"),
 "ISLAMICFIN": ("Islamic Finance & Investment", "NBFI", "NBFI - other"),
 "LANKABAFIN": ("LankaBangla Finance", "NBFI", "NBFI - IDLC core peer"),
 "MIDASFIN": ("MIDAS Financing", "NBFI", "NBFI - other"),
 "NHFIL": ("National Housing Finance", "NBFI", "NBFI - IDLC core peer"),
 "PHOENIXFIN": ("Phoenix Finance", "NBFI", "NBFI - other"),
 "PLFSL": ("Peoples Leasing", "NBFI", "NBFI - other"),
 "PREMIERLEA": ("Premier Leasing", "NBFI", "NBFI - other"),
 "UNIONCAP": ("Union Capital", "NBFI", "NBFI - other"),
 "UNITEDFIN": ("United Finance", "NBFI", "NBFI - IDLC core peer"),
 "ILFSL": ("International Leasing", "NBFI", "NBFI - other"),
 "PUBALIBANK": ("Pubali Bank", "Bank", "Private conventional"),
 "UNIONBANK": ("Union Bank", "Bank", "Islamic (merged into Sammilito Islami Bank)"),
 "PRIMEFIN": ("Prime Finance", "NBFI", "NBFI - other"),
 "UTTARAFIN": ("Uttara Finance", "NBFI", "NBFI - other"),
 "ICB": ("Investment Corporation of Bangladesh", "NBFI", "NBFI - state-owned"),
}

df = pd.read_csv("records.csv", dtype={"pdf_page": str})
num = ["tier1", "tier2", "total_capital", "rwa", "car_pct", "tier1_ratio_pct", "cet1_ratio_pct", "surplus"]
for c in num:
    df[c] = pd.to_numeric(df[c], errors="coerce")
df["name"] = df.ticker.map(lambda t: META[t][0])
df["sector"] = df.ticker.map(lambda t: META[t][1])
df["peer_group"] = df.ticker.map(lambda t: META[t][2])

# Fill Tier 1 ratio where Tier 1 capital and RWA are printed but the ratio is not
m = df.tier1_ratio_pct.isna() & df.tier1.notna() & df.rwa.notna() & (df.rwa != 0)
df.loc[m, "tier1_ratio_pct"] = (df.tier1 / df.rwa * 100).round(2)
df["tier1_ratio_filled"] = m
df.loc[m, "notes"] = df.loc[m, "notes"].fillna("").astype(str).str.cat(["Tier 1 ratio computed"] * int(m.sum()), sep="; ").str.lstrip("; ")

# Recompute check
df["car_recalc"] = (df.total_capital / df.rwa * 100).round(2)
df["car_diff_pp"] = (df.car_recalc - df.car_pct).round(2)
df["check_flag"] = df.car_diff_pp.abs().gt(0.15) | df.notes.fillna("").str.contains("CHECK")

def req(row):
    if row.sector == "Bank":
        b = cfg["bank"]
        return b["required_crar_pct"], b["min_crar_pct"], (row.rwa * b["required_crar_pct"] / 100 if pd.notna(row.rwa) else None)
    n = cfg["nbfi"]
    r = max(row.rwa * n["min_car_pct"] / 100, n["min_capital_floor_bdt_mn"]) if pd.notna(row.rwa) else None
    return n["min_car_pct"], n["min_car_pct"], r

out = df.apply(req, axis=1, result_type="expand")
df["required_pct"], df["minimum_pct"], df["required_capital"] = out[0], out[1], out[2]
df["headroom_pp"] = (df.car_pct - df.required_pct).round(2)
df["surplus_vs_required"] = (df.total_capital - df.required_capital).round(1)
df["capital_needed"] = (-df.surplus_vs_required).clip(lower=0).round(1)
fl = df.notes.fillna("").str.lower()
df["forbearance_flag"] = fl.str.contains("forbearance|deferr|unadjusted|not deducted|not been adjusted")

def status(r):
    if pd.isna(r.car_pct):
        return "n/a"
    if r.car_pct < 0:
        return "Negative capital"
    if r.car_pct < r.minimum_pct:
        return "Below minimum"
    if r.car_pct < r.required_pct:
        return "Below buffer"
    return "Compliant"
df["status"] = df.apply(status, axis=1)
df.to_csv("capital_tidy.csv", index=False)

# Latest view: prefer FY2025, else FY2024; solo first, conso fallback
lat = []
for t, g in df.groupby("ticker"):
    for fy in (2026, 2025, 2024, 2023, 2022, 2021):
        gg = g[(g.fy == fy) & g.car_pct.notna()]
        if len(gg):
            solo = gg[gg.scope == "solo"]
            pick = solo.iloc[0] if len(solo) else gg.iloc[0]
            prev = g[(g.fy == fy - 1) & (g.scope == pick.scope) & g.car_pct.notna()]
            conso = gg[gg.scope == "conso"]
            d = pick.to_dict()
            d["latest_fy"] = fy
            d["stale"] = fy < 2024
            d["car_prev"] = prev.car_pct.iloc[0] if len(prev) else None
            d["car_change_pp"] = round(pick.car_pct - d["car_prev"], 2) if d["car_prev"] is not None else None
            d["car_conso"] = conso.car_pct.iloc[0] if len(conso) else None
            lat.append(d)
            break
L = pd.DataFrame(lat)
L.to_csv("capital_latest.csv", index=False)
print(L.groupby(["sector", "status"]).size())
print(df[df.check_flag][["ticker", "fy", "scope", "car_pct", "car_recalc", "notes"]].to_string())

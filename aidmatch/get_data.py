"""Download the study's raw files: Census, USDA and BLS. No account needed.
BLS allows 25 requests a day without a key; one run uses 7."""
from concurrent.futures import ThreadPoolExecutor

import requests

from .fetch import HEADERS
from .monitor import ROOT

RAW = ROOT / "data" / "raw"
CENSUS = "https://www2.census.gov/programs-surveys/saipe/datasets"
FIPS = [f"42{i:03d}" for i in range(1, 134, 2)]


def census(job):
    name, url = job
    r = requests.get(url, headers=HEADERS, timeout=100)
    r.raise_for_status()
    (RAW / name).write_bytes(r.content)


def bls(job):
    counties, start, end = job
    r = requests.post("https://api.bls.gov/publicAPI/v1/timeseries/data/", timeout=40, json={
        "seriesid": [f"LAUCN{c}0000000003" for c in counties], "startyear": str(start), "endyear": str(end)}).json()
    if r["status"] != "REQUEST_SUCCEEDED":
        raise RuntimeError(r["message"])
    return [(s["seriesID"][5:10], d["year"], d["period"], d["value"]) for s in r["Results"]["series"] for d in s["data"]]


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    files = [("cntysnap.csv", f"{CENSUS}/time-series/model-tables/cntysnap.csv")] + [
        (f"est{y % 100}-pa.txt", f"{CENSUS}/{y}/{y}-state-and-county/est{y % 100}-pa.txt") for y in range(2010, 2026)]
    files += [(f"pums/csv_{k}{s}.zip", f"https://www2.census.gov/programs-surveys/acs/data/pums/2024/1-Year/csv_{k}{s}.zip") for k in "hp" for s in ("pa", "ct")]
    files += [(f"{n}.xlsx", f"https://www.fna.usda.gov/sites/default/files/resource-files/{n}.xlsx")
              for n in ("wicagencies2025ytd-12", "wicagencies2026ytd-12", "26wifypart-12", "25wifyavgfd-costs-12")]
    files += [(f"wicagencies{y}ytd-12.xlsx", f"https://www.fna.usda.gov/sites/default/files/resource-files/wicagencies{y}ytd-12.xlsx") for y in (2022, 2023, 2024)]
    state = "https://wic.health.beta.pa.gov/PAWIC/documents/ProgramData"
    files += [("county/pa_wic_by_county.pdf", f"{state}/PA%20WIC%20PPT.pdf"), ("county/pa_wic_by_type.pdf", f"{state}/PA%20WIC%20PPT%20WIC%20Type.pdf"),
              ("county/b17024.dat", "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b17024.dat"),
              ("county/gaz.zip", "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_counties_national.zip"),
              ("county/tract_puma.txt", "https://www2.census.gov/geo/docs/maps-data/data/rel2020/2020_Census_Tract_to_2020_PUMA.txt")]
    for folder in ("pums", "county"):
        (RAW / folder).mkdir(exist_ok=True)
    cpi = requests.post("https://api.bls.gov/publicAPI/v1/timeseries/data/", timeout=40,
                        json={"seriesid": ["CUUR0000SA0"], "startyear": "2024", "endyear": "2026"})
    (RAW / "bls_cpi.json").write_text(cpi.text)
    jobs = [(FIPS[i:i + 25], a, b) for i in range(0, 67, 25) for a, b in ((2010, 2019), (2020, 2025))]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(census, files))
        rows = sorted({row for part in pool.map(bls, jobs) for row in part})
    (RAW / "bls_laus_pa.csv").write_text("fips,year,period,unemployment_rate\n" + "\n".join(map(",".join, rows)) + "\n")
    print(f"Saved {len(files)} files and {len(rows)} unemployment rows.")

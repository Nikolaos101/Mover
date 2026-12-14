"""MoveMatch Stockholm - find a job and a home together (Streamlit version)."""
import math

import pandas as pd
import requests
import streamlit as st

st.set_page_config(page_title="MoveMatch Stockholm", page_icon="🏠", layout="wide")

JOBTECH_API = "https://jobsearch.api.jobtechdev.se/search"
STOCKHOLM_REGION = "CifL_Rzy_Mku"  # verify at https://taxonomy.api.jobtechdev.se
NET_FACTOR = 0.75  # rough net pay after tax

SAMPLE_JOBS = [
    ("Backend developer", "Northlight Tech", "Kista", "Tech", 59.403, 17.944),
    ("Frontend developer", "Kista Digital", "Kista", "Tech", 59.405, 17.950),
    ("Data analyst", "Fjord Analytics", "Solna", "Tech", 59.360, 18.001),
    ("Product designer", "Brightpath", "Hammarby Sjöstad", "Tech", 59.304, 18.103),
    ("IT support technician", "Sundby Systems", "Sundbyberg", "Tech", 59.361, 17.971),
    ("Registered nurse", "Södra Vård", "Södermalm", "Healthcare", 59.315, 18.071),
    ("Care assistant", "Hägersten Omsorg", "Hägersten", "Healthcare", 59.296, 17.962),
    ("Dental assistant", "Solna Tandvård", "Solna", "Healthcare", 59.362, 18.004),
    ("Restaurant staff", "Kajen Kitchen", "Stockholm City", "Hospitality", 59.331, 18.059),
    ("Hotel receptionist", "Mälar Hotel", "Stockholm City", "Hospitality", 59.334, 18.063),
    ("Barista", "Söder Coffee", "Södermalm", "Hospitality", 59.317, 18.068),
    ("Warehouse operator", "Nordfrakt", "Huddinge", "Logistics", 59.236, 17.982),
    ("Delivery driver", "Snabbleverans", "Nacka", "Logistics", 59.311, 18.160),
    ("Site worker", "Bygg Syd", "Nacka", "Construction", 59.310, 18.164),
    ("Electrician", "Elteam Stockholm", "Hägersten", "Construction", 59.298, 17.958),
    ("Shop assistant", "Mall of Scandinavia Retail", "Solna", "Retail", 59.371, 18.006),
]
HOMES = [
    ("1 room, Kista", "Kista", 59.403, 17.944, 9200, "second-hand", 28),
    ("2 rooms, Kista", "Kista", 59.407, 17.936, 12400, "first-hand", 46),
    ("1 room, Sundbyberg", "Sundbyberg", 59.361, 17.971, 10500, "first-hand", 31),
    ("Shared room, Södermalm", "Södermalm", 59.315, 18.071, 7500, "sublet", 14),
    ("1 room, Södermalm", "Södermalm", 59.312, 18.062, 13900, "second-hand", 30),
    ("2 rooms, Hammarby Sjöstad", "Hammarby Sjöstad", 59.304, 18.103, 15800, "second-hand", 52),
    ("1 room, Hägersten", "Hägersten", 59.296, 17.962, 8900, "sublet", 26),
    ("2 rooms, Huddinge", "Huddinge", 59.236, 17.982, 11200, "first-hand", 48),
    ("1 room, Solna", "Solna", 59.360, 18.001, 12900, "second-hand", 33),
    ("Studio, City", "Stockholm City", 59.331, 18.059, 14500, "sublet", 25),
    ("1 room, Nacka", "Nacka", 59.310, 18.164, 10800, "first-hand", 29),
    ("Shared room, Nacka", "Nacka", 59.306, 18.150, 6900, "sublet", 12),
    ("1 room, Huddinge", "Huddinge", 59.240, 17.990, 8600, "second-hand", 27),
    ("2 rooms, Sundbyberg", "Sundbyberg", 59.365, 17.975, 14200, "second-hand", 45),
]
CONTRACT_NOTE = {
    "first-hand": "Usually needs housing queue time.",
    "second-hand": "Time-limited. Needs landlord consent.",
    "sublet": "Short term. Higher scam risk, never pay before a viewing and signed contract.",
}
CHECKLIST = [
    ("6–8 weeks before", "Apply for jobs and ask for a written offer letter to show landlords."),
    ("4–6 weeks before", "Search sublets and second-hand homes. Pay only after a viewing and a signed contract."),
    ("Before you travel", "Check your right to work and residence permit status."),
    ("Arrival week", "Get a signed rental contract and register your address."),
    ("Arrival week", "Apply for a personnummer at Skatteverket."),
    ("After your personnummer", "Open a bank account and set up BankID."),
    ("First month", "Set up electricity, internet and an SL travel card."),
    ("First months", "Sign up for SFI Swedish classes."),
]


def distance_km(lat1, lon1, lat2, lon2):
    r = 6371
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def estimate_commute(lat1, lon1, lat2, lon2):
    """Rough minutes. Replace with real SL journey times via Trafiklab later."""
    return round(10 + distance_km(lat1, lon1, lat2, lon2) * 3.5)


def affordability(salary, rent):
    ratio = salary / rent
    if ratio >= 3:
        return "✅ Meets the 3× income rule"
    if ratio >= 2.5:
        return "⚠️ Borderline on income"
    return "❌ Likely too tight"


@st.cache_data(ttl=600, show_spinner=False)
def load_jobs(query):
    """Live jobs from JobTech, falling back to sample jobs."""
    try:
        r = requests.get(
            JOBTECH_API,
            params={"q": query, "region": STOCKHOLM_REGION, "limit": 50},
            headers={"accept": "application/json"},
            timeout=8,
        )
        r.raise_for_status()
        jobs = []
        for h in r.json().get("hits", []):
            coords = (h.get("workplace_address") or {}).get("coordinates")
            if not coords or coords[0] is None:
                continue
            jobs.append({
                "title": h.get("headline", "Job"),
                "employer": (h.get("employer") or {}).get("name", "Unknown employer"),
                "city": (h.get("workplace_address") or {}).get("municipality", ""),
                "sector": (h.get("occupation_group") or {}).get("label", ""),
                "lat": coords[1], "lon": coords[0],
                "url": h.get("webpage_url"),
            })
        return jobs, "live"
    except Exception:
        q = query.lower()
        jobs = [
            {"title": t, "employer": e, "city": c, "sector": s, "lat": la, "lon": lo, "url": None}
            for t, e, c, s, la, lo in SAMPLE_JOBS
            if not q or q in f"{t} {e} {s}".lower()
        ]
        return jobs, "sample"


def jobs_near(home, jobs, max_minutes):
    out = []
    for j in jobs:
        m = estimate_commute(home["lat"], home["lon"], j["lat"], j["lon"])
        if m <= max_minutes:
            out.append({**j, "minutes": m})
    return sorted(out, key=lambda j: j["minutes"])


def homes_near(job, max_minutes, salary):
    out = []
    for title, area, lat, lon, rent, contract, size in HOMES:
        m = estimate_commute(job["lat"], job["lon"], lat, lon)
        if m <= max_minutes:
            out.append({"title": title, "area": area, "lat": lat, "lon": lon, "rent": rent,
                        "contract": contract, "size": size, "minutes": m,
                        "ratio": salary / rent if salary else 0})
    return sorted(out, key=lambda r: (r["ratio"] < 3, r["minutes"]))


def home_card(r, salary, show_minutes=True):
    with st.container(border=True):
        c1, c2 = st.columns([3, 1])
        c1.markdown(f"**{r['title']}** · {r['size']} m²")
        c2.markdown(f"**{r['rent']:,} kr**".replace(",", " "))
        bits = []
        if show_minutes:
            bits.append(f"About {r['minutes']} min commute")
        if salary:
            bits.append(f"{round(r['rent'] / (salary * NET_FACTOR) * 100)}% of net pay")
        if bits:
            st.write(" · ".join(bits))
        if salary:
            st.write(affordability(salary, r["rent"]))
        st.caption(f"{r['contract'].capitalize()}: {CONTRACT_NOTE[r['contract']]}")


def job_card(j, key):
    with st.container(border=True):
        c1, c2 = st.columns([4, 1])
        c1.markdown(f"**{j['title']}**  \n{j['employer']}, {j['city']}")
        c2.write(f"~{j['minutes']} min")
        if j.get("sector"):
            st.caption(j["sector"])
        if j.get("url"):
            st.markdown(f"[Apply for this job]({j['url']})")
        else:
            st.caption("Sample job, no application link.")


st.title("🏠 MoveMatch Stockholm")
st.caption("Pick a job. See the homes you can actually get near it.")

with st.sidebar:
    st.header("Your search")
    query = st.text_input("Job search", placeholder="nurse, developer, chef")
    salary = st.number_input("Monthly gross pay (kr)", min_value=0, value=35000, step=500)
    max_minutes = st.select_slider("Longest commute (min)", options=[30, 45, 60], value=45)

tab_home, tab_job, tab_list = st.tabs(["Find a home first", "Find a job first", "Arrival checklist"])
jobs, source = load_jobs(query)
if source == "sample":
    st.info("Showing sample jobs. The live JobTech feed was not reachable.")

with tab_home:
    st.subheader("Browse homes, then see jobs nearby")
    f1, f2, f3 = st.columns(3)
    areas = sorted({h[1] for h in HOMES})
    pick_areas = f1.multiselect("Area", areas, placeholder="All areas")
    pick_contracts = f2.multiselect("Contract type", ["first-hand", "second-hand", "sublet"],
                                    placeholder="All types")
    max_rent = f3.slider("Max rent (kr)", 5000, 20000, 20000, step=500)

    homes = [dict(title=t, area=a, lat=la, lon=lo, rent=r, contract=c, size=s)
             for t, a, la, lo, r, c, s in HOMES
             if (not pick_areas or a in pick_areas)
             and (not pick_contracts or c in pick_contracts) and r <= max_rent]
    homes.sort(key=lambda h: h["rent"])

    if not homes:
        st.warning("No homes match these filters. Widen the area, type or rent.")
    else:
        st.map(pd.DataFrame(homes)[["lat", "lon"]])
        st.caption(f"{len(homes)} homes. Open a home to see jobs within {max_minutes} minutes.")
        for i, h in enumerate(homes):
            nearby = jobs_near(h, jobs, max_minutes)
            home_card(h, salary, show_minutes=False)
            with st.expander(f"{len(nearby)} jobs near {h['title']}"):
                if not nearby:
                    st.write("No jobs within this commute. Allow a longer commute or clear the job search.")
                for k, j in enumerate(nearby[:8]):
                    job_card(j, key=f"hj{i}_{k}")
                if len(nearby) > 8:
                    st.caption(f"Showing the closest 8 of {len(nearby)} jobs.")

with tab_job:
    st.subheader("Pick a job, then see homes near it")
    if not jobs:
        st.warning("No jobs found. Try a broader search.")
    else:
        labels = [f"{j['title']} - {j['employer']}, {j['city']}" for j in jobs]
        job = jobs[labels.index(st.selectbox("Choose a job", labels))]
        if job["url"]:
            st.markdown(f"[Open the job ad]({job['url']})")
        rows = homes_near(job, max_minutes, salary)
        if not rows:
            st.warning(f"No homes within {max_minutes} minutes. Allow a longer commute.")
        else:
            left, right = st.columns([3, 2])
            with left:
                st.markdown(f"**Homes near {job['employer']}**")
                for r in rows:
                    home_card(r, salary)
            with right:
                st.markdown("**Map**")
                pts = [{"lat": job["lat"], "lon": job["lon"], "color": "#b3243b"}] + [
                    {"lat": r["lat"], "lon": r["lon"], "color": "#2a6f97"} for r in rows]
                st.map(pd.DataFrame(pts), color="color")
                st.caption("Red is the workplace, blue are homes.")

st.caption("Commute times are estimates from distance. Net pay assumes about 25% tax. "
           "Housing listings are sample data until you connect a provider.")

with tab_list:
    st.subheader("Your move, in order")
    for i, (when, what) in enumerate(CHECKLIST):
        st.checkbox(f"**{when}**: {what}", key=f"step{i}")
    st.caption("Rules change. Confirm each step with Skatteverket and the Swedish Migration Agency.")

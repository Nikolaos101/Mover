"""MoveMatch Stockholm - find a job and a home together (Streamlit version).

Content is shown in English, Swedish (Svenska) or both. Live job ads from JobTech are
written in Swedish, so they are machine translated to English when you ask for English.
"""
import base64
import math
import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from urllib.parse import quote

import pandas as pd
import requests
import streamlit as st

try:
    from deep_translator import GoogleTranslator
except Exception:  # translation is optional
    GoogleTranslator = None

st.set_page_config(page_title="MoveMatch Stockholm", page_icon="🏠", layout="wide")

JOBTECH_API = "https://jobsearch.api.jobtechdev.se/search"
STOCKHOLM_REGION = "CifL_Rzy_Mku"  # verify at https://taxonomy.api.jobtechdev.se
NET_FACTOR = 0.75  # rough net pay after tax
PLATSBANKEN = "https://arbetsformedlingen.se/platsbanken/annonser?q="

# ------------------------------------------------------------------ data
# (title_en, title_sv, employer, city, sector, lat, lon, description_en, description_sv)
SAMPLE_JOBS = [
    ("Backend developer", "Backendutvecklare", "Northlight Tech", "Kista", "Tech", 59.403, 17.944,
     "Build and run APIs for a logistics platform. Python or Java, hybrid work, English-speaking team.",
     "Bygg och drift av API:er för en logistikplattform. Python eller Java, hybridarbete, engelsktalande team."),
    ("Frontend developer", "Frontendutvecklare", "Kista Digital", "Kista", "Tech", 59.405, 17.950,
     "Create web interfaces in React for banking customers. Good English is enough to start.",
     "Utveckla webbgränssnitt i React för bankkunder. Bra engelska räcker för att börja."),
    ("Data analyst", "Dataanalytiker", "Fjord Analytics", "Solna", "Tech", 59.360, 18.001,
     "Turn sales data into dashboards and reports. SQL and a BI tool required.",
     "Förvandla försäljningsdata till dashboards och rapporter. SQL och BI-verktyg krävs."),
    ("Product designer", "Produktdesigner", "Brightpath", "Hammarby Sjöstad", "Tech", 59.304, 18.103,
     "Design mobile app features from research to prototype. Portfolio required.",
     "Designa funktioner i mobilapp från research till prototyp. Portfolio krävs."),
    ("IT support technician", "IT-supporttekniker", "Sundby Systems", "Sundbyberg", "Tech", 59.361, 17.971,
     "First-line help for office staff, laptops and accounts. Swedish and English.",
     "Förstalinjens hjälp till kontorspersonal, datorer och konton. Svenska och engelska."),
    ("Registered nurse", "Sjuksköterska", "Södra Vård", "Södermalm", "Healthcare", 59.315, 18.071,
     "Ward nurse in a medical clinic. Swedish license and good Swedish required.",
     "Sjuksköterska på vårdavdelning. Svensk legitimation och goda kunskaper i svenska krävs."),
    ("Care assistant", "Undersköterska", "Hägersten Omsorg", "Hägersten", "Healthcare", 59.296, 17.962,
     "Support older residents in a care home. Day and evening shifts. Swedish required.",
     "Stöd till äldre boende på ett vårdboende. Dag- och kvällspass. Svenska krävs."),
    ("Dental assistant", "Tandsköterska", "Solna Tandvård", "Solna", "Healthcare", 59.362, 18.004,
     "Assist dentists and look after patients. Full time, daytime hours.",
     "Assistera tandläkare och ta hand om patienter. Heltid, dagtid."),
    ("Restaurant staff", "Restaurangbiträde", "Kajen Kitchen", "Stockholm City", "Hospitality", 59.331, 18.059,
     "Serve and prepare food in a busy waterfront restaurant. No experience needed.",
     "Servering och matlagning på en välbesökt restaurang vid vattnet. Ingen erfarenhet krävs."),
    ("Hotel receptionist", "Hotellreceptionist", "Mälar Hotel", "Stockholm City", "Hospitality", 59.334, 18.063,
     "Check guests in and out, answer questions. English essential, Swedish a plus.",
     "In- och utcheckning av gäster samt frågor. Engelska är ett måste, svenska meriterande."),
    ("Barista", "Barista", "Söder Coffee", "Södermalm", "Hospitality", 59.317, 18.068,
     "Make coffee and run the counter in a neighborhood café. Part time or full time.",
     "Brygga kaffe och sköta kassan på ett kvarterscafé. Deltid eller heltid."),
    ("Warehouse operator", "Lagerarbetare", "Nordfrakt", "Huddinge", "Logistics", 59.236, 17.982,
     "Pick, pack and load goods. Forklift license is a plus. Shift work.",
     "Plocka, packa och lasta gods. Truckkort är meriterande. Skiftarbete."),
    ("Delivery driver", "Bud", "Snabbleverans", "Nacka", "Logistics", 59.311, 18.160,
     "Deliver parcels across Stockholm. Driving license B required.",
     "Leverera paket i Stockholm. B-körkort krävs."),
    ("Site worker", "Byggarbetare", "Bygg Syd", "Nacka", "Construction", 59.310, 18.164,
     "General site work on new housing. Safety training provided.",
     "Allmänt byggarbete på nya bostäder. Säkerhetsutbildning ingår."),
    ("Electrician", "Elektriker", "Elteam Stockholm", "Hägersten", "Construction", 59.298, 17.958,
     "Install and service electrical systems in apartments. Certification required.",
     "Installera och serva elsystem i lägenheter. Behörighet krävs."),
    ("Shop assistant", "Butiksbiträde", "Scandi Retail", "Solna", "Retail", 59.371, 18.006,
     "Help customers and keep the shop floor tidy. Weekend shifts.",
     "Hjälpa kunder och hålla butiken ren och fräsch. Helgpass."),
]
# (title_en, title_sv, area, lat, lon, rent, contract, size_m2, description_en, description_sv)
HOMES = [
    ("1 room, Kista", "1 rum, Kista", "Kista", 59.403, 17.944, 9200, "second-hand", 28,
     "Bright studio flat near the metro and tech offices. Kitchenette, shower room, fiber internet.",
     "Ljus etta nära tunnelbanan och techkontoren. Pentry, duschrum och fiber."),
    ("2 rooms, Kista", "2 rum, Kista", "Kista", 59.407, 17.936, 12400, "first-hand", 46,
     "Quiet two-room flat with balcony and laundry room in the building.",
     "Lugn tvåa med balkong och tvättstuga i huset."),
    ("1 room, Sundbyberg", "1 rum, Sundbyberg", "Sundbyberg", 59.361, 17.971, 10500, "first-hand", 31,
     "Compact flat five minutes from the commuter train. Renovated kitchen.",
     "Kompakt lägenhet fem minuter från pendeltåget. Renoverat kök."),
    ("Shared room, Södermalm", "Delat rum, Södermalm", "Södermalm", 59.315, 18.071, 7500, "sublet", 14,
     "Room in a shared flat with two flatmates. Bills included. Short term only.",
     "Rum i delad lägenhet med två andra. Hyran inkluderar el. Endast kortsiktigt."),
    ("1 room, Södermalm", "1 rum, Södermalm", "Södermalm", 59.312, 18.062, 13900, "second-hand", 30,
     "Cosy flat on a lively street with cafés and shops. Old building with high ceilings.",
     "Mysig lägenhet på en livlig gata med caféer och butiker. Gammal byggnad med högt i tak."),
    ("2 rooms, Hammarby Sjöstad", "2 rum, Hammarby Sjöstad", "Hammarby Sjöstad", 59.304, 18.103, 15800,
     "second-hand", 52,
     "Modern flat by the water with balcony and tram nearby. Good for couples.",
     "Modern lägenhet vid vattnet med balkong och spårvagn i närheten. Bra för par."),
    ("1 room, Hägersten", "1 rum, Hägersten", "Hägersten", 59.296, 17.962, 8900, "sublet", 26,
     "Furnished flat for a six-month sublet. Close to the metro and a supermarket.",
     "Möblerad lägenhet för sex månaders andrahandsuthyrning. Nära tunnelbana och mataffär."),
    ("2 rooms, Huddinge", "2 rum, Huddinge", "Huddinge", 59.236, 17.982, 11200, "first-hand", 48,
     "Family-friendly two-room flat near the train, parks and a school.",
     "Familjevänlig tvåa nära tåg, parker och skola."),
    ("1 room, Solna", "1 rum, Solna", "Solna", 59.360, 18.001, 12900, "second-hand", 33,
     "Neat flat close to the city and the Arena district. Includes a storage unit.",
     "Fräsch lägenhet nära city och Arenastaden. Förråd ingår."),
    ("Studio, City", "Studio, City", "Stockholm City", 59.331, 18.059, 14500, "sublet", 25,
     "Central furnished studio, walking distance to the central station. Sublet for up to a year.",
     "Centralt möblerad studio nära Centralen. Andrahandsuthyrning i upp till ett år."),
    ("1 room, Nacka", "1 rum, Nacka", "Nacka", 59.310, 18.164, 10800, "first-hand", 29,
     "Flat near forest trails and the Nacka bus hub. Quiet building.",
     "Lägenhet nära skogsstigar och Nacka bussterminal. Lugnt hus."),
    ("Shared room, Nacka", "Delat rum, Nacka", "Nacka", 59.306, 18.150, 6900, "sublet", 12,
     "Cheap room in a shared house for a short stay. Shared kitchen and bathroom.",
     "Billigt rum i delat hus för kortare vistelse. Delat kök och badrum."),
    ("1 room, Huddinge", "1 rum, Huddinge", "Huddinge", 59.240, 17.990, 8600, "second-hand", 27,
     "Affordable flat on the south side. Ten minutes on foot to the commuter train.",
     "Prisvärd lägenhet i söder. Tio minuters promenad till pendeltåget."),
    ("2 rooms, Sundbyberg", "2 rum, Sundbyberg", "Sundbyberg", 59.365, 17.975, 14200, "second-hand", 45,
     "Spacious two-room flat with new floors. Fast metro and train connections.",
     "Rymlig tvåa med nya golv. Snabba förbindelser med tunnelbana och tåg."),
]
CONTRACT = {  # label_en, label_sv, note_en, note_sv, where to search for real listings
    "first-hand": ("First-hand contract", "Förstahandskontrakt",
                   "Usually needs housing queue time.", "Kräver oftast kötid.",
                   [("Bostadsförmedlingen", "https://bostad.stockholm.se")]),
    "second-hand": ("Second-hand contract", "Andrahandskontrakt",
                    "Time-limited. Needs landlord consent.", "Tidsbegränsat. Kräver hyresvärdens tillstånd.",
                    [("Blocket Bostad", "https://bostad.blocket.se"), ("Qasa", "https://qasa.com/se")]),
    "sublet": ("Sublet", "Andrahandsuthyrning",
               "Short term. Higher scam risk: never pay before a viewing and a signed contract.",
               "Kortsiktigt. Högre risk för bedrägerier: betala aldrig före visning och skriftligt kontrakt.",
               [("Blocket Bostad", "https://bostad.blocket.se"), ("Qasa", "https://qasa.com/se")]),
}
CHECKLIST = [
    ("6–8 weeks before", "6–8 veckor innan",
     "Apply for jobs and ask for a written offer letter to show landlords.",
     "Sök jobb och be om ett skriftligt anställningserbjudande att visa hyresvärdar."),
    ("4–6 weeks before", "4–6 veckor innan",
     "Search sublets and second-hand homes. Pay only after a viewing and a signed contract.",
     "Sök andrahandsbostäder. Betala först efter visning och skriftligt kontrakt."),
    ("Before you travel", "Innan du reser",
     "Check your right to work and residence permit status.",
     "Kontrollera din arbets- och uppehållsrätt."),
    ("Arrival week", "Ankomstveckan",
     "Get a signed rental contract and register your address.",
     "Skaffa ett undertecknat hyreskontrakt och registrera din adress."),
    ("Arrival week", "Ankomstveckan",
     "Apply for a personnummer at Skatteverket.", "Ansök om personnummer hos Skatteverket."),
    ("After your personnummer", "Efter personnumret",
     "Open a bank account and set up BankID.", "Öppna bankkonto och skaffa BankID."),
    ("First month", "Första månaden",
     "Set up electricity, internet and an SL travel card.", "Ordna el, internet och SL-kort."),
    ("First months", "Första månaderna",
     "Sign up for SFI Swedish classes.", "Anmäl dig till SFI, svenska för invandrare."),
]
GLOSSARY = {  # Swedish job words -> English (longest first is applied automatically)
    "systemutvecklare": "software developer", "webbutvecklare": "web developer",
    "backendutvecklare": "backend developer", "frontendutvecklare": "frontend developer",
    "utvecklare": "developer", "sjuksköterska": "nurse", "undersköterska": "care assistant",
    "tandsköterska": "dental nurse", "läkare": "doctor", "fysioterapeut": "physiotherapist",
    "lagerarbetare": "warehouse worker", "lagermedarbetare": "warehouse associate",
    "truckförare": "forklift driver", "chaufför": "driver", "bud": "courier",
    "butiksbiträde": "shop assistant", "säljare": "salesperson", "kock": "chef",
    "restaurangbiträde": "restaurant staff", "servitör": "waiter", "städare": "cleaner",
    "lärare": "teacher", "förskollärare": "preschool teacher", "barnskötare": "childcare worker",
    "elektriker": "electrician", "snickare": "carpenter", "byggarbetare": "construction worker",
    "målare": "painter", "ekonom": "economist", "administratör": "administrator",
    "kundtjänst": "customer service", "vaktmästare": "caretaker", "projektledare": "project manager",
    "tekniker": "technician", "mekaniker": "mechanic", "ingenjör": "engineer",
    "vikarie": "substitute", "sommarjobb": "summer job", "deltid": "part-time",
    "heltid": "full-time", "timanställd": "hourly employee", "sökes": "wanted",
    "erfaren": "experienced", "dataanalytiker": "data analyst", "produktdesigner": "product designer",
}
_STEMS = {(k[:-1] if k.endswith("a") else k): v for k, v in GLOSSARY.items()}  # also matches plurals
_GLOSS_RE = re.compile(
    r"\b(" + "|".join(sorted(map(re.escape, _STEMS), key=len, reverse=True)) + r")\w*", re.IGNORECASE
)


def gloss(text):
    return _GLOSS_RE.sub(lambda m: _STEMS[m.group(1).lower()], text or "")


@lru_cache(maxsize=1024)
def translate(text):
    """Swedish -> English machine translation. Returns None if unavailable."""
    if not text or GoogleTranslator is None:
        return None
    try:
        return GoogleTranslator(source="sv", target="en").translate(text[:1500])
    except Exception:
        return None


def translate_many(texts):
    texts = [t for t in set(texts) if t]
    if texts:
        with ThreadPoolExecutor(max_workers=8) as ex:
            list(ex.map(translate, texts))


# ------------------------------------------------------------------ language helpers
def bi(en, sv):
    """One line. Both languages show as 'English (Svenska)'."""
    if LANG == "en" or not sv:
        return en
    if LANG == "sv":
        return sv
    return en if en == sv else f"{en} ({sv})"


def bib(en, sv):
    """Block of text. Both languages show as English, then Swedish in italics."""
    if LANG == "en" or not sv:
        return en
    if LANG == "sv":
        return sv
    return en if en == sv else f"{en}\n\n*{sv}*"


# ------------------------------------------------------------------ maths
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
        return bi("✅ Meets the 3× income rule", "✅ Uppfyller inkomstkravet 3× hyran")
    if ratio >= 2.5:
        return bi("⚠️ Borderline on income", "⚠️ Gränsfall för inkomstkravet")
    return bi("❌ Likely too tight", "❌ Troligen för tight")


# ------------------------------------------------------------------ photos
def house_svg(i):
    """Illustration of the building. Replace with a real photo URL via the 'photo' field."""
    pal = [("#cfe3ee", "#2a6f97"), ("#f1dfd0", "#b3243b"), ("#d9ead8", "#3d7a4a"),
           ("#e5dff2", "#5b4a9a"), ("#f6ecc9", "#a87a12")][i % 5]
    sky, wall = pal
    floors, cols = 2 + i % 3, 3 + i % 2
    w, h = 40 * cols + 40, 34 * floors + 50
    wins = "".join(
        f'<rect x="{30 + c * 40}" y="{14 + f * 34}" width="22" height="20" rx="2" fill="#fff" opacity=".85"/>'
        for f in range(floors) for c in range(cols)
    )
    door = f'<rect x="{w // 2 - 10}" y="{h - 40}" width="20" height="30" rx="2" fill="#12263a"/>'
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w + 20} {h + 20}">'
           f'<rect width="100%" height="100%" fill="{sky}"/>'
           f'<rect x="0" y="{h + 6}" width="100%" height="14" fill="#8aa88f"/>'
           f'<g transform="translate(10,6)"><rect x="10" y="0" width="{w - 20}" height="{h}" fill="{wall}"/>{wins}{door}</g></svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def show_photo(i, home):
    if home.get("photo"):
        st.image(home["photo"])
    else:
        st.markdown(f'<img src="{house_svg(i)}" style="width:100%;border-radius:8px">', unsafe_allow_html=True)
        st.caption(bi("Illustration, not a real photo", "Illustration, inte ett riktigt foto"))


# ------------------------------------------------------------------ jobs
@st.cache_data(ttl=600, show_spinner=False)
def load_jobs(query):
    """Live jobs from JobTech, falling back to sample jobs."""
    try:
        r = requests.get(JOBTECH_API, params={"q": query, "region": STOCKHOLM_REGION, "limit": 50},
                         headers={"accept": "application/json"}, timeout=8)
        r.raise_for_status()
        jobs = []
        for h in r.json().get("hits", []):
            addr = h.get("workplace_address") or {}
            coords = addr.get("coordinates")
            if not coords or coords[0] is None:
                continue
            title = h.get("headline", "Job")
            jobs.append({
                "title_en": gloss(title), "title_sv": title,
                "employer": (h.get("employer") or {}).get("name", "Unknown employer"),
                "city": addr.get("municipality", ""),
                "sector": (h.get("occupation_group") or {}).get("label", ""),
                "lat": coords[1], "lon": coords[0],
                "desc_sv": ((h.get("description") or {}).get("text") or "")[:600],
                "desc_en": None, "url": h.get("webpage_url"), "live": True,
            })
        return jobs, "live"
    except Exception:
        q = query.lower()
        jobs = [
            {"title_en": te, "title_sv": ts, "employer": e, "city": c, "sector": s, "lat": la, "lon": lo,
             "desc_en": de, "desc_sv": ds, "url": None, "live": False}
            for te, ts, e, c, s, la, lo, de, ds in SAMPLE_JOBS
            if not q or q in f"{te} {ts} {e} {s}".lower()
        ]
        return jobs, "sample"


def job_title(j):
    return bi(j["title_en"], j["title_sv"])


def job_desc(j, limit=None):
    sv, en = j["desc_sv"], j["desc_en"]
    if j["live"] and LANG != "sv" and en is None:
        sv_cut = sv[:limit] if limit else sv
        en = translate(sv_cut) or (sv_cut + " (Swedish original)")
        return bib(en, sv_cut) if LANG == "both" else en
    if limit:
        sv, en = sv[:limit] + ("…" if len(sv) > limit else ""), (en or "")[:limit]
    return bib(en or sv, sv)


def job_link(j):
    if j.get("url"):
        return f"[{bi('Apply for this job', 'Ansök till jobbet')}]({j['url']})"
    return f"[{bi('Find similar jobs on Platsbanken', 'Hitta liknande jobb på Platsbanken')}]({PLATSBANKEN}{quote(j['title_sv'])})"


def job_card(j):
    with st.container(border=True):
        c1, c2 = st.columns([4, 1])
        c1.markdown(f"**{job_title(j)}**  \n{j['employer']}, {j['city']}")
        c2.write(f"~{j['minutes']} min")
        st.write(job_desc(j, limit=160))
        if j["sector"]:
            st.caption(j["sector"])
        st.markdown(job_link(j))


# ------------------------------------------------------------------ homes
def make_homes():
    return [dict(id=i, title_en=te, title_sv=ts, area=a, lat=la, lon=lo, rent=r, contract=c, size=s,
                 desc_en=de, desc_sv=ds)
            for i, (te, ts, a, la, lo, r, c, s, de, ds) in enumerate(HOMES)]


def jobs_near(home, jobs, max_minutes):
    out = []
    for j in jobs:
        m = estimate_commute(home["lat"], home["lon"], j["lat"], j["lon"])
        if m <= max_minutes:
            out.append({**j, "minutes": m})
    return sorted(out, key=lambda j: j["minutes"])


def homes_near(job, max_minutes, salary):
    out = []
    for h in make_homes():
        m = estimate_commute(job["lat"], job["lon"], h["lat"], h["lon"])
        if m <= max_minutes:
            out.append({**h, "minutes": m, "ratio": salary / h["rent"] if salary else 0})
    return sorted(out, key=lambda r: (r["ratio"] < 3, r["minutes"]))


def home_card(h, salary, show_minutes=True):
    with st.container(border=True):
        img, body = st.columns([1, 2])
        with img:
            show_photo(h["id"], h)
        with body:
            c1, c2 = st.columns([3, 1])
            c1.markdown(f"**{bi(h['title_en'], h['title_sv'])}** · {h['size']} m²")
            c2.markdown(f"**{h['rent']:,} kr**".replace(",", " "))
            bits = []
            if show_minutes and "minutes" in h:
                bits.append(bi(f"About {h['minutes']} min commute", f"Ca {h['minutes']} min pendling"))
            if salary:
                bits.append(bi(f"{round(h['rent'] / (salary * NET_FACTOR) * 100)}% of net pay",
                               f"{round(h['rent'] / (salary * NET_FACTOR) * 100)}% av nettolön"))
            if bits:
                st.write(" · ".join(bits))
            st.write(bib(h["desc_en"], h["desc_sv"]))
            if salary:
                st.write(affordability(salary, h["rent"]))
            en, sv, nen, nsv, sites = CONTRACT[h["contract"]]
            st.caption(f"{bi(en, sv)}: {bi(nen, nsv)}")
            links = " · ".join(f"[{n}]({u})" for n, u in sites)
            st.markdown(f"{bi('Search real listings', 'Sök riktiga annonser')}: {links}")


# ------------------------------------------------------------------ app
st.title("🏠 MoveMatch Stockholm")
st.caption("Pick a job. See the homes you can actually get near it.  ·  Välj ett jobb. Se vilka bostäder du kan få i närheten.")

with st.sidebar:
    st.header("Your search / Din sökning")
    LANG = {"English": "en", "English + Svenska": "both", "Svenska": "sv"}[
        st.radio("Language / Språk", ["English", "English + Svenska", "Svenska"], index=1)]
    query = st.text_input("Job search / Jobbsökning", placeholder="nurse, sjuksköterska, developer")
    salary = st.number_input("Monthly gross pay (kr) / Bruttolön per månad", min_value=0, value=35000, step=500)
    max_minutes = st.select_slider("Longest commute (min) / Längsta pendling", options=[30, 45, 60], value=45)

tab_home, tab_job, tab_list = st.tabs(["Find a home first / Hitta bostad först",
                                       "Find a job first / Hitta jobb först",
                                       "Arrival checklist / Checklista"])
jobs, source = load_jobs(query)
if source == "sample":
    st.info(bi("Showing sample jobs. The live JobTech feed was not reachable.",
               "Visar exempeljobb. Det gick inte att nå JobTech just nu."))
elif LANG != "sv":
    st.caption("Live job ads are in Swedish. English text is machine translated and may contain errors.")

with tab_home:
    st.subheader(bi("Browse homes, then see jobs nearby", "Bläddra bland bostäder och se jobb i närheten"))
    f1, f2, f3 = st.columns(3)
    pick_areas = f1.multiselect("Area / Område", sorted({h[2] for h in HOMES}), placeholder="All / Alla")
    pick_contracts = f2.multiselect("Contract / Kontrakt", list(CONTRACT), placeholder="All / Alla")
    max_rent = f3.slider("Max rent (kr) / Max hyra", 5000, 20000, 20000, step=500)

    homes = [h for h in make_homes()
             if (not pick_areas or h["area"] in pick_areas)
             and (not pick_contracts or h["contract"] in pick_contracts) and h["rent"] <= max_rent]
    homes.sort(key=lambda h: h["rent"])

    if not homes:
        st.warning(bi("No homes match these filters. Widen the area, type or rent.",
                      "Inga bostäder matchar. Utöka område, typ eller hyra."))
    else:
        st.map(pd.DataFrame(homes)[["lat", "lon"]])
        nearby_by_home = {h["id"]: jobs_near(h, jobs, max_minutes) for h in homes}
        if LANG != "sv":  # translate all shown snippets in parallel before drawing
            translate_many(j["desc_sv"][:160] for lst in nearby_by_home.values()
                           for j in lst[:8] if j["live"])
        for h in homes:
            nearby = nearby_by_home[h["id"]]
            home_card(h, salary, show_minutes=False)
            with st.expander(bi(f"{len(nearby)} jobs near {h['title_en']}",
                                f"{len(nearby)} jobb nära {h['title_sv']}")):
                if not nearby:
                    st.write(bi("No jobs within this commute. Allow a longer commute or clear the job search.",
                                "Inga jobb inom denna pendlingstid. Tillåt längre pendling eller rensa sökningen."))
                for j in nearby[:8]:
                    job_card(j)
                if len(nearby) > 8:
                    st.caption(bi(f"Showing the closest 8 of {len(nearby)} jobs.",
                                  f"Visar de 8 närmaste av {len(nearby)} jobb."))

with tab_job:
    st.subheader(bi("Pick a job, then see homes near it", "Välj ett jobb och se bostäder i närheten"))
    if not jobs:
        st.warning(bi("No jobs found. Try a broader search.", "Inga jobb hittades. Prova en bredare sökning."))
    else:
        labels = [f"{job_title(j)} - {j['employer']}, {j['city']}" for j in jobs]
        job = jobs[labels.index(st.selectbox("Choose a job / Välj jobb", labels))]
        with st.container(border=True):
            st.markdown(f"**{job_title(job)}** · {job['employer']}, {job['city']}")
            st.write(job_desc(job))
            st.markdown(job_link(job))
        rows = homes_near(job, max_minutes, salary)
        if not rows:
            st.warning(bi(f"No homes within {max_minutes} minutes. Allow a longer commute.",
                          f"Inga bostäder inom {max_minutes} minuter. Tillåt längre pendling."))
        else:
            left, right = st.columns([3, 2])
            with left:
                st.markdown(f"**{bi('Homes near ' + job['employer'], 'Bostäder nära ' + job['employer'])}**")
                for r in rows:
                    home_card(r, salary)
            with right:
                st.markdown(f"**{bi('Map', 'Karta')}**")
                pts = [{"lat": job["lat"], "lon": job["lon"], "color": "#b3243b"}] + [
                    {"lat": r["lat"], "lon": r["lon"], "color": "#2a6f97"} for r in rows]
                st.map(pd.DataFrame(pts), color="color")
                st.caption(bi("Red is the workplace, blue are homes.", "Rött är arbetsplatsen, blått är bostäder."))

st.caption(bi("Commute times are estimates from distance. Net pay assumes about 25% tax. "
              "Homes are sample listings until you connect a provider.",
              "Pendlingstider är uppskattningar från avstånd. Nettolön antar cirka 25% skatt. "
              "Bostäderna är exempelannonser tills du kopplar en datakälla."))

with tab_list:
    st.subheader(bi("Your move, in order", "Din flytt, i ordning"))
    for i, (wen, wsv, ten, tsv) in enumerate(CHECKLIST):
        st.checkbox(f"**{bi(wen, wsv)}**: {bi(ten, tsv)}", key=f"step{i}")
    st.caption(bi("Rules change. Confirm each step with Skatteverket and the Swedish Migration Agency.",
                  "Regler ändras. Kontrollera varje steg hos Skatteverket och Migrationsverket."))

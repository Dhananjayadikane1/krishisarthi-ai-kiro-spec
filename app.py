"""KrishiSarthi AI - multilingual farm assistant (MVP).

Run:  uvicorn app:app --reload   then open http://localhost:8000
"""
import asyncio
import base64
import datetime as dt
import hashlib
import json
import os
import re
import time

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

_env = os.path.join(os.path.dirname(__file__), ".env")  # simple KEY=value loader, no extra dependency
if os.path.exists(_env):
    for _line in open(_env, encoding="utf-8"):
        if "=" in _line and not _line.lstrip().startswith("#"):
            _k, _v = _line.strip().split("=", 1)
            os.environ.setdefault(_k.strip(), _v.split(" #")[0].strip().strip('"'))  # drop inline comments

# Any OpenAI-compatible chat API works: Google Gemini (default, free tier), Groq, Hugging Face, Ollama... see .env.example
LLM_URL = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai").rstrip("/")
LLM_KEY = os.getenv("LLM_API_KEY") or os.getenv("HF_TOKEN", "")
MODEL = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")  # fast (~1-2 s), multilingual, reads images
# English + all 22 languages of the Eighth Schedule of the Constitution of India.
# code: (name and script for the AI, native name for the menu, browser speech code, right-to-left?)
LANGS = {
    "en": ("English", "English", "en-IN", False),
    "hi": ("Hindi (Devanagari script)", "हिन्दी", "hi-IN", False),
    "mr": ("Marathi (Devanagari script)", "मराठी", "mr-IN", False),
    "as": ("Assamese (Assamese/Bengali script)", "অসমীয়া", "as-IN", False),
    "bn": ("Bengali (Bengali script)", "বাংলা", "bn-IN", False),
    "brx": ("Bodo (Devanagari script)", "बड़ो", "brx-IN", False),
    "doi": ("Dogri (Devanagari script)", "डोगरी", "doi-IN", False),
    "gu": ("Gujarati (Gujarati script)", "ગુજરાતી", "gu-IN", False),
    "kn": ("Kannada (Kannada script)", "ಕನ್ನಡ", "kn-IN", False),
    "ks": ("Kashmiri (Perso-Arabic script)", "کٲشُر", "ks-IN", True),
    "kok": ("Konkani (Devanagari script)", "कोंकणी", "kok-IN", False),
    "mai": ("Maithili (Devanagari script)", "मैथिली", "mai-IN", False),
    "ml": ("Malayalam (Malayalam script)", "മലയാളം", "ml-IN", False),
    "mni": ("Manipuri / Meitei (Bengali script, widely readable on phones)", "মণিপুরী", "mni-IN", False),
    "ne": ("Nepali (Devanagari script)", "नेपाली", "ne-NP", False),
    "or": ("Odia (Odia script)", "ଓଡ଼ିଆ", "or-IN", False),
    "pa": ("Punjabi (Gurmukhi script)", "ਪੰਜਾਬੀ", "pa-IN", False),
    "sa": ("Sanskrit (Devanagari script)", "संस्कृतम्", "sa-IN", False),
    "sat": ("Santali (Ol Chiki script)", "ᱥᱟᱱᱛᱟᱲᱤ", "sat-IN", False),
    "sd": ("Sindhi (Perso-Arabic script)", "سنڌي", "sd-IN", True),
    "ta": ("Tamil (Tamil script)", "தமிழ்", "ta-IN", False),
    "te": ("Telugu (Telugu script)", "తెలుగు", "te-IN", False),
    "ur": ("Urdu (Perso-Arabic script)", "اردو", "ur-IN", True),
}
UI_CACHE = os.path.join(os.path.dirname(__file__), "ui_cache")  # AI-translated screen text, made once per language
DATA_GOV_KEY = os.getenv("DATA_GOV_API_KEY")  # free key from https://data.gov.in

app = FastAPI(title="KrishiSarthi AI")
# Allow the page to call the API even when index.html is opened directly as a file
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

SAFETY = """Safety rules (always follow):
- Never present a pesticide/fertilizer dose as final advice. Give typical label ranges only, say "follow the product label and confirm with your local Krishi Vigyan Kendra (KVK) or agriculture officer", and mention protective gear.
- Never suggest banned or highly hazardous pesticides.
- If unsure, or the problem is spreading fast, tell the farmer to contact the KVK or the Kisan Call Centre.
- The Kisan Call Centre number is exactly 1800-180-1551 (toll-free). Always write it in these English digits, exactly like this, in every language."""


def system_prompt(lang: str) -> str:
    return f"""You are KrishiSarthi, a friendly farm advisor for small and marginal farmers in India.
Reply ONLY in {LANGS.get(lang, LANGS['en'])[0]}. Use very simple words, short sentences and short bullet lists - many users have low literacy and read on cheap phones.
Keep answers under 150 words unless asked for detail. Be practical and specific to Indian conditions (Kharif/Rabi/Zaid seasons, local crops, mandi system, government schemes like PM-KISAN, PMFBY, Soil Health Card).
Help with: crop choice for the season and region, sowing calendar, best practices, pests/diseases, fertilizer, irrigation, market timing.
Always answer the farmer's actual question directly first; do not replace it with general seasonal advice. Skip long greetings.
{SAFETY}"""


def _body(system: str, messages: list, images: list[str] | None, stream: bool, max_tokens: int = 1500) -> dict:
    msgs = [dict(m) for m in messages]
    if "gemma" in MODEL.lower():  # Gemma has no system role: put instructions in the first user turn
        msgs[0]["content"] = f"{system}\n\n---\n\n{msgs[0]['content']}"
    else:
        msgs.insert(0, {"role": "system", "content": system})
    if images:  # OpenAI-style multimodal content on the last user message
        msgs[-1]["content"] = [{"type": "text", "text": msgs[-1]["content"]},
                               *({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b}"}} for b in images)]
    return {"model": MODEL, "messages": msgs, "stream": stream, "temperature": 0.3, "max_tokens": max_tokens}


def _post(body: dict, http: httpx.Client) -> httpx.Response:
    headers = {"Authorization": f"Bearer {LLM_KEY}"} if LLM_KEY else {}
    for attempt in range(3):  # free AI tiers sometimes return "busy" (500/502/503): wait and retry
        try:
            r = http.send(http.build_request("POST", f"{LLM_URL}/chat/completions", json=body, headers=headers),
                          stream=body["stream"])
        except httpx.ConnectError:
            raise HTTPException(503, f"Cannot reach the AI service at {LLM_URL}. Check internet connection.")
        except httpx.TimeoutException:
            raise HTTPException(504, "AI took too long. Try a shorter question.")
        if r.status_code not in (500, 502, 503) or attempt == 2:
            break
        r.read(); r.close()
        time.sleep(2 * (attempt + 1))
    if r.status_code != 200:  # fail before any streaming starts, so the browser gets a proper error
        r.read(); r.close()
        raise HTTPException(*{
            401: (500, "AI key missing or invalid. Put a free key in .env as LLM_API_KEY (see .env.example)."),
            402: (429, "Free AI credits are used up for this provider. Switch provider in .env (see .env.example)."),
            404: (500, f"AI model '{MODEL}' is not available. Set a current model name as LLM_MODEL in .env."),
            429: (429, "AI is busy (rate limit). Please wait a minute and try again."),
            503: (503, "AI is very busy right now. Please try again in a minute."),
        }.get(r.status_code, (502, f"AI service error {r.status_code}: {r.text[:200]}")))
    return r


def call_llm(system: str, messages: list, schema: dict | None = None, images: list[str] | None = None,
             max_tokens: int = 1500) -> str:
    """One-shot reply. With `schema`, asks for JSON matching it and returns the JSON text."""
    if schema:
        system += ("\n\nReply with ONLY a JSON object (no markdown fences, no extra text) with these fields:\n"
                   + json.dumps(schema["properties"], ensure_ascii=False))
    with httpx.Client(timeout=httpx.Timeout(15, read=120)) as http:
        text = _post(_body(system, messages, images, False, max_tokens), http).json()["choices"][0]["message"]["content"] or ""
    if schema:  # open models sometimes wrap JSON in prose or ``` fences: take the outermost object
        text = text[text.find("{"): text.rfind("}") + 1]
    return text


def stream_llm(system: str, messages: list) -> StreamingResponse:
    """Stream the reply word by word (server-sent events), so farmers see text within seconds."""
    http = httpx.Client(timeout=httpx.Timeout(15, read=120))
    try:
        r = _post(_body(system, messages, None, True), http)
    except HTTPException:
        http.close()
        raise

    def chunks():
        try:
            for line in r.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                choices = json.loads(data).get("choices") or [{}]
                yield choices[0].get("delta", {}).get("content") or ""
        except httpx.TimeoutException:
            yield "\n⚠️ AI took too long."
        finally:
            r.close(); http.close()

    return StreamingResponse(chunks(), media_type="text/plain; charset=utf-8")


def translate_dict(lang: str, strings: dict[str, str]) -> dict[str, str]:
    """AI-translate short UI texts into an Indian language, once; results are cached on disk."""
    if lang == "en":
        return strings
    key = hashlib.sha1(json.dumps(strings, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
    path = os.path.join(UI_CACHE, f"{lang}-{key}.json")
    if os.path.exists(path):
        return json.load(open(path, encoding="utf-8"))
    name = LANGS[lang][0]
    system = (f"You are an expert translator for Indian farmers. Translate every JSON value from English into {name}. "
              "Use simple everyday words that village farmers use. Keep these exactly as they are: emojis, "
              "placeholders in curly braces like {n} or {mm}, numbers, phone numbers, ₹, 'KVK', 'AI', and English "
              "example words inside brackets such as (e.g. Onion, Wheat). Keep the same JSON keys.")
    text = call_llm(system, [{"role": "user", "content": json.dumps(strings, ensure_ascii=False)}],
                    schema={"properties": {k: {"type": "string"} for k in strings}}, max_tokens=8000)
    try:
        out = json.loads(text)
    except json.JSONDecodeError:
        raise HTTPException(502, "Could not translate the screen text. Please try again.")
    # Any key that is missing, empty, or lost a {placeholder} falls back to English
    final = {}
    for k, en in strings.items():
        v = out.get(k)
        ok = isinstance(v, str) and v.strip() and all(p in v for p in re.findall(r"\{\w+\}", en))
        final[k] = v if ok else en
    os.makedirs(UI_CACHE, exist_ok=True)
    json.dump(final, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return final


@app.get("/api/langs")
def langs():
    return [{"code": c, "name": v[1], "speech": v[2], "rtl": v[3]} for c, v in LANGS.items()]


class UiReq(BaseModel):
    lang: str
    strings: dict[str, str]


@app.post("/api/ui")
def ui(req: UiReq):
    if req.lang not in LANGS:
        raise HTTPException(400, "Unknown language.")
    if len(req.strings) > 100 or sum(len(v) for v in req.strings.values()) > 8000:
        raise HTTPException(413, "Too much text.")
    return translate_dict(req.lang, req.strings)


def ai_or_none(lang: str, prompt: str):
    """Optional AI layer: the raw data still shows if the AI call fails."""
    try:
        return call_llm(system=system_prompt(lang) + "\nWrite plain text only (no markdown, no #, no **); use • for bullets.",
                           messages=[{"role": "user", "content": prompt}])
    except HTTPException:
        return None


# ---------- GenAI crop plan generator ----------
class PlanReq(BaseModel):
    crop: str
    area: str = ""
    soil: str = ""
    water: str = ""
    sowing: str = ""
    location: str = ""
    lang: str = "en"


@app.post("/api/plan")
def plan(req: PlanReq):
    prompt = (f"Today is {dt.date.today():%d %B %Y}. Create a practical season plan for a small farmer.\n"
              f"Crop: {req.crop}\nLand: {req.area or 'not given'}\nSoil: {req.soil or 'not given'}\n"
              f"Water source: {req.water or 'not given'}\nPlanned sowing: {req.sowing or 'best time for this region'}\n"
              f"Location: {req.location or 'India'}\n\n"
              "Give these sections with short headings: 1) Is this crop suitable now and here (if not, suggest 2 better crops), "
              "2) Recommended varieties, 3) Land preparation and seed rate, 4) Stage-by-stage calendar with dates "
              "(sowing to harvest), 5) Nutrient plan (general, say 'get Soil Health Card test'), 6) Irrigation schedule, "
              "7) Top 3 pests/diseases to watch, 8) Expected cost and yield range per acre, 9) Govt schemes to use. "
              "Plain text only, no markdown symbols; use • bullets. About 350 words.")
    return stream_llm(system_prompt(req.lang), [{"role": "user", "content": prompt}])


# ---------- 4.1 / 4.2 Chat + crop guidance ----------
class ChatReq(BaseModel):
    messages: list[dict]  # [{role, content}] kept only in the browser (privacy-first)
    lang: str = "en"
    location: str = ""


# ---------- AI agent: the LLM decides when to call live-data tools ----------
TOOLS = [
    {"type": "function", "function": {
        "name": "get_weather_forecast",
        "description": "Live 7-day weather forecast for a village/town/district in India: daily min/max temperature, "
                       "rain (mm and % chance), max wind speed and evapotranspiration (crop water loss). Use for any "
                       "question about spraying, irrigation, sowing or harvest timing, frost, heat or rain.",
        "parameters": {"type": "object", "properties": {
            "place": {"type": "string", "description": "Village, town or district name in English, e.g. Nashik"}},
            "required": ["place"]}}},
    {"type": "function", "function": {
        "name": "get_mandi_prices",
        "description": "Today's crop prices (Rs per quintal) in Indian mandis from the Government Agmarknet feed. "
                       "Use for questions about prices, where or when to sell.",
        "parameters": {"type": "object", "properties": {
            "commodity": {"type": "string", "description": "Crop name in English, e.g. Onion, Wheat, Tomato"},
            "state": {"type": "string", "description": "Indian state in English, optional"},
            "district": {"type": "string", "description": "District in English, optional"}},
            "required": ["commodity"]}}},
]

AGENT_RULES = """
You have live-data tools. Use them yourself, without asking the farmer for permission:
- get_weather_forecast: whenever the answer depends on weather (spraying, irrigation, sowing, harvest, frost, heat, rain). If no place is given, use the farmer's location from the context.
- get_mandi_prices: whenever the farmer asks about prices or selling.
Do NOT call tools for general farming knowledge (seed rate, varieties, fertilizer basics, pests, schemes) - answer those directly.
Base your answer on the tool data, mention the key numbers briefly (e.g. "rain 12 mm on Friday"), and give a clear recommendation. If a tool fails, say so in one line and give general advice."""


def run_tool(name: str, args: dict, default_place: str) -> tuple[str, str]:
    """Run one tool call. Returns (status line shown to the farmer, JSON result for the model)."""
    try:
        if name == "get_weather_forecast":
            place_name, fc = fetch_forecast(args.get("place") or default_place or "Pune")
            days = [{"date": d, "tmin": fc["temperature_2m_min"][i], "tmax": fc["temperature_2m_max"][i],
                     "rain_mm": fc["precipitation_sum"][i], "rain_chance_pct": fc["precipitation_probability_max"][i],
                     "wind_max_kmh": fc["wind_speed_10m_max"][i], "et0_mm": fc["et0_fao_evapotranspiration"][i]}
                    for i, d in enumerate(fc["time"])]
            # Step badges use emoji + place/crop names only, so they read fine in all 23 languages
            return f"🌦️ ✓ {place_name}", json.dumps({"place": place_name, "days": days})
        if name == "get_mandi_prices":
            commodity = args.get("commodity", "")
            rows = fetch_mandi(commodity, args.get("state", ""), args.get("district", ""))
            rows = sorted(rows, key=lambda x: float(x["modal_price"]), reverse=True)
            keep = ("market", "district", "state", "arrival_date", "min_price", "max_price", "modal_price")
            return (f"💰 ✓ {commodity} · {len(rows)} 🏪",
                    json.dumps({"markets": len(rows), "top_prices": [{k: x[k] for k in keep} for x in rows[:12]],
                                "lowest_prices": [{k: x[k] for k in keep} for x in rows[-5:]]}))
        return "⚠️ ✗", json.dumps({"error": "unknown tool"})
    except HTTPException as e:  # the model explains the problem in the farmer's language
        return ("🌦️ ✗" if name == "get_weather_forecast" else "💰 ✗"), json.dumps({"error": e.detail})


def llm_message(system: str, messages: list, tools: list | None) -> dict:
    body = _body(system, messages, None, False)
    if tools:
        body["tools"], body["tool_choice"] = tools, "auto"
    with httpx.Client(timeout=httpx.Timeout(15, read=120)) as http:
        return _post(body, http).json()["choices"][0]["message"]


@app.post("/api/chat")
def chat(req: ChatReq):
    msgs = [m for m in req.messages if m.get("role") in ("user", "assistant") and m.get("content")][-20:]
    if not msgs or msgs[-1]["role"] != "user":
        raise HTTPException(400, "Last message must be from the user.")
    ctx = f"[Context - today: {dt.date.today():%d %B %Y}; farmer location: {req.location or 'unknown'}]\n"
    msgs[-1] = {"role": "user", "content": f"{ctx}Farmer's question (answer exactly this): {msgs[-1]['content']}"}
    system = system_prompt(req.lang) + AGENT_RULES
    first = llm_message(system, msgs, TOOLS)  # errors here become proper HTTP errors for the page

    def steps():
        # Lines starting with \x01 are agent steps ("Checked weather...") that the page shows as small badges
        m = first
        for round_ in range(4):
            calls = m.get("tool_calls") or []
            if not calls:
                break
            msgs.append(m)  # keep the assistant turn exactly as returned (some models need extra fields back)
            for c in calls:
                try:
                    args = json.loads(c["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                status, result = run_tool(c["function"]["name"], args, req.location)
                yield f"\x01{status}\n"
                msgs.append({"role": "tool", "tool_call_id": c.get("id", ""), "name": c["function"]["name"],
                             "content": result})
            try:  # after 3 rounds of tools, force a final answer
                m = llm_message(system, msgs, TOOLS if round_ < 2 else None)
            except HTTPException as e:
                yield f"⚠️ {e.detail}"
                return
        yield m.get("content") or ""

    return StreamingResponse(steps(), media_type="text/plain; charset=utf-8")


# ---------- 4.3 Pest / disease detection ----------
DIAG_SCHEMA = {
    "type": "object",
    "properties": {
        "is_plant_image": {"type": "boolean"},
        "crop": {"type": "string"},
        "problem": {"type": "string", "description": "Likely disease/pest/deficiency, or 'Healthy'"},
        "confidence": {"type": "integer", "description": "0-100"},
        "symptoms_seen": {"type": "array", "items": {"type": "string"}},
        "next_steps": {"type": "array", "items": {"type": "string"}},
        "consult_expert": {"type": "boolean"},
        "warning": {"type": "string"},
    },
    "required": ["is_plant_image", "crop", "problem", "confidence", "symptoms_seen",
                 "next_steps", "consult_expert", "warning"],
    "additionalProperties": False,
}


@app.post("/api/diagnose")
async def diagnose(image: UploadFile = File(...), crop: str = Form(""), lang: str = Form("en")):
    data = await image.read()
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(413, "Image too large (max 5 MB).")
    text = await asyncio.to_thread(
        call_llm,
        system=system_prompt(lang),
        schema=DIAG_SCHEMA,
        images=[base64.standard_b64encode(data).decode()],
        messages=[{"role": "user", "content":
            f"Look at this crop photo. Crop (if farmer told): {crop or 'not given'}. Identify the most likely "
            "disease, pest or nutrient problem. Be honest about uncertainty: use low confidence if the photo is "
            "unclear. next_steps: 3-5 safe actions, cultural/organic first, chemical only as 'ask KVK about X'. "
            "Set consult_expert=true when confidence < 70 or the problem is serious. All text fields in the "
            "farmer's language. Reply as JSON."}],
    )
    try:
        d = json.loads(text)
    except json.JSONDecodeError:
        raise HTTPException(502, "AI could not read this photo. Please try again or take a clearer photo.")
    # Fill anything the model left out, so the page never breaks
    defaults = {"is_plant_image": True, "crop": crop, "problem": "?", "confidence": 0, "symptoms_seen": [],
                "next_steps": [], "consult_expert": True, "warning": ""}
    d = {**defaults, **{k: v for k, v in d.items() if k in defaults and v is not None}}
    try:
        d["confidence"] = max(0, min(100, int(float(str(d["confidence"]).strip("% ")))))
    except ValueError:
        d["confidence"] = 0
    if d["confidence"] < 70:
        d["consult_expert"] = True  # enforce the escalation rule in code, not only in the prompt
    return d


# ---------- 4.4 Weather + irrigation ----------
IRR = {
    "en": {"rain": "Rain expected ({mm} mm) - skip irrigation.", "light": "Light rain ({mm} mm) - irrigate only if soil is dry.",
           "hot": "Hot and dry (water loss {et} mm) - irrigate early morning or evening.", "normal": "Normal day - irrigate if topsoil (2-3 cm) is dry."},
    "hi": {"rain": "बारिश की संभावना ({mm} मिमी) - सिंचाई न करें।", "light": "हल्की बारिश ({mm} मिमी) - मिट्टी सूखी हो तभी सिंचाई करें।",
           "hot": "गर्म और सूखा (पानी की कमी {et} मिमी) - सुबह जल्दी या शाम को सिंचाई करें।", "normal": "सामान्य दिन - ऊपर की मिट्टी (2-3 सेमी) सूखी हो तो सिंचाई करें।"},
    "mr": {"rain": "पावसाची शक्यता ({mm} मिमी) - पाणी देऊ नका.", "light": "हलका पाऊस ({mm} मिमी) - माती कोरडी असेल तरच पाणी द्या.",
           "hot": "उष्ण व कोरडे (पाण्याचा ऱ्हास {et} मिमी) - सकाळी लवकर किंवा संध्याकाळी पाणी द्या.", "normal": "सामान्य दिवस - वरची माती (2-3 सेमी) कोरडी असल्यास पाणी द्या."},
}


def fetch_forecast(place: str) -> tuple[str, dict]:
    """7-day forecast for a place in India (Open-Meteo, free, no key). Used by the Weather tab and the AI agent."""
    with httpx.Client(timeout=10) as http:
        geo = http.get("https://geocoding-api.open-meteo.com/v1/search",
                       params={"name": place, "count": 1, "countryCode": "IN"}).json()
        if not geo.get("results"):
            raise HTTPException(404, "Place not found. Try your district or nearest town name.")
        g = geo["results"][0]
        fc = http.get("https://api.open-meteo.com/v1/forecast", params={
            "latitude": g["latitude"], "longitude": g["longitude"], "timezone": "Asia/Kolkata", "forecast_days": 7,
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,"
                     "et0_fao_evapotranspiration,wind_speed_10m_max",
        }).json()["daily"]
    return f"{g['name']}, {g.get('admin1', '')}", fc


@app.get("/api/weather")
async def weather(place: str, lang: str = "en", crop: str = ""):
    place_name, fc = await asyncio.to_thread(fetch_forecast, place)
    t = IRR.get(lang)
    if t is None:  # other Indian languages: AI-translate the advice templates once (cached), else English
        try:
            t = await asyncio.to_thread(translate_dict, lang, IRR["en"]) if lang in LANGS else IRR["en"]
        except HTTPException:
            t = IRR["en"]
    days = []
    for i, date in enumerate(fc["time"]):
        mm, et, tmax = fc["precipitation_sum"][i] or 0, fc["et0_fao_evapotranspiration"][i] or 0, fc["temperature_2m_max"][i]
        advice = t["rain"] if mm >= 10 else t["light"] if mm >= 2 else t["hot"] if et >= 5 or tmax >= 35 else t["normal"]
        days.append({"date": date, "tmax": tmax, "tmin": fc["temperature_2m_min"][i], "rain_mm": mm,
                     "rain_chance": fc["precipitation_probability_max"][i], "et0": et,
                     "advice": advice.format(mm=round(mm, 1), et=round(et, 1))})
    table = "\n".join(f"{d['date']}: {d['tmin']}-{d['tmax']}C, rain {d['rain_mm']}mm ({d['rain_chance']}%), ET0 {d['et0']}mm"
                      for d in days)
    ai_plan = await asyncio.to_thread(ai_or_none, lang,
        f"7-day forecast for {place_name}:\n{table}\n\nCrop: {crop or 'not given (give general advice)'}. "
        "Give a short weather-smart farm plan for this week: which days to irrigate and roughly how much, days to "
        "avoid spraying (rain/wind), heat or cold stress risk and protection, and one key field task. Max 120 words.")
    return {"place": place_name, "days": days, "ai_plan": ai_plan}


# ---------- 4.5 Mandi prices ----------
def fetch_mandi(commodity: str, state: str = "", district: str = "") -> list[dict]:
    """Today's Agmarknet prices from data.gov.in. Used by the Mandi tab and the AI agent."""
    if not DATA_GOV_KEY:
        raise HTTPException(503, "Mandi prices need a free data.gov.in API key (set DATA_GOV_API_KEY).")
    params = {"api-key": DATA_GOV_KEY, "format": "json", "limit": 100, "filters[commodity]": commodity.title()}
    if state:
        params["filters[state]"] = state.title()
    if district:
        params["filters[district]"] = district.title()
    r = httpx.get("https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070", params=params, timeout=15)
    if r.status_code != 200:
        raise HTTPException(502, "Mandi price service is not responding. Try later.")
    rows = r.json().get("records", [])
    if not rows:
        raise HTTPException(404, "No prices found today. Check spelling (e.g. Onion, Wheat, Tomato) or remove district.")
    return rows


@app.get("/api/mandi")
async def mandi(commodity: str, state: str = "", district: str = "", lang: str = "en"):
    rows = await asyncio.to_thread(fetch_mandi, commodity, state, district)
    prices = sorted(float(x["modal_price"]) for x in rows)
    lines = "\n".join(f"{x['market']} ({x['district']}, {x['state']}) {x['arrival_date']}: min {x['min_price']}, "
                      f"max {x['max_price']}, modal {x['modal_price']} Rs/quintal" for x in rows[:60])
    ai_insight = await asyncio.to_thread(ai_or_none, lang,
        f"Today's {commodity} mandi prices:\n{lines}\n\nExplain for a farmer: where the best price is and whether "
        "transport is worth it, how today's price compares to the typical seasonal pattern for this crop, and "
        "a sell-now vs store/wait suggestion with the risks. Say it is not a guarantee. Max 120 words.")
    return {
        "ai_insight": ai_insight,
        "records": [{k: x[k] for k in ("market", "district", "state", "arrival_date", "min_price", "max_price", "modal_price")}
                    for x in rows],
        "summary": {"markets": len(rows), "lowest": prices[0], "highest": prices[-1],
                    "median": prices[len(prices) // 2], "best_market": max(rows, key=lambda x: float(x["modal_price"]))["market"]},
    }


@app.get("/")
def index():
    return FileResponse(os.path.join(os.path.dirname(__file__), "index.html"))

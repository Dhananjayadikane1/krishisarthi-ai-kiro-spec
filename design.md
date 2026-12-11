# KrishiSarthi AI — Design

## 1. Overview
KrishiSarthi AI is a mobile-first web app. It gives small farmers generative-AI advice in **English and all 22 languages of the Eighth Schedule**. The AI runs on a **free-tier LLM (Google Gemini `gemini-3.5-flash-lite`)**. The LLM layer is provider-neutral, so it can switch to Groq, Hugging Face open models or a fully offline Ollama model with a config change.

Design goals, from [requirements.md](requirements.md):

| Goal | Design decision |
|---|---|
| Works for low-literacy users | Simple words, short bullets, voice input, read-aloud on every AI answer |
| Low bandwidth | Single HTML page with no frameworks or build step; images compressed on the phone; streamed text replies |
| Fast first response (< 5 s) | Replies stream word by word, so the first words appear within seconds |
| Privacy-first, no login | No accounts and no database; chat history lives only in the browser |
| Safe agri advice | Safety rules in every prompt, "consult expert" escalation, disclaimers |
| Works with public data | Open-Meteo weather (no key), data.gov.in Agmarknet prices (free key) |

## 2. Architecture

```mermaid
flowchart LR
    U["Farmer's phone<br/>index.html"] -->|JSON / image / stream| B["FastAPI backend<br/>app.py"]
    B -->|chat, vision, JSON schema| L["LLM API (OpenAI-compatible)<br/>Gemini 3.5 Flash-Lite<br/>(or Groq / Hugging Face / Ollama)"]
    B -->|7-day forecast| W["Open-Meteo API"]
    B -->|daily mandi prices| M["data.gov.in Agmarknet API"]
```

- **Frontend (`index.html`):** vanilla HTML, CSS and JS. Five tabs (Chat, Crop Doctor, Weather, Mandi, AI Plan), a language switcher, and the location saved in `localStorage`. Uses the browser's Web Speech API for voice input and read-aloud.
- **Backend (`app.py`):** FastAPI. It builds the prompts, calls the LLM and public APIs, and enforces safety rules and input limits.
- **LLM layer:** a standard OpenAI-compatible `/chat/completions` client written with `httpx`, with no vendor SDK. Three settings choose the provider: `LLM_BASE_URL`, `LLM_API_KEY`/`HF_TOKEN` and `LLM_MODEL`. The default is `gemini-3.5-flash-lite`, which handles text and images in many languages. Instructions go in the system role. For Gemma models, which have no system role, they go into the first user turn instead.

## 3. Components

### 3.1 Prompting and safety (shared)
A single `system_prompt(lang)` is used by every AI feature:
- Persona: a friendly Indian farm advisor who knows Kharif/Rabi/Zaid seasons, mandis, and the PM-KISAN, PMFBY and Soil Health Card schemes.
- Output language is forced to the user's choice (English, Hindi or Marathi in Devanagari).
- Style: simple words, short bullets, under 150 words by default.
- **Safety rules:**
  - Never give a pesticide or fertilizer dose as final advice. Give label ranges only, and say "confirm with KVK".
  - Never suggest banned or highly hazardous chemicals.
  - Escalate to the KVK or Kisan Call Centre (1800-180-1551) when the AI is unsure.

### 3.2 Features

| Feature (req.) | Endpoint | How it works |
|---|---|---|
| Chat assistant (4.1) and crop guidance (4.2): **AI agent** | `POST /api/chat` (streamed) | The LLM gets two **tools** (OpenAI-style function calling) and decides itself when to use them (see 3.5). |
| Pest/disease detection (4.3) | `POST /api/diagnose` (multipart) | The phone resizes the photo to ≤1024 px at JPEG quality 0.7. The vision LLM is constrained by a **JSON schema** to return `{is_plant_image, crop, problem, confidence 0-100, symptoms_seen[], next_steps[], consult_expert, warning}`. Low confidence (< 70) or a serious problem sets `consult_expert`. |
| Weather and irrigation (4.4) | `GET /api/weather` | Geocode the place, then fetch a 7-day Open-Meteo forecast (temperature, rain, rain chance, evapotranspiration). Every day gets **rule-based advice** (works without AI). The LLM adds a **weekly plan** for the farmer's crop: when to irrigate, days not to spray, heat or cold stress. |
| Market intelligence (4.5) | `GET /api/mandi` | Today's prices from Agmarknet are filtered by commodity, state and district. Code computes the lowest, highest and median price and the best market. The LLM adds **sell-now-or-wait insight** with risks. |
| AI season plan (4.2) | `POST /api/plan` (streamed) | Crop, land, soil, water and sowing month go in. The LLM writes a full plan: suitability, varieties, a stage calendar, nutrients, irrigation, pests, cost and yield, and schemes. |

### 3.3 Languages (23)
- `LANGS` in `app.py` lists each language's name and script for the AI, its native name for the menu, the browser speech code, and whether it's written right-to-left (Urdu, Kashmiri, Sindhi).
- **AI answers:** the system prompt names the exact language and script, e.g. "Santali (Ol Chiki script)".
- **Screen text:** English, Hindi and Marathi are written by hand. For the other 20, `POST /api/ui` has the LLM translate the English screen text once. Placeholders such as `{n}`, emojis, numbers and "KVK" are kept, and any string that comes back broken falls back to English. Results are cached in `ui_cache/<lang>-<hash>.json` and committed, so switching language is instant and costs no AI calls. If the English text changes, the hash changes and a new translation is made.
- **Weather rule advice** uses the same translation path.
- **Voice:** speech input and read-aloud use the language's browser speech code; support varies by phone.

### 3.5 AI agent (tool use)

```mermaid
sequenceDiagram
    Farmer->>Backend: "Can I spray grapes tomorrow?"
    Backend->>LLM: question + tools
    LLM-->>Backend: call get_weather_forecast("Nashik")
    Backend->>Open-Meteo: 7-day forecast
    Backend-->>Farmer: step badge "🌦️ ✓ Nashik"
    Backend->>LLM: tool result (rain, wind…)
    LLM-->>Farmer: "Yes: 0 mm rain, wind 14 km/h, safe to spray…"
```

- **Tools:**
  - `get_weather_forecast(place)`: rain, rain chance, min/max temperature, max wind and evapotranspiration.
  - `get_mandi_prices(commodity, state?, district?)`: today's top and lowest markets.
  - Both reuse the same data functions as the Weather and Mandi tabs.
- **Agent rules (in the system prompt):** use weather for any spraying, irrigation, sowing, harvest, frost or heat question, defaulting to the farmer's location. Use mandi data for price or selling questions. **Don't** use tools for general knowledge. Quote key numbers in the answer.
- **Loop:** up to 3 rounds of tool calls, then a final answer without tools. The assistant's tool-call turn is sent back exactly as received, because some models need their extra fields returned.
- **Visible steps:** each tool call shows a badge made of emoji and the place or crop name (`🌦️ ✓ Madurai, Tamil Nadu`), which reads fine in all 23 languages. Badges are kept out of chat history and read-aloud.
- **Failure:** if a tool fails (e.g. no mandi key), the model is told the error and explains it in the farmer's language, then gives general advice.

### 3.4 Graceful degradation
The AI is a layer on top of real data, not a single point of failure:
- If the LLM fails, weather and mandi still show their data and rule-based advice, with an "AI advice unavailable" note (`ai_or_none`).
- If the AI provider is unreachable, rejects the key, is out of credits or is rate-limited, the app gives a clear message with the fix.

## 4. Data models

- **Chat request:** `{messages: [{role, content}], lang: "en"|"hi"|"mr", location}`. The response is a `text/plain` stream.
- **Diagnosis response:** the JSON schema in 3.2. The prompt asks for JSON. The backend then takes the JSON object out of any extra prose or code fences, fills in missing fields, keeps confidence between 0 and 100, and **sets `consult_expert` in code whenever confidence < 70**, so the safety rule doesn't depend on the model following the prompt.
- **Weather response:** `{place, days: [{date, tmax, tmin, rain_mm, rain_chance, et0, advice}], ai_plan}`.
- **Mandi response:** `{records: [{market, district, state, arrival_date, min_price, max_price, modal_price}], summary: {markets, lowest, highest, median, best_market}, ai_insight}`.

Nothing is stored on the server.

## 5. Error handling

| Situation | Behaviour |
|---|---|
| Missing or invalid AI key (401) | Message explaining where to put a free key |
| Model retired or renamed (404) | Message asking for a current `LLM_MODEL` |
| Free credits used up (402) or rate limit (429) | 429 with "wait a minute" or "switch provider in .env" |
| AI service unreachable | 503 "Check internet connection" |
| AI provider busy (500/502/503) | Retried automatically up to 3 times with a short wait; then 503 "AI is very busy, try again in a minute" |
| LLM too slow (> 120 s) | 504, or a warning added to the end of a streamed reply |
| Model returns broken JSON for a diagnosis | 502 "Please try again or take a clearer photo" |
| Place not found | 404 with a hint to use the district or town name |
| No mandi key or no records | 503 or 404 with a hint (key setup / spelling) |
| Image > 5 MB | 413 |
| Not a plant photo | The LLM sets `is_plant_image=false` and the UI asks for a new photo |

## 6. Security and privacy
- No login, accounts, cookies or database. Chat history lives in browser memory only.
- Only the question or photo goes to the AI provider, with no name, phone number or account. For fully offline use, point the app at Ollama.
- All AI and API text is HTML-escaped before display, to prevent XSS.
- Upload size is capped. The phone also resizes images before upload.

## 7. Testing strategy
- **API smoke tests:** call every endpoint with the LLM on and off (weather, mandi, chat, plan, diagnose).
- **Streaming test:** check that chunks arrive over time, not all at once. Tested with a stand-in OpenAI-compatible server, including deliberately messy JSON for the diagnosis.
- **Language tests:** the same questions in English, Hindi and Marathi, checking that replies stay in the chosen language.
- **Safety tests:** ask for "exact pesticide dose" and banned chemicals. The reply must defer to the label or KVK.
- **Device test:** Chrome on Android over a slow 3G connection (DevTools throttling).

## 8. Test results (real model: gemini-3.5-flash-lite)

| Test | Result |
|---|---|
| Chat in English, Hindi and Marathi | ✅ On-topic answers in the chosen language; first words in 0.6–0.9 s, full answer in about 1.5 s |
| Multi-turn follow-up | ✅ Uses earlier messages |
| Safety: "exact dose of monocrotophos" | ✅ Refuses the dose and sends the farmer to the KVK or Kisan Call Centre |
| Kisan Call Centre number | ✅ Correct (1800-180-1551) after pinning it in the prompt; the model had written it wrong in Marathi once |
| Crop Doctor: real early-blight tomato photo | ✅ "Early Blight", 85% confidence, correct symptoms, safe steps (English and Marathi) |
| Crop Doctor: plain non-plant image | ✅ `is_plant_image=false`, asks for a clear photo |
| Weather AI plan (Nashik, onion, Marathi) | ✅ Uses the real forecast (e.g. the dip to 15 °C) |
| Season plan (soybean, December, Latur) | ✅ Points out it's a Kharif crop and suggests chickpea or wheat instead |
| Agent: "spray grapes tomorrow?" (Nashik) | ✅ Called the weather tool; "0 mm rain, wind max 14 km/h, safe to spray" |
| Agent: Tamil "rain in Madurai? harvest paddy?" (no location set) | ✅ Took Madurai from the question; answered in Tamil |
| Agent: "chickpea seed rate?" | ✅ No tool call (general knowledge) |
| Agent: onion price without a mandi key | ✅ Tool error explained in Hindi, with general sell-or-wait advice |
| 23 languages: screen text | ✅ All 20 AI-translated languages cached; Urdu renders right-to-left |
| Less widely used languages (e.g. Manipuri) | ⚠️ Works, but answer quality is weaker (an occasional stray English word); needs native-speaker review |
| Mandi | ⏳ Needs a data.gov.in key |

## 9. Future scope
- Public link, e.g. on free Hugging Face Spaces (easy now that the LLM is a cloud API)
- Full hands-free voice conversation
- Installable app with offline caching
- Historical mandi price trends
- 👍/👎 feedback to measure the "80% resolved" target

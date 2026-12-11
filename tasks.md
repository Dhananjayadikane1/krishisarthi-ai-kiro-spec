# KrishiSarthi AI — Implementation Tasks

- [x] 1. Project setup
  - [x] 1.1 FastAPI backend (`app.py`) and single-page mobile frontend (`index.html`)
  - [x] 1.2 `.env` loader, `requirements.txt`, README with run steps
  - _Req: 5 (simple mobile UI)_

- [x] 2. LLM layer (any OpenAI-compatible provider; Google Gemini by default)
  - [x] 2.1 `call_llm`: chat, images and JSON-schema structured output
  - [x] 2.2 `stream_llm`: streamed replies for fast first words
  - [x] 2.3 Shared multilingual system prompt with safety rules
  - [x] 2.4 Clear errors for missing key, used-up credits, rate limits and outages
  - [x] 2.5 Safety net for diagnosis JSON; `consult_expert` enforced in code
  - _Req: 4.1, 5 (responsible AI), 7 (< 5 s first response)_

- [x] 3. Multilingual chat and crop guidance
  - [x] 3.1 Streamed chat with history kept in the browser only
  - [x] 3.2 English, Hindi and Marathi UI, plus quick-question chips
  - [x] 3.3 Voice input (Web Speech API) and read-aloud on AI answers
  - _Req: 4.1, 4.2, 5 (privacy)_

- [x] 4. Crop Doctor (pest and disease detection)
  - [x] 4.1 Image compression on the phone before upload (≤1024 px JPEG)
  - [x] 4.2 Vision LLM diagnosis with confidence, symptoms and safe next steps
  - [x] 4.3 "Consult KVK" escalation when confidence is low or the case is serious
  - _Req: 4.3, 5 (low bandwidth, responsible AI), 6 (no unsafe dosages)_

- [x] 5. Weather and irrigation
  - [x] 5.1 Open-Meteo geocoding and 7-day forecast
  - [x] 5.2 Rule-based daily irrigation advice, translated into all three languages
  - [x] 5.3 AI weekly plan for the farmer's crop, falling back to rules if the AI is off
  - _Req: 4.4_

- [x] 6. Mandi prices
  - [x] 6.1 data.gov.in Agmarknet lookup by commodity, state and district
  - [x] 6.2 Lowest, highest and median price and the best market
  - [x] 6.3 AI sell-now-or-wait insight
  - _Req: 4.5_

- [x] 10. All official Indian languages
  - [x] 10.1 English + 22 Eighth Schedule languages, with native names and scripts
  - [x] 10.2 AI-translated screen text, cached and committed (`ui_cache/`)
  - [x] 10.3 Right-to-left layout for Urdu, Kashmiri, Sindhi; speech codes per language
  - [x] 10.4 Automatic retry when the free AI tier is busy
  - _Req: 4.1 (extendable to other languages)_

- [x] 11. AI agent with tools
  - [x] 11.1 Tools: `get_weather_forecast`, `get_mandi_prices` (OpenAI-style function calling)
  - [x] 11.2 Agent loop (max 3 tool rounds) with visible, language-neutral step badges
  - [x] 11.3 Rules: tools only when live data is needed; no tools for general knowledge
  - [x] 11.4 Tested: spray timing, irrigation, other-district weather, price without key, no-tool question
  - _Req: 4.1, 4.4, 4.5_

- [x] 7. AI season plan generator
  - [x] 7.1 Streamed plan from crop, land, soil, water and sowing month
  - _Req: 4.2_

- [ ] 8. Testing and demo
  - [x] 8.1 Endpoint smoke tests, including errors with the LLM off and streaming via a stand-in OpenAI-compatible server
  - [x] 8.2 End-to-end test with real Gemini in all three languages (chat, Crop Doctor, weather, plan)
  - [x] 8.3 Safety prompt tests (banned-chemical dose refused; helpline number pinned)
  - [ ] 8.5 Mandi test with a data.gov.in key
  - [ ] 8.4 Mobile test on Android Chrome over throttled 3G

- [ ] 9. Future scope
  - [ ] 9.1 Public deployment (e.g. free Hugging Face Spaces, now possible with the cloud LLM)
  - [ ] 9.2 Hands-free voice conversation mode
  - [ ] 9.3 👍/👎 feedback to track the "80% resolved" metric
  - [ ] 9.4 Installable app with offline caching
  - [ ] 9.5 Historical mandi trends
  - [ ] 9.6 Native-speaker review of the less widely used languages (Bodo, Santali, Manipuri, Dogri, Kashmiri…)

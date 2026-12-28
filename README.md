# ✈️ AeroAssist AI

**An airline assistant that shows its sources, and says so when it doesn't know.**

Ask about baggage, refunds or pets, compare live flight prices, or upload a ticket and ask about it. Policy answers come from a curated library and link to the airline's official page. If the library has no answer, the app says so instead of guessing.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![Qdrant](https://img.shields.io/badge/Vector_search-Qdrant-DC244C)
![Groq](https://img.shields.io/badge/LLM-Groq-F55036)

![Live flight results beside a chat answer about IndiGo cabin baggage, with a link to its source](docs/images/aeroassist.png)

[How it works](#how-it-works) · [Engineering decisions](#engineering-decisions) · [Run it yourself](#run-it-yourself) · [Product requirements](PRD.md)

## The problem

Airline rules are spread across long web pages and differ by airline. General chatbots can answer confidently and still be wrong, and a wrong answer about a refund or bag limit costs a passenger money.

AeroAssist AI is built around one rule: **no source, no answer.**

## What it does

- **Answers policy questions** for Air India, IndiGo and Akasa Air, with a source link and the date it was last checked
- **Compares airlines** side by side, keeping each airline's rules separate
- **Shows live flights and prices** that can be sorted and filtered, with no booking
- **Reads PDF tickets**, lets the user correct the details, then answers questions such as "What is my seat?"
- **Protects personal data** by hiding emails, phone numbers and card numbers before a question reaches the language model

### Try asking

| Question | What happens |
|---|---|
| "How much cabin baggage does IndiGo allow?" | Answers from IndiGo's policy, with its source |
| "Compare pet rules on Air India and IndiGo" | Gives one entry per airline |
| "Which is cheapest?" | Answers from the latest flight search |
| "What is Emirates' baggage limit?" | Refuses, because Emirates isn't in the library |

## How it works

```mermaid
flowchart LR
    Q[Question] --> R{Router}
    R -->|Flights| F[Latest SerpApi results]
    R -->|Ticket| T[Confirmed ticket details]
    R -->|Policy| S[Search by meaning and keyword]
    S --> G1{Relevant enough?}
    G1 -->|Yes| K[Rerank passages]
    K --> L[Groq writes an answer]
    L --> G2{Valid citations?}
    G2 -->|Yes| A[Answer with sources]
    G1 -->|No| N[No information]
    G2 -->|No| N
```

## Engineering decisions

| Challenge | Solution |
|---|---|
| **Language models invent facts** | An answer must pass a relevance check, the model's own "can I answer this?" check, and a citation check in code |
| **Similar rules get mixed up** | Each airline is searched separately, and an answer can't cite another airline's documents |
| **Prices must be exact** | Python writes flight answers directly from the API results. The language model never sees a price |
| **Keyword or meaning search alone can miss answers** | Results from BM25 and vector search are combined, then reordered by a cross-encoder |
| **Free APIs have tight limits** | Shared caching, usage limits and a backup model keep the running cost close to zero |

## Tech stack

| Area | Tools |
|---|---|
| Website and API | Streamlit, FastAPI, Pydantic |
| Search | Qdrant, BM25, `bge-small-en-v1.5` embeddings, `ms-marco-MiniLM-L-6-v2` reranker |
| Language model | Groq: `gpt-oss-120b`, with `gpt-oss-20b` as backup |
| Flights | SerpApi Google Flights |
| Tickets and storage | pdfplumber, Tesseract, SQLite |
| Quality | pytest, Ruff, GitHub Actions |

## Run it yourself

You need Windows, Python 3.12, and a free [Groq API key](https://console.groq.com/keys).

**1. Install**

```powershell
git clone https://github.com/aka2208mis/Aero-Assist-AI.git
cd Aero-Assist-AI
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

**2. Add your key**

Open `.env` and fill in `GROQ_API_KEY`. The app shows sample flights by default. For live flights, also add a [SerpApi key](https://serpapi.com/manage-api-key) and set `SAMPLE_DATA_MODE=false`.

**3. Build the policy library**

```powershell
.\.venv\Scripts\python.exe -m ingest.build_library
```

The first run downloads the search model.

**4. Start the API**

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000
```

**5. Start the website in a second terminal**

```powershell
.\.venv\Scripts\python.exe -m streamlit run ui/app.py
```

Open <http://localhost:8501>. To try the ticket reader, upload the [sample ticket](data/samples/indigo_sample_ticket.pdf). Reading photos also needs [Tesseract](https://github.com/tesseract-ocr/tesseract).

<details>
<summary><b>Add or update airline policies</b></summary>

1. Add a Markdown, HTML or PDF file to `data/documents/airlines/`.
2. List it in `ingest/sources.csv` with its official link and the date you checked it.
3. For a new airline, make sure its name is in `src/rag/airlines.py`.
4. Stop the API, because only one program can open the local Qdrant folder.
5. Run the library command from step 3 again, then restart the API.

To list sources that haven't been checked for 90 days, stop the API and run:

```powershell
.\.venv\Scripts\python.exe -m ingest.report_stale
```

</details>

## Tests

50 automated tests cover areas such as refusals, airline selection, flight replies, ticket reading and personal data masking.

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest -q
```

## Project structure

```text
src/       API, question routing, search, flights and ticket reading
ui/        Streamlit website
ingest/    Policy library builder
data/      Policy notes and a sample ticket
prompts/   Language model prompt
tests/     Automated tests
```

## Current limits and next steps

- **Accuracy:** not measured yet. Next is a set of about 100 test questions covering answers, refusals and airline mix-ups.
- **Coverage:** three airlines and 10 airports so far.
- **Hosting:** runs locally. Next is a public demo.

The [product requirements document](PRD.md) has the full design, known limits and roadmap.

## Privacy

The app doesn't save uploaded ticket files. Confirmed ticket details and chats expire after 24 hours, or can be deleted at any time with **Delete my data**.

---

Built by [@aka2208mis](https://github.com/aka2208mis). This is a portfolio project and is not affiliated with any airline. Always confirm important details and prices with your airline.

# AeroAssist AI: Product Requirements Document

| | |
|---|---|
| **Version** | 2.0 (rewritten to match the working app) |
| **Date** | 28 December 2026 |
| **Product type** | Portfolio project: an airline support chatbot with view-only flight search |
| **Language** | Python 3.12, including the web interface |
| **Answer model** | Groq (free plan) |
| **Flight data** | SerpApi Google Flights API (free plan) |
| **Status** | Runs on a local computer. The code is on [GitHub](https://github.com/aka2208mis/Aero-Assist-AI). Not deployed |

**Status words used in this document**

| Word | Meaning |
|---|---|
| **Done** | In the code and working |
| **Partly** | Works, with the gap stated |
| **Planned** | Not built yet |

## 1. Summary

AeroAssist AI does three jobs:

1. **Answers airline policy questions.** It finds the relevant text in a small library of airline policies, writes an answer from that text only, and shows the source. This method is called retrieval-augmented generation (RAG).
2. **Shows live flights and prices.** The user picks a route and date and sees flights. **Nothing can be booked.**
3. **Reads the user's ticket.** The user uploads a ticket, checks the details, and can then ask about it.

The library covers **Air India, IndiGo and Akasa Air**.

When the app has no information, it does not guess. It replies with this exact message:

> Sorry, we do not have information regarding this concern.

This is the most important behaviour in the product. A wrong answer about a refund, bag limit or fare can cost a passenger money.

## 2. Problem and goals

Airline rules are spread over long web pages, differ by airline, and are hard to search in a hurry. General chatbots may invent rules, and they do not know the passenger's ticket or today's prices.

| ID | Goal | How it is measured | Result so far |
|---|---|---|---|
| G1 | Answers come from real policy text | At least 95% of answers fully supported by their sources | Not measured yet |
| G2 | Refuse when information is missing | At least 95% of unanswerable questions get the fixed message | Not measured yet |
| G3 | Use the ticket so the user does not retype details | At least 90% of ticket fields read correctly | Not measured; one sample PDF works |
| G4 | Run at almost no cost | Free plans only | Met on a local computer |
| G5 | Never invent a price | Every price comes from the flight API | Met by design: the language model never receives flight data |
| G6 | Never mix up airlines | No rule from one airline shown as another's | Enforced in code; not measured on a test set |

### Out of scope

- Booking, changing, holding or cancelling flights, and any payment
- Live flight status and gate numbers
- Round trips, price alerts and price predictions
- User accounts and long-term chat history
- Languages other than English, voice input and mobile apps
- Legal advice about compensation

A request to book gets: "I can show flights and prices, but booking is not available here."

## 3. Users

| User | Needs |
|---|---|
| Traveller with a ticket | Answers that already use their airline, seat and baggage allowance |
| Traveller without a ticket | Answers to a typed question, with or without an airline name |
| Traveller comparing flights | Times, stops and prices in one list |
| Traveller choosing an airline | Each airline's rule set out separately |
| Project owner | Simple library updates and a stable demo |

## 4. How the user moves through the app

The app is one page. No step is compulsory, so the user can go straight to the chat.

```mermaid
flowchart TD
    A[Open the website] --> B[Search flights]
    A --> C[Upload a ticket]
    A --> D[Ask a question]
    B --> E[Flight list, view only]
    C --> F[Check and confirm the details]
    E --> D
    F --> D
    D --> G{Is the information available?}
    G -->|Yes| H[Answer with its source]
    G -->|No| I[Fixed message]
    H --> D
    I --> D
```

| Section | What the user sees |
|---|---|
| **Search** | From, To, travel date (7 days ahead by default), cabin and a "Search flights" button |
| **Available flights** | Flights with sort, stops and airline filters, the time prices were checked, and "Refresh prices" |
| **Ask AeroAssist** | The chat, suggested questions, sources, Helpful / Not helpful buttons, and an optional airline picker |
| **Your ticket** | Upload, consent box, editable details, and "Ticket saved. You can now ask about it in the chat." |
| **Delete my data** | Removes the session at once |

## 5. Functional requirements

**Priority:** P0 = required, P1 = should have, P2 = later.

### 5.1 Session

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-1 | Start a session automatically, protected by a secret token | P0 | Done |
| FR-2 | Ask for the user's name | P2 | Planned. The API accepts a name, but the website always uses "Traveller" |
| FR-3 | Delete ticket details and messages in one click | P0 | Done |

### 5.2 Flight search

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-4 | Search one-way flights for 1 adult by route, date and cabin | P0 | Done |
| FR-5 | Offer a list of airports | P0 | Partly. Only 10 airports: DEL, BOM, BLR, MAA, HYD, CCU, DXB, LHR, SIN and JFK; the "From" and "To" lists show the first 8, so SIN and JFK can be missing |
| FR-6 | Show airline, flight number, times, duration, stops and price | P0 | Done |
| FR-7 | Show when prices were checked, and "Prices may change. View only, no booking." | P0 | Done |
| FR-8 | Sort and filter without a new search | P1 | Done |
| FR-9 | Reuse a result for the same route, date and cabin for 6 hours | P0 | Done |
| FR-10 | Refresh prices on request | P1 | Partly. Skips the app's own 6-hour copy but does not ask SerpApi to skip its copy |
| FR-11 | Keep the chat and ticket upload usable when flight search fails | P0 | Done |
| FR-12 | Offer sample flights for demos, clearly labelled as sample data | P1 | Done, with `SAMPLE_DATA_MODE=true` |
| FR-13 | Never show a booking button, link or token | P0 | Done |

### 5.3 Ticket

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-14 | Accept PDF, PNG and JPEG up to 5 MB, and PDFs up to 5 pages | P0 | Done. The type is checked from the file content |
| FR-15 | Read text PDFs on the server | P0 | Done |
| FR-16 | Read photos and scanned PDFs | P1 | Partly. Needs the Tesseract program, which is not installed on the current computer |
| FR-17 | Ask for consent and explain how data is used before upload | P0 | Done |
| FR-18 | Leave unknown fields empty instead of guessing | P0 | Partly. Fields are found by text patterns, which can pick the wrong text on unusual layouts, so the user must check them |
| FR-19 | Let the user correct and confirm the details | P0 | Done. The chat uses only confirmed details |
| FR-20 | Ask which route is right if the ticket and search differ | P0 | Done |
| FR-21 | Allow typing the details if reading fails | P0 | Done |
| FR-22 | Support tickets with several flights | P2 | Planned. Only one flight is read |

### 5.4 Chat

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-23 | Accept questions of up to 500 characters | P0 | Done |
| FR-24 | Answer policy questions with a source title, link and last-checked date | P0 | Done |
| FR-25 | Send the exact fixed message when information is missing | P0 | Done |
| FR-26 | Answer from the ticket: flight number, seat, cabin, baggage, departure and arrival | P0 | Done |
| FR-27 | Answer from the latest flight search: cheapest, fastest, earliest, non-stop, or one airline | P0 | Done |
| FR-28 | Answer a question that needs both flights and policy | P1 | Done |
| FR-29 | Compare up to 4 airlines, one labelled entry each | P0 | Done |
| FR-30 | Refuse airlines that are not in the library | P0 | Done |
| FR-31 | Understand follow-ups | P1 | Partly. Works when the message starts with "what about", "how about", "and", "also" or "does that" |
| FR-32 | List the airlines covered | P0 | Done |
| FR-33 | Reply to greetings and thanks without using the language model | P1 | Done |
| FR-34 | Collect ratings | P1 | Done |
| FR-35 | Start a new flight search from the chat | P2 | Planned. The chat only uses flights the user has already searched for |

### 5.5 Policy library

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-36 | Rebuild the library with one command | P0 | Done |
| FR-37 | Accept Markdown, HTML and PDF sources | P0 | Done |
| FR-38 | Avoid duplicates and remove text from deleted sources | P0 | Done |
| FR-39 | Report sources not checked for 90 days | P1 | Done |

## 6. System design

### 6.1 Architecture

```mermaid
flowchart LR
    U[Browser] --> UI[Streamlit website, port 8501]
    UI --> API[FastAPI service, port 8000]
    API --> DB[(SQLite file)]
    API --> Q[(Qdrant, local folder)]
    API --> M[Local models: embeddings and reranker]
    API --> G[Groq]
    API --> S[SerpApi]
```

### 6.2 Technology

| Part | Choice | Why |
|---|---|---|
| Website | Streamlit | Keeps the project in Python |
| API | FastAPI and Pydantic | Checks every request and creates API documentation |
| Answer model | `openai/gpt-oss-120b` on Groq | Writes the answer from the supplied text |
| Backup model | `openai/gpt-oss-20b` on Groq | Used if the main model fails or is busy |
| Embeddings | `BAAI/bge-small-en-v1.5` | Turns text into numbers for searching by meaning; runs locally for free |
| Reranker | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Puts the best passages first; runs locally for free |
| Library search | Qdrant in a local folder | No account needed |
| Storage | SQLite | Enough for one server |
| Ticket reading | pdfplumber, and Tesseract for images | Keeps the ticket file on the server |

**Decision: Qdrant stays local.** A cloud account is not needed for a library this size. The code also has server and cloud modes. Moving to the cloud would first need search indexes on `airline_code` and `region`, and a library rebuild.

### 6.3 How a question is routed

Fixed word rules choose the route. No language model is used for this.

| Route | Example | Answered from |
|---|---|---|
| Template | "Hello", "Book this flight", "Which airlines do you cover?" | Fixed text |
| Flight | "Which is cheapest?" | The latest flight search |
| Policy or ticket | "What is my seat?", "Can I bring my dog?" | The ticket first, then the policy library |
| Both | "Cheapest flight and its baggage limit?" | Flight search, then the policy library |

Live status and price prediction questions get the fixed message.

### 6.4 Which airlines are searched

If the user has chosen airlines in the picker, those are used. Otherwise the first match wins:

| Order | Situation | Airlines searched |
|---|---|---|
| 1 | The question names airlines | Those airlines, up to 4 |
| 2 | It is a follow-up | The airlines in the previous answer |
| 3 | It says "compare", "which airline", "all airlines" or "every airline" | All airlines in the library |
| 4 | There is a confirmed ticket | The ticket's airline |
| 5 | None of these | All airlines in the library |

If more than 4 airlines would be searched, the app asks the user to choose up to 4.

### 6.5 How a policy answer is made

1. **Hide personal data** in the question.
2. **Search each airline separately,** by meaning and by keyword. Regulator rules are added only when the route touches their region.
3. **Relevance check.** If the best match for an airline scores below 0.35, that airline has no information.
4. **Rerank.** Keep the best 4 passages for one airline, or 2 for each of several.
5. **Write.** Make one Groq request with those passages.
6. **Answer check.** The model must say whether the passages answer the question.
7. **Citation check.** The answer must cite passages that were supplied for that airline.
8. **Reply** with the sources. An airline that fails any check gets the fixed message.

If no passage passes step 3, Groq is not called. If Groq fails, the app says the service is busy and does **not** use the "no information" message.

Answers that use no ticket and no chat history are reused for 24 hours. Rebuilding the library with changed content stops old answers from being reused.

The prompt is in `prompts/policy_answer_v2.txt`.

### 6.6 How flight answers are made

Python sorts and filters the saved flight results and fills in a sentence. The language model never sees or writes a price.

### 6.7 Limits

| Limit | Value |
|---|---|
| Chat questions | 15 an hour per session |
| New flight searches | 3 a day per session, including refreshes |
| Flight searches, all users | 50 an hour and 240 a month |

SerpApi's free plan allowed 250 searches a month when checked on 27 December 2026. Stopping at 240 leaves 10 for a planned demo. Groq's free plan also has limits per minute and per day; check the Limits page in the Groq account.

## 7. Data

### 7.1 Policy library

The library holds 16 documents, last checked on 27 and 28 December 2026. The airline documents are short notes written from the airlines' official pages. Each one links to its page.

| Source | Code | Documents | Topics |
|---|---|---|---|
| Air India | `AI` | 6 | Cabin, checked and excess baggage; changes and refunds; web check-in; pets |
| IndiGo | `6E` | 6 | Baggage; fees; conditions of carriage; cancellations; unaccompanied minors; pets and guide dogs |
| Akasa Air | `QP` | 3 | Baggage; changes and cancellations; conditions of carriage |
| US Department of Transportation | `ALL` | 1 | Refunds. Used only when the route touches the United States |

**Known gaps:** there are no rules from DGCA, the Indian regulator, and no notes for other airlines. Because the notes are short, some questions about covered airlines also get the fixed message.

**To add or update a policy:**

1. Add or edit a file in `data/documents/airlines/`.
2. List it in `ingest/sources.csv` with its official link and the date checked.
3. For a new airline, check that its name is in `src/rag/airlines.py`.
4. Stop the API, because only one program can open the local Qdrant folder.
5. Run `python -m ingest.build_library`, then start the API again.

Use only official pages, and follow each site's terms.

### 7.2 Ticket fields

Airline name and code, flight number, origin, destination, departure, arrival, cabin, fare type, baggage allowance, seat and booking reference. The user types the fare type and booking reference, because they are not read from the file.

### 7.3 How long data is kept

| Data | Kept for |
|---|---|
| Uploaded ticket file | Not saved by the app; read in memory only |
| Ticket details and chat messages | 24 hours, or until the user selects "Delete my data" |
| Flight results | Reused for 6 hours |
| Saved policy answers | Reused for 24 hours; no ticket details |
| Ratings | Up to 30 days; removed earlier with their session |

Expired sessions are removed when the API starts or handles its next session request. Old flight results, saved answers and ratings are cleared when the API starts, so they can stay in the file longer if it is not restarted.

## 8. API

| Method and path | Purpose |
|---|---|
| `POST /v1/sessions` | Start a session |
| `DELETE /v1/sessions/{id}` | Delete a session and its data |
| `POST /v1/sessions/{id}/ticket` | Read a ticket file |
| `PUT /v1/sessions/{id}/ticket` | Save confirmed ticket details |
| `POST /v1/sessions/{id}/flight-searches` | Search flights |
| `GET /v1/sessions/{id}/flight-searches/latest` | Read the latest results, with sorting and filters |
| `POST /v1/sessions/{id}/messages` | Ask a question |
| `GET /v1/sessions/{id}/messages` | Read the chat history |
| `POST /v1/messages/{id}/feedback` | Rate an answer |
| `GET /v1/airports?q=` | Search airports |
| `GET /v1/airlines` | List library airlines, topics and sources |
| `GET /health` and `GET /ready` | Check the API; `/ready` also checks the database and Qdrant |

Session, ticket, flight, message and rating requests need the session token, except starting a session.

| Error | When |
|---|---|
| 401 | The session token is wrong, or the session has expired |
| 404 | The message being rated was not found |
| 413 | The ticket is over 5 MB |
| 422 | The input is invalid or missing, or the ticket cannot be read |
| 429 | The session has used its questions or flight searches |
| 503 | A shared flight search limit is reached, or a needed service is not ready |

If Groq is unavailable, the chat returns 200 with the status `service_busy`. If SerpApi fails, the search returns 200 with the status `search_unavailable`.

## 9. Privacy and security

- API keys are kept only in `.env`, which `.gitignore` excludes from Git.
- Emails, phone numbers, passport numbers, card numbers and e-ticket numbers are hidden by text patterns before a question is saved or sent to Groq. Patterns can miss unusual formats.
- The booking reference and the ticket file are never sent to Groq. Other confirmed ticket details can be.
- SerpApi receives only the route, date, cabin, currency and passenger count.
- Text from users, tickets and policies is marked as data in the prompt, so instructions hidden inside it should be ignored.
- Only sample tickets may be stored in the project. Never add a real one.

**Needed before going online:** HTTPS, a check of Groq's data settings, and tests that try to trick the chatbot.

## 10. Quality

### 10.1 Automated checks

| Check | Result on 28 December 2026 |
|---|---|
| Tests (`pytest`) | 50 passed |
| Code style (`ruff` on `src`, `ui`, `ingest`, `tests`) | Passed |

`.github/workflows/ci.yml` runs both on GitHub for each pull request and each push to `main`. The first run passed on 28 December 2026.

### 10.2 Targets before a public launch

These need a test set of about 100 questions, which has not been written.

| Measure | Target |
|---|---|
| Answers fully supported by their sources | At least 95% |
| Unanswerable questions refused | At least 95% |
| Answerable questions wrongly refused | At most 10% |
| Questions sent to the right route | At least 95% |
| One airline's rule given as another's | 0 |
| Ticket fields read correctly | At least 90% |
| Policy answer time | 95% within 6 seconds, not counting Groq waits |

## 11. Running the app

The app runs in a Python virtual environment, in two terminals. The commands are in `README.md`.

| Setting in `.env` | Purpose |
|---|---|
| `GROQ_API_KEY` | Needed for policy answers |
| `SERPAPI_API_KEY` | Needed for live flights |
| `SAMPLE_DATA_MODE` | `false` for live flights, `true` for sample flights |
| `QDRANT_MODE` | `local` |

`QDRANT_URL` and `QDRANT_API_KEY` stay empty in local mode.

### Online deployment (planned)

The app has not been deployed, and no hosting service has been chosen. Going online will need:

- A server with enough memory for the search models
- The policy library built on that server
- HTTPS, and API keys stored outside the code

## 12. Project structure

```text
Aero Assist AI/
├── src/
│   ├── api/          # API routes and request formats
│   ├── chat/         # question router and fixed replies
│   ├── core/         # settings, database, limits, security, logs
│   ├── flights/      # SerpApi search, airports, flight replies
│   ├── llm/          # Groq client
│   ├── nlp/          # route rules, hiding personal data, follow-ups
│   ├── rag/          # airline selection, search, checks, answers
│   └── ticket/       # ticket reading
├── ui/               # website: app.py and styles.css
├── ingest/           # library builder and source lists
├── data/
│   ├── documents/    # policy notes
│   ├── policies/     # optional policy PDFs, not in Git
│   └── samples/      # sample IndiGo ticket
├── docs/             # README screenshot
├── prompts/          # answer prompt
├── tests/            # automated tests
├── .github/workflows/  # checks that run on GitHub
└── README.md
```

## 13. Known limits

| Limit | Effect |
|---|---|
| Akasa Air's pages give different cancellation deadlines | An answer can leave out the 4-hour rule. Confirm with the airline |
| Groq's free plan can make the app wait | Answers sometimes took 15 to 57 seconds in testing. The website stops waiting after 30 seconds and shows an error |
| Route rules depend on known words | Unusual wording can go to the wrong place |
| Short codes count as airline names | The word "AI" is read as Air India |
| "To Mumbai" in a chat question is ignored | Flight answers always use the last search |

## 14. Next steps

| Order | Step | Finished when |
|---|---|---|
| 1 | Put the project on GitHub | Done on 28 December 2026 |
| 2 | Write the test questions | The targets in section 10.2 are measured |
| 3 | Improve the library | DGCA rules and more topics are added |
| 4 | Fix the main limits | Long Groq waits no longer show an error, and more airports are listed |
| 5 | Deploy | The section 11 needs are met and the site works over HTTPS |

### Later ideas

Round trips, tickets with several flights, more airlines, Hindi, and live flight status.

## 15. Risks

| Risk | Impact | Response |
|---|---|---|
| The model invents a rule | High | Relevance, answer and citation checks; sources shown to the user |
| A policy changes | High | Last-checked dates and the 90-day report |
| A free limit is reached during a demo | High | Saved results, a backup model and labelled sample flights |
| Groq retires a model | High | Model names are settings, so they can be changed without editing code |
| The app refuses too often | Medium | Add policy text and review refused questions |
| SerpApi changes or stops | Medium | Policy and ticket chat work without it |

## 16. Decisions

| Decision | Status |
|---|---|
| Cover Air India, IndiGo and Akasa Air | Decided |
| Use live flight data | Decided |
| Keep Qdrant local | Decided |
| Host the code in a public GitHub repository | Decided |

## 17. Change history

| Version | Change |
|---|---|
| 1.0 | First draft: policy chat with ticket reading |
| 1.1 | Added view-only flight search |
| 1.2 | Flights shown early in the flow |
| 1.3 | Questions about any airline in the library |
| 2.0 | Rewritten to match the working app: Air India, IndiGo and Akasa Air, live flights, local Qdrant, actual test results, and a clear split between done and planned |

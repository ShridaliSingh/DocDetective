# DocDetective
**Ask questions about your own documents. Answers come from your files first, and anything from the web is clearly labelled.**

Upload PDF, DOCX, PPTX or TXT files and chat with them. DocDetective finds the relevant parts, answers from them, and tells you when the answer is not there. The retrieval pipeline (RAG) is written from scratch, without LangChain.

**Live demo:** [docdetective.onrender.com](https://docdetective.onrender.com) (free hosting, so the first load can take about a minute)


## Features
- **Files first, web second.** The model first sees only your files. If the answer is not there, the app searches the web and labels that part "From the web, not your files".
- **Finds questions by number.** "Explain ques 2" finds question 2 in a question paper, which embedding search alone can miss.
- **Saved chats.** Chats, files and embeddings are stored in the database, so you can continue any chat after a restart.
- **Background uploads.** Uploads return at once. The page shows when each file is ready, and a file can be removed until it is sent.
- **Private accounts.** Every request checks that the chat belongs to the logged-in user.
- **Maths and formatting.** Formulas in answers are shown properly.
- Feedback on answers, chat renaming and text-to-speech.


## How it works
```
Browser ──> Flask (gunicorn: 1 process, 8 threads)
             │
             ├─ upload ──> background worker: extract ─> chunk ─> embed ─> database
             │
             └─ ask ─────> FAISS index (in memory, rebuilt from the database if missing)
                            ├─ step 1: best chunks + question ──> LLM ──> answer
                            └─ step 2, only if the files have no answer:
                                       web search ──> LLM ──> labelled web answer
```

**Upload.** The text is cut into chunks of 1000 characters that overlap by 200. Each chunk becomes 384 numbers with all-MiniLM-L6-v2. Chunks and embeddings are saved in one transaction.

**Ask.** FAISS finds the 10 nearest chunks with exact search. The best ones that fit the size limit go to the LLM with their file names and the recent chat.

**Rules in code, not only in the prompt.** The app never searches the web for exam dates or for what one of your own files says. The prompt asks for this too, but the model did not always obey.


## Testing
**Automatic tests.** 73 tests run on SQLite and PostgreSQL on every push with GitHub Actions. They cover data isolation between users, restarts, bad files, rate limits and failures of outside services. The LLM and web search are replaced by fakes, so no API keys are needed. One test loads the real embedding model.
```
pip install -r requirements-test.txt
pytest
```

**Answer quality.** `evals/check_answers.py` asks the real model 9 questions that come from real failures.

| Version | Score |
|---|---|
| Files and web in one prompt | 4 of 9 |
| Files first, then web | 8 of 9 |

The same questions guided the fixes, so this shows progress on known problems, not general accuracy.


## Run it yourself
You need Python 3.11 and free API keys from [Groq](https://console.groq.com) and [Tavily](https://app.tavily.com).

1. Clone the repo, then create and activate a virtual environment.
2. Run `pip install -r requirements.txt`.
3. Create a file called `.env` in the project folder:
```
GROQ_API_KEY=your_key
TAVILY_API_KEY=your_key
SECRET_KEY=a_long_random_string
```
4. Run `python flask_app/app.py` and open `localhost:7860`.

To make a secret key, run `python -c "import secrets; print(secrets.token_hex(32))"`.

**With Docker:** use the ready-made image from [Docker Hub](https://hub.docker.com/r/shridalisingh/docdetective). You only need the `.env` file from step 3.
```
docker run --rm -p 7860:7860 --env-file .env shridalisingh/docdetective
```
To build it yourself, run `docker build -t docdetective .` in the project folder.

Without `DATABASE_URL`, the data is lost when the container is removed.

**In the terminal:** run `pip install -r requirements-terminal.txt`, then `python src/cli.py`.

**Optional settings**

| Setting | Use |
|---|---|
| `DATABASE_URL` | A PostgreSQL address. Without it, a local SQLite file is used. |
| `GROQ_MODEL` | Another Groq model. The default is `openai/gpt-oss-120b`. |
| `COOKIE_SECURE` | Set to `1` when the site runs on HTTPS. |


## Design choices
| Choice | Why | Cost |
|---|---|---|
| Save embeddings, not the FAISS index | One source of truth, and no need to run the model again | A short delay on the first question after a restart |
| ONNX Runtime, not PyTorch, for the embedding model | Same model and weights, but the app fits in a 512 MB server | The code for averaging word vectors is written by hand |
| Exact search (`IndexFlatL2`) | Always finds the nearest chunks, and is fast for one chat's files | Would be slow with millions of chunks |
| Background thread, not Celery and Redis | One small server with nothing extra to run | Jobs in progress are lost on a restart, so they are marked as failed |
| One process, 8 threads | The embedding model is loaded only once | Running more copies would first need shared storage such as Redis |


## Known limits
- Scanned PDFs have no text to read, because there is no OCR. Old `.doc` and `.ppt` files are not supported.
- The model can still leave something out or misread a file, so check important answers.
- Web results are only as good as the pages found.
- On the free Groq plan, heavy use reaches the request limit.


## Built with
Python, Flask, SQLAlchemy, PostgreSQL, SQLite, FAISS, ONNX Runtime, all-MiniLM-L6-v2, Groq, Tavily, PyMuPDF, pytest, GitHub Actions, Docker, Render

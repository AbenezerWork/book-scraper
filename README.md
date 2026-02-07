# Gutenberg Cache (Next.js + Python Selenium)

This workspace contains:

- `web/`: Next.js frontend for searching and caching books.
- `scraper/`: FastAPI service that uses Selenium to scrape Project Gutenberg HTML pages and cache plain-text files.

## Prereqs

- Node.js 18+
- Python 3.10+
- Chrome + ChromeDriver installed and on PATH

## Backend (Python Selenium)

```bash
cd scraper
python -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8001
```

## Frontend (Next.js)

```bash
cd web
npm install
npm run dev
```

Open http://localhost:3000

## Notes

- Cached files live in `scraper/data/books`.
- Metadata is stored in `scraper/data/cache.db`.
- Update `NEXT_PUBLIC_API_BASE` in `web/.env.local` if the API runs elsewhere.

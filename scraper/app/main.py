from __future__ import annotations

import re
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "scraper" / "data"
BOOKS_DIR = DATA_DIR / "books"
DB_PATH = DATA_DIR / "cache.db"
GUTENBERG_BASE = "https://www.gutenberg.org"

app = FastAPI(title="Gutenberg Scraper API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"] ,
    allow_headers=["*"],
)


@dataclass
class SearchResult:
    id: int
    title: str
    authors: str


@dataclass
class CachedBook:
    id: int
    title: str
    authors: str
    source_url: str
    local_path: str
    size_bytes: int
    cached_at: str


def init_storage() -> None:
    BOOKS_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS cached_books (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                authors TEXT NOT NULL,
                source_url TEXT NOT NULL,
                local_path TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                cached_at TEXT NOT NULL
            )
            """
        )


def get_driver() -> webdriver.Chrome:
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    return webdriver.Chrome(options=options)


def wait_for(driver: webdriver.Chrome, by: By, selector: str, timeout: int = 10):
    return WebDriverWait(driver, timeout).until(ec.presence_of_element_located((by, selector)))


def parse_search_results(driver: webdriver.Chrome) -> Iterable[SearchResult]:
    cards = driver.find_elements(By.CSS_SELECTOR, ".booklink")
    for card in cards[:10]:
        link = card.find_element(By.CSS_SELECTOR, "a")
        href = link.get_attribute("href") or ""
        match = re.search(r"/ebooks/(\d+)", href)
        if not match:
            continue
        book_id = int(match.group(1))
        title = card.find_element(By.CSS_SELECTOR, ".title").text.strip() or "Unknown"
        authors = card.find_element(By.CSS_SELECTOR, ".subtitle").text.strip() or "Unknown"
        yield SearchResult(id=book_id, title=title, authors=authors)


def find_plain_text_link(driver: webdriver.Chrome) -> str:
    wait_for(driver, By.CSS_SELECTOR, "table.files")
    rows = driver.find_elements(By.CSS_SELECTOR, "table.files tr")
    for row in rows:
        cells = row.find_elements(By.TAG_NAME, "td")
        if len(cells) < 2:
            continue
        format_text = cells[0].text.strip().lower()
        if "plain text" not in format_text:
            continue
        link_el = cells[1].find_element(By.TAG_NAME, "a")
        href = link_el.get_attribute("href")
        if not href:
            continue
        if href.endswith(".zip"):
            continue
        return href
    raise HTTPException(status_code=415, detail="No plain text file found")


def scrape_book(book_id: int) -> tuple[str, str, str]:
    url = f"{GUTENBERG_BASE}/ebooks/{book_id}"
    driver = get_driver()
    try:
        driver.get(url)
        title_el = wait_for(driver, By.CSS_SELECTOR, "#book-title")
        title = title_el.text.strip() or "Unknown"
        author_el = driver.find_elements(By.CSS_SELECTOR, "a[rel='marcrel:aut']")
        authors = ", ".join([el.text.strip() for el in author_el if el.text.strip()])
        if not authors:
            authors = "Unknown"
        text_link = find_plain_text_link(driver)
        if text_link.startswith("/"):
            text_link = f"{GUTENBERG_BASE}{text_link}"
        return title, authors, text_link
    finally:
        driver.quit()


def download_text(url: str, file_path: Path) -> int:
    response = httpx.get(url, timeout=30.0)
    response.raise_for_status()
    file_path.write_bytes(response.content)
    return file_path.stat().st_size


def upsert_cached(book: CachedBook) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO cached_books (id, title, authors, source_url, local_path, size_bytes, cached_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title=excluded.title,
                authors=excluded.authors,
                source_url=excluded.source_url,
                local_path=excluded.local_path,
                size_bytes=excluded.size_bytes,
                cached_at=excluded.cached_at
            """,
            (
                book.id,
                book.title,
                book.authors,
                book.source_url,
                book.local_path,
                book.size_bytes,
                book.cached_at,
            ),
        )


def fetch_cached() -> list[CachedBook]:
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT id, title, authors, source_url, local_path, size_bytes, cached_at FROM cached_books ORDER BY cached_at DESC"
        ).fetchall()
    return [CachedBook(*row) for row in rows]


def get_cached(book_id: int) -> CachedBook | None:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT id, title, authors, source_url, local_path, size_bytes, cached_at FROM cached_books WHERE id = ?",
            (book_id,),
        ).fetchone()
    return CachedBook(*row) if row else None


@app.on_event("startup")
def on_startup() -> None:
    init_storage()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/search")
def search(q: str = Query(min_length=2, max_length=120)) -> dict[str, list[dict]]:
    driver = get_driver()
    try:
        driver.get(f"{GUTENBERG_BASE}/ebooks/search/?query={q}")
        results = [asdict(result) for result in parse_search_results(driver)]
        return {"results": results}
    finally:
        driver.quit()


@app.post("/cache/{book_id}")
def cache_book(book_id: int) -> dict:
    init_storage()
    title, authors, text_link = scrape_book(book_id)
    file_path = BOOKS_DIR / f"{book_id}.txt"
    size_bytes = download_text(text_link, file_path)
    cached_at = datetime.now(timezone.utc).isoformat()
    cached = CachedBook(
        id=book_id,
        title=title,
        authors=authors,
        source_url=text_link,
        local_path=str(file_path),
        size_bytes=size_bytes,
        cached_at=cached_at,
    )
    upsert_cached(cached)
    return asdict(cached)


@app.get("/books")
def list_cached() -> list[dict]:
    return [asdict(book) for book in fetch_cached()]


@app.get("/books/{book_id}/download")
def download_cached(book_id: int) -> FileResponse:
    cached = get_cached(book_id)
    if not cached:
        raise HTTPException(status_code=404, detail="Book not cached")
    path = Path(cached.local_path)
    if not path.exists():
        raise HTTPException(status_code=410, detail="Cached file missing")
    return FileResponse(path, media_type="text/plain", filename=f"{book_id}.txt")

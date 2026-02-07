"use client";

import { useEffect, useState } from "react";

type SearchResult = {
  id: number;
  title: string;
  authors: string;
};

type CachedBook = {
  id: number;
  title: string;
  authors: string;
  cached_at: string;
};

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8001";

export default function Home() {
  const [query, setQuery] = useState("");
  const [searchResults, setSearchResults] = useState<SearchResult[]>([]);
  const [cachedBooks, setCachedBooks] = useState<CachedBook[]>([]);
  const [status, setStatus] = useState<string | null>(null);
  const [isSearching, setIsSearching] = useState(false);

  const loadCached = async () => {
    try {
      const response = await fetch(`${API_BASE}/books`);
      const data = await response.json();
      setCachedBooks(data || []);
    } catch (error) {
      setStatus("Failed to load cached books.");
    }
  };

  useEffect(() => {
    loadCached();
  }, []);

  const handleSearch = async (event: React.FormEvent) => {
    event.preventDefault();
    if (query.trim().length < 2) {
      setStatus("Enter at least two characters.");
      return;
    }
    setIsSearching(true);
    setStatus("Searching Gutenberg...");
    try {
      const response = await fetch(
        `${API_BASE}/search?q=${encodeURIComponent(query.trim())}`
      );
      const data = await response.json();
      setSearchResults(data.results || []);
      setStatus(null);
    } catch (error) {
      setStatus("Search failed.");
    } finally {
      setIsSearching(false);
    }
  };

  const cacheBook = async (bookId: number) => {
    setStatus(`Caching #${bookId}...`);
    try {
      const response = await fetch(`${API_BASE}/cache/${bookId}`, {
        method: "POST",
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.detail || "Cache failed");
      }
      await loadCached();
      setStatus(`Cached #${bookId}.`);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Cache failed.");
    }
  };

  return (
    <main className="page">
      <header className="hero">
        <div>
          <p className="eyebrow">Project Gutenberg Cache</p>
          <h1>Cache books on demand.</h1>
          <p className="lead">
            Search the Gutenberg catalog and store plain-text copies locally for
            fast access later.
          </p>
        </div>
      </header>

      <section className="panel">
        <h2>Find a book</h2>
        <p className="muted">Search by title, author, or Gutenberg ID.</p>
        <form className="search" onSubmit={handleSearch}>
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Try: Dracula, 1342, Austen"
          />
          <button type="submit" disabled={isSearching}>
            {isSearching ? "Searching..." : "Search"}
          </button>
        </form>
        {status && <div className="notice">{status}</div>}
        <div className="results">
          {searchResults.map((book) => (
            <article className="card" key={book.id}>
              <div>
                <h3>{book.title}</h3>
                <p className="muted">{book.authors}</p>
              </div>
              <button className="primary" onClick={() => cacheBook(book.id)}>
                Cache
              </button>
            </article>
          ))}
        </div>
      </section>

      <section className="panel">
        <h2>Cached books</h2>
        <p className="muted">Grab your local copies whenever you need them.</p>
        <div className="results">
          {cachedBooks.map((book) => (
            <article className="card" key={book.id}>
              <div>
                <h3>
                  {book.title} (#{book.id})
                </h3>
                <p className="muted">
                  {book.authors} · {new Date(book.cached_at).toLocaleString()}
                </p>
              </div>
              <a
                className="secondary"
                href={`${API_BASE}/books/${book.id}/download`}
              >
                Download
              </a>
            </article>
          ))}
        </div>
      </section>
    </main>
  );
}

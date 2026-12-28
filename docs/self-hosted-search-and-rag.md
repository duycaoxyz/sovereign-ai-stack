# Self-Hosted Search and Hybrid RAG

Zero-cost web research and local document retrieval built to eliminate metered search API bills and ground every agent turn in verified local files.

## 1. Self-hosted web search (`search-stack`)

Replaces metered search and scraping APIs with a three-stage localhost pipeline:

1. **SearXNG (`127.0.0.1:8888`):** Aggregates upstream search engines with zero per-call billing.
2. **FlashRank (CPU reranker):** Reranks top candidates locally before fetching full pages.
3. **Local web & document extraction (`trafilatura 2.4.0`, `markitdown 0.1.10`, `crawl4ai 0.9.7`, Scrapling):** Static HTML and office/PDF documents parse cleanly via `trafilatura` and `markitdown`, while `crawl4ai 0.9.7` (`127.0.0.1:8900`) and Scrapling handle JS-heavy and bot-defended sites.

### Local transcript knowledge base CLI

Alongside web research, a local searchable transcript knowledge base CLI indexes curated video and talk transcripts into local storage so agents query structured playbooks and citations offline with zero API cost.

### Failure modes caught in production

- **Empty scrape with HTTP 200:** Missing Playwright Chromium binaries return `markdown: ""` with HTTP 200, mimicking a blocked site. Always assert non-zero markdown length in health checks.
- **Upstream engine drift:** Stale SearXNG checkouts return scrambled snippets when upstream HTML changes. Check `git rev-list --count HEAD..origin/master` before trimming engines.
- **Freshness blind spot:** Metasearch lags brand-new release names by days; escalate to metered neural search only when local results return noise for a new term.

## 2. Hybrid local document RAG (`files-index`)

Indexes Markdown notes, docs, and operational memory every 60 seconds into SQLite:

- **Keyword lane:** SQLite FTS5 BM25 weighting file paths and headings above body text.
- **Vector lane:** 1024-dim embeddings from local `Qwen3-Embedding-0.6B` on GPU (19 ms warm query).
- **Rank fusion:** Reciprocal Rank Fusion (`1 / (60 + rank)`), boosted `1.5x` for authored notes and demoted `0.6x` for bulk exports and `SUPERSEDED` documents.
- **Loud degraded mode:** When the GPU embedder is offline, search falls back to FTS5 immediately via a 60-second circuit breaker and sets `"degraded": true, "basis": "keywords"` in every response.

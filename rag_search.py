import re
import sqlite3
import sys
from pathlib import Path

BASE = Path.home() / "Sigil"
CORPUS_DIR = BASE / "rag_corpus"
DB_PATH = BASE / "llm_build/rag_index.db"

TEXT_EXTS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".sh", ".json", ".jsonl",
    ".md", ".txt", ".html", ".csv", ".yaml", ".yml", ".toml", ".sql"
}


def build_index():
    if not CORPUS_DIR.exists():
        raise FileNotFoundError(f"Corpus folder not found: {CORPUS_DIR}")
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS chunks")
    cur.execute("""
        CREATE TABLE chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rel_path TEXT,
            chunk_idx INTEGER,
            content TEXT
        )
    """)
    rows = []
    for path in CORPUS_DIR.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_EXTS:
            continue
        if path.stat().st_size > 2_000_000:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        rel = str(path.relative_to(CORPUS_DIR))
        for i in range(0, len(text), 900):
            piece = text[i : i + 1000].strip()
            if piece:
                rows.append((rel, i // 900, piece))
    cur.executemany("INSERT INTO chunks (rel_path, chunk_idx, content) VALUES (?, ?, ?)", rows)
    conn.commit()
    conn.close()
    print(f"Indexed {len(rows)} chunks into {DB_PATH}")


def search(query: str, limit: int = 5):
    if not DB_PATH.exists():
        build_index()
    terms = [t.lower() for t in re.findall(r"\w+", query) if len(t) > 1]
    if not terms:
        print("Provide a search query.")
        return
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT rel_path, chunk_idx, content FROM chunks")
    scored = []
    for rel, idx, content in cur.fetchall():
        low = content.lower()
        score = sum(low.count(t) for t in terms)
        if score > 0:
            scored.append((score, rel, idx, content))
    conn.close()
    scored.sort(key=lambda x: x[0], reverse=True)
    for score, rel, idx, content in scored[:limit]:
        snippet = " ".join(content.split())[:240]
        print(f"[score={score}] {rel}#{idx}: {snippet}")
    if not scored:
        print("No matching chunks found.")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "build":
        build_index()
    elif len(sys.argv) >= 2:
        search(" ".join(sys.argv[1:]))
    else:
        print("Usage: python3 rag_search.py build | python3 rag_search.py <query>")

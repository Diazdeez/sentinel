import json
import math
import os
import re
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ollama import (
    RequestError as OllamaRequestError,
    ResponseError as OllamaResponseError,
)
from requests import RequestException


RESEARCH_MEMORY_RETENTION_DAYS = 30


class MemoryManager:
    """
    SQLite-backed memory for Sentinel.

    The existing database tables and public method names are preserved so
    existing code can continue using this class. New retrieval helpers combine
    recent conversation, relevant long-term memories, and past task episodes.
    """

    def __init__(self, database_path=None, embedding_model=None, embedder=None):
        self.project_root = Path(__file__).resolve().parent.parent

        if database_path is None:
            database_path = (
                self.project_root / "data" / "advanced_memory.db"
            )

        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)

        self.lock = threading.RLock()
        self._closed = False
        self.embedding_model = (
            embedding_model
            or os.environ.get("ADVANCEDAI_EMBEDDING_MODEL", "").strip()
            or None
        )
        self.embedder = embedder
        self._query_embedding_cache = {}

        self.connection = sqlite3.connect(
            str(self.database_path),
            check_same_thread=False,
            timeout=30,
        )
        self.connection.row_factory = sqlite3.Row

        with self.lock:
            self.connection.execute("PRAGMA journal_mode=WAL")
            self.connection.execute("PRAGMA foreign_keys=ON")
            self.connection.execute("PRAGMA busy_timeout=30000")
            self._create_tables()

    # ---------------------------------------------------------
    # INTERNAL HELPERS
    # ---------------------------------------------------------

    @staticmethod
    def _timestamp():
        return datetime.now(timezone.utc).isoformat()

    def _ensure_open(self):
        if self._closed:
            raise RuntimeError("MemoryManager database connection is closed.")

    @staticmethod
    def _normalise_limit(limit, default=10, maximum=100):
        try:
            limit = int(limit)
        except (TypeError, ValueError):
            limit = default
        return max(1, min(limit, maximum))

    @staticmethod
    def _tokens(text):
        if not isinstance(text, str):
            return []
        return list(dict.fromkeys(
            token.lower()
            for token in re.findall(r"[A-Za-z0-9_'-]+", text)
            if len(token) >= 2
        ))

    @staticmethod
    def _row_dicts(rows):
        return [dict(row) for row in rows]

    @property
    def semantic_enabled(self):
        return self.embedder is not None or self.embedding_model is not None

    def _embedding(self, text):
        cached = self._query_embedding_cache.get(text)
        if cached is not None:
            return cached

        if self.embedder is not None:
            vector = self.embedder(text)
        else:
            from ollama import embed

            response = embed(
                model=self.embedding_model,
                input=text[:8000],
            )
            vectors = (
                response.get("embeddings")
                if isinstance(response, dict)
                else getattr(response, "embeddings", None)
            )
            if not vectors:
                raise RuntimeError("The embedding model returned no vector.")
            vector = vectors[0]

        vector = [float(value) for value in vector]
        if not vector or not all(math.isfinite(value) for value in vector):
            raise ValueError("The embedding model returned an invalid vector.")

        if len(self._query_embedding_cache) >= 128:
            self._query_embedding_cache.clear()
        self._query_embedding_cache[text] = vector
        return vector

    def _store_embedding(self, source, item_id, content):
        if not self.semantic_enabled:
            return
        try:
            vector = self._embedding(content)
            with self.lock:
                self._ensure_open()
                with self.connection:
                    self.connection.execute("""
                        INSERT INTO semantic_embeddings
                        (source, item_id, content, vector)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT(source, item_id) DO UPDATE SET
                            content = excluded.content,
                            vector = excluded.vector
                    """, (
                        source,
                        int(item_id),
                        content[:8000],
                        json.dumps(vector),
                    ))
        except (
            OllamaRequestError,
            OllamaResponseError,
            RequestException,
            RuntimeError,
            TypeError,
            ValueError,
            json.JSONDecodeError,
            sqlite3.Error,
        ):
            # Embeddings are optional. A failed model or malformed stored
            # vector must not prevent lexical memory operations.
            return

    def search_semantic(
        self,
        query,
        source=None,
        limit=5,
        session_id=None,
        minimum_score=0.15,
    ):
        if not self.semantic_enabled or not isinstance(query, str) or not query.strip():
            return []

        query_vector = self._embedding(query.strip()[:8000])
        limit = self._normalise_limit(limit, maximum=100)

        with self.lock:
            self._ensure_open()
            if source == "conversations" and session_id is not None:
                rows = self.connection.execute("""
                    SELECT e.* FROM semantic_embeddings e
                    JOIN conversations c ON c.id = e.item_id
                    WHERE e.source = 'conversations' AND c.session_id = ?
                """, (str(session_id),)).fetchall()
            elif source is None:
                rows = self.connection.execute("""
                    SELECT * FROM semantic_embeddings
                """).fetchall()
            else:
                rows = self.connection.execute("""
                    SELECT * FROM semantic_embeddings
                    WHERE source = ?
                """, (source,)).fetchall()

        ranked = []
        query_norm = math.sqrt(sum(value * value for value in query_vector))
        if not query_norm:
            return []

        for row in rows:
            try:
                vector = json.loads(row["vector"])
            except (TypeError, json.JSONDecodeError):
                continue
            if (
                not isinstance(vector, list)
                or len(vector) != len(query_vector)
                or not all(isinstance(value, (int, float)) for value in vector)
            ):
                continue
            vector_norm = math.sqrt(sum(value * value for value in vector))
            if not vector_norm:
                continue
            score = sum(
                left * right
                for left, right in zip(query_vector, vector)
            ) / (query_norm * vector_norm)
            if score >= minimum_score:
                ranked.append({
                    "source": row["source"],
                    "id": row["item_id"],
                    "content": row["content"],
                    "score": score,
                })

        ranked.sort(key=lambda result: result["score"], reverse=True)
        return ranked[:limit]

    def _create_tables(self):
        """
        Create the original tables and indexes if they do not exist.
        No existing table is dropped or renamed.
        """
        with self.connection:
            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    session_id TEXT,
                    timestamp TEXT NOT NULL
                )
            """)

            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    importance INTEGER DEFAULT 5,
                    timestamp TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    memory_key TEXT
                )
            """)

            memory_columns = {
                row["name"]
                for row in self.connection.execute(
                    "PRAGMA table_info(memories)"
                ).fetchall()
            }
            if "memory_key" not in memory_columns:
                self.connection.execute(
                    "ALTER TABLE memories ADD COLUMN memory_key TEXT"
                )

            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS episodes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task TEXT NOT NULL,
                    plan TEXT,
                    result TEXT,
                    success INTEGER,
                    score REAL DEFAULT 0,
                    timestamp TEXT NOT NULL
                )
            """)

            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS semantic_embeddings (
                    source TEXT NOT NULL,
                    item_id INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    vector TEXT NOT NULL,
                    PRIMARY KEY (source, item_id)
                )
            """)

            self.connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_conversation_session
                ON conversations(session_id, id)
            """)

            self.connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_memory_category
                ON memories(category)
            """)
            self.connection.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_memory_category_key
                ON memories(category, memory_key)
                WHERE memory_key IS NOT NULL
            """)

            self.connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_episode_timestamp
                ON episodes(timestamp)
            """)

    # ---------------------------------------------------------
    # SHORT-TERM MEMORY: CONVERSATION HISTORY
    # ---------------------------------------------------------

    def add_message(self, role, content, session_id=None):
        if role not in ("user", "assistant", "system"):
            raise ValueError("Invalid conversation role.")

        if not isinstance(content, str) or not content.strip():
            raise ValueError("Message content cannot be empty.")

        if session_id is not None:
            session_id = str(session_id).strip() or None

        with self.lock:
            self._ensure_open()
            with self.connection:
                cursor = self.connection.execute("""
                    INSERT INTO conversations
                    (role, content, session_id, timestamp)
                    VALUES (?, ?, ?, ?)
                """, (
                    role,
                    content.strip(),
                    session_id,
                    self._timestamp(),
                ))
                message_id = cursor.lastrowid

        self._store_embedding("conversations", message_id, content.strip())
        return message_id

    def get_recent_messages(self, limit=10, session_id=None):
        limit = self._normalise_limit(limit, maximum=100)

        with self.lock:
            self._ensure_open()

            if session_id is None:
                rows = self.connection.execute("""
                    SELECT * FROM conversations
                    ORDER BY id DESC
                    LIMIT ?
                """, (limit,)).fetchall()
            else:
                rows = self.connection.execute("""
                    SELECT * FROM conversations
                    WHERE session_id = ?
                    ORDER BY id DESC
                    LIMIT ?
                """, (str(session_id), limit)).fetchall()

        return self._row_dicts(reversed(rows))

    def clear_session(self, session_id):
        if not session_id:
            raise ValueError("A session ID is required.")

        with self.lock:
            self._ensure_open()
            with self.connection:
                self.connection.execute("""
                    DELETE FROM semantic_embeddings
                    WHERE source = 'conversations'
                    AND item_id IN (
                        SELECT id FROM conversations WHERE session_id = ?
                    )
                """, (str(session_id),))
                cursor = self.connection.execute("""
                    DELETE FROM conversations
                    WHERE session_id = ?
                """, (str(session_id),))
                return cursor.rowcount

    # ---------------------------------------------------------
    # LONG-TERM MEMORY
    # ---------------------------------------------------------

    def remember(self, content, category="general", importance=5, memory_key=None):
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Memory content cannot be empty.")

        if not isinstance(category, str) or not category.strip():
            raise ValueError("A valid memory category is required.")

        importance = int(importance)
        if not 1 <= importance <= 10:
            raise ValueError("Importance must be between 1 and 10.")

        content = content.strip()
        category = category.strip().lower()
        if memory_key is not None:
            if not isinstance(memory_key, str) or not memory_key.strip():
                raise ValueError("A memory key must be a non-empty string.")
            memory_key = memory_key.strip()[:300]
        timestamp = self._timestamp()

        with self.lock:
            self._ensure_open()
            with self.connection:
                if memory_key is None:
                    existing = self.connection.execute("""
                        SELECT id FROM memories
                        WHERE category = ? AND content = ?
                    """, (category, content)).fetchone()
                else:
                    existing = self.connection.execute("""
                        SELECT id FROM memories
                        WHERE category = ? AND memory_key = ?
                    """, (category, memory_key)).fetchone()

                if existing:
                    self.connection.execute("""
                        UPDATE memories
                        SET content = ?, importance = ?, updated_at = ?
                        WHERE id = ?
                    """, (content, importance, timestamp, existing["id"]))
                    memory_id = existing["id"]
                else:
                    cursor = self.connection.execute("""
                        INSERT INTO memories
                        (category, content, importance, timestamp, updated_at, memory_key)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        category,
                        content,
                        importance,
                        timestamp,
                        timestamp,
                        memory_key,
                    ))
                    memory_id = cursor.lastrowid

        self._store_embedding("memories", memory_id, content)
        return memory_id

    def remember_research(self, topic, findings, sources):
        if not isinstance(topic, str) or not topic.strip():
            raise ValueError("A research topic is required.")
        if not isinstance(findings, str) or not findings.strip():
            raise ValueError("Research findings cannot be empty.")
        if not isinstance(sources, (list, tuple)):
            raise ValueError("Research sources must be a list.")

        source_urls = []
        for source in sources:
            if not isinstance(source, str):
                continue
            source = source.strip()
            if source.startswith(("https://", "http://")) and source not in source_urls:
                source_urls.append(source[:2000])
            if len(source_urls) >= 5:
                break
        if not source_urls:
            raise ValueError("At least one web source is required to save research.")

        topic = topic.strip()[:500]
        normalized_topic = " ".join(topic.casefold().split())
        researched_at = self._timestamp()
        content = (
            f"Researched: {researched_at}\n"
            f"Topic: {topic}\n"
            f"Findings: {findings.strip()[:8000]}\n"
            "Sources:\n"
            + "\n".join(source_urls)
        )
        return self.remember(
            content,
            category="research",
            importance=6,
            memory_key=f"research:{normalized_topic}",
        )

    def cleanup_research_memories(self):
        cutoff = (
            datetime.now(timezone.utc)
            - timedelta(days=RESEARCH_MEMORY_RETENTION_DAYS)
        ).isoformat()
        with self.lock:
            self._ensure_open()
            with self.connection:
                expired = self.connection.execute("""
                    SELECT COUNT(*) AS count FROM memories
                    WHERE category = 'research' AND updated_at < ?
                """, (cutoff,)).fetchone()["count"]
                if not expired:
                    return 0

                self.connection.execute("""
                    DELETE FROM semantic_embeddings
                    WHERE source = 'memories' AND item_id IN (
                        SELECT id FROM memories
                        WHERE category = 'research' AND updated_at < ?
                    )
                """, (cutoff,))
                cursor = self.connection.execute("""
                    DELETE FROM memories
                    WHERE category = 'research' AND updated_at < ?
                """, (cutoff,))
                return cursor.rowcount

    def search_memories(self, query, limit=10):
        """
        Search memories by query terms.

        Results are ranked by term matches first, then importance, then
        recency. This remains local/offline and does not require embeddings.
        """
        if not isinstance(query, str) or not query.strip():
            return []

        limit = self._normalise_limit(limit, maximum=100)
        tokens = self._tokens(query)
        if not tokens:
            return []

        # Escape LIKE wildcards so user input is treated as literal text.
        conditions = " OR ".join(
            "LOWER(content) LIKE ? ESCAPE '\\'"
            for _ in tokens
        )
        parameters = [
            "%" + token.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            for token in tokens
        ]

        with self.lock:
            self._ensure_open()
            rows = self.connection.execute(f"""
                SELECT * FROM memories
                WHERE {conditions}
            """, parameters).fetchall()

        query_lower = query.lower().strip()

        def rank(row):
            content = row["content"].lower()
            matches = sum(1 for token in tokens if token in content)
            phrase_bonus = 2 if query_lower in content else 0
            importance = int(row["importance"] or 0)
            return (
                matches + phrase_bonus,
                importance,
                row["updated_at"],
            )

        ranked = sorted(rows, key=rank, reverse=True)
        return self._row_dicts(ranked[:limit])

    def get_all_memories(self, limit=100):
        limit = self._normalise_limit(limit, maximum=500)

        with self.lock:
            self._ensure_open()
            rows = self.connection.execute("""
                SELECT * FROM memories
                ORDER BY importance DESC, updated_at DESC
                LIMIT ?
            """, (limit,)).fetchall()

        return self._row_dicts(rows)

    def get_user_profile_memories(self, limit=3):
        limit = self._normalise_limit(limit, maximum=20)

        with self.lock:
            self._ensure_open()
            rows = self.connection.execute("""
                SELECT * FROM memories
                WHERE category IN ('profile', 'preferences')
                ORDER BY importance DESC, updated_at DESC
                LIMIT ?
            """, (limit,)).fetchall()

        return self._row_dicts(rows)

    def get_memory(self, memory_id):
        with self.lock:
            self._ensure_open()
            row = self.connection.execute(
                "SELECT * FROM memories WHERE id = ?",
                (int(memory_id),),
            ).fetchone()
        return dict(row) if row else None

    def update_memory(
        self,
        memory_id,
        content=None,
        category=None,
        importance=None,
    ):
        updates = []
        parameters = []

        if content is not None:
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Invalid memory content.")
            updates.append("content = ?")
            parameters.append(content.strip())

        if category is not None:
            if not isinstance(category, str) or not category.strip():
                raise ValueError("Invalid memory category.")
            updates.append("category = ?")
            parameters.append(category.strip().lower())

        if importance is not None:
            importance = int(importance)
            if not 1 <= importance <= 10:
                raise ValueError("Importance must be between 1 and 10.")
            updates.append("importance = ?")
            parameters.append(importance)

        if not updates:
            return False

        updates.append("updated_at = ?")
        parameters.append(self._timestamp())
        parameters.append(int(memory_id))

        with self.lock:
            self._ensure_open()
            with self.connection:
                cursor = self.connection.execute(
                    f"""
                    UPDATE memories
                    SET {", ".join(updates)}
                    WHERE id = ?
                    """,
                    parameters,
                )
                updated = cursor.rowcount > 0
                row = self.connection.execute("""
                    SELECT content FROM memories WHERE id = ?
                """, (int(memory_id),)).fetchone()

        if row:
            self._store_embedding("memories", int(memory_id), row["content"])
        return updated

    def forget_memory(self, memory_id):
        with self.lock:
            self._ensure_open()
            with self.connection:
                self.connection.execute("""
                    DELETE FROM semantic_embeddings
                    WHERE source = 'memories' AND item_id = ?
                """, (int(memory_id),))
                cursor = self.connection.execute("""
                    DELETE FROM memories
                    WHERE id = ?
                """, (int(memory_id),))
                return cursor.rowcount > 0

    # ---------------------------------------------------------
    # EPISODIC MEMORY: PAST TASK EXPERIENCES
    # ---------------------------------------------------------

    def record_episode(
        self,
        task,
        plan=None,
        result=None,
        success=None,
        score=0,
    ):
        if not isinstance(task, str) or not task.strip():
            raise ValueError("Task description cannot be empty.")

        if success not in (True, False, None):
            raise ValueError("Success must be True, False or None.")

        score = float(score)
        if not 0 <= score <= 10:
            raise ValueError("Score must be between 0 and 10.")

        if plan is not None:
            plan = str(plan)
        if result is not None:
            result = str(result)

        with self.lock:
            self._ensure_open()
            with self.connection:
                cursor = self.connection.execute("""
                    INSERT INTO episodes
                    (task, plan, result, success, score, timestamp)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    task.strip(),
                    plan,
                    result,
                    None if success is None else int(success),
                    score,
                    self._timestamp(),
                ))
                episode_id = cursor.lastrowid

        episode_text = " ".join(
            part for part in (task.strip(), plan, result) if part
        )
        self._store_embedding("episodes", episode_id, episode_text)
        return episode_id

    def search_episodes(self, query, limit=10):
        if not isinstance(query, str) or not query.strip():
            return []

        limit = self._normalise_limit(limit, maximum=100)
        tokens = self._tokens(query)
        if not tokens:
            return []

        conditions = []
        parameters = []
        for column in ("task", "plan", "result"):
            for token in tokens:
                conditions.append(f"LOWER(COALESCE({column}, '')) LIKE ?")
                parameters.append(f"%{token}%")

        with self.lock:
            self._ensure_open()
            rows = self.connection.execute(f"""
                SELECT * FROM episodes
                WHERE {" OR ".join(conditions)}
            """, parameters).fetchall()

        def searchable_text(row):
            return " ".join(
                str(row[key] or "")
                for key in ("task", "plan", "result")
            ).lower()

        def rank(row):
            text = searchable_text(row)
            matches = sum(1 for token in tokens if token in text)
            success_bonus = 1 if row["success"] == 1 else 0
            return (
                matches,
                success_bonus,
                float(row["score"] or 0),
                row["timestamp"],
            )

        ranked = sorted(rows, key=rank, reverse=True)
        return self._row_dicts(ranked[:limit])

    def get_recent_episodes(self, limit=10):
        limit = self._normalise_limit(limit, maximum=100)

        with self.lock:
            self._ensure_open()
            rows = self.connection.execute("""
                SELECT * FROM episodes
                ORDER BY id DESC
                LIMIT ?
            """, (limit,)).fetchall()

        return self._row_dicts(reversed(rows))

    # ---------------------------------------------------------
    # MEMORY RETRIEVAL FOR THE BRAIN / PLANNER
    # ---------------------------------------------------------

    def retrieve_context(
        self,
        query,
        session_id=None,
        message_limit=6,
        memory_limit=5,
        episode_limit=3,
    ):
        """
        Return a structured context bundle for the Brain or Task Planner.

        This method only retrieves information. It does not call the LLM,
        execute tasks, or automatically save new memories.
        """
        if not isinstance(query, str):
            query = str(query or "")
        memory_limit = self._normalise_limit(memory_limit, maximum=100)

        recent_messages = self.get_recent_messages(
            limit=message_limit,
            session_id=session_id,
        )
        relevant_memories = self.search_memories(
            query,
            limit=memory_limit,
        )
        relevant_episodes = self.search_episodes(
            query,
            limit=episode_limit,
        )
        relevant_messages = []

        if self.semantic_enabled:
            relevant_memories = self._merge_semantic_results(
                "memories",
                relevant_memories,
                self.search_semantic(
                    query,
                    source="memories",
                    limit=memory_limit,
                ),
                memory_limit,
            )
            relevant_episodes = self._merge_semantic_results(
                "episodes",
                relevant_episodes,
                self.search_semantic(
                    query,
                    source="episodes",
                    limit=episode_limit,
                ),
                episode_limit,
            )
            relevant_messages = self.search_semantic(
                query,
                source="conversations",
                limit=message_limit,
                session_id=session_id,
            )

        profile_limit = min(memory_limit, 3)
        profile_memories = self.get_user_profile_memories(limit=profile_limit)
        profile_ids = {item["id"] for item in profile_memories}
        relevant_memories = profile_memories + [
            item for item in relevant_memories
            if item["id"] not in profile_ids
        ]
        relevant_memories = relevant_memories[:memory_limit]

        return {
            "query": query,
            "recent_messages": recent_messages,
            "relevant_messages": relevant_messages,
            "relevant_memories": relevant_memories,
            "relevant_episodes": relevant_episodes,
        }

    def _merge_semantic_results(self, source, lexical, semantic, limit):
        if not semantic:
            return lexical

        table = {
            "memories": "memories",
            "episodes": "episodes",
        }[source]
        ids = [item["id"] for item in semantic]
        placeholders = ",".join("?" for _ in ids)
        with self.lock:
            self._ensure_open()
            rows = self.connection.execute(
                f"SELECT * FROM {table} WHERE id IN ({placeholders})",
                ids,
            ).fetchall()
        merged = {row["id"]: dict(row) for row in lexical}
        semantic_scores = {item["id"]: item["score"] for item in semantic}
        for row in rows:
            item = dict(row)
            item["semantic_score"] = semantic_scores[item["id"]]
            merged[item["id"]] = item
        return sorted(
            merged.values(),
            key=lambda item: (
                item.get("semantic_score", -1),
                item.get("importance", item.get("score", 0)) or 0,
            ),
            reverse=True,
        )[:limit]

    # Alias with a descriptive name for callers that prefer it.
    def get_relevant_context(
        self,
        query,
        session_id=None,
        message_limit=6,
        memory_limit=5,
        episode_limit=3,
    ):
        return self.retrieve_context(
            query=query,
            session_id=session_id,
            message_limit=message_limit,
            memory_limit=memory_limit,
            episode_limit=episode_limit,
        )

    # ---------------------------------------------------------
    # DATABASE INFORMATION
    # ---------------------------------------------------------

    def get_statistics(self):
        with self.lock:
            self._ensure_open()

            conversations = self.connection.execute(
                "SELECT COUNT(*) FROM conversations"
            ).fetchone()[0]

            memories = self.connection.execute(
                "SELECT COUNT(*) FROM memories"
            ).fetchone()[0]

            episodes = self.connection.execute(
                "SELECT COUNT(*) FROM episodes"
            ).fetchone()[0]

        return {
            "conversations": conversations,
            "long_term_memories": memories,
            "episodes": episodes,
            "database": str(self.database_path),
        }

    # ---------------------------------------------------------
    # CONNECTION LIFECYCLE
    # ---------------------------------------------------------

    def close(self):
        with self.lock:
            if not self._closed:
                self.connection.close()
                self._closed = True

    def __enter__(self):
        self._ensure_open()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()


# Shared memory manager instance.
# Existing imports such as `from memory.memory_manager import memory`
# remain compatible.
memory = MemoryManager()

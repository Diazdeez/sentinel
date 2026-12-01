import json

from memory.memory_manager import MemoryManager


def test_lexical_memory_and_research_retention(tmp_path):
    manager = MemoryManager(database_path=tmp_path / "memory.db")
    try:
        memory_id = manager.remember(
            "Python developer building a weather dashboard",
            category="profile",
            memory_key="profile:weather",
        )
        assert manager.get_memory(memory_id)["content"].startswith("Python")
        assert manager.search_memories("weather")[0]["id"] == memory_id

        research_id = manager.remember_research(
            "Python versions",
            "Use the supported local runtime.",
            ["https://python.org"],
        )
        assert research_id
        assert manager.cleanup_research_memories() == 0
    finally:
        manager.close()


def test_semantic_search_skips_malformed_vectors(tmp_path):
    manager = MemoryManager(
        database_path=tmp_path / "memory.db",
        embedding_model="test-model",
        embedder=lambda text: [1.0, 0.0],
    )
    try:
        memory_id = manager.remember("Local memory fact", category="general")
        with manager.connection:
            manager.connection.execute(
                """
                UPDATE semantic_embeddings
                SET vector = ?
                WHERE source = 'memories' AND item_id = ?
                """,
                (json.dumps([0.0, "invalid"]), memory_id),
            )

        assert manager.search_semantic("memory", source="memories") == []
    finally:
        manager.close()

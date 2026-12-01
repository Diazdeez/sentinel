from memory.profile_memory import remember_user_details
from memory.memory_manager import MemoryManager


def test_profile_extraction_skips_unmatched_text(tmp_path):
    manager = MemoryManager(database_path=tmp_path / "memory.db")
    try:
        assert remember_user_details("What is 2 + 2?", manager) == 0
    finally:
        manager.close()

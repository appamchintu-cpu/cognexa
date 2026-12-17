"""Controlled Hindsight Cloud verification script."""
from backend.memory import memory

if __name__ == "__main__":
    try:
        print(memory.health_check())
        print(memory.retain_for_scope(1, None, "MarketMind Hindsight Cloud smoke test."))
        print(memory.recall_for_scope(1, None, "Hindsight Cloud smoke test"))
    finally:
        memory.close()

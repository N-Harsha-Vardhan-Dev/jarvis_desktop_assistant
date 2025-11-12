# memory_manager.py
import os
import time
import json
from collections import deque
from sentence_transformers import SentenceTransformer
import chromadb

# ============================================================
# 🚀 SHORT-TERM CONTEXT MEMORY (SESSION)
# ============================================================

class ShortTermMemory:
    def __init__(self, maxlen=10, save_path="session_memory.json"):
        self.conversation_history = deque(maxlen=maxlen)
        self.save_path = save_path
        self.load()

    def add(self, user_input: str, assistant_response: str):
        """Add one user-assistant exchange to memory."""
        self.conversation_history.append({
            "user": user_input.strip(),
            "assistant": assistant_response.strip(),
            "timestamp": time.time()
        })

    def get_context(self):
        """Return recent chat context as formatted string."""
        return "\n".join([
            f"User: {entry['user']}\nAssistant: {entry['assistant']}"
            for entry in list(self.conversation_history)
        ])

    def clear(self):
        """Clear short-term memory."""
        self.conversation_history.clear()
        if os.path.exists(self.save_path):
            os.remove(self.save_path)

    def save(self):
        """Persist current session to disk."""
        try:
            with open(self.save_path, "w", encoding="utf-8") as f:
                json.dump(list(self.conversation_history), f, indent=2)
        except Exception as e:
            print(f"[Memory Save Error]: {e}")

    def load(self):
        """Reload session memory if exists."""
        if os.path.exists(self.save_path):
            try:
                with open(self.save_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.conversation_history = deque(data, maxlen=10)
            except Exception as e:
                print(f"[Memory Load Error]: {e}")

# ============================================================
# 🧠 LONG-TERM SEMANTIC MEMORY (CHROMADB)
# ============================================================

class LongTermMemory:
    def __init__(self, persist_dir="jarvis_memory", model_name="all-MiniLM-L6-v2"):
        os.makedirs(persist_dir, exist_ok=True)

        # Load embedding model
        self.model = SentenceTransformer(model_name)

        # Create persistent vector store
        self.client = chromadb.PersistentClient(path=persist_dir)
        self.collection = self.client.get_or_create_collection("jarvis_memory")

    def add(self, text: str):
        """Add meaningful information to long-term memory."""
        try:
            embedding = self.model.encode([text])[0].tolist()
            self.collection.add(
                documents=[text],
                embeddings=[embedding],
                ids=[str(time.time())]
            )
        except Exception as e:
            print(f"[LongTerm Add Error]: {e}")

    def search(self, query: str, top_k=5):
        """Retrieve semantically similar memories."""
        try:
            embedding = self.model.encode([query])[0].tolist()
            results = self.collection.query(
                query_embeddings=[embedding],
                n_results=top_k
            )
            return results["documents"][0] if results["documents"] else []
        except Exception as e:
            print(f"[LongTerm Search Error]: {e}")
            return []

    def summarize_recent(self, n=10):
        """Return the last few memories for context."""
        try:
            data = self.collection.get()
            docs = data.get("documents", [])
            return "\n".join(docs[-n:]) if docs else ""
        except Exception as e:
            print(f"[LongTerm Summary Error]: {e}")
            return ""

# ============================================================
# 🧩 HYBRID MEMORY CONTROLLER
# ============================================================

class MemorySystem:
    def __init__(self):
        self.short_term = ShortTermMemory()
        self.long_term = LongTermMemory()

    def record_exchange(self, user_input, assistant_output):
        """Store conversation + summarize for long-term storage."""
        self.short_term.add(user_input, assistant_output)

        # If message is meaningful enough, store in long-term
        if len(user_input.split()) > 3 or len(assistant_output.split()) > 5:
            combined = f"User: {user_input}\nAssistant: {assistant_output}"
            self.long_term.add(combined)

    def get_full_context(self):
        """Combine short-term and summarized long-term memories."""
        long_summary = self.long_term.summarize_recent(5)
        short_context = self.short_term.get_context()
        return f"### Long-term Memory Summary ###\n{long_summary}\n\n### Short-term Context ###\n{short_context}"

    def search_knowledge(self, query):
        """Query semantic long-term memory."""
        return self.long_term.search(query)

    def save_session(self):
        """Save current session (short-term)."""
        self.short_term.save()

    def clear_all(self):
        """Clear both short-term and long-term memories."""
        self.short_term.clear()
        os.system("rm -rf jarvis_memory")

# ============================================================
# 🧪 TEST
# ============================================================

if __name__ == "__main__":
    memory = MemorySystem()

    # Record interactions
    memory.record_exchange("Hey, who am I?", "You are Harsha, a 21-year-old AI developer.")
    memory.record_exchange("What am I building?", "You’re working on JARVIS desktop assistant with FastAPI + React.")

    print("\n🧠 FULL CONTEXT:\n", memory.get_full_context())

    print("\n🔍 SEARCH TEST:", memory.search_knowledge("Who is Harsha?"))

    memory.save_session()
    print("\n💾 Memory saved successfully.")

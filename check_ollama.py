# check_ollama.py
# Helper script for Jenkins Windows bat — checks Ollama is running and has models loaded.
# Usage: python check_ollama.py  (after: curl -sf http://localhost:11434/api/tags > ollama_check.json)

import json
import sys
import os

json_file = "ollama_check.json"

if not os.path.exists(json_file):
    print(f"ERROR: {json_file} not found — did curl succeed?")
    sys.exit(1)

try:
    with open(json_file, encoding="utf-8") as f:
        data = json.load(f)
except Exception as e:
    print(f"ERROR: Could not parse {json_file}: {e}")
    sys.exit(1)

models = [m["name"] for m in data.get("models", [])]
print(f"Ollama models: {models}")

if not models:
    print("ERROR: No models loaded in Ollama.")
    print("Fix: ollama pull llama3")
    sys.exit(1)

print("Ollama check PASSED")
sys.exit(0)

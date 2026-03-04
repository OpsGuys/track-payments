#!/bin/sh
# Start Ollama server in the background, pull the requested model, then wait.
ollama serve &
SERVER_PID=$!

# Wait for the server to be ready
echo "Waiting for Ollama server to start..."
for i in $(seq 1 60); do
  if ollama list > /dev/null 2>&1; then
    echo "Ollama server is up."
    break
  fi
  sleep 1
done

# Pull the model if not already present
MODEL="${OLLAMA_MODEL:-llama3.2}"
echo "Ensuring model '$MODEL' is available..."
ollama pull "$MODEL"

echo "Ollama ready with model '$MODEL'"

# Keep the server in the foreground
wait $SERVER_PID

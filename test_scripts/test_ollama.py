from app import ollama_client as ollama

print("running:", ollama.is_running())
print("running:", ollama.is_running())
print("installed:", [m["name"] for m in ollama.list_installed()])
print("embedding length:", len(ollama.embed(["hello world"])[0]))
print("chat: ", end="")
for kind, token in ollama.chat_stream([{"role": "user", "content": "Say hi in five words."}], model="llama3.2:3b"):
    if kind == "token":
        print(token, end="", flush=True)
print()
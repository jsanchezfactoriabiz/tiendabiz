from dotenv import load_dotenv
from google import genai

load_dotenv()
client = genai.Client()          # guardado en una variable: sigue vivo
for i, m in enumerate(client.models.list()):
    print(m.name)
    if i == 4:
        break
print("✅ La clave funciona")
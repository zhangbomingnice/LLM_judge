import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

key = os.environ.get("OPENAI_API_KEY")
base_url = "https://api.nextapi.store/v1"

models = ["glm-5.0", "kimi-k2.5", "minimax-m2.5", "minimax-m2.7"]

for model in models:
    print(f"\nTesting model: {model}")
    try:
        client = OpenAI(api_key=key, base_url=base_url)
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "hi"}],
            max_tokens=5
        )
        print(f"✓ SUCCESS: {response.choices[0].message.content}")
    except Exception as e:
        print(f"✗ FAILED: {e}")

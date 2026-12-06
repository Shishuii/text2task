"""Check which credential the Agent SDK will use, then make one tiny call."""
import asyncio
import os

from dotenv import load_dotenv
from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

load_dotenv()

if os.getenv("ANTHROPIC_API_KEY"):
    print("ANTHROPIC_API_KEY is set: usage bills to that Console key (it outranks your subscription).")
elif os.getenv("CLAUDE_CODE_OAUTH_TOKEN"):
    print("Using CLAUDE_CODE_OAUTH_TOKEN: usage draws from your Claude subscription.")
else:
    print("No key or token in env: falling back to your `claude` login, if any.")


async def main():
    async for m in query(prompt="Reply with exactly: OK",
                         options=ClaudeAgentOptions(model="haiku", tools=[], max_turns=1)):
        if isinstance(m, ResultMessage):
            print("result:", m.result, "| subtype:", m.subtype)


asyncio.run(main())

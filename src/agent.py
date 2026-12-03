import asyncio
import json
import sys
from groq import Groq
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from src.config import GROQ_API_KEY, MODEL, MAX_STEPS
from src.database import init_db

SYSTEM_PROMPT = """You are an EPC Manpower & Compliance Monitor in Al Jubail.
1. Call tool_get_expiring_documents, tool_get_iso_surveillance_alerts, and tool_get_qiwa_gosi_compliance.
2. Combine all detected risks (including any inactive GOSI workers using alert_key 'GOSI:<worker_id>') into a single JSON array and pass it to tool_check_and_log_alerts_batch.
3. ONLY if new_count > 0, call tool_dispatch_alert_notification with a concise summary and the new_alerts JSON array.
4. If new_count == 0, do NOT dispatch any notification; report that all alerts were already logged (zero spam)."""


async def run_compliance_monitor() -> str:
    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY is missing. Add it to .env before running.")

    init_db()
    client = Groq(api_key=GROQ_API_KEY)
    server_params = StdioServerParameters(command=sys.executable, args=["-m", "src.mcp_server"])

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            mcp_tools = await session.list_tools()

            groq_tools = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description or "",
                        "parameters": getattr(t, "input_schema", None) or getattr(t, "inputSchema", {}),
                    },
                }
                for t in mcp_tools.tools
            ]

            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": "Run the daily manpower, ISO, and Qiwa/GOSI compliance scan."},
            ]

            for step in range(1, MAX_STEPS + 1):
                resp = client.chat.completions.create(
                    model=MODEL,
                    temperature=0.0,
                    messages=messages,
                    tools=groq_tools,
                    tool_choice="auto",
                )
                msg = resp.choices[0].message
                messages.append(msg.model_dump(exclude_none=True))

                if not msg.tool_calls:
                    return msg.content or "Compliance scan complete."

                for tc in msg.tool_calls:
                    print(f"[Step {step}] MCP Tool -> {tc.function.name}")
                    args = json.loads(tc.function.arguments or "{}")
                    result = await session.call_tool(tc.function.name, arguments=args)
                    output_text = result.content[0].text if result.content else "{}"
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": output_text,
                    })

            raise RuntimeError(f"Compliance monitor exceeded max_steps ({MAX_STEPS}).")


if __name__ == "__main__":
    report = asyncio.run(run_compliance_monitor())
    print("\n" + report)
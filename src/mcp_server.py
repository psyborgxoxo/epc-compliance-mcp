import json
from mcp.server.mcpserver import MCPServer
from src.database import (
    init_db,
    get_expiring_documents,
    get_iso_surveillance_alerts,
    get_qiwa_gosi_compliance,
    check_and_log_alerts_batch,
    dispatch_alert_notification,
)

mcp = MCPServer("epc-compliance-mcp")

@mcp.tool()
def tool_get_expiring_documents(days_ahead: int = 30) -> str:
    """Return workers with Iqama or Aramco gate passes expiring within days_ahead."""
    return json.dumps(get_expiring_documents(days_ahead=days_ahead))


@mcp.tool()
def tool_get_iso_surveillance_alerts(days_ahead: int = 30) -> str:
    """Return ISO certifications with surveillance audits due within days_ahead."""
    return json.dumps(get_iso_surveillance_alerts(days_ahead=days_ahead))


@mcp.tool()
def tool_get_qiwa_gosi_compliance() -> str:
    """Return Saudization percentage, Nitaqat status, and inactive GOSI records."""
    return json.dumps(get_qiwa_gosi_compliance())


@mcp.tool()
def tool_check_and_log_alerts_batch(alerts_json: str) -> str:
    """Deduplicate a JSON list of alerts against SQLite alert_history."""
    alerts = json.loads(alerts_json)
    return json.dumps(check_and_log_alerts_batch(alerts))


@mcp.tool()
def tool_dispatch_alert_notification(summary: str, new_alerts_json: str) -> str:
    """Dispatch notification to outbox ONLY when new_alerts_json is non-empty."""
    new_alerts = json.loads(new_alerts_json)
    return json.dumps(dispatch_alert_notification(summary, new_alerts))


if __name__ == "__main__":
    init_db()
    mcp.run(transport="stdio")
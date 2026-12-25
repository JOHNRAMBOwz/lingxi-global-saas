"""内部运行日志。客户前端不读取这里的原始报文。"""

import json
import os
from datetime import datetime, timezone

LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
LOG_PATH = os.path.join(LOG_DIR, "mode_c_ops.jsonl")


def write_ops_event(event: dict) -> None:
    if not isinstance(event, dict):
        return
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        record = dict(event)
        record["logged_at"] = datetime.now(timezone.utc).isoformat()
        with open(LOG_PATH, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        return


def read_ops_events(limit: int = 200) -> list:
    if not os.path.exists(LOG_PATH):
        return []
    rows = []
    try:
        with open(LOG_PATH, "r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    rows.append({"raw": line})
    except OSError:
        return []
    return rows[-max(1, int(limit)) :]

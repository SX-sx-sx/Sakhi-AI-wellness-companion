import argparse
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from sqlmodel import select

from .config import settings
from .db import get_session
from .storage import ChatMessageRecord


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Export chat logs to JSONL training format.")
    p.add_argument("--output", required=True, help="Output JSONL path")
    p.add_argument("--user_id", default=None, help="Filter to a single user_id")
    p.add_argument("--limit", type=int, default=50_000, help="Max messages to export")
    p.add_argument(
        "--session_gap_minutes",
        type=int,
        default=30,
        help="New conversation session if gap between messages exceeds this",
    )
    return p.parse_args()


def _group_into_sessions(messages: List[ChatMessageRecord], gap_minutes: int) -> List[List[ChatMessageRecord]]:
    if not messages:
        return []
    gap = timedelta(minutes=max(gap_minutes, 1))
    sessions: List[List[ChatMessageRecord]] = []
    current: List[ChatMessageRecord] = []
    last_ts: Optional[datetime] = None

    for m in messages:
        if last_ts is not None and m.timestamp and (m.timestamp - last_ts) > gap:
            if current:
                sessions.append(current)
            current = []
        current.append(m)
        last_ts = m.timestamp

    if current:
        sessions.append(current)
    return sessions


def main() -> None:
    args = _parse_args()
    with get_session() as session:
        stmt = select(ChatMessageRecord).order_by(ChatMessageRecord.timestamp.asc()).limit(args.limit)
        if args.user_id:
            stmt = stmt.where(ChatMessageRecord.user_id == args.user_id)
        rows = list(session.exec(stmt).all())

    sessions = _group_into_sessions(rows, args.session_gap_minutes)

    exported = 0
    system_prompt = settings.llm_assistant_system_prompt.strip()
    if not system_prompt:
        system_prompt = "You are Sakhi AI — Your body. Your rhythm. You must NOT give medical advice."

    with open(args.output, "w", encoding="utf-8") as f:
        for i, sess in enumerate(sessions, start=1):
            msgs: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
            for m in sess:
                role = (m.role or "").strip().lower()
                if role not in ("user", "assistant"):
                    continue
                content = (m.content or "").strip()
                if not content:
                    continue
                msgs.append({"role": role, "content": content})

            # Need at least one user->assistant pair.
            if sum(1 for m in msgs if m["role"] == "user") < 1 or sum(1 for m in msgs if m["role"] == "assistant") < 1:
                continue
            line = json.dumps({"id": f"log-{i:05d}", "messages": msgs}, ensure_ascii=False)
            f.write(line + "\n")
            exported += 1

    print(f"Exported {exported} conversations to {args.output}")


if __name__ == "__main__":
    main()



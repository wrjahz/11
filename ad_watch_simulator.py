from __future__ import annotations

import argparse
import json
import random
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, asdict
from typing import Any
from urllib import request


@dataclass
class Config:
    base_url: str
    start_path: str
    ping_path: str
    finish_path: str
    sessions: int
    workers: int
    mode: str
    bot_ratio: float
    min_watch: int
    max_watch: int
    timeout: float
    report: str


@dataclass
class SessionResult:
    session_id: str
    mode: str
    ok: bool
    steps: list[str]
    error: str = ""
    duration_sec: float = 0.0


USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6)",
    "Mozilla/5.0 (X11; Linux x86_64)",
]


def post_json(url: str, payload: dict[str, Any], timeout: float, ua: str) -> tuple[int, str]:
    data = json.dumps(payload).encode("utf-8")
    req = request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "User-Agent": ua,
            "X-Test-Traffic": "anti-cheat-validation",
        },
    )
    with request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read().decode("utf-8", errors="ignore")


def choose_mode(cfg: Config) -> str:
    if cfg.mode in {"human", "bot"}:
        return cfg.mode
    return "bot" if random.random() < cfg.bot_ratio else "human"


def one_session(index: int, cfg: Config) -> SessionResult:
    started = time.time()
    mode = choose_mode(cfg)
    session_id = str(uuid.uuid4())
    user_id = f"u_{index % 50}"
    device_id = f"d_{uuid.uuid4().hex[:12]}"
    ad_id = f"ad_{index % 8}"
    ua = random.choice(USER_AGENTS)
    steps: list[str] = []

    try:
        start_payload = {
            "session_id": session_id,
            "user_id": user_id,
            "device_id": device_id,
            "ad_id": ad_id,
            "event_ts": time.time(),
            "mode": mode,
        }
        status, _ = post_json(
            cfg.base_url + cfg.start_path,
            start_payload,
            cfg.timeout,
            ua,
        )
        steps.append(f"start:{status}")

        if status >= 400:
            return SessionResult(session_id, mode, False, steps, "start rejected", time.time() - started)

        watch_seconds = random.randint(cfg.min_watch, cfg.max_watch)
        elapsed = 0.0

        while elapsed < watch_seconds:
            if mode == "human":
                interval = random.uniform(2.4, 4.3)
            else:
                interval = 3.0

            time.sleep(interval)
            elapsed += interval

            ping_payload = {
                "session_id": session_id,
                "user_id": user_id,
                "device_id": device_id,
                "ad_id": ad_id,
                "elapsed_sec": round(elapsed, 2),
                "event_ts": time.time(),
                "mode": mode,
            }
            p_status, _ = post_json(
                cfg.base_url + cfg.ping_path,
                ping_payload,
                cfg.timeout,
                ua,
            )
            steps.append(f"ping:{p_status}")
            if p_status >= 400:
                return SessionResult(session_id, mode, False, steps, "ping rejected", time.time() - started)

        finish_payload = {
            "session_id": session_id,
            "user_id": user_id,
            "device_id": device_id,
            "ad_id": ad_id,
            "event_ts": time.time(),
            "mode": mode,
        }
        f_status, _ = post_json(
            cfg.base_url + cfg.finish_path,
            finish_payload,
            cfg.timeout,
            ua,
        )
        steps.append(f"finish:{f_status}")

        ok = f_status < 400
        error = "" if ok else "finish rejected"
        return SessionResult(session_id, mode, ok, steps, error, time.time() - started)

    except Exception as exc:
        return SessionResult(session_id, mode, False, steps, str(exc), time.time() - started)


print_lock = threading.Lock()


def run(cfg: Config) -> dict[str, Any]:
    results: list[SessionResult] = []
    with ThreadPoolExecutor(max_workers=cfg.workers) as pool:
        tasks = [pool.submit(one_session, i, cfg) for i in range(cfg.sessions)]
        for future in as_completed(tasks):
            result = future.result()
            results.append(result)
            with print_lock:
                print(
                    f"session={result.session_id[:8]} mode={result.mode} "
                    f"ok={result.ok} duration={result.duration_sec:.1f}s"
                )

    ok_count = sum(1 for x in results if x.ok)
    fail_count = len(results) - ok_count
    by_mode = {
        "human": {
            "ok": sum(1 for x in results if x.mode == "human" and x.ok),
            "fail": sum(1 for x in results if x.mode == "human" and not x.ok),
        },
        "bot": {
            "ok": sum(1 for x in results if x.mode == "bot" and x.ok),
            "fail": sum(1 for x in results if x.mode == "bot" and not x.ok),
        },
    }

    report = {
        "config": asdict(cfg),
        "summary": {
            "total": len(results),
            "ok": ok_count,
            "fail": fail_count,
            "success_rate": round(ok_count / len(results), 4) if results else 0.0,
            "by_mode": by_mode,
        },
        "results": [asdict(x) for x in results],
    }

    with open(cfg.report, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    return report


def parse_args() -> Config:
    parser = argparse.ArgumentParser(description="Ad watch simulator for anti-cheat testing")
    parser.add_argument("--base-url", required=True, help="例如: http://127.0.0.1:8080")
    parser.add_argument("--start-path", default="/api/ad/start")
    parser.add_argument("--ping-path", default="/api/ad/ping")
    parser.add_argument("--finish-path", default="/api/ad/finish")
    parser.add_argument("--sessions", type=int, default=20)
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--mode", choices=["human", "bot", "mixed"], default="mixed")
    parser.add_argument("--bot-ratio", type=float, default=0.5)
    parser.add_argument("--min-watch", type=int, default=18)
    parser.add_argument("--max-watch", type=int, default=26)
    parser.add_argument("--timeout", type=float, default=8.0)
    parser.add_argument("--report", default="ad_watch_report.json")

    args = parser.parse_args()

    if args.sessions < 1:
        raise ValueError("--sessions must be >= 1")
    if args.workers < 1:
        raise ValueError("--workers must be >= 1")
    if not (0 <= args.bot_ratio <= 1):
        raise ValueError("--bot-ratio must be in [0, 1]")
    if args.min_watch < 1 or args.max_watch < args.min_watch:
        raise ValueError("invalid watch range")

    return Config(
        base_url=args.base_url.rstrip("/"),
        start_path=args.start_path,
        ping_path=args.ping_path,
        finish_path=args.finish_path,
        sessions=args.sessions,
        workers=args.workers,
        mode=args.mode,
        bot_ratio=args.bot_ratio,
        min_watch=args.min_watch,
        max_watch=args.max_watch,
        timeout=args.timeout,
        report=args.report,
    )


if __name__ == "__main__":
    config = parse_args()
    result = run(config)
    summary = result["summary"]
    print("\n=== done ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))

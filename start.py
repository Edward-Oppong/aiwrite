#!/usr/bin/env python3
"""
AntiSlop Dual Runner (start.py)
===============================
Starts both the FastAPI REST backend microservice and the Streamlit frontend
together in a unified development session with:
- Simultaneous log streaming with distinct color prefixes
- Automatic health-check verification
- Automatic browser launch
- Clean, synchronized shutdown on Ctrl+C (no orphaned background processes)

Usage:
    python start.py
    python start.py --no-browser
    python start.py --backend-port 8000 --frontend-port 8501
"""

from __future__ import annotations

import argparse
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from typing import Optional

# Enable VT100 escape codes on Windows console
if os.name == "nt":
    os.system("")

# Terminal styling
CYAN = "\033[96m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
MAGENTA = "\033[95m"
BOLD = "\033[1m"
RESET = "\033[0m"


def is_port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    """Checks whether a local port is already bound."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def stream_logs(pipe, prefix: str, color: str, stop_event: threading.Event):
    """Streams output lines from a subprocess pipe with a formatted prefix."""
    try:
        for line in iter(pipe.readline, ""):
            if stop_event.is_set():
                break
            if not line:
                break
            line_str = line.rstrip()
            if line_str:
                print(f"{color}{prefix}{RESET} {line_str}", flush=True)
    except Exception:
        pass
    finally:
        try:
            pipe.close()
        except Exception:
            pass


def wait_for_health(url: str, timeout: float = 15.0) -> bool:
    """Polls a health endpoint until it responds with HTTP 200 or times out."""
    start = time.perf_counter()
    while time.perf_counter() - start < timeout:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "AntiSlop-Runner"})
            with urllib.request.urlopen(req, timeout=1.0) as resp:
                if resp.status in (200, 304):
                    return True
        except Exception:
            pass
        time.sleep(0.4)
    return False


def terminate_process(proc: Optional[subprocess.Popen], name: str):
    """Safely terminates a subprocess across Windows and POSIX."""
    if proc is None:
        return
    if proc.poll() is not None:
        return

    print(f"{YELLOW}Shutting down {name} (PID: {proc.pid})...{RESET}", flush=True)
    try:
        if os.name == "nt":
            # Force kill process tree on Windows to clean up child python/uvicorn workers
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.kill()
    except Exception:
        pass


def main():
    parser = argparse.ArgumentParser(
        prog="python start.py",
        description="Unified Dual Runner: Starts AntiSlop REST Backend and Streamlit Frontend concurrently.",
    )
    parser.add_argument("--backend-host", default="127.0.0.1", help="Host interface for FastAPI backend (default: 127.0.0.1)")
    parser.add_argument("--backend-port", type=int, default=8000, help="Port for FastAPI backend (default: 8000)")
    parser.add_argument("--frontend-port", type=int, default=8501, help="Port for Streamlit frontend (default: 8501)")
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically launch web browser")
    parser.add_argument("--backend-only", action="store_true", help="Start only the FastAPI backend microservice")
    parser.add_argument("--frontend-only", action="store_true", help="Start only the Streamlit web dashboard")
    args = parser.parse_args()

    print(f"\n{BOLD}{CYAN}======================================================{RESET}")
    print(f"{BOLD}{CYAN}     🛡️  AntiSlop Unified Development Launcher        {RESET}")
    print(f"{BOLD}{CYAN}======================================================{RESET}\n")

    # Check for port collisions
    if not args.frontend_only and is_port_in_use(args.backend_port, args.backend_host):
        print(f"{RED}❌ Error: Port {args.backend_port} is already in use by another process.{RESET}")
        print(f"Please stop the existing process or use --backend-port <port>.\n")
        return 1

    if not args.backend_only and is_port_in_use(args.frontend_port):
        print(f"{RED}❌ Error: Port {args.frontend_port} is already in use by another process.{RESET}")
        print(f"Please stop the existing process or use --frontend-port <port>.\n")
        return 1

    backend_proc: Optional[subprocess.Popen] = None
    frontend_proc: Optional[subprocess.Popen] = None
    stop_event = threading.Event()
    threads = []

    def shutdown(signum=None, frame=None):
        print(f"\n{BOLD}{YELLOW}Initiating graceful shutdown of all AntiSlop services...{RESET}")
        stop_event.set()
        terminate_process(backend_proc, "Backend (FastAPI)")
        terminate_process(frontend_proc, "Frontend (Streamlit)")
        print(f"{GREEN}✓ All services stopped cleanly. Goodbye!{RESET}\n")
        sys.exit(0)

    # Register signal handlers for clean exit
    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    env = {**os.environ, "PYTHONUNBUFFERED": "1"}

    # 1. Start Backend Microservice (FastAPI + Uvicorn)
    if not args.frontend_only:
        backend_cmd = [
            sys.executable,
            "-u",
            "-m",
            "uvicorn",
            "antislop.server:app",
            "--host",
            args.backend_host,
            "--port",
            str(args.backend_port),
            "--log-level",
            "info",
        ]
        print(f"{CYAN}▶ Starting Backend on http://{args.backend_host}:{args.backend_port} ...{RESET}")
        backend_proc = subprocess.Popen(
            backend_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=env,
        )

        t_backend_out = threading.Thread(
            target=stream_logs,
            args=(backend_proc.stdout, "[Backend]", CYAN, stop_event),
            daemon=True,
        )
        t_backend_err = threading.Thread(
            target=stream_logs,
            args=(backend_proc.stderr, "[Backend]", RED, stop_event),
            daemon=True,
        )
        t_backend_out.start()
        t_backend_err.start()
        threads.extend([t_backend_out, t_backend_err])

        # Health check backend
        backend_health_url = f"http://{args.backend_host}:{args.backend_port}/health"
        if wait_for_health(backend_health_url, timeout=15.0):
            print(f"{GREEN}✅ Backend is healthy & active at http://{args.backend_host}:{args.backend_port}{RESET}")
            print(f"   📖 API Docs: http://{args.backend_host}:{args.backend_port}/docs")
        else:
            print(f"{YELLOW}⚠️  Backend started; waiting for requests...{RESET}")

    # 2. Start Frontend UI (Streamlit)
    if not args.backend_only:
        frontend_cmd = [
            sys.executable,
            "-u",
            "-m",
            "streamlit",
            "run",
            "app.py",
            "--server.port",
            str(args.frontend_port),
            "--server.headless",
            "true",
            "--browser.gatherUsageStats",
            "false",
        ]
        print(f"\n{MAGENTA}▶ Starting Frontend UI on http://localhost:{args.frontend_port} ...{RESET}")
        frontend_proc = subprocess.Popen(
            frontend_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=env,
        )

        t_front_out = threading.Thread(
            target=stream_logs,
            args=(frontend_proc.stdout, "[Frontend]", MAGENTA, stop_event),
            daemon=True,
        )
        t_front_err = threading.Thread(
            target=stream_logs,
            args=(frontend_proc.stderr, "[Frontend]", YELLOW, stop_event),
            daemon=True,
        )
        t_front_out.start()
        t_front_err.start()
        threads.extend([t_front_out, t_front_err])

        # Wait briefly for Streamlit to initialize
        frontend_url = f"http://localhost:{args.frontend_port}"
        wait_for_health(frontend_url, timeout=8.0)
        print(f"{GREEN}✅ Frontend UI is ready at {frontend_url}{RESET}")

    # Display status summary banner
    print(f"\n{BOLD}{GREEN}======================================================{RESET}")
    print(f"{BOLD}{GREEN}  🎉 AntiSlop Full-Stack Engine is Running!           {RESET}")
    print(f"{BOLD}{GREEN}======================================================{RESET}")
    if not args.backend_only:
        print(f"  🌐  {BOLD}Frontend Web UI:{RESET}     http://localhost:{args.frontend_port}")
    if not args.frontend_only:
        print(f"  ⚡  {BOLD}REST API Endpoint:{RESET}   http://{args.backend_host}:{args.backend_port}")
        print(f"  📖  {BOLD}OpenAPI Docs:{RESET}        http://{args.backend_host}:{args.backend_port}/docs")
    print(f"  🛑  {BOLD}Press Ctrl+C to stop both services{RESET}\n")

    # Automatically launch browser if requested
    if not args.backend_only and not args.no_browser:
        try:
            webbrowser.open(f"http://localhost:{args.frontend_port}")
        except Exception:
            pass

    # Keep supervisor running until a process exits or Ctrl+C is caught
    try:
        while True:
            time.sleep(0.5)
            if backend_proc and backend_proc.poll() is not None:
                print(f"{RED}Backend process exited unexpectedly (code {backend_proc.poll()}). Stopping...{RESET}")
                break
            if frontend_proc and frontend_proc.poll() is not None:
                print(f"{RED}Frontend process exited unexpectedly (code {frontend_proc.poll()}). Stopping...{RESET}")
                break
    except KeyboardInterrupt:
        pass
    finally:
        shutdown()

    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)

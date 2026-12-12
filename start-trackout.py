"""Start the personal Trackout server on Windows."""

import json
import msvcrt
import os
import shutil
import socket
import subprocess
import sys
import time
import venv
import webbrowser
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from pathlib import Path


PROJECT = Path(__file__).resolve().parent
VENV = PROJECT / ".venv"
HOST = "127.0.0.1"
PORT = 8787
LOCAL_AUTHORITY = f"localhost:{PORT}"
PAGES_ORIGIN = "https://dchz.github.io"
PAGES_URL = f"{PAGES_ORIGIN}/youtube-mp3/"


def server_status():
    try:
        with closing(HTTPConnection(HOST, PORT, timeout=1)) as connection:
            connection.request("GET", "/health")
            health = connection.getresponse()
            if health.status != 200 or json.loads(health.read(4096)) != {"status": "ok"}:
                return "other"

            connection.request("GET", "/")
            page = connection.getresponse()
            title = "<title>트랙아웃 · YouTube MP3 변환</title>".encode()
            if page.status != 200 or title not in page.read(16384):
                return "other"

            connection.request("GET", "/health", headers={"Host": LOCAL_AUTHORITY})
            local_health = connection.getresponse()
            if local_health.status != 200 or json.loads(local_health.read(4096)) != {"status": "ok"}:
                return "old"

            connection.request("OPTIONS", "/api/convert", headers={
                "Origin": PAGES_ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            })
            preflight = connection.getresponse()
            if preflight.status == 200 and preflight.getheader("Access-Control-Allow-Origin") == PAGES_ORIGIN:
                return "ready"
            return "old"
    except OSError:
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                probe.bind((HOST, PORT))
            except OSError:
                return "other"
        return "absent"
    except (HTTPException, ValueError):
        return "other"


def prepare_python():
    if sys.version_info < (3, 11):
        raise RuntimeError("Python 3.11 이상이 필요합니다.")

    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js 22 이상을 설치하고 PATH에 추가해 주세요.")
    version = subprocess.check_output([node, "--version"], text=True, timeout=5).strip()
    major = version.split(".", 1)[0].removeprefix("v")
    if not major.isdecimal() or int(major) < 22:
        raise RuntimeError("Node.js 22 이상이 필요합니다.")

    if not all(shutil.which(name) for name in ("ffmpeg", "ffprobe")):
        raise RuntimeError("FFmpeg와 FFprobe를 설치하고 PATH에 추가해 주세요.")

    python = VENV / "Scripts" / "python.exe"
    if not python.is_file():
        print("Python 가상 환경을 준비하고 있습니다.", flush=True)
        venv.create(VENV, with_pip=True)

    requirements = PROJECT / "backend" / "requirements.txt"
    installed = VENV / "trackout-requirements.txt"
    expected = requirements.read_bytes()
    if not installed.is_file() or installed.read_bytes() != expected:
        print("트랙아웃에 필요한 패키지를 설치하고 있습니다.", flush=True)
        subprocess.run([str(python), "-m", "pip", "install", "-r", str(requirements)], check=True)
        installed.write_bytes(expected)
    return python


def launch():
    status = server_status()
    if status == "ready":
        print(f"이미 실행 중인 트랙아웃을 엽니다. {PAGES_URL}")
        webbrowser.open(PAGES_URL)
        return 0
    if status == "old":
        raise RuntimeError(f"이전 트랙아웃이 포트 {PORT}에서 실행 중입니다. 해당 창에서 Ctrl+C로 종료한 뒤 다시 시작해 주세요.")
    if status == "other":
        raise RuntimeError(f"포트 {PORT}이 사용 중입니다. 해당 프로그램을 종료한 뒤 다시 시도해 주세요.")

    VENV.mkdir(exist_ok=True)
    with (VENV / "trackout-start.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise RuntimeError("다른 창에서 트랙아웃을 시작하고 있습니다.") from None

        python = prepare_python()
        command = [str(python), "-m", "uvicorn", "backend.app:app", "--host", HOST, "--port", str(PORT)]
        environment = {
            **os.environ,
            "ALLOWED_ORIGINS": PAGES_ORIGIN,
            "TRACKOUT_PERSONAL_MODE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        with subprocess.Popen(command, cwd=PROJECT, env=environment) as server:
            try:
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline and server.poll() is None:
                    if server_status() == "ready":
                        print(f"트랙아웃을 시작했습니다. {PAGES_URL}\n종료하려면 이 창에서 Ctrl+C를 누르세요.", flush=True)
                        webbrowser.open(PAGES_URL)
                        return server.wait()
                    time.sleep(0.25)
                raise RuntimeError("트랙아웃 서버를 시작하지 못했습니다. 위의 오류를 확인해 주세요.")
            finally:
                if server.poll() is None:
                    server.terminate()


if __name__ == "__main__":
    try:
        raise SystemExit(launch())
    except KeyboardInterrupt:
        raise SystemExit(0) from None
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        print(f"트랙아웃 시작 오류. {error}", file=sys.stderr)
        raise SystemExit(1) from None

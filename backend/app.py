import json
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool


def positive_setting(name: str, default: int) -> int:
    value = int(os.getenv(name, str(default)))
    if value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return value


MAX_DURATION_SECONDS = positive_setting("MAX_DURATION_SECONDS", 900)
MAX_CONCURRENT_JOBS = positive_setting("MAX_CONCURRENT_JOBS", 2)
CONVERSION_TIMEOUT_SECONDS = positive_setting("CONVERSION_TIMEOUT_SECONDS", 110)
DEFAULT_MP3_BITRATE = 192
MP3_BITRATES = (192, 256, 320)
PERSONAL_MODE = os.getenv("TRACKOUT_PERSONAL_MODE") == "1"
LOCAL_HOSTS = ("localhost", "127.0.0.1")
LOCAL_ORIGINS = tuple(f"http://{host}:8787" for host in LOCAL_HOSTS)
ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
if "*" in ALLOWED_ORIGINS:
    raise ValueError("ALLOWED_ORIGINS must list explicit origins")

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
VIDEO_ID = re.compile(r"[a-zA-Z0-9_-]{11}")
VIDEO_PATH = re.compile(r"/(?:shorts|live|embed)/([a-zA-Z0-9_-]{11})/?")
WINDOWS_RESERVED = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])", re.I)
INPUT_ERROR = "동영상 하나의 유튜브 링크를 입력해 주세요."
SOURCE_ERROR = "유튜브에서 오디오를 가져오지 못했어요. 영상이 공개 상태인지 확인해 주세요."
LIVE_ERROR = "진행 중이거나 예정된 라이브 영상은 변환할 수 없어요."
jobs = threading.BoundedSemaphore(MAX_CONCURRENT_JOBS)
logger = logging.getLogger("uvicorn.error")

api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
if PERSONAL_MODE:
    api.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)


def youtube_video_id(url: str) -> str:
    url = url.strip()
    if len(url) > 2048 or re.search(r"[\x00-\x20\x7f]", url):
        raise HTTPException(422, INPUT_ERROR)

    try:
        parts = urlsplit(url)
        query = parse_qs(parts.query, keep_blank_values=True, max_num_fields=50)
    except ValueError:
        raise HTTPException(422, INPUT_ERROR) from None

    host = parts.netloc.lower()
    video_id = ""
    if parts.scheme in {"http", "https"}:
        if host == "youtu.be":
            video_id = parts.path.removeprefix("/").removesuffix("/")
        elif host in YOUTUBE_HOSTS:
            if parts.path in {"/watch", "/watch/"}:
                values = query.get("v", [])
                video_id = values[0] if len(values) == 1 else ""
            elif match := VIDEO_PATH.fullmatch(parts.path):
                video_id = match.group(1)

    if not VIDEO_ID.fullmatch(video_id):
        raise HTTPException(422, INPUT_ERROR)
    return video_id


def mp3_filename(title: object, video_id: str) -> str:
    if not isinstance(title, str):
        return f"youtube-{video_id}.mp3"

    title = unicodedata.normalize("NFC", title)
    title = "".join(char for char in title if not unicodedata.category(char).startswith("C"))
    title = re.sub(r'[<>:"/\\|?*]+', " ", title)
    title = " ".join(title.split()).encode("utf-8")[:180].decode("utf-8", "ignore")
    title = title.strip(" .")
    if not title:
        return f"youtube-{video_id}.mp3"
    if WINDOWS_RESERVED.fullmatch(title.split(".", 1)[0]):
        title = f"{video_id} {title}"
    return f"{title}.mp3"


def terminate_process_tree(process: subprocess.Popen) -> None:
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=5,
            )
        except (OSError, subprocess.TimeoutExpired):
            logger.warning("Could not stop the entire conversion process tree")
        process.kill()
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait()


def convert_audio(video_id: str, destination: str, bitrate: int = DEFAULT_MP3_BITRATE) -> str:
    if not all(shutil.which(executable) for executable in ("ffmpeg", "ffprobe", "node")):
        raise HTTPException(503, "변환 서버에 FFmpeg 또는 Node.js가 준비되지 않았어요.")

    command = [
        sys.executable, "-I", "-X", "utf8", "-m", "yt_dlp",
        "--ignore-config", "--no-plugin-dirs", "--no-cache-dir", "--no-playlist", "--xff", "never",
        "--no-js-runtimes", "--js-runtimes", "node",
        "--socket-timeout", "12", "--retries", "1", "--extractor-retries", "1",
        "--color", "never", "--no-progress", "--no-simulate",
        "--print", "pre_process:%(.{title,duration,live_status})j",
        "--match-filters",
        f"duration > 0 & duration <= {MAX_DURATION_SECONDS} & live_status != is_live"
        " & live_status != is_upcoming & live_status != post_live",
        "--format", "bestaudio[protocol=https]/worst[protocol=https]",
        "--max-filesize", "64M", "--extract-audio", "--audio-format", "mp3",
        "--audio-quality", f"{bitrate}K", "--output", "audio.%(ext)s",
    ]
    if bitrate > DEFAULT_MP3_BITRATE:
        # High MP3 bitrates require an MPEG-1 sample rate, even for low-rate inputs.
        command.extend(["--postprocessor-args", "ExtractAudio+ffmpeg_o:-ar 48000"])
    command.extend(["--", f"https://www.youtube.com/watch?v={video_id}"])

    try:
        with subprocess.Popen(
            command,
            cwd=destination,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
            errors="replace",
            start_new_session=os.name != "nt",
        ) as process:
            try:
                output, errors = process.communicate(timeout=CONVERSION_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                terminate_process_tree(process)
                raise HTTPException(504, "변환 시간이 초과됐어요. 더 짧은 영상으로 다시 시도해 주세요.") from None
    except OSError:
        logger.exception("Could not start the conversion process")
        raise HTTPException(503, "변환 프로그램을 실행할 수 없어요.") from None

    try:
        metadata = json.loads(output)
        if not isinstance(metadata, dict):
            metadata = {}
    except ValueError:
        metadata = {}

    if metadata.get("live_status") in {"is_live", "is_upcoming", "post_live"}:
        raise HTTPException(422, LIVE_ERROR)
    duration = metadata.get("duration")
    if isinstance(duration, (int, float)) and duration > MAX_DURATION_SECONDS:
        raise HTTPException(422, f"{MAX_DURATION_SECONDS:,}초 이하의 영상만 변환할 수 있어요.")

    result = Path(destination) / "audio.mp3"
    if process.returncode != 0 or not result.is_file() or result.stat().st_size == 0:
        error = errors.lower().replace("’", "'")
        if "no module named yt_dlp" in error:
            raise HTTPException(503, "변환 서버에 yt-dlp가 준비되지 않았어요.")
        if "this live event will begin" in error or "this video is live" in error:
            raise HTTPException(422, LIVE_ERROR)
        if "confirm you're not a bot" in error:
            logger.warning("YouTube required bot verification for the conversion request")
            raise HTTPException(502, "유튜브가 변환 서버에 봇 확인을 요구해 오디오를 가져오지 못했어요.")
        if "http error 429" in error:
            logger.warning("YouTube returned HTTP 429 while retrieving audio")
            raise HTTPException(502, "유튜브가 요청량을 제한하고 있어요. 잠시 후 다시 시도해 주세요.")
        logger.warning("YouTube audio conversion failed (status %s)", process.returncode)
        raise HTTPException(502, SOURCE_ERROR)

    return mp3_filename(metadata.get("title"), video_id)


def finish_job(directory: tempfile.TemporaryDirectory | None) -> None:
    try:
        if directory is not None:
            directory.cleanup()
    finally:
        jobs.release()


class TemporaryDownload(FileResponse):
    def __init__(self, directory: tempfile.TemporaryDirectory, filename: str, bitrate: int) -> None:
        self.directory = directory
        super().__init__(
            Path(directory.name) / "audio.mp3",
            media_type="audio/mpeg",
            filename=filename,
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "X-MP3-Bitrate": str(bitrate),
            },
        )

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            finish_job(self.directory)


@api.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@api.post("/api/convert", response_class=FileResponse)
async def convert(request: Request) -> FileResponse:
    origin = request.headers.get("origin")
    if PERSONAL_MODE and origin and origin not in LOCAL_ORIGINS and origin not in ALLOWED_ORIGINS:
        raise HTTPException(403, "트랙아웃 페이지에서 이 PC의 변환 서버를 사용해 주세요.")
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(415, "요청은 JSON 형식이어야 해요.")

    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 4096:
            raise HTTPException(413, "유튜브 링크를 다시 확인해 주세요. 요청이 너무 길어요.")
        body.extend(chunk)
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        raise HTTPException(422, INPUT_ERROR) from None
    if not isinstance(data, dict) or not isinstance(data.get("url"), str):
        raise HTTPException(422, INPUT_ERROR)
    video_id = youtube_video_id(data["url"])
    bitrate = data.get("bitrate", DEFAULT_MP3_BITRATE)
    if type(bitrate) is not int or bitrate not in MP3_BITRATES:
        raise HTTPException(422, "MP3 음질은 192, 256, 320 kbps 중 하나로 선택해 주세요.")

    if not jobs.acquire(blocking=False):
        raise HTTPException(503, "다른 파일을 변환 중이에요. 잠시 후 다시 시도해 주세요.")

    directory = None
    try:
        directory = tempfile.TemporaryDirectory(prefix="youtube-mp3-")
        filename = await run_in_threadpool(convert_audio, video_id, directory.name, bitrate)
        return TemporaryDownload(directory, filename, bitrate)
    except BaseException:
        finish_job(directory)
        raise


@api.exception_handler(500)
async def server_error(_request: Request, _error: Exception) -> JSONResponse:
    return JSONResponse({"detail": "변환 서버에 오류가 발생했어요."}, status_code=500)


site = Path(__file__).resolve().parents[1] / "site"
if site.is_dir():
    api.mount("/", StaticFiles(directory=site, html=True), name="site")

app = CORSMiddleware(
    api,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["POST"],
    allow_headers=["Content-Type"],
    expose_headers=["Content-Disposition", "X-MP3-Bitrate"],
)

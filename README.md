# YouTube → MP3

유튜브 영상 링크를 입력하면 서버에서 오디오를 추출하고 MP3 파일을 내려받는 웹 앱입니다. 일반 동영상, Shorts, `youtu.be` 공유 링크를 지원합니다.

```text
GitHub Pages 화면  →  변환 API (FastAPI)  →  yt-dlp + FFmpeg
                   ←  MP3 다운로드       ←  임시 파일
```

다운로드와 변환이 허용된 영상에 사용하세요. 비공개 영상이나 로그인이 필요한 영상은 처리할 수 없습니다. [YouTube 이용약관](https://www.youtube.com/t/terms?gl=KR)

## 내 컴퓨터에서 실행

Python 3.11 이상과 Node.js 22 이상, FFmpeg와 FFprobe가 필요합니다. Node.js, FFmpeg, FFprobe는 `PATH`에서 찾을 수 있어야 합니다.

압축을 풀고 `youtube-mp3` 폴더에서 실행하세요. 아래 예시는 Windows PowerShell 기준입니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

[http://127.0.0.1:8000](http://127.0.0.1:8000/)에서 화면을 열고 변환할 수 있습니다. 상태 확인은 `/health`입니다.

Docker로도 같은 주소에서 실행할 수 있습니다.

```sh
docker build -t youtube-mp3 .
docker run --rm -p 127.0.0.1:8000:8000 youtube-mp3
```

## `github.io`에 배포

예시는 저장소 이름을 `youtube-mp3`로 정하고, 변환 API는 Render에 호스팅하는 경우입니다. 각 서비스가 제공하는 주소를 사용하면 됩니다.

1. GitHub에 저장소를 만들고 `youtube-mp3` 폴더 **안의 파일들**을 `main` 브랜치로 올립니다. `.github` 폴더도 포함합니다.
2. Render에서 **New → Web Service**를 선택하고 GitHub 저장소를 연결합니다. 언어는 **Docker**, Dockerfile은 저장소 루트의 `./Dockerfile`, Health Check Path는 `/health`로 설정합니다. 환경 변수 `ALLOWED_ORIGINS`에는 `https://<계정명>.github.io`를 넣습니다. 브라우저 Origin에는 `/youtube-mp3/` 같은 경로가 들어가지 않습니다. [Render Docker 가이드](https://render.com/docs/docker)
3. 서버 배포 후 Render의 `https://<서비스명>.onrender.com/health`에 접속해 상태를 확인합니다. GitHub 저장소의 **Settings → Secrets and variables → Actions → Variables**에서 `API_BASE`를 만들고 `https://<서비스명>.onrender.com`을 입력합니다. [GitHub Actions 변수 문서](https://docs.github.com/en/actions/learn-github-actions/variables)
4. **Settings → Pages → Source**를 **GitHub Actions**로 설정합니다. **Actions → Deploy to GitHub Pages → Run workflow**를 실행합니다. 배포가 끝나면 `https://<계정명>.github.io/youtube-mp3/`를 열고 짧은 영상 하나를 변환해 봅니다. [GitHub Pages 배포 문서](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)

`API_BASE`는 공개 주소입니다. 워크플로가 Pages에 올리는 `site/config.js`에 이 주소를 기록합니다. Docker 서버는 `PORT` 환경 변수를 따릅니다.

서버를 고를 때는 해당 서버에서 YouTube 접근이 가능한지 확인하세요. YouTube가 로그인 요구나 요청 제한을 적용하면 변환할 수 없습니다. Render 무료 인스턴스는 유휴 상태 후 첫 요청에서 기동 시간이 걸릴 수 있습니다. [yt-dlp YouTube 문서](https://github.com/yt-dlp/yt-dlp/wiki/Extractors) · [Render 무료 인스턴스 문서](https://render.com/docs/free)

## 기본 변환 설정

| 설정 | 기본값 |
| --- | --- |
| MP3 비트레이트 | 192 kbps |
| `MAX_DURATION_SECONDS` | 900초 (15분) |
| `MAX_CONCURRENT_JOBS` | 동시 2건 |
| `CONVERSION_TIMEOUT_SECONDS` | 110초 |

변환한 파일은 응답으로 전송한 뒤 서버에서 지웁니다. `ALLOWED_ORIGINS`는 Pages에서 변환 API를 호출할 수 있게 브라우저에 교차 출처 요청을 허용합니다.

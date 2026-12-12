# 트랙아웃

유튜브 공유 링크에서 오디오를 추출해 192·256·320 kbps MP3 파일로 저장합니다. 일반 영상, Shorts, 라이브 다시보기 링크를 지원합니다. 다운로드와 변환이 허용된 영상에 사용하세요. [YouTube 이용약관](https://www.youtube.com/t/terms?gl=KR)

## Windows에서 시작

1. ZIP을 풀고 `youtube-mp3` 폴더의 **`start-trackout.cmd`**를 더블클릭합니다. 이 PC의 변환 서버와 로컬 화면이 열립니다. 처음 실행할 때 필요한 Python 패키지를 설치합니다. Python 3.11 이상, Node.js 22 이상, FFmpeg와 FFprobe가 `PATH`에 있어야 합니다. [이 PC의 트랙아웃](http://localhost:8787/)
2. 열린 화면에서 유튜브 링크를 붙여넣고 **MP3 음질**을 고른 다음 **MP3로 변환**을 누릅니다. 기본값은 192 kbps입니다. 변환이 끝나면 MP3가 다운로드됩니다.
3. 브라우저에서 즐겨찾기로 열려면 [GitHub Pages 주소](https://dchz.github.io/youtube-mp3/)를 사용해도 됩니다. 이 주소로 열어도 MP3 변환은 이 PC에서 처리합니다. 처음 변환할 때 브라우저가 이 PC의 변환 서버에 연결할 권한을 요청하면 허용합니다. 연결에 실패하면 화면의 **이 PC에서 직접 열기**를 눌러 링크가 입력된 로컬 화면에서 변환할 수 있습니다. [Chrome 로컬 연결 안내](https://developer.chrome.com/docs/modern-web-guidance/guides/security/local-network-access)

사용하는 동안 시작 창을 열어 두세요. `Ctrl+C`로 종료할 수 있습니다. 변환 서버는 이 PC의 연결만 받습니다. 변환 파일은 다운로드 응답을 보낸 뒤 임시 폴더에서 삭제합니다.

## GitHub Pages 설정

`Settings → Pages → Source`에서 **GitHub Actions**를 선택하면 포함된 워크플로가 `site/`를 배포합니다. `site/config.js`는 `github.io`에서 실행할 때 이 PC의 변환 서버 주소를 선택합니다. 다른 계정에 배포하는 경우 `start-trackout.py`의 `PAGES_ORIGIN`에 그 계정의 `https://<계정명>.github.io`를 지정합니다. [GitHub Pages 배포 문서](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)

## 기본 변환 설정

| 설정 | 기본값 |
| --- | --- |
| MP3 비트레이트 | 192 kbps |
| `MAX_DURATION_SECONDS` | 900초 (15분) |
| `MAX_CONCURRENT_JOBS` | 동시 2건 |
| `CONVERSION_TIMEOUT_SECONDS` | 110초 |

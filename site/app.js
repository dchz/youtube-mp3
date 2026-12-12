const form = document.querySelector('#converter-form');
const urlInput = document.querySelector('#video-url');
const bitrateSelect = document.querySelector('#bitrate');
const pasteButton = document.querySelector('#paste-button');
const convertButton = document.querySelector('#convert-button');
const buttonLabel = document.querySelector('#button-label');
const statusMessage = document.querySelector('#status');
const errorMessage = document.querySelector('#error');
const localNote = document.querySelector('#local-note');
const localFallback = document.querySelector('#local-fallback');
const result = document.querySelector('#result');
const resultName = document.querySelector('#result-name');
const downloadLink = document.querySelector('#download-link');

const youtubeHosts = new Set(['youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com']);
const videoIdPattern = /^[a-zA-Z0-9_-]{11}$/;
const localOrigin = 'http://localhost:8787';
const loopbackApiOrigin = 'http://127.0.0.1:8787';
const apiBase = window.APP_CONFIG?.apiBase?.trim().replace(/\/+$/, '') ?? '';
const isLocalPage = location.origin === localOrigin || location.origin === loopbackApiOrigin;
const usesLocalApi = apiBase === loopbackApiOrigin && !isLocalPage;
let downloadUrl;

function getVideoId(value) {
  const address = value.trim();
  if (!address) return '';

  let url;
  try {
    url = new URL(address.includes('://') ? address : `https://${address}`);
  } catch {
    return '';
  }

  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.port) {
    return '';
  }

  const path = url.pathname.replace(/\/$/, '');
  let videoId;
  if (url.hostname === 'youtu.be') {
    videoId = path.slice(1);
  } else if (youtubeHosts.has(url.hostname)) {
    if (path === '/watch') {
      const videoIds = url.searchParams.getAll('v');
      if (videoIds.length === 1) [videoId] = videoIds;
    } else {
      videoId = /^\/(?:shorts|live|embed)\/([^/]+)$/.exec(path)?.[1];
    }
  }

  return videoIdPattern.test(videoId ?? '') ? videoId : '';
}

function getApiEndpoint() {
  if (apiBase) return `${apiBase}/api/convert`;
  if (location.hostname.endsWith('.github.io') || location.protocol === 'file:') return '';
  return '/api/convert';
}

function getWatchUrl(videoId) {
  return `https://www.youtube.com/watch?v=${videoId}`;
}

function setStatus(message, announceOnly = false) {
  statusMessage.toggleAttribute('data-announce-only', announceOnly);
  statusMessage.textContent = message;
}

function setPending(isPending) {
  urlInput.readOnly = isPending;
  if (bitrateSelect) bitrateSelect.disabled = isPending;
  pasteButton.disabled = isPending;
  convertButton.disabled = isPending;
  convertButton.toggleAttribute('data-loading', isPending);
  buttonLabel.textContent = isPending ? '변환 중' : 'MP3로 변환';
}

function clearResult() {
  if (downloadUrl) {
    URL.revokeObjectURL(downloadUrl);
    downloadUrl = undefined;
  }
  result.hidden = true;
  downloadLink.removeAttribute('href');
}

function resetFeedback() {
  urlInput.removeAttribute('aria-invalid');
  urlInput.setAttribute('aria-describedby', 'url-hint');
  errorMessage.textContent = '';
  localFallback.hidden = true;
  localFallback.removeAttribute('href');
  setStatus('');
  clearResult();
}

async function getErrorMessage(response) {
  const error = await response.json().catch(() => null);
  if (typeof error?.detail === 'string' && error.detail.trim()) return error.detail;

  switch (response.status) {
    case 422: return '이 링크에 있는 영상을 변환할 수 없어요. 다른 영상 링크를 확인해 주세요.';
    case 429:
    case 503: return '변환 서버가 바빠요. 잠시 후 다시 시도해 주세요.';
    case 504: return '변환 시간이 초과됐어요. 더 짧은 영상으로 시도해 주세요.';
    default: return '오디오를 가져오지 못했어요. 링크를 확인하고 다시 시도해 주세요.';
  }
}

function getFileName(disposition, videoId) {
  const fallback = `youtube-${videoId}.mp3`;
  const encoded = /filename\*=UTF-8'[^']*'([^;]+)/i.exec(disposition)?.[1];
  const plain = /filename\s*=\s*(?:"([^"]+)"|([^;]+))/i.exec(disposition);
  let name = plain?.[1] ?? plain?.[2] ?? fallback;

  if (encoded) {
    try {
      name = decodeURIComponent(encoded.trim());
    } catch {
      name = fallback;
    }
  }

  const safeName = name.replace(/[<>:"/\\|?*\x00-\x1f]/g, '_').trim();
  return /\.mp3$/i.test(safeName) ? safeName : fallback;
}

urlInput.addEventListener('input', resetFeedback);
bitrateSelect?.addEventListener('change', resetFeedback);

if (usesLocalApi) localNote.hidden = false;

if (isLocalPage) {
  const params = new URLSearchParams(location.search);
  const videoId = params.get('video') ?? '';
  if (videoIdPattern.test(videoId)) {
    urlInput.value = getWatchUrl(videoId);
    const bitrate = params.get('bitrate');
    if (bitrateSelect && Array.from(bitrateSelect.options).some(option => option.value === bitrate)) {
      bitrateSelect.value = bitrate;
    }
  }
}

if (navigator.clipboard?.readText) {
  pasteButton.hidden = false;
  pasteButton.addEventListener('click', async () => {
    try {
      const value = (await navigator.clipboard.readText()).trim();
      if (convertButton.disabled) return;
      if (value) {
        urlInput.value = value.slice(0, urlInput.maxLength);
        resetFeedback();
      } else {
        setStatus('클립보드에서 링크를 찾지 못했어요.');
      }
    } catch {
      setStatus('입력칸에 링크를 직접 붙여넣어 주세요.');
    }
    urlInput.focus();
  });
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (convertButton.disabled) return;
  resetFeedback();

  const videoId = getVideoId(urlInput.value);
  if (!videoId) {
    errorMessage.textContent = urlInput.value.trim()
      ? 'YouTube 동영상 링크를 확인해 주세요.'
      : '변환할 YouTube 동영상 링크를 넣어 주세요.';
    urlInput.setAttribute('aria-invalid', 'true');
    urlInput.setAttribute('aria-describedby', 'url-hint error');
    urlInput.focus();
    return;
  }

  const endpoint = getApiEndpoint();
  if (!endpoint) {
    errorMessage.textContent = '변환 서버가 아직 연결되지 않았어요.';
    return;
  }

  const bitrate = Number(bitrateSelect?.value ?? 192);
  setPending(true);
  setStatus('오디오를 가져와 변환하고 있어요. 영상 길이에 따라 시간이 걸릴 수 있어요.');

  try {
    const response = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: getWatchUrl(videoId), bitrate }),
      ...(usesLocalApi && { targetAddressSpace: 'loopback', redirect: 'error' }),
    });

    if (!response.ok) {
      errorMessage.textContent = await getErrorMessage(response);
      return;
    }

    if (!/^audio\/mpeg(?:\s*;|$)/i.test(response.headers.get('Content-Type') ?? '')) {
      errorMessage.textContent = '변환 서버에서 MP3 파일을 받지 못했어요.';
      return;
    }

    const resultBitrate = response.headers.get('X-MP3-Bitrate') ?? '192';
    if (resultBitrate !== String(bitrate)) {
      await response.body?.cancel().catch(() => {});
      errorMessage.textContent = '지금 실행 중인 서버가 이 음질을 지원하지 않아요. 최신 트랙아웃으로 다시 실행해 주세요.';
      return;
    }

    const file = await response.blob();
    if (!file.size) {
      errorMessage.textContent = '변환된 MP3 파일이 비어 있어요.';
      return;
    }

    const name = getFileName(response.headers.get('Content-Disposition') ?? '', videoId);
    downloadUrl = URL.createObjectURL(file);
    downloadLink.href = downloadUrl;
    downloadLink.download = name;
    resultName.textContent = name;
    result.hidden = false;
    setStatus('MP3 변환을 완료했어요. 다운로드할 수 있어요.', true);
    downloadLink.click();
  } catch {
    if (usesLocalApi) {
      errorMessage.textContent = '이 PC의 변환 서버에 연결하지 못했어요. 트랙아웃을 실행하고 브라우저에서 PC 연결 권한을 허용해 주세요.';
      const fallbackUrl = new URL('/', localOrigin);
      fallbackUrl.searchParams.set('video', videoId);
      fallbackUrl.searchParams.set('bitrate', String(bitrate));
      localFallback.href = fallbackUrl.href;
      localFallback.hidden = false;
    } else {
      errorMessage.textContent = '변환 서버와 연결이 끊겼어요. 잠시 후 다시 시도해 주세요.';
    }
  } finally {
    setPending(false);
    if (result.hidden) setStatus('');
  }
});

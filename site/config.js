window.APP_CONFIG = {
  apiBase: location.protocol === 'https:' && location.hostname.endsWith('.github.io')
    ? 'http://127.0.0.1:8787'
    : '',
};

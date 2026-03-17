"""B站HTTP客户端封装"""

import logging
import time

import requests

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Referer': 'https://www.bilibili.com/',
}

# 请求间隔（秒），避免被风控
REQUEST_INTERVAL = 0.5


class BiliClient:
    def __init__(self, sessdata: str):
        self.sessdata = sessdata
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        if sessdata:
            self.session.cookies.set('SESSDATA', sessdata, domain='.bilibili.com')
        self._last_request_time = 0.0

    def get(self, url: str, params: dict | None = None) -> dict:
        """发送GET请求，返回JSON响应。自动限速和重试。"""
        self._rate_limit()
        for attempt in range(3):
            try:
                resp = self.session.get(url, params=params, timeout=15)
                resp.raise_for_status()
                data = resp.json()
                if data.get('code') != 0:
                    logger.warning("API error: %s %s -> code=%s msg=%s",
                                   url, params, data.get('code'), data.get('message'))
                return data
            except requests.RequestException as e:
                logger.warning("Request failed (attempt %d/3): %s", attempt + 1, e)
                if attempt < 2:
                    time.sleep(2 ** attempt)
                else:
                    raise
        return {}

    def _rate_limit(self):
        elapsed = time.time() - self._last_request_time
        if elapsed < REQUEST_INTERVAL:
            time.sleep(REQUEST_INTERVAL - elapsed)
        self._last_request_time = time.time()

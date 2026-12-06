"""
Lightweight, zero-dependency HTTP client wrapper around Python's urllib.request.
Provides a requests-compatible interface:
- requests.get(url, headers=..., timeout=...)
- requests.post(url, json=..., data=..., headers=..., stream=..., timeout=...)
- requests.request(method, url, ...)
- Response object with:
    - .status_code
    - .text
    - .content
    - .headers
    - .json()
    - .raise_for_status()
    - .iter_lines(chunk_size=..., decode_unicode=...)
    - .iter_content(chunk_size=...)

Ensures Octopussy runs seamlessly on standard Python without requiring the external `requests` package.
"""

import json
import urllib.request
import urllib.parse
import urllib.error
from typing import Optional, Dict, Any, Iterator, Union

class HTTPError(Exception):
    """Exception raised by raise_for_status."""
    def __init__(self, message: str, status_code: int, response: "SimpleResponse"):
        super().__init__(message)
        self.status_code = status_code
        self.response = response

class SimpleResponse:
    """Requests-compatible Response object backed by in-memory bytes or stream."""
    def __init__(self, status_code: int, content: bytes, headers: Optional[Dict[str, str]] = None, raw_stream: Optional[Any] = None):
        self.status_code = status_code
        self.content = content
        self.headers = headers or {}
        self._raw_stream = raw_stream

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return json.loads(self.text)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise HTTPError(
                f"HTTP {self.status_code} Error: {self.text[:300]}",
                status_code=self.status_code,
                response=self
            )

    def iter_lines(self, chunk_size: int = 512, decode_unicode: bool = False, delimiter: Optional[Union[str, bytes]] = None) -> Iterator[Union[str, bytes]]:
        """Yield lines from HTTP response (streamed or buffered), supporting SSE and JSON lines."""
        if self._raw_stream is not None:
            try:
                for line in self._raw_stream:
                    line = line.rstrip(b"\r\n")
                    if decode_unicode:
                        yield line.decode("utf-8", errors="replace")
                    else:
                        yield line
            finally:
                try:
                    self._raw_stream.close()
                except Exception:
                    pass
        else:
            lines = self.content.splitlines()
            for line in lines:
                if decode_unicode:
                    yield line.decode("utf-8", errors="replace")
                else:
                    yield line

    def iter_content(self, chunk_size: int = 1024, decode_unicode: bool = False) -> Iterator[Union[str, bytes]]:
        """Yield chunks of response content."""
        if self._raw_stream is not None:
            try:
                while True:
                    chunk = self._raw_stream.read(chunk_size)
                    if not chunk:
                        break
                    if decode_unicode:
                        yield chunk.decode("utf-8", errors="replace")
                    else:
                        yield chunk
            finally:
                try:
                    self._raw_stream.close()
                except Exception:
                    pass
        else:
            for i in range(0, len(self.content), chunk_size):
                chunk = self.content[i:i + chunk_size]
                if decode_unicode:
                    yield chunk.decode("utf-8", errors="replace")
                else:
                    yield chunk

def request(method: str, url: str, json_data: Optional[Any] = None, data: Optional[Any] = None,
            headers: Optional[Dict[str, str]] = None, stream: bool = False, timeout: float = 30.0) -> SimpleResponse:
    """Execute an HTTP request using urllib.request."""
    hdrs = dict(headers or {})
    body = None

    if json_data is not None:
        body = json.dumps(json_data).encode("utf-8")
        has_content_type = any(k.lower() == "content-type" for k in hdrs)
        if not has_content_type:
            hdrs["Content-Type"] = "application/json"
    elif data is not None:
        if isinstance(data, str):
            body = data.encode("utf-8")
        elif isinstance(data, bytes):
            body = data
        elif isinstance(data, dict):
            body = urllib.parse.urlencode(data).encode("utf-8")
            has_content_type = any(k.lower() == "content-type" for k in hdrs)
            if not has_content_type:
                hdrs["Content-Type"] = "application/x-www-form-urlencoded"

    req = urllib.request.Request(url, data=body, headers=hdrs, method=method.upper())

    try:
        raw_res = urllib.request.urlopen(req, timeout=timeout)
        if stream:
            status_code = getattr(raw_res, "status", getattr(raw_res, "code", 200))
            resp_headers = dict(raw_res.headers) if hasattr(raw_res, "headers") else {}
            return SimpleResponse(status_code, b"", resp_headers, raw_stream=raw_res)
        else:
            with raw_res as resp:
                status_code = getattr(resp, "status", getattr(resp, "code", 200))
                resp_headers = dict(resp.headers) if hasattr(resp, "headers") else {}
                content = resp.read()
                return SimpleResponse(status_code, content, resp_headers)
    except urllib.error.HTTPError as e:
        err_content = e.read() if hasattr(e, "read") else b""
        err_headers = dict(e.headers) if hasattr(e, "headers") else {}
        return SimpleResponse(e.code, err_content, err_headers)
    except Exception as e:
        raise ConnectionError(f"HTTP request to {url} failed: {e}") from e

def get(url: str, headers: Optional[Dict[str, str]] = None, stream: bool = False, timeout: float = 30.0) -> SimpleResponse:
    return request("GET", url, headers=headers, stream=stream, timeout=timeout)

def post(url: str, json: Optional[Any] = None, data: Optional[Any] = None,
         headers: Optional[Dict[str, str]] = None, stream: bool = False, timeout: float = 30.0) -> SimpleResponse:
    return request("POST", url, json_data=json, data=data, headers=headers, stream=stream, timeout=timeout)

def put(url: str, json: Optional[Any] = None, data: Optional[Any] = None,
        headers: Optional[Dict[str, str]] = None, stream: bool = False, timeout: float = 30.0) -> SimpleResponse:
    return request("PUT", url, json_data=json, data=data, headers=headers, stream=stream, timeout=timeout)

def delete(url: str, headers: Optional[Dict[str, str]] = None, timeout: float = 30.0) -> SimpleResponse:
    return request("DELETE", url, headers=headers, timeout=timeout)

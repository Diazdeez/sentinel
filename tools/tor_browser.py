import base64
import ipaddress
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

import requests
from bs4 import BeautifulSoup


class TorBrowserError(RuntimeError):
    pass


_tor_start_lock = threading.Lock()


class TorBrowser:
    SEARCH_URL = "https://api.search.brave.com/res/v1/web/search"
    DUCKDUCKGO_SEARCH_URL = "https://html.duckduckgo.com/html/"
    SEARCH_API_KEY_ENV = "ADVANCEDAI_BRAVE_API_KEY"
    MAX_PAGE_BYTES = 2 * 1024 * 1024
    PROXY_START_TIMEOUT = 30

    def __init__(self, port=None, session=None):
        self.port = int(port or os.environ.get("ADVANCEDAI_TOR_PORT", "9150"))
        self.session = session or requests.Session()
        self.proxies = {
            "http": f"socks5h://127.0.0.1:{self.port}",
            "https": f"socks5h://127.0.0.1:{self.port}",
        }
        self._tor_process = None
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
            )
        })

    def _proxy_is_available(self):
        try:
            with socket.create_connection(("127.0.0.1", self.port), timeout=1):
                return True
        except OSError:
            return False

    @staticmethod
    def _find_tor_executable():
        configured_path = os.environ.get("ADVANCEDAI_TOR_EXECUTABLE", "").strip()
        if configured_path:
            executable = Path(configured_path).expanduser()
            if executable.is_file():
                return executable
            raise TorBrowserError(
                "ADVANCEDAI_TOR_EXECUTABLE does not point to a Tor executable."
            )

        executable = shutil.which("tor")
        if executable:
            return Path(executable)

        roots = [Path.home() / "Downloads" / "Tor Browser"]
        for variable in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
            directory = os.environ.get(variable)
            if directory:
                roots.append(Path(directory) / "Tor Browser")
        for root in roots:
            executable = root / "Browser" / "TorBrowser" / "Tor" / "tor.exe"
            if executable.is_file():
                return executable

        raise TorBrowserError(
            "Tor is not running and tor.exe could not be found. Install Tor "
            "Browser or set ADVANCEDAI_TOR_EXECUTABLE to the tor.exe path."
        )

    def _start_tor(self):
        executable = self._find_tor_executable()
        tor_directory = executable.parent
        browser_directory = tor_directory.parent.parent
        defaults_file = tor_directory / "torrc-defaults"

        local_app_data = os.environ.get("LOCALAPPDATA")
        data_root = (
            Path(local_app_data) if local_app_data
            else Path.home() / "AppData" / "Local"
        )
        data_directory = data_root / "AdvancedAI" / "tor" / str(self.port)
        data_directory.mkdir(parents=True, exist_ok=True)

        arguments = [str(executable)]
        if defaults_file.is_file():
            arguments.extend(["--defaults-torrc", str(defaults_file)])
        arguments.extend([
            "--SocksPort", f"127.0.0.1:{self.port}",
            "--DataDirectory", str(data_directory),
            "--Log", "notice stdout",
        ])
        for option, filename in (
            ("--GeoIPFile", "geoip"),
            ("--GeoIPv6File", "geoip6"),
        ):
            geoip_file = tor_directory / filename
            if geoip_file.is_file():
                arguments.extend([option, str(geoip_file)])

        creation_flags = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        )
        try:
            return subprocess.Popen(
                arguments,
                cwd=str(browser_directory if defaults_file.is_file() else tor_directory),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creation_flags,
            )
        except OSError as error:
            raise TorBrowserError(f"Could not start Tor in the background: {error}") from error

    def _check_proxy(self):
        if self._proxy_is_available():
            return

        with _tor_start_lock:
            if self._proxy_is_available():
                return

            self._tor_process = self._start_tor()
            deadline = time.monotonic() + self.PROXY_START_TIMEOUT
            while time.monotonic() < deadline:
                if self._proxy_is_available():
                    return
                if self._tor_process.poll() is not None:
                    raise TorBrowserError(
                        "Tor exited before its SOCKS proxy became available."
                    )
                time.sleep(0.25)

            raise TorBrowserError(
                f"Tor did not start its SOCKS proxy at 127.0.0.1:{self.port} "
                f"within {self.PROXY_START_TIMEOUT} seconds."
            )

    @staticmethod
    def _validate_url(url):
        parsed = urlparse(url.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("Only complete HTTP or HTTPS URLs can be fetched.")
        if parsed.username or parsed.password:
            raise ValueError("URLs containing user credentials are not allowed.")
        hostname = parsed.hostname.rstrip(".").casefold()
        if hostname == "localhost" or hostname.endswith(".localhost"):
            raise ValueError("Localhost URLs are not allowed.")
        try:
            address = ipaddress.ip_address(hostname)
        except ValueError:
            address = None
        if address and (
            address.is_private or address.is_loopback or address.is_link_local
            or address.is_reserved or address.is_unspecified
        ):
            raise ValueError("Private and local network addresses are not allowed.")
        return parsed.geturl()

    def search(self, query, limit=5, mode="tor"):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("A non-empty search query is required.")
        try:
            result_limit = int(limit)
        except (TypeError, ValueError) as error:
            raise ValueError("Search result limit must be a whole number.") from error
        if not 1 <= result_limit <= 10:
            raise ValueError("Search result limit must be between 1 and 10.")
        if mode not in {"regular", "tor"}:
            raise ValueError("Search mode must be 'regular' or 'tor'.")

        api_key = os.environ.get(self.SEARCH_API_KEY_ENV, "").strip()
        if mode == "tor":
            self._check_proxy()
        proxies = self.proxies if mode == "tor" else None
        if not api_key:
            return self._search_duckduckgo(
                query.strip(),
                result_limit,
                mode,
                proxies,
            )

        try:
            response = self.session.get(
                self.SEARCH_URL,
                params={"q": query.strip(), "count": result_limit},
                headers={
                    "Accept": "application/json",
                    "X-Subscription-Token": api_key,
                },
                proxies=proxies,
                timeout=(10, 30),
            )
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")
                message = (
                    f"Brave Search API rate-limited this request in {mode} "
                    "mode (HTTP 429). Wait before retrying."
                )
                if retry_after:
                    message += f" Retry-After: {retry_after}."
                raise TorBrowserError(message)
            if response.status_code in {401, 403}:
                raise TorBrowserError(
                    "Brave Search API denied the request "
                    f"(HTTP {response.status_code}). Check the API key, "
                    f"subscription, and network access in {mode} mode."
                )
            response.raise_for_status()
        except requests.RequestException as error:
            if mode == "tor":
                raise TorBrowserError(
                    "Brave Search failed through Tor. Check that Tor Browser "
                    "is connected; no direct connection was attempted. "
                    f"Details: {error}"
                ) from error
            raise TorBrowserError(
                f"Brave Search API request failed in regular mode: {error}"
            ) from error

        try:
            payload = response.json()
        except (requests.RequestException, ValueError) as error:
            raise TorBrowserError(
                f"Brave Search API returned invalid JSON: {error}"
            ) from error

        web_data = payload.get("web") if isinstance(payload, dict) else None
        web_results = web_data.get("results") if isinstance(web_data, dict) else None
        if not isinstance(web_results, list):
            raise TorBrowserError(
                "Brave Search API response did not contain a web results list."
            )

        results = []
        for item in web_results:
            if not isinstance(item, dict):
                continue
            title = item.get("title")
            href = item.get("url")
            if (
                not isinstance(title, str)
                or not title.strip()
                or not isinstance(href, str)
            ):
                continue
            try:
                href = self._validate_url(href)
            except ValueError:
                continue
            description = item.get("description", "")
            results.append({
                "title": title.strip(),
                "url": href,
                "snippet": description if isinstance(description, str) else "",
            })
            if len(results) >= result_limit:
                break
        return results

    def _search_duckduckgo(self, query, limit, mode, proxies):
        try:
            response = self.session.get(
                self.DUCKDUCKGO_SEARCH_URL,
                params={"q": query},
                headers={"Accept": "text/html"},
                proxies=proxies,
                timeout=(10, 30),
            )
            response.raise_for_status()
            document = response.content
            if len(document) > self.MAX_PAGE_BYTES:
                raise TorBrowserError("Search response exceeds the 2 MB text limit.")
            if isinstance(document, bytes):
                document = document.decode(
                    response.encoding or "utf-8",
                    errors="replace",
                )
        except requests.RequestException as error:
            return self._search_bing(query, limit, mode, proxies, error)
        finally:
            if "response" in locals():
                response.close()

        soup = BeautifulSoup(document, "html.parser")
        results = []
        for result in soup.select(".result"):
            link = result.select_one("a.result__a")
            if link is None:
                continue
            href = link.get("href", "")
            if not isinstance(href, str) or not href:
                continue
            href = urljoin(self.DUCKDUCKGO_SEARCH_URL, href)
            parsed = urlparse(href)
            if parsed.hostname and parsed.hostname.casefold().endswith("duckduckgo.com"):
                destination = parse_qs(parsed.query).get("uddg", [])
                if destination:
                    href = destination[0]
            try:
                href = self._validate_url(href)
            except ValueError:
                continue
            snippet_element = result.select_one(".result__snippet")
            results.append({
                "title": link.get_text(" ", strip=True),
                "url": href,
                "snippet": (
                    snippet_element.get_text(" ", strip=True)
                    if snippet_element is not None else ""
                ),
            })
            if len(results) >= limit:
                break
        if not results and soup.select_one("#links") is None:
            return self._search_bing(query, limit, mode, proxies)
        return results

    @staticmethod
    def _bing_destination(url):
        parsed = urlparse(url)
        if not parsed.hostname or not parsed.hostname.casefold().endswith("bing.com"):
            return url
        encoded = parse_qs(parsed.query).get("u", [])
        if not encoded or not encoded[0].startswith("a1"):
            return url
        value = encoded[0][2:]
        try:
            decoded = base64.urlsafe_b64decode(
                value + "=" * (-len(value) % 4)
            ).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return url
        return decoded if decoded.startswith(("http://", "https://")) else url

    def _search_bing(self, query, limit, mode, proxies, previous_error=None):
        try:
            response = self.session.get(
                "https://www.bing.com/search",
                params={"q": query},
                headers={"Accept": "text/html"},
                proxies=proxies,
                timeout=(10, 30),
            )
            response.raise_for_status()
            document = response.content
            if len(document) > self.MAX_PAGE_BYTES:
                raise TorBrowserError("Search response exceeds the 2 MB text limit.")
            if isinstance(document, bytes):
                document = document.decode(
                    response.encoding or "utf-8",
                    errors="replace",
                )
        except requests.RequestException as error:
            detail = (
                f"DuckDuckGo failed: {previous_error}; Bing failed: {error}"
                if previous_error else str(error)
            )
            if mode == "tor":
                raise TorBrowserError(
                    "Web search failed through Tor. Check that Tor Browser is "
                    "connected; no direct connection was attempted. "
                    f"Details: {detail}"
                ) from error
            raise TorBrowserError(
                f"Web search failed in regular mode: {detail}"
            ) from error
        finally:
            if "response" in locals():
                response.close()

        soup = BeautifulSoup(document, "html.parser")
        results = []
        for result in soup.select("li.b_algo"):
            link = result.select_one("h2 a")
            if link is None:
                continue
            href = link.get("href", "")
            if not isinstance(href, str) or not href:
                continue
            href = self._bing_destination(href)
            try:
                href = self._validate_url(href)
            except ValueError:
                continue
            snippet_element = result.select_one(".b_caption p")
            results.append({
                "title": link.get_text(" ", strip=True),
                "url": href,
                "snippet": (
                    snippet_element.get_text(" ", strip=True)
                    if snippet_element is not None else ""
                ),
            })
            if len(results) >= limit:
                break
        if not results and soup.select_one("#b_results") is None:
            raise TorBrowserError(
                f"Bing search returned an unexpected page in {mode} mode."
            )
        return results

    def fetch_text(self, url):
        current_url = self._validate_url(url)
        self._check_proxy()

        for _ in range(6):
            try:
                response = self.session.get(
                    current_url,
                    proxies=self.proxies,
                    timeout=(10, 30),
                    allow_redirects=False,
                    stream=True,
                )
            except requests.RequestException as error:
                raise TorBrowserError(
                    "Tor page request failed. Check that Tor Browser is "
                    "connected; no direct connection was attempted. "
                    f"Details: {error}"
                ) from error

            if response.is_redirect:
                location = response.headers.get("Location")
                response.close()
                if not location:
                    raise TorBrowserError("The page returned an invalid redirect.")
                current_url = self._validate_url(urljoin(current_url, location))
                continue

            try:
                response.raise_for_status()
                content_type = response.headers.get("Content-Type", "").casefold()
                if "text/html" not in content_type and "text/plain" not in content_type:
                    raise TorBrowserError(
                        f"Unsupported page content type: {content_type or 'unknown'}."
                    )

                chunks = []
                size = 0
                for chunk in response.iter_content(chunk_size=16_384):
                    if not chunk:
                        continue
                    size += len(chunk)
                    if size > self.MAX_PAGE_BYTES:
                        raise TorBrowserError("Page exceeds the 2 MB text limit.")
                    chunks.append(chunk)

                encoding = response.encoding or "utf-8"
                document = b"".join(chunks).decode(encoding, errors="replace")
            except requests.RequestException as error:
                raise TorBrowserError(f"Tor page request failed: {error}") from error
            finally:
                response.close()

            if "text/plain" in content_type:
                return document[:20_000]

            soup = BeautifulSoup(document, "html.parser")
            for element in soup(["script", "style", "noscript", "svg"]):
                element.decompose()
            return soup.get_text(" ", strip=True)[:20_000]

        raise TorBrowserError("The page exceeded the redirect limit.")

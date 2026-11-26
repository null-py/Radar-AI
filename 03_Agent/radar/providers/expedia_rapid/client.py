import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from ..base import ProviderError
from ...source import finite_number, unique_fields

HOSTS = {"test.ean.com", "api.ean.com"}
AVAILABILITY = "/v2/cars/availability"
DETAIL_PATH = re.compile(r"/v2/cars/([A-Za-z0-9_~-]{1,2048})/details")
MAX_BODY = 4_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ProviderError("rapid_redirect_blocked", stop=True)


class RapidClient:
    def __init__(self, host, token, opener=None):
        if host not in HOSTS or not isinstance(token, str) or not re.fullmatch(r"[!-~]{1,8192}", token):
            raise ProviderError("rapid_configuration_missing", stop=True)
        self.origin = "https://" + host
        self.host = host
        self.token = token
        self.opener = opener or build_opener(ProxyHandler({}), NoRedirect())

    def availability(self, params, timeout):
        return self.get(self.origin + AVAILABILITY + "?" + urlencode(params), timeout)

    def detail_url(self, link, expected_id):
        if not isinstance(link, dict) or link.get("method") != "GET":
            raise ProviderError("rapid_detail_method_blocked", stop=True)
        href = link.get("href")
        if not isinstance(href, str) or not href.startswith(("https://", "/v2/")):
            raise ProviderError("rapid_detail_link_blocked", stop=True)
        url = urljoin(self.origin, href)
        parsed = self.allowed_url(url)
        match = DETAIL_PATH.fullmatch(parsed.path)
        if not match or match[1] != expected_id:
            raise ProviderError("rapid_detail_identity_changed", stop=True)
        try:
            query = parse_qsl(parsed.query, max_num_fields=2, strict_parsing=True)
        except ValueError:
            raise ProviderError("rapid_detail_link_blocked", stop=True) from None
        if len(query) != 1 or query[0][0] != "token" or not query[0][1]:
            raise ProviderError("rapid_detail_link_blocked", stop=True)
        return url

    def allowed_url(self, url):
        try:
            parsed = urlsplit(url)
        except ValueError:
            raise ProviderError("rapid_destination_blocked", stop=True) from None
        if (parsed.scheme != "https" or parsed.netloc != self.host or parsed.fragment
                or any(char.isspace() or ord(char) < 32 for char in url)
                or (parsed.path != AVAILABILITY and not DETAIL_PATH.fullmatch(parsed.path))):
            raise ProviderError("rapid_destination_blocked", stop=True)
        return parsed

    def get(self, url, timeout):
        self.allowed_url(url)
        req = Request(url, method="GET", headers={
            "Authorization": "Bearer " + self.token, "Accept": "application/json",
            "User-Agent": "RadarAI/0.2.0",
        })
        try:
            with self.opener.open(req, timeout=timeout) as response:
                content = response.read(MAX_BODY + 1)
            if len(content) > MAX_BODY:
                raise ProviderError("rapid_response_too_large", stop=True)
            return json.loads(content, parse_float=finite_number, parse_constant=finite_number,
                              object_pairs_hook=unique_fields)
        except HTTPError as exc:
            code = exc.code
            exc.close()
            raise ProviderError(f"rapid_http_{code}", stop=code in (401, 403, 429)) from None
        except (URLError, OSError):
            raise ProviderError("rapid_connection_failed") from None
        except ProviderError:
            raise
        except (ValueError, RecursionError):
            raise ProviderError("rapid_invalid_json") from None

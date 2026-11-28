import unittest
from unittest.mock import patch
from urllib.request import Request

from sara.core.safe_http import PublicRedirectHandler, validate_public_http_url


class SafeHttpTests(unittest.TestCase):
    def test_rejects_non_http_and_credentials(self):
        for url in ("file:///etc/passwd", "ftp://example.com/a", "https://user:pass@example.com"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_public_http_url(url)

    def test_rejects_localhost_without_dns(self):
        with self.assertRaisesRegex(ValueError, "میزبان محلی"):
            validate_public_http_url("http://localhost/admin")

    def test_rejects_private_dns_answer(self):
        record = (None, None, None, None, ("10.0.0.5", 443))
        with patch("sara.core.safe_http.socket.getaddrinfo", return_value=[record]):
            with self.assertRaisesRegex(ValueError, "خصوصی"):
                validate_public_http_url("https://example.test/private")

    def test_rejects_mixed_public_and_private_dns_answers(self):
        records = [
            (None, None, None, None, ("93.184.216.34", 443)),
            (None, None, None, None, ("192.168.1.10", 443)),
        ]
        with patch("sara.core.safe_http.socket.getaddrinfo", return_value=records):
            with self.assertRaisesRegex(ValueError, "خصوصی"):
                validate_public_http_url("https://mixed.example/")

    def test_redirect_to_private_address_rejected(self):
        handler = PublicRedirectHandler("https://public.example/start")
        request = Request("https://public.example/start")
        with self.assertRaises(ValueError):
            handler.redirect_request(request, None, 302, "Found", {}, "http://127.0.0.1/admin")

    @patch("sara.core.safe_http.validate_public_http_url", side_effect=lambda value: value)
    def test_cross_host_redirect_rejected_by_default(self, _):
        handler = PublicRedirectHandler("https://public.example/start")
        request = Request("https://public.example/start")
        with self.assertRaisesRegex(ValueError, "تغییر میزبان"):
            handler.redirect_request(request, None, 302, "Found", {}, "https://other.example/path")

    @patch("sara.core.safe_http.validate_public_http_url", side_effect=lambda value: value)
    def test_same_host_redirect_allowed_after_validation(self, _):
        handler = PublicRedirectHandler("https://public.example/start")
        request = Request("https://public.example/start")
        redirected = handler.redirect_request(request, None, 302, "Found", {}, "/next")
        self.assertEqual(redirected.full_url, "https://public.example/next")

    def test_rejects_nonstandard_ports(self):
        for url in ("http://example.test:8080/", "https://example.test:8443/", "https://example.test:80/"):
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, "پورت استاندارد"):
                validate_public_http_url(url)

    def test_rejects_scoped_ip_literal(self):
        with self.assertRaisesRegex(ValueError, "شناسه ناحیه"):
            validate_public_http_url("http://[fe80::1%25eth0]/")

    @patch("sara.core.safe_http.validate_public_http_url", side_effect=lambda value: value)
    def test_redirect_limit_is_enforced(self, _):
        handler = PublicRedirectHandler("https://public.example/start", max_redirects=1)
        first = Request("https://public.example/start")
        handler.redirect_request(first, None, 302, "Found", {}, "/one")
        second = Request("https://public.example/one")
        with self.assertRaisesRegex(ValueError, "تعداد redirect"):
            handler.redirect_request(second, None, 302, "Found", {}, "/two")


if __name__ == "__main__":
    unittest.main()

import unittest
from sara.core.research import WebResearch


class WebResearchSecurityTests(unittest.TestCase):
    def setUp(self):
        self.research = WebResearch(timeout=1)

    def test_extract_rejects_loopback_before_network_access(self):
        with self.assertRaises(ValueError):
            self.research.extract("http://127.0.0.1:8000/admin")

    def test_extract_rejects_non_http_scheme(self):
        with self.assertRaises(ValueError):
            self.research.extract("file:///etc/passwd")


if __name__ == "__main__":
    unittest.main()

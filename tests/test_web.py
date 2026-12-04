import unittest
from urllib.parse import parse_qs, urlsplit

from vault_web import browser_input_url


class BrowserInputTests(unittest.TestCase):
    def test_search_preserves_accents_and_reserved_characters(self):
        for text in (' restauração + backup & nuvem ', 'site:github.com', 'o que é um backup? #dica'):
            with self.subTest(text=text):
                url = urlsplit(browser_input_url(text).toString())
                self.assertEqual(url.hostname, 'www.google.com')
                self.assertEqual(url.path, '/search')
                self.assertEqual(parse_qs(url.query), {'q': [text.strip()]})
                self.assertEqual(url.fragment, '')

    def test_addresses_open_as_https(self):
        self.assertEqual(browser_input_url('github.com/openai?tab=repositories').toString(),
                         'https://github.com/openai?tab=repositories')
        self.assertEqual(browser_input_url('https://example.com/').host(), 'example.com')

    def test_local_paths_and_unsupported_schemes_are_rejected(self):
        for text in ('file:///C:/Users/sample.txt', r'C:\Users\sample.txt', r'\\server\share',
                     'javascript:alert(1)', 'http://example.com', 'https://user:password@example.com'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                browser_input_url(text)

    def test_blank_input_does_not_navigate(self):
        self.assertTrue(browser_input_url('   ').isEmpty())

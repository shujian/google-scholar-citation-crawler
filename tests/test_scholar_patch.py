import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.conftest import (
    FetcherTestCase, RunLogDebugCase, scholarly_mod, _DummyNav, _DummyIterator,
    patch, StringIO, json, tempfile,
)
import time
import types
import unittest
from code import scholar_citation
from code.scholarly_session import (  # noqa: E402
    citation_page_module, citation_page_progress,
)

class ScholarPatchAndIdentityTests(FetcherTestCase):
    def test_curl_save_path_defaults_to_output_dir(self):
        """The fixture redirects the save path; the real default must stay output_dir/curl.txt."""
        with tempfile.TemporaryDirectory() as d:
            fetcher = scholar_citation.PaperCitationFetcher("test-author", output_dir=d)
            self.assertEqual(fetcher._curl_save_path, os.path.join(d, "curl.txt"))

    def test_solving_a_captcha_resets_the_mandatory_break_counter(self):
        """解完验证码之后长休计时清零。

        长休判据是"**引用列表页**够了没"（`citation_page_count >= next_break_at`）。人工解验证码
        本身就是一次不短的中断，但计数器不动 → 解完常常紧接着又撞一次 3–6 分钟长休 ✗。
        `reset_break_counter()` 把窗口推到"当前页数 + 一个完整窗口" ✓，与会话刷新无关 ✓。
        """
        from code.scholarly_session import SessionContext, reset_break_counter
        from code import config as CFG

        ctx = SessionContext(author_id="X")
        ctx.citation_page_count = 20
        ctx.total_page_count = 500        # 请求数不能参与这个判据
        ctx.next_break_at = 22            # 再走两页就该长休了（解验证码前就快到了）
        ctx.next_refresh_at = 15
        reset_break_counter(ctx)
        self.assertGreaterEqual(ctx.next_break_at,
                                20 + CFG.MANDATORY_BREAK_EVERY_MIN)
        self.assertLessEqual(ctx.next_break_at,
                             20 + CFG.MANDATORY_BREAK_EVERY_MAX)
        self.assertEqual(ctx.next_refresh_at, 15,
                         "只清长休计数，会话刷新的计时不动 ✓")

    def test_a_successful_captcha_resets_the_break_counter(self):
        """接线：`_try_interactive_captcha()` 成功后调用 `reset_break_counter()` ✓。"""
        from code.scholarly_session import SessionContext

        ctx = SessionContext(author_id="X")
        ctx.citation_page_count = 30      # 长休按引用列表页计数
        ctx.next_break_at = 31
        self.fetcher._session_ctx = ctx
        self.fetcher._captcha_solved_count = 0
        with patch("code.scholar_citation._int_try_interactive_captcha", return_value=True):
            # 夹具把实例上的 `_try_interactive_captcha` 换成了恒 False 的桩 ✗ ——
            # 这里显式走**类方法**，测的是真实实现 ✓。
            ok = type(self.fetcher)._try_interactive_captcha(self.fetcher, "u")
        self.assertTrue(ok)
        self.assertEqual(self.fetcher._captcha_solved_count, 1)
        self.assertGreater(ctx.next_break_at, 31, "成功后窗口必须往后推 ✓")

    def test_patch_scholarly_logs_request_url_before_page_fetch(self):
        nav = scholarly_mod.scholarly._Scholarly__nav
        seen_requests = []

        def fake_get_page(pagerequest, premium=False):
            seen_requests.append((pagerequest, premium))
            return {"ok": True}

        nav._get_page = fake_get_page
        self.fetcher._patch_scholarly()

        with patch("sys.stdout", new_callable=StringIO) as fake_stdout:
            result = nav._get_page("/scholar?start=10&cites=123", premium=False)

        output = fake_stdout.getvalue()
        self.assertEqual(result, {"ok": True})
        self.assertEqual(seen_requests, [("/scholar?start=10&cites=123", False)])
        self.assertIn("Request URL: https://scholar.google.com/scholar?start=10&cites=123", output)
        # referer equals last_scholar_url (natural navigation) → not shown
        self.assertNotIn("referer:", output)

    def test_fetch_basics_logs_profile_request_url(self):
        author_fetcher = scholar_citation.AuthorProfileFetcher("test-author", output_dir=".", delay_scale=0)
        search_calls = []
        fill_calls = []

        def fake_search(author_id):
            search_calls.append(author_id)
            return {"scholar_id": author_id}

        def fake_fill(author, sections=None):
            fill_calls.append(tuple(sections or []))
            nav = scholarly_mod.scholarly._Scholarly__nav
            nav._get_page(f"/citations?user={author['scholar_id']}&hl=en")
            return {
                "name": "Author",
                "affiliation": "Aff",
                "citedby": 12,
                "cites_per_year": {2026: 3},
                "hindex": 4,
                "i10index": 2,
            }

        nav = scholarly_mod.scholarly._Scholarly__nav
        nav._session1.headers['referer'] = "https://scholar.google.com/"
        nav._session2.headers['referer'] = "https://scholar.google.com/"
        nav._get_page = lambda pagerequest, premium=False: None

        with patch.object(scholar_citation.scholarly, "search_author_id", side_effect=fake_search), \
             patch.object(scholar_citation.scholarly, "fill", side_effect=fake_fill), \
             patch("code.scholar_citation.rand_delay", return_value=0), \
             patch("code.scholar_citation.time.sleep", return_value=None), \
             patch("sys.stdout", new_callable=StringIO) as fake_stdout:
            paper_fetcher = scholar_citation.PaperCitationFetcher("test-author", output_dir=".")
            paper_fetcher._delay_scale = 0
            paper_fetcher._patch_scholarly()
            basics, fetched = author_fetcher.fetch_basics()

        output = fake_stdout.getvalue()
        self.assertTrue(fetched)
        self.assertEqual(basics["name"], "Author")
        # search_author_id is no longer called; stub is constructed locally
        self.assertEqual(search_calls, [])
        self.assertEqual(fill_calls, [("basics", "indices", "counts")])
        self.assertIn("Request URL: https://scholar.google.com/citations?user=test-author&hl=en", output)

    def test_extract_citation_info_keeps_cites_id_and_fallback_year(self):
        info = self.fetcher._extract_citation_info(
            {
                "bib": {"title": "Paper", "author": ["A", "B"], "venue": "Venue", "pub_year": "N/A"},
                "pub_url": "https://example.com/cite",
                "cites_id": ["123", "456"],
            },
            fallback_year=2025,
        )

        self.assertEqual(info["title"], "Paper")
        self.assertEqual(info["authors"], "A, B")
        self.assertEqual(info["venue"], "Venue")
        self.assertEqual(info["year"], "2025")
        self.assertEqual(info["url"], "https://example.com/cite")
        self.assertEqual(info["cites_id"], "123,456")

    def test_extract_citation_info_falls_back_to_citedby_url(self):
        # scholarly _scholar_pub does not set cites_id; only citedby_url is present.
        info = self.fetcher._extract_citation_info(
            {
                "bib": {"title": "Paper", "author": ["A"], "venue": "Venue", "pub_year": "2024"},
                "pub_url": "https://example.com/cite",
                "citedby_url": "/scholar?cites=7890123456789012345&as_sdt=5,33&hl=en",
            }
        )
        self.assertEqual(info["cites_id"], "7890123456789012345")

    def test_citation_identity_prefers_cites_id_with_metadata_fallback(self):
        citation = {
            "title": "Paper",
            "authors": "A",
            "venue": "Venue",
            "year": "2025",
            "url": "u",
            "cites_id": "cid-1",
        }

        keys = self.fetcher._citation_identity_keys(citation)

        self.assertEqual(keys[0], "cites_id\tcid-1")
        self.assertIn("meta\tpaper\tvenue", keys)
        self.assertEqual(self.fetcher._citation_identity_key(citation), "cites_id\tcid-1")

    def test_overlay_citations_matches_legacy_cache_to_new_cites_id(self):
        old_citations = [
            {"title": "Paper", "authors": "A", "venue": "Venue", "year": "2025", "url": "old-u"},
        ]
        refreshed_citations = [
            {"title": "Paper", "authors": "A", "venue": "Venue", "year": "2025", "url": "new-u", "cites_id": "cid-1"},
        ]

        merged = self.fetcher._overlay_citations_by_identity(old_citations, refreshed_citations)

        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["url"], "new-u")
        self.assertEqual(merged[0]["cites_id"], "cid-1")

        curl = "curl 'https://scholar.google.com/scholar?cites=123' -b 'SID=abc; HSID=def'"

        injected = self.fetcher._inject_cookies_from_curl(curl)

        nav = scholarly_mod.scholarly._Scholarly__nav
        self.assertEqual(injected, 2)
        self.assertEqual(self.fetcher._injected_cookies, {'SID': 'abc', 'HSID': 'def'})
        self.assertEqual(self.fetcher._injected_header_overrides, {})
        self.assertEqual(nav._session1.cookies['SID'], 'abc')
        self.assertEqual(nav._session2.cookies['HSID'], 'def')
        self.assertEqual(nav._session1.headers['referer'], self.fetcher._last_scholar_url)

    def test_inject_curl_persists_allowlisted_headers(self):
        curl = (
            "curl 'https://scholar.google.com/scholar?cites=123' "
            "-b 'SID=abc' "
            "-H 'Accept-Language: en-US,en;q=0.9' "
            "-H 'sec-ch-ua-platform: \"Windows\"' "
            "-H 'Priority: u=1, i'"
        )

        injected = self.fetcher._inject_cookies_from_curl(curl)

        nav = scholarly_mod.scholarly._Scholarly__nav
        self.assertEqual(injected, 1)
        self.assertEqual(
            self.fetcher._injected_header_overrides,
            {
                'accept-language': 'en-US,en;q=0.9',
                'sec-ch-ua-platform': '"Windows"',
                'priority': 'u=1, i',
            },
        )
        self.assertEqual(nav._session1.headers['accept-language'], 'en-US,en;q=0.9')
        self.assertEqual(nav._session1.headers['sec-ch-ua-platform'], '"Windows"')
        self.assertEqual(nav._session2.headers['priority'], 'u=1, i')
        self.assertEqual(nav._session1.headers['referer'], self.fetcher._last_scholar_url)

    def test_inject_curl_adopts_full_browser_fingerprint(self):
        # user-agent + sec-ch-ua + sec-ch-ua-full-version-list, all Edge 151:
        # the whole trio must be adopted so the fingerprint matches the browser
        # that issued the cookies.
        curl = (
            "curl 'https://scholar.google.com/scholar?cites=123' "
            "-b 'SID=abc' "
            "-H 'user-agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151.0.0.0 "
            "Safari/537.36 Edg/151.0.0.0' "
            "-H 'sec-ch-ua: \"Not=A?Brand\";v=\"99\", \"Microsoft Edge\";v=\"151\", \"Chromium\";v=\"151\"' "
            "-H 'sec-ch-ua-full-version-list: \"Not=A?Brand\";v=\"99.0.0.0\", "
            "\"Microsoft Edge\";v=\"151.0.4129.72\", \"Chromium\";v=\"151.0.7922.76\"'"
        )

        injected = self.fetcher._inject_cookies_from_curl(curl)

        nav = scholarly_mod.scholarly._Scholarly__nav
        self.assertEqual(injected, 1)
        self.assertIn('user-agent', self.fetcher._injected_header_overrides)
        self.assertIn('sec-ch-ua', self.fetcher._injected_header_overrides)
        self.assertIn('sec-ch-ua-full-version-list', self.fetcher._injected_header_overrides)
        self.assertIn('Edg/151.0.0.0', nav._session1.headers['user-agent'])
        self.assertEqual(nav._session2.headers['sec-ch-ua'], self.fetcher._injected_header_overrides['sec-ch-ua'])

    def test_inject_curl_partial_identity_falls_back_to_default(self):
        # Only user-agent + sec-ch-ua present, sec-ch-ua-full-version-list
        # missing → the whole trio is dropped (all-or-nothing), so the
        # hardcoded default fingerprint stays in force.
        curl = (
            "curl 'https://scholar.google.com/scholar?cites=123' "
            "-b 'SID=abc' "
            "-H 'user-agent: Mozilla/5.0 Chrome/151.0.0.0 Safari/537.36 Edg/151.0.0.0' "
            "-H 'sec-ch-ua: \"Microsoft Edge\";v=\"151\", \"Chromium\";v=\"151\"'"
        )

        self.fetcher._inject_cookies_from_curl(curl)

        self.assertNotIn('user-agent', self.fetcher._injected_header_overrides)
        self.assertNotIn('sec-ch-ua', self.fetcher._injected_header_overrides)
        self.assertNotIn('sec-ch-ua-full-version-list', self.fetcher._injected_header_overrides)

    def test_inject_curl_identity_version_mismatch_falls_back_to_default(self):
        # All three present but user-agent is Chrome/145 while sec-ch-ua is
        # Edge/151 → contradictory fingerprint, dropped entirely.
        curl = (
            "curl 'https://scholar.google.com/scholar?cites=123' "
            "-b 'SID=abc' "
            "-H 'user-agent: Mozilla/5.0 Chrome/145.0.0.0 Safari/537.36' "
            "-H 'sec-ch-ua: \"Microsoft Edge\";v=\"151\", \"Chromium\";v=\"151\"' "
            "-H 'sec-ch-ua-full-version-list: \"Microsoft Edge\";v=\"151.0.4129.72\"'"
        )

        self.fetcher._inject_cookies_from_curl(curl)

        self.assertNotIn('user-agent', self.fetcher._injected_header_overrides)
        self.assertNotIn('sec-ch-ua', self.fetcher._injected_header_overrides)
        self.assertNotIn('sec-ch-ua-full-version-list', self.fetcher._injected_header_overrides)

    def test_inject_curl_ignores_disallowed_headers(self):
        curl = (
            "curl 'https://scholar.google.com/scholar?cites=123' "
            "-b 'SID=abc' "
            "-H 'Referer: https://example.com/' "
            "-H 'Host: scholar.google.com' "
            "-H 'cookie: injected=yes'"
        )

        self.fetcher._inject_cookies_from_curl(curl)

        nav = scholarly_mod.scholarly._Scholarly__nav
        self.assertEqual(self.fetcher._injected_header_overrides, {})
        self.assertNotIn('host', nav._session1.headers)
        self.assertEqual(nav._session1.headers['referer'], self.fetcher._last_scholar_url)

    def test_inject_curl_without_cookie_still_fails(self):
        curl = "curl 'https://scholar.google.com/scholar?cites=123' -H 'Accept-Language: en-US,en;q=0.9'"

        injected = self.fetcher._inject_cookies_from_curl(curl)

        self.assertEqual(injected, 0)
        self.assertEqual(self.fetcher._injected_cookies, {})
        self.assertEqual(self.fetcher._injected_header_overrides, {})

    def test_parse_args_mentions_selected_headers_for_interactive_captcha(self):
        with patch.object(sys, 'argv', ['scholar_citation.py', '--author', 'test', '--help']):
            with self.assertRaises(SystemExit), patch('sys.stdout', new_callable=StringIO) as fake_stdout:
                scholar_citation.parse_args()

        help_text = fake_stdout.getvalue()
        self.assertIn('inject fresh cookies and selected headers', help_text)



import bs4
import types as _types
from code.scholarly_session import (
    citation_page_evidence,
    format_page_evidence,
    is_citation_list_url,
    record_zero_row_citation_page,
)


class CitationPageEvidenceTests(unittest.TestCase):
    """Page-level diagnostics for citation pages that return no rows."""

    @staticmethod
    def _soup(html):
        return bs4.BeautifulSoup(html, 'html.parser')

    def test_is_citation_list_url_matches_direct_and_year_urls(self):
        self.assertTrue(is_citation_list_url('/scholar?oi=bibs&hl=en&cites=1,2'))
        self.assertTrue(is_citation_list_url(
            '/scholar?as_ylo=2021&as_yhi=2021&hl=en&as_sdt=2005&cites=9&scipsc='))
        self.assertFalse(is_citation_list_url('/citations?user=X&hl=en'))
        self.assertFalse(is_citation_list_url(''))
        self.assertFalse(is_citation_list_url(None))

    def test_full_page_reports_rows_container_and_no_markers(self):
        rows = ''.join(
            '<div class="gs_r gs_or gs_scl"><div class="gs_ri">'
            f'<h3 class="gs_rt">Title {idx}</h3></div></div>'
            for idx in range(3)
        )
        evidence = citation_page_evidence(
            self._soup(f'<div id="gs_res_ccl_mid">{rows}</div>'))
        self.assertEqual(evidence['rows'], 3)
        self.assertTrue(evidence['results_container'])
        self.assertEqual(evidence['markers'], [])
        self.assertEqual(format_page_evidence(evidence), '')

    def test_empty_results_page_reports_banner_and_no_results_marker(self):
        evidence = citation_page_evidence(self._soup(
            '<div id="gs_res_ccl_mid"></div>'
            '<div class="gs_ab_mdw">Your search did not match any documents.</div>'))
        self.assertEqual(evidence['rows'], 0)
        self.assertIn('did not match', evidence['result_banner'])
        self.assertIn('no_results', evidence['markers'])

    def test_captcha_page_is_marked_and_reports_no_container(self):
        evidence = citation_page_evidence(self._soup('<div id="gs_captcha_ccl"></div>'))
        self.assertEqual(evidence['rows'], 0)
        self.assertFalse(evidence['results_container'])
        self.assertIn('captcha', evidence['markers'])

    def test_interstitial_and_consent_markers(self):
        cases = [
            ('<html><body>Our systems have detected unusual traffic</body></html>',
             'unusual_traffic'),
            ('<html><body>Before you continue to Google</body></html>', 'consent'),
        ]
        for html, marker in cases:
            with self.subTest(marker=marker):
                evidence = citation_page_evidence(self._soup(html))
                self.assertIn(marker, evidence['markers'])
                self.assertIn(marker, format_page_evidence(evidence))

    def test_evidence_returns_none_instead_of_raising(self):
        self.assertIsNone(citation_page_evidence(None))
        # An object without the soup API must not break the fetch path.
        self.assertIsNone(citation_page_evidence(object()))

    def test_format_page_evidence_lists_every_signal(self):
        text = format_page_evidence({
            'rows': 0, 'results_container': False,
            'result_banner': 'no results', 'markers': ['captcha'],
        })
        self.assertIn('no results container', text)
        self.assertIn("banner='no results'", text)
        self.assertIn('markers=captcha', text)
        self.assertEqual(format_page_evidence(None), '')

    def test_record_zero_row_citation_page_logs_and_stores_evidence(self):
        ctx = _types.SimpleNamespace(last_page_evidence=None)
        soup = self._soup('<html><body>Our systems have detected unusual traffic</body></html>')
        url = ('https://scholar.google.com/scholar?start=80&hl=en&as_sdt=2005'
               '&sciodt=0,5&as_ylo=2025&as_yhi=2025&cites=1')
        with patch("sys.stdout", new_callable=StringIO) as fake_stdout:
            evidence = record_zero_row_citation_page(ctx, soup, url)
        output = fake_stdout.getvalue()
        # 页码与年份都写出来（与逐页进度行同一形状、同一层）。
        self.assertIn('2025 · page 9 · 0 items (no citation rows)', output)
        self.assertIn('markers=unusual_traffic', output)
        self.assertIs(ctx.last_page_evidence, evidence)

    def test_the_zero_row_line_sits_at_the_page_level(self):
        """与 `2025 · page 3 · 10 items` 同一缩进（1 层），模块也随年份走。"""
        from code.log_utils import run_log
        ctx = _types.SimpleNamespace(last_page_evidence=None)
        url = 'https://scholar.google.com/scholar?start=20&as_ylo=2025&as_yhi=2025&cites=1'
        with patch("sys.stdout", new_callable=StringIO) as fake_stdout:
            record_zero_row_citation_page(ctx, None, url)
        line = [ln for ln in fake_stdout.getvalue().splitlines() if '0 items' in ln][0]
        self.assertIn('WARN  year        2025 · page 3 · 0 items', line)

    def test_record_zero_row_citation_page_without_soup_still_logs(self):
        ctx = _types.SimpleNamespace(last_page_evidence='stale')
        with patch("sys.stdout", new_callable=StringIO) as fake_stdout:
            evidence = record_zero_row_citation_page(ctx, None)
        self.assertIsNone(evidence)
        self.assertIsNone(ctx.last_page_evidence)
        self.assertIn('0 items (no citation rows)', fake_stdout.getvalue())


class StartupRobustnessTests(FetcherTestCase):
    """NO_PROXY normalisation and patch self-check (startup hardening)."""

    def test_sanitize_no_proxy_unbrackets_ipv6_entries(self):
        from code.common import sanitize_no_proxy
        env = {'NO_PROXY': 'localhost,127.0.0.1,::1,[::1]',
               'no_proxy': 'localhost,[2001:db8::1]:8080'}
        changed = sanitize_no_proxy(env)
        self.assertEqual(changed, 2)
        self.assertEqual(env['NO_PROXY'], 'localhost,127.0.0.1,::1,::1')
        # A port suffix is dropped: httpx cannot express IPv6+port in NO_PROXY.
        self.assertEqual(env['no_proxy'], 'localhost,2001:db8::1')

    def test_sanitize_no_proxy_is_idempotent_and_leaves_other_entries(self):
        from code.common import sanitize_no_proxy
        env = {'NO_PROXY': 'localhost,127.0.0.1,::1'}
        self.assertEqual(sanitize_no_proxy(env), 0)
        self.assertEqual(env['NO_PROXY'], 'localhost,127.0.0.1,::1')
        self.assertEqual(sanitize_no_proxy({}), 0)

    def test_httpx_client_survives_bracketed_no_proxy_after_sanitize(self):
        """Regression: httpx 0.27.2 raises InvalidURL on a bracketed IPv6 entry."""
        import httpx
        from code.common import sanitize_no_proxy
        with patch.dict(os.environ, {'NO_PROXY': 'localhost,[::1]'}, clear=False):
            sanitize_no_proxy()
            with httpx.Client(http2=True, follow_redirects=True):
                pass

    def test_assert_scholarly_patches_active_reports_ineffective_hooks(self):
        from code.scholarly_session import assert_scholarly_patches_active

        def hook():
            return None

        assert_scholarly_patches_active([('ok', hook, hook), ('retries', 1, 1)])
        with self.assertRaises(RuntimeError) as ctx:
            assert_scholarly_patches_active([('nav._get_page', hook, hook), ('nav._max_retries', 5, 1)])
        self.assertIn('nav._max_retries', str(ctx.exception))

    def test_probe_failure_clears_previous_paper_histogram(self):
        """A failed probe must not leave the previous paper's counts behind.

        scholar_citation writes ctx.probed_year_counts into every paper's fetch
        context unconditionally, so a stale histogram makes the next paper skip
        or mis-judge whole years.
        """
        from code.scholarly_session import probe_citation_start_year

        nav = scholarly_mod.scholarly._Scholarly__nav
        ctx = scholar_citation.SessionContext(author_id="test-author")

        hist_html = (
            '<html><body>'
            '<div class="gs_rs_hist_dialog-g_bar_wrapper">'
            '<a class="gs_hist_g_a" data-year="2021" data-count="7"></a>'
            '</div></body></html>'
        )

        def soup_ok(url):
            from bs4 import BeautifulSoup
            return BeautifulSoup(hist_html, 'html.parser')

        nav._get_soup = soup_ok
        start = probe_citation_start_year("/scholar?cites=1", ctx, num_citations=7)
        self.assertEqual(start, 2021)
        self.assertEqual(ctx.probed_year_counts, {2021: 7})
        self.assertTrue(ctx.probed_year_count_complete)

        def soup_blocked(url):
            raise RuntimeError("blocked")

        nav._get_soup = soup_blocked
        with patch("sys.stdout", new_callable=StringIO):
            start = probe_citation_start_year("/scholar?cites=2", ctx, num_citations=9)
        self.assertIsNone(start)
        self.assertIsNone(ctx.probed_year_counts)
        self.assertFalse(ctx.probed_year_count_complete)

    def test_citation_year_normalization_uses_one_sentinel(self):
        """'NA', '', None and friends all mean "no year" and must agree.

        The old readers disagreed ('N/A' vs 'NA' vs ''), so the same record could
        count as unknown in one place and as a year in another.
        """
        from code.citation_cache import is_unknown_year, normalize_citation_year, year_count_map
        from code.citation_identity import extract_citation_info

        for value in ('', 'NA', 'n/a', 'N/A', '?', None, 'none'):
            self.assertTrue(is_unknown_year(value), value)
            self.assertEqual(normalize_citation_year(value), 'N/A')

        self.assertEqual(normalize_citation_year(None, fallback_year=2025), '2025')
        self.assertEqual(normalize_citation_year('2024', fallback_year=2025), '2024')
        self.assertFalse(is_unknown_year('2024'))

        counts = year_count_map([{"year": "2024"}, {"year": "NA"}, {"year": ""},
                                 {"year": "N/A"}, {"year": None}])
        self.assertEqual(counts, {2024: 1})

        info = extract_citation_info({"bib": {"title": "T"}}, fallback_year=2025)
        self.assertEqual(info["year"], "2025")
        self.assertEqual(extract_citation_info({"bib": {"title": "T"}})["year"], "N/A")

    def test_real_scholarly_still_exposes_every_patched_hook(self):
        """Contract test against the installed scholarly.

        The rest of the suite replaces scholarly with a stub, so a scholarly
        upgrade that renames one of these internals would keep the tests green
        while the crawler lost headers, waits or pagination parsing.
        """
        import importlib
        stubbed = {name: sys.modules.pop(name)
                   for name in list(sys.modules)
                   if name == 'scholarly' or name.startswith('scholarly.')}
        try:
            real_scholarly = importlib.import_module('scholarly')
            pub_parser = importlib.import_module('scholarly.publication_parser')
            # The crawler patches the singleton instance (`from scholarly import
            # scholarly`), not the module.
            nav = real_scholarly.scholarly._Scholarly__nav

            for attribute in ('_get_page', '_new_session', '_set_retries',
                              '_TIMEOUT', '_max_retries', '_session1', '_session2',
                              'pm1', 'pm2'):
                self.assertTrue(hasattr(nav, attribute),
                                f"scholarly.Navigator lost {attribute}")
            self.assertTrue(hasattr(nav.pm1, '_handle_captcha2'))
            for attribute in ('__init__', '__next__', '_load_url'):
                self.assertTrue(hasattr(pub_parser._SearchScholarIterator, attribute),
                                f"_SearchScholarIterator lost {attribute}")
            self.assertTrue(hasattr(pub_parser.PublicationParser, '_citation_pub'))
        finally:
            for name in list(sys.modules):
                if name == 'scholarly' or name.startswith('scholarly.'):
                    del sys.modules[name]
            sys.modules.update(stubbed)

    def test_parse_args_rejects_out_of_range_values(self):
        from code.cli import parse_args
        for argv in (['--author', 'a', '--skip', '-1'],
                     ['--author', 'a', '--limit', '0'],
                     ['--author', 'a', '--accelerate', '0'],
                     ['--author', 'a', '--accelerate', '-2']):
            with patch('sys.stderr', new_callable=StringIO), self.assertRaises(SystemExit):
                parse_args(argv)

    def test_parse_args_accepts_valid_bounds(self):
        from code.cli import parse_args
        args = parse_args(['--author', 'a', '--skip', '0', '--limit', '1',
                           '--accelerate', '0.5', '-v'])
        self.assertEqual((args.skip, args.limit, args.accelerate), (0, 1, 0.5))
        self.assertTrue(args.verbose)

    def test_has_pending_work_loads_output_state_before_deciding(self):
        """main() asks this before run(); without loading the state every paper
        looks missing and the 'no changes → skip' shortcut can never fire."""
        pub = {"no": 1, "title": "Done Paper", "num_citations": 5,
               "year": "2024", "venue": "V"}
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(__import__('shutil').rmtree, tmpdir, ignore_errors=True)
        self.fetcher.profile_json = os.path.join(tmpdir, "author_test-author_profile.json")
        self.fetcher.out_json = os.path.join(tmpdir, "author_test-author_paper_citations.json")
        with open(self.fetcher.profile_json, "w", encoding="utf-8") as f:
            json.dump({"publications": [pub]}, f)
        with open(self.fetcher.out_json, "w", encoding="utf-8") as f:
            json.dump({"papers": [{
                "pub": pub,
                "citations": [{"title": f"C{idx}", "authors": "A", "venue": "V",
                               "year": "2024", "url": f"u{idx}"} for idx in range(5)],
                "_fetch_state": {
                    "title": pub["title"], "fetch_strategy": "direct",
                    "num_citations_on_scholar": 5, "complete_fetch_attempt": True,
                    "direct_fetch_diagnostics": {
                        "scholar_total": 5, "cached_total": 5, "seen_total": 5,
                        "dedup_count": 0, "termination_reason": "iterator_exhausted"},
                },
            }]}, f)

        self.assertFalse(hasattr(self.fetcher, "_paper_states"))
        self.assertFalse(self.fetcher.has_pending_work())
        self.assertTrue(getattr(self.fetcher, "_paper_states"))

    def test_patch_scholarly_verifies_all_hook_points(self):
        nav = scholarly_mod.scholarly._Scholarly__nav
        nav._get_page = lambda pagerequest, premium=False: None
        self.fetcher._patch_scholarly()
        # The patched hooks must be the ones patch_scholarly installed.
        self.assertEqual(getattr(nav, '_max_retries', None), 1)
        self.assertEqual(getattr(nav, '_TIMEOUT', None), 30)
        self.assertIsNot(nav._get_page, None)
        self.assertTrue(callable(nav._new_session))
        self.assertTrue(callable(nav.pm1._handle_captcha2))

    def test_patch_scholarly_fails_loudly_when_a_hook_is_replaced(self):
        """A scholarly upgrade that ignores _set_retries must abort startup."""
        nav = scholarly_mod.scholarly._Scholarly__nav
        original_set_retries = nav._set_retries

        def ignore_retries(retries):
            return None

        nav._set_retries = ignore_retries
        try:
            with self.assertRaises(RuntimeError) as ctx:
                self.fetcher._patch_scholarly()
            self.assertIn('nav._max_retries', str(ctx.exception))
        finally:
            nav._set_retries = original_set_retries

    def test_probe_counts_one_page_through_real_get_soup(self):
        """The probe must not count its own request twice.

        nav._get_soup() calls nav._get_page(), i.e. patched_get_page, which
        already increments ctx.total_page_count; the extra increment in
        probe_citation_start_year made the mandatory 8-12 page break fire after
        about half the intended number of pages.
        """
        import importlib
        from code.scholarly_session import probe_citation_start_year

        nav = scholarly_mod.scholarly._Scholarly__nav
        hist_html = (
            '<html><body>'
            '<div class="gs_rs_hist_dialog-g_bar_wrapper">'
            '<a class="gs_hist_g_a" data-year="2021" data-count="7"></a>'
            '</div></body></html>'
        )
        nav._get_page = lambda pagerequest, premium=False: hist_html
        self.fetcher._patch_scholarly()
        ctx = self.fetcher._session_ctx
        ctx.first_page_prompt_fn = None

        # The real scholarly Navigator._get_soup, applied to the stub nav: the
        # probe's own call path must not be stubbed away.
        stubbed = {name: sys.modules.pop(name)
                   for name in list(sys.modules)
                   if name == 'scholarly' or name.startswith('scholarly.')}
        try:
            real_scholarly = importlib.import_module('scholarly')
            real_get_soup = type(real_scholarly.scholarly._Scholarly__nav)._get_soup
        finally:
            for name in list(sys.modules):
                if name == 'scholarly' or name.startswith('scholarly.'):
                    del sys.modules[name]
            sys.modules.update(stubbed)
        nav._get_soup = types.MethodType(real_get_soup, nav)

        with patch("sys.stdout", new_callable=StringIO):
            start = probe_citation_start_year("/scholar?cites=1", ctx, num_citations=7)

        self.assertEqual(start, 2021)
        self.assertEqual(ctx.total_page_count, 1)
        self.assertEqual(ctx.curl_page_count, 1)

    def test_replaced_httpx_clients_are_closed(self):
        """Dropping a client without closing it leaks its connection pool."""
        nav = scholarly_mod.scholarly._Scholarly__nav

        class _Recorder:
            def __init__(self):
                self.headers = {}
                self.cookies = {}
                self.closed = False

            def close(self):
                self.closed = True

        def _is_closed(session):
            # A recorder marks itself closed; a real httpx.Client reports it.
            return session.closed if hasattr(session, "closed") else session.is_closed

        old1, old2 = _Recorder(), _Recorder()
        nav._session1, nav._session2 = old1, old2

        self.fetcher._patch_scholarly()
        self.fetcher._session_ctx.first_page_prompt_fn = None
        self.assertTrue(old1.closed)
        self.assertTrue(old2.closed)
        self.assertIsNot(nav._session1, old1)
        self.assertIsNot(nav._session1, nav._session2)

        # patched _new_session() builds a client and replaces it immediately
        previous = nav._session1
        nav._new_session(premium=True)
        self.assertTrue(_is_closed(previous))
        self.assertIsNot(nav._session1, previous)

        # captcha rebuild: both old slots are replaced by one shared client
        prev1, prev2 = nav._session1, nav._session2
        shared = nav.pm1._handle_captcha2(None)
        self.assertTrue(_is_closed(prev1))
        self.assertTrue(_is_closed(prev2))
        self.assertIs(shared, nav._session1)
        self.assertIs(shared, nav._session2)
        self.assertFalse(_is_closed(shared))

    def test_wait_proxy_switch_scales_with_accelerate(self):
        calls = []
        self.fetcher._delay_scale = 0.25
        with patch.object(scholar_citation, "_int_wait_proxy_switch",
                          side_effect=lambda max_hours=24, scale=1.0:
                          calls.append((max_hours, scale)) or True):
            result = self.fetcher._wait_proxy_switch()

        self.assertTrue(result)
        self.assertEqual(calls, [(24, 0.25)])

    def test_requirements_declare_the_httpx_http2_extra(self):
        """httpx.Client(http2=True) needs the h2 package.

        A clean `pip install -r requirements.txt` must pull h2 in, otherwise the
        crawler raises ImportError the moment it builds its first session.
        版本用区间（0.27–0.28 都验过），但 extra 必须在。
        """
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "requirements.txt"), "r", encoding="utf-8") as f:
            requirements = f.read()
        self.assertIn("httpx[http2]", requirements)
        self.assertIn(">=0.27", requirements)


if __name__ == '__main__':
    unittest.main()


from code.config import DETAIL_PAGE_DELAY_FACTOR  # noqa: E402


class MandatoryBreakPacingTests(FetcherTestCase):
    """长休按**引用列表页**计数，不按请求数。

    `total_page_count` 数的是每一次请求：抓完一页会顺带发 0–10 次 Cite 对话框 / 详情页请求，
    所以拿它跟 `next_break_at`（8–12）比，等于"每 1–2 个列表页就长休一次"。现在
    `citation_page_count` 只数列表页。
    """

    LIST_URL = '/scholar?as_ylo=2025&as_yhi=2025&hl=en&cites=1,2&scipsc='

    def setUp(self):
        super().setUp()
        from code import scholarly_session as _ss
        self.ss = _ss
        self.nav = _ss.scholarly._Scholarly__nav
        self.nav._get_page = lambda pagerequest, premium=False: '<html></html>'
        with patch("sys.stdout", new_callable=StringIO):
            self.fetcher._patch_scholarly()
        self.ctx = self.fetcher._session_ctx
        self.ctx.first_page_prompt_fn = None
        self.ctx.delay_scale = 0.0

    def _load(self):
        from scholarly.publication_parser import _SearchScholarIterator
        from tests.conftest import _DummyIterator
        with patch("code.scholarly_session.time.sleep") as sleep, \
             patch("sys.stdout", new_callable=StringIO) as out:
            _SearchScholarIterator._load_url(_DummyIterator(None, self.LIST_URL),
                                             self.LIST_URL)
        return out.getvalue(), sleep

    def test_a_break_comes_after_page_count_not_request_count(self):
        self.ctx.citation_page_count = 7
        self.ctx.total_page_count = 500          # 对话框/详情页的请求
        self.ctx.next_break_at = 8
        self.ctx.next_refresh_at = 999
        output, sleep = self._load()

        self.assertIn("Mandatory break after 8 pages", output)
        # 之后按 8 + (8..12) 重排 —— 仍然是"页"，不是请求数。
        self.assertGreaterEqual(self.ctx.next_break_at, 16)
        self.assertLessEqual(self.ctx.next_break_at, 20)
        self.assertTrue(sleep.called)

    def test_no_break_while_only_page_detail_requests_grow(self):
        self.ctx.citation_page_count = 3         # 只走了 3 个列表页
        self.ctx.total_page_count = 500          # 但已经发了 500 次请求
        self.ctx.next_break_at = 8
        self.ctx.next_refresh_at = 999
        output, sleep = self._load()

        self.assertNotIn("Mandatory break", output)
        self.assertEqual(self.ctx.citation_page_count, 4)
        self.assertFalse(sleep.called)


class DetailPathDelayTests(FetcherTestCase):
    """The 1/10 pre-request delay, defined once and shared by both new paths."""

    CITE_DIALOG_URL = ('/scholar?q=info:nYGTsUfPxnMJ:scholar.google.com/'
                       '&output=cite&scirp=0&hl=en')
    DETAIL_PAGE_URL = ('/citations?hl=en&view_op=view_citation'
                       '&citation_for_view=HF3-E9kAAAAJ:xtoqd-5pKcoC')
    BIBTEX_URL = ('https://scholar.googleusercontent.com/scholar.bib?q=info:nYGTsUfPxnMJ'
                  ':scholar.google.com/&output=citation&scisig=abc&scisf=4')

    def setUp(self):
        super().setUp()
        nav = scholarly_mod.scholarly._Scholarly__nav

        def fake_get_page(pagerequest, premium=False):
            # scholarly's real _get_page sleeps before every request; the patch
            # layer replaces that sleep, which is exactly what this test reads.
            time.sleep(1.5)
            return '<html></html>'

        nav._get_page = fake_get_page
        with patch("sys.stdout", new_callable=StringIO):
            self.fetcher._patch_scholarly()
        self.ctx = self.fetcher._session_ctx
        self.ctx.first_page_prompt_fn = None
        self.ctx.delay_scale = 0.5

    def _recorded_scale(self, url):
        """Call the patched navigator once and return the rand_delay scale used."""
        self.ctx.total_page_count = 10
        self.ctx.curl_page_count = 10
        scales = []
        sleeps = []

        def fake_rand_delay(scale=1.0):
            scales.append(scale)
            return 7.0

        with patch("code.scholarly_session.rand_delay", side_effect=fake_rand_delay), \
             patch("code.scholarly_session.time.sleep",
                   side_effect=lambda seconds: sleeps.append(seconds)), \
             patch("sys.stdout", new_callable=StringIO):
            scholarly_mod.scholarly._Scholarly__nav._get_page(url)
        # Exactly one pre-request sleep, with the value rand_delay returned: the
        # assertion is on the *scale* handed to rand_delay, not on the randomness.
        self.assertEqual(len(sleeps), 1)
        self.assertEqual(sleeps[0], 7.0)
        return scales[-1]

    def test_citation_list_pages_keep_the_full_delay(self):
        self.assertEqual(self._recorded_scale('/scholar?oi=bibs&hl=en&cites=123'),
                         0.5)

    def test_profile_page_keeps_the_full_delay(self):
        self.assertEqual(
            self._recorded_scale('/citations?user=HF3-E9kAAAAJ&hl=en'), 0.5)

    def test_cite_dialog_uses_the_documented_factor(self):
        self.assertAlmostEqual(
            self._recorded_scale(self.CITE_DIALOG_URL),
            0.5 * DETAIL_PAGE_DELAY_FACTOR)

    def test_detail_page_uses_the_documented_factor(self):
        self.assertAlmostEqual(
            self._recorded_scale(self.DETAIL_PAGE_URL),
            0.5 * DETAIL_PAGE_DELAY_FACTOR)

    def test_effective_seconds_are_thirty_percent_of_the_normal_range(self):
        """13.5-27 s/request for the detail paths, 45-90 s for the rest.

        用户定的是 30%：Cite 对话框一次抓取要打几千次，间隔太短是"被拉黑"的主因。
        """
        from code.config import DELAY_MAX, DELAY_MIN

        self.assertAlmostEqual(DETAIL_PAGE_DELAY_FACTOR, 0.3)
        self.assertAlmostEqual(DELAY_MIN * DETAIL_PAGE_DELAY_FACTOR, 13.5)
        self.assertAlmostEqual(DELAY_MAX * DETAIL_PAGE_DELAY_FACTOR, 27.0)
        self.assertAlmostEqual(
            self._recorded_scale(self.CITE_DIALOG_URL),
            self._recorded_scale('/scholar?cites=123') * DETAIL_PAGE_DELAY_FACTOR)

    def test_classification_is_one_shared_function(self):
        from code.scholarly_session import detail_path_delay_factor

        for url in (self.CITE_DIALOG_URL, self.DETAIL_PAGE_URL):
            with self.subTest(url=url):
                self.assertEqual(detail_path_delay_factor(url),
                                 DETAIL_PAGE_DELAY_FACTOR)
        for url in ('/scholar?oi=bibs&hl=en&cites=123',
                    '/citations?user=HF3-E9kAAAAJ&hl=en',
                    '/scholar?as_ylo=2024&as_yhi=2024&hl=en&cites=123',
                    # BibTeX 已弃用：这条不再是"detail 风格"，也不该再被请求
                    self.BIBTEX_URL,
                    '', None):
            with self.subTest(url=url):
                self.assertEqual(detail_path_delay_factor(url), 1.0)

    def test_the_consumers_define_no_delay_of_their_own(self):
        """Both new paths must take their pacing from the patched session."""
        import re
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ('venue_detail.py', 'cite_format.py'):
            with open(os.path.join(root, 'code', name), 'r', encoding='utf-8') as f:
                source = f.read()
            with self.subTest(module=name):
                self.assertNotIn('time.sleep', source)
                self.assertNotIn('rand_delay', source)
                self.assertNotIn('DELAY_MIN', source)

        with open(os.path.join(root, 'code', 'scholarly_session.py'),
                  'r', encoding='utf-8') as f:
            session_source = f.read()
        # Imported, never re-declared: one definition in code.config.
        self.assertIsNone(
            re.search(r'^DETAIL_PAGE_DELAY_FACTOR\s*=', session_source, re.M))


class CiteDialogTransientRetryTests(FetcherTestCase):
    """Cite 对话框的 404 是瞬时的：同一请求再问一次，通常就成功。

    2026-10-23 实测：同一个 cid、同一个 URL，隔一秒重发从 404 变 200；4 个新 cid × 3 次 = 12/12。
    所以这一条路径多试一次（重试仍走正常等待，不会连打），列表页不享受这个待遇。
    """

    CITE = '/scholar?q=info:abc123:scholar.google.com/&output=cite&scirp=0&hl=en'
    LIST = '/scholar?oi=bibs&hl=en&cites=123'

    def setUp(self):
        super().setUp()
        from code import scholarly_session as _ss
        from code.page_visit import RecordUnavailable
        self.nav = _ss.scholarly._Scholarly__nav
        self.RecordUnavailable = RecordUnavailable
        self.nav._get_page = lambda pagerequest, premium=False: '<html></html>'
        with patch("sys.stdout", new_callable=StringIO):
            self.fetcher._patch_scholarly()
        self.ctx = self.fetcher._session_ctx
        self.ctx.first_page_prompt_fn = None
        self.calls = []

    def _visit(self, fail_times):
        calls = self.calls
        exc = self.RecordUnavailable

        class _Visit:
            def __init__(self, ctx):
                pass

            def fetch(self, fn, url, label='page', missing_record_on_404=False):
                calls.append(url)
                if len([c for c in calls if c == url]) > fail_times:
                    return fn()
                raise exc(url, 404)

        return _Visit


    def test_a_cite_dialog_404_is_asked_once_more(self):
        with patch("code.scholarly_session.rand_delay", return_value=0), \
             patch("code.scholarly_session.time.sleep", return_value=None), \
             patch("code.scholarly_session.PageVisit", self._visit(1)), \
             patch("sys.stdout", new_callable=StringIO) as out:
            self.nav._get_page(self.CITE)
        self.assertEqual(len(self.calls), 2, "第一次 404 后要再问一次")
        self.assertIn("asking once more", out.getvalue())

    def test_it_gives_up_after_the_second_404(self):
        with patch("code.scholarly_session.rand_delay", return_value=0), \
             patch("code.scholarly_session.time.sleep", return_value=None), \
             patch("code.scholarly_session.PageVisit", self._visit(99)), \
             patch("sys.stdout", new_callable=StringIO):
            with self.assertRaises(self.RecordUnavailable):
                self.nav._get_page(self.CITE)
        self.assertEqual(len(self.calls), 2)

    def test_a_list_page_404_is_not_retried_here(self):
        with patch("code.scholarly_session.rand_delay", return_value=0), \
             patch("code.scholarly_session.time.sleep", return_value=None), \
             patch("code.scholarly_session.PageVisit", self._visit(99)), \
             patch("sys.stdout", new_callable=StringIO):
            with self.assertRaises(self.RecordUnavailable):
                self.nav._get_page(self.LIST)
        self.assertEqual(len(self.calls), 1, "列表页没有这个重试")


class Cite404StreakTests(FetcherTestCase):
    """连续多个 Cite 对话框都 404（重试用尽）→ 先暂停，暂停太多次 → 收尾。

    端点会"阵发性"地一律 404（同一个 cid 隔一秒重发就是 200）。在坏窗口里连打只是烧时间，
    所以：连续 N 个失败就暂停一次；暂停 `CITE_PAUSE_LIMIT` 次仍未恢复就抛
    `CiteDialogsStalled`，由 `run()` 保存收尾。
    """

    CITE = '/scholar?q=info:abc123:scholar.google.com/&output=cite&scirp=0&hl=en'

    def setUp(self):
        super().setUp()
        from code import scholarly_session as _ss
        self.ss = _ss
        self.nav = _ss.scholarly._Scholarly__nav
        self.nav._get_page = lambda pagerequest, premium=False: '<html></html>'
        with patch("sys.stdout", new_callable=StringIO):
            self.fetcher._patch_scholarly()
        self.ctx = self.fetcher._session_ctx
        self.ctx.first_page_prompt_fn = None
        self.ctx.delay_scale = 1.0      # 测试里默认是 0（免得真睡），这里要看暂停时长
        self.outcome = None

    def _visit(self, fail):
        exc = self.ss.RecordUnavailable

        class _Visit:
            def __init__(self, ctx):
                pass

            def fetch(self, fn, url, label='page', missing_record_on_404=False):
                if fail:
                    raise exc(url, 404)
                return fn()

        return _Visit

    def _one_dialog(self, fail=True):
        self.outcome = None
        with patch.object(self.ss, "PageVisit", self._visit(fail)), \
             patch.object(self.ss, "rand_delay", return_value=0), \
             patch("sys.stdout", new_callable=StringIO):
            try:
                self.nav._get_page(self.CITE)
            except (self.ss.RecordUnavailable, self.ss.CiteDialogsStalled) as e:
                self.outcome = e

    def _run_dialogs(self, count):
        """返回 (暂停时长列表, 是否抛出 CiteDialogsStalled)。"""
        pauses, stalled = [], False
        with patch.object(self.ss, "CITE_404_STREAK_PAUSE", 2), \
             patch.object(self.ss, "CITE_PAUSE_LIMIT", 2), \
             patch.object(self.ss, "CITE_PAUSE_SECONDS", 900), \
             patch.object(self.ss.time, "sleep",
                          side_effect=lambda seconds: pauses.append(seconds)):
            for _ in range(count):
                self._one_dialog(fail=True)
                if isinstance(self.outcome, self.ss.CiteDialogsStalled):
                    stalled = True
        return pauses, stalled

    def test_consecutive_404s_pause_then_stall(self):
        pauses, stalled = self._run_dialogs(8)
        self.assertEqual(pauses[:2], [900.0, 900.0], "每两个连续失败暂停一次")
        self.assertTrue(stalled, "暂停次数用尽后抛 CiteDialogsStalled")

    def test_a_success_resets_the_streak(self):
        self.ctx.cite_404_streak = 2
        with patch.object(self.ss, "PageVisit", self._visit(False)), \
             patch.object(self.ss, "rand_delay", return_value=0), \
             patch("sys.stdout", new_callable=StringIO):
            self.nav._get_page(self.CITE)
        self.assertEqual(self.ctx.cite_404_streak, 0, "成功一次就清零")

    def test_the_defaults_are_on(self):
        self.assertEqual(self.ss.CITE_404_STREAK_PAUSE, 3)
        self.assertGreater(self.ss.CITE_PAUSE_SECONDS, 0)
        self.assertGreater(self.ss.CITE_PAUSE_LIMIT, 0)


class ProxyFallbackShortCircuitTests(FetcherTestCase):
    """scholarly 的"换回主会话再试一次"不再重发请求。

    `Navigator._get_page` 末尾有 `return self._get_page(pagerequest, True)`，想换主代理再试。
    我们的两套会话共用同一个出口与 cookies，那一跳只是把同一 URL 再请求一遍（日志里还会出现
    两条同样的 `Request URL`）。现在直接抛回，让 `PageVisit` 的重试/提示接管。
    """

    PROFILE = '/citations?hl=en&user=HF3-E9kAAAAJ&cstart=100&pagesize=100'

    def setUp(self):
        super().setUp()
        from code import scholarly_session as _ss
        self.ss = _ss
        self.nav = _ss.scholarly._Scholarly__nav
        self.calls = []
        self.nav._get_page = lambda pagerequest, premium=False: (
            self.calls.append(pagerequest) or '<html></html>')
        with patch("sys.stdout", new_callable=StringIO):
            self.fetcher._patch_scholarly()
        self.ctx = self.fetcher._session_ctx
        self.ctx.first_page_prompt_fn = None

    def test_the_primary_session_retry_is_not_requested(self):
        with self.assertRaises(self.ss.MaxTriesExceededException):
            self.nav._get_page('https://scholar.google.com' + self.PROFILE, True)
        self.assertEqual(self.calls, [], "不该再打一次同样的请求")

    def test_a_normal_page_still_goes_through(self):
        with patch("code.scholarly_session.rand_delay", return_value=0), \
             patch("code.scholarly_session.time.sleep", return_value=None), \
             patch("sys.stdout", new_callable=StringIO):
            self.nav._get_page('https://scholar.google.com' + self.PROFILE)
        self.assertEqual(len(self.calls), 1)


class LongRestTests(FetcherTestCase):
    """每 100 次请求强制休息 2 小时（用户定），口径是请求总数而不是页数。"""

    def test_every_hundredth_request_rests_two_hours(self):
        from code.config import LONG_REST_EVERY_REQUESTS, LONG_REST_SECONDS
        from code.scholarly_session import long_rest_due

        ctx = self.fetcher._session_ctx
        ctx.delay_scale = 1.0
        for count, expected in (
                (LONG_REST_EVERY_REQUESTS - 1, 0.0),
                (LONG_REST_EVERY_REQUESTS, float(LONG_REST_SECONDS)),
                (LONG_REST_EVERY_REQUESTS + 1, 0.0),
                (LONG_REST_EVERY_REQUESTS * 3, float(LONG_REST_SECONDS))):
            ctx.total_page_count = count
            self.assertAlmostEqual(long_rest_due(ctx), expected,
                                   msg="total_page_count=%d" % count)

    def test_accelerate_scales_the_rest(self):
        from code.config import LONG_REST_EVERY_REQUESTS, LONG_REST_SECONDS
        from code.scholarly_session import long_rest_due

        ctx = self.fetcher._session_ctx
        ctx.total_page_count = LONG_REST_EVERY_REQUESTS
        ctx.delay_scale = 0.1
        self.assertAlmostEqual(long_rest_due(ctx), LONG_REST_SECONDS * 0.1)

    def test_zero_turns_it_off(self):
        from unittest import mock
        from code.scholarly_session import long_rest_due

        ctx = self.fetcher._session_ctx
        ctx.total_page_count = 100
        with mock.patch('code.scholarly_session.LONG_REST_EVERY_REQUESTS', 0):
            self.assertEqual(long_rest_due(ctx), 0.0)


class CiteDialogRefererTests(FetcherTestCase):
    """A Cite dialog must carry the page its row was seen on as Referer.

    The dialog is a sub-navigation of a citation-list page but does not go
    through ``_SearchScholarIterator._load_url``, the hook that refreshes the
    session's Referer while a list is being walked.  It would therefore carry the
    page *before* the row's page (e.g. the as_ylo=2023 list while the row came
    from the as_ylo=2025 one).
    """

    CITE_DIALOG_URL = ('/scholar?q=info:nYGTsUfPxnMJ:scholar.google.com/'
                       '&output=cite&scirp=0&hl=en')
    LIST_URL = ('/scholar?as_ylo=2025&as_yhi=2025&hl=en&as_sdt=2005&sciodt=0,5'
                '&cites=5394525667202485226&scipsc=')
    STALE_REFERER = ('https://scholar.google.com/scholar?as_ylo=2023&as_yhi=2023'
                     '&hl=en&as_sdt=2005&sciodt=0,5'
                     '&cites=5394525667202485226&scipsc=')

    def setUp(self):
        super().setUp()
        self.nav = scholarly_mod.scholarly._Scholarly__nav
        self.nav._get_page = lambda pagerequest, premium=False: '<html></html>'
        with patch("sys.stdout", new_callable=StringIO):
            self.fetcher._patch_scholarly()
        self.ctx = self.fetcher._session_ctx
        self.ctx.first_page_prompt_fn = None

    def _referer_after(self, url):
        """Request *url* with a stale Referer and return both sessions' Referer."""
        for session in (self.nav._session1, self.nav._session2):
            session.headers['referer'] = self.STALE_REFERER
        with patch("code.scholarly_session.rand_delay", return_value=0), \
             patch("code.scholarly_session.time.sleep", return_value=None), \
             patch("sys.stdout", new_callable=StringIO):
            self.nav._get_page(url)
        return (self.nav._session1.headers['referer'],
                self.nav._session2.headers['referer'])

    def test_cite_dialog_carries_the_current_page_as_referer(self):
        self.ctx.last_scholar_url = 'https://scholar.google.com' + self.LIST_URL
        self.assertEqual(
            self._referer_after(self.CITE_DIALOG_URL),
            (self.ctx.last_scholar_url, self.ctx.last_scholar_url))

    def test_cite_dialog_referer_survives_the_absolute_url_form(self):
        self.ctx.last_scholar_url = 'https://scholar.google.com' + self.LIST_URL
        self.assertEqual(
            self._referer_after('https://scholar.google.com' + self.CITE_DIALOG_URL),
            (self.ctx.last_scholar_url, self.ctx.last_scholar_url))

    def test_other_requests_keep_their_referer(self):
        """Citation-list pagination and profile pages are not touched here."""
        self.ctx.last_scholar_url = 'https://scholar.google.com' + self.LIST_URL
        for url in (self.LIST_URL, '/citations?user=test-author&hl=en'):
            with self.subTest(url=url):
                self.assertEqual(self._referer_after(url),
                                 (self.STALE_REFERER, self.STALE_REFERER))

    def test_cite_dialog_referer_stays_put_without_a_current_page(self):
        self.ctx.last_scholar_url = ''
        self.assertEqual(self._referer_after(self.CITE_DIALOG_URL),
                         (self.STALE_REFERER, self.STALE_REFERER))

    def test_the_log_reports_the_referer_that_is_sent(self):
        """After the refresh the referer is the current page, so it is not flagged."""
        self.ctx.last_scholar_url = 'https://scholar.google.com' + self.LIST_URL
        for session in (self.nav._session1, self.nav._session2):
            session.headers['referer'] = self.STALE_REFERER
        with patch("code.scholarly_session.rand_delay", return_value=0), \
             patch("code.scholarly_session.time.sleep", return_value=None), \
             patch("sys.stdout", new_callable=StringIO) as fake_stdout:
            self.nav._get_page(self.CITE_DIALOG_URL)
        output = fake_stdout.getvalue()
        self.assertIn("Request URL: https://scholar.google.com/scholar?q=info:",
                      output)
        self.assertNotIn("referer:", output)

    def test_the_request_line_names_the_entry_once(self):
        """条目名只出现在这一次请求的第一行，`waiting …` 不再重复。"""
        from code.log_utils import run_log
        self.addCleanup(run_log.clear_entry)
        run_log.set_entry('"SurfDesign: Effective Protein Design on Molecular"')
        with patch("code.scholarly_session.rand_delay", return_value=0), \
             patch("code.scholarly_session.time.sleep", return_value=None), \
             patch("sys.stdout", new_callable=StringIO) as fake_stdout:
            self.nav._get_page(self.CITE_DIALOG_URL)
        output = fake_stdout.getvalue()
        url_line = [ln for ln in output.splitlines() if "Request URL:" in ln][0]
        self.assertIn('"SurfDesign: Effective Protein Design on Molecular"', url_line)
        for line in output.splitlines():
            if "waiting " in line:
                self.assertNotIn("SurfDesign", line)

    def test_requests_without_an_entry_carry_no_name(self):
        from code.log_utils import run_log
        run_log.clear_entry()
        with patch("code.scholarly_session.rand_delay", return_value=0), \
             patch("code.scholarly_session.time.sleep", return_value=None), \
             patch("sys.stdout", new_callable=StringIO) as fake_stdout:
            self.nav._get_page(self.LIST_URL)
        self.assertNotIn(" · \"", fake_stdout.getvalue())

    def test_cite_dialog_classification_is_one_shared_function(self):
        from code.scholarly_session import is_cite_dialog_url

        self.assertTrue(is_cite_dialog_url(self.CITE_DIALOG_URL))
        self.assertTrue(is_cite_dialog_url(
            'https://scholar.google.com' + self.CITE_DIALOG_URL))
        for url in (self.LIST_URL, '/citations?user=test-author&hl=en', '', None):
            with self.subTest(url=url):
                self.assertFalse(is_cite_dialog_url(url))


class MissingCiteDialogWiringTests(FetcherTestCase):
    """The patch layer must see the status code and flag the detail paths.

    ``scholarly._get_page`` throws the HTTP status away (a 404 just means "retry
    with the same session" and ends in the same MaxTriesExceededException as a
    captcha or a 429), so the status is recorded from an httpx response hook and
    only the one-shot detail paths — the Cite dialog and the publication detail
    page — declare that a 404 there means "no such record".
    """

    CITE_DIALOG_URL = ('/scholar?q=info:44BcOmzPt1MJ:scholar.google.com/'
                       '&output=cite&scirp=0&hl=en')
    DETAIL_PAGE_URL = ('/citations?hl=en&user=test-author&pagesize=100'
                       '&view_op=view_citation&citation_for_view=test-author:abc')
    LIST_URL = ('/scholar?as_ylo=2025&as_yhi=2025&hl=en&as_sdt=2005&sciodt=0,5'
                '&cites=5394525667202485226&scipsc=')

    def setUp(self):
        super().setUp()
        self.nav = scholarly_mod.scholarly._Scholarly__nav
        self.nav._get_page = lambda pagerequest, premium=False: '<html></html>'
        with patch("sys.stdout", new_callable=StringIO):
            self.fetcher._patch_scholarly()
        self.ctx = self.fetcher._session_ctx
        self.ctx.first_page_prompt_fn = None

    def _flags_for(self, url):
        """Return the `missing_record_on_404` flags passed for one request."""
        flags = []

        class _SpyVisit:
            def __init__(self, ctx):
                self.ctx = ctx

            def fetch(self, fn, url, label='page', missing_record_on_404=False):
                flags.append(missing_record_on_404)
                return fn()

        with patch("code.scholarly_session.PageVisit", _SpyVisit), \
             patch("code.scholarly_session.rand_delay", return_value=0), \
             patch("code.scholarly_session.time.sleep", return_value=None), \
             patch("sys.stdout", new_callable=StringIO):
            self.nav._get_page(url)
        return flags

    def test_the_cite_dialog_and_detail_page_declare_a_missing_record(self):
        for url in (self.CITE_DIALOG_URL, self.DETAIL_PAGE_URL):
            with self.subTest(url=url):
                self.assertEqual(self._flags_for(url), [True])

    def test_list_pages_do_not(self):
        for url in (self.LIST_URL, '/citations?user=test-author&hl=en'):
            with self.subTest(url=url):
                self.assertEqual(self._flags_for(url), [False])

    def test_the_response_hook_records_the_status_on_the_context(self):
        sessions = [s for s in (self.nav._session1, self.nav._session2) if s]
        self.assertTrue(sessions)
        for session in sessions:
            hooks = (getattr(session, 'event_hooks', None) or {}).get('response') or []
            self.assertTrue(hooks, "no response hook installed")
            self.ctx.last_response_status = None
            hooks[0](types.SimpleNamespace(status_code=404, url='https://x/'))
            self.assertEqual(self.ctx.last_response_status, 404)
            self.assertIn('https://x/', self.ctx.last_response_url)

    def test_the_status_is_cleared_before_each_request(self):
        """A stale 404 must never be attributed to a request that got no response."""
        seen = []
        self.nav._get_page = (
            lambda pagerequest, premium=False:
            (seen.append(self.ctx.last_response_status), '<html></html>')[1])
        with patch("sys.stdout", new_callable=StringIO):
            self.fetcher._patch_scholarly()
        self.ctx = self.fetcher._session_ctx
        self.ctx.first_page_prompt_fn = None
        self.ctx.last_response_status = 404      # left over from an earlier page

        with patch("code.scholarly_session.rand_delay", return_value=0), \
             patch("code.scholarly_session.time.sleep", return_value=None), \
             patch("sys.stdout", new_callable=StringIO):
            self.nav._get_page(self.LIST_URL)

        self.assertEqual(seen, [None])


class BlockRedirectTests(FetcherTestCase):
    """A redirect to Google's /sorry/ interstitial is a block, not a page.

    ``/scholar?oi=bibs&cites=…`` can answer ``302 Found``; httpx follows it to
    ``www.google.com/sorry/index?…``, which answers 429.  The status code alone
    covers that case, but the same interstitial serves its CAPTCHA page with
    **200** — then nothing raises, the page reaches the parser as "a citation
    list with no rows" (or as "no such record" on a detail page), and the run
    keeps pacing requests at a session that is already flagged.
    """

    LIST_URL = ('/scholar?as_ylo=2025&as_yhi=2025&hl=en&as_sdt=2005&sciodt=0,5'
                '&cites=5394525667202485226&scipsc=')
    REDIRECT = 'https://www.google.com/sorry/index'

    def setUp(self):
        super().setUp()
        # Take the nav from the module the patch layer itself imports.  When the
        # real `scholarly` was imported before `tests/conftest` installed its
        # stub, `conftest.scholarly_mod.scholarly` and `code.scholarly_session`'s
        # `scholarly` are two different objects, and patching one of them leaves
        # the other untouched (that mismatch is why several tests in this file
        # only fail when other modules ran first).
        from code import scholarly_session as _ss
        self.nav = _ss.scholarly._Scholarly__nav
        self.blocked = True

        def _fake_get_page(pagerequest, premium=False):
            # A stand-in for what the httpx response hook records when the block
            # page is the final (post-redirect) URL.
            if self.blocked:
                self.fetcher._session_ctx.block_redirect_url = self.REDIRECT
            return '<html></html>'

        self.nav._get_page = _fake_get_page
        with patch("sys.stdout", new_callable=StringIO):
            self.fetcher._patch_scholarly()
        self.ctx = self.fetcher._session_ctx
        self.ctx.first_page_prompt_fn = None

    class _SpyVisit:
        """Skip PageVisit's recovery (it would sleep for minutes); just call."""

        def __init__(self, ctx):
            pass

        def fetch(self, fn, url, label='page', missing_record_on_404=False):
            return fn()

    def _request(self):
        with patch("code.scholarly_session.PageVisit", self._SpyVisit), \
             patch("code.scholarly_session.rand_delay", return_value=0), \
             patch("code.scholarly_session.time.sleep", return_value=None), \
             patch("sys.stdout", new_callable=StringIO):
            return self.nav._get_page(self.LIST_URL)

    def test_the_block_redirect_is_raised_as_a_block(self):
        from code.scholarly_session import ScholarBlockedRedirect
        with self.assertRaises(ScholarBlockedRedirect) as caught:
            self._request()
        self.assertEqual(caught.exception.target, self.REDIRECT)

    def test_the_flag_is_cleared_before_each_request(self):
        """A stale redirect must not condemn the next, healthy request."""
        self.blocked = False
        self.ctx.block_redirect_url = self.REDIRECT     # left over from the last page
        self.assertEqual(self._request(), '<html></html>')
        self.assertEqual(self.ctx.block_redirect_url, '')

    ROBOT_PAGE = (
        '<html><body><div id="gs_bdy_ccl"><div id="gs_captcha_ccl">'
        '<form method="GET" id="gs_captcha_f"><h1>Please show you&#39;re not a robot'
        '</h1><div id="gs_captcha_c"></div></form></div></div></body></html>')

    def test_the_js_robot_check_is_raised_as_a_block(self):
        """A 200 page with the reCAPTCHA form is a block, not an empty list.

        2026-10-21 实测：`/scholar?cites=…` 返回 78 KB 的 "Please show you're not
        a robot" 页面（0 行、无 /sorry/ 跳转）。旧逻辑把它记成
        `Page items: 0 (no citation rows)`，年份被当成"走完了"，
        而 PageVisit 收不到异常、连粘 cookies 的提示都不会出现。
        """
        from code.scholarly_session import ScholarBlockedRedirect
        self.blocked = False
        robot = self.ROBOT_PAGE

        def _robot_get_page(pagerequest, premium=False):
            return robot

        self.nav._get_page = _robot_get_page
        with patch("sys.stdout", new_callable=StringIO):
            self.fetcher._patch_scholarly()
        with self.assertRaises(ScholarBlockedRedirect) as caught:
            self._request()
        self.assertIn('robot check', str(caught.exception))

    VERIFY_PAGE = (
        '<html><head><title>Verifying...</title></head><body><div class="g">'
        '<h1>Verifying...</h1><p>Verifying your request... Please wait while we '
        'verify your session.</p></div></body></html>')

    def test_the_session_verification_page_is_raised_as_a_block(self):
        """200 + `<title>Verifying...</title>` + 零结果 也是封锁。

        2026-11-12 实测：`/scholar?cites=…` 返回 82 KB 的
        "Verifying your request… Please wait while we verify your session."，
        没有结果行、没有验证码表单、没有 `/sorry/` 跳转。旧逻辑把它当成"列表空了"：
        探针退回 pub_year，每年再被判"不在直方图里"而跳过 —— 一轮下来 0 个列表页、
        0 条数据，日志里却一句封锁都没有。
        """
        from code.scholarly_session import ScholarBlockedRedirect, is_session_verification
        self.assertTrue(is_session_verification(self.VERIFY_PAGE))
        self.assertFalse(is_session_verification(
            '<html><head><title>Google Scholar</title></head>'
            '<body><div class="gs_r gs_or"></div></body></html>'))

        self.blocked = False
        verify = self.VERIFY_PAGE
        self.nav._get_page = lambda pagerequest, premium=False: verify
        with patch("sys.stdout", new_callable=StringIO):
            self.fetcher._patch_scholarly()
        with self.assertRaises(ScholarBlockedRedirect) as caught:
            self._request()
        self.assertIn('Verifying your request', str(caught.exception))

    def test_a_page_without_the_captcha_form_is_not_a_block(self):
        from code.scholarly_session import is_js_robot_check
        self.assertFalse(is_js_robot_check('<html><body><h1>Google Scholar</h1></body></html>'))
        self.assertTrue(is_js_robot_check(self.ROBOT_PAGE))
        self.assertTrue(is_js_robot_check(
            "<html><body><p>Sorry, we can't verify that you\'re not a robot</p></body></html>"))

    def test_the_page_evidence_marks_the_robot_check(self):
        from code.scholarly_session import citation_page_evidence
        evidence = citation_page_evidence(
            __import__('bs4').BeautifulSoup(self.ROBOT_PAGE, 'html.parser'))
        self.assertIn('robot_check', evidence['markers'])

    def test_the_response_hook_records_the_block_redirect(self):
        sessions = [s for s in (self.nav._session1, self.nav._session2) if s]
        self.assertTrue(sessions)
        for session in sessions:
            hooks = (getattr(session, 'event_hooks', None) or {}).get('response') or []
            self.ctx.block_redirect_url = ''
            hooks[0](types.SimpleNamespace(
                status_code=200,
                url='https://www.google.com/sorry/index?continue=x&q=TOKEN'))
            # 200 on the interstitial is still a block...
            self.assertEqual(self.ctx.block_redirect_url, self.REDIRECT)
            # ...and the challenge token is dropped from what we keep.
            self.assertNotIn('TOKEN', self.ctx.block_redirect_url)
            # A normal page never sets it.
            self.ctx.block_redirect_url = ''
            hooks[0](types.SimpleNamespace(
                status_code=200, url='https://scholar.google.com/scholar?cites=1'))
            self.assertEqual(self.ctx.block_redirect_url, '')


class BlockRedirectTargetTests(unittest.TestCase):
    """Only Google's /sorry/ interstitial counts as a block redirect."""

    def test_only_googles_sorry_interstitial_counts(self):
        from code.scholarly_session import block_redirect_target
        self.assertEqual(
            block_redirect_target(
                'https://www.google.com/sorry/index?continue=x&q=TOKEN'),
            'https://www.google.com/sorry/index')
        for url in ('https://scholar.google.com/scholar?cites=1',
                    'https://www.google.com/',
                    'https://consent.google.com/m?continue=x',
                    'https://notgoogle.com/sorry/',
                    'https://google.com.evil.example/sorry/',
                    '', None):
            with self.subTest(url=url):
                self.assertEqual(block_redirect_target(url), '')


class EmptyPageRetryTests(FetcherTestCase):
    """0 行且没有 "no results" 的列表页，先重取一次再当成列表结束。

    例如某年第 9 页（`start=80`）返回 0 行、`markers` 为空，而直方图说这一年有 173 条、
    缓存有 174 条 —— 那一页更像被挡/截断。重取一次往往就有内容；Google 明说
    "did not match any" 的时候不重试。
    """

    EMPTY_SHELL = ('<html><body><div id="gs_res_ccl_mid"></div>'
                   '<div class="gs_ab_mdw">Articles Scholar</div></body></html>')
    NO_RESULTS = ('<html><body><div id="gs_res_ccl_mid"></div>'
                  '<div class="gs_ab_mdw">Your search did not match any articles.'
                  '</div></body></html>')
    WITH_ROW = ('<html><body><div id="gs_res_ccl_mid">'
                '<div class="gs_r gs_or gs_scl"><div class="gs_ri">'
                '<h3 class="gs_rt">A citing paper</h3></div></div>'
                '</div><div class="gs_ab_mdw">Articles Scholar</div></body></html>')

    def _load(self, html_pages, url='/scholar?start=80&as_ylo=2019&as_yhi=2019&cites=1'):
        """跑一次真的 `patched_load_url`，返回 (rows, 请求到的 url 列表, 日志)。

        测试里的 `_SearchScholarIterator` 是桩（`_DummyIterator`），所以先给它装一个
        **与 scholarly 同形**的 `_load_url`（拉页面 → 存 `_soup` → 解析 `_rows`），
        再 `_patch_scholarly()` —— patched 版本捕获的"原始函数"就是它。
        """
        from bs4 import BeautifulSoup
        from tests.conftest import _DummyIterator
        nav = scholarly_mod.scholarly._Scholarly__nav
        calls = []

        def fake_get_soup(target, *a, **k):
            calls.append(target)
            page = html_pages[min(len(calls) - 1, len(html_pages) - 1)]
            return BeautifulSoup(page, 'html.parser')

        def scholarly_like_load(self_iter, target):
            self_iter._soup = fake_get_soup(target)
            self_iter._pos = 0
            self_iter._rows = (self_iter._soup.find_all('div', class_='gs_r gs_or gs_scl')
                               + self_iter._soup.find_all('div', class_='gsc_mpat_ttl'))

        nav._get_soup = fake_get_soup
        saved = _DummyIterator._load_url
        _DummyIterator._load_url = scholarly_like_load
        self.addCleanup(setattr, _DummyIterator, '_load_url', saved)
        with patch("code.scholarly_session.time.sleep", return_value=None), \
             patch("code.scholarly_session.rand_delay", return_value=0):
            self.fetcher._patch_scholarly()
            self.fetcher._session_ctx.last_scholar_url = ''
            it = _DummyIterator(nav, url)
            with patch("sys.stdout", new_callable=StringIO) as out:
                it._load_url(url)
            rows = list(getattr(it, '_rows', []) or [])
        return rows, calls, out.getvalue()

    def test_a_suspicious_empty_page_is_fetched_once_more(self):
        rows, calls, log = self._load([self.EMPTY_SHELL, self.WITH_ROW])
        self.assertEqual(len(calls), 2, "空页应再取一次")
        self.assertEqual(len(rows), 1, "第二次有内容就用第二次")
        self.assertIn("fetching it once more", log)
        self.assertIn("page 9 · 1 items", log)

    def test_an_empty_page_that_stays_empty_is_accepted(self):
        rows, calls, log = self._load([self.EMPTY_SHELL, self.EMPTY_SHELL])
        self.assertEqual(len(calls), 2, "只重试一次，不无限循环")
        self.assertEqual(rows, [])
        self.assertIn("taking it as the end of this citation list", log)

    def test_a_no_results_page_is_not_retried(self):
        rows, calls, log = self._load([self.NO_RESULTS, self.WITH_ROW])
        self.assertEqual(len(calls), 1, "Google 说没有结果时重试没有意义")
        self.assertIn("0 items (no citation rows)", log)
        self.assertNotIn("fetching it once more", log)

    def test_a_page_with_rows_is_never_retried(self):
        rows, calls, _log = self._load([self.WITH_ROW, self.EMPTY_SHELL])
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(rows), 1)

    def test_every_page_logs_its_response_shape(self):
        """每个列表页一行 DEBUG：status / bytes / tail_ok / next / rows / markers。

        某页可能只解析到 3 行且没有翻页链接，而同一 URL 稍后取是 10 行 + next ——
        判断"响应被截断"还是"Scholar 真的给了短列表"需要的就是这几个字段。
        """
        _rows, _calls, log = self._load([self.WITH_ROW])
        self.assertIn("page shape:", log)
        self.assertIn("rows=1", log)
        self.assertIn("next=no", log)
        self.assertIn("markers=none", log)

    def test_the_helper_reads_the_markers(self):
        from code.scholarly_session import empty_page_worth_retrying
        self.assertTrue(empty_page_worth_retrying({'rows': 0, 'markers': []}))
        self.assertFalse(empty_page_worth_retrying(
            {'rows': 0, 'markers': ['no_results']}))
        self.assertFalse(empty_page_worth_retrying({'rows': 3, 'markers': []}))
        self.assertFalse(empty_page_worth_retrying(None))


class CitationPageProgressTests(RunLogDebugCase):
    """One line per citation-list page: where the traversal is.

    The line is INFO: the console shows the traversal's progress, and the run log
    file keeps it as well.  Without it, the year and the page number only appear
    in ``Pagination (page N)`` / ``Page items:
    N`` DEBUG lines that were later removed along with the rest of the old
    per-page logging.
    """

    YEAR_PAGE_1 = ('/scholar?as_ylo=2025&as_yhi=2025&hl=en&as_sdt=2005'
                   '&sciodt=0,5&cites=1,2&scipsc=')
    YEAR_PAGE_3 = ('/scholar?start=20&hl=en&as_sdt=2005&sciodt=0,5'
                   '&as_ylo=2025&as_yhi=2025&cites=1,2&scipsc=')
    DIRECT_PAGE_2 = ('/scholar?start=10&hl=en&as_sdt=2005&sciodt=0,5'
                     '&cites=1,2&scipsc=')

    def test_year_mode_page_line_carries_year_page_and_items(self):
        self.assertEqual(citation_page_progress(self.YEAR_PAGE_1, 10),
                         "2025 · page 1 · 10 items")
        self.assertEqual(citation_page_progress(self.YEAR_PAGE_3, 10),
                         "2025 · page 3 · 10 items")

    def test_direct_mode_page_line_has_no_year(self):
        self.assertEqual(citation_page_progress(self.DIRECT_PAGE_2, 7),
                         "page 2 · 7 items")

    def test_page_number_comes_from_the_start_parameter(self):
        self.assertEqual(citation_page_progress('/scholar?start=0&cites=1', 10),
                         "page 1 · 10 items")
        self.assertEqual(citation_page_progress('/scholar?start=90&cites=1', 10),
                         "page 10 · 10 items")

    def test_module_tag_follows_the_year_filter(self):
        self.assertEqual(citation_page_module(self.YEAR_PAGE_1), "year")
        self.assertEqual(citation_page_module(self.DIRECT_PAGE_2), "fetch")
        self.assertEqual(citation_page_module(None), "fetch")

    def test_empty_url_is_still_a_page_one_line(self):
        self.assertEqual(citation_page_progress(None, 3), "page 1 · 3 items")

    def test_page_line_is_info_and_the_old_debug_lines_are_gone(self):
        """The progress line is INFO: the console is where progress is watched.

        屏幕上要看进度（探针/缓存/每年决策/每页/每次等待），所以这一行是 INFO；日志文件
        仍然是全量（它的阈值是 DEBUG）。
        """
        import code.scholarly_session as mod

        source = open(mod.__file__, encoding='utf-8').read()
        self.assertIn("run_log.info(citation_page_progress(url, page_size)", source)
        self.assertNotIn('run_log.debug(f"Pagination (page', source)
        self.assertNotIn('run_log.debug(f"Page items: {page_size}"', source)

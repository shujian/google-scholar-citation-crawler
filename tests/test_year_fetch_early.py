import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.conftest import (
    FetcherTestCase, scholarly_mod, _DummyNav, _DummyIterator,
    patch, StringIO, json, tempfile,
)
import types
import unittest
from code import scholar_citation

class YearFetchEarlyTests(FetcherTestCase):
    def test_fetch_by_year_fetches_all_selected_years_without_early_stop(self):
        self.fetcher._probe_citation_start_year = lambda citedby_url, fetch_ctx=None, num_citations=None, pub_year=None: 2025
        pages = {
            (2026, 0): [
                {"bib": {"title": "Page1-A", "author": ["A"], "venue": "V1", "pub_year": "2026"}, "pub_url": "u1"},
                {"bib": {"title": "Page1-B", "author": ["B"], "venue": "V2", "pub_year": "2026"}, "pub_url": "u2"},
                {"bib": {"title": "Page1-C", "author": ["C"], "venue": "V3", "pub_year": "2026"}, "pub_url": "u3"},
            ],
            (2025, 0): [
                {"bib": {"title": "OldYear-A", "author": ["E"], "venue": "V5", "pub_year": "2025"}, "pub_url": "u5"},
            ],
        }
        requests = []

        class FakeIterator:
            def __init__(self, nav, url):
                start = 0
                if "start=" in url:
                    start = int(url.split("start=")[1].split("&")[0])
                year = int(url.split("as_ylo=")[1].split("&")[0])
                self.items = list(pages.get((year, start), []))
                self.index = 0
                self._finished_current_page = False
                requests.append((year, start))

            def __iter__(self):
                return self

            def __next__(self):
                if self.index >= len(self.items):
                    self._finished_current_page = True
                    raise StopIteration
                item = self.items[self.index]
                self.index += 1
                if self.index >= len(self.items):
                    self._finished_current_page = True
                return item

        save_calls = []

        with patch.object(scholar_citation, "_SearchScholarIterator", FakeIterator), \
             patch.object(scholar_citation, "datetime") as fake_datetime:
            fake_datetime.now.return_value = types.SimpleNamespace(year=2026)
            citations = self.fetcher._fetch_by_year(
                citedby_url="/scholar?cites=123",
                old_citations=[],
                fresh_citations=[],
                save_progress=lambda complete, batch=None: save_calls.append(complete),
                num_citations=2,
                pub_year="2025",
                prev_scholar_count=1,
            )

        self.assertEqual([c["title"] for c in citations], ["OldYear-A", "Page1-A", "Page1-B", "Page1-C"])
        self.assertEqual(requests, [(2025, 0), (2026, 0)])
        self.assertEqual(self.fetcher._new_citations_count, 4)
        self.assertEqual(save_calls, [False, False, True])

    def test_fetch_by_year_uses_histogram_total_as_target_and_backfills_year(self):
        self.fetcher._probed_year_counts = {2025: 1, 2026: 1}
        self.fetcher._probed_year_count_complete = False
        self.fetcher._probe_citation_start_year = lambda citedby_url, fetch_ctx=None, num_citations=None, pub_year=None: 2025

        requests = []

        class FakeIterator:
            def __init__(self, nav, url):
                start = 0
                if "start=" in url:
                    start = int(url.split("start=")[1].split("&")[0])
                year = int(url.split("as_ylo=")[1].split("&")[0])
                requests.append((year, start))
                if year == 2025:
                    self.items = ([{
                        "bib": {"title": "Y2025", "author": ["A"], "venue": "V2025", "pub_year": "?"},
                        "pub_url": "u2025",
                    }] if start == 0 else [])
                elif year == 2026:
                    self.items = ([{
                        "bib": {"title": "Y2026", "author": ["B"], "venue": "V2026"},
                        "pub_url": "u2026",
                    }] if start == 0 else [])
                else:
                    self.items = []
                self.index = 0
                self._finished_current_page = False

            def __iter__(self):
                return self

            def __next__(self):
                if self.index >= len(self.items):
                    self._finished_current_page = True
                    raise StopIteration
                item = self.items[self.index]
                self.index += 1
                if self.index >= len(self.items):
                    self._finished_current_page = True
                return item

        with patch.object(scholar_citation, "_SearchScholarIterator", FakeIterator), \
             patch.object(scholar_citation, "datetime") as fake_datetime, \
             patch("sys.stdout", new_callable=StringIO) as fake_stdout:
            fake_datetime.now.return_value = types.SimpleNamespace(year=2026)
            citations = self.fetcher._fetch_by_year(
                citedby_url="/scholar?cites=123",
                old_citations=[],
                fresh_citations=[],
                save_progress=lambda complete, batch=None: None,
                num_citations=5,
                pub_year="2024",
                prev_scholar_count=0,
                allow_incremental_early_stop=False,
            )

        output = fake_stdout.getvalue()
        self.assertEqual(requests, [(2025, 0), (2026, 0)])
        self.assertEqual([c["year"] for c in citations], ["2025", "2026"])
        self.assertIn("target=2", output)
        self.assertIn("Year 2026 status: year_total=1", output)

    def test_short_page_exception_at_next_page_does_not_retry(self):
        """
        When the last fetched page is short (< SCHOLAR_PAGE_SIZE), an exception
        raised by the iterator while trying to auto-paginate to the next (non-existent)
        page should be treated as normal end-of-year, not as a captcha that needs retry.
        The while-True loop must exit without creating a second iterator.
        """
        self.fetcher._probe_citation_start_year = (
            lambda citedby_url, fetch_ctx=None, num_citations=None, pub_year=None: 2026
        )

        iterators_created = []

        class FakeIterator:
            def __init__(self_iter, nav, url):
                iterators_created.append(url)
                # Page at start=210: 9 items (short page)
                self_iter.items = [
                    {"bib": {"title": f"Item-{i}", "author": ["A"],
                             "venue": "V", "pub_year": "2026"},
                     "pub_url": f"u{i}"}
                    for i in range(9)
                ]
                self_iter.index = 0
                self_iter._finished_current_page = False
                self_iter._items_in_current_page = 0

            def __iter__(self_iter):
                return self_iter

            def __next__(self_iter):
                if self_iter.index >= len(self_iter.items):
                    # Normal end of iteration — no more pages
                    self_iter._items_in_current_page = 0
                    self_iter._finished_current_page = False
                    raise StopIteration
                item = self_iter.items[self_iter.index]
                self_iter.index += 1
                self_iter._items_in_current_page = self_iter.index
                if self_iter.index >= len(self_iter.items):
                    self_iter._finished_current_page = True
                return item

        with patch.object(scholar_citation, "_SearchScholarIterator", FakeIterator), \
             patch.object(scholar_citation, "datetime") as fake_datetime:
            fake_datetime.now.return_value = types.SimpleNamespace(year=2026)
            citations = self.fetcher._fetch_by_year(
                citedby_url="/scholar?cites=123",
                old_citations=[],
                fresh_citations=[],
                save_progress=lambda complete, batch=None: None,
                num_citations=9,
                pub_year="2025",
                prev_scholar_count=0,
            )

        # Only ONE iterator should have been created (no retry loop)
        self.assertEqual(len(iterators_created), 1,
                         "Expected exactly one iterator; got retry loop")
        self.assertEqual(len(citations), 9)
        self.assertEqual([c["title"] for c in citations],
                         [f"Item-{i}" for i in range(9)])

    def test_save_progress_wrapper_syncs_inner_ctx_dedup_to_fetcher(self):
        """
        _fetch_by_year wraps save_progress so that fetcher._live_year_fetch_diagnostics
        reflects the inner FetchContext's year_fetch_diagnostics at the moment each
        save_progress call fires.  This ensures build_materialized_year_fetch_diagnostics
        (inside fetch_citations_with_progress) sees the correct dedup_count rather than
        the stale outer-ctx data.
        """
        self.fetcher._probe_citation_start_year = (
            lambda citedby_url, fetch_ctx=None, num_citations=None, pub_year=None: 2025
        )
        self.fetcher._probed_year_counts = {2025: 2}
        self.fetcher._probed_year_count_complete = True
        self.fetcher._cached_year_counts = {2025: 1}

        old_citations = [
            {"title": "Cached-2025", "authors": "A", "venue": "V", "year": "2025",
             "url": "u-cached", "cites_id": "cid-cached"},
        ]

        # Scholar returns two items, the second a duplicate of the first (same pub_url)
        class FakeIterator:
            def __init__(self_iter, nav, url):
                self_iter.items = [
                    {"bib": {"title": "New-2025",    "author": ["A"], "venue": "V",
                             "pub_year": "2025"}, "pub_url": "u-new"},
                    {"bib": {"title": "New-2025",    "author": ["A"], "venue": "V",
                             "pub_year": "2025"}, "pub_url": "u-new"},  # duplicate
                ]
                self_iter.index = 0
                self_iter._finished_current_page = False

            def __iter__(self_iter):
                return self_iter

            def __next__(self_iter):
                if self_iter.index >= len(self_iter.items):
                    self_iter._finished_current_page = True
                    raise StopIteration
                item = self_iter.items[self_iter.index]
                self_iter.index += 1
                if self_iter.index >= len(self_iter.items):
                    self_iter._finished_current_page = True
                return item

        live_diags_at_complete_save = {}

        def capture_save(complete, batch=None):
            if complete:
                live = getattr(self.fetcher, '_live_year_fetch_diagnostics', None) or {}
                live_diags_at_complete_save.update(live)

        with patch.object(scholar_citation, "_SearchScholarIterator", FakeIterator), \
             patch.object(scholar_citation, "datetime") as fake_datetime:
            fake_datetime.now.return_value = types.SimpleNamespace(year=2025)
            self.fetcher._fetch_by_year(
                citedby_url="/scholar?cites=123",
                old_citations=old_citations,
                fresh_citations=[],
                save_progress=capture_save,
                num_citations=2,
                pub_year="2024",
                prev_scholar_count=0,
            )

        diag_2025 = live_diags_at_complete_save.get(2025)
        self.assertIsNotNone(diag_2025, "Expected live diagnostics for year 2025")
        self.assertEqual(diag_2025.get('dedup_count'), 1,
                         "dedup_count must be 1 at final save_progress")
        # seen_total counts *rows seen* (distinct + duplicate), the same unit
        # Scholar's histogram uses: two rows came back, one was a duplicate →
        # cached 1, dedup 1, seen 2 == histogram.  Counting distinct only left
        # the year "short" forever (2018: 152/153, real log 2026-12-18).
        self.assertEqual(diag_2025.get('seen_total'), 2,
                         "seen_total must count rows seen, duplicates included")
        self.assertEqual(diag_2025.get('cached_total'), 1)

    def test_resuming_a_year_page_counts_positions_not_extra_seen(self):
        """续跑按页对齐，会把上一段已抓到的两行再取一遍（batch 的 dedup 会计 2）。

        但年记录的 `seen_total` 用位置游标（partial=10 → 抓完 14 个位置），
        `cached_total` 是 14 个不同作品，所以 `dedup_count = seen − cached = 0` ——
        这个 0 表示"没有超出不同作品数的重复行"，不是"本轮没重读"。
        本轮的 2 条重读是 BatchFetchSession 的 `dedup_count`，只进日志/自检。
        """
        cached = [
            {"title": f"Cached-{i}", "authors": "A", "venue": "V", "year": "2025",
             "url": f"cu{i}", "cites_id": f"cid-{i}"}
            for i in range(12)
        ]

        class FakeIterator:
            def __init__(self_iter, nav, url):
                start = 0
                if "start=" in url:
                    start = int(url.split("start=")[1].split("&")[0])
                if start == 10:
                    # 第 10、11 条就是缓存里最后两条（按页对齐要重取的那一页），
                    # 后面两条是新的。
                    self_iter.items = [
                        {"bib": {"title": "Cached-10", "author": ["A"], "venue": "V",
                                 "pub_year": "2025"}, "pub_url": "cu10", "cites_id": "cid-10"},
                        {"bib": {"title": "Cached-11", "author": ["A"], "venue": "V",
                                 "pub_year": "2025"}, "pub_url": "cu11", "cites_id": "cid-11"},
                        {"bib": {"title": "New-12", "author": ["B"], "venue": "V",
                                 "pub_year": "2025"}, "pub_url": "nu12", "cites_id": "cid-12"},
                        {"bib": {"title": "New-13", "author": ["B"], "venue": "V",
                                 "pub_year": "2025"}, "pub_url": "nu13", "cites_id": "cid-13"},
                    ]
                else:
                    self_iter.items = []
                self_iter.index = 0
                self_iter._finished_current_page = False
                self_iter._items_in_current_page = 0

            def __iter__(self_iter):
                return self_iter

            def __next__(self_iter):
                if self_iter.index >= len(self_iter.items):
                    self_iter._finished_current_page = False
                    raise StopIteration
                item = self_iter.items[self_iter.index]
                self_iter.index += 1
                self_iter._items_in_current_page = self_iter.index
                if self_iter.index == len(self_iter.items):
                    self_iter._finished_current_page = True
                return item

        captured = {}

        def capture_save(complete, batch=None):
            if complete:
                live = getattr(self.fetcher, '_live_year_fetch_diagnostics', None) or {}
                captured.update(live)

        self.fetcher._probe_citation_start_year = (
            lambda citedby_url, fetch_ctx=None, num_citations=None, pub_year=None: 2025
        )
        self.fetcher._probed_year_counts = {2025: 14}
        self.fetcher._probed_year_count_complete = True
        self.fetcher._cached_year_counts = {2025: 12}
        self.fetcher._partial_year_start = {2025: 10}
        self.fetcher._completed_year_segments = set()

        with patch.object(scholar_citation, "_SearchScholarIterator", FakeIterator),              patch.object(scholar_citation, "datetime") as fake_datetime:
            fake_datetime.now.return_value = types.SimpleNamespace(year=2025)
            self.fetcher._fetch_by_year(
                citedby_url="/scholar?cites=123",
                old_citations=cached,
                fresh_citations=[],
                save_progress=capture_save,
                num_citations=14,
                pub_year="2025",
                prev_scholar_count=0,
            )

        diag = captured.get(2025)
        self.assertIsNotNone(diag)
        self.assertEqual(diag.get('cached_total'), 14)
        self.assertEqual(diag.get('dedup_count'), 0,
                         "重新取到缓存里的行不是重复行，不该计入 dedup")
        self.assertEqual(diag.get('seen_total'), 14,
                         "seen_total = 缓存 12 + 新 2，重读的 2 条不能再算一遍")

    def test_year_status_pages_reads_the_session_page_counter(self):
        """Year 状态行里的 pages= 要读 SessionContext 的计数器。

        它以前读 `year_ctx.current_paper_page_count` —— YearFetchSession 压根没有这个
        字段，写 0 只是挂了个动态属性，打印永远是 0。真正的计数器在 SessionContext 上，
        每次 load_url 都会 +1（并在每年开始时清零，所以是"这一年的页数"）。
        """
        class FakeIterator:
            def __init__(self_iter, nav, url):
                self_iter.items = [
                    {"bib": {"title": f"Item-{i}", "author": ["A"], "venue": "V",
                             "pub_year": "2025"}, "pub_url": f"u{i}", "cites_id": f"cid-{i}"}
                    for i in range(10)
                ]
                self_iter.index = 0
                self_iter._finished_current_page = False
                self_iter._items_in_current_page = 0

            def __iter__(self_iter):
                return self_iter

            def __next__(self_iter):
                if self_iter.index >= len(self_iter.items):
                    self_iter._finished_current_page = False
                    raise StopIteration
                item = self_iter.items[self_iter.index]
                self_iter.index += 1
                self_iter._items_in_current_page = self_iter.index
                if self_iter.index == len(self_iter.items):
                    self_iter._finished_current_page = True
                return item

        out = StringIO()

        def save_progress(complete, batch=None):
            # 一页抓完 = 一次 load_url 的等价物：真实计数器在 patched_load_url 里 +1
            if batch is not None:
                self.fetcher._session_ctx.current_paper_page_count += 1

        self.fetcher._probe_citation_start_year = (
            lambda citedby_url, fetch_ctx=None, num_citations=None, pub_year=None: 2025
        )
        self.fetcher._probed_year_counts = {2025: 10}
        self.fetcher._probed_year_count_complete = True
        self.fetcher._cached_year_counts = {}
        with patch.object(scholar_citation, "_SearchScholarIterator", FakeIterator),              patch.object(scholar_citation, "datetime") as fake_datetime,              patch("sys.stdout", out):
            fake_datetime.now.return_value = types.SimpleNamespace(year=2025)
            self.fetcher._fetch_by_year(
                citedby_url="/scholar?cites=123",
                old_citations=[],
                fresh_citations=[],
                save_progress=save_progress,
                num_citations=10,
                pub_year="2025",
                prev_scholar_count=0,
            )

        self.assertIn("pages=1", out.getvalue(),
                      "Year 状态行的 pages= 应来自 SessionContext 的页面计数")

if __name__ == '__main__':
    unittest.main()

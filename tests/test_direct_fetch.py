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

class DirectFetchTests(FetcherTestCase):
    def test_fetch_citations_with_progress_resumes_direct_fetch_from_page_offset(self):
        self.fetcher.save_every = 100
        seen_request_urls = []

        class FakeIterator:
            def __init__(self, nav, url):
                seen_request_urls.append(url)
                self.items = iter([
                    {"bib": {"title": "Skip-1", "author": ["A"], "venue": "V", "pub_year": "2024"}, "pub_url": "u1"},
                    {"bib": {"title": "Skip-2", "author": ["B"], "venue": "V", "pub_year": "2024"}, "pub_url": "u2"},
                    {"bib": {"title": "Skip-3", "author": ["C"], "venue": "V", "pub_year": "2024"}, "pub_url": "u3"},
                    {"bib": {"title": "Keep-4", "author": ["D"], "venue": "V", "pub_year": "2024"}, "pub_url": "u4"},
                    {"bib": {"title": "Keep-5", "author": ["E"], "venue": "V", "pub_year": "2025"}, "pub_url": "u5"},
                ])

            def __iter__(self):
                return self

            def __next__(self):
                return next(self.items)

        with patch.object(scholar_citation, "_SearchScholarIterator", FakeIterator), \
             patch.object(scholar_citation.scholarly, "citedby") as mock_citedby, \
             patch("sys.stdout", new_callable=StringIO):
            citations = self.fetcher._fetch_citations_with_progress(
                citedby_url="/scholar?cites=123",
                cache_path=os.path.join(tempfile.gettempdir(), "paper-direct-resume.json"),
                title="Paper",
                num_citations=25,
                pub_url="https://example.com/paper",
                pub_year="2024",
                resume_from=[],
                direct_resume_state={
                    "mode": "direct",
            "next_index": 13,
                    "source_scholar_total": 25,
                    "citedby_url": "/scholar?cites=123",
                },
            )

        mock_citedby.assert_not_called()
        self.assertEqual(seen_request_urls, ["/scholar?cites=123&start=10"])
        self.assertEqual([citation["title"] for citation in citations], ["Keep-4", "Keep-5"])

    def test_direct_resume_state_advances_after_a_full_page(self):
        """The saved offset must move, or a retry re-walks the list from page 0."""
        cache_path = os.path.join(tempfile.gettempdir(), "paper-direct-advance.json")

        class InterruptOnSecondPage:
            def __init__(self):
                self.items = [
                    {"bib": {"title": f"P-{idx}", "author": ["A"], "venue": "V",
                             "pub_year": "2024"}, "pub_url": f"u{idx}"}
                    for idx in range(12)
                ]
                self.index = 0
                self._finished_current_page = False
                self._items_in_current_page = 0

            def __iter__(self):
                return self

            def __next__(self):
                if self.index >= 10:
                    raise KeyboardInterrupt()
                item = self.items[self.index]
                self.index += 1
                self._items_in_current_page = self.index
                self._finished_current_page = self.index == 10
                return item

        with patch.object(self.fetcher, "_iter_direct_citedby",
                          return_value=InterruptOnSecondPage()), \
             patch("sys.stdout", new_callable=StringIO):
            with self.assertRaises(KeyboardInterrupt):
                self.fetcher._fetch_citations_with_progress(
                    citedby_url="/scholar?cites=123",
                    cache_path=cache_path,
                    title="Paper",
                    num_citations=25,
                    pub_url="https://example.com/paper",
                    pub_year="2024",
                    resume_from=[],
                )

        saved = self.fetcher._mid_paper_state["Paper"]
        self.assertEqual(saved["direct_resume_state"]["next_index"], 10)

    def test_direct_resume_merges_the_cached_prefix(self):
        """Resuming mid-list returns a suffix; the cached prefix must survive."""
        cached_prefix = [
            {"title": f"Cached-{idx}", "authors": "A", "venue": "V", "year": "2024",
             "url": f"c{idx}", "cites_id": f"cid-c{idx}"}
            for idx in range(10)
        ]
        suffix = [
            {"bib": {"title": f"New-{idx}", "author": ["A"], "venue": "V",
                     "pub_year": "2024"}, "pub_url": f"n{idx}", "cites_id": f"cid-n{idx}"}
            for idx in range(5)
        ]

        with patch.object(self.fetcher, "_iter_direct_citedby", return_value=iter(suffix)), \
             patch("sys.stdout", new_callable=StringIO):
            citations = self.fetcher._fetch_citations_with_progress(
                citedby_url="/scholar?cites=123",
                cache_path=None,
                title="Paper",
                num_citations=15,
                pub_url="https://example.com/paper",
                pub_year="2024",
                resume_from=cached_prefix,
                direct_resume_state={
                    "next_index": 10,
                    "source_scholar_total": 15,
                    "citedby_url": "/scholar?cites=123",
                },
            )

        titles = sorted(c["title"] for c in citations)
        self.assertEqual(titles, sorted(
            [c["title"] for c in cached_prefix] + [f"New-{idx}" for idx in range(5)]))

    def test_direct_resume_state_stays_absolute_when_a_resumed_scan_saves(self):
        """同轮续跑保存的 next_index 是列表里的绝对位置，不是后缀内的相对位置。"""
        cache_path = os.path.join(tempfile.gettempdir(), "paper-direct-resume-advance.json")
        cached_prefix = [
            {"title": f"Cached-{i}", "authors": "A", "venue": "V", "year": "2024",
             "url": f"c{i}", "cites_id": f"cid-c{i}"}
            for i in range(10)
        ]

        class ResumeThenInterrupt:
            def __init__(self):
                self.items = [
                    {"bib": {"title": f"New-{i}", "author": ["A"], "venue": "V",
                             "pub_year": "2024"}, "pub_url": f"n{i}",
                     "cites_id": f"cid-n{i}"}
                    for i in range(10)
                ]
                self.index = 0
                self._finished_current_page = False
                self._items_in_current_page = 0

            def __iter__(self):
                return self

            def __next__(self):
                if self.index >= 10:
                    raise KeyboardInterrupt()
                item = self.items[self.index]
                self.index += 1
                self._items_in_current_page = self.index
                self._finished_current_page = self.index == 10
                return item

        with patch.object(self.fetcher, "_iter_direct_citedby",
                          return_value=ResumeThenInterrupt()), \
             patch("sys.stdout", new_callable=StringIO):
            with self.assertRaises(KeyboardInterrupt):
                self.fetcher._fetch_citations_with_progress(
                    citedby_url="/scholar?cites=123",
                    cache_path=cache_path,
                    title="Paper",
                    num_citations=30,
                    pub_url="https://example.com/paper",
                    pub_year="2024",
                    resume_from=cached_prefix,
                    direct_resume_state={
                        "next_index": 10,
                        "source_scholar_total": 30,
                        "citedby_url": "/scholar?cites=123",
                    },
                )

        saved = self.fetcher._mid_paper_state["Paper"]
        self.assertEqual(saved["direct_resume_state"]["next_index"], 20,
                         "从位置 10 续抓了 10 行 → 下一个保存位置是 20")

    def test_fetch_citations_with_progress_partial_save_persists_direct_resume_state(self):
        cache_path = os.path.join(tempfile.gettempdir(), "paper-direct-partial-save.json")

        class InterruptAfterPageIterator:
            def __init__(self):
                self.items = [
                    {"bib": {"title": "First", "author": ["A"], "venue": "V", "pub_year": "2024"}, "pub_url": "u1"},
                    {"bib": {"title": "Second", "author": ["B"], "venue": "V", "pub_year": "2024"}, "pub_url": "u2"},
                ]
                self.index = 0
                self._finished_current_page = False

            def __iter__(self):
                return self

            def __next__(self):
                if self.index >= len(self.items):
                    raise KeyboardInterrupt()
                item = self.items[self.index]
                self.index += 1
                self._finished_current_page = self.index >= len(self.items)
                return item

        with patch.object(self.fetcher, "_iter_direct_citedby", return_value=InterruptAfterPageIterator()), \
             patch("sys.stdout", new_callable=StringIO):
            with self.assertRaises(KeyboardInterrupt):
                self.fetcher._fetch_citations_with_progress(
                    citedby_url="/scholar?cites=123",
                    cache_path=cache_path,
                    title="Paper",
                    num_citations=25,
                    pub_url="https://example.com/paper",
                    pub_year="2024",
                    resume_from=[{"title": "Cached", "authors": "A", "venue": "V", "year": "2024", "url": "u0"}],
                )

        saved = self.fetcher._mid_paper_state.get("Paper", {})

        # next_index is page-aligned so the retry re-fetches the whole page;
        # already-saved items in the cache serve as old_citations for dedup.
        self.assertEqual(saved["direct_resume_state"], {
            "next_index": 0,
            "source_scholar_total": 25,
            "citedby_url": "/scholar?cites=123",
        })

    def test_partial_save_records_direct_diagnostics_so_it_never_reads_as_complete(self):
        """A mid-scan snapshot must not reload as a finished 'year' fetch.

        Without the direct diagnostics the reloaded state inferred 'year' from the
        year_fetch_diagnostics every paper carries (histogram_total 0 in direct
        mode), so an interrupted 2/25 fetch looked COMPLETE and its remaining
        citations were never fetched.
        """
        from code.output_state import PaperFetchState

        cache_path = os.path.join(tempfile.gettempdir(), "paper-direct-partial-diag.json")

        class InterruptAfterTwo:
            def __init__(self):
                self.items = [
                    {"bib": {"title": "First", "author": ["A"], "venue": "V", "pub_year": "2024"}, "pub_url": "u1"},
                    {"bib": {"title": "Second", "author": ["B"], "venue": "V", "pub_year": "2024"}, "pub_url": "u2"},
                ]
                self.index = 0

            def __iter__(self):
                return self

            def __next__(self):
                if self.index >= len(self.items):
                    raise KeyboardInterrupt()
                item = self.items[self.index]
                self.index += 1
                return item

        with patch.object(self.fetcher, "_iter_direct_citedby", return_value=InterruptAfterTwo()), \
             patch("sys.stdout", new_callable=StringIO):
            with self.assertRaises(KeyboardInterrupt):
                self.fetcher._fetch_citations_with_progress(
                    citedby_url="/scholar?cites=123",
                    cache_path=cache_path,
                    title="Paper",
                    num_citations=25,
                    pub_url="https://example.com/paper",
                    pub_year="2024",
                    resume_from=[{"title": "Cached", "authors": "A", "venue": "V",
                                  "year": "2023", "url": "u0"}],
                )

        saved = self.fetcher._mid_paper_state.get("Paper", {})
        self.assertEqual(saved["fetch_strategy"], "direct")
        diagnostics = saved["direct_fetch_diagnostics"]
        self.assertIsInstance(diagnostics, dict)
        self.assertEqual(diagnostics["scholar_total"], 25)
        self.assertEqual(diagnostics["termination_reason"], "interrupted")
        self.assertLess(diagnostics["seen_total"], 25)

        state = PaperFetchState.from_dict(saved)
        self.assertEqual(state._infer_strategy_and_summary()[0], "direct")
        self.assertFalse(state.is_complete(25))
        self.assertTrue(state.need_fetch(25))

    def test_zero_histogram_year_diagnostics_no_longer_mean_year_mode(self):
        """**只有零 probe 的 year 诊断**时不许推断 year。

        每篇论文都带一份 `year_fetch_diagnostics`（direct 模式由缓存反推、`histogram_count`
        全为 0）—— 若"只要有 year 诊断就 year"，**缺 `fetch_strategy` 的 direct 快照**会被
        读成年模式，而 `is_data_complete('year')` 拿 `seen ≥ histogram_total(0)` 判为完整 ✗。
        现在退化成 `strategy is None` → `is_complete() == False` → 重新抓（安全方向 ✓）；
        有真实 probe（`histogram_count > 0` / `histogram_total > 0`）时仍推断 year ✓。
        """
        from code.output_state import PaperFetchState

        # ① 坏形状：缺 fetch_strategy + 零 probe 的 year 诊断 + 一份 direct 诊断
        broken = PaperFetchState.from_dict({
            "year_fetch_diagnostics": {"histogram_total": 0, "seen_total": 2, "dedup_count": 2},
            "year_records": [{"year": 2024, "histogram_count": 0, "seen_total": 2}],
            "direct_fetch_diagnostics": {"scholar_total": 25, "seen_total": 2},
        })
        self.assertEqual(broken._infer_strategy_and_summary()[0], "direct",
                         "有 direct 诊断时应落回 direct ✗")
        self.assertFalse(broken.is_complete(25), "缺证据的快照不许判为完整 ✗")

        # ② 连 direct 诊断也没有 → 策略未定 → 不完整（重新抓）
        unknown = PaperFetchState.from_dict({
            "year_fetch_diagnostics": {"histogram_total": 0, "seen_total": 0},
            "year_records": [{"year": 2024, "histogram_count": 0, "seen_total": 0}],
        })
        self.assertIsNone(unknown._infer_strategy_and_summary()[0])
        self.assertFalse(unknown.is_complete(25))

        # ③ 真实 probe（histogram_count > 0）仍然推断 year ✓
        real = PaperFetchState.from_dict({
            "year_records": [{"year": 2024, "histogram_count": 7, "seen_total": 7}],
            "year_fetch_diagnostics": {"histogram_total": 7, "seen_total": 7, "dedup_count": 7},
        })
        self.assertEqual(real._infer_strategy_and_summary()[0], "year")
        self.assertTrue(real.is_complete(7), "每年都覆盖自己的 probe → 完整 ✓")

        # ④ 汇总有非零 histogram_total 但没有 year_records（老形状）也算真实证据 ✓
        summary_only = PaperFetchState.from_dict({
            "year_fetch_diagnostics": {"histogram_total": 3, "seen_total": 3, "dedup_count": 3}})
        self.assertEqual(summary_only._infer_strategy_and_summary()[0], "year")

    def test_fetch_citations_with_progress_complete_save_clears_direct_resume_state(self):
        self.fetcher.save_every = 100
        cache_path = os.path.join(tempfile.gettempdir(), "paper-direct-complete-save.json")

        with patch.object(self.fetcher, "_iter_direct_citedby", return_value=iter([
            {"bib": {"title": "Only", "author": ["A"], "venue": "V", "pub_year": "2024"}, "pub_url": "u1"},
        ])), patch("sys.stdout", new_callable=StringIO):
            self.fetcher._fetch_citations_with_progress(
                citedby_url="/scholar?cites=123",
                cache_path=cache_path,
                title="Paper",
                num_citations=1,
                pub_url="https://example.com/paper",
                pub_year="2024",
                resume_from=[],
                direct_resume_state={
                    "mode": "direct",
            "next_index": 7,
                    "source_scholar_total": 1,
                    "citedby_url": "/scholar?cites=123",
                },
            )

        saved = self.fetcher._mid_paper_state.get("Paper", {})
        self.assertNotIn("direct_resume_state", saved)

    def test_fetch_citations_with_progress_direct_mode_passes_num_citations_to_scholarly(self):
        self.fetcher.save_every = 100
        seen_publications = []

        def fake_citedby(pub):
            seen_publications.append(dict(pub))
            return iter([
                {"bib": {"title": "Only", "author": ["A"], "venue": "V", "pub_year": "2024"}, "pub_url": "u1"},
            ])

        fetch_policy = {
            "strategy": "direct",
            "covered_years": 3,
            "avg_citations_per_year": 40,
            "pub_year": 2024,
            "reason": "low_average_per_year",
        }

        with patch.object(scholar_citation.scholarly, "citedby", side_effect=fake_citedby), \
             patch("sys.stdout", new_callable=StringIO):
            citations = self.fetcher._fetch_citations_with_progress(
                citedby_url="/scholar?cites=123",
                cache_path=os.path.join(tempfile.gettempdir(), "paper-direct-num-citations.json"),
                title="Paper",
                num_citations=120,
                pub_url="https://example.com/paper",
                pub_year="2024",
                resume_from=[],
                fetch_policy=fetch_policy,
            )

        self.assertEqual(len(citations), 1)
        self.assertEqual(len(seen_publications), 1)
        self.assertEqual(seen_publications[0]["num_citations"], 120)
        self.assertEqual(seen_publications[0]["citedby_url"], "/scholar?cites=123")

    def test_fetch_citations_with_progress_sets_direct_current_attempt_url_before_fetch(self):
        self.fetcher.save_every = 100
        self.fetcher._current_attempt_url = (
            "https://scholar.google.com/scholar?as_ylo=2026&as_yhi=2026&hl=en&as_sdt=2005&sciodt=0,5&cites=old&scipsc=&start=70"
        )

        def fake_iter(citedby_url, direct_resume_state=None, num_citations=0):
            self.assertEqual(num_citations, 120)
            self.assertEqual(
                self.fetcher._current_attempt_url,
                "https://scholar.google.com/scholar?cites=123",
            )
            raise RuntimeError("boom")
            yield

        fetch_policy = {
            "strategy": "direct",
            "covered_years": 3,
            "avg_citations_per_year": 40,
            "pub_year": 2024,
            "reason": "low_average_per_year",
        }

        with patch.object(self.fetcher, "_iter_direct_citedby", side_effect=fake_iter), \
             patch("sys.stdout", new_callable=StringIO):
            with self.assertRaisesRegex(RuntimeError, r"^boom$"):
                self.fetcher._fetch_citations_with_progress(
                    citedby_url="/scholar?cites=123",
                    cache_path=os.path.join(tempfile.gettempdir(), "paper-direct-current-url.json"),
                    title="Paper",
                    num_citations=120,
                    pub_url="https://example.com/paper",
                    pub_year="2024",
                    resume_from=[],
                    fetch_policy=fetch_policy,
                )

        self.assertEqual(self.fetcher._current_attempt_url, "https://scholar.google.com/scholar?cites=123")

    def test_fetch_citations_with_progress_resets_cached_year_counts_for_new_paper(self):
        resume_from = [
            {"title": "Current-2023", "authors": "A", "venue": "V1", "year": "2023", "url": "u1"},
            {"title": "Current-2024", "authors": "B", "venue": "V2", "year": "2024", "url": "u2"},
            {"title": "Current-NY", "authors": "C", "venue": "V3", "year": "N/A", "url": "u3"},
        ]
        self.fetcher._cached_year_counts = {2017: 3, 2018: 38, 2019: 107}
        observed = {}
        fetch_policy = {
            "strategy": "year",
            "covered_years": 8,
            "avg_citations_per_year": 25,
            "pub_year": 2017,
            "reason": "high_average_per_year",
        }

        def fake_fetch_by_year(citedby_url, old_citations, fresh_citations, save_progress,
                               num_citations, pub_year, prev_scholar_count, **kwargs):
            observed["cached_year_counts"] = dict(self.fetcher._cached_year_counts)
            observed["old_titles"] = [citation["title"] for citation in old_citations]
            return list(old_citations)

        with patch.object(self.fetcher, "_fetch_by_year", side_effect=fake_fetch_by_year), \
             patch("sys.stdout", new_callable=StringIO):
            citations = self.fetcher._fetch_citations_with_progress(
                citedby_url="/scholar?cites=456",
                cache_path=os.path.join(tempfile.gettempdir(), "paper-year-reset.json"),
                title="Next Paper",
                num_citations=80,
                pub_url="https://example.com/next-paper",
                pub_year="2017",
                resume_from=resume_from,
                fetch_policy=fetch_policy,
            )

        self.assertEqual(observed["cached_year_counts"], {2023: 1, 2024: 1})
        self.assertEqual(observed["old_titles"], ["Current-2023", "Current-2024", "Current-NY"])
        self.assertEqual(self.fetcher._cached_year_counts, {2023: 1, 2024: 1})
        self.assertEqual(citations, resume_from)

        self.fetcher.save_every = 100
        citedby_items = iter([
            {"bib": {"title": "Y2024", "author": ["A"], "venue": "V1", "pub_year": "2024"}, "pub_url": "u1"},
            {"bib": {"title": "Y2025", "author": ["B"], "venue": "V2", "pub_year": "2025"}, "pub_url": "u2"},
        ])
        fetch_policy = {
            "strategy": "direct",
            "covered_years": 4,
            "avg_citations_per_year": 15,
            "pub_year": 2023,
            "reason": "low_average_per_year",
        }

        with patch.object(scholar_citation.scholarly, "citedby", return_value=citedby_items), \
             patch.object(self.fetcher, "_fetch_by_year") as mock_fetch_by_year, \
             patch("sys.stdout", new_callable=StringIO) as fake_stdout:
            citations = self.fetcher._fetch_citations_with_progress(
                citedby_url="/scholar?cites=123",
                cache_path=os.path.join(tempfile.gettempdir(), "paper-direct-policy.json"),
                title="Paper",
                num_citations=60,
                pub_url="https://example.com/paper",
                pub_year="2023",
                resume_from=[],
                fetch_policy=fetch_policy,
            )

        output = fake_stdout.getvalue()
        self.assertEqual(len(citations), 2)
        mock_fetch_by_year.assert_not_called()
        self.assertIn("Direct fetch mode: no year probe, summary shown after fetch", output)

    def test_small_fetch_logs_year_comparison_without_revalidation(self):
        self.fetcher.save_every = 100

        citedby_items = iter([
            {"bib": {"title": "Y2024", "author": ["A"], "venue": "V1", "pub_year": "2024"}, "pub_url": "u1"},
            {"bib": {"title": "Y2025", "author": ["B"], "venue": "V2", "pub_year": "2025"}, "pub_url": "u2"},
            {"bib": {"title": "NoYear", "author": ["C"], "venue": "V3"}, "pub_url": "u3"},
        ])

        with patch.object(scholar_citation.scholarly, "citedby", return_value=citedby_items), \
             patch("sys.stdout", new_callable=StringIO) as fake_stdout:
            citations = self.fetcher._fetch_citations_with_progress(
                citedby_url="/scholar?cites=123",
                cache_path=os.path.join(tempfile.gettempdir(), "paper-small.json"),
                title="Small Paper",
                num_citations=3,
                pub_url="https://example.com/paper",
                pub_year="2024",
                resume_from=[],
            )

        output = fake_stdout.getvalue()
        self.assertEqual(len(citations), 3)
        self.assertIn("Direct fetch mode: no year probe, summary shown after fetch", output)
        self.assertIn("Direct fetch target: scholar_total=3, prev_scholar=0, cached_total=0", output)
        self.assertIn("Probe summary: none", output)
        self.assertIn("Probe totals: scholar_total=3, year_sum=0, missing_from_histogram=?", output)
        self.assertIn("Cache totals: cached_total=3, cached_year_sum=2, cached_unyeared=1, dedup_num=0", output)

    def test_incomplete_histogram_falls_back_to_pub_year(self):
        class FakeBar:
            def __init__(self, year, count):
                self.year = year
                self.count = count

            def get(self, key, default=None):
                if key == "data-year":
                    return str(self.year)
                if key == "data-count":
                    return str(self.count)
                return default

        class FakeSoup:
            def select(self, selector):
                return [
                    FakeBar(2024, 2),
                    FakeBar(2025, 3),
                ]

            def find_all(self, *args, **kwargs):
                return []

        nav = scholarly_mod.scholarly._Scholarly__nav
        nav._get_soup = lambda citedby_url: FakeSoup()
        original_probe = scholar_citation.PaperCitationFetcher._probe_citation_start_year

        with patch("sys.stdout", new_callable=StringIO) as fake_stdout:
            start_year = original_probe(
                self.fetcher,
                "/scholar?cites=123",
                num_citations=10,
                pub_year="2021",
            )

        output = fake_stdout.getvalue()
        self.assertEqual(start_year, 2021)
        self.assertEqual(self.fetcher._probed_year_counts, {2024: 2, 2025: 3})
        self.assertFalse(self.fetcher._probed_year_count_complete)
        self.assertEqual(sum(self.fetcher._probed_year_counts.values()), 5)
        self.assertIn("histogram incomplete", output)
        self.assertNotIn("Year histogram summary:", output)
        self.assertIn("pub_year=2021 (pub_year fallback applied)", output)

    def test_probe_citation_start_year_no_longer_waits_before_request(self):
        class FakeBar:
            def __init__(self, year, count):
                self.year = year
                self.count = count

            def get(self, key, default=None):
                if key == "data-year":
                    return str(self.year)
                if key == "data-count":
                    return str(self.count)
                return default

        class FakeSoup:
            def select(self, selector):
                return [FakeBar(2025, 1)]

            def find_all(self, *args, **kwargs):
                return []

        nav = scholarly_mod.scholarly._Scholarly__nav
        nav._get_soup = lambda citedby_url: FakeSoup()
        original_probe = scholar_citation.PaperCitationFetcher._probe_citation_start_year

        with patch("code.scholar_citation.time.sleep") as mock_sleep, \
             patch("sys.stdout", new_callable=StringIO) as fake_stdout:
            start_year = original_probe(
                self.fetcher,
                "/scholar?cites=123",
                num_citations=1,
                pub_year="2025",
            )

        output = fake_stdout.getvalue()
        self.assertEqual(start_year, 2025)
        mock_sleep.assert_not_called()
        self.assertNotIn("Probing citation year range (", output)

    def test_fetch_by_year_skips_years_with_zero_histogram_count(self):
        # probe={2024:0, 2025:2}: 2024 has zero count → skip; 2025 has deficit → fetch
        self.fetcher._probed_year_counts = {2024: 0, 2025: 2}
        self.fetcher._probed_year_count_complete = False
        self.fetcher._probe_citation_start_year = lambda citedby_url, fetch_ctx=None, num_citations=None, pub_year=None: 2024

        requests = []

        class FakeIterator:
            def __init__(self, nav, url):
                start = 0
                if "start=" in url:
                    start = int(url.split("start=")[1].split("&")[0])
                year = int(url.split("as_ylo=")[1].split("&")[0])
                self.items = ([{
                    "bib": {"title": f"Y{year}", "author": ["A"], "venue": f"V{year}", "pub_year": str(year)},
                    "pub_url": f"u{year}",
                }] if start == 0 else [])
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

        with patch.object(scholar_citation, "_SearchScholarIterator", FakeIterator), \
             patch.object(scholar_citation, "datetime") as fake_datetime:
            fake_datetime.now.return_value = types.SimpleNamespace(year=2025)
            citations = self.fetcher._fetch_by_year(
                citedby_url="/scholar?cites=123",
                old_citations=[],
                fresh_citations=[],
                save_progress=lambda complete, batch=None: None,
                num_citations=10,
                pub_year="2020",
                prev_scholar_count=0,
                allow_incremental_early_stop=False,
            )

        # 2024 probed=0 == cached=0 → skip；2025 probed=2 != cached=0 → fetch。
        # 假迭代器每页只给 1 条（年内应有 2 条），于是"走完却不够"会再走一次
        # （重走机制）—— 两次一样就到此为止，不会第三次。
        self.assertEqual(requests, [(2025, 0), (2025, 0)])
        self.assertEqual([c["title"] for c in citations], ["Y2025"])

    def test_incomplete_probe_uses_histogram_as_authority(self):
        # histogram is authoritative regardless of probe_complete;
        # only years with cached != probed are fetched
        self.fetcher._probed_year_counts = {2024: 1, 2025: 3, 2026: 2}
        self.fetcher._probed_year_count_complete = False
        self.fetcher._cached_year_counts = {2024: 1, 2025: 1, 2026: 2}
        self.fetcher._probe_citation_start_year = lambda citedby_url, fetch_ctx=None, num_citations=None, pub_year=None: 2024

        requests = []

        class FakeIterator:
            def __init__(self, nav, url):
                start = 0
                if "start=" in url:
                    start = int(url.split("start=")[1].split("&")[0])
                year = int(url.split("as_ylo=")[1].split("&")[0])
                self.items = ([{
                    "bib": {"title": f"Y{year}", "author": ["A"], "venue": f"V{year}", "pub_year": str(year)},
                    "pub_url": f"u{year}",
                }] if start == 0 else [])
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

        with patch.object(scholar_citation, "_SearchScholarIterator", FakeIterator), \
             patch.object(scholar_citation, "datetime") as fake_datetime, \
             patch("sys.stdout", new_callable=StringIO) as fake_stdout:
            fake_datetime.now.return_value = types.SimpleNamespace(year=2026)
            citations = self.fetcher._fetch_by_year(
                citedby_url="/scholar?cites=123",
                old_citations=[],
                fresh_citations=[],
                save_progress=lambda complete, batch=None: None,
                num_citations=10,
                pub_year="2020",
                prev_scholar_count=0,
            )

        output = fake_stdout.getvalue()
        # 2024: 1==1 skip; 2025: 1!=3 fetch（走完只 1 条 → 再走一次）; 2026: 2==2 skip
        self.assertEqual(requests, [(2025, 0), (2025, 0)])
        self.assertIn("Year 2024: skip (seen=1 >= probe=1)", output)  # per-year check, no global selective refresh

    def test_no_deficit_years_skips_all_years(self):
        self.fetcher._probed_year_counts = {2024: 1, 2025: 2}
        self.fetcher._probed_year_count_complete = False
        self.fetcher._cached_year_counts = {2024: 1, 2025: 2}
        self.fetcher._probe_citation_start_year = lambda citedby_url, fetch_ctx=None, num_citations=None, pub_year=None: 2024

        requests = []

        class FakeIterator:
            def __init__(self, nav, url):
                start = 0
                if "start=" in url:
                    start = int(url.split("start=")[1].split("&")[0])
                year = int(url.split("as_ylo=")[1].split("&")[0])
                self.items = ([{
                    "bib": {"title": f"Y{year}", "author": ["A"], "venue": f"V{year}", "pub_year": str(year)},
                    "pub_url": f"u{year}",
                }] if start == 0 else [])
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

        with patch.object(scholar_citation, "_SearchScholarIterator", FakeIterator), \
             patch.object(scholar_citation, "datetime") as fake_datetime, \
             patch("sys.stdout", new_callable=StringIO) as fake_stdout:
            fake_datetime.now.return_value = types.SimpleNamespace(year=2025)
            citations = self.fetcher._fetch_by_year(
                citedby_url="/scholar?cites=123",
                old_citations=[],
                fresh_citations=[],
                save_progress=lambda complete, batch=None: None,
                num_citations=10,
                pub_year="2020",
                prev_scholar_count=0,
            )

        output = fake_stdout.getvalue()
        # all years match histogram → fast-path skips everything
        self.assertEqual(requests, [])
        self.assertIn("Year 2025: skip (seen=2 >= probe=2)", output)

    def test_resume_logging_includes_year_context(self):
        self.fetcher._probed_year_counts = {2025: 3}
        self.fetcher._probed_year_count_complete = True
        self.fetcher._cached_year_counts = {2025: 1}
        self.fetcher._partial_year_start = {2025: 2}
        self.fetcher._probe_citation_start_year = lambda citedby_url, fetch_ctx=None, num_citations=None, pub_year=None: 2025

        requests = []

        class FakeIterator:
            def __init__(self, nav, url):
                start = 0
                if "start=" in url:
                    start = int(url.split("start=")[1].split("&")[0])
                year = int(url.split("as_ylo=")[1].split("&")[0])
                self.items = ([
                    {"bib": {"title": f"Skip-1-{year}", "author": ["A"], "venue": f"V{year}", "pub_year": str(year)}, "pub_url": f"u{year}-1"},
                    {"bib": {"title": f"Skip-2-{year}", "author": ["A"], "venue": f"V{year}", "pub_year": str(year)}, "pub_url": f"u{year}-2"},
                    {"bib": {"title": f"Y{year}", "author": ["A"], "venue": f"V{year}", "pub_year": str(year)}, "pub_url": f"u{year}"},
                ] if start == 0 else [])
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

        with patch.object(scholar_citation, "_SearchScholarIterator", FakeIterator), \
             patch.object(scholar_citation, "datetime") as fake_datetime, \
             patch("sys.stdout", new_callable=StringIO) as fake_stdout:
            fake_datetime.now.return_value = types.SimpleNamespace(year=2025)
            citations = self.fetcher._fetch_by_year(
                citedby_url="/scholar?cites=123",
                old_citations=[],
                fresh_citations=[],
                save_progress=lambda complete, batch=None: None,
                num_citations=10,
                pub_year="2020",
                prev_scholar_count=0,
                allow_incremental_early_stop=False,
            )

        output = fake_stdout.getvalue()
        self.assertEqual(requests, [(2025, 0)])
        self.assertEqual([c["title"] for c in citations], ["Y2025"])
        self.assertIn("    Partial resume points: 2025->2", output)
        self.assertIn("Year 2025: resuming from position 2 via page start 0 (skip first 2)", output)
        self.assertIn("Year 2025 status:", output)

    def test_materialize_citation_cache_overlays_fresh_on_incomplete_save(self):
        old_citations = [
            {"title": "Old-A", "authors": "A", "venue": "V", "year": "2024", "url": "old-a"},
            {"title": "Keep-B", "authors": "B", "venue": "V2", "year": "2023", "url": "old-b"},
        ]
        fresh_citations = [
            {"title": "Old-A", "authors": "A", "venue": "V", "year": "2024", "url": "new-a"},
            {"title": "Fresh-C", "authors": "C", "venue": "V3", "year": "2025", "url": "new-c"},
        ]

        materialized = self.fetcher._materialize_citation_cache(old_citations, fresh_citations, complete=False)

        self.assertEqual([c["title"] for c in materialized], ["Old-A", "Keep-B", "Fresh-C"])
        self.assertEqual(materialized[0]["url"], "new-a")

    def test_materialize_citation_cache_merges_when_complete_fetch_is_smaller(self):
        """A completed fetch that returns fewer rows must not delete cache rows.

        A full re-scan seeds the batch empty, so a truncated/blocked page comes
        back smaller than the cache; merging by identity keeps what was already
        collected instead of silently dropping it.
        """
        old_citations = [
            {"title": "Old-A", "authors": "A", "venue": "V", "year": "2024", "url": "old-a"},
            {"title": "Keep-B", "authors": "B", "venue": "V2", "year": "2023", "url": "old-b"},
        ]
        fresh_citations = [
            {"title": "Old-A", "authors": "A", "venue": "V", "year": "2024", "url": "new-a"},
        ]

        materialized = self.fetcher._materialize_citation_cache(old_citations, fresh_citations, complete=True)

        self.assertEqual([c["title"] for c in materialized], ["Old-A", "Keep-B"])
        self.assertEqual(materialized[0]["url"], "new-a")  # refreshed metadata wins

    def test_materialize_citation_cache_replaces_when_complete_fetch_is_not_smaller(self):
        old_citations = [
            {"title": "Stale-A", "authors": "A", "venue": "V", "year": "2024", "url": "old-a"},
        ]
        fresh_citations = [
            {"title": "Fresh-B", "authors": "B", "venue": "V2", "year": "2025", "url": "new-b"},
            {"title": "Fresh-C", "authors": "C", "venue": "V3", "year": "2026", "url": "new-c"},
        ]

        materialized = self.fetcher._materialize_citation_cache(old_citations, fresh_citations, complete=True)

        self.assertEqual(materialized, fresh_citations)

    def test_small_fetch_complete_replaces_old_cache_content(self):
        old_citations = [
            {"title": "Old-A", "authors": "A", "venue": "V", "year": "2024", "url": "old-a"},
            {"title": "Old-B", "authors": "B", "venue": "V2", "year": "2023", "url": "old-b"},
        ]
        fetched_items = [
            {"bib": {"title": "Old-A", "author": ["A"], "venue": "V", "pub_year": "2024"}, "pub_url": "new-a", "cites_id": "cid-old-a"},
            {"bib": {"title": "Fresh-C", "author": ["C"], "venue": "V3", "pub_year": "2025"}, "pub_url": "new-c", "cites_id": "cid-fresh-c"},
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = os.path.join(tmpdir, "paper.json")
            with patch.object(scholar_citation.scholarly, "citedby", return_value=iter(fetched_items)):
                citations = self.fetcher._fetch_citations_with_progress(
                    citedby_url="/scholar?cites=123",
                    cache_path=cache_path,
                    title="Paper",
                    num_citations=2,
                    pub_url="https://example.com/paper",
                    pub_year="2024",
                    resume_from=old_citations,
                    completed_years_in_current_run=[],
                    prev_scholar_count=2,
                )

            self.assertEqual([c["title"] for c in citations], ["Old-A", "Fresh-C"])
            self.assertEqual(citations[0]["url"], "new-a")
            saved = self.fetcher._mid_paper_state.get("Paper", {})
            self.assertEqual([c["title"] for c in saved["citations"]], ["Old-A", "Fresh-C"])
            self.assertEqual(saved["citations"][0]["url"], "new-a")
            self.assertEqual(saved["citations"][0]["cites_id"], "cid-old-a")
            self.assertEqual(saved["citations"][1]["cites_id"], "cid-fresh-c")

    def test_direct_fetch_first_fetch_does_not_stop_on_scholar_increase(self):
        fetched_items = [
            {"bib": {"title": "Fresh-A", "author": ["A"], "venue": "V", "pub_year": "2024"}, "pub_url": "new-a", "cites_id": "cid-a"},
            {"bib": {"title": "Fresh-B", "author": ["B"], "venue": "V2", "pub_year": "2025"}, "pub_url": "new-b", "cites_id": "cid-b"},
            {"bib": {"title": "Fresh-C", "author": ["C"], "venue": "V3", "pub_year": "2026"}, "pub_url": "new-c", "cites_id": "cid-c"},
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = os.path.join(tmpdir, "paper.json")
            with patch.object(scholar_citation.scholarly, "citedby", return_value=iter(fetched_items)), \
                 patch("sys.stdout", new_callable=StringIO) as fake_stdout:
                citations = self.fetcher._fetch_citations_with_progress(
                    citedby_url="/scholar?cites=123",
                    cache_path=cache_path,
                    title="Paper",
                    num_citations=44,
                    pub_url="https://example.com/paper",
                    pub_year="2024",
                    resume_from=[],
                    completed_years_in_current_run=[],
                    prev_scholar_count=0,
                )

        output = fake_stdout.getvalue()
        self.assertEqual([c["title"] for c in citations], ["Fresh-A", "Fresh-B", "Fresh-C"])
        self.assertNotIn("recovered Scholar increase", output)

    def test_direct_fetch_scholar_increase_uses_per_paper_new_count(self):
        fetched_items = [
            {"bib": {"title": "Cached-A", "author": ["A"], "venue": "V", "pub_year": "2024"}, "pub_url": "cached-a", "cites_id": "cid-a"},
            {"bib": {"title": "Fresh-B", "author": ["B"], "venue": "V2", "pub_year": "2025"}, "pub_url": "fresh-b", "cites_id": "cid-b"},
            {"bib": {"title": "Fresh-C", "author": ["C"], "venue": "V3", "pub_year": "2026"}, "pub_url": "fresh-c", "cites_id": "cid-c"},
        ]
        old_citations = [
            {"title": "Cached-A", "authors": "A", "venue": "V", "year": "2024", "url": "old-a", "cites_id": "cid-a"},
        ]
        self.fetcher._new_citations_count = 267

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = os.path.join(tmpdir, "paper.json")
            with patch.object(scholar_citation.scholarly, "citedby", return_value=iter(fetched_items)), \
                 patch("sys.stdout", new_callable=StringIO) as fake_stdout:
                citations = self.fetcher._fetch_citations_with_progress(
                    citedby_url="/scholar?cites=123",
                    cache_path=cache_path,
                    title="Paper",
                    num_citations=18,
                    pub_url="https://example.com/paper",
                    pub_year="2024",
                    resume_from=old_citations,
                    completed_years_in_current_run=[],
                    prev_scholar_count=0,
                )

        output = fake_stdout.getvalue()
        self.assertEqual([c["title"] for c in citations], ["Cached-A", "Fresh-B", "Fresh-C"])
        self.assertNotIn("Direct fetch: recovered Scholar increase (268 >= 18)", output)
        self.assertNotIn("Direct fetch: recovered Scholar increase", output)

    def test_direct_fetch_final_page_emits_single_progress_save(self):
        # Short page (3 items < SCHOLAR_PAGE_SIZE=10): save silently, no print.
        fetched_items = self._paged_direct_iterator([
            [
                {"bib": {"title": "Fresh-A", "author": ["A"], "venue": "V", "pub_year": "2024"}, "pub_url": "new-a", "cites_id": "cid-a"},
                {"bib": {"title": "Fresh-B", "author": ["B"], "venue": "V2", "pub_year": "2025"}, "pub_url": "new-b", "cites_id": "cid-b"},
                {"bib": {"title": "Fresh-C", "author": ["C"], "venue": "V3", "pub_year": "2026"}, "pub_url": "new-c", "cites_id": "cid-c"},
            ],
        ])

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = os.path.join(tmpdir, "paper.json")
            with patch.object(scholar_citation.scholarly, "citedby", return_value=fetched_items), \
                 patch("sys.stdout", new_callable=StringIO) as fake_stdout:
                citations = self.fetcher._fetch_citations_with_progress(
                    citedby_url="/scholar?cites=123",
                    cache_path=cache_path,
                    title="Paper",
                    num_citations=30,
                    pub_url="https://example.com/paper",
                    pub_year="2024",
                    resume_from=[],
                    completed_years_in_current_run=[],
                    prev_scholar_count=0,
                )

        output = fake_stdout.getvalue()
        self.assertEqual([c["title"] for c in citations], ["Fresh-A", "Fresh-B", "Fresh-C"])
        # Short page → no "Progress saved" print (saved silently)
        self.assertNotIn("Progress saved", output)

        # Full page (10 items == SCHOLAR_PAGE_SIZE): exactly one print with new format.
        page_of_10 = [
            {"bib": {"title": f"Item-{i}", "author": ["A"], "venue": "V", "pub_year": "2024"},
             "pub_url": f"u-{i}", "cites_id": f"cid-{i}"}
            for i in range(10)
        ]
        fetched_full = self._paged_direct_iterator([page_of_10])

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = os.path.join(tmpdir, "paper.json")
            with patch.object(scholar_citation.scholarly, "citedby", return_value=fetched_full), \
                 patch("sys.stdout", new_callable=StringIO) as fake_stdout:
                citations = self.fetcher._fetch_citations_with_progress(
                    citedby_url="/scholar?cites=123",
                    cache_path=cache_path,
                    title="Paper",
                    num_citations=30,
                    pub_url="https://example.com/paper",
                    pub_year="2024",
                    resume_from=[],
                    completed_years_in_current_run=[],
                    prev_scholar_count=0,
                )

        output = fake_stdout.getvalue()
        self.assertEqual(output.count("Progress saved:"), 1)
        self.assertIn("10 fetched this paper", output)
        self.assertIn("new this paper", output)

        fetched_items = [
            {"bib": {"title": "Fresh-A", "author": ["A"], "venue": "V", "pub_year": "2024"}, "pub_url": "new-a", "cites_id": "cid-a"},
            {"bib": {"title": "Fresh-B", "author": ["B"], "venue": "V2", "pub_year": "2025"}, "pub_url": "new-b", "cites_id": "cid-b"},
            {"bib": {"title": "Fresh-C", "author": ["C"], "venue": "V3", "pub_year": "2026"}, "pub_url": "new-c", "cites_id": "cid-c"},
        ]
        fetch_policy = {
            "strategy": "direct",
            "covered_years": 10,
            "avg_citations_per_year": 9.8,
            "pub_year": 2017,
            "reason": "low_average_per_year",
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = os.path.join(tmpdir, "paper.json")
            with patch.object(scholar_citation.scholarly, "citedby", return_value=iter(fetched_items)), \
                 patch.object(self.fetcher, "_fetch_by_year") as mock_fetch_by_year, \
                 patch("sys.stdout", new_callable=StringIO) as fake_stdout:
                citations = self.fetcher._fetch_citations_with_progress(
                    citedby_url="/scholar?cites=123",
                    cache_path=cache_path,
                    title="Paper",
                    num_citations=98,
                    pub_url="https://example.com/paper",
                    pub_year="2024",
                    resume_from=[],
                    completed_years_in_current_run=[],
                    prev_scholar_count=0,
                    fetch_policy=fetch_policy,
                )
                mock_fetch_by_year.assert_not_called()

            saved = self.fetcher._mid_paper_state.get("Paper", {})

        output = fake_stdout.getvalue()
        self.assertEqual([c["title"] for c in citations], ["Fresh-A", "Fresh-B", "Fresh-C"])
        # The fetch itself finished cleanly (no blocked page), so the attempt is
        # flagged complete; what is NOT complete is the data (3 of 98 rows).
        from code.output_state import PaperFetchState
        self.assertTrue(saved["complete_fetch_attempt"])
        self.assertFalse(PaperFetchState.from_dict(saved).is_complete(
            current_scholar_total=98, pub_year="2024"))
        self.assertEqual(saved["num_citations_on_scholar"], 98)
        self.assertEqual(saved["num_citations_cached"], 3)
        self.assertEqual(saved["num_citations_seen"], 3)
        self.assertEqual(
            saved["direct_fetch_diagnostics"],
            {
                    "scholar_total": 98,
                    "cached_total": 3,
                    "seen_total": 3,
                    "dedup_count": 0,
                    "termination_reason": "iterator_exhausted",
            },
        )
        self.assertIn("Direct fetch under-fetched", output)
        self.assertNotIn("Direct fetch: reached target", output)

    def test_direct_fetch_logs_materialized_totals_separately(self):
        fetched_items = [
            {"bib": {"title": "Fresh-A", "author": ["A"], "venue": "V", "pub_year": "2024"}, "pub_url": "new-a", "cites_id": "cid-a"},
            {"bib": {"title": "Fresh-B", "author": ["B"], "venue": "V2", "pub_year": "2025"}, "pub_url": "new-b", "cites_id": "cid-b"},
            {"bib": {"title": "Fresh-C", "author": ["C"], "venue": "V3", "pub_year": "2026"}, "pub_url": "new-c", "cites_id": "cid-c"},
        ]
        old_citations = [
            {"title": "Old-1", "authors": "A", "venue": "V", "year": "2020", "url": "old-1", "cites_id": "old-1"},
            {"title": "Old-2", "authors": "B", "venue": "V", "year": "2021", "url": "old-2", "cites_id": "old-2"},
            {"title": "Old-3", "authors": "C", "venue": "V", "year": "2022", "url": "old-3", "cites_id": "old-3"},
            {"title": "Old-4", "authors": "D", "venue": "V", "year": "2023", "url": "old-4", "cites_id": "old-4"},
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = os.path.join(tmpdir, "paper.json")
            with patch.object(scholar_citation.scholarly, "citedby", return_value=iter(fetched_items)), \
                 patch("sys.stdout", new_callable=StringIO) as fake_stdout:
                self.fetcher._fetch_citations_with_progress(
                    citedby_url="/scholar?cites=123",
                    cache_path=cache_path,
                    title="Paper",
                    num_citations=48,
                    pub_url="https://example.com/paper",
                    pub_year="2024",
                    resume_from=old_citations,
                    completed_years_in_current_run=[],
                    prev_scholar_count=48,
                )

        output = fake_stdout.getvalue()
        self.assertIn("Cache totals: cached_total=7", output)
        self.assertIn("Direct fetch totals: scholar_total=48, new=3, total_cached=7, seen_total=7", output)
        # direct 的诊断与 year 同口径：cached 是桶里行数，seen = max(游标, 桶大小)，
        # dedup 由 seen - cached 派生（3 条新行 < 4 条旧缓存 → 并集，不替换）。
        saved = self.fetcher._mid_paper_state["Paper"]
        self.assertEqual(saved["direct_fetch_diagnostics"], {
            "scholar_total": 48,
            "cached_total": 7,
            "seen_total": 7,
            "dedup_count": 0,
            "termination_reason": "iterator_exhausted",
        })

    def test_direct_fetch_recheck_does_not_early_stop(self):
        fetched_items = [
            {"bib": {"title": "Fresh-A", "author": ["A"], "venue": "V", "pub_year": "2024"}, "pub_url": "new-a", "cites_id": "cid-a"},
            {"bib": {"title": "Fresh-B", "author": ["B"], "venue": "V2", "pub_year": "2025"}, "pub_url": "new-b", "cites_id": "cid-b"},
            {"bib": {"title": "Fresh-C", "author": ["C"], "venue": "V3", "pub_year": "2026"}, "pub_url": "new-c", "cites_id": "cid-c"},
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = os.path.join(tmpdir, "paper.json")
            with patch.object(scholar_citation.scholarly, "citedby", return_value=iter(fetched_items)), \
                 patch("sys.stdout", new_callable=StringIO) as fake_stdout:
                citations = self.fetcher._fetch_citations_with_progress(
                    citedby_url="/scholar?cites=123",
                    cache_path=cache_path,
                    title="Paper",
                    num_citations=2,
                    pub_url="https://example.com/paper",
                    pub_year="2024",
                    resume_from=[],
                    completed_years_in_current_run=[],
                    prev_scholar_count=1,
                    force_year_rebuild=True,
                )

        output = fake_stdout.getvalue()
        self.assertEqual([c["title"] for c in citations], ["Fresh-A", "Fresh-B", "Fresh-C"])
        self.assertNotIn("stopping early", output)

        fetched_items = [
            {"bib": {"title": "Old-A", "author": ["A"], "venue": "V", "pub_year": "2024"}, "pub_url": "new-a", "cites_id": "cid-old-a"},
            {"bib": {"title": "Fresh-B", "author": ["B"], "venue": "V2", "pub_year": "2024"}, "pub_url": "new-b", "cites_id": "cid-fresh-b"},
            {"bib": {"title": "Fresh-C", "author": ["C"], "venue": "V3", "pub_year": "2025"}, "pub_url": "new-c", "cites_id": "cid-fresh-c"},
        ]
        pub = {"title": "Paper", "num_citations": 2}

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = os.path.join(tmpdir, "paper.json")
            with patch.object(scholar_citation.scholarly, "citedby", return_value=iter(fetched_items)):
                citations = self.fetcher._fetch_citations_with_progress(
                    citedby_url="/scholar?cites=123",
                    cache_path=cache_path,
                    title="Paper",
                    num_citations=2,
                    pub_url="https://example.com/paper",
                    pub_year="2024",
                    resume_from=[],
                    completed_years_in_current_run=[],
                    prev_scholar_count=2,
                    pub_obj=pub,
                    force_year_rebuild=True,
                )

            self.assertEqual(len(citations), 3)
            self.assertEqual(pub["num_citations"], 2)
            saved = self.fetcher._mid_paper_state.get("Paper", {})
            self.assertEqual(saved["num_citations_on_scholar"], 2)
            self.assertEqual(saved["direct_fetch_diagnostics"]["scholar_total"], 2)

        citations = [
            {"title": "Old-2024-A", "authors": "A", "venue": "V", "year": "2024", "url": "u1"},
            {"title": "Old-2024-B", "authors": "B", "venue": "V", "year": "2024", "url": "u2"},
            {"title": "Keep-2023", "authors": "C", "venue": "V", "year": "2023", "url": "u3"},
            {"title": "Keep-NY", "authors": "D", "venue": "V", "year": "N/A", "url": "u4"},
        ]
        refreshed_year = [
            {"title": "New-2024-A", "authors": "A", "venue": "V2", "year": "2024", "url": "u5"},
            {"title": "New-2024-B", "authors": "B", "venue": "V2", "year": "2024", "url": "u6"},
            {"title": "New-2024-C", "authors": "C", "venue": "V2", "year": "2024", "url": "u7"},
        ]

        merged = self.fetcher._replace_citation_year_bucket(citations, 2024, refreshed_year)

        self.assertEqual(
            [c["title"] for c in merged],
            ["Keep-2023", "Keep-NY", "New-2024-A", "New-2024-B", "New-2024-C"],
        )
        self.assertEqual(self.fetcher._year_count_map(merged), {2023: 1, 2024: 3})

    def test_direct_fetch_marks_empty_first_page_when_rows_expected(self):
        """Scholar reports 49 citations but the list returns no rows at all.

        That is an empty/unrecognised response, not an exhausted list, and it
        used to be recorded as a plain iterator_exhausted fetch — leaving the
        paper to be re-fetched silently forever with no clue why.
        """
        fetch_policy = {
            "strategy": "direct",
            "pub_year": 2020,
            "reason": "below_year_threshold",
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = os.path.join(tmpdir, "paper.json")
            with patch.object(scholar_citation.scholarly, "citedby", return_value=iter(())), \
                 patch("sys.stdout", new_callable=StringIO) as fake_stdout:
                citations = self.fetcher._fetch_citations_with_progress(
                    citedby_url="/scholar?oi=bibs&hl=en&cites=18333,70339",
                    cache_path=cache_path,
                    title="Paper",
                    num_citations=49,
                    pub_url="https://example.com/paper",
                    pub_year="2020",
                    resume_from=[],
                    completed_years_in_current_run=[],
                    prev_scholar_count=0,
                    fetch_policy=fetch_policy,
                )

            saved = self.fetcher._mid_paper_state.get("Paper", {})

        output = fake_stdout.getvalue()
        self.assertEqual(citations, [])
        self.assertEqual(
            saved["direct_fetch_diagnostics"]["termination_reason"], "empty_first_page")
        self.assertIn("Citation list returned 0 rows for scholar_total=49", output)
        self.assertIn("empty_first_page", output)
        self.assertIn("Direct fetch under-fetched", output)

    def test_direct_fetch_keeps_iterator_exhausted_for_genuinely_empty_list(self):
        """With no citations expected there is nothing suspicious to record."""
        fetch_policy = {
            "strategy": "direct",
            "pub_year": 2020,
            "reason": "below_year_threshold",
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = os.path.join(tmpdir, "paper.json")
            with patch.object(scholar_citation.scholarly, "citedby", return_value=iter(())), \
                 patch("sys.stdout", new_callable=StringIO) as fake_stdout:
                self.fetcher._fetch_citations_with_progress(
                    citedby_url="/scholar?cites=1,2",
                    cache_path=cache_path,
                    title="Paper",
                    num_citations=0,
                    pub_url="https://example.com/paper",
                    pub_year="2020",
                    resume_from=[],
                    completed_years_in_current_run=[],
                    prev_scholar_count=0,
                    fetch_policy=fetch_policy,
                )

            saved = self.fetcher._mid_paper_state.get("Paper", {})

        self.assertEqual(
            saved["direct_fetch_diagnostics"]["termination_reason"], "iterator_exhausted")
        self.assertNotIn("Citation list returned 0 rows", fake_stdout.getvalue())

    def test_cursor_steps_back_when_an_item_cannot_be_extracted(self):
        """A row that failed to parse must be re-read on retry, not skipped.

        _start_index drives both the page-aligned re-fetch URL and the in-page
        skip, so counting an item that was never saved made the retry resume one
        row too far and silently drop that citation.
        """
        from code.fetch_session import BatchFetchSession

        class FakeIterator:
            def __init__(self, items):
                self.items = list(items)
                self.index = 0
                self._finished_current_page = False
                self._items_in_current_page = 0

            def __iter__(self):
                return self

            def __next__(self):
                if self.index >= len(self.items):
                    self._finished_current_page = True
                    raise StopIteration
                item = self.items[self.index]
                self.index += 1
                self._items_in_current_page = self.index
                if self.index >= len(self.items):
                    self._finished_current_page = True
                return item

        seen_items = []

        def extract(citing, fallback_year=None):
            seen_items.append(citing)
            if citing == "Item-3" and seen_items.count("Item-3") == 1:
                raise ValueError("unparseable row")
            return {"title": citing, "authors": "A", "venue": "V",
                    "year": "2025", "url": "u"}

        fetcher = types.SimpleNamespace(
            _extract_citation_info=extract,
            _citation_identity_keys=lambda info: [f"title\t{info['title']}"],
        )
        items = [f"Item-{idx}" for idx in range(1, 6)]
        batch = BatchFetchSession(_url="/scholar?cites=1")

        with self.assertRaises(ValueError):
            batch.run(fetcher, iterator=FakeIterator(items), max_retries=0)

        # Two rows were saved, so a retry must resume at the third item.
        self.assertEqual([c["title"] for c in batch.citations], ["Item-1", "Item-2"])
        self.assertEqual(batch.start_index, 2)


if __name__ == '__main__':
    unittest.main()

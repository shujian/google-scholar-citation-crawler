#!/usr/bin/env python3
"""
Google Scholar Citation Crawler
- Fetches author profile (basic info, citation stats, publication list)
- Fetches per-paper citation lists with incremental caching and resume support
- Outputs JSON + Excel files

Run from the project root as a module (never as a file path — the package
directory is named ``code``, which would shadow the standard-library module of
the same name):

  python -m code.scholar_citation --author YOUR_AUTHOR_ID
  python -m code.scholar_citation --author "https://scholar.google.com/citations?user=YOUR_AUTHOR_ID&hl=en"
  python -m code.scholar_citation --author YOUR_AUTHOR_ID --limit 1 --skip 1

Proxy and other machine-local settings come from command-line arguments or from
``crawler_config.json`` (see ``code.config``); this program requires no
environment variable.  The two ``os.environ`` writes below happen before any
third-party import and exist purely for those libraries (selenium telemetry);
they are centralised in ``code.lib_env`` and never read back as configuration.
"""

from code.lib_env import configure_third_party_env, export_proxy_env  # noqa: E402

# Suppress Selenium telemetry before any other imports.  Importing ``code``
# already normalised NO_PROXY, which must happen before ``scholarly`` is
# imported: scholarly constructs an httpx.Client at import time, and httpx
# 0.27.2 raises InvalidURL on a bracketed IPv6 literal such as [::1] in
# NO_PROXY.
configure_third_party_env()

import re
import json
import os
import time
import sys
import argparse
import hashlib
import random
import traceback
from datetime import datetime
from scholarly import scholarly, ProxyGenerator
from scholarly._proxy_generator import MaxTriesExceededException
from scholarly.publication_parser import _SearchScholarIterator
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

from code.common import (
    DELAY_MAX,
    DELAY_MIN,
    MANDATORY_BREAK_EVERY_MAX,
    MANDATORY_BREAK_EVERY_MIN,
    MANDATORY_BREAK_MAX,
    MANDATORY_BREAK_MIN,
    MAX_RETRIES,
    SCHOLAR_PAGE_SIZE,
    SESSION_REFRESH_MAX,
    SESSION_REFRESH_MIN,
    STALL_AFTER_ATTEMPTS,
    TeeStream,
    YEAR_BASED_THRESHOLD,
    _scholar_request_url,
    extract_author_id,
    rand_delay,
    ensure_papers_root,
    resolve_cite_formats,
    resolve_renumber_papers,
    resolve_proxy_config,
    setup_proxy,
    write_json_atomic,
)
from code.citation_cache import (
    year_count_map as _cc_year_count_map,
    normalize_year_count_map as _cc_normalize_year_count_map,
    dump_year_count_map as _cc_dump_year_count_map,
    build_year_fetch_diagnostics as _cc_build_year_fetch_diagnostics,
    normalize_year_fetch_diagnostics as _cc_normalize_year_fetch_diagnostics,
    is_unknown_year,
    year_records_gap as _cc_year_records_gap,
    year_records_shortfall_years as _cc_year_records_shortfall_years,
)
from code.citation_strategy import (
    normalize_pub_year as _cs_normalize_pub_year,
    resolve_citation_fetch_policy as _cs_resolve_citation_fetch_policy,
    selective_refresh_candidate_years as _cs_selective_refresh_candidate_years,
    build_citation_count_summary as _cs_build_citation_count_summary,
    format_year_fetch_diagnostics_summary as _cs_format_year_fetch_diagnostics_summary,
)
from code.citation_identity import (
    normalize_cites_id as _ci_normalize_cites_id,
    normalize_identity_part as _ci_normalize_identity_part,
    citation_identity_keys as _ci_citation_identity_keys,
    citation_identity_key as _ci_citation_identity_key,
    citation_output_identity_keys as _ci_citation_output_identity_keys,
    extract_citation_info as _ci_extract_citation_info,
    refresh_venue_keys as _ci_refresh_venue_keys,
)
from code.citation_io import (
    load_citation_cache as _cio_load_citation_cache,
    derive_citation_cache_state as _cio_derive_citation_cache_state,
    resolve_citation_status_from_state as _cio_resolve_citation_status_from_state,
    save_citations_xlsx as _cio_save_citations_xlsx,
)
from code.output_state import (
    PaperFetchState,
    PaperState,
    index_year_records as _os_index_year_records,
    load_paper_states as _os_load_paper_states,
    resync_year_record_counts as _os_resync_year_record_counts,
    resolve_citation_status_from_output as _os_resolve_citation_status_from_output,
    to_paper_fetch_state,
)
from code.pub_info import PubInfo
from code.config import CURL_RETRY_AFTER_HOURS as _CURL_RETRY_AFTER_HOURS
from code.config import LOG_ARCHIVE_DIRNAME, LOG_KEEP_RUNS
from code.log_utils import (INFO, get_logger, line_logger, prune_run_logs,
                               run_log, setup_logging)
from code import cite_format as _cite_format

#: `enrich_citations_with_cite_formats()` 的统计键 —— 本轮累计用同一套名字。
_CITE_STAT_KEYS = ('total', 'with_cid', 'missing_cid', 'skipped_complete',
                   'cache_hits', 'fetched', 'unavailable', 'failed', 'resolved')
from code.venue_quality import (
    citation_needs_cite_dialog as _vq_citation_needs_cite_dialog,
)

from code.papers_maintenance import run_for_output as run_papers_maintenance
from code.papers_maintenance import report_applied as report_papers_maintenance
from code.papers_maintenance import report_leftovers as report_papers_leftovers

from code.citation_index import (assign_entry_indices, write_cite_files,
                                 write_citations_meta_for_pub)

logger = get_logger(__name__)

from code.author_fetcher import AuthorProfileFetcher  # noqa: F401
from code.interactive import (
    inject_cookies_from_curl as _int_inject_cookies,
    load_curl_from_file as _int_load_curl_from_file,
    prompt_first_curl as _int_prompt_first_curl,
    try_browser_harvest as _int_try_browser_harvest,
    try_interactive_captcha as _int_try_interactive_captcha,
    wait_proxy_switch as _int_wait_proxy_switch,
)
from code.scholarly_session import (  # noqa: F401
    SessionContext,
    CiteDialogsStalled as _CiteDialogsStalled,
    reset_break_counter as _ss_reset_break_counter,
    patch_scholarly as _ss_patch_scholarly,
    refresh_scholarly_session as _ss_refresh_scholarly_session,
    probe_citation_start_year as _ss_probe_citation_start_year,
)
import code.citation_fetch as _cf


# ============================================================
# Paper Citation Fetcher
# ============================================================

class PaperCitationFetcher:
    def __init__(self, author_id, output_dir=".",
                 limit=None, skip=0, save_every=10,
                 fetch_mode='normal',
                 interactive_captcha=False,
                 delay_scale=1.0,
                 cite_formats=None):
        self.author_id = author_id
        self.output_dir = output_dir
        self.limit = limit
        self.skip = skip
        self.save_every = save_every
        self.fetch_mode = fetch_mode
        self.interactive_captcha = interactive_captcha
        # One Cite-dialog request per citing entry
        # is thousands of requests on a real profile, so a normal run must not
        # start paying for it.  See code/cite_format.py.
        # On by default (see code.config.CITE_FORMATS): the Cite dialog is the only
        # source of a citing paper's full author list and untruncated venue, so new
        # data must carry it unless the caller opts out.
        # None = 没有显式指定：交给配置解析（默认**关闭**，见 code/config.py:CITE_FORMATS）。
        self.cite_formats = resolve_cite_formats(cite_formats)[0]
        self._captcha_solved_count = 0
        self._delay_scale = delay_scale
        self._injected_cookies = {}
        self._injected_header_overrides = {}
        self._session_patched = False
        self._run_start_time = time.time()
        self._new_citations_count = 0
        self._run_new_citations_total = 0
        self._papers_fetched_count = 0
        # Cite 对话框的本轮累计：逐页钩子与保存时的兜底段都加进来，Run summary 里报
        # "这一轮到底下载了多少 cite"。
        self._cite_stats = {key: 0 for key in _CITE_STAT_KEYS}
        self._cite_files_written = 0
        self._cite_files_unchanged = 0

        # Paths
        self.profile_json = os.path.join(output_dir, f"author_{author_id}_profile.json")
        self.out_json = os.path.join(output_dir, f"author_{author_id}_paper_citations.json")
        self.out_xlsx = os.path.join(output_dir, f"author_{author_id}_paper_citations.xlsx")
        # 阶段性交接：每处理完一篇就把**该篇**的 meta / cite 文件落盘。
        # 不写 `*.partial.json` 全量快照：下游没有人读它，而它不带 `_fetch_state`，当不了
        # 续跑账本，代价却是每篇重写 ~10 MB。
        self._checkpoint_entries = {}
        self._checkpointed = set()
        # 只在**真实主循环**里启用：直接调 `_save_output()` 的测试不应在仓库根留下产物文件
        self._checkpoint_enabled = False
        self._checkpoint_prev = None
        self._product_entries = None
        self._checkpoint_publications = []
        self._checkpoint_results = []
        self._baseline_titles = set()
        self._updated_titles = set()
        self._dirty_titles = set()
        self._curl_save_path = os.path.join(output_dir, "curl.txt")

        # Session context shared with the scholarly patch layer
        self._session_ctx = SessionContext(
            author_id=author_id,
            delay_scale=delay_scale,
            interactive_captcha=interactive_captcha,
            injected_cookies=self._injected_cookies,
            injected_header_overrides=self._injected_header_overrides,
        )

    def _patch_scholarly(self):
        """Install scholarly patches via SessionContext."""
        sctx = self._session_ctx
        sctx.refresh_session_fn = self._refresh_scholarly_session
        sctx.try_interactive_captcha_fn = self._try_interactive_captcha
        sctx.wait_proxy_switch_fn = self._wait_proxy_switch
        sctx.wait_status_fn = self._wait_status
        sctx.format_year_count_summary_fn = self._format_year_count_summary
        sctx.format_year_set_summary_fn = self._format_year_set_summary
        _ss_patch_scholarly(sctx)
        # Sync back attributes that pre-existing code accesses directly on self
        self._curl_header_allowlist = sctx.curl_header_allowlist
        self._last_scholar_url = sctx.last_scholar_url
        self._total_page_count = sctx.total_page_count
        self._next_break_at = sctx.next_break_at
        self._next_refresh_at = sctx.next_refresh_at
        # Year-segment state belongs to citation_fetch.YearFetchSession; the
        # fetch engine overwrites this per paper.
        self._completed_year_segments = set()
        self._session_patched = True
        self._install_page_cite_hook()      # 逐页取 Cite 对话框
        self._run_start_time = time.time()

        # Auto-load saved cookies from previous session
        saved_curl = _int_load_curl_from_file(self._curl_save_path)
        if saved_curl:
            run_log.info(f"Loading saved cookies from {self._curl_save_path}",
                         module="http", indent=1)
            self._inject_cookies_from_curl(saved_curl)
        else:
            # Prompt once on first Scholar request (only in interactive TTY sessions)
            sctx.first_page_prompt_fn = lambda: _int_prompt_first_curl(
                inject_fn=self._inject_cookies_from_curl,
                harvest_fn=self._harvest_cookies_from_browser,
            )


    def _install_page_cite_hook(self):
        """挂上"逐页取 Cite 对话框"的钩子（逐页粒度）。

        `citation_fetch` 每抓完一页就调它一次（direct 与 year 两种模式都有 `on_page_complete`），
        这里只挑**本页里还没取过、且判据说值得取**的行去问 Cite 对话框 —— 已取过的行会被
        `citation_needs_cite_dialog()` 判为"不用抓"（已保存 bib 与线上 venue 一致 / venue 已完整
        且作者已全名），所以同一行不会重复发请求；缓存也照旧复用。

        `_enrich_cite_formats()` 的**批量**那一段保留作**兜底**：覆盖逐页路径没碰到的行
        （resume、换年份段、当时还缺 venue 信息的行）—— 于是"一条都不漏"仍然成立。

        关掉对话框（`--no-cite-formats` / 配置）时钩子为 None，抓取路径行为与从前完全一致。
        """
        if not getattr(self, 'cite_formats', False):
            self._on_citations_page = None
            return
        cache_path = os.path.join(self.output_dir, _cite_format.CACHE_FILENAME)

        def _on_citations_page(page_rows):
            try:
                from code.venue_quality import citation_needs_cite_dialog
                rows = [c for c in (page_rows or [])
                        if isinstance(c, dict) and not c.get('cite')
                        and citation_needs_cite_dialog(c)]
                if not rows:
                    return
                nav = getattr(scholarly, '_Scholarly__nav', None)
                stats = _cite_format.enrich_citations_with_cite_formats(
                    rows,
                    cache_path=cache_path,
                    get_soup=getattr(nav, '_get_soup', None),
                    get_page=getattr(nav, '_get_page', None),
                    # Per-row lines only appear when a row cannot be resolved
                    # (success is silent), so they go to the run log instead of
                    # being swallowed: the 404 verdict names the row, and the
                    # batch step at save time may never reach that row.
                    print_fn=line_logger(INFO, "cite", indent=2),
                )
                self._accumulate_cite_stats(stats)
                # 成功是静默的（逐行只有失败才打），所以这里给每页一条结论行：
                # 屏幕上能看出"这一页的对话框到底成没成"，日志文件里还有逐行细节。
                run_log.info(
                    f"cite on this page: {stats['resolved']}/{len(rows)} resolved "
                    f"(fetched {stats['fetched']}, cached {stats['cache_hits']}), "
                    f"{stats['unavailable']} skipped (404), {stats['failed']} failed",
                    module="cite", indent=1)
            except Exception as e:      # 坏一条不许影响抓取（与批量段同口径）
                run_log.warn(f"per-page citation-format step failed: "
                             f"{type(e).__name__}: {e}", module="cite", indent=1)

        self._on_citations_page = _on_citations_page

    @staticmethod
    def _year_count_map(citations):
        return _cc_year_count_map(citations)

    @staticmethod
    def _normalize_year_count_map(year_counts):
        return _cc_normalize_year_count_map(year_counts)

    @staticmethod
    def _dump_year_count_map(year_counts):
        return _cc_dump_year_count_map(year_counts)

    @staticmethod
    def _build_year_fetch_diagnostics(year, histogram_count, cached_total, dedup_count, termination_reason,
                                      short_attempts=0, stalled=False, stalled_probe=0):
        return _cc_build_year_fetch_diagnostics(year, histogram_count, cached_total, dedup_count,
                                                termination_reason, short_attempts,
                                                stalled, stalled_probe)

    @staticmethod
    def _normalize_year_fetch_diagnostics(year_fetch_diagnostics):
        return _cc_normalize_year_fetch_diagnostics(year_fetch_diagnostics)

    @staticmethod
    def _normalize_direct_resume_state(state):
        return _cf._normalize_direct_resume_state(state)
    @staticmethod
    def _direct_resume_log_suffix(state):
        return _cf._direct_resume_log_suffix(state)
    @staticmethod
    def _build_direct_resume_state(next_index, scholar_total, citedby_url):
        return _cf._build_direct_resume_state(next_index, scholar_total, citedby_url)
    @staticmethod
    def _page_aligned_start(index):
        return _cf._page_aligned_start(index)
    @staticmethod
    def _append_start_param(citedby_url, start):
        return _cf._append_start_param(citedby_url, start)
    @staticmethod
    def _direct_request_url(citedby_url, direct_resume_state=None):
        return _cf._direct_request_url(citedby_url, direct_resume_state)
    @staticmethod
    def _wrap_direct_citedby_iterator(iterator, in_page_skip=0):
        return _cf._wrap_direct_citedby_iterator(iterator, in_page_skip)
    def _iter_direct_citedby(self, citedby_url, direct_resume_state=None, num_citations=0):
        return _cf._iter_direct_citedby(citedby_url, direct_resume_state, num_citations,
                                        fetcher=self)
    @staticmethod
    def _build_direct_fetch_diagnostics(scholar_total, cached_total, seen_total, dedup_count, termination_reason):
        return _cf._build_direct_fetch_diagnostics(scholar_total, cached_total, seen_total, dedup_count, termination_reason)
    @staticmethod
    def _direct_fetch_diagnostics_message(diagnostics, prefix="Direct fetch summary "):
        return _cf._direct_fetch_diagnostics_message(diagnostics, prefix=prefix)
    @staticmethod
    def _effective_scholar_total(pub):
        return int(pub.get('num_citations', 0) or 0)

    @staticmethod
    def _citation_year_value(citation):
        year = citation.get('year', 'N/A') if citation else 'N/A'
        if year in (None, '', 'N/A', 'NA'):
            return None
        try:
            return int(year)
        except (TypeError, ValueError):
            return None

    def _replace_citation_year_bucket(self, citations, year, refreshed_year_citations):
        kept = [c for c in citations if self._citation_year_value(c) != year]
        return kept + list(refreshed_year_citations)

    def _overlay_citations_by_identity(self, base_citations, refreshed_citations):
        refreshed_map = {}
        refreshed_primary_keys = []
        for citation in refreshed_citations:
            keys = self._citation_identity_keys(citation)
            primary_key = keys[0]
            refreshed_primary_keys.append(primary_key)
            for key in keys:
                refreshed_map[key] = citation
        merged = []
        used_primary_keys = set()
        for citation in base_citations:
            replacement = None
            replacement_key = None
            for key in self._citation_identity_keys(citation):
                if key in refreshed_map:
                    replacement = refreshed_map[key]
                    replacement_key = self._citation_identity_key(replacement)
                    break
            if replacement is not None:
                merged.append(replacement)
                used_primary_keys.add(replacement_key)
            else:
                merged.append(citation)
        for citation, primary_key in zip(refreshed_citations, refreshed_primary_keys):
            if primary_key not in used_primary_keys:
                merged.append(citation)
                used_primary_keys.add(primary_key)
        return merged

    def _materialize_citation_cache(self, old_citations, fresh_citations, complete,
                                    authoritative=False):
        # A completed fetch is authoritative only while it returns at least as
        # many rows as the cache.  A smaller result means the scan was truncated
        # (blocked/short page, lossy year filter), so merge by identity instead
        # of replacing: dropping rows we already collected is never correct.
        # *authoritative* says the caller already decided per bucket (year mode
        # rebuilds each year itself), so its list stands even when it is smaller.
        if complete and (authoritative or len(fresh_citations) >= len(old_citations or [])):
            return list(fresh_citations)
        return self._overlay_citations_by_identity(old_citations, fresh_citations)

    def _materialize_year_fetch_citations(self, old_citations, refreshed_year_buckets,
                                          refreshed_unyeared=None):
        materialized = list(old_citations)
        touched_years = sorted(year for year in refreshed_year_buckets.keys() if year is not None)
        for year in touched_years:
            materialized = self._replace_citation_year_bucket(
                materialized,
                year,
                refreshed_year_buckets.get(year, []),
            )
        if refreshed_unyeared is not None:
            materialized = self._replace_citation_year_bucket(materialized, None, refreshed_unyeared)
        return materialized

    @staticmethod
    def _citation_year_buckets(citations):
        buckets = {}
        for citation in citations:
            year = PaperCitationFetcher._citation_year_value(citation)
            buckets.setdefault(year, []).append(citation)
        return buckets

    @staticmethod
    def _normalize_pub_year(pub_year, current_year):
        return _cs_normalize_pub_year(pub_year, current_year)

    @classmethod
    def _resolve_citation_fetch_policy(cls, num_citations, pub_year, current_year=None):
        return _cs_resolve_citation_fetch_policy(num_citations, pub_year, YEAR_BASED_THRESHOLD, current_year)

    @staticmethod
    def _selective_refresh_candidate_years(cached_year_counts, probed_year_counts,
                                           year_range, partial_year_start=None,
                                           probe_complete=False,
                                           year_fetch_diagnostics=None):
        return _cs_selective_refresh_candidate_years(
            cached_year_counts, probed_year_counts, year_range,
            partial_year_start=partial_year_start,
            probe_complete=probe_complete,
            year_fetch_diagnostics=year_fetch_diagnostics,
        )

    @staticmethod
    def _build_citation_count_summary(citations, scholar_total=None, probed_year_counts=None,
                                      probe_complete=False, dedup_count=0,
                                      year_fetch_diagnostics=None):
        return _cs_build_citation_count_summary(
            citations, scholar_total=scholar_total,
            probed_year_counts=probed_year_counts,
            probe_complete=probe_complete,
            dedup_count=dedup_count,
            year_fetch_diagnostics=year_fetch_diagnostics,
        )


    @staticmethod
    def _format_year_fetch_diagnostics_summary(year_fetch_diagnostics):
        return _cs_format_year_fetch_diagnostics_summary(year_fetch_diagnostics)

    @staticmethod
    def _year_fetch_log_message(year_fetch_diagnostics):
        return (
            'Year fetch comparisons: '
            f"{PaperCitationFetcher._format_year_fetch_diagnostics_summary(year_fetch_diagnostics)}"
        )

    @staticmethod
    def _filter_citations_with_year(citations):
        return [
            citation for citation in (citations or [])
            if PaperCitationFetcher._citation_year_value(citation) is not None
        ]

    def _resolve_refresh_strategy(self, pub, cached, cache_status, citedby_url=None,
                                  paper_state=None):
        num_citations = pub['num_citations']
        fetch_policy = self._resolve_citation_fetch_policy(num_citations, pub.get('year', 'N/A'))
        if cache_status in ('missing', None):
            return {
                'mode': 'first_fetch',
                'resume_from': [],
                'completed_years_in_current_run': [],
                'partial_year_start': {},
                'saved_dedup_count': 0,
                'prev_scholar_count': 0,
                'allow_incremental_early_stop': True,
                'force_year_rebuild': False,
                'selective_refresh_years': None,
                'rehydrated_year_fetch_diagnostics': None,
                'action': 'first fetch',
                'fetch_policy': fetch_policy,
                'direct_resume_state': None,
            }

        resume_from = cached.get('citations', [])
        saved_dedup_count = 0  # always reset per run; dedup is not cumulative across runs
        # Prefer PaperFetchState for stored diagnostics; fall back to cached dict.
        pst = to_paper_fetch_state(paper_state)
        if pst:
            direct_fetch_diagnostics = pst.direct_fetch_diagnostics or {}
            old_scholar = pst.num_citations_on_scholar or 0
        else:
            direct_fetch_diagnostics = cached.get('direct_fetch_diagnostics') or {}
            old_scholar = cached.get('num_citations_on_scholar', cached.get('num_citations_cached', 0))
        try:
            old_scholar_known = int(old_scholar)
        except (TypeError, ValueError):
            old_scholar_known = None
        completed_years_in_current_run = cached.get(
            'completed_years_in_current_run',
            cached.get('completed_years', []),
        )
        partial_year_start = {}
        force_year_rebuild = (self.fetch_mode == 'exact')
        selective_refresh_years = None
        # Resume an interrupted year segment from where it stopped.  The offset is
        # persisted with the fetch state (see PaperFetchState.partial_year_start),
        # so an interrupted run no longer restarts the year at item 0.  Read it
        # from the PaperFetchState when one was passed, else from the cached dict
        # (the same-run retry path passes the cache snapshot).
        if pst and pst.partial_year_start:
            partial_year_start = dict(pst.partial_year_start)
        else:
            cached_pst = to_paper_fetch_state(cached)
            if cached_pst and cached_pst.partial_year_start:
                partial_year_start = dict(cached_pst.partial_year_start)
        # Build per-year diagnostics from year_records (PaperFetchState.to_dict()
        # already includes this field).  year_records is a list of per-year dicts;
        # convert to {year: diag} map for fetch_by_year skip logic.
        rehydrated_year_fetch_diagnostics = None
        # Read per-year diagnostics from PaperFetchState when available.
        if pst and pst.year_records:
            per_year = _os_index_year_records(pst.year_records)
            rehydrated_year_fetch_diagnostics = self._normalize_year_fetch_diagnostics(per_year) or None
        # Fallback: read from cached dict (same-run retry may lack PaperFetchState).
        if not rehydrated_year_fetch_diagnostics:
            year_records = cached.get('year_records')
            if isinstance(year_records, list) and year_records:
                per_year = _os_index_year_records(year_records)
                rehydrated_year_fetch_diagnostics = self._normalize_year_fetch_diagnostics(per_year) or None
        if not rehydrated_year_fetch_diagnostics:
            year_fetch_diag = cached.get('year_fetch_diagnostics')
            if isinstance(year_fetch_diag, dict):
                rehydrated_year_fetch_diagnostics = self._normalize_year_fetch_diagnostics(year_fetch_diag) or None
        # When transitioning from direct to year mode the cache has no year
        # diagnostics yet.  Synthesise per-year entries from the cached
        # citations so the year fetch path knows which years are already
        # covered and only probes / fetches what is missing.
        if fetch_policy['strategy'] == 'year' and not rehydrated_year_fetch_diagnostics and resume_from:
            year_counts = self._year_count_map(resume_from)
            if year_counts:
                synthesized = {}
                for year, count in sorted(year_counts.items()):
                    synthesized[year] = self._build_year_fetch_diagnostics(
                        year, count, count, 0, 'direct_to_year_migration',
                    )
                rehydrated_year_fetch_diagnostics = self._normalize_year_fetch_diagnostics(synthesized)
        allow_incremental_early_stop = True
        mode = 'fetch'
        direct_resume_state = None
        completed_years_in_current_run = []
        # Drop unyeared cached citations for every year-based fetch:
        # unyeared entries have no year bucket to diff against histogram data.
        drop_cached_unyeared = fetch_policy['strategy'] == 'year'
        # Derive seen total from diagnostics summary.
        num_seen = None
        if fetch_policy['strategy'] == 'year':
            if pst and pst.year_fetch_diagnostics:
                num_seen = pst.year_fetch_diagnostics.get('seen_total')
            else:
                yfd_summary = cached.get('year_fetch_diagnostics') or {}
                num_seen = yfd_summary.get('seen_total')
        else:
            if pst and pst.direct_fetch_diagnostics:
                num_seen = pst.direct_fetch_diagnostics.get('seen_total')
            else:
                dfd_summary = cached.get('direct_fetch_diagnostics') or {}
                num_seen = dfd_summary.get('seen_total')
        try:
            num_seen = int(num_seen) if num_seen is not None else None
        except (TypeError, ValueError):
            num_seen = None
        seen_str = f", seen={num_seen}" if num_seen is not None else ""

        if old_scholar_known is not None and old_scholar_known != num_citations:
            unyeared_note = "; drop unyeared" if drop_cached_unyeared else ""
            action = (f"fetch ({len(resume_from)} cached{seen_str}, "
                      f"scholar {old_scholar} -> {num_citations}{unyeared_note})")
        else:
            unyeared_note = "; drop unyeared" if drop_cached_unyeared else ""
            if fetch_policy['strategy'] == 'year':
                action = (f"fetch ({len(resume_from)} cached{seen_str}, "
                          f"scholar={num_citations} unchanged; recheck by year{unyeared_note})")
            else:
                action = (f"fetch ({len(resume_from)} cached{seen_str}, "
                          f"scholar={num_citations} unchanged; recheck (direct){unyeared_note})")

        if drop_cached_unyeared:
            resume_from = self._filter_citations_with_year(resume_from)

        if cached.get('direct_resume_state') is not None and fetch_policy['strategy'] == 'direct':
            action = f"{action}; direct fetch restarts from head"

        direct_resume_state = None

        return {
            'mode': mode,
            'resume_from': resume_from,
            'completed_years_in_current_run': completed_years_in_current_run,
            'partial_year_start': partial_year_start,
            'saved_dedup_count': saved_dedup_count,
            'prev_scholar_count': old_scholar,
            'allow_incremental_early_stop': allow_incremental_early_stop,
            'force_year_rebuild': force_year_rebuild,
            'selective_refresh_years': selective_refresh_years,
            'rehydrated_year_fetch_diagnostics': rehydrated_year_fetch_diagnostics,
            'action': action,
            'fetch_policy': fetch_policy,
            'direct_resume_state': direct_resume_state,
        }

    @staticmethod
    def _refresh_scholarly_session():
        """Soft session reset (delegated to code.scholarly_session)."""
        _ss_refresh_scholarly_session()

    def _probe_citation_start_year(self, citedby_url, fetch_ctx=None, num_citations=None, pub_year=None):
        """Probe Scholar to determine the earliest citation year (delegated).

        If fetch_ctx is provided (a FetchContext), probe results are written
        directly to it so callers don't need a separate sync step.
        """
        session_ctx = self._session_ctx
        result = _ss_probe_citation_start_year(citedby_url, session_ctx,
                                               num_citations=num_citations, pub_year=pub_year)
        # Write probe results to the FetchContext when provided; also keep self._ copies
        # for paths that don't use FetchContext directly.
        probed_year_counts = self._normalize_year_count_map(session_ctx.probed_year_counts) or None
        probe_complete = session_ctx.probed_year_count_complete
        self._probed_year_counts = probed_year_counts
        self._probed_year_count_complete = probe_complete
        if fetch_ctx is not None:
            fetch_ctx.probed_year_counts = probed_year_counts
            fetch_ctx.probed_year_count_complete = probe_complete
        self._last_scholar_url = session_ctx.last_scholar_url
        self._current_attempt_url = session_ctx.current_attempt_url
        self._total_page_count = session_ctx.total_page_count
        return result

    def _elapsed_str(self):
        """Return human-readable elapsed time since run started."""
        elapsed = int(time.time() - self._run_start_time)
        h, m, s = elapsed // 3600, (elapsed % 3600) // 60, elapsed % 60
        if h > 0:
            return f"{h}h{m:02d}m{s:02d}s"
        elif m > 0:
            return f"{m}m{s:02d}s"
        return f"{s}s"

    def _wait_status(self):
        """Return a status string for wait messages."""
        total = self._run_new_citations_total + max(0, self._new_citations_count)
        # `total_page_count` 是**请求数**（引用页 + Cite 对话框 + 详情页），
        # `citation_page_count` 是**引用列表页数** —— 两个数不是一个意思，别只写 "pages"；
        # 长休按引用列表页计数，用请求数会让它变成"每 1–2 页长休一次"。
        run_pages = getattr(self._session_ctx, 'citation_page_count', 0)
        run_requests = self._session_ctx.total_page_count
        curl_pages = self._session_ctx.curl_page_count
        pages_str = (f"{run_pages} pages / {run_requests} requests "
                     f"({curl_pages} this curl)")
        return (f"elapsed {self._elapsed_str()}, "
                f"{total} new citations, "
                f"{pages_str}, "
                f"{self._captcha_solved_count} captcha solves")

    @staticmethod
    def _normalize_cites_id(cites_id):
        return _ci_normalize_cites_id(cites_id)

    @staticmethod
    def _normalize_identity_part(value):
        return _ci_normalize_identity_part(value)

    @classmethod
    def _citation_identity_keys(cls, info):
        return _ci_citation_identity_keys(info)

    @classmethod
    def _citation_identity_key(cls, info):
        return _ci_citation_identity_key(info)

    @staticmethod
    def _citation_info_score(citation):
        """How much usable metadata a citation carries (duplicate tie-break)."""
        score = 0
        for field in ('venue', 'url', 'authors'):
            value = citation.get(field)
            if value is not None and str(value).strip().lower() not in ('', 'n/a', 'na', '?'):
                score += 1
        if not is_unknown_year(citation.get('year')):
            score += 1
        return score

    def _citation_output_identity_keys(self, citation):
        """Keys used to collapse duplicate rows in the output.

        Delegates to :func:`code.citation_identity.citation_output_identity_keys`:
        only a real ``cites_id`` (or, for rows without one, a fully equal
        ``title + venue`` / ``title + authors``) collapses rows.  Scholar
        listing one title under two different clusters means two entries, and
        both are kept — an unconditional normalised-title key would merge exactly
        those rows.
        """
        return _ci_citation_output_identity_keys(citation)

    def _dedup_citations_for_output(self, citations, title=''):
        """Keep one row per citation identity, preferring the richest metadata.

        Scholar can list the same cluster twice with contradictory metadata
        (different venue/year), which inflates the stored count and breaks the
        documented dedup contract.  The first occurrence wins ties so the order
        stays stable.

        Rows are only considered duplicates when Scholar's own identity says so
        (see :meth:`_citation_output_identity_keys`): a shared normalised title
        is **not** enough, because Scholar reports the preprint and the
        published version of one work as two clusters and the pipeline keeps
        them apart.
        """
        rows = list(citations or [])
        if len(rows) < 2:
            return rows
        kept = []
        by_key = {}
        dropped = 0
        for citation in rows:
            keys = self._citation_output_identity_keys(citation)
            match = next((by_key[key] for key in keys if key in by_key), None)
            if match is None:
                by_key.update({key: len(kept) for key in keys})
                kept.append(citation)
                continue
            dropped += 1
            if self._citation_info_score(citation) > self._citation_info_score(kept[match]):
                kept[match] = citation
                by_key.update({key: match for key in keys})
        if not dropped:
            return rows
        run_log.info(f"Deduplicated {dropped} duplicate citation row(s) for "
                     f"'{title[:50]}' ({len(kept)} kept)", module="paper", indent=1)
        return kept

    def _store_result(self, results, idx, pub, citations):
        """把一篇论文的最终引文写进 `results`，**在这里只做一次输出级去重**。

        之后 checkpoint / final save 都直接使用这份结果，不再重复去重或重复打
        "Deduplicated" 日志（同样的事不应发生两次；非当前论文也不应在别人的 checkpoint 里被去重）。
        """
        title = (pub or {}).get('title', '')
        citations = self._dedup_citations_for_output(list(citations or []), title)
        results[idx - 1] = {'pub': pub, 'citations': citations}
        return citations

    @staticmethod
    def _extract_citation_info(pub, fallback_year=None):
        return _ci_extract_citation_info(pub, fallback_year)

    @staticmethod
    def _format_year_count_summary(year_count_map):
        year_count_map = PaperCitationFetcher._normalize_year_count_map(year_count_map)
        if not year_count_map:
            return 'none'
        items = sorted(year_count_map.items())
        total = sum(count for _, count in items)
        nonzero = [(year, count) for year, count in items if count > 0]
        parts = [f"{year}:{count}" for year, count in items]
        return (f"{len(items)} years, total={total}, years_with_citations={len(nonzero)}, "
                f"range={items[0][0]}-{items[-1][0]} [{', '.join(parts)}]")

    @staticmethod
    def _format_year_set_summary(years):
        years = sorted(int(y) for y in set(years or []))
        if not years:
            return 'none'
        if len(years) <= 8:
            return ', '.join(str(year) for year in years)
        return (f"{', '.join(str(year) for year in years[:4])}, ..., "
                f"{', '.join(str(year) for year in years[-3:])} "
                f"({len(years)} total)")

    @staticmethod
    def _format_partial_year_start_summary(partial_year_start):
        partial_year_start = partial_year_start or {}
        if not partial_year_start:
            return 'none'
        items = sorted((int(year), start) for year, start in partial_year_start.items())
        parts = [f"{year}->{start}" for year, start in items[:8]]
        if len(items) > 8:
            parts.append('...')
        return ', '.join(parts)

    @staticmethod
    def _plan_fetch_gap(strategy, cached, scholar_total, cached_count):
        """Return (needed, seen, target, short_years) for a paper in the fetch plan.

        `needed` is the number of citations that still must be fetched before
        the paper is complete.  Uses diagnostics when available (seen_total vs
        histogram/scholar_total), falling back to cached-count vs scholar_total.
        `needed <= 0` means no new data is required.

        Year mode sums the per-year shortfalls: the aggregate seen vs histogram
        comparison hides a year whose own bucket is short whenever other years
        over-count the probe, so it would report "no gap" for a paper that still
        has unfetched citations.  `short_years` is a display string listing them.
        """
        if cached:
            if strategy == 'year':
                year_gap = _cc_year_records_gap(cached.get('year_records'))
                if year_gap is not None:
                    needed, seen, target = year_gap
                    short = ', '.join(
                        f'{year}({year_seen}/{year_histogram})'
                        for year, year_seen, year_histogram
                        in _cc_year_records_shortfall_years(cached.get('year_records'))
                    )
                    return needed, seen, target, short
                yfd = cached.get('year_fetch_diagnostics') or {}
                seen = yfd.get('seen_total')
                target = yfd.get('histogram_total')
            else:
                dfd = cached.get('direct_fetch_diagnostics') or {}
                seen = dfd.get('seen_total')
                target = dfd.get('scholar_total')
            if seen is not None and target is not None:
                try:
                    return max(0, int(target) - int(seen)), int(seen), int(target), ''
                except (TypeError, ValueError):
                    pass
        # Fallback: cached count vs scholar total.
        try:
            return max(0, int(scholar_total) - int(cached_count)), None, int(scholar_total), ''
        except (TypeError, ValueError):
            return 0, None, 0, ''

    def _fetch_citations_with_progress(self, citedby_url, cache_path, title,
                                        num_citations, pub_url, pub_year, resume_from,
                                        completed_years_in_current_run=None, prev_scholar_count=0,
                                        partial_year_start=None, saved_dedup_count=0,
                                        allow_incremental_early_stop=True,
                                        force_year_rebuild=False,
                                        selective_refresh_years=None,
                                        rehydrated_year_fetch_diagnostics=None,
                                        pub_obj=None,
                                        fetch_policy=None,
                                        direct_resume_state=None):
        from code.fetch_session import YearFetchSession
        # The inner per-year context (_fetch_by_year) seeds itself from
        # self._completed_year_segments, not from the outer context created here,
        # so the per-paper completed years must be published on the fetcher as
        # well — otherwise a same-run retry re-fetches years it already finished.
        self._completed_year_segments = set(completed_years_in_current_run or [])
        year_ctx = YearFetchSession(
            baseline=(ps.fetch if (ps := self._paper_states.get(title)) else None) if hasattr(self, '_paper_states') else None,
            completed_year_segments=set(completed_years_in_current_run or []),
            partial_year_start=dict(partial_year_start or {}),
            dedup_count=int(saved_dedup_count or 0),
            probed_year_counts=None,  # always probe fresh in fetch_by_year
            probed_year_count_complete=False,
            year_fetch_diagnostics=self._normalize_year_fetch_diagnostics(rehydrated_year_fetch_diagnostics) or {},
            cached_year_counts=self._year_count_map(list(resume_from)),
        )
        result = _cf.fetch_citations_with_progress(self, year_ctx, citedby_url, cache_path, title,
                                                   num_citations, pub_url, pub_year, resume_from,
                                                   completed_years_in_current_run=completed_years_in_current_run,
                                                   prev_scholar_count=prev_scholar_count,
                                                   partial_year_start=partial_year_start,
                                                   saved_dedup_count=saved_dedup_count,
                                                   allow_incremental_early_stop=allow_incremental_early_stop,
                                                   force_year_rebuild=force_year_rebuild,
                                                   selective_refresh_years=selective_refresh_years,
                                                   pub_obj=pub_obj,
                                                   fetch_policy=fetch_policy,
                                                   direct_resume_state=direct_resume_state)
        # Sync per-paper year_ctx state back to self for code that reads these directly
        self._dedup_count = year_ctx.dedup_count
        self._cached_year_counts = year_ctx.cached_year_counts
        self._completed_year_segments = year_ctx.completed_year_segments
        self._probed_year_counts = year_ctx.probed_year_counts
        self._probed_year_count_complete = year_ctx.probed_year_count_complete
        self._year_fetch_diagnostics = year_ctx.year_fetch_diagnostics
        return result
    def _fetch_by_year(self, citedby_url, old_citations, fresh_citations, save_progress,
                       num_citations, pub_year, prev_scholar_count=0,
                       allow_incremental_early_stop=True,
                       force_year_rebuild=False,
                       selective_refresh_years=None,
                       year_fetch_diagnostics=None):
        from code.fetch_session import YearFetchSession
        year_ctx = YearFetchSession(
            baseline=None,  # inner year_ctx — baseline handled by outer _fetch_citations_with_progress
            completed_year_segments=self._completed_year_segments,
            partial_year_start=self._partial_year_start,
            dedup_count=self._dedup_count,
            probed_year_counts=self._probed_year_counts,
            probed_year_count_complete=self._probed_year_count_complete,
            year_fetch_diagnostics=year_fetch_diagnostics or {},
            cached_year_counts=self._cached_year_counts,
        )
        # Wrap save_progress to sync inner year_ctx's year_fetch_diagnostics to the fetcher
        # attribute before each save.
        _orig_save_progress = save_progress
        def _synced_save_progress(fetch_finished, batch=None):
            self._live_year_fetch_diagnostics = year_ctx.year_fetch_diagnostics
            self._live_dedup_count = year_ctx.dedup_count
            self._live_probed_year_counts = year_ctx.probed_year_counts
            self._live_probe_complete = year_ctx.probed_year_count_complete
            self._live_partial_year_start = year_ctx.partial_year_start
            _orig_save_progress(fetch_finished, batch)

        result = _cf.fetch_by_year(self, year_ctx, citedby_url, old_citations, fresh_citations, _synced_save_progress,
                                   num_citations, pub_year, prev_scholar_count,
                                   allow_incremental_early_stop=allow_incremental_early_stop,
                                   force_year_rebuild=force_year_rebuild,
                                   selective_refresh_years=selective_refresh_years,
                                   year_fetch_diagnostics=year_fetch_diagnostics,
                                   fetch_mode=self.fetch_mode)
        self._dedup_count = year_ctx.dedup_count
        self._cached_year_counts = year_ctx.cached_year_counts
        self._completed_year_segments = year_ctx.completed_year_segments
        self._probed_year_counts = year_ctx.probed_year_counts
        self._probed_year_count_complete = year_ctx.probed_year_count_complete
        self._year_fetch_diagnostics = year_ctx.year_fetch_diagnostics
        self._partial_year_start = year_ctx.partial_year_start
        return result
    def _save_xlsx(self, results, metadata=None):
        _cio_save_citations_xlsx(
            self.out_xlsx,
            results,
            self.author_id,
            metadata=metadata,
            openpyxl_module=openpyxl,
            font_cls=Font,
            pattern_fill_cls=PatternFill,
            alignment_cls=Alignment,
        )

    def _load_citation_cache(self, title):
        return _cio_load_citation_cache(self, title)

    def _derive_citation_cache_state(self, pub, cached):
        return _cio_derive_citation_cache_state(pub, cached, YEAR_BASED_THRESHOLD)

    def _citation_status(self, pub):
        """Return cache status: 'skip_zero' | 'missing' | 'complete' | 'partial' | 'stalled'."""
        if pub['num_citations'] == 0:
            return 'skip_zero'
        # Cross-run state comes exclusively from the output file.
        # Cache files are only for within-run interruption recovery
        # and are never read on a fresh program start.
        output_state = getattr(self, '_paper_states', {}).get(pub['title'])
        if output_state:
            return _os_resolve_citation_status_from_output(pub, output_state, YEAR_BASED_THRESHOLD)
        return 'missing'

    @staticmethod
    def _format_completeness_diag(st, cached, paper_state=None, scholar_total=None):
        """Return a one-line completeness diagnostic from cached state.

        *scholar_total* 是本轮 profile 的当前计数；传了就用它比较，不要让日志拿上一轮
        快照里的数（否则 "seen 4 ≥ scholar_total 4" 会紧跟一行 "scholar=5"）。
        """
        if st in ('skip_zero', None):
            return ''
        if st == 'missing':
            return '  no cached state → missing'
        pst = to_paper_fetch_state(paper_state)
        if pst:
            return pst.completeness_diag(scholar_total=scholar_total)
        cached_pst = to_paper_fetch_state(cached)
        if cached_pst:
            return cached_pst.completeness_diag(scholar_total=scholar_total)
        return ''

    def has_pending_work(self):
        """Check if there are any papers with incomplete citation caches."""
        if not os.path.exists(self.profile_json):
            return True
        if not getattr(self, '_paper_states', None):
            # main() calls this before run(), which is what normally loads the
            # output state.  Without loading it here every paper with citations
            # looks 'missing', so the "no changes → skip the citation phase"
            # shortcut could never fire.
            self._paper_states = _os_load_paper_states(self.out_json)
        with open(self.profile_json, 'r', encoding='utf-8') as f:
            profile = json.load(f)
        publications = profile.get('publications', [])
        for pub in publications:
            st = self._citation_status(pub)
            if st in ('missing', 'partial'):
                return True
        return False

    def has_cite_format_work(self):
        """True when ``--cite-formats`` still has citations to resolve.

        ``main()`` skips Phase 2 completely when Scholar's totals did not move,
        and the formats step runs inside Phase 2's save — so that shortcut must
        ask this first, or the Cite-dialog step would never run again once the
        citation counts stopped changing.

        A citation is pending when it carries a ``cid``, still needs its dialog
        (``code.venue_quality.citation_needs_cite_dialog``: venue incomplete or
        authors not yet spelled out) and is not already in
        ``output/cite_format_cache.json``.
        """
        if not getattr(self, 'cite_formats', False):
            return False
        if not os.path.exists(self.out_json):
            return True
        try:
            with open(self.out_json, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (OSError, ValueError):
            return True
        cache = _cite_format.load_cite_cache(
            os.path.join(self.output_dir, _cite_format.CACHE_FILENAME))
        for paper in data.get('papers', []):
            for citation in paper.get('citations', []) or []:
                if not isinstance(citation, dict):
                    continue
                cid = _cite_format.normalize_cid(citation.get('cid'))
                if not cid or cid in cache:
                    continue
                if _vq_citation_needs_cite_dialog(citation):
                    return True
        return False

    def run(self):
        """Main workflow for citation fetching."""
        limit_str = f", first {self.limit} only (test mode)" if self.limit else ""
        skip_str = f", skip first {self.skip}" if self.skip else ""
        run_log.section(f"Phase 2 · citations · {self.author_id}{limit_str}{skip_str}",
                        module="phase")

        if not self._session_patched:
            self._patch_scholarly()
        self._new_citations_count = 0
        self._run_new_citations_total = 0
        self._papers_fetched_count = 0
        # Mid-paper snapshots are per-run only: _save_output consumes them and
        # clears them, but reset here too so a reused fetcher can never persist
        # a snapshot left over from an earlier run.
        self._mid_paper_state = {}

        # Load profile
        if not os.path.exists(self.profile_json):
            run_log.error(f"{self.profile_json} not found; the profile must be "
                          f"fetched first", module="run")
            return False
        with open(self.profile_json, 'r', encoding='utf-8') as f:
            profile = json.load(f)
        publications = profile.get('publications', [])
        self._profile_data = profile

        # Build citedby_url mapping from profile publications.
        # Each publication in the profile already has citedby_url and url fields.
        if not publications:
            run_log.error(f"{self.profile_json} has no publications; the profile "
                          f"must be fetched first", module="run")
            return False
        url_map = {p['title']: {
            'citedby_url': p.get('citedby_url', ''),
            'pub_url':     p.get('url', 'N/A'),
        } for p in publications}

        # Load previous output file state so cross-run decisions are based on
        # the output file, not on stale per-paper cache files.
        self._paper_states = _os_load_paper_states(self.out_json)

        # force mode: clear _fetch_state from output file so every in-range
        # paper is treated as 'missing' and re-fetched from scratch.
        if self.fetch_mode == 'force':
            end_idx = self.skip + self.limit if self.limit else len(publications)
            for pub in publications[self.skip:end_idx]:
                title = pub['title']
                if title in self._paper_states:
                    del self._paper_states[title]
                    run_log.info(f"Force mode: cleared output state for "
                                 f"'{title[:55]}'", module="plan", indent=2)

        def cache_status(pub):
            # Update PaperFetchState with current profile counts BEFORE
            # computing status, so that scholar_changed takes effect
            # within the same run.
            paper_state = getattr(self, '_paper_states', {}).get(pub['title'])
            pst = to_paper_fetch_state(paper_state) if paper_state else None
            if pub['num_citations'] == 0:
                # Scholar reports no citations for this paper.  Keep whatever was
                # collected earlier: a transient 0 in the profile must not delete
                # the stored list.  Nothing to fetch either way.
                if pst is not None:
                    cached = pst.to_dict()
                    cached['citations'] = paper_state.citations
                    return 'skip_zero', cached, pst
                return 'skip_zero', None, None
            if not pst:
                return self._citation_status(pub), None, None
            current_total = pub.get('num_citations')
            if current_total is not None:
                try:
                    current_total = int(current_total)
                except (TypeError, ValueError):
                    current_total = None
                if current_total is not None:
                    old_total = pst.num_citations_on_scholar
                    pst._num_citations_on_scholar = current_total
                    if old_total is not None and old_total < current_total:
                        pst.mark_scholar_changed()
            # Now compute status with the up-to-date PaperFetchState.
            st = self._citation_status(pub)
            if st == 'skip_zero':
                return st, None, None
            # Build dict from PaperFetchState + extra runtime fields.
            cached = pst.to_dict()
            citations = paper_state.citations
            cached['citations'] = citations
            cached['num_citations_on_scholar'] = current_total
            # Sync scholar_total in diagnostics.
            for diag_key in ('year_fetch_diagnostics', 'direct_fetch_diagnostics'):
                diag = cached.get(diag_key)
                if isinstance(diag, dict) and current_total is not None:
                    diag['scholar_total'] = current_total
            # Consistency check: empty citations but diagnostics claims data.
            if len(citations) == 0 and pst.complete_fetch_attempt:
                pst._complete_fetch_attempt = False
                cached['complete_fetch_attempt'] = False
            # For direct-mode papers without diagnostics, derive from citations.
            if (len(citations) > 0 and pst.fetch_strategy != 'year'
                    and not isinstance(pst.direct_fetch_diagnostics, dict)):
                pst.restore_direct_diag_from_citations(citations)
                cached['direct_fetch_diagnostics'] = pst.to_dict().get('direct_fetch_diagnostics')
            # Bubble scholar_changed into the dict.
            cached['scholar_changed'] = pst.scholar_changed
            return st, cached, pst

        statuses = [cache_status(p) for p in publications]
        need_fetch = [(pub, st, cached) for pub, (st, cached, _)
                      in zip(publications, statuses)
                      if st in ('missing', 'partial')]

        # Papers are processed in profile order (citation count desc).  The old
        # random shuffle here had no effect: the main loop iterates
        # `publications` and recomputes each status, never the shuffled list.
        stalled_count = sum(1 for s, *_ in statuses if s == 'stalled')
        output_state_count = len(getattr(self, '_paper_states', {}))
        run_log.section(f"Fetch plan · {len(publications)} papers", module="plan")
        run_log.info(f"{len(need_fetch)} need fetch/resume, "
                     f"{sum(1 for s, *_ in statuses if s == 'complete')} complete, "
                     f"{sum(1 for s, *_ in statuses if s == 'skip_zero')} zero-citation, "
                     f"{stalled_count} stalled", module="plan", indent=1)
        if output_state_count:
            run_log.debug(f"output state loaded: {output_state_count} papers",
                          module="plan", indent=1)
        else:
            run_log.debug("output state: none (falling back to cache files)",
                          module="plan", indent=1)
        if self.skip:
            run_log.info(f"skipping the first {self.skip} paper(s) (--skip)",
                         module="plan", indent=1)
        if self.limit:
            run_log.info(f"processing at most {self.limit} paper(s) (--limit)",
                         module="plan", indent=1)

        # Pre-flight plan: list every paper that actually needs new data.
        # A paper whose cached data already meets the target (no gap) needs
        # no update and is omitted — e.g. a stale scholar_changed flag left on
        # otherwise complete data must not clutter the plan.
        if need_fetch:
            plan_lines = []
            recheck_count = 0
            for pub, st, cached in need_fetch:
                title = pub.get('title', '(unknown)')[:55]
                scholar_total = pub.get('num_citations', 0)
                cached_count = len(cached.get('citations', [])) if cached else 0
                old_total = cached.get('num_citations_on_scholar') if cached else None
                fetch_policy = self._resolve_citation_fetch_policy(
                    scholar_total, pub.get('year', 'N/A'))
                strategy = (fetch_policy['strategy']
                            if isinstance(fetch_policy, dict) else fetch_policy.strategy)

                needed, seen, target, short_years = self._plan_fetch_gap(
                    strategy, cached, scholar_total, cached_count)
                # Skip papers with no real gap: data is already complete.
                # They are still processed below (e.g. a stale scholar_changed
                # flag), so they are reported separately rather than silently
                # dropped from the plan.
                if st != 'missing' and needed <= 0:
                    recheck_count += 1
                    continue

                if st == 'missing':
                    gap = f"target={target} (first fetch)"
                else:
                    gap = f"cached={cached_count}"
                    if seen is not None and seen != cached_count:
                        gap += f", seen={seen}"
                    gap += f", target={target}"
                    if needed > 0:
                        gap += f", +{needed} needed"
                    if short_years:
                        gap += f" [short years: {short_years}]"

                change_note = ""
                if old_total is not None and old_total != scholar_total:
                    change_note = f" [Scholar {old_total}→{scholar_total}]"

                plan_lines.append(f"  [{strategy.upper():6s}] {title}\n"
                                  f"            {gap}{change_note}")
            if plan_lines or recheck_count or stalled_count:
                if plan_lines:
                    run_log.section(f"Fetch plan ({len(plan_lines)} paper(s) need new data)",
                                    module="plan")
                    for line in plan_lines:
                        run_log.info(line.strip(), module="plan")
                if recheck_count:
                    run_log.info(f"Also rechecking {recheck_count} paper(s) with no "
                                 f"cached-data gap (Scholar counts changed)", module="plan")
                if stalled_count:
                    why = (f"{STALL_AFTER_ATTEMPTS} full walks in a row obtained the "
                           f"same number of rows"
                           if STALL_AFTER_ATTEMPTS > 1 else
                           "its last full walk came back short of the count Scholar claims")
                    run_log.info(f"Skipping {stalled_count} stalled paper(s): {why} "
                                 f"(e.g. Scholar lists fewer citations than its own "
                                 f"count)", module="plan")

        results   = []
        fetch_idx = 0

        interrupted = False
        self._save_completed = False
        self._save_stage = ""
        self._save_json_written = False
        try:
            # 真实运行才启用阶段性交接；测试直接调 `_run_main_loop()` 不应产生落盘副作用。
            self._checkpoint_enabled = True
            self._run_main_loop(publications, cache_status, url_map, need_fetch, results, fetch_idx)
        except KeyboardInterrupt:
            interrupted = True
            run_log.warn("Interrupted by user. Saving results...", module="run")
        except _CiteDialogsStalled as exc:
            # Cite 端点连续几个坏窗口都是 404：不是这一行的问题，是现在不该继续抓。
            # 与 Ctrl+C 同样收尾 —— 已抓到的都写进产物，下一次再来。
            interrupted = True
            run_log.warn(f"Cite dialogs stalled ({exc}); saving and stopping this "
                         f"run — re-run later", module="run")
        finally:
            # Always save output (normal completion, interruption, error, or partial results)
            try:
                self._save_completed = bool(self._save_output(results))
            except KeyboardInterrupt:
                # 二段 Ctrl+C：保存本身被打断。已写到哪一步由 `_save_stage` 说明 ——
                # 绝不假装"已保存"。
                interrupted = True
                run_log.warn("Interrupted again while saving — stopped at "
                             f"'{self._save_stage or 'start'}'; nothing else is written",
                             module="run")
        if interrupted:
            self._report_saved_state()
        return True

    def _report_saved_state(self):
        """中断之后如实说明磁盘上现在有什么。

        这份报告必须说磁盘上的事实，而不是一句笼统的 "Progress has been saved to
        cache"：二段 Ctrl+C 可能让保存停在写 JSON 之前，那时产物还是上一轮的。
        """
        def stamp(path):
            try:
                return datetime.fromtimestamp(os.path.getmtime(path)).strftime("%H:%M:%S")
            except OSError:
                return "missing"

        cite_cache = os.path.join(self.output_dir, _cite_format.CACHE_FILENAME)
        run_log.warn("Interrupted — what is on disk now:", module="run")
        run_log.info(f"product: {self.out_json} ({stamp(self.out_json)})",
                     module="run", indent=1)
        run_log.info(f"cite cache: {cite_cache} ({stamp(cite_cache)})",
                     module="run", indent=1)
        run_log.info("per-paper: <author>_papers/<NNN>-<slug>/ "
                     "(citations_meta.json + citations/*.json)",
                     module="run", indent=1)
        if self._save_completed:
            run_log.info("this run's product was written completely",
                         module="run", indent=1)
        elif getattr(self, '_save_json_written', False):
            # 产物**已经在**（`_save_output` 先写它、再跑 Cite 对话框那一步）：被打断的
            # 只是"带着本轮新解析的对话框重写一次"。别让一句话把人吓到以为又落后一轮。
            run_log.info(f"the product was written at {stamp(self.out_json)}; the run stopped "
                         f"at '{self._save_stage or 'start'}' while rewriting it with this "
                         f"run's Cite dialogs — those are in the cite cache and land in the "
                         f"product next run", module="run", indent=1)
        else:
            run_log.warn(f"saving stopped at '{self._save_stage or 'start'}' **before** the "
                         f"product was written — it may be one run behind; the per-paper "
                         f"citations_meta.json files are the only record of this run",
                         module="run", indent=1)

    def _run_main_loop(self, publications, cache_status, url_map, need_fetch, results, fetch_idx):
        """Inner loop extracted so KeyboardInterrupt saves output."""
        results[:] = [None] * len(publications)

        papers_processed = 0  # counts papers after --skip (for --limit)

        self._checkpoint_publications = publications
        self._checkpoint_results = results
        for idx, pub in enumerate(publications, 1):
            # 上一篇已经处理完（无论 fetch / cached / skip）→ 现在落盘它；放在循环头而不是
            # 每个分支里，避免漏掉 continue 路径（最后一篇在循环后统一补）。
            if idx > 1:
                _prev = results[idx - 2]
                if _prev is not None and (
                        (_prev.get('pub') or {}).get('title') in self._updated_titles):
                    self._checkpoint_paper(_prev.get('pub') or {},
                                           _prev.get('citations') or [])
            title         = pub['title']
            num_citations = pub['num_citations']
            cache_result = cache_status(pub)
            if len(cache_result) >= 3:
                st, cached, paper_state = cache_result[:3]
                paper_state = to_paper_fetch_state(paper_state)
            else:
                st, cached = cache_result
                paper_state = None

            # Papers before --skip position: store cached data, don't fetch, don't count
            if idx <= self.skip:
                citations = cached['citations'] if cached else []
                run_log.info(f"[{idx}/{len(publications)}] {title[:55]}... -> skip (--skip {idx}/{self.skip})",
                             module="paper")
                citations = self._store_result(results, idx, pub, citations)
                continue

            # --limit: stop after processing N papers past the skip point
            if self.limit and papers_processed >= self.limit:
                break
            papers_processed += 1

            if st == 'skip_zero':
                kept = cached['citations'] if cached else []
                if kept:
                    run_log.info(f"[{idx}/{len(publications)}] {title[:55]}... -> skip "
                                 f"(Scholar reports 0 citations; keeping {len(kept)} cached)",
                                 module="paper")
                else:
                    run_log.info(f"[{idx}/{len(publications)}] {title[:55]}... -> skip (0 citations)",
                                 module="paper")
                self._store_result(results, idx, pub, kept)
                continue

            if st == 'complete':
                run_log.info(f"[{idx}/{len(publications)}] {title[:55]}... -> cached ({len(cached['citations'])} citations)",
                             module="paper")
                if self.fetch_mode != 'force':
                    run_log.info(PaperCitationFetcher._format_completeness_diag(
                        st, cached, paper_state=paper_state,
                        scholar_total=num_citations), module="paper", indent=1)
                self._store_result(results, idx, pub, cached['citations'])
                continue

            # Stalled: the fetch outcome has repeated unchanged (e.g. Scholar
            # lists fewer citations than it reports), so retrying cannot help
            # while Scholar's counts stay the same.  Kept in the output as-is.
            if st == 'stalled':
                if paper_state and paper_state.stall_count:
                    stall_note = (f" (same result {paper_state.stall_count} runs in a row)"
                                  if paper_state.stall_count > 1 else
                                  " (a full walk came back short of Scholar's own count)")
                else:
                    stall_note = ""
                run_log.info(f"[{idx}/{len(publications)}] {title[:55]}... -> stalled{stall_note}",
                             module="paper")
                run_log.info(PaperCitationFetcher._format_completeness_diag(
                    st, cached, paper_state=paper_state,
                    scholar_total=num_citations), module="paper", indent=1)
                self._store_result(results, idx, pub, cached['citations'] if cached else [])
                continue

            # rough mode: skip only when Scholar count is unchanged AND the last
            # fetch ran to completion (complete_fetch_attempt=True).
            # If the previous fetch was interrupted, re-fetch regardless.
            if self.fetch_mode == 'rough' and cached:
                last_known = (paper_state.num_citations_on_scholar
                              if paper_state
                              else cached.get('num_citations_on_scholar'))
                complete = (paper_state.complete_fetch_attempt
                            if paper_state
                            else cached.get('complete_fetch_attempt'))
                try:
                    last_known_int = int(last_known) if last_known is not None else None
                except (TypeError, ValueError):
                    last_known_int = None
                if (last_known_int is not None
                        and last_known_int == num_citations
                        and complete):
                    run_log.info(f"[{idx}/{len(publications)}] {title[:55]}... -> skip-rough ({num_citations} unchanged, fetch complete)",
                                 module="paper")
                    self._store_result(results, idx, pub, cached.get('citations', []))
                    continue

            fetch_idx += 1
            self._dirty_titles.add(title)
            self._new_citations_count = 0  # reset per paper
            urls        = url_map.get(title, {})
            citedby_url = urls.get('citedby_url', '')
            pub_url     = urls.get('pub_url', 'N/A')

            # scholarly internally prepends 'https://scholar.google.com'
            if citedby_url.startswith('https://scholar.google.com'):
                citedby_url = citedby_url[len('https://scholar.google.com'):]

            if not citedby_url:
                run_log.warn(f"[{idx}/{len(publications)}] {title[:55]}... -> no citedby_url, skip",
                             module="paper")
                self._store_result(results, idx, pub, cached['citations'] if cached else [])
                continue

            prev_scholar_count = 0
            # Use the synthetic cache from cache_status() directly; it already
            # contains the citations array (from output state or cache file).
            attempt_state = self._resolve_refresh_strategy(pub, cached, st, citedby_url=citedby_url, paper_state=paper_state)
            if attempt_state['prev_scholar_count']:
                prev_scholar_count = attempt_state['prev_scholar_count']
            partial_year_start = attempt_state['partial_year_start']
            saved_dedup_count = attempt_state['saved_dedup_count']
            allow_incremental_early_stop = attempt_state['allow_incremental_early_stop']
            resume_from = attempt_state['resume_from']
            completed_years_in_current_run = attempt_state['completed_years_in_current_run']
            force_year_rebuild = attempt_state['force_year_rebuild']
            selective_refresh_years = attempt_state['selective_refresh_years']
            rehydrated_year_fetch_diagnostics = attempt_state['rehydrated_year_fetch_diagnostics']
            direct_resume_state = attempt_state.get('direct_resume_state')
            fetch_policy = attempt_state.get('fetch_policy') or self._resolve_citation_fetch_policy(
                num_citations,
                pub.get('year', 'N/A'),
            )
            action = attempt_state['action']

            run_log.info(f"[{idx}/{len(publications)}] {title[:55]}...", module="paper")
            diag_line = PaperCitationFetcher._format_completeness_diag(
                st, cached, paper_state=paper_state, scholar_total=num_citations)
            if diag_line:
                run_log.info(diag_line.strip(), module="paper", indent=1)
            run_log.info(f"{action}", module="paper", indent=1)

            # Skip year-based fetch when all cached citations are unyeared and
            # the previous fetch ran to completion.  Year-based diff cannot
            # improve citations that carry no year.
            if fetch_policy['strategy'] == 'year' and cached:
                complete_check = (paper_state.complete_fetch_attempt
                                  if paper_state
                                  else cached.get('complete_fetch_attempt'))
                s_total_check = (paper_state.num_citations_on_scholar
                                 if paper_state
                                 else cached.get('num_citations_on_scholar', 0))
                if (complete_check
                        and not resume_from
                        and num_citations <= s_total_check):
                    all_citations = cached.get('citations', [])
                    if all_citations and not self._filter_citations_with_year(all_citations):
                        run_log.info(f"skip (all {len(all_citations)} cached "
                                     f"citations are unyeared)",
                                     module="paper", indent=2)
                        self._store_result(results, idx, pub, all_citations)
                        continue

            citations = None
            attempt = 0
            fetch_completed = False
            post_fetch_retry_attempted = False
            self._session_ctx.current_paper_page_count = 0
            while True:
                attempt += 1
                try:
                    if not self.interactive_captcha:
                        self._refresh_scholarly_session()
                    self._next_refresh_at = self._session_ctx.total_page_count + random.randint(SESSION_REFRESH_MIN, SESSION_REFRESH_MAX)
                    if attempt > 1:
                        if fetch_completed:
                            run_log.info("Retrying post-fetch reconciliation with "
                                         "in-memory citations",
                                         module="fetch", indent=2)
                        else:
                            # Reload citations and current-run completed years from file.
                            # partial_year_start is kept from memory (in-memory only, not persisted)
                            # so same-run retries resume from the exact page where the error occurred.
                            latest_cache = self._load_citation_cache(title)
                            latest_output_state = getattr(self, '_paper_states', {}).get(title)
                            # Within-run retry: prefer cache file (written by
                            # save_progress with the most recent citations) over
                            # output state (which lacks the citations array).
                            # _resolve_refresh_strategy expects a dict; convert
                            # PaperFetchState if needed.
                            if latest_output_state is not None:
                                pst = to_paper_fetch_state(latest_output_state)
                                latest_output_state = pst.to_dict() if pst else dict(latest_output_state)
                            retry_strategy_cached = latest_cache if latest_cache else latest_output_state
                            if retry_strategy_cached:
                                retry_attempt_state = self._resolve_refresh_strategy(
                                    pub,
                                    retry_strategy_cached,
                                    'partial',
                                    citedby_url=citedby_url,
                                )
                                latest_resume_from = retry_attempt_state['resume_from']
                                retry_mode = retry_attempt_state['mode']
                                latest_retry_scholar_total = latest_cache.get('num_citations_on_scholar')
                                try:
                                    latest_retry_scholar_total = int(latest_retry_scholar_total)
                                except (TypeError, ValueError):
                                    latest_retry_scholar_total = None
                                if latest_retry_scholar_total is not None and latest_retry_scholar_total != prev_scholar_count:
                                    retry_mode = 'update'
                                    latest_resume_from = self._filter_citations_with_year(latest_cache.get('citations', []))
                                    completed_years_in_current_run = []
                                    # Keep synthesised year diagnostics from the
                                    # retry strategy call (e.g. direct→year transition)
                                    # rather than discarding them.
                                    rehydrated_year_fetch_diagnostics = (
                                        retry_attempt_state.get('rehydrated_year_fetch_diagnostics')
                                    )
                                else:
                                    completed_years_in_current_run = retry_attempt_state['completed_years_in_current_run']
                                    rehydrated_year_fetch_diagnostics = retry_attempt_state['rehydrated_year_fetch_diagnostics']
                                    if not rehydrated_year_fetch_diagnostics and latest_cache:
                                        yr = latest_cache.get('year_records')
                                        if isinstance(yr, list) and yr:
                                            per_year = _os_index_year_records(yr)
                                            rehydrated_year_fetch_diagnostics = self._normalize_year_fetch_diagnostics(per_year) or None
                                resume_from = latest_resume_from
                                num_citations = pub.get('num_citations', num_citations)
                                fetch_policy = retry_attempt_state.get('fetch_policy') or fetch_policy
                                allow_incremental_early_stop = retry_attempt_state['allow_incremental_early_stop']
                                force_year_rebuild = retry_attempt_state['force_year_rebuild']
                                selective_refresh_years = retry_attempt_state['selective_refresh_years']
                                saved_dedup_count = retry_attempt_state['saved_dedup_count']
                                partial_year_start = retry_attempt_state['partial_year_start']
                                # Within-run resume: read the saved position from
                                # the cache file (written by save_progress), not from
                                # _resolve_refresh_strategy which always returns None.
                                direct_resume_state = latest_cache.get('direct_resume_state') if latest_cache else None
                                retry_suffix = self._direct_resume_log_suffix(direct_resume_state)
                                run_log.info(f"Retrying with {len(resume_from)} "
                                             f"cached citations from previous "
                                             f"attempt{retry_suffix}",
                                             module="fetch", indent=2)
                    if not fetch_completed:
                        citations = self._fetch_citations_with_progress(
                            citedby_url, None, title, num_citations,
                            pub_url, pub.get('year', 'N/A'), resume_from,
                            completed_years_in_current_run=completed_years_in_current_run,
                            prev_scholar_count=prev_scholar_count,
                            partial_year_start=partial_year_start,
                            saved_dedup_count=saved_dedup_count,
                            allow_incremental_early_stop=allow_incremental_early_stop,
                            force_year_rebuild=force_year_rebuild,
                            selective_refresh_years=selective_refresh_years,
                            rehydrated_year_fetch_diagnostics=rehydrated_year_fetch_diagnostics,
                            pub_obj=pub,
                            fetch_policy=fetch_policy,
                            direct_resume_state=direct_resume_state,
                        )
                        fetch_completed = True
                    num_citations = pub['num_citations']
                    # Update in-memory state from save_progress so Done log
                    # and _save_output use the latest diagnostics.
                    cache_snapshot = self._load_citation_cache(title)
                    if cache_snapshot:
                        if not getattr(self, '_paper_states', None):
                            self._paper_states = {}
                        # The snapshot is written mid-fetch and knows nothing
                        # about the cross-run stall counters, so carry them over
                        # from the pre-fetch state before replacing it.
                        previous_state = to_paper_fetch_state(
                            self._paper_states.get(title))
                        self._paper_states[title] = PaperState(
                            fetch=PaperFetchState.from_dict(cache_snapshot)
                            .inherit_stall_tracking(previous_state),
                            citations=citations or [],
                        )
                    # Use per-year diagnostics for year-based fetch (authoritative, per-run).
                    # Only use them when fetch_policy is year to avoid stale state from
                    # a previous paper's year-based fetch polluting direct fetch totals.
                    year_fetch_diagnostics = (
                        getattr(self, '_year_fetch_diagnostics', None)
                        if fetch_policy.get('strategy') == 'year'
                        else None
                    )
                    if year_fetch_diagnostics:
                        seen_total = sum(d.get('seen_total', 0) for d in year_fetch_diagnostics.values())
                        run_dedup = sum(d.get('dedup_count', 0) for d in year_fetch_diagnostics.values())
                    else:
                        run_dedup = self._dedup_count
                        seen_total = len(citations) + run_dedup
                    dedup_str = f", {run_dedup} dupes" if run_dedup else ""
                    histogram_total = sum(
                        d.get('histogram_count', d.get('scholar_total', 0))
                        for d in (year_fetch_diagnostics or {}).values()
                    ) if year_fetch_diagnostics else 0
                    new_str = f", {self._new_citations_count} new this paper" if self._new_citations_count else ""
                    # Show the fetch target comparison.
                    if year_fetch_diagnostics:
                        target = histogram_total
                        target_label = 'histogram_total'
                    else:
                        target = num_citations
                        target_label = 'scholar_total'
                    if target is not None:
                        cmp_sym = '≥' if seen_total >= target else '<'
                        diag = f"  {fetch_policy.get('strategy', 'direct')}: seen_total={seen_total} {cmp_sym} {target_label}={target}"
                    else:
                        diag = "  target unavailable"
                    if histogram_total > 0:
                        unyeared = max(0, num_citations - histogram_total)
                        run_log.info(f"Done: {len(citations)} cached, {seen_total} seen{dedup_str}{new_str} "
                                     f"(scholar={num_citations}, histogram={histogram_total}, unyeared={unyeared})",
                                     module="paper", indent=1)
                        run_log.info(diag.strip(), module="paper", indent=1)
                    else:
                        run_log.info(f"Done: {len(citations)} cached, {seen_total} seen{dedup_str}{new_str} "
                                     f"(scholar_total={num_citations})",
                                     module="paper", indent=1)
                        run_log.info(diag.strip(), module="paper", indent=1)
                    year_counts = self._year_count_map(citations)
                    if year_counts:
                        year_total = sum(year_counts.values())
                        unyeared = max(0, len(citations) - year_total)
                        year_summary = self._format_year_count_summary(year_counts)
                        unyeared_suffix = f", unyeared={unyeared}" if unyeared else ""
                        run_log.debug(f"Year summary: {year_summary}{unyeared_suffix}",
                                      module="year", indent=2)
                    # Read diagnostics from in-memory PaperFetchState (updated above).
                    pst = to_paper_fetch_state(getattr(self, '_paper_states', {}).get(title) if getattr(self, '_paper_states', None) else None)
                    direct_fetch_diagnostics = (pst.direct_fetch_diagnostics or {}) if pst else {}
                    has_direct_fetch_summary = direct_fetch_diagnostics.get('scholar_total') is not None
                    direct_underfetched = (
                        has_direct_fetch_summary
                        and (direct_fetch_diagnostics.get('seen_total') or 0) < direct_fetch_diagnostics['scholar_total']
                    )
                    if has_direct_fetch_summary:
                        if direct_underfetched:
                            run_log.info("Direct fetch under-fetched; recording current results",
                                         module="paper", indent=1)
                        else:
                            run_log.info(self._direct_fetch_diagnostics_message(direct_fetch_diagnostics),
                                         module="paper", indent=1)
                    break

                except Exception as e:
                    is_post_fetch_failure = fetch_completed
                    if is_post_fetch_failure:
                        if post_fetch_retry_attempted:
                            raise RuntimeError(
                                f"Post-fetch reconciliation failed after retry: {type(e).__name__}: {e}"
                            ) from e
                        post_fetch_retry_attempted = True
                    else:
                        post_fetch_retry_attempted = False
                    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    # In interactive mode show attempt number only; in non-interactive
                    # mode show X/MAX_RETRIES so the user knows when it will give up.
                    attempt_str = (str(attempt) if self.interactive_captcha
                                   else f"{attempt}/{MAX_RETRIES}")
                    total_new = self._run_new_citations_total + max(0, self._new_citations_count)
                    run_log.warn(f"Error (attempt {attempt_str}, "
                                 f"pages: {self._session_ctx.citation_page_count} / "
                                 f"requests: {self._session_ctx.total_page_count} "
                                 f"({self._session_ctx.curl_page_count} this curl), "
                                 f"new citations: {total_new}): {e}",
                                 module="paper", indent=1)
                    if is_post_fetch_failure:
                        continue
                    # Non-interactive: give up after MAX_RETRIES attempts
                    if not self.interactive_captcha and attempt >= MAX_RETRIES:
                        traceback.print_exc()
                        run_log.error("All retry attempts exhausted. Terminating.",
                                      module="paper")
                        # run()'s finally writes the output (including the
                        # in-flight paper's partial citations); saving here too
                        # would write a second, less complete file on the way out.
                        sys.exit(1)
                    # Offer interactive captcha solve when --interactive-captcha is set.
                    # In interactive mode we loop indefinitely — the user decides when
                    # to give up by killing the program.
                    if self.interactive_captcha:
                        solved = self._try_interactive_captcha(
                            getattr(self, '_current_attempt_url',
                                    getattr(self, '_last_scholar_url',
                                            'https://scholar.google.com/scholar')))
                        if solved:
                            run_log.info(f"Retrying with injected cookies "
                                         f"(attempt {attempt + 1})...",
                                         module="http", indent=2)
                            continue  # skip wait, go to next attempt
                    run_log.debug(f"Progress already saved to cache by "
                                  f"PageVisit/batch", module="paper", indent=2)

            citations = self._store_result(results, idx, pub, citations or [])
            self._updated_titles.add(title)
            self._run_new_citations_total += self._new_citations_count
            self._new_citations_count = 0  # consumed by _run_new_citations_total
            # Clear scholar_changed after a successful fetch (state was already
            # updated above, inside the while loop), then fold this attempt's
            # outcome into the stall tracking — an interrupted fetch never
            # reaches here, so it cannot count as an identical result.
            pst = to_paper_fetch_state(getattr(self, '_paper_states', {}).get(title) if getattr(self, '_paper_states', None) else None)
            if pst:
                pst.clear_scholar_changed()
                pst.record_fetch_outcome()

            if fetch_idx < (self.limit or len(need_fetch)):
                run_log.info(f"Next paper... [{self._wait_status()}]",
                             module="paper", indent=1)

        # 最后一篇（以及被 --limit 截断后仍未落盘的条目）统一补一次
        for _prev in results:
            if _prev is not None and (
                    (_prev.get('pub') or {}).get('title') in self._updated_titles):
                self._checkpoint_paper(_prev.get('pub') or {},
                                       _prev.get('citations') or [])

    def _inject_cookies_from_curl(self, curl_str):
        """Parse cookies and selected headers from a pasted cURL command."""
        result = _int_inject_cookies(
            curl_str,
            curl_header_allowlist=self._curl_header_allowlist,
            last_scholar_url=self._last_scholar_url,
            injected_cookies_ref=self._injected_cookies,
            injected_header_overrides_ref=self._injected_header_overrides,
            curl_save_path=self._curl_save_path,
        )
        if result > 0:
            self._session_ctx.curl_page_count = 1
        return result

    def _harvest_cookies_from_browser(self, url=None):
        """Optional: open a visible browser and harvest the session automatically.

        Only used when the human types 'browser' at a cookie prompt *and* this
        interpreter has playwright.  Everywhere else the manual paste flow is
        untouched, so the crawler gains no hard dependency.
        """
        target = url or getattr(self, '_last_scholar_url', '') or 'https://scholar.google.com/'
        return _int_try_browser_harvest(target, inject_fn=self._inject_cookies_from_curl)

    def _try_interactive_captcha(self, url):
        """Prompt user to solve captcha manually and inject resulting cookies.

        等待期间每 `CURL_RETRY_AFTER_HOURS` 小时自动重试这条请求一次（用户定：
        防止用户忘记处理而白等一整天）；重试成功就当作"已解决"，调用方接着跑。
        与其它等待一样按 `--accelerate` 缩放。
        """
        ctx = getattr(self, '_session_ctx', None)
        scale = float(getattr(ctx, 'delay_scale', 1.0) or 1.0)
        result = _int_try_interactive_captcha(
            url,
            inject_fn=self._inject_cookies_from_curl,
            harvest_fn=self._harvest_cookies_from_browser,
            retry_after_hours=_CURL_RETRY_AFTER_HOURS * scale,
        )
        if result:
            self._captcha_solved_count += 1
            # 解完验证码 = 一次不短的中断：把 mandatory-break 的计时**清零** ✓
            # （否则刚解完验证码又会紧接着撞上 3–6 分钟长休 ✗）
            ctx = getattr(self, '_session_ctx', None)
            if ctx is not None:
                _ss_reset_break_counter(ctx)
        return result

    def _wait_proxy_switch(self, max_hours=24):
        """Wait up to max_hours (shortened by --accelerate) for the user to switch proxy/IP."""
        return _int_wait_proxy_switch(max_hours, scale=self._delay_scale)

    def _cite_work(self, citations, cache_path):
        """兜底段这一遍会真正改动的行数（补 cite 或发请求），纯计算、不发请求。

        用来决定要不要打 `── Cite dialogs ──` 段标题：0 表示这一段无事可做。
        """
        from code.venue_quality import citation_needs_cite_dialog

        cache = _cite_format.load_cite_cache(cache_path)
        work = 0
        for citation in citations or []:
            cid = _cite_format.normalize_cid((citation or {}).get('cid'))
            if not cid:
                continue
            entry = cache.get(cid)
            if entry is not None and entry.get('unavailable'):
                if not _cite_format.unavailable_verdict_is_fresh(entry):
                    work += 1          # 否证过期 → 会重问
                continue
            if entry is None:
                if citation_needs_cite_dialog(citation):
                    work += 1
            elif not citation.get('cite'):
                work += 1              # 缓存命中但行上还没有 cite → 会补上
        return work

    def _accumulate_cite_stats(self, stats):
        """把一次 cite-format 调用的统计加进本轮累计（缺键/坏值按 0 算）。"""
        if not isinstance(stats, dict):
            return
        for key in _CITE_STAT_KEYS:
            try:
                self._cite_stats[key] += int(stats.get(key) or 0)
            except (TypeError, ValueError):
                pass

    def _cite_coverage(self, final_results):
        """产物里"带 cite"的行数与"五格式齐全"的行数（只数，不发请求）。"""
        with_cite = full = 0
        for entry in final_results or []:
            for citation in entry.get('citations') or []:
                payload = citation.get('cite')
                if not isinstance(payload, dict) or not payload:
                    continue
                with_cite += 1
                if all(label in payload for label in _cite_format.FORMAT_LABELS):
                    full += 1
        return with_cite, full

    def _enrich_cite_formats(self, final_results):
        """Fill ``citation['cite']`` from Scholar's Cite dialog (on by default).

        One request per citation that carries a ``cid``.  Requests reuse the
        patched scholarly session that
        ``_patch_scholarly()`` installed, so the usual waits, captcha recovery and
        proxy prompts apply; anything already parsed is served from
        ``output/cite_format_cache.json`` without a request.  Returns the stats
        dict, or None when no navigator is available (the output is still written).
        """
        nav = getattr(scholarly, '_Scholarly__nav', None)
        get_soup = getattr(nav, '_get_soup', None)
        get_page = getattr(nav, '_get_page', None)
        if not callable(get_soup):
            run_log.warn("Cite dialogs unavailable (no scholarly navigator); "
                         "leaving citation['cite'] empty",
                         module="cite", indent=1)
            return None
        citations = [c for result in final_results
                     for c in (result.get('citations') or [])
                     if isinstance(c, dict)]
        # 这里的 cid 是从产物里读回来的旧句柄（Scholar 按每次渲染发放，会过期）。
        # 404 一律当瞬时失败：不写"7 天不可用"，下一次再问。
        cache_path = os.path.join(self.output_dir, _cite_format.CACHE_FILENAME)
        # 先数"这一段会真正改动多少行"（纯函数、零请求）：0 就不打段标题 —— 一段
        # 什么都没做的 section 只会让人以为又要抓一遍。
        work = self._cite_work(citations, cache_path)
        if work:
            run_log.section(f"Cite dialogs · {work} row(s) to resolve", module="cite")
        else:
            run_log.debug("Cite dialogs: nothing left to resolve",
                          module="cite", indent=1)
        stats = _cite_format.enrich_citations_with_cite_formats(
            citations,
            cache_path=cache_path,
            get_soup=get_soup,
            get_page=get_page,
        )
        self._accumulate_cite_stats(stats)
        # 一遍的细节留在 DEBUG；INFO 只留"这一轮到底拿到多少 cite"这一条结论。
        run_log.debug(f"cite pass: resolved {stats['resolved']}/{stats['with_cid']} "
                      f"(fetched {stats['fetched']}, cached {stats['cache_hits']}, "
                      f"failed {stats['failed']}, no cid {stats['missing_cid']}, "
                      f"no dialog {stats['unavailable']}, "
                      f"already complete {stats['skipped_complete']})",
                      module="cite", indent=2)
        if work:
            s = self._cite_stats
            with_cite, full_five = self._cite_coverage(final_results)
            run_log.info(f"cite dialogs: {with_cite}/{len(citations)} rows now carry "
                         f"formats ({full_five} with all five) | this run downloaded "
                         f"{s['fetched']}, no dialog (404) {s['unavailable']}, "
                         f"failed {s['failed']}, already complete "
                         f"{s['skipped_complete']}, no cid {s['missing_cid']}",
                         module="cite", indent=1)

        return stats

    def write_baseline(self):
        """抓取开始前：把**全部论文**的当前快照写进 `paper_citations.json`。

        目录调整必须在抓取前全部完成；不需要更新的数据先确定落盘；后续抓取只更新部分
        目录。这个 baseline 产物让阶段 2 在长抓取开始前就能拿到一份完整、编号已对齐的
        输入（未更新论文用上一版引文/状态），不必等整轮结束。
        **不写** `citations_meta.json`：已有目录里的数据不动，只有真正抓取到的论文
        才会在后续 checkpoint / 最终保存时更新。
        """
        try:
            profile = getattr(self, "_profile_data", None)
            if not profile:
                if not os.path.exists(self.profile_json):
                    return
                with open(self.profile_json, "r", encoding="utf-8") as f:
                    profile = json.load(f)
                self._profile_data = profile
            publications = profile.get("publications") or []
            if not publications:
                return
            prev = self._checkpoint_previous_by_title()
            built = []
            for pub in publications:
                title = (pub or {}).get("title", "")
                previous = prev.get(title) or {}
                citations = list(previous.get("citations") or [])
                entry = {k: v for k, v in previous.items()
                         if k not in ("pub", "citations")}
                entry["pub"] = PubInfo.from_dict(pub).to_dict() if pub else {}
                entry["citations"] = citations
                built.append(entry)
            assign_entry_indices(built, prev)
            payload = {
                "author_id": self.author_id,
                "papers": built,
                "fetch_time": datetime.now().isoformat(),
                "baseline": True,
                "total_papers": len(built),
                "total_citations": sum(len(e.get("citations") or []) for e in built),
            }
            write_json_atomic(self.out_json, payload,
                              ensure_ascii=False, indent=2)
            self._baseline_titles = {
                (e.get("pub") or {}).get("title", "") for e in built
                if (e.get("pub") or {}).get("title")
            }
            run_log.section("Baseline snapshot (before fetch)", module="output")
            run_log.info(f"wrote {self.out_json} · {len(built)} papers, "
                         f"{payload['total_citations']} cached citations",
                         module="output", indent=1)
        except Exception as exc:   # noqa: BLE001 —— 绝不能挡住抓取
            run_log.warn(f"baseline snapshot failed: {type(exc).__name__}: {exc}",
                         module="output", indent=1)

    def _checkpoint_previous_by_title(self):
        """上一版产物按标题索引（与 `_save_output` 同一来源），只读一次。"""
        if self._checkpoint_prev is not None:
            return self._checkpoint_prev
        prev = {}
        path = self.out_json
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for item in data.get("papers", []) or []:
                    title = (item.get("pub") or {}).get("title", "")
                    if title:
                        prev[title] = item
            except (OSError, ValueError):
                prev = {}
        self._checkpoint_prev = prev
        return prev

    def _current_fetch_state(self, title):
        """这篇论文此刻的抓取状态（写进增量产物，供下一轮直接续跑）。"""
        pst = to_paper_fetch_state((getattr(self, '_paper_states', None) or {}).get(title))
        if pst is None:
            snap = (getattr(self, '_mid_paper_state', None) or {}).get(title)
            if snap and snap.get('fetch_strategy'):
                pst = to_paper_fetch_state(snap)
        return pst.to_dict() if pst is not None else {}

    def _product_entries_by_title(self):
        """正式产物里现有的 entries（按标题索引），只读一次。"""
        if self._product_entries is not None:
            return self._product_entries
        entries = {}
        try:
            with open(self.out_json, 'r', encoding='utf-8') as f:
                data = json.load(f)
            for item in data.get('papers', []) or []:
                title = (item.get('pub') or {}).get('title', '')
                if title:
                    entries[title] = item
        except (OSError, ValueError):
            entries = {}
        self._product_entries = entries
        return entries

    def _write_product_progress(self):
        """把已完成论文的结果写进**正式产物**（每篇一次，原子写）。

        「按论文条目写入」：一篇抓完，产物里那篇就是最新的；中断（含 kill -9 / 断电）
        之后磁盘上的产物仍然是"每篇都是最新的"，下一轮从它续跑即可，不必重抓。
        写的就是 `author_<ID>_paper_citations.json` 本身 —— 不是另一份快照，
        所以不存在"两份真相"。
        """
        if not self._checkpoint_enabled:
            return
        try:
            known = self._product_entries_by_title()
            entries = []
            for publication in self._checkpoint_publications or []:
                pub = publication or {}
                title = pub.get('title', '')
                entry = self._checkpoint_entries.get(title)
                if entry is None:
                    entry = known.get(title) or {
                        'pub': PubInfo.from_dict(pub).to_dict() if pub else {},
                        'citations': [],
                    }
                entries.append(entry)
            payload = {
                'author_id': self.author_id,
                'papers': entries,
                'total_papers': len(entries),
                'total_citations': sum(len(e.get('citations') or []) for e in entries),
                'fetch_time': datetime.now().isoformat(),
                # 仍在抓取中：沿用 baseline 标记（真正的完成态由收尾的 `_save_output` 写）
                'baseline': True,
            }
            write_json_atomic(self.out_json, payload, ensure_ascii=False, indent=2)
            self._save_json_written = True
        except Exception as exc:   # noqa: BLE001 —— 增量落盘绝不能挡住抓取
            run_log.warn(f"product progress write failed: {exc}",
                         module="output", indent=1)

    def _checkpoint_paper(self, pub, citations):
        """每篇处理完后的阶段性落盘：meta + cite 文件 + partial 产物。

        只写**这篇**的数据，绝不重写其它论文；幂等（同一标题只写一次）。失败只告警，
        绝不影响抓取主流程（与 `_save_output` 的落盘策略一致）。
        """
        if not self._checkpoint_enabled:
            return
        try:
            title = (pub or {}).get("title", "")
            if not title or title in self._checkpointed:
                return
            citations = list(citations or [])
            entry = {"pub": PubInfo.from_dict(pub).to_dict() if pub else {},
                     "citations": citations}
            assign_entry_indices([entry], self._checkpoint_previous_by_title())
            from code.config import papers_root
            root = papers_root(self.output_dir, self.author_id)
            write_cite_files(root, entry.get("pub") or {}, citations)
            write_citations_meta_for_pub(root, entry.get("pub") or {}, citations)
            state = self._current_fetch_state(title)
            if state:
                entry['_fetch_state'] = state
            self._checkpoint_entries[title] = entry
            self._checkpointed.add(title)
            self._write_product_progress()
        except Exception as exc:   # noqa: BLE001 —— 阶段性落盘绝不能挡住抓取
            run_log.warn(f"checkpoint write failed for "
                         f"{(pub or {}).get('title', '?')[:60]}: {exc}",
                         module="output", indent=1)

    def _save_output(self, results):
        """Save citation results to JSON and Excel."""
        run_log.section("Saving Output Files", module="output")
        profile = getattr(self, '_profile_data', None)
        if profile is None and os.path.exists(self.profile_json):
            with open(self.profile_json, 'r', encoding='utf-8') as f:
                profile = json.load(f)
        publications = profile.get('publications', []) if profile else []
        paper_states = getattr(self, '_paper_states', {})
        # In-run snapshots written by save_progress.  For a paper whose fetch was
        # interrupted or aborted this run, the mid-paper snapshot is the only
        # place holding the live probe and the citations fetched so far — the
        # start-of-run state would persist "complete" for a paper that still has
        # unfetched citations, so those citations would never be resumed.
        mid_paper_states = getattr(self, '_mid_paper_state', None) or {}

        def _freshest_fetch_state(title):
            snapshot = mid_paper_states.get(title)
            # Only a self-describing snapshot may replace the persisted state.
            # Year-mode snapshots always carry fetch_strategy plus the live probe;
            # a direct-mode snapshot from a mid-fetch save has neither (they are
            # only built once the batch finishes), so it would drop the direct
            # diagnostics the completeness check needs and slot the paper into
            # the year rule instead — reporting "complete" for a paper that is
            # still missing citations.
            using_snapshot = bool(snapshot and snapshot.get('fetch_strategy'))
            source = snapshot if using_snapshot else paper_states.get(title)
            pst = to_paper_fetch_state(source)
            if pst is None:
                return {}
            if using_snapshot:
                # The snapshot knows the live probe but nothing about the
                # cross-run stall counters: save_progress() builds it without
                # them and record_fetch_outcome() updates _paper_states after the
                # fetch.  Carry them over, or the persisted count restarts at 0
                # every run and stall detection never fires.
                stored = to_paper_fetch_state(paper_states.get(title))
                if stored is not None:
                    pst._stall_signature = stored.stall_signature
                    pst._stall_count = stored.stall_count
            return pst.to_dict()
            return pst.to_dict() if pst else {}

        def _build_entry(pub, citations):
            """Build output entry with correct _fetch_state."""
            title = pub.get('title', '') if pub else ''
            raw_count = len(citations)
            citations = self._dedup_citations_for_output(citations, title)
            dropped = max(0, raw_count - len(citations))
            fetch_state = _freshest_fetch_state(title)
            current_total = pub.get('num_citations') if pub else None
            if current_total is not None and fetch_state:
                fetch_state['num_citations_on_scholar'] = current_total
                for diag_key in ('year_fetch_diagnostics', 'direct_fetch_diagnostics'):
                    diag = fetch_state.get(diag_key)
                    if isinstance(diag, dict):
                        diag['scholar_total'] = current_total
                        diag['cached_total'] = len(citations)
                        if dropped:
                            # 去重只改变"行怎么分组"，绝不改变"已经抓了多少"：
                            # `seen_total` 是抓取时写下的、也是完整性判据唯一看的字段，保持不动；
                            # 把丢掉的行数补进 `dedup_count`，让恒等式
                            # `cached_total + dedup_count == seen_total` 在**任何时刻**都成立
                            # （否则统计口径自相矛盾：直接模式的 `dedup_count` 不会被读侧重算）。
                            diag['dedup_count'] = int(diag.get('dedup_count') or 0) + dropped
            if fetch_state:
                # 逐年记录同样要对着落盘结果收口：`cached_total` 是这一年**实际存下来的
                # 行数**，`seen_total` 仍是抓取时的事实。不重算的话，文件里 1,377 行、
                # 记录却声称 1,379 行（某一年比实际"满"一条，日志里看不出来）。
                _os_resync_year_record_counts(fetch_state.get('year_records'), citations)
            state_obj = PaperFetchState.from_dict(fetch_state)
            fetch_state = state_obj.to_dict()
            pub_out = PubInfo.from_dict(pub).to_dict() if pub else {}
            return {
                'pub': pub_out,
                'citations': citations,
                'fetch_complete': state_obj.is_complete(),
                **({'_fetch_state': fetch_state} if fetch_state else {}),
            }

        # 引用编号（阶段 1 产生、**不可变**）：分配要对照**上一版产物**，
        # 所以先把上一版按标题索引读出来（只读阶段 1 自己的文件 ✓）。
        previous_by_title = {}
        output_json = getattr(self, 'out_json', None)   # 产物路径（__init__ 里定：author_<ID>_paper_citations.json）
        previous_path = output_json if output_json else None
        if previous_path and os.path.exists(previous_path):
            try:
                with open(previous_path, 'r', encoding='utf-8') as f:
                    previous_data = json.load(f)
                for item in previous_data.get('papers', []) or []:
                    pub_title = (item.get('pub') or {}).get('title', '')
                    if pub_title:
                        previous_by_title[pub_title] = item
            except (OSError, ValueError) as exc:
                run_log.warn(f"could not read the previous output for citation "
                             f"indices: {exc}", module="output", indent=1)

        final_results = []
        for i, r in enumerate(results):
            if r is not None:
                pub = r['pub']
                citations = r.get('citations', [])
                final_results.append(_build_entry(pub, citations))
            else:
                pub = publications[i] if i < len(publications) else {}
                title = pub.get('title', '')
                # Prefer this run's partial progress (mid-paper snapshot), then
                # the last known state, so an interrupted fetch keeps whatever
                # it already collected.
                snapshot = mid_paper_states.get(title)
                if snapshot and snapshot.get('citations') is not None:
                    citations = snapshot['citations']
                else:
                    ps = paper_states.get(title)
                    citations = getattr(ps, 'citations', None) or []
                final_results.append(_build_entry(pub, citations))
        # 编号分配：对**去重后**的最终列表算，并写回每条引文与 entry（见 code/citation_index.py）
        assign_entry_indices(final_results, previous_by_title)
        # 带 Cite 对话框数据的条目落成 `citations/<NNNN>-<slug>.json`（与 PDF 同前缀 ✓，
        # 不再内联进 JSON）；没有 cite 的条目不产生文件。
        try:
            from code.config import papers_root
            _root = papers_root(self.output_dir, self.author_id)
            # 抓取前 baseline 已把不需要更新的数据落盘；最终保存**只更新**真正抓过
            # （dirty/updated）或 baseline 里没有的论文，不再全树重写。
            _write_titles = self._updated_titles | self._dirty_titles
            for entry in final_results:
                _title = (entry.get('pub') or {}).get('title', '')
                if (self._baseline_titles and _title in self._baseline_titles
                        and _title not in _write_titles):
                    continue
                _written, _unchanged, _missing_dir = write_cite_files(
                    _root, entry.get('pub') or {}, entry.get('citations') or [])
                self._cite_files_written += _written
                self._cite_files_unchanged += _unchanged
                # `citations_meta.json` 的**主体**也归阶段 1：只写自己的字段 ✓，
                # 阶段 2 的下载字段与退役编号的旧条目**原样保留** ✓（只动自己的数据 ✓）。
                write_citations_meta_for_pub(_root, entry.get('pub') or {},
                                             entry.get('citations') or [])
            if self._cite_files_written:
                run_log.info(f"cite files: {self._cite_files_written} written"
                             f"{'' if not self._cite_files_unchanged else ', ' + str(self._cite_files_unchanged) + ' unchanged'}",
                             module="output", indent=1)
        except Exception as exc:   # noqa: BLE001 —— 落盘失败绝不影响抓取主流程
            run_log.warn(f"could not write cite files: {exc}",
                         module="output", indent=1)
        total_cites = sum(len(r['citations']) for r in final_results)
        # Papers that exist in the previous output but not in the current profile
        # are not written any more.  Surface it instead of dropping citations
        # that took hours to collect.
        current_titles = {r['pub'].get('title', '') for r in final_results}
        dropped_titles = [title for title in getattr(self, '_paper_states', {})
                          if title and title not in current_titles]
        if dropped_titles:
            run_log.warn(f"{len(dropped_titles)} paper(s) present in the previous "
                         f"output are missing from the current profile and are "
                         f"dropped (e.g. "
                         f"{', '.join(sorted(dropped_titles)[:2])[:110]})",
                         module="output", indent=1)

        # Opt-in: resolve every citation's five formats from the Cite dialog
        # (keyed by the row's cid) — after the first product write, so an
        # interrupt here costs only the dialogs, never the citations.
        output_payload = {
            'author_id': self.author_id,
            'fetch_time': datetime.now().isoformat(),
            'total_papers': len(final_results),
            'total_citations_collected': total_cites,
            'papers': final_results,
        }

        def write_product(*, with_dialogs=False):
            """Write the consolidated product (called twice: before/after the dialogs)."""
            output_payload['fetch_time'] = datetime.now().isoformat()
            write_json_atomic(self.out_json, output_payload,
                              ensure_ascii=False, indent=2)
            self._save_json_written = True
            note = " (with this run's Cite dialogs)" if with_dialogs else ""
            run_log.info(f"Saved JSON{note}: {self.out_json}",
                         module="output", indent=1)

        # **先写产物，再去抓 Cite 对话框**：对话框那一步逐条重试，是整次保存里最长、
        # 最容易被 Ctrl+C 打断的一段；它只是给已抓到的引用**补字段**，打断它绝不该连引用
        # 一起丢。
        write_product()
        self._save_stage = "json"

        dialogs_completed = False
        if getattr(self, 'cite_formats', False):
            try:
                self._enrich_cite_formats(final_results)
                dialogs_completed = True
            except KeyboardInterrupt:
                run_log.warn("Citation-format step interrupted; the product written "
                             "above stays (the cache keeps what was resolved)",
                             module="cite", indent=1)
            except _CiteDialogsStalled:
                run_log.warn("citation-format step stopped: the Cite endpoint is "
                             "answering 404 in batches; the product written above "
                             "stays, the rest is retried next run",
                             module="cite", indent=1)
            except Exception as e:
                run_log.warn(f"citation-format step failed "
                             f"({type(e).__name__}: {e}); writing the output "
                             f"without it", module="cite", indent=1)

        # `venue_key` / `venue_key_source` 是**派生字段**：序列化前统一重算 ✓。
        # 缓存恢复的行（`citation_fetch` 直接复用上一轮的 dict）不带这两个字段，照抄会让
        # "上一轮抓到过 Cite 对话框"的键在一次重抓后静默消失 ✗。
        # 重算是纯函数、幂等，与 `citation_index.meta_entry()` / 各数据修复工具**同一入口** ✓。
        try:
            _ci_refresh_venue_keys([c for entry in final_results
                                    for c in (entry.get('citations') or [])])
        except Exception as exc:   # noqa: BLE001 —— 派生字段刷新失败绝不影响抓取落盘
            run_log.warn(f"could not refresh venue keys: {exc}",
                         module="venue", indent=1)

        if dialogs_completed:
            try:
                write_product(with_dialogs=True)
            except KeyboardInterrupt:
                run_log.warn("interrupted while rewriting the product with the Cite "
                             "dialogs; the version without them is already on disk",
                             module="output", indent=1)

        # The Excel file is a convenience view; a failure there must not abort a
        # run whose data is already on disk.
        try:
            self._save_xlsx(final_results, metadata=output_payload)
            run_log.info(f"Saved Excel: {self.out_xlsx}", module="output", indent=1)
            self._save_stage = "xlsx"
        except Exception as e:
            run_log.warn(f"could not write {self.out_xlsx}: "
                         f"{type(e).__name__}: {e}", module="output", indent=1)

        total_papers = len(results)  # includes None slots (total publications)
        fetched_str = f", {self._papers_fetched_count} fetched" if self._papers_fetched_count else ""
        new_str = f", {self._run_new_citations_total} new" if self._run_new_citations_total else ""
        run_log.section("Run summary", module="summary")
        run_log.info(f"papers: {len(final_results)}/{total_papers}{fetched_str}, "
                     f"{total_cites} collected citation records{new_str}",
                     module="summary")
        curl_pages = self._session_ctx.curl_page_count
        pages_info = (f"{getattr(self._session_ctx, 'citation_page_count', 0)} pages / "
                      f"{self._session_ctx.total_page_count} requests "
                      f"({curl_pages} this curl)")
        run_log.info(f"elapsed {self._elapsed_str()}"
                     f" | {pages_info}"
                     f" | {self._run_new_citations_total} new citations"
                     f" | output total = collected per-paper citation records",
                     module="summary")
        totals = citation_id_totals(final_results)
        run_log.info(
            f"cite coverage: {totals['rows_with_cid']}/{totals['rows']} rows carry a cid "
            f"(and {totals['rows_with_cid_and_cite']} of those carry a Cite dialog) "
            f"| papers: {totals['papers_all_cid']}/{totals['papers']} fully cid'd, "
            f"{totals['papers_all_cid_and_cite']}/{totals['papers']} fully cid'd + dialogued",
            module="summary")
        self._save_stage = "done"

        return True


# ============================================================
# CLI Entry Point
# ============================================================

from code.cli import parse_args  # noqa: F401


def citation_id_totals(results):
    """数一遍"有多少条目带 cid / 带 cite"，以及"有多少篇论文全都有"。

    入口与测试共用同一份判据：**行**（施引条目）看 `cid` 与 `cite`；**篇**（论文）只有在
    它**每一条**引用都带 cid（或 cid + cite）时才算"全有"。缺 cid 的行意味着对话档次轮
    根本寻址不到 —— 那是要靠重走列表页才能补的数据。
    """
    rows = with_cid = with_cite = papers = full_cid = full_cite = 0
    for entry in results or []:
        citations = (entry or {}).get('citations') or []
        papers += 1
        missing_cid = missing_cite = 0
        for citation in citations:
            rows += 1
            has_cid = bool((citation or {}).get('cid'))
            has_cite = bool((citation or {}).get('cite'))
            if has_cid:
                with_cid += 1
            else:
                missing_cid += 1
            if has_cid and has_cite:
                with_cite += 1
            else:
                missing_cite += 1
        # 没有引用行的论文谈不上"全都有 cid"：不计入分子（否则空论文会虚增比例）。
        if citations and not missing_cid:
            full_cid += 1
        if citations and not missing_cite:
            full_cite += 1
    return {
        'papers': papers, 'rows': rows,
        'rows_with_cid': with_cid, 'rows_with_cid_and_cite': with_cite,
        'papers_all_cid': full_cid, 'papers_all_cid_and_cite': full_cite,
    }


def _order_key(pub):
    """论文在前后两版 profile 之间的匹配键：URL 优先，否则归一化标题。"""
    pub = pub or {}
    url = (pub.get("url") or "").strip()
    if url:
        return "url:" + url
    title = "".join(ch.lower() for ch in (pub.get("title") or "") if ch.isalnum())
    return "title:" + title


def paper_order_changes(prev_profile, curr_profile):
    """返回 `(changed, added, removed)`，不写日志，便于单测。

    `changed` = `[(old_no, new_no, title), …]`；`added` / `removed` 是对应标题。
    只按 URL/标题匹配，不按旧 `no` —— `no` 本身就是会被重排的派生值。
    """
    old_pubs = list(getattr(prev_profile, "publications", None) or [])
    new_pubs = list(getattr(curr_profile, "publications", None) or [])
    if not old_pubs or not new_pubs:
        return [], [p.get("title", "") for p in new_pubs], []
    old_by_key = {}
    for pub in old_pubs:
        old_by_key[_order_key(pub)] = pub
    used = set()
    changed, added = [], []
    for pub in new_pubs:
        key = _order_key(pub)
        old = old_by_key.get(key)
        if old is None:
            added.append(pub.get("title", ""))
            continue
        used.add(key)
        if old.get("no") != pub.get("no"):
            changed.append((old.get("no"), pub.get("no"), pub.get("title", "")))
    removed = [pub.get("title", "") for key, pub in old_by_key.items()
               if key not in used]
    return changed, added, removed


def log_paper_order_changes(prev_profile, curr_profile, renumber_mode="apply"):
    """把阶段 1 的论文顺序变化写进日志。"""
    changed, added, removed = paper_order_changes(prev_profile, curr_profile)
    run_log.section("Paper order check", module="plan")
    if changed:
        for old_no, new_no, title in changed:
            old_s = f"{old_no:03d}" if isinstance(old_no, int) else "???"
            new_s = f"{new_no:03d}" if isinstance(new_no, int) else "???"
            run_log.info(f"{old_s} -> {new_s}  {title}", module="plan", indent=1)
        run_log.info(f"{len(changed)} paper(s) changed directory number "
                     f"(old -> new)", module="plan", indent=1)
        if renumber_mode != "apply":
            run_log.warn(f"目录维护模式={renumber_mode}：上面的编号变化不会全部落到"
                         f"目录名；需要 apply 才能对齐", module="plan", indent=1)
    else:
        run_log.info("No paper position changes", module="plan", indent=1)
    if added:
        run_log.info(f"{len(added)} new paper(s): "
                     + "; ".join(t[:60] for t in added[:10])
                     + (" …" if len(added) > 10 else ""), module="plan", indent=1)
    if removed:
        run_log.info(f"{len(removed)} paper(s) no longer in profile: "
                     + "; ".join(t[:60] for t in removed[:10])
                     + (" …" if len(removed) > 10 else ""), module="plan", indent=1)


def main():
    """
    CLI entry point.  Defined here (not in code.cli) so that tests can patch
    scholar_citation.parse_args / setup_proxy / AuthorProfileFetcher /
    PaperCitationFetcher and have those patches take effect.
    """
    args = parse_args()
    author_id = extract_author_id(args.author)

    os.makedirs(args.output_dir, exist_ok=True)
    # 论文数据树的物理位置在本仓库的 output 下：由本阶段负责**创建**，
    # 消费方（阶段 2 / 3.x / 阶段 4）一律经各自的 `papers` 符号链接读写。只建不删、幂等。
    papers_dir = ensure_papers_root(args.output_dir, author_id)
    logger.debug("Papers root: %s", papers_dir)

    original_stdout = sys.stdout
    log_file = None
    log_path = None
    try:
        logs_dir = os.path.join(args.output_dir, "logs")
        os.makedirs(logs_dir, exist_ok=True)
        log_name = f"author_{author_id}_run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
        log_path = os.path.join(logs_dir, log_name)
        # Keep output/logs/ bounded: older run logs move to logs/old/ (never
        # deleted — a run log is the only record of what that crawl did).
        kept, archived = prune_run_logs(logs_dir, keep_path=log_path)
        if archived:
            run_log.info(f"Archived {archived} old run log(s) to "
                         f"{os.path.join(logs_dir, LOG_ARCHIVE_DIRNAME)} "
                         f"(keeping the newest {kept})", module="output", indent=1)
        log_file = open(log_path, 'w', encoding='utf-8')
        sys.stdout = TeeStream(original_stdout, log_file)
        # 屏幕只留结论，日志文件里留**全部**：屏幕过滤掉的
        # DEBUG 行（每页进度、每次等待、每个年份的状态、请求 URL）由 run_log
        # 直接写进同一个文件；打印出来的行仍由 TeeStream 镜像，各写一份、不重复。
        run_log.attach_file(log_file)
        run_log.info(f"Run log: {log_path}", module='run')
        run_log.info(f"Author ID: {author_id}", module='run')
    except OSError as e:
        sys.stdout = original_stdout
        run_log.warn(f"Failed to open run log file: {e}", module="run")
        log_file = None
        log_path = None

    try:
        # Proxy settings: command line > crawler_config.json > system default.
        # The resolved values are also exported to the process environment
        # because httpx (and thus scholarly) only understands env proxies.
        proxy = resolve_proxy_config(
            getattr(args, 'proxy_url', None),
            getattr(args, 'no_proxy', None),
            getattr(args, 'config', None),
        )
        logger.debug("Proxy resolution: %s", proxy.describe())
        renumber_mode, renumber_source = resolve_renumber_papers(
            getattr(args, "renumber_papers", None), getattr(args, "config", None))
        logger.debug("Papers maintenance: %s (%s)", renumber_mode, renumber_source)
        cite_formats, cite_formats_source = resolve_cite_formats(
            getattr(args, 'cite_formats', None),
            getattr(args, 'config', None),
        )
        logger.debug("Cite-dialog step: %s (%s)", cite_formats, cite_formats_source)
        if not cite_formats:
            run_log.info("Cite dialogs: skipped (default; add --cite-dialog to fetch "
                         "them) — citation['cite'] stays empty, so citing entries "
                         "keep the list page's abbreviated authors and truncated venue",
                         module="cite", indent=1)
        else:
            run_log.info("Cite dialogs: enabled (one request per citing entry)",
                         module="cite", indent=1)
        setup_proxy(proxy.proxy_url, proxy.no_proxy)
        export_proxy_env(proxy.proxy_url, proxy.no_proxy)
        # Console-only logging: sys.stdout is the TeeStream that mirrors into the
        # run log, so a FileHandler here would be a second writer on the same
        # file and the two would overwrite each other's lines.
        setup_logging(verbose=getattr(args, 'verbose', False))
        logger.debug("fetch mode=%s skip=%s limit=%s interactive=%s accelerate=%s",
                     args.fetch_mode, args.skip, args.limit,
                     args.interactive_captcha, args.accelerate)

        delay_scale = args.accelerate
        if args.accelerate != 1.0 and not args.interactive_captcha:
            run_log.warn(f"--accelerate {args.accelerate} shortens every wait "
                         f"(Scholar rate-limits sooner). Use it with "
                         f"--interactive-captcha, which lets you solve a captcha "
                         f"without restarting", module="run", indent=1)

        # Patch scholarly before profile fetch so both phases share the same
        # HTTP/2 session — avoids the cold-session block on the first citation page.
        citation_fetcher = PaperCitationFetcher(
            author_id=author_id,
            output_dir=args.output_dir,
            limit=args.limit,
            skip=args.skip,
            fetch_mode=args.fetch_mode,
            interactive_captcha=args.interactive_captcha,
            delay_scale=delay_scale,
            cite_formats=cite_formats,
        )
        citation_fetcher._patch_scholarly()

        fetcher = AuthorProfileFetcher(author_id, args.output_dir, delay_scale=delay_scale)
        prev_profile = fetcher.load_prev_profile()
        success = fetcher.run()
        if not success:
            sys.exit(1)

        curr_profile = fetcher.load_prev_profile()

        # 只要论文顺序/目录编号变了，必须在日志里写明 old -> new。
        log_paper_order_changes(prev_profile, curr_profile, renumber_mode)

        # 目录调整必须在**抓取开始前**全部完成；不需要更新的数据先确定落盘。
        # 因此把维护与 baseline 放到“是否要抓”的判断之前：即使本轮无需抓取，目录/产物也已对齐。
        maint = run_papers_maintenance(args.output_dir, author_id, renumber_mode,
                                       log=print)
        # 上面那句只比较"上一版 profile 与本轮"，所以"没有位置变化"并不等于
        # "目录不用动"：更早的编号变化可能还没落地。这里补一条实际动作。
        applied = report_papers_maintenance(maint, log=lambda *_: None)
        if applied:
            run_log.info(applied, module="plan", indent=1)
        # 歧义 / 冲突的目录**这一轮不会被处理**，只写进了 manifest —— 日志里必须说一声，
        # 否则磁盘上留下一个旧目录，没人知道为什么。
        leftover = report_papers_leftovers(maint, log=lambda *_: None)
        if leftover:
            run_log.warn(leftover, module="plan", indent=1)
        citation_fetcher.write_baseline()

        if prev_profile and curr_profile:
            prev_citations = prev_profile.total_citations if prev_profile else -1
            curr_citations = curr_profile.total_citations if curr_profile else -2
            prev_pubs = prev_profile.total_publications if prev_profile else -1
            curr_pubs = curr_profile.total_publications if curr_profile else -2

            if prev_citations == curr_citations and prev_pubs == curr_pubs and args.fetch_mode != 'force':
                if not citation_fetcher.has_pending_work():
                    # The opt-in formats step runs inside Phase 2's save, so this
                    # shortcut must not swallow it while its cache does not cover
                    # the citations yet.
                    if not citation_fetcher.has_cite_format_work():
                        run_log.section("No changes detected", module="summary")
                        run_log.info(f"citations: {curr_citations}, publications: {curr_pubs}",
                                     module="summary")
                        run_log.info("All citation caches are complete. Skipping citation fetch.",
                                     module="summary")
                        return
                    run_log.info("No changes in totals, but the Cite-dialog step "
                                 "still has citations outside its cache. Continuing...",
                                 module="run")
                else:
                    run_log.info("No changes in totals, but some citations are "
                                 "incomplete. Continuing fetch...", module="run")

        success = citation_fetcher.run()
        if not success:
            sys.exit(1)
    finally:
        sys.stdout = original_stdout
        run_log.detach_file()
        if log_file is not None:
            log_file.flush()
            log_file.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        run_log.warn("Interrupted by user; what was written is listed above "
                     "(and in the run log).", module="run")
        sys.exit(0)
    except Exception as e:
        run_log.error(f"{e}", module="run")
        traceback.print_exc()
        sys.exit(1)

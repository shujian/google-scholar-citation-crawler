"""
code/fetch_session.py — Per-fetch session dataclasses.

BatchFetchSession — single paginated fetch from one URL.
YearFetchSession  — wraps one BatchFetchSession per year for year-mode papers.

These replace the previous FetchContext + closure-based state management.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from code.citation_models import ResumeState, FetchPolicy, YearRecord
from code.output_state import PaperFetchState
from code.common import SCHOLAR_PAGE_SIZE
from code.config import SHORT_WALK_REWIND_ROWS
from code.log_utils import run_log


# ---------------------------------------------------------------------------
# BatchFetchSession — single paginated fetch
# ---------------------------------------------------------------------------

@dataclass
class BatchFetchSession:
    """A single paginated fetch from one URL.

    run() iterates through all pages, collecting citation info dicts.
    The fetcher parameter supplies extraction helpers and the HTTP session.
    """

    _url: str = ""
    _citations: list = field(default_factory=list)
    _dedup_count: int = 0
    _new_count: int = 0
    _items_on_page: int = 0
    _start_index: int = 0
    # 本轮（这一次 run()）从页面拿到、走到去重判断的行数与真正加进列表的行数。
    # 恒等式：rows_seen == dedup_count + added_count；`added_count` 是"本轮新增"，
    # 与 seeded 进来的历史缓存无关。
    _rows_seen: int = 0
    _added_count: int = 0
    _finished: bool = False
    _termination_reason: str = ""
    # 走完却明显少于应有条数时，本轮**再走一次**；这里记下是否已经重走过，
    # 让调用方在"两次结果一样"时按 stall 处理，而不是继续重走。
    _short_walk_retried: bool = False
    # 重走时从哪里开始：默认接着 `_start_index`，短走重试则从尾部倒回几页
    # （见 config.SHORT_WALK_REWIND_ROWS）。已抓到的行不回滚。
    _resume_offset: Optional[int] = None
    # 尾部重走时，开头这么多行是**已经抓过**的（同一段页面再取一遍拿的是同样的行），
    # 直接跳过，避免把重复行当成新行加进来。
    _resume_skip: int = 0
    # 这一轮开始时"已知的身份 -> 标签"（由持有持久化数据的一方经 Bucket.new_session 传入；
    # 续跑时是桶里已有的行，用来判重；从头扫时为空）。
    _known_keys: dict = field(default_factory=dict)

    # -- properties ----------------------------------------------------------

    @property
    def url(self): return self._url

    @property
    def citations(self): return self._citations

    @property
    def dedup_count(self): return self._dedup_count

    @property
    def new_count(self): return self._new_count

    @property
    def items_on_page(self): return self._items_on_page

    @property
    def start_index(self): return self._start_index

    @property
    def finished(self): return self._finished

    @property
    def termination_reason(self): return self._termination_reason

    @property
    def short_walk_retried(self): return self._short_walk_retried

    @property
    def rows_seen(self): return self._rows_seen

    @property
    def added_count(self): return self._added_count

    def counts_consistent(self):
        """本轮计数自检：拿到的每一行，要么被去重、要么进了列表。"""
        return self._rows_seen == self._dedup_count + self._added_count

    # -- pagination helpers --------------------------------------------------

    @staticmethod
    def _page_url(base_url, start_index):
        from code.citation_fetch import _append_start_param, _page_aligned_start
        page = _page_aligned_start(start_index)
        return _append_start_param(base_url, page) if page > 0 else base_url

    @staticmethod
    def _in_page_skip(start_index):
        from code.citation_fetch import _page_aligned_start
        return start_index - _page_aligned_start(start_index)

    def _make_iterator(self, fetcher=None):
        import sys as _sys
        import scholarly.publication_parser as _pub_parser
        from scholarly import scholarly
        from code.citation_fetch import _wrap_direct_citedby_iterator
        # Look up _SearchScholarIterator via the fetcher's module so that
        # tests can patch it (same pattern as the old _iter_direct_citedby).
        _SSI = (
            getattr(_sys.modules.get(type(fetcher).__module__, None),
                    '_SearchScholarIterator', None)
            if fetcher is not None else None
        ) or _pub_parser._SearchScholarIterator
        nav = scholarly._Scholarly__nav
        offset = self._resume_offset if self._resume_offset is not None else self._start_index
        self._resume_offset = None          # 只对这一次重走生效
        url = self._page_url(self._url, offset)
        return _wrap_direct_citedby_iterator(
            _SSI(nav, url),
            self._in_page_skip(offset),
        )

    def _blocked_url(self):
        """URL of the page that would be blocked (for captcha recovery)."""
        return f'https://scholar.google.com{self._page_url(self._url, self._start_index)}'

    # -- main entry point ----------------------------------------------------

    def run(self, fetcher, fallback_year=None, seen_keys=None,
            old_cache_identity_keys=None, on_page_complete=None,
            on_citation=None, iterator=None, max_retries=0, min_rows=None):
        """Execute paginated fetch.

        Callbacks:
          on_citation(info, identity_keys, is_new, is_dupe, existing_label)
          on_page_complete(self)  — after each full page (save progress)

        *iterator* is for initial fetch only; retries create their own.
        *max_retries* controls automatic retries (captcha + transient errors).
        *min_rows* (year mode): rows this walk is expected to touch.  A walk that
        ends "exhausted" well below it looks like a truncated response (a page can
        come back with 3 rows and no next link while the year holds 220), so it is
        re-walked **once**; the caller turns two identical results into the usual
        `stalled` verdict.
        Returns self (for chaining).
        """
        if seen_keys is None:
            seen_keys = self._known_keys
        attempt = 0
        initial = (list(self._citations), self._start_index,
                   self._dedup_count, self._new_count)

        while True:
            attempt += 1
            cur_iter = iterator if attempt == 1 and iterator is not None else self._make_iterator(fetcher)
            try:
                self._run_once(fetcher, cur_iter, fallback_year, seen_keys,
                              old_cache_identity_keys, on_page_complete,
                              on_citation)
                walked = self._start_index - initial[1]
                if (min_rows and walked < min_rows and not self._short_walk_retried):
                    # 页面被截断（短页且没有翻页链接）：再走一次，只一次。
                    # 但**从尾部重试**：已抓到的行全部保留，只倒回最后
                    # SHORT_WALK_REWIND_ROWS 行（两页）重新取 —— 提前结束通常
                    # 只是最后一两页里有一个空页，整段重来等于把几百页重下一遍。
                    self._short_walk_retried = True
                    self._termination_reason = ""
                    self._items_on_page = 0
                    resume = max(initial[1],
                                 self._start_index - SHORT_WALK_REWIND_ROWS)
                    if resume >= self._start_index:
                        resume = initial[1]         # 什么都没抓到：只能从头来
                    self._resume_offset = resume
                    self._resume_skip = self._start_index - resume
                    where = (f"re-fetching the last {(self._start_index - resume) // 10} "
                             f"page(s) from row {resume}" if resume > initial[1]
                             else "starting over")
                    run_log.warn(f"walk ended after {walked} row(s) but {min_rows} "
                                 f"expected — retrying once, {where}",
                                 module="year", indent=2)
                    continue
                break
            except KeyboardInterrupt:
                if on_page_complete:
                    on_page_complete(self)
                raise
            except Exception:
                if on_page_complete:
                    on_page_complete(self)
                # Captcha recovery: try browser cookie injection once.
                blocked_url = self._blocked_url()
                if (getattr(fetcher, 'interactive_captcha', False)
                        and getattr(fetcher, '_try_interactive_captcha', None)):
                    solved = fetcher._try_interactive_captcha(blocked_url)
                    if solved:
                        continue
                # Automatic retry with a fresh iterator (transient errors).
                if attempt <= max_retries:
                    continue
                raise

        return self

    def _run_once(self, fetcher, iterator, fallback_year, seen_keys,
                  old_cache_identity_keys, on_page_complete, on_citation):
        """Single attempt at paginated fetch (called by run() within retry loop)."""
        seen = dict(seen_keys or {})

        for citing in iterator:
            if self._resume_skip > 0:
                # 尾部重走：这一段页面已经抓过，跳过重复行（只是把响应再取一次）。
                self._resume_skip -= 1
                continue
            self._start_index += 1
            try:
                info = fetcher._extract_citation_info(citing, fallback_year=fallback_year)
                identity_keys = fetcher._citation_identity_keys(info)
            except Exception:
                # The item was consumed from the iterator but never saved, so the
                # cursor must step back: a retry resumes at this item instead of
                # silently skipping it (the skip count drives the page-aligned
                # re-fetch).  Failures after the append below are fine — the item
                # is in self._citations and will be skipped on retry.
                self._start_index -= 1
                raise

            # 这一行真的被拿到了（解析失败的那次会在 retry 里再来一遍，这里不重复计）
            self._rows_seen += 1
            matched = next((k for k in identity_keys if k in seen), None)
            if matched is not None:
                # 包括"续跑按页对齐又取到一遍缓存里的行"——它也是本轮从页面拿到的重复行
                self._dedup_count += 1
                if on_citation:
                    on_citation(info, identity_keys, is_new=False, is_dupe=True,
                                existing_label=seen.get(matched))
                continue

            label = f"{info['title'][:50]} ({info.get('venue', 'N/A')}, {info.get('year', '?')})"
            for k in identity_keys:
                seen[k] = label
            self._citations.append(info)
            self._added_count += 1

            is_new = not any(k in (old_cache_identity_keys or set()) for k in identity_keys)
            if is_new:
                self._new_count += 1

            if on_citation:
                on_citation(info, identity_keys, is_new=is_new, is_dupe=False,
                            existing_label=None)

            if getattr(iterator, '_finished_current_page', False):
                self._items_on_page = getattr(iterator, '_items_in_current_page', 0)
                if on_page_complete:
                    on_page_complete(self)
                if hasattr(iterator, '_finished_current_page'):
                    iterator._finished_current_page = False
                _base = getattr(iterator, '_base_iterator', None)
                if _base is not None and hasattr(_base, '_finished_current_page'):
                    _base._finished_current_page = False

        final_items = getattr(iterator, '_items_in_current_page', 0)
        if 0 < final_items < SCHOLAR_PAGE_SIZE:
            self._termination_reason = 'short_page_stop'
        else:
            self._termination_reason = 'iterator_exhausted'
        self._finished = True


# ---------------------------------------------------------------------------
# Bucket — one year's persisted state
# ---------------------------------------------------------------------------

@dataclass
class Bucket:
    """某一年**已经持久化**下来的状态（跨运行存在），与一次抓取的 session 区分开。

    * `BatchFetchSession` 只描述**这一轮**：从哪个位置开始翻页、这一轮从页面拿到多少行
      （`rows_seen`）、其中多少重复（`dedup_count`）、真正新增多少（`added_count`），以及翻页位置
      （`start_index`）。run 一结束就不要了。
    * `Bucket` 描述**这一年现在有什么**：存下来的行（`citations`，不同作品）、列表里数到的位置
      （`seen_total`，含重复行、跨中断累计）、探针声称的条数（`histogram_count`）、连续短年的
      计数与挂起标记（`short_attempts` / `stalled` / `stalled_probe`）、下次从第几条接着抓
      （`resume_offset`）。它落盘在 `_fetch_state` 的 `year_records` + `citations` +
      `partial_year_start` 里。

    两个派生量不单独存，只由上面两个字段算出来，避免两处各写一遍：
    `cached_total = len(citations)`、`dedup_count = seen_total − cached_total`（≥0）。

    两种对象之间只经下面两个函数转换：
    `Bucket.new_session()`（Bucket → 这一轮的 Session）与
    `Bucket.absorb()`（Session → 更新后的 Bucket）。
    """

    year: int
    citations: list = field(default_factory=list)
    histogram_count: int = 0
    seen_total: int = 0
    termination_reason: str = ""
    short_attempts: int = 0
    stalled: bool = False
    stalled_probe: int = 0
    resume_offset: int = 0

    # -- 派生量 --------------------------------------------------------------

    @property
    def cached_total(self):
        """这一年存下来的不同作品数（桶的长度）。"""
        return len(self.citations)

    @property
    def dedup_count(self):
        """`seen_total − cached_total`：列表里数到但没存成新行的那些行（≥ 0）。"""
        return max(0, int(self.seen_total or 0) - len(self.citations))

    # -- 持久化形状 <-> Bucket ------------------------------------------------

    @classmethod
    def from_persisted(cls, year, citations=None, diagnostic=None, resume_offset=0):
        """由落盘形状建 Bucket：citations 列表 + year diagnostic + partial_year_start。"""
        diag = diagnostic if isinstance(diagnostic, dict) else {}
        rows = list(citations or [])
        histogram = _as_int(diag.get("histogram_count", diag.get("scholar_total")), 0)
        seen = _as_int(diag.get("seen_total"), None)
        if seen is None:
            seen = len(rows)
        return cls(
            year=int(year),
            citations=rows,
            histogram_count=max(0, histogram),
            seen_total=max(int(seen), len(rows)),
            termination_reason=str(diag.get("termination_reason") or ""),
            short_attempts=max(0, _as_int(diag.get("short_attempts"), 0)),
            stalled=bool(diag.get("stalled")),
            stalled_probe=max(0, _as_int(diag.get("stalled_probe"), 0)),
            resume_offset=max(0, _as_int(resume_offset, 0)),
        )

    def diagnostic(self):
        """Bucket → `year_fetch_diagnostics[year]` 的落盘形状。"""
        return {
            "year": int(self.year),
            "histogram_count": int(self.histogram_count or 0),
            "cached_total": self.cached_total,
            "seen_total": int(self.seen_total or 0),
            "dedup_count": self.dedup_count,
            "termination_reason": self.termination_reason or "iterator_exhausted",
            "short_attempts": int(self.short_attempts or 0),
            "stalled": bool(self.stalled),
            "stalled_probe": int(self.stalled_probe or 0),
        }

    # -- Bucket -> Session ----------------------------------------------------

    def new_session(self, fetcher, url, fallback_year=None, start_index=None):
        """开新一轮抓取：只带"从第几条开始"与"桶里已有的身份"，不复制桶里的行。

        `start_index` 为空时用 `resume_offset`；续跑（> 0）才把已有身份作为判重依据，
        从头扫（0）则不带 —— 列表里的所有行都会被这一轮数一遍。
        """
        start = self.resume_offset if start_index is None else max(0, int(start_index or 0))
        known = {}
        if start > 0:
            for citation in self.citations:
                label = (f"{citation.get('title', '')[:50]} "
                         f"({citation.get('venue', 'N/A')}, {citation.get('year', '?')}) [cached]")
                for key in fetcher._citation_identity_keys(citation):
                    known[key] = label
        return BatchFetchSession(
            _url=url,
            _start_index=start,
            _known_keys=known,
            # fallback_year 只为把这一轮的行归到本年（目前由调用方按年循环保证）
        )

    def preview_citations(self, session, fetcher):
        """当前桶 + 本轮 session 的并集（按身份去重）——中途保存/日志用，不改 bucket。"""
        known = {}
        rows = list(self.citations)
        for citation in rows:
            for key in fetcher._citation_identity_keys(citation):
                known.setdefault(key, citation)
        for citation in session.citations:
            if any(key in known for key in fetcher._citation_identity_keys(citation)):
                continue
            rows.append(citation)
            for key in fetcher._citation_identity_keys(citation):
                known.setdefault(key, citation)
        return rows

    # -- Session -> Bucket ----------------------------------------------------

    def absorb(self, session, fetcher, *, replace=False):
        """把这一轮 session 的结果并回 Bucket（按身份合并），并推进位置。

        `replace=True`（`--fetch-mode exact` 重建这一年）：桶里旧行不要了，只用这一轮的行。
        否则旧行保留（"抓少了不能删缓存"）；同身份的行把 `cite` / `cid` 并进旧行、不重复追加。
        返回 self。
        """
        if replace:
            self.citations = list(session.citations)
        else:
            known = {}
            for citation in self.citations:
                for key in fetcher._citation_identity_keys(citation):
                    known.setdefault(key, citation)
            for citation in session.citations:
                target = next((known[k] for k in fetcher._citation_identity_keys(citation)
                               if k in known), None)
                if target is None:
                    self.citations.append(citation)
                    for key in fetcher._citation_identity_keys(citation):
                        known.setdefault(key, citation)
                else:
                    from code.citation_fetch import _merge_cite_into
                    _merge_cite_into(target, citation)
        self.seen_total = max(int(session.start_index or 0), self.cached_total)
        if session.termination_reason:
            self.termination_reason = session.termination_reason
        if self.termination_reason and self.termination_reason != "empty_page":
            self.resume_offset = 0
        return self


def _as_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# YearFetchSession
# ---------------------------------------------------------------------------

@dataclass
class YearFetchSession:
    """Year-mode fetch for one paper — replaces FetchContext for year mode.

    Contains all per-paper mutable state for a year-based fetch, plus the
    cross-run baseline (PaperFetchState).  This merges what was previously
    split between FetchContext + closure variables.
    """

    # Cross-run baseline
    baseline: PaperFetchState

    # --- year-segment progress (was FetchContext) --------------------------
    completed_year_segments: set = field(default_factory=set)
    partial_year_start: dict = field(default_factory=dict)

    # --- probe metadata ----------------------------------------------------
    probed_year_counts: Optional[dict] = None
    probed_year_count_complete: bool = False

    # --- cached year distribution ------------------------------------------
    cached_year_counts: dict = field(default_factory=dict)

    # --- dedup / progress counters -----------------------------------------
    dedup_count: int = 0
    year_fetch_diagnostics: dict = field(default_factory=dict)
    counted_new_keys: set = field(default_factory=set)  # cross-year dedup within this paper

    # --- additional session state ------------------------------------------
    pending_years: list = field(default_factory=list)
    current_batch: Optional[BatchFetchSession] = None
    year_records: dict = field(default_factory=dict)   # {year: YearRecord}
    resume_from: list = field(default_factory=list)
    fetch_policy: FetchPolicy = field(default_factory=lambda: FetchPolicy(strategy='year'))

    @property
    def completed_years(self):
        return sorted(self.year_records.keys())

    @property
    def all_citations(self):
        """Merge resume_from with all completed year batches."""
        result = list(self.resume_from)
        for year in self.completed_years:
            batch = self.year_records[year].get('_batch')
            if batch:
                result = self._replace_year_bucket(result, year, batch.citations)
        return result

    @staticmethod
    def _replace_year_bucket(citations, year, refreshed):
        kept = [c for c in citations if c.get('year', None) != year]
        return kept + list(refreshed)

    @classmethod
    def from_baseline(cls, baseline, pending_years, resume_from=None,
                      fetch_policy=None):
        """Create a YearFetchSession from a PaperFetchState baseline."""
        return cls(
            baseline=baseline,
            pending_years=list(pending_years),
            resume_from=list(resume_from or []),
            fetch_policy=fetch_policy or FetchPolicy(strategy='year'),
        )

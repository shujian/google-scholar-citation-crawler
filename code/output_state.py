"""
code/output_state.py — Read fetch state from the aggregate output JSON.

The output file (author_{id}_paper_citations.json) is the authoritative
cross-run state source: `_fetch_state` holds each paper's diagnostics and the
citations array holds its rows.  Resume information for an interrupted run lives
in memory (`_mid_paper_state`) and is only persisted through the output file at
the end of a run.
"""

import json
import os
import shutil
from dataclasses import dataclass, field
from typing import Optional

from code.log_utils import run_log
from code.citation_io import (
    derive_citation_cache_state,
    resolve_citation_status_from_state,
)


#: Year-record terminations that mean the traversal stopped **before the end of
#: its plan on purpose**, as opposed to "the list simply ended here".  The row
#: count of such an attempt is not the count a walk of every page yields, so the
#: stall rule must not compare it with another run's count.
#: (`empty_page` / `empty_first_page` are blocked terminations and already show
#: up as `complete_fetch_attempt is False`.)
_PARTIAL_TRAVERSAL_TERMINATIONS = ('partial_resume_completed',)


# ---------------------------------------------------------------------------
# Year-records helpers
# ---------------------------------------------------------------------------

def index_year_records(year_records):
    """Convert a list of year records into a {year: record} dict.

    Each record is expected to be a dict with a 'year' key (int or
    convertible to int).  Returns an empty dict when *year_records* is
    not a list.
    """
    per_year = {}
    if isinstance(year_records, list):
        for rec in year_records:
            if isinstance(rec, dict) and rec.get('year') is not None:
                per_year[rec['year']] = rec
    return per_year


# ---------------------------------------------------------------------------
# PaperFetchState dataclass
# ---------------------------------------------------------------------------

@dataclass
class PaperFetchState:
    """Per-paper fetch progress snapshot persisted in the output JSON.

    All fields are private; access via properties or from_dict/to_dict.
    Mutations go through restore_*() or from_dict().
    """

    _title: str = ""
    _pub_url: str = ""
    _citedby_url: str = ""
    _fetch_strategy: Optional[str] = None
    _num_citations_on_scholar: Optional[int] = None
    # Tri-state: True = last attempt finished with complete data, False = last
    # attempt genuinely did not finish, None = unknown (state predates the flag,
    # or the key was never written).  None must not be read as "did not finish".
    _complete_fetch_attempt: Optional[bool] = None
    _year_fetch_diagnostics: Optional[dict] = None
    _direct_fetch_diagnostics: Optional[dict] = None
    _year_records: Optional[list] = None
    _scholar_changed: bool = False
    # {year: item offset} of the year segment that was in progress when the run
    # ended.  Without it an interrupted year restarts at item 0 on the next run.
    _partial_year_start: Optional[dict] = None
    # Stall detection: signature of the last *completed* traversal (the number
    # of rows it obtained) plus how many consecutive completed traversals
    # produced it.  Used to stop re-fetching a paper whose result cannot change
    # (e.g. Scholar lists fewer rows than it reports).
    _stall_signature: Optional[str] = None
    _stall_count: int = 0
    _fetched_at: Optional[str] = None

    # -- read-only properties -----------------------------------------------

    @property
    def title(self): return self._title
    @property
    def pub_url(self): return self._pub_url
    @property
    def citedby_url(self): return self._citedby_url
    @property
    def fetch_strategy(self): return self._fetch_strategy
    @property
    def num_citations_on_scholar(self): return self._num_citations_on_scholar
    @property
    def complete_fetch_attempt(self): return self._complete_fetch_attempt
    @property
    def scholar_changed(self): return self._scholar_changed
    @property
    def year_fetch_diagnostics(self): return self._year_fetch_diagnostics
    @property
    def direct_fetch_diagnostics(self): return self._direct_fetch_diagnostics
    @property
    def year_records(self): return self._year_records
    @property
    def partial_year_start(self): return self._partial_year_start
    @property
    def stall_signature(self): return self._stall_signature
    @property
    def stall_count(self): return self._stall_count
    @property
    def fetched_at(self): return self._fetched_at

    @classmethod
    def from_dict(cls, d):
        if not isinstance(d, dict):
            return cls()
        year_records = _normalize_year_records(
            d.get('year_records') or d.get('year_fetch_diagnostics')
        )
        yfd = _normalize_year_summary_dict(d.get('year_fetch_diagnostics'))
        # Fallback: derive summary from year_records when diagnostics is absent
        if yfd is None and year_records:
            yfd = _normalize_year_summary_from_records(year_records)

        return cls(
            _title=d.get('title', ''),
            _pub_url=d.get('pub_url', ''),
            _citedby_url=d.get('citedby_url', ''),
            _fetch_strategy=d.get('fetch_strategy'),
            _num_citations_on_scholar=_coerce_int(d.get('num_citations_on_scholar')),
            _complete_fetch_attempt=_coerce_optional_bool(
                d.get('complete_fetch_attempt', d.get('complete'))
            ),
            _year_fetch_diagnostics=yfd,
            _direct_fetch_diagnostics=_normalize_direct_diagnostics(
                d.get('direct_fetch_diagnostics')
            ),
            _year_records=year_records,
            _scholar_changed=bool(d.get('scholar_changed', False)),
            _partial_year_start=_normalize_partial_year_start(d.get('partial_year_start')),
            _stall_signature=d.get('stall_signature') or None,
            _stall_count=_coerce_int(d.get('stall_count')) or 0,
            _fetched_at=d.get('fetched_at'),
        )

    def to_dict(self):
        return {
            'title': self._title,
            'pub_url': self._pub_url,
            'citedby_url': self.citedby_url,
            'fetch_strategy': self.fetch_strategy,
            'num_citations_on_scholar': self.num_citations_on_scholar,
            'complete_fetch_attempt': self.complete_fetch_attempt,
            'scholar_changed': self.scholar_changed,
            'year_fetch_diagnostics': _normalize_year_summary_dict(
                self.year_fetch_diagnostics
            ),
            'direct_fetch_diagnostics': _normalize_direct_diagnostics(
                self.direct_fetch_diagnostics
            ),
            'year_records': _normalize_year_records(
                self.year_records or self.year_fetch_diagnostics
            ),
            'partial_year_start': _dump_partial_year_start(self.partial_year_start),
            'stall_signature': self.stall_signature,
            'stall_count': self.stall_count,
            'fetched_at': self.fetched_at,
        }

    def restore_year_diag_from_year_records(self):
        """Rebuild year_fetch_diagnostics by summing year_records.

        Returns self for chaining.
        """
        if not self.year_records:
            return self
        derived = _normalize_year_summary_from_records(self.year_records)
        # All year-mode fields come from records.  Only scholar_total
        # (the Scholar page total) cannot be derived — keep the existing
        # value or fall back to num_citations_on_scholar.
        existing = self._year_fetch_diagnostics or {}
        scholar_total = (existing.get('scholar_total')
                         or self._num_citations_on_scholar)
        self._year_fetch_diagnostics = {
            'scholar_total': scholar_total,
            'histogram_total': derived['histogram_total'],
            'cached_total': derived['cached_total'],
            'cached_year_total': derived['cached_year_total'],
            'seen_total': derived['seen_total'],
            'cached_unyeared_count': 0,   # year mode drops unyeared
            'dedup_count': derived['dedup_count'],
            'scholar_unyeared_count': (
                max(0, (scholar_total or 0) - derived['histogram_total'])
                if scholar_total is not None else None
            ),
        }
        return self

    def restore_direct_diag_from_citations(self, citations):
        """Rebuild direct_fetch_diagnostics from a citations list.

        Only acts when direct_fetch_diagnostics is absent.
        Returns self for chaining.
        """
        if isinstance(self.direct_fetch_diagnostics, dict):
            return self
        n = len(citations)
        self._direct_fetch_diagnostics = {
            'scholar_total': self.num_citations_on_scholar,
            'cached_total': n,
            'seen_total': n,
            'dedup_count': 0,
            'termination_reason': 'derived_from_citations',
        }
        return self

    def mark_scholar_changed(self):
        """Mark that the Scholar total has changed since the last run."""
        self._scholar_changed = True
        return self

    def clear_scholar_changed(self):
        """Clear the scholar-changed flag after a successful fetch."""
        self._scholar_changed = False
        return self

    def need_fetch(self, current_scholar_total=None, pub_year='N/A',
                   year_based_threshold=50):
        """Return True if the paper needs to be (re-)fetched.

        True when: scholar_changed is set, or the data is incomplete.
        """
        if self._scholar_changed:
            return True
        return not self.is_complete(current_scholar_total, pub_year,
                                    year_based_threshold)

    def is_complete(self, current_scholar_total=None, pub_year='N/A',
                    year_based_threshold=50):
        """Whether the stored data is complete.

        *current_scholar_total*（本轮 profile 里的 `num_citations`）在 **direct 模式**
        下优先于快照里存下的 `scholar_total`：快照记的是**上一次抓取时** Scholar 报的数，
        Scholar 后来又涨了而快照没变，拿旧数比就会把"少了 1 条"的论文判成完整
        （2026-11-29：stored 4/4、本轮 5 → 日志两行自相矛盾，见 completeness_diag）。
        year 模式仍按逐年判据（`histogram_total` 来自探针，跟这个数不是一回事）。
        """
        from code.citation_cache import is_data_complete, year_records_data_complete
        strategy, summary = self._infer_strategy_and_summary()
        if strategy is None:
            return False
        if strategy == 'year':
            # Year mode is judged per year: the aggregate totals alone hide a
            # year whose own bucket is short when other years over-count.
            return year_records_data_complete(self.year_records, summary)
        if current_scholar_total is not None:
            seen = summary.get('seen_total')
            if seen is None:
                return False
            try:
                return (seen or 0) >= int(current_scholar_total)
            except (TypeError, ValueError):
                return is_data_complete(strategy, summary)
        return is_data_complete(strategy, summary)

    def _has_year_probe(self):
        """有没有**真实 probe 的年证据**。

        判据：某年的 `histogram_count > 0`，或汇总里的 `histogram_total > 0`
        （**只用这两个字段** —— 它们确实存在于持久化形状里；`probed_year_counts` 会被
        `from_dict()` 的归一化丢掉 ✗，拿它当判据是死代码）。**为什么必须有这一条**：**每篇论文**都带一份
        `year_fetch_diagnostics`（direct 模式由缓存反推、每年 `histogram_count` 均为 0 ✗），
        所以"只要有 year 诊断就推断 year"会把**缺 `fetch_strategy` 的 direct 快照**读成年模式
        → `is_data_complete('year')` 拿 `seen ≥ histogram_total(0)` 判为**完整** ✗
        → 剩余引用永远不会补抓。加上这一条之后，那种坏形状退化成
        `strategy is None` → `is_complete() == False` → **重新抓**（安全方向 ✓）。
        """
        for record in (self.year_records or []):
            if isinstance(record, dict) and (record.get("histogram_count") or 0):
                return True
        return bool((self.year_fetch_diagnostics or {}).get("histogram_total") or 0)

    def _infer_strategy_and_summary(self):
        """Return (strategy, summary) using the same inference rules as is_complete."""
        strategy = self.fetch_strategy
        if not strategy:
            if self._has_year_probe():
                strategy = 'year'
            elif self.direct_fetch_diagnostics:
                strategy = 'direct'
            else:
                return None, None
        if strategy == 'year':
            summary = self.year_fetch_diagnostics
            if summary is None and self.year_records:
                summary = _normalize_year_summary_from_records(self.year_records)
            summary = summary or {}
        else:
            summary = self.direct_fetch_diagnostics or {}
        return strategy, summary

    def current_outcome_signature(self):
        """Return the signature of the outcome currently stored, or ''."""
        from code.citation_cache import fetch_outcome_signature
        strategy, summary = self._infer_strategy_and_summary()
        if strategy is None:
            return ''
        return fetch_outcome_signature(strategy, summary, self.year_records)

    def visited_every_page(self):
        """True when this attempt walked its plan through to the end.

        The stall rule compares **row counts**, so it may only use a count that
        a full walk produced.  An attempt fails that in two ways:

        - `complete_fetch_attempt is not True`: the traversal was blocked, hit an
          empty page, or never finished (and a state predating the flag is
          unknown — never stall on unknown);
        - a year record reports `partial_resume_completed`: the resumed year
          segment finished and the remaining years were deliberately skipped, so
          the count is not what walking every page would give.
        """
        if self._complete_fetch_attempt is not True:
            return False
        from code.citation_cache import iter_year_records
        for record in iter_year_records(self.year_records):
            if record.get('termination_reason') in _PARTIAL_TRAVERSAL_TERMINATIONS:
                return False
        return True

    def record_fetch_outcome(self):
        """Fold the current (post-fetch) outcome into the stall tracking.

        Only an attempt that visited every page (`visited_every_page()`) may be
        folded in: a blocked, truncated or deliberately stopped attempt must
        neither count as an identical result nor wipe a genuine repeat, so the
        counters are left untouched (the persisted numbers still come from that
        attempt, which makes the stored signature stop matching and clears the
        stall for one run — the safe direction).

        Called after a fetch returns; not called when a fetch is interrupted, so
        an aborted attempt never counts as an identical result.
        Returns self for chaining.
        """
        if not self.visited_every_page():
            return self
        signature = self.current_outcome_signature()
        if not signature:
            self._stall_signature = None
            self._stall_count = 0
        elif signature == self._stall_signature:
            self._stall_count += 1
        else:
            self._stall_signature = signature
            self._stall_count = 1
        return self

    def inherit_stall_tracking(self, other):
        """Carry stall tracking over from *other* (the pre-fetch state).

        The state is rebuilt from the mid-fetch cache snapshot after every
        fetch, and that snapshot knows nothing about the cross-run stall
        counters — without this the count would restart at 1 on every run.
        Returns self for chaining.
        """
        if other is None:
            return self
        self._stall_signature = other.stall_signature
        self._stall_count = other.stall_count
        return self

    def is_stalled(self, stall_after_attempts=None):
        """True when the same result has repeated enough times to stop retrying.

        "Same result" means `stall_after_attempts` **full walks** in a row
        obtained the same number of rows (`visited_every_page()` decides what
        counts as a full walk).  The default is 1, so a paper is parked as soon as
        its first completed walk lands short.  Scholar's own counts are not part
        of that comparison, so a paper whose listing simply does not contain the
        citations Scholar claims is parked even though it still looks
        incomplete: the same list simply yields the same rows.

        Clears itself when the paper's Scholar total grows (`scholar_changed`) —
        the one event that can add rows — and when the number of rows obtained
        changes.
        """
        if stall_after_attempts is None:
            from code.config import STALL_AFTER_ATTEMPTS
            stall_after_attempts = STALL_AFTER_ATTEMPTS
        try:
            stall_after_attempts = max(1, int(stall_after_attempts))
        except (TypeError, ValueError):
            return False
        if not self._stall_signature or self.scholar_changed:
            return False
        if self._stall_count < stall_after_attempts:
            return False
        return self.current_outcome_signature() == self._stall_signature

    def completeness_diag(self, citations_len=None, scholar_total=None):
        """One-line "why is it complete/incomplete" note for the run log.

        *scholar_total* 是本轮 profile 里的当前值；给了就用它，别拿快照里上一轮的
        `scholar_total` 打印 —— 否则同一篇论文会出现 "seen 4 ≥ scholar_total 4" 紧跟着
        "scholar=5"（2026-11-29 实际发生），看起来像计数错乱。
        """
        strategy, summary = self._infer_strategy_and_summary()
        if strategy is None:
            return '  diagnostics summary absent'
        if strategy == 'year':
            target = summary.get('histogram_total')
            seen = summary.get('seen_total')
            label = 'histogram_total'
        else:
            target = scholar_total if scholar_total is not None else summary.get('scholar_total')
            seen = summary.get('seen_total')
            label = 'scholar_total'
        if target is not None and seen is not None:
            cmp_sym = '≥' if (seen or 0) >= (target or 0) else '<'
            diag = f'  {strategy}: seen_total={seen} {cmp_sym} {label}={target}'
            if strategy == 'year':
                shortfall = self.year_shortfall_summary()
                if shortfall:
                    diag += f'; short years: {shortfall}'
            return diag
        return f'  {strategy}: diagnostics summary absent'

    def year_shortfall_summary(self):
        """Return 'YYYY(seen/histogram)' for years whose bucket is short, else ''."""
        from code.citation_cache import year_records_shortfall_years
        return ', '.join(
            f'{year}({seen}/{histogram})'
            for year, seen, histogram in year_records_shortfall_years(self.year_records)
        )


# ---------------------------------------------------------------------------
# Type dispatch helper
# ---------------------------------------------------------------------------

def to_paper_fetch_state(obj):
    """Convert *obj* to a PaperFetchState, or return None.

    - If already a PaperFetchState, return it as-is.
    - If a PaperState (defined below), return its fetch attribute.
    - If a dict, convert via PaperFetchState.from_dict().
    - Otherwise return None.
    """
    if isinstance(obj, PaperFetchState):
        return obj
    if isinstance(obj, dict):
        return PaperFetchState.from_dict(obj)
    # Handle PaperState (defined after this function in this file).
    fetch = getattr(obj, 'fetch', None)
    if isinstance(fetch, PaperFetchState):
        return fetch
    return None


@dataclass
class PaperState:
    """Fetch state + citations for one paper."""
    fetch: PaperFetchState = field(default_factory=PaperFetchState)
    citations: list = field(default_factory=list)


# ---------------------------------------------------------------------------
# Normalization helpers
# ---------------------------------------------------------------------------

def _coerce_int(value):
    try: return int(value)
    except (TypeError, ValueError): return None


def _coerce_optional_bool(value):
    """Return True/False for an explicit value, None when absent.

    Used for tri-state flags where "unknown" must stay distinguishable from an
    explicit False.
    """
    if value is None:
        return None
    return bool(value)


def _normalize_direct_diagnostics(dfd):
    """Return a normalized direct-fetch diagnostics dict.

    Accepts both old format (with 'summary' sub-key) and current format
    (diagnostics IS the summary).  Always returns the current format.
    """
    if not isinstance(dfd, dict): return None
    raw = dfd.get('summary', dfd)  # accept both formats
    if not isinstance(raw, dict): return None
    dd = raw.get('dedup_count', 0) or 0
    ct = raw.get('cached_total', 0) or 0
    return {
        'scholar_total': _coerce_int(raw.get('scholar_total')),
        'cached_total': ct,
        'seen_total': _coerce_int(raw.get('seen_total', ct + dd)) or (ct + dd),
        'dedup_count': dd,
        'termination_reason': raw.get('termination_reason', 'iterator_exhausted'),
    }


def _normalize_partial_year_start(data):
    """Return {int year: int offset} for offsets > 0, or None when empty."""
    if not isinstance(data, dict):
        return None
    normalized = {}
    for raw_year, raw_offset in data.items():
        try:
            year = int(raw_year)
            offset = int(raw_offset)
        except (TypeError, ValueError):
            continue
        if offset > 0:
            normalized[year] = offset
    return normalized or None


def _dump_partial_year_start(partial_year_start):
    """Return a JSON-friendly {str year: offset} dict, or None when empty."""
    normalized = _normalize_partial_year_start(partial_year_start)
    if not normalized:
        return None
    return {str(year): offset for year, offset in sorted(normalized.items())}


def _normalize_year_records(data):
    """Return a sorted list of per-year record dicts (oldest first).

    Accepts a year_records list or a year_fetch_diagnostics dict (old format).

    `short_attempts` / `stalled` / `stalled_probe` are carried through: they are
    what lets a year that the listing cannot fill stop being re-scanned
    (`citation_fetch._stall_now`, `citation_cache.year_record_effective_histogram`).
    The rebuild must carry every field the year-level rule reads: dropping them
    would make the rule write-only — every run would reload `short_attempts = 0`,
    never re-scan from page 1, never mark the year stalled, and walk the paper
    again on every run.
    """

    def _record(item, year):
        ct = item.get('cached_total', 0) or 0
        dd = item.get('dedup_count', 0) or 0
        return {
            'year': year,
            'histogram_count': item.get('histogram_count', item.get('scholar_total', 0)) or 0,
            'cached_total': ct,
            'seen_total': item.get('seen_total', ct + dd),
            'dedup_count': dd,
            'termination_reason': item.get('termination_reason', 'iterator_exhausted'),
            'short_attempts': item.get('short_attempts', 0) or 0,
            'stalled': bool(item.get('stalled')),
            'stalled_probe': item.get('stalled_probe', 0) or 0,
        }

    if isinstance(data, list):
        records = []
        for item in data:
            if isinstance(item, dict) and 'year' in item:
                try: year = int(item['year'])
                except (TypeError, ValueError): continue
                records.append(_record(item, year))
        records.sort(key=lambda r: r['year'])
        return records if records else None
    if isinstance(data, dict):
        records = []
        for key, diag in data.items():
            if not isinstance(diag, dict) or 'year' not in diag: continue
            try: year = int(diag['year'])
            except (TypeError, ValueError): continue
            records.append(_record(diag, year))
        records.sort(key=lambda r: r['year'])
        return records if records else None
    return None


def resync_year_record_counts(year_records, citations):
    """Make each year record's row counts describe *citations* (the stored rows).

    去重只改变"行怎么分组"，绝不改变"已经抓了多少" ——
    `seen_total` 是抓取时写下的事实、也是完整性判据唯一看的字段，**保持不动**；
    `cached_total` 改成这个年份**实际存下来的行数**，差额并入 `dedup_count`，让
    `cached_total + dedup_count == seen_total` 对着磁盘上的数据成立。

    为什么需要：输出级去重（`_dedup_citations_for_output`）会从 citations 里删掉重复行，
    而 per-year 记录是抓取时的快照 —— 不重算的话，文件里 1,377 行、记录却声称 1,379 行，
    某一年会比实际"满"一条（例如记录 71、实际 69）。完整性判据不受影响，因为
    `seen_total` 没动；变的只是"这一年到底存了几行"。

    Returns *year_records* (mutated in place) so callers can chain.
    """
    from code.citation_cache import iter_year_records, year_count_map
    rows = year_count_map(citations or [])
    for record in iter_year_records(year_records):
        try:
            year = int(record.get('year'))
        except (TypeError, ValueError):
            continue
        try:
            seen = int(record.get('seen_total') or 0)
        except (TypeError, ValueError):
            seen = 0
        cached = rows.get(year, 0)
        record['cached_total'] = cached
        record['dedup_count'] = max(0, seen - cached)
    return year_records


def _year_effective_histogram(record):
    """见 `citation_cache.year_record_effective_histogram`（同一判据，按需导入避免环）。"""
    from code.citation_cache import year_record_effective_histogram
    return year_record_effective_histogram(record)


def _normalize_year_summary_from_records(records):
    """Derive the year-fetch summary from per-year records."""
    if not records:
        return None
    return {
        'scholar_total': None,
        'histogram_total': sum(_year_effective_histogram(r) for r in records),
        'cached_total': sum(r.get('cached_total', 0) or 0 for r in records),
        'cached_year_total': sum(r.get('cached_total', 0) or 0 for r in records),
        'seen_total': sum(r.get('seen_total', 0) or 0 for r in records),
        'cached_unyeared_count': 0,
        'dedup_count': sum(r.get('dedup_count', 0) or 0 for r in records),
        'scholar_unyeared_count': None,
    }


def _normalize_year_summary_dict(yfd):
    """Return a normalized year-fetch diagnostics dict from *yfd*."""
    if not isinstance(yfd, dict):
        return None
    # Current format: yfd IS the summary
    if 'histogram_total' in yfd or 'scholar_total' in yfd:
        return _normalize_year_summary(yfd)
    # Old format: summary nested under 'summary' sub-key
    raw = yfd.get('summary')
    if isinstance(raw, dict):
        return _normalize_year_summary(raw)
    return None


def _normalize_year_summary(raw):
    return {
        'scholar_total': _coerce_int(raw.get('scholar_total')),
        'histogram_total': _coerce_int(raw.get('histogram_total', 0)) or 0,
        'cached_total': _coerce_int(raw.get('cached_total', 0)) or 0,
        'cached_year_total': _coerce_int(raw.get('cached_year_total', 0)) or 0,
        'seen_total': _coerce_int(raw.get('seen_total', 0)) or 0,
        'cached_unyeared_count': _coerce_int(raw.get('cached_unyeared_count', 0)) or 0,
        'dedup_count': _coerce_int(raw.get('dedup_count', 0)) or 0,
        'scholar_unyeared_count': _coerce_int(raw.get('scholar_unyeared_count')),
    }


# ---------------------------------------------------------------------------
# Output file I/O
# ---------------------------------------------------------------------------

def _read_output_json(output_path):
    """Read the citations output file, or return None when it is unusable.

    A parse failure used to be swallowed: the whole cross-run state then looked
    absent and every paper was re-fetched with no explanation.  The unreadable
    file is backed up and the caller is told.
    """
    if not os.path.exists(output_path):
        return None
    try:
        with open(output_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError, TypeError, AttributeError) as e:
        backup = f"{output_path}.corrupt"
        try:
            shutil.copy2(output_path, backup)
            run_log.warn(f"{output_path} could not be read ({e}); backed it up to "
                         f"{backup}. All papers are treated as missing",
                         module="output", indent=1)
        except OSError:
            run_log.warn(f"{output_path} could not be read ({e}). All papers are "
                         f"treated as missing", module="output", indent=1)
        return None


def load_output_fetch_state(output_path):
    data = _read_output_json(output_path)
    if not isinstance(data, dict):
        return {}
    result = {}
    for paper in data.get('papers', []):
        raw = paper.get('_fetch_state')
        if isinstance(raw, dict) and raw.get('title'):
            result[raw['title']] = PaperFetchState.from_dict(raw)
    return result


def load_paper_states(output_path):
    """Load {title: PaperState} from output JSON, combining _fetch_state and citations."""
    data = _read_output_json(output_path)
    if not isinstance(data, dict):
        return {}
    result = {}
    for paper in data.get('papers', []):
        pub = paper.get('pub', {})
        title = pub.get('title') or ''
        raw = paper.get('_fetch_state')
        if not title and isinstance(raw, dict):
            title = raw.get('title', '')
        if not title:
            continue
        fetch_state = PaperFetchState.from_dict(raw) if isinstance(raw, dict) else PaperFetchState()
        citations = paper.get('citations', [])
        result[title] = PaperState(fetch=fetch_state, citations=citations)
    return result


def resolve_citation_status_from_output(pub, state, year_based_threshold):
    """Return 'skip_zero' | 'complete' | 'partial' | 'stalled'.

    'stalled' means the paper still looks incomplete but its last fetch
    outcomes have repeated unchanged, so re-fetching cannot help while the
    expectation (Scholar's counts) stays the same.
    """
    if pub.get('num_citations') == 0:
        return 'skip_zero'
    pst = to_paper_fetch_state(state)
    if pst:
        if pst.need_fetch(pub.get('num_citations'), pub.get('year', 'N/A'),
                           year_based_threshold):
            return 'stalled' if pst.is_stalled() else 'partial'
        citations = getattr(state, 'citations', None)
        if citations is not None and not citations:
            # The diagnostics claim completeness but nothing is stored.  Trust
            # the rows, not the claim: treating this as complete would skip a
            # paper that has no citation data at all, forever.
            return 'partial'
        return 'complete'
    cache_state = derive_citation_cache_state(pub, state, year_based_threshold)
    return resolve_citation_status_from_state(cache_state)



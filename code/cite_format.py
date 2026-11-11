"""
code/cite_format.py — All five citation formats for one citing entry.

Why this module exists
----------------------
The citation-list pages (``/scholar?cites=…``) give one short line per citing
entry: abbreviated authors (``H Wang, F Zhang``), a truncated venue, a year.  Every
Scholar result row also carries a ``data-cid`` cluster id, and that id addresses
the row's **Cite dialog**::

    /scholar?q=info:<cid>:scholar.google.com/&output=cite&scirp=0&hl=en

One request returns **all five** formatted citations — MLA, APA, Chicago, Harvard,
Vancouver.  Two of those five carry what the list page cannot (Chicago gives the
full author list and venue, Vancouver the venue plus volume/issue/pages):

* **Chicago** spells every author out in full
  (``Zhang, Jie, Haoyu Bu, …, and Dan Meng.``);
* **Vancouver** carries the untruncated venue plus volume/issue/pages
  (``… Cybersecurity. 2025 Feb 5;8(1):55.``).

Storing them is therefore the source for the two things downstream stages keep
asking for (full author names, repaired venues).  Nothing here decides *how* they
may be used: this module only resolves and persists them.

What is written where
---------------------
* ``citation['cid']`` — persisted by
  ``code.citation_identity.extract_citation_info`` (pure, no request), so a row can
  be re-resolved later.  Distinct from ``cites_id``: that one identifies the
  *cited* work's cluster list and takes part in the identity keys, the cid
  identifies one *citing* row.
* ``citation['cite']`` — the formats themselves, **strictly additive**:
  ``{'mla': …, 'apa': …, 'chicago': …, 'harvard': …, 'vancouver': …,
  'venue_text': …, 'authors_full': …}``.  ``title``/``authors``/``venue``/``year``/
  ``url``/``cites_id``
  are never touched (``venue`` and ``cites_id`` take part in the identity keys —
  the same rule as ``code/venue_detail.py``).

Cost and etiquette
------------------
This is **one request per citing entry** (thousands for a real profile).  It is
on by default because the Cite dialog is the only source of a citing paper's full
author names and untruncated venue; ``--no-cite-formats`` opts out.

Requests go through the crawler's existing patched scholarly session
(``scholarly._Scholarly__nav._get_soup`` for the Cite dialog — the same entry
point ``scholarly`` itself uses), so the 45–90 s waits, ``--accelerate`` scaling,
captcha recovery and proxy prompts all keep applying.  Note that this path takes
the per-request delay but **not** the mandatory 3–6 min break that
``scholarly_session.patched_load_url`` applies to citation-list pagination, which
makes it the first path to hit the rate limit when run continuously (see
``issues.md``); the caller is expected to watch for the first blocked page and
stop rather than push through it.

Resume/caching: every parsed Cite dialog is stored in
``output/cite_format_cache.json`` keyed by cid, so an interrupted run continues
where it stopped and a later run re-requests nothing it already has.  A page that
failed (request error, captcha/consent page, no format table) is **not** cached
and is retried next run.

Skipping: a citing entry whose venue is already complete **and** whose authors are
already spelled out in full (``code/venue_quality.citation_needs_cite_dialog``) is
not fetched and writes no cache entry — those two things are all this page
returns.  An entry that already has a cached dialog is still served from that
cache, so re-running with the skip rule cannot drop ``citation['cite']`` from the
output for rows an earlier run paid for.
"""

import html
import json
import os
import re
from datetime import datetime

from bs4 import BeautifulSoup

from code.common import write_json_atomic
from code.log_utils import run_log
from code.page_visit import RecordUnavailable
from code.shared.venue_key import citation_venue_key
from code.venue_quality import citation_needs_cite_dialog


# scholarly's own Cite-dialog template (publication_parser._BIBCITE), minus the
# scirp row-position argument: pos 0 is accepted for every row we send.
_CITE_PATH = '/scholar?q=info:{0}:scholar.google.com/&output=cite&scirp=0&hl=en'

#: The five labels Scholar's Cite dialog uses, in page order.
FORMAT_LABELS = ('mla', 'apa', 'chicago', 'harvard', 'vancouver')

#: How long a "this handle has no Cite dialog" verdict (HTTP 404/410, see
#: `code.page_visit.RecordUnavailable`) is believed before asking again.
#: Deliberately finite: the handle belongs to Scholar, and how it (re)builds
#: clusters is not fully understood yet — a handle that 404s today can answer
#: after a rebuild, just as one entry can 404 reproducibly while its sibling
#: rows answer 200 in the same minute.
UNAVAILABLE_RETRY_DAYS = 7

#: Key added to a citation dict; the formats live inside it.
from code.shared.identity import identity_norm_title  # noqa: E402

def _log_cite_line(message="", **_ignored):
    """Default ``print_fn``: a per-row Cite-dialog line goes through the run log.

    INFO, not DEBUG: ``enrich_citations_with_cite_formats`` prints nothing for a
    successful row, so only the give-up/failure rows reach this function — and a
    "no Cite dialog" verdict names a record that will stay missing for 7 days, so
    it has to be visible without ``-v`` (same reasoning as the wait line).
    """
    for part in str(message).split("\n"):
        run_log.info(part.lstrip(), module="cite", indent=1)


CITE_FIELD = 'cite'

#: Cache file name, written under the crawler's ``output/`` directory.
CACHE_FILENAME = 'cite_format_cache.json'

_BIB_ENTRY_RE = re.compile(r'@([A-Za-z]+)\s*\{\s*([^,\s}]*)')
_BIB_FIELD_RE = re.compile(r'([A-Za-z_][A-Za-z0-9_-]*)\s*=\s*')


# ---------------------------------------------------------------------------
# Pure helpers (cite URL + page parsing)
# ---------------------------------------------------------------------------

def normalize_whitespace(value):
    """Collapse runs of whitespace (including newlines) into single spaces."""
    if value is None:
        return ''
    return ' '.join(str(value).split())


def normalize_cid(value):
    """Return a usable cluster id, or '' (the Cite dialog cannot be addressed)."""
    if not value:
        return ''
    text = normalize_whitespace(value)
    if not text or text.lower() in ('none', 'null', 'n/a', 'na'):
        return ''
    return text


def cite_path(cid):
    """Relative Cite-dialog path for *cid* (scholarly prepends the host)."""
    return _CITE_PATH.format(cid)


def parse_cite_page(source):
    """Parse one Cite dialog into ``{'formats': {...}}``.

    The page is a plain ``<table>`` of ``<th class="gs_cith">MLA</th>`` +
    ``<td><div class="gs_citr">…</div></td>`` rows, followed by an
    ``<div id="gs_citi">`` of export links.  Parsing pairs each label with its own
    cell (like ``code/venue_detail.py`` does for the detail-page field rows)
    instead of regexing over the text: pages can open with a ``<style>`` block
    that *mentions* ``.gs_citr{…}``, and a naive regex reads that CSS as a
    citation.

    Only the five known labels are kept, and only when they carry text; a page
    without any of them (captcha / consent / redirect) yields empty ``formats``,
    which callers treat as a failed fetch rather than as "no citation".

    *source* is HTML text or an already-parsed soup.  Entities are decoded by the
    parser, so ``&quot;``/``&amp;`` arrive as ``"``/``&``.  Child elements are
    concatenated **without** a separator (``get_text()``): the page marks its own
    word boundaries, so ``<i>Cybersecurity</i>, <i>8</i>(1)`` becomes
    ``Cybersecurity, 8(1)`` instead of ``Cybersecurity , 8 (1)``.
    """
    soup = (source if hasattr(source, 'find_all')
            else BeautifulSoup(source or '', 'html.parser'))
    formats = {}
    for label_el in soup.find_all('th', class_='gs_cith'):
        label = normalize_whitespace(label_el.get_text(' ')).lower()
        if label not in FORMAT_LABELS or label in formats:
            continue
        cell = label_el.find_next_sibling('td')
        if cell is None:
            continue
        text_el = cell.find(class_='gs_citr') or cell
        value = normalize_whitespace(text_el.get_text())
        if value:
            formats[label] = value

    return {'formats': formats}


# ---------------------------------------------------------------------------
# 从格式化串里取 venue 与作者全名
#
# 未截断的 venue 与作者全名从对话框的**带引号格式**里取：
#   `Yi, Sibo, …, and Qi Li. "Jailbreak …: A survey." arXiv preprint arXiv:2407.04295 (2024).`
#   ① 引号里 = 标题；② 引号之前（去掉尾部句点）= 作者；③ 收尾引号之后 = venue（剥掉尾部 `(2024).`）。
# 没有引号的格式（APA 用斜体、Vancouver 不用引号）**不猜**：返回空，调用方行为不变 ——
# 五种格式之间没有一致的边界，只有能确定边界时才解析（避免把标题当 venue）。
# ---------------------------------------------------------------------------

#: 引号里的标题（兼容直引号与中文/弯引号）。**收尾引号取最后一个，不是第一个**：
#: 标题本身常带引号（`On “human parity” and “super human performance”…`、
#: `AI translation of literary texts is" fine", …`、Chicago 里被转义的 `Schr\" odinger`），
#: 第一个 `[^”"]+` 会在这些内嵌引号处停下，把标题后半截当成 venue，再由
#: `apply_chicago_correction()` 写回条目，下游按标题配对时就会报成"缺引用"。
_QUOTED_TITLE_RE = re.compile(r'[“"](?P<title>.+)[”"]')
#: 尾部的括号年份 `(2024)` / `[2024]`，允许尾随标点
_TRAILING_PAREN_YEAR_RE = re.compile(r'[\(\[]\s*((?:19|20)\d{2})\s*[\)\]]\s*[.,;]?\s*$')
#: 任意位置的括号年份 `… (2022): 1897-1907.` —— 分页区间会以「年份模样」收尾，而真正的
#: 年份在括号里（`Automation and Remote Control 83, no. 12 (2022): 1897-1907`）。
_PAREN_YEAR_RE = re.compile(r'[\(\[]\s*((?:19|20)\d{2})\s*[\)\]]')
#: 尾部的裸年份 `… 2024.`；**不是分页区间的尾巴**（`1897-1907` / `1897 – 1907`）。
_TRAILING_BARE_YEAR_RE = re.compile(r'(?<![\d\-\u2013\u2014])(?<![-\u2013\u2014] )(?<![\d])'
                                   r'((?:19|20)\d{2})\s*[.,;]?\s*$')


def parse_format_parts(text):
    """拆一条带引号的格式化串 → `{'authors','title','venue','year'}`（拆不出返回 `{}`）。"""
    value = normalize_whitespace(text or '')
    match = _QUOTED_TITLE_RE.search(value)
    if not match:
        return {}
    title = match.group('title').strip().strip('.').strip()
    authors = value[:match.start()].strip().rstrip('.').strip()
    tail = value[match.end():].strip().lstrip('.').strip()
    year = ''
    year_match = _TRAILING_PAREN_YEAR_RE.search(tail)
    if year_match:
        year, tail = year_match.group(1), tail[:year_match.start()].strip()
    else:
        # 括号年份不在末尾（后面还跟着卷期/页码）→ 仍以它为准，venue 原样保留
        paren_year = _PAREN_YEAR_RE.search(tail)
        if paren_year:
            year = paren_year.group(1)
        else:
            year_match = _TRAILING_BARE_YEAR_RE.search(tail)
            if year_match:
                year, tail = year_match.group(1), tail[:year_match.start()].strip()
    return {'authors': authors, 'title': title,
            'venue': tail.strip().rstrip('.').strip(), 'year': year}


def format_extras(formats):
    """从 **Chicago** 里取 `venue_text` / `authors_full`（+ `*_source`）。

    **只解析 Chicago**：MLA / APA / Harvard / Vancouver 只是**同一份信息
    的不同显示**（作者、标题、venue、年份都在里面，顺序与标点不同而已），Chicago 已经同时给出
    作者全名与未截断的 venue，重复解析没有增量价值 —— 少一处解析就少一处把标题当 venue 的风险。
    """
    parts = parse_format_parts((formats or {}).get('chicago'))
    if not parts:
        return {}
    extras = {}
    if parts.get('venue'):
        extras['venue_text'] = parts['venue']
        extras['venue_source'] = 'chicago'
    if parts.get('authors'):
        extras['authors_full'] = parts['authors']
        extras['authors_source'] = 'chicago'
    return extras


#: 可用 Chicago 修正的字段 —— `citation` 的键与 `parse_format_parts()` 的键**同名**
#: （注意：`authors_full` / `venue_text` 是 `format_extras()` 的键，别拿混了）
_CHICAGO_CORRECTIONS = ('title', 'authors', 'venue', 'year')


def apply_chicago_correction(citation, formats):
    """用 Chicago 串里的信息**修正当前条目的字段**。

    为什么不是"只记一笔"：Chicago 是**权威来源**，而列表页的 `title` / `authors` / `venue` /
    `year` 会被 Scholar 截断或改写；两者不一致说明**这条引用的信息已经变了**，
    所以用 Chicago 的值**更新当前条目**（返回改动字典供审计，写进 `cite['corrected']`）。

    边界（必须守住）：
    * **只改这四个字段** —— `url` / `cites_id` / `cid` 一律不动（身份键）；
    * 标题比对复用共享件 `identity_norm_title()`，避免把大小写/标点差异当成不一致；
    * Chicago 没给的那一项**不覆盖**（保持原值）；
    * 只解析 Chicago（见 `format_extras()`），别的格式不参与。

    ⚠️ 这四个字段参与下游的身份判定：改写会让**已产出的下游文件被判为身份不符而重算**
    （既有设计：宁可重算，不张冠李戴）—— 这是用户明确接受的取舍。
    """
    if not isinstance(citation, dict):
        return {}
    parts = parse_format_parts((formats or {}).get('chicago'))
    if not parts:
        return {}
    changed = {}
    for field in _CHICAGO_CORRECTIONS:
        new = str(parts.get(field) or '').strip()
        old = str(citation.get(field) or '').strip()
        if not new or new == old:
            continue
        if field == 'title' and identity_norm_title(new) == identity_norm_title(old):
            continue                      # 只有大小写/标点差异 → 不算不一致
        citation[field] = new
        changed[field] = {'from': old, 'to': new}
    return changed


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------

def load_cite_cache(path):
    """Load the Cite-dialog cache; a missing or corrupt file means "empty"."""
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            data = json.load(handle)
    except (json.JSONDecodeError, OSError, TypeError, ValueError) as e:
        run_log.warn(f"{path} is unreadable ({type(e).__name__}: {e}); "
                     f"starting an empty citation-format cache",
                     module="cite", indent=1)
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(key): value for key, value in data.items()
            if isinstance(value, dict)}


def save_cite_cache(path, cache):
    """Write the Cite-dialog cache atomically (a crash cannot truncate it)."""
    if isinstance(cache, dict):
        # **BibTeX 不抓** —— 存量缓存里的 `bibtex` / `bib_url` 一并清除
        # （本模块是这两个字段唯一的写者，所以在这里拦一次就等于把旧数据清理干净；
        #  下次保存时缓存文件里就不会再出现它们）。
        for _entry in cache.values():
            if isinstance(_entry, dict):
                _entry.pop('bibtex', None)
                _entry.pop('bib_url', None)
    write_json_atomic(path, cache, ensure_ascii=False, indent=2, sort_keys=True)


def unavailable_verdict_is_fresh(entry, now=None, retry_days=None):
    """True while a "no Cite dialog" verdict is still believed.

    The verdict is ``{'unavailable': True, 'status': 404, 'fetched_at': …}``.
    A missing or unparseable timestamp counts as *stale* (ask again), because
    forgetting a verdict costs one request while believing a stale one costs the
    data (`venue_text` / `authors_full`) that only the dialog carries.
    """
    if not isinstance(entry, dict) or not entry.get('unavailable'):
        return False
    days = UNAVAILABLE_RETRY_DAYS if retry_days is None else retry_days
    try:
        stamped = datetime.fromisoformat(str(entry.get('fetched_at') or ''))
    except (TypeError, ValueError):
        return False
    now = now or datetime.now()
    try:
        return (now - stamped).total_seconds() < float(days) * 86400
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def enrich_citations_with_cite_formats(citations, cache_path=None,
                                       get_soup=None, get_page=None,
                                       print_fn=_log_cite_line, fetched_at=None):
    """Fill ``citation['cite']`` for every citation that carries a ``cid``.

    *get_soup* takes the relative Cite-dialog path and returns the page (soup or
    HTML); in production it is the patched scholarly navigator's method, i.e. the
    crawler's own waits/retry/captcha handling.  *get_page* is accepted for
    backward compatibility and is no longer used (BibTeX is not fetched).

    Every per-citation failure is caught and counted: a citation that cannot be
    resolved keeps whatever it had and the run continues.  Only successfully
    parsed pages are cached (failed requests are retried next run); a page whose

    Writing ``citation['cite']`` also refreshes the derived ``venue_key`` /
    ``venue_key_source`` from the dialog's venue (``cite.venue_text``, a legacy
    ``bibtex`` field for old data): that string is untruncated, unlike the
    citation-list page's ``venue``.  A dialog without a venue field leaves the
    existing key alone.

    Returns a stats dict: ``total``, ``with_cid``, ``missing_cid``,
    ``skipped_complete``, ``cache_hits``, ``fetched``, ``unavailable``,
    ``failed``, ``resolved``.
    """
    citations = list(citations or [])
    stats = {
        'total': len(citations),
        'with_cid': 0,
        'missing_cid': 0,
        'skipped_complete': 0,
        'cache_hits': 0,
        'fetched': 0,
        'unavailable': 0,
        'failed': 0,
        'resolved': 0,
    }
    cache = load_cite_cache(cache_path)
    stamp = fetched_at or datetime.now().isoformat()

    def save_cache_now():
        """Persist the cache immediately.

        The branches that `continue` (a "no such record" verdict, dropping a
        stale verdict) never reach the common save at the bottom of the loop, and
        a verdict must survive a Ctrl+C that arrives right after it.
        """
        if cache_path:
            save_cite_cache(cache_path, cache)

    for index, citation in enumerate(citations, 1):
        if not isinstance(citation, dict):
            continue
        cid = normalize_cid(citation.get('cid'))
        if not cid:
            stats['missing_cid'] += 1
            continue
        stats['with_cid'] += 1

        entry = cache.get(cid)
        was_cached = entry is not None and not entry.get('unavailable')
        row_title = ' '.join(str(citation.get('title') or '').split())
        changed = False
        if entry is not None and entry.get('unavailable'):
            if unavailable_verdict_is_fresh(entry):
                # Scholar already told us this handle has no dialog.  Do not ask
                # again this run — and, unlike a failure, do not count it as one.
                stats['unavailable'] += 1
                continue
            # The verdict is old: handles are Scholar's and we do not yet
            # understand how it (re)builds clusters, so try once more.
            cache.pop(cid, None)
            entry = None
            changed = True
            save_cache_now()
        if entry is None:
            if not citation_needs_cite_dialog(citation):
                # Complete venue *and* full author names already in hand: this
                # page has nothing left to add, so no request and no cache entry.
                stats['skipped_complete'] += 1
                continue
            if not callable(get_soup):
                stats['failed'] += 1
                continue
            # 这一条施引论文的对话框是这次请求的主语：`waiting …` / 请求行都带上它，
            # 而不是整篇被引论文。取标题的规则与下面 404 那行一致。
            _label_title = ' '.join(str(citation.get('title') or '').split())
            run_log.set_entry(f'"{_label_title or "(no title)"}"')
            try:
                try:
                    page = get_soup(cite_path(cid))
                finally:
                    run_log.clear_entry()
                parsed = parse_cite_page(page)
            except RecordUnavailable as e:
                # The server says this record does not exist (HTTP 404/410) —
                # not a block: remember it with a timestamp and move on.
                # Otherwise it is indistinguishable from a rate limit, so every
                # run would pay the full cooldown budget (20-35 min) for it, or
                # park the whole run on a captcha prompt.
                #
                # ...but only for a cid this run just got from a list page.
                # A cid read back from the product is an old handle: those expire
                # (same URL, different `data-cid` a minute later), and caching
                # their 404s would park perfectly good rows for a week.
                # 不写缓存：Cite 对话框的 404 是**瞬时**的（同一个 cid 隔一秒重发就 200），
                # 记成"7 天不可用"会把好行停掉（2026-10-23 实测 359 条被误停）。
                # 只跳过这一行，下一次运行再问一次；真正的重试在 session 层做（多打一次）。
                stats['unavailable'] += 1
                # The row's title belongs in this line: the request-level
                # warning in page_visit only knows the URL, and the cid alone
                # cannot be looked up once the run has not saved yet, so the
                # log could not answer "which papers 404'd".
                title = ' '.join(str(citation.get('title') or '').split())
                print_fn(f"[{index}/{len(citations)}] {cid} "
                         f"\"{title or '(no title)'}\" -> no Cite dialog "
                         f"(HTTP {getattr(e, 'status', '?')}); skipped this run, "
                         f"asked again next time")
                continue
            except Exception as e:
                # KeyboardInterrupt is not an Exception, so Ctrl+C still
                # propagates and the cache keeps what was already fetched.
                stats['failed'] += 1
                print_fn(f"[{index}/{len(citations)}] {cid} -> cite page "
                         f"failed ({type(e).__name__}: {e})")
                continue
            if not parsed['formats']:
                stats['failed'] += 1
                print_fn(f"[{index}/{len(citations)}] {cid} -> no citation "
                         f"table (captcha/consent/redirect page); not cached")
                continue
            entry = {
                'formats': parsed['formats'],
                'fetched_at': stamp,
            }
            cache[cid] = entry
            changed = True
            stats['fetched'] += 1
        else:
            stats['cache_hits'] += 1

        # venue 与作者全名：优先用条目里已存的，没有就从格式化串现拆（拆出来就写进缓存，
        # 所以**已有的老缓存条目无需重新联网**即可补齐这两个字段）。
        extras = {k: entry[k] for k in ('venue_text', 'venue_source',
                                       'authors_full', 'authors_source') if entry.get(k)}
        if not extras:
            extras = format_extras(entry.get('formats'))
            if extras:
                entry.update(extras)
                changed = True

        # Chicago 是权威来源：与当前条目不一致就用它**修正**这四个字段（url/cites_id/cid 不动）
        corrections = apply_chicago_correction(citation, entry.get('formats'))
        if corrections:
            changed = True

        if changed and cache_path:
            save_cite_cache(cache_path, cache)

        payload = dict(entry['formats'])
        payload.update(extras)
        if corrections:
            payload['corrected'] = corrections
        citation[CITE_FIELD] = payload
        # The dialog's venue is untruncated, so refresh the derived key now
        # that it is available; without a venue field in the dialog this falls
        # back to citation['venue'], i.e. exactly the previous behaviour.
        key, key_source = citation_venue_key(citation)
        citation['venue_key'] = key
        citation['venue_key_source'] = key_source
        stats['resolved'] += 1
        # 成功也留一行（DEBUG，只进日志文件）：否则日志里只有失败，看不出"抓到了没有"。
        present = [f for f in ('mla', 'apa', 'chicago', 'harvard', 'vancouver')
                   if f in payload]
        source_note = ' · cached' if was_cached else ''
        run_log.debug(f"[{index}/{len(citations)}] {cid} "
                      f"\"{row_title or '(no title)'}\" -> "
                      f"{len(present)} formats ({', '.join(present)}){source_note}",
                      module="cite", indent=2)

    return stats

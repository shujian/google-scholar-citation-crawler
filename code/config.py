"""Centralised configuration for the Google Scholar citation crawler.

All tunable parameters — rate-limiting, thresholds, paths — live here so future
maintainers have a single place to discover them.

Constants that previously lived in ``code.common`` are imported here and
re-exported from ``common`` for backward compatibility.  New code should import
directly from ``code.config``.

Runtime configuration (as opposed to the constants below) is resolved with the
priority **command-line argument > JSON config file > code default**:

* ``crawler_config.json`` in the project root (``DEFAULT_CONFIG_PATH``) holds the
  machine-local, gitignored knobs; ``--config PATH`` points elsewhere.
* The project never requires environment variables.  The only environment
  consult is the ambient ``https_proxy`` / ``http_proxy`` / ``no_proxy`` pair
  used as the **last-resort** default for the proxy, because that is the
  universal HTTP convention that ``httpx`` / ``requests`` already honour; the
  read lives in ``code.lib_env.system_proxy_env`` and is documented there.
"""

import json
import os
from dataclasses import dataclass

# ============================================================
# Directory paths
# ============================================================

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(ROOT_DIR, "output")
LOGS_DIR = os.path.join(OUTPUT_DIR, "logs")

#: How many run logs stay in ``output/logs/``; older ones are **moved** (never
#: deleted) into ``output/logs/<LOG_ARCHIVE_DIRNAME>/`` at the start of a run.
#: Unbounded growth used to reach several MB with no policy at all.
LOG_KEEP_RUNS = 30
LOG_ARCHIVE_DIRNAME = "old"

# ============================================================
# Runtime config file
# ============================================================

#: File name looked up in the project root when ``--config`` is not given.
CONFIG_FILENAME = "crawler_config.json"
DEFAULT_CONFIG_PATH = os.path.join(ROOT_DIR, CONFIG_FILENAME)

# ============================================================
# Rate-limiting & anti-ban
# ============================================================

# Randomised delay between successive page requests (seconds).
DELAY_MIN = 45
DELAY_MAX = 90

# Pre-request delay for the **detail-style paths**, as a fraction of the normal
# delay: the publication detail page (`view_op=view_citation`) and a citing
# entry's Cite dialog (`output=cite`).  Those are one-shot, non-paginated pages,
# so 45-90 s each is mostly dead time; 1/10 puts them at ~4.5-9 s per request.
#
# This is the *single* definition of that pacing: `code/scholarly_session.py`
# applies it inside the one place that sleeps, and no other module may define a
# delay of its own (guarded by tests/test_scholar_patch.py).  `--accelerate`
# still stacks on top (the two factors multiply); citation-list pagination keeps
# the full delay and its mandatory 3-6 min breaks.
#
# 用户定的比例是 **30%**：列表页等 45–90 s，那么 Cite 对话框 / 出版详情页等 13.5–27 s。
# 这些路径一次抓取要打几千次（每条施引条目一个对话框），是 Scholar 眼里最像机器人的部分，
# 拉长到 30% 是拿时间换"别被拉黑"。--accelerate 仍在其上相乘。
DETAIL_PAGE_DELAY_FACTOR = 0.3

# Soft session refresh every N pages to avoid session-based blocking.
SESSION_REFRESH_MIN = 10
SESSION_REFRESH_MAX = 20

# Mandatory long break after every N pages to let Scholar's rate-limit
# window reset.
# 某一年连续这么多次都没抓全（`seen < probe`）→ **下一次从第 1 页重扫**该年
# （偏移续跑可能因为列表变动而永久漏行，重扫一次兜住 ✓）。
RESCAN_AFTER_SHORT_ATTEMPTS = 3

MANDATORY_BREAK_EVERY_MIN = 8
MANDATORY_BREAK_EVERY_MAX = 12
MANDATORY_BREAK_MIN = 180   # 3 minutes
MANDATORY_BREAK_MAX = 360   # 6 minutes

# 每 **100 次请求**（任何类型：列表页 / Cite 对话框 / 详情页）强制休息 2 小时。
# 与上面"每 8–12 个列表页休 3–6 分钟"是两个不同的口径：那个按页、这个按请求总数，
# 用来把"一天打几千次"摊平。0 或 None = 关闭。
LONG_REST_EVERY_REQUESTS = 100
LONG_REST_SECONDS = 2 * 60 * 60

# Cite 对话框连续 404 的处理：这个端点会"阵发性"地一律 404（见 AGENTS.md）。偶数次重试仍不通，
# 就说明撞上了一个坏窗口 —— 暂停 `CITE_PAUSE_SECONDS` 再试，别在坏窗口里继续打。
# 连续这么多个坏窗口还没恢复，就保存收尾、结束本轮（下一次再来）。0 关掉暂停。
CITE_404_STREAK_PAUSE = 3
CITE_PAUSE_SECONDS = 15 * 60
CITE_PAUSE_LIMIT = 3

# 等待用户粘贴 cURL 时，每过这么久**自动重试这一条请求一次**（用户定：防止忘记处理导致
# 白等一整天）。重试仍被挡就回到等待，重试成功就接着跑。按 `--accelerate` 缩放。
CURL_RETRY_AFTER_HOURS = 12

#: 一次"走完却明显短于应有条数"的抓取要重试时，从**尾部**往回倒多少行再继续
#: （10 行 = 一页，所以 20 = 最后两页）。整段重来会把几百页重下一遍，而真正出问题的
#: 只是最后那一两页（一个空页就足以让翻页提前结束）。
SHORT_WALK_REWIND_ROWS = 20

# ============================================================
# Fetch thresholds
# ============================================================

# Papers with >= this many total citations switch to year-by-year fetch
# mode (better resume granularity).
YEAR_BASED_THRESHOLD = 50

# Google Scholar returns 10 results per page.
SCHOLAR_PAGE_SIZE = 10

# Maximum retries when Scholar blocks a citation fetch.
MAX_RETRIES = 3

# A paper stops being retried once this many **full walks** in a row obtained the
# same number of rows, even when Scholar still claims more (e.g. its list holds
# fewer citations than its own "Cited by" count).  A walk that was blocked,
# interrupted or deliberately shortened does not count at all (see
# PaperFetchState.visited_every_page), and the comparison deliberately ignores
# Scholar's targets, which drift between runs.  It clears itself when the paper's
# Scholar count grows (scholar_changed) — the one event that can add rows — and
# `--fetch-mode force` clears the whole state for a manual retry.
#
# **1** —— 完整走完一遍、结果仍比 Scholar 声称的少，就判 stalled、不再重抓。
# 这样"刚抓过的那篇"不会又从第 1 页开始走一遍（那正是第二遍的开销）。
# 代价（已知并接受）：列表只因一次短页而早停时不再有第二遍兜底 —— 靠
# `--fetch-mode force` 或 Scholar 计数上涨（scholar_changed）恢复。
STALL_AFTER_ATTEMPTS = 1

# ============================================================
# API / network
# ============================================================

SCHOLAR_BASE_URL = "https://scholar.google.com"


def papers_root(output_dir, author_id):
    """论文数据树（`papers/`）在本仓库里的**物理位置**。

    整条流水线共用的论文数据树放在阶段 1 的 output 下：
    ``<output_dir>/author_<ID>_papers/``。阶段 2 / 3.a.1 / 3.a.2 / 3.b / 阶段 4 **都不直接
    使用这个路径**，而是经各自的 ``papers`` 符号链接访问（链见根 AGENTS.md「仓库地图」）——
    这里只负责**创建**它（谁拥有物理位置谁负责建），以及在文档/日志里报出真实路径。
    """
    return os.path.join(output_dir, f"author_{author_id}_papers")


def ensure_papers_root(output_dir, author_id):
    """确保论文数据树的物理位置存在；**只建不删**，已存在时原样返回（幂等）。"""
    path = papers_root(output_dir, author_id)
    os.makedirs(path, exist_ok=True)
    return path

#: 是否逐个施引条目抓 Cite 对话框（五种引用格式 + 全名 + 未截断 venue）。
#: **默认关闭**：对话框是一条施引条目一个请求，实测会极大加剧代理被判定的风险
#: （见 AGENTS.md「Cite 对话框」段），而且下游并不依赖它（3.a.1 只把它当首选来源，
#: 没有就退回 PDF / DBLP / HTML / LLM）。要抓就显式加 ``--cite-dialog``。
#: 优先级：``--cite-dialog`` / ``--cite-formats`` / ``--no-cite-formats`` >
#: ``crawler_config.json`` 的 ``cite_dialog``（旧键 ``cite_formats`` 仍认）> 本默认值。
CITE_FORMATS = False

# ============================================================
# Output
# ============================================================

OUTPUT_ENCODING = "utf-8"


# ============================================================
# Runtime config file + proxy resolution
# ============================================================

class ConfigError(ValueError):
    """Raised when an explicitly requested config file is unusable."""


def load_config_file(path=None):
    """Read a JSON config file and return it as a dict.

    ``path=None`` means "the project default": a missing
    ``crawler_config.json`` is not an error (the caller falls back to the code
    defaults), and returns ``{}``.  An explicitly passed ``--config`` path that
    is missing or malformed raises ``ConfigError`` instead of being silently
    ignored — a typo must not silently change how a crawl runs.
    """
    target = path or DEFAULT_CONFIG_PATH
    if not os.path.exists(target):
        if path:
            raise ConfigError(f"config file not found: {target}")
        return {}
    try:
        with open(target, "r", encoding=OUTPUT_ENCODING) as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"config file is not valid JSON: {target}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"config file must contain a JSON object: {target}")
    return data


@dataclass(frozen=True)
class ProxyConfig:
    """Resolved proxy settings plus where each value came from."""

    proxy_url: object = None
    no_proxy: object = None
    proxy_source: str = "none"        # cli | config | env | none
    no_proxy_source: str = "none"

    def describe(self):
        return (f"proxy={self.proxy_url or 'direct'} ({self.proxy_source}), "
                f"no_proxy={self.no_proxy or '-'} ({self.no_proxy_source})")


def resolve_proxy_config(cli_proxy_url=None, cli_no_proxy=None, config_path=None):
    """Resolve the effective proxy settings.

    Priority per key: command-line argument > config file > ambient environment
    (the last one only as the conventional HTTP default, see
    ``code.lib_env.system_proxy_env``).  ``None`` means "not specified"; an
    empty string is a deliberate value (no proxy / no bypass list).
    """
    from code.lib_env import system_proxy_env

    file_cfg = load_config_file(config_path)
    env_proxy, env_no_proxy = system_proxy_env()

    def _pick(cli_value, file_key, env_value):
        if cli_value is not None:
            return cli_value, "cli"
        if file_cfg.get(file_key) is not None:
            return file_cfg[file_key], "config"
        if env_value:
            return env_value, "env"
        return None, "none"

    proxy_url, proxy_source = _pick(cli_proxy_url, "proxy_url", env_proxy)
    no_proxy, no_proxy_source = _pick(cli_no_proxy, "no_proxy", env_no_proxy)
    return ProxyConfig(proxy_url, no_proxy, proxy_source, no_proxy_source)


def resolve_cite_formats(cli_value=None, config_path=None):
    """Resolve whether the Cite-dialog step runs: CLI > config file > default.

    Returns ``(enabled, source)`` where *source* is ``"cli"`` / ``"config"`` /
    ``"default"``.  ``cli_value=None`` means "not specified on the command line"
    (``--cite-formats`` and ``--no-cite-formats`` both default to None), so the
    config file — and otherwise :data:`CITE_FORMATS` — decides.
    """
    file_cfg = load_config_file(config_path)
    if cli_value is not None:
        return bool(cli_value), "cli"
    for key in ("cite_dialog", "cite_formats"):
        if file_cfg.get(key) is not None:
            return bool(file_cfg[key]), "config"
    return CITE_FORMATS, "default"


#: 论文目录维护（阶段 1 负责"创建 / 编号 / 改名 / 归档"）的默认模式，见 code/papers_maintenance.py。
#: **默认 apply**（阶段 2 已交回目录维护 → 若这里还只是 dry-run，就没有人真正对齐目录 ✗）；
#: 可用 `--renumber-papers dry-run` 或配置 `renumber_papers: "off"` 关掉。
RENUMBER_PAPERS = "apply"


def resolve_renumber_papers(cli_value=None, config_path=None):
    """Resolve the papers-maintenance mode: CLI > config file > default.

    Returns ``(mode, source)`` with *mode* in ``off`` / ``dry-run`` / ``apply`` / ``force`` and
    *source* in ``cli`` / ``config`` / ``default``.
    """
    mode = cli_value
    source = "cli"
    if mode is None:
        mode = load_config_file(config_path).get("renumber_papers")
        source = "config"
    if mode is None:
        mode, source = RENUMBER_PAPERS, "default"
    mode = str(mode).strip().lower()
    if mode not in ("off", "dry-run", "apply", "force"):
        raise ValueError(
            "renumber_papers 只能是 off / dry-run / apply / force，收到 %r" % (mode,))
    return mode, source

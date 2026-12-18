## 2026-10-14: 一次性数据修复工具移到 `code/data_upgrade/`

### 问题

两个数据修复脚本 `fix_diag_from_year_record.py` / `fix_output_fetch_state.py` 与主线模块平铺在
`code/` 下，看不出它们**不是抓取流程的一部分** —— 容易被当成入口或支撑模块。

### 改动

- `git mv code/fix_diag_from_year_record.py code/data_upgrade/fix_diag_from_year_record.py`、
  `git mv code/fix_output_fetch_state.py code/data_upgrade/fix_output_fetch_state.py`（保留历史），
  并新增 `code/data_upgrade/__init__.py`。
- 调用改成 `python -m code.data_upgrade.fix_diag_from_year_record <output_json>` /
  `python -m code.data_upgrade.fix_output_fetch_state [output_dir]`。
- 两个模块的 docstring 与「plain script path」注释同步改路径；`sys.path` 引导从两层 `dirname`
  改为**三层**（脚本深了一层，否则直跑脚本路径时 `from code.output_state import ...` 解析不到包）。
- **搬前核实无人 import**：`grep -rn "fix_diag_from_year_record\|fix_output_fetch_state" code/ tests/ *.md`
  只命中文档清单与模块自身，`run.sh` / 容器根 `preflight.sh` / `run_all_tests.sh` 均无引用。
- 文档：`AGENTS.md`（Development commands 的 Repair tools、目录治理树）、`README.md`（Project Structure）、
  `_work_notes.zh.md`（项目结构树）改新路径，并写明「这些是数据修复/升级工具，与主线入口分开」。

### 验证

- 两种调用形式都通：`python -m code.data_upgrade.fix_*`（无参数打印 usage / 目录不存在报错）与直跑
  `python code/data_upgrade/fix_*.py`（`from code.output_state import ...` 正常解析）。
- 全套 **418 例 OK**（与搬前基线一致；`tests/test_no_env_config.py` 只遍历 `code/` 顶层 `.py`，
  不递归，故模块数变化不影响它）。

## 2026-10-13: 输出期去重不再按归一化标题合并（K123）

### 问题

`_dedup_citations_for_output()` 的身份键里带了**无条件归一化标题**（`title\t<归一化标题>`），
于是"同一标题、不同 `cites_id`"的两条（同一作品的 arXiv 预印本与正式版、或同一 thesis 的
两个落地页）会在写盘前被合并成一条 —— 与跨项目口径 K123「Google 认为不同就是不同、任何环节
都不按标题去重」直接冲突，也让下游少了本该独立的引用条目。

### 改动

- 新增 `code/citation_identity.py: citation_output_identity_keys()`：有真实 `cites_id` 的行
  **只**发 `cites_id` 键；无真实 id 的行沿用 `citation_identity_keys()` 的
  `title+venue` / `title+authors` 全等回退键。有 id 的行与无 id 的行**永不互相匹配**。
- `code/scholar_citation.py: PaperCitationFetcher._citation_output_identity_keys()` 改为委托该
  函数，并同步两处 docstring（`_dedup_citations_for_output` 也写明"共享标题不算身份"）。
- 新增 `tests/test_output_dedup.py`（6 例，含真实快照只读回归）；全套 257 → **263 例 OK**。

### 实测（`paper_downloader/main/paper_citations.json`，只读）

| 规则 | 输入 → 输出 | 折叠 |
|------|------------|------|
| 旧（+无条件标题键） | 9200 → 8971 | 229 |
| 新（仅真实 `cites_id` / 无 id 全等） | 9200 → **9172** | **28** |

折叠的 28 条**全部**是真实 `cites_id` 相同的两条（同一 cluster 在多次抓取间以不同元数据重复落盘），
无一条是因标题相同被折叠；无 id 的 2191 条一条未丢。（原预期"9200 → 9200"，实测 28 条同 id
重复，故为 9172；回归测试按语义断言"只有同 id 才允许折叠、无 id 一条不丢"，不写死数字。）

---

## 2026-10-11: cookie 获取加固 + 可选浏览器自动收割（借自阶段 2）

- **安全**：`output/curl.txt` 从 0644 改为 **0600**（内容是活的 Scholar 会话 cookie 与
  浏览器指纹头），并在重写已有文件时纠正宽松权限
- **健壮**：粘贴的 cookie 名/值先剥掉 CR/LF/TAB，避免污染已保存的会话与后续请求头
- **便利**：cookie 提示处新增 `browser` 关键字 —— 环境里有 playwright 时打开**可见**浏览器，
  人工过验证/登录后按回车即**自动收割**（合成一段 cURL 走原有解析/注入/落盘路径，
  指纹三件套一起带上）；没有 playwright、非 TTY、或收割失败都自动落回原来的粘贴流程
- 新增 `tests/test_cookie_acquisition.py`（10 例）；全套 220 → **230 例 OK**

---

# Update History

本文档按时间倒序记录每次功能更新、bug 修复和重构的详细内容。

---

## 2026-10-08: 不要把 `'None'` 当成 `cites_id`

### 问题

scholarly 用行的 `data-cid` 拼 `url_scholarbib`；当某行没有被 Scholar 建 cluster 时该属性缺失，`.get()` 返回 `None`，URL 就变成 `info:None:scholar.google.com`。我们的正则 `info:([^:]+):` 会把字面量 **`'None'` 当成有效 cluster id** 存下来：

- 这类行会共享同一个身份键 `cites_id\tNone`，被去重逻辑当成同一条引文（不同论文被折叠）；
- 下游 `paper_downloader` 以 `cites_id` 为主键，会拿到一个不存在的 id。

当前生产数据里没有这种值（9054 行中 0 行），属潜在缺陷。

### 实现

- `crawler/citation_identity.py`：新增 `_clean_cites_id()`（空串与 `none`/`null`/`n/a`/`na` 一律视为无效），`_extract_cid_from_scholarbib()`、`_extract_cites_id_from_url()`、`normalize_cites_id()` 全部经过它 —— 后两者是唯一入口，因此也覆盖 `citedby_url` 解析与列表形态的值。

### 不做的事

不对存量数据做回填或迁移（按用户决定）：历史缺 id 的行会在该论文下次被抓取时，随新行按身份键替换而自然更新；页面本身没有 cluster id 的行（当前约占 20%）则保持 `null`。

### 验证

- 测试 219 → 220：`test_scholarbib_none_cluster_is_not_a_cites_id` —— 断言 `_extract_cid_from_scholarbib('…info:None:…')` 为 None、`extract_citation_info()` 的 `cites_id` 为 None、身份键退化为 meta 键（不含 `cites_id`），以及 `normalize_cites_id` 对 7 种哨兵值返回 None、列表形态只保留有效项。先在回退到 HEAD 的副本上验证为红（`'None' is not None`）。

---

## 2026-10-08: 收尾三项（状态不压过证据、Excel 行号、过期注释）

### 问题

1. **诊断声明压过实际数据**：`resolve_citation_status_from_output()` 只看 `_fetch_state` 里的诊断（`seen_total >= target`），不看 citations 数组。若某篇的诊断说"完整"而数组为空，它会被判 `complete` 并永远跳过 —— 输出里 0 条引文却写着 Complete=Y。
2. **profile Excel 行号取自 `pub['no']`**：`no` 缺失（被 `PubInfo` 归一为 0）或重复时，多篇论文写到同一行，最后一篇覆盖表头 —— JSON 有 3 篇而 Excel 只剩表头，且完全静默。
3. `crawler/output_state.py` 的模块注释仍说"每篇 cache 文件写在 `scholar_cache/`"，而该目录早已不再写入。

### 实现

- `crawler/output_state.py: resolve_citation_status_from_output()`：诊断判定为完整后，若 `state.citations` 为空则返回 `partial`（信任行数据而不是声明）。
- `crawler/profile_io.py`：Publications 表行号改用 `enumerate(publications, 2)`，`pub['no']` 只作为展示列。
- `crawler/output_state.py`：更新模块注释（状态来自输出文件，运行中的断点只在内存里、随运行结束写入输出）。

### 验证

- 测试 217 → 219：`test_complete_diagnostics_with_no_stored_rows_is_partial`（旧实现返回 `complete`）、`test_author_profile_xlsx_rows_follow_position_not_no`（旧实现第 1 行被 'Paper C' 覆盖）。两者先在回退到 HEAD 的副本上验证为红。

---

## 2026-10-08: 补上两个测试盲区（真实 openpyxl、真实 scholarly 契约）

### 问题

`tests/conftest.py` 把 `scholarly` 与 `openpyxl` 整体替换成 stub，因此：

- Excel 写入路径从未被真实库执行过 —— 一个错误的 openpyxl API 调用或 openpyxl 拒绝的取值都不会让任何测试变红（审计里"Excel 失败中止整轮"就是靠真实 openpyxl 才复现的）；
- 补丁层从未对着真实 `scholarly` 验证过 —— 上游改名时测试仍然全绿，而爬虫会静默失去浏览器头/限速等待/分页解析。

### 实现

- `tests/test_output.py`：`test_citations_xlsx_round_trips_with_real_openpyxl` —— 临时从 `sys.modules` 移除 stub、导入真实 openpyxl，调用 `save_citations_xlsx()` 写盘再用 `load_workbook()` 读回，校验三个 sheet 名与关键单元格。
- `tests/test_scholar_patch.py`：`test_real_scholarly_still_exposes_every_patched_hook` —— 同样临时恢复真实库，断言 `Navigator`（单例 `scholarly.scholarly._Scholarly__nav`）上的 `_get_page`/`_new_session`/`_set_retries`/`_TIMEOUT`/`_max_retries`/`_session1`/`_session2`/`pm1`/`pm2._handle_captcha2`、`_SearchScholarIterator.__init__/__next__/_load_url`、`PublicationParser._citation_pub` 都存在。

### 验证

- 测试 215 → 217（两个新测试均在真实依赖下通过；第一个测试同时确认导入到的确实不是 stub）。

---

## 2026-10-08: 输出口径（行为完成 vs 数据完整）、年份哨兵统一、输出前强制去重

### 问题

1. **`complete_fetch_attempt` 名不副实**：它由 `_compute_data_complete()` 按"数据是否完整"计算，而消费方（`rough` 模式、year 全无年份跳过、direct 续抓状态）都把它当作"本次抓取是否正常跑完"。于是它与输出的 `fetch_complete`（同样是数据完整性判定，但用不同时点的数字算）在 68/247 篇上互相矛盾，审计时无法判断谁对。
2. **年份哨兵不统一**：`'N/A'`、`'NA'`、`''`、`'?'` 在不同读取处被区别对待（生产数据里 102 条 `year='NA'`、7 篇 `pub.year` 为空），`year_count_map` 只跳过 `'N/A'/'NA'` 而不跳过 `''`；`extract_citation_info` 的 fallback 判断里也不含 `'N/A'`。
3. **篇内重复行**：9 篇存在同 `cites_id` 两行（元数据互相矛盾），另有大量"同一论文的不同 cluster"条目（审计显示下游因此把同一 PDF 下载两遍），文档却只说"容忍自重复"。

### 实现

- `crawler/citation_fetch.py`：`_compute_data_complete()` → `_compute_fetch_attempt_complete()`，语义改为"本次尝试跑到结束且没有遇到空页/被拦截页"（`empty_page`/`empty_first_page` 记为 False），并支持 `year_records` 是 list 或 `{year: diag}` 两种形状（原实现只认 list，实际传的是 dict）。
- `scholar_citation.py`：数据完整性只由 `fetch_complete = PaperFetchState.is_complete()` 表达；`rough` 的注释与 README 对齐为"计数未变 **且** 上次抓取正常跑完"。
- `crawler/citation_cache.py`：新增 `UNKNOWN_YEAR_VALUES` / `UNKNOWN_YEAR_SENTINEL='N/A'`、`normalize_citation_year()`、`is_unknown_year()`；`year_count_map()` 用它们统一判定。
- `crawler/citation_identity.py`：年份走 `normalize_citation_year(bib.get('pub_year'), fallback_year)`。
- `crawler/pub_info.py`：`from_dict`/`from_scholarly` 的年份统一为 `N/A` 哨兵。
- `scholar_citation.py: _dedup_citations_for_output()`：写盘前按"`cites_id` 主键 + 归一化标题"折叠重复行，保留元数据更丰富的一条（venue/url/authors/年份有效各计 1 分），并列时保留先出现者；折叠数量按论文打印。

### 验证与实测影响

- 测试 212 → 215：年份哨兵统一、按 `cites_id` 去重（保留 richer）、无 `cites_id` 时按标题去重；另有两个测试的 `complete_fetch_attempt` 断言按新语义更正（并保留 `is_complete()` 为假的断言，避免丢掉"数据不完整"的覆盖）。3 个新测试先在回退到 HEAD 的副本上验证为红（旧实现输出 `3 collected citation records`）。
- **真实数据实测**（只读跑一遍去重）：9054 → 8833 行，折叠 221 行 / 46 篇（189 个标题）。抽样确认折叠对象主要是"同一论文的不同 Scholar cluster"（例如 `large language diffusion models` 有 2 个 `cites_id`、`backdoorllm` 有 3 个），符合用户选择的"按 cites_id/title 强制去重"。
- 注意：`complete_fetch_attempt` 的**含义**变了；旧输出里的值会一直保留到该论文下次被抓取。旧值为 False 只会让 `rough` 多抓一次（安全），旧值为 True 与新的"正常跑完"判定不冲突。

---

## 2026-10-08: 收敛入口与 CLI（删除死入口、参数校验、-v/--accelerate 真正生效）

### 问题

1. `crawler/cli.py` 里有一份 `_run_main()`/`main()` 副本，与 `scholar_citation.main()` 复制粘贴后分叉，且必然崩溃：它对 `load_prev_profile()` 的返回值调用 `.get()`，而该函数返回 `AuthorProfile` dataclass（无 `get`）→ 第二次运行就 `AttributeError`。它没有任何调用方，也没有测试。
2. `has_pending_work()` 在 `main()` 里于 `run()` **之前**被调用，而输出状态是在 `run()` 里加载的 → `_citation_status` 把每篇有引文的论文都判成 `missing` → "总数未变则跳过 phase 2" 的短路分支永远不成立。
3. CLI 无参数校验：`--limit 0` 因 falsy 被当作"全量"（配 `--fetch-mode force` 会清空**所有**状态）、`--skip -1` 静默变成"最后一篇"、`--accelerate` 为 0 或负数会直冲限流或在 `time.sleep` 抛错。
4. `-v/--verbose` 只是被接受：结构化日志的 `setup_logging()` 只在那份死掉的 `_run_main()` 里调用过（76 个生产日志里 `[INFO]` 命中数为 0）。
5. `--accelerate` 在不配 `--interactive-captcha` 时被静默忽略（README 却把它列为独立开关）。
6. 一处死代码：`random.shuffle(need_fetch)` 的结果从未被使用（主循环按 `publications` 顺序跑），`need_fetch_set` 赋值后无人读；另有 4 个无调用方的 `PaperCitationFetcher` 静态包装、`config.SCHOLAR_CACHE_DIR`、`output_state` 里 4 个未使用的 frozenset。

### 实现

- 删除 `crawler/cli.py` 的 `_run_main()`/`main()`，该模块只保留 `parse_args()`；`parse_args()` 增加范围校验（`--skip >= 0`、`--limit >= 1`、`--accelerate > 0`，非法直接 `parser.error`）。
- `scholar_citation.main()`：调用 `setup_logging(verbose=...)` 并补上 `logger.info/debug`（console handler 走 `sys.stdout`，也就是 TeeStream，因此日志仍进运行日志，且不产生第二个写同一文件的句柄）；`--accelerate` 无条件生效并在未配 `--interactive-captcha` 时打印警告。
- `has_pending_work()` 在未加载状态时先加载输出状态。
- 删除上述死代码；`README` 的 CLI 章节同步（补 `exact`、`-v`、参数范围、`rough` 的真实语义、`exact` 的权威重建副作用）。

### 验证

- 测试 208 → 212：`parse_args` 边界值（4 组非法值 + 1 组合法值）、`has_pending_work` 先加载状态（旧实现返回 True）、`--accelerate` 生效且 `setup_logging(verbose=True)` 被调用（旧实现 delay_scale=1.0 且从不调用）。4 个新测试先在回退到 HEAD 的副本上验证为红。

---

## 2026-10-08: 写盘安全（原子写、Excel 容错、单次保存、skip_zero 不再清空引文）

### 问题

1. **非原子写**：citations 输出与 profile 都是 `open(path,'w')` + `json.dump`。写到一半崩溃/Ctrl+C/磁盘满会留下半截文件；读回时 citations 输出被当成"没有任何状态"（静默 `{}` → 整库重抓），profile 则直接 `JSONDecodeError`（无捕获 → 工具此后不可用）。
2. **Excel 失败会中止整轮**：`_save_xlsx` 在 JSON 落盘**之后**、无 try 保护，且 `citation_io`/`profile_io` 用 `cite['authors']`、`pub['no']` 直接下标（缺键、控制字符、孤立代理项都会抛）。
3. **双重保存**：重试耗尽路径先 `_save_output(results)` 再 `sys.exit(1)`，`run()` 的 `finally` 又存一次；第一次保存会清空 `_mid_paper_state`，第二次于是写回"运行前旧状态"，把在飞论文本次抓到的引文清零。
4. **`skip_zero` 清空已抓引文**：`cache_status` 对 `num_citations == 0` 直接返回 `('skip_zero', None, None)`，主循环写 `citations: []`，而 `_fetch_state` 仍是旧状态 → JSON 自相矛盾（Collected=0 但 Complete=Y），且上一轮的引文列表从输出里消失。
5. **两份输出不对账**：profile 里没有的论文会被 `_save_output` 直接丢掉，无任何提示。

### 实现

- `crawler/common.py: write_json_atomic()`：临时文件 + `fsync` + `os.replace`，失败时清理临时文件。
- `scholar_citation.py: _save_output()` 用原子写；Excel 写入包 `try/except` 降级为警告；不再清空 `_mid_paper_state`（`run()` 开头已重置），因此重复保存内容一致；移除 `sys.exit(1)` 前那次冗余保存；新增"上一篇输出里有、当前 profile 里没有"的对账警告。
- `crawler/profile_io.py`：`save_json` 改原子写；`load` 遇到坏文件时备份为 `.corrupt`、打印警告并按"首次运行"继续，而不是让之后每次运行都以 parse error 终止。
- `crawler/author_fetcher.py`：profile Excel 写入失败降级为警告。
- `crawler/output_state.py`：抽出 `_read_output_json()`，解析失败时备份为 `.corrupt` 并**明确告知**"全部论文按缺失处理"，不再静默返回 `{}`。
- `scholar_citation.py: cache_status()` 对 `skip_zero` 仍返回已缓存状态，主循环据此保留引文并打印 `keeping N cached`。

### 验证

- 测试 203 → 208，5 个新测试全部先在回退到 HEAD 的副本上验证为红：原子写失败后旧文件完好且无残留 `.tmp`、Excel 失败仍写出 JSON、重复保存保留在飞引文（旧实现写出 `[]`）、坏输出备份 + 警告、`skip_zero` 保留 3 条缓存（旧实现输出 `0 collected citation records`）。

---

## 2026-10-08: 让续抓真正续得上（并对齐计数口径）

### 问题

文档承诺的续抓通道实际全部退化，且通道一旦启用就会静默丢引文：

1. **in-page skip 差一位**：`fetch_session._run_once` 先 `_start_index += 1` 再解析该行；解析抛异常时这一行"被消费但没保存"，而重试的页对齐 + in-page skip 依据 `_start_index`，于是那一行被静默跳过。
2. **year 逐年 `seen_total` 重复计数**：年扫描在续抓时用缓存播种 batch，于是返回行里"已缓存"的部分被计为 dedup，而 `seen_total = cached_total + dedup` 又把它们加了一遍 → 短缺年份可被判 complete。
3. **`partial_year_start` 从不落盘**：`_resolve_refresh_strategy` 把它硬编码为 `{}`；`PaperFetchState` 也没有该字段，即使快照里有也会在 `to_dict()` 时被丢掉 → 中断的年份下轮从第 0 条重走整年。
4. **direct 续抓偏移永不前进**：`direct_next_index` 只在入口读一次，`save_progress` 从不按 batch 前进 → 同一次运行的整篇重试也从页首重抓。
5. **同 run 已完成年份没传给内层上下文**：`_fetch_by_year` 用 `self._completed_year_segments` 播种内层 ctx，而 `_fetch_citations_with_progress` 只把它写进外层 ctx → 整篇重试会重走已完成的年份。

### 实现

- `crawler/fetch_session.py`：解析失败时回退 `_start_index`（该行必须被重读），append 之后的失败不回退（该行已保存，重试应跳过）。
- `crawler/citation_fetch.py`：
  - 作废的逐年 `seen_total = cached_total + dedup` 改为"该年桶里的去重行数"，dedup 仅作日志/诊断；
  - `save_progress` 在 direct 模式下按 `batch.start_index` 前进 `direct_next_index`，并把 materialize 结果写回 `fresh_citations`（返回给主循环的就是最终列表，而不是本次扫描的后半段）；
  - 快照新增 `partial_year_start`（取内层 ctx 的实时值）；
  - `direct_materialized_citations` 增加 `authoritative=is_year_mode`：year 模式已按年自行决定 replace/merge，其列表是终态；direct 模式在"续抓或结果比缓存小"时按 identity 合并，保住已缓存的头部。
- `crawler/output_state.py`：`PaperFetchState` 新增 `partial_year_start`（`{year: offset}`、只保留 offset>0、JSON 友好、向后兼容缺失）。
- `scholar_citation.py`：
  - `_resolve_refresh_strategy` 从 `PaperFetchState`（或缓存 dict）读回 `partial_year_start`；
  - `_fetch_citations_with_progress` 把 `completed_years_in_current_run` 同步到 `self._completed_year_segments`（内层 ctx 的播种来源）；
  - `_fetch_by_year` 的 save 包装器把内层 `partial_year_start` 暴露为 `_live_partial_year_start`；
  - `_materialize_citation_cache` 增加 `authoritative` 开关（year 模式豁免"变小即合并"）。

### 有意不做的事

不把 `completed_years` 跨运行读回：年份循环的"本 run 已完成"判断发生在 probe 比较**之前**，跨运行保留会让某个年份即使 probe 说它变多了也被跳过。逐年 offset 只在"该年本身不完整"时存在，因此安全；"已完成年份"始终由逐年 probe 判定。

### 验证

- 测试 197 → 203。新增/改写：`test_cursor_steps_back_when_an_item_cannot_be_extracted`（回退到旧实现验证为红：`3 != 2`）、`test_resolve_refresh_strategy_restores_partial_year_start`、`test_resolve_refresh_strategy_defaults_partial_year_start_to_empty`、`test_partial_year_start_roundtrips_and_normalizes`、`test_interrupted_year_persists_its_resume_offset`、`test_direct_resume_state_advances_after_a_full_page`、`test_direct_resume_merges_the_cached_prefix`、`test_completed_years_skip_that_year_in_the_same_run`；`test_save_progress_wrapper_syncs_inner_ctx_dedup_to_fetcher` 的 `seen_total` 断言按新口径更正（1，而不是 2）。
- 四个关键新测试先在回退到 HEAD 的副本上验证为红（`{} != {2025: 10}`、`0 != 10`、后缀丢前缀等），再转绿。
- 真实数据回归：247 篇状态分布不变（complete 193 / partial 11 / skip_zero 43），无一篇带 `partial_year_start` → 新字段对存量数据零影响。

---

## 2026-10-08: PageVisit 加上退出条件，并接上换代理提示

### 问题

`PageVisit.fetch()` 的 docstring 写着"选项用尽后重新抛出原异常"，实现里却只有 `return` 与 `continue`：冷却分支还把 `retries`/`captcha_attempted` 重置，于是页面级失败会以"2 次快速重试 + 每次 5-10 分钟冷却"永久空转。后果：

- 上层的 `MAX_RETRIES` 放弃分支（`scholar_citation.py`）永远不可达；
- `page_visit.py` 头部与 `__init__` docstring 声称处理"proxy-switch prompts (non-interactive mode)"，但 `wait_proxy_switch_fn` 全仓库只在探测失败路径被调用，引文页从不提示换代理；
- README 承诺的"非交互模式最多等 24 小时"对引文页不成立。

同一族的无人值守问题：

- `try_interactive_captcha()` 没有 `prompt_first_curl()` 那样的 `isatty()` 守卫，`--interactive-captcha` 在管道/重定向 stdin 下会走进 `_read_multiline_input()`；
- `_read_multiline_input()` 的 `sys.stdin.fileno()` 在 `try` 之外，非真实 fd（StringIO/已关闭）会直接抛异常，从 `page_visit` 的 `except` 分支里冒出，终止整轮；
- `wait_proxy_switch()` 在 stdin 已 EOF 时 `select()` 恒为可读、`readline()` 恒返回空串，会 100% CPU 空转满 24 小时。

### 实现

- `crawler/page_visit.py`：新增 `cooldowns`/`max_cooldowns=3`；超过后先调用 `ctx.wait_proxy_switch_fn()`（返回 True 则重置计数继续），否则重新抛出原异常，交给上层的重试预算。交互模式捕获到验证码仍优先走粘贴 cURL 路径。
- `crawler/interactive.py`：
  - `try_interactive_captcha()` 增加 `sys.stdin.isatty()` 守卫，非终端时打印说明并返回 False（退回自动等待）；
  - `_read_multiline_input()` 把 `fileno()` 纳入 `try`，拿不到真实 fd 时返回 `[]`；
  - `wait_proxy_switch()` 把 `readline()` 返回空串识别为 stdin 已关闭，立即返回 False 而不是空转到超时。

### 验证

- 测试 186 → 195，新增 `tests/test_page_visit.py`（此前 `PageVisit` 零测试覆盖）：瞬时错误重试后成功、无换代理回调时 3 次冷却后抛错、确认换代理后继续并在下一次成功、换代理超时抛出原异常、交互式解题后立即重试、KeyboardInterrupt 直接传播、非 TTY 跳过粘贴提示、无 fd 返回空、stdin 关闭时立即返回。
- 计数按真实节奏钉住（每轮冷却 = 2 次快速重试 + 触发冷却的那次，共 12 次调用后才提示换代理），避免测试把循环结构写错。

---

## 2026-10-08: 修复 stall 计数从未落盘（"重复结果就停止重试"实际不生效）

### 问题

`stalled` 状态在生产中从未出现：247 篇输出里 `stall_signature` 全为空、76 个 run 日志里 `stalled` 0 次，`Mirror-Generative`(0/49) 每轮仍被计划 `+49 needed`。原因：抓取成功后计数记在 `_paper_states` 上（内存正确），但收尾 `_save_output()` 的 `_freshest_fetch_state()` 优先采用 in-run 快照，而 `save_progress()` 写的快照里没有 stall 字段（写快照时计数还没产生），`PaperFetchState.to_dict()` 于是把刚记下的 `stall_signature/stall_count` 清零。

原有回归测试 `test_two_identical_outcomes_stall_the_paper_across_runs` 是绿的，因为它 patch 了 `_load_citation_cache`、从不填充 `_mid_paper_state`，于是走了"没有快照"的回退分支 —— 恰好绕开生产必走的分支。

### 实现

- `scholar_citation.py: _save_output()._freshest_fetch_state()`：当数据源是 in-run 快照时，从 `_paper_states[title]`（抓取后状态）搬运 `stall_signature`/`stall_count`；数据源本来就是 `_paper_states` 时行为不变。

### 验证

- 测试 185 → 186：`test_save_output_persists_stall_counters_alongside_in_run_snapshot` —— 显式提供生产路径的 in-run 快照（带 `fetch_strategy`、无 stall 字段），断言落盘后计数为 2 且 `is_stalled()` 为真，并顺带钉住签名跨写盘/读回不漂移。
- 该测试先在本机副本上回退 `scholar_citation.py` 验证为红（`None != 'year:11/11=1[2026:4/5]'`），再转绿。
- `_work_notes.zh.md` 的 2026-10-04 节已加更正标注，避免继续误以为 `inherit_stall_tracking()` 已经解决。

---

## 2026-10-08: 探测失败必须清空上一篇论文的直方图

### 问题

`probe_citation_start_year()` 的复位语句写在"页面取回成功之后"，异常路径（3 次尝试全部失败）直接 `return None` 而不复位。`scholar_citation.py` 又把 `session_ctx.probed_year_counts` **无条件**写进每篇论文的 fetch context —— 于是论文 A 探测成功后论文 B 探测全败，B 会拿 A 的直方图做 `prev_seen >= live_count` 判定：整年被误跳（永不抓）或被误判完整，并把错误的 `histogram_count` 写进持久化诊断。

### 实现

- `crawler/scholarly_session.py: probe_citation_start_year()`：把 `ctx.probed_year_counts = None` / `probed_year_count_complete = False` 移到 `while True` 之前，覆盖包括 `return None` 在内的所有出口。

### 验证

- 测试 184 → 185：`test_probe_failure_clears_previous_paper_histogram` —— 先用直方图 DOM 探测成功（`{2021: 7}`、complete=True），再让 3 次尝试全部抛错，断言上下文被清空。

---

## 2026-10-08: 抓取结果不得删除它没有返回的数据（空页/截断页安全）

### 问题

一次抓取的返回值被当作"权威重建"，但它可能只是被拦截或截断：

- year 模式某年页面返回 0 行（HTTP 200、无异常、被 consent/拦截）时，`fresh_year_buckets[year] = []` 会用空桶替换该年缓存，**删掉该年已抓到的引文**；并且该年被记入 `completed_year_segments`（本 run 不再重试）。叠加 stall 检测后损失会永久化。
- 同一年从第 0 页全量重扫时 batch 是空的（只有 `start_index > 0` 才用缓存播种），所以一次截断的响应返回的行数少于缓存时，替换同样会删数据。
- direct 模式同构：`_materialize_citation_cache(complete=True)` 直接返回 fresh，只要 fetch 正常结束就把缓存里没被再次返回的引文丢掉。
- `no_probe_data_skip` 分支不看 probe 是否有逐年计数：探测彻底失败（DOM 失效导致回退路径不写 `probed_year_counts`）时，所有"缓存里有引文"的年份都被当作"不在直方图里"跳过，新引文永远抓不到，而日志显示正常完成。该分支也不看 `--fetch-mode`。

### 实现

- `crawler/citation_fetch.py`（year 循环）：
  - `empty_page`：不再触碰该年桶（缓存引文原地保留），不写入 `completed_year_segments`/`partial_year_start`，`cached_total`/`seen_total` 按保留后的条数记录 → 该年保持不完整、下轮重试。
  - 返回条数 < 缓存条数且非 `force_year_rebuild`：按 identity 合并（缓存行 + 新行），并打印 `keeping the cached rows (N total)`。`--fetch-mode exact` 的"权威重建"语义保留。
- `scholar_citation.py: _materialize_citation_cache()`：`complete=True` 仅在 `len(fresh) >= len(old)` 时整表替换，否则退化为按 identity 合并 —— direct 模式的同构保护。
- `crawler/citation_fetch.py`：`no_probe_data_skip` 增加 `histogram_authoritative` 门（probe 确实给出了逐年计数才允许据此跳过）；否则打印 `no histogram probe — an absent year is not evidence of completeness` 并正常抓取该年。

### 验证

- 测试 180 → 184：新增 `test_empty_page_keeps_cached_year_citations`、`test_truncated_year_scan_keeps_cached_rows`、`test_materialize_citation_cache_merges_when_complete_fetch_is_smaller`、`test_materialize_citation_cache_replaces_when_complete_fetch_is_not_smaller`；两个锁定旧行为的测试改名并拆分（`test_years_absent_from_an_authoritative_histogram_are_skipped` + `test_years_without_any_histogram_are_fetched_when_cache_exists`）。
- 新测试先按当前实现复现"空页删引文"（`[A,B] → []`）与"截断即删行"，确认红后再改实现。

---

## 2026-10-08: 启动健壮性：NO_PROXY 规范化 + 补丁生效自检

### 问题

1. `NO_PROXY` 含带方括号的 IPv6 字面量（macOS / 代理工具常见，如 `[::1]`）时 `import scholarly` 直接崩：scholarly 在构造 Navigator 单例时创建 `httpx.Client`，httpx 0.27.2 把 NO_PROXY 每项转成 URLPattern，`[::1]` 生成 `all://*[::1]` → `httpx.InvalidURL: Invalid port: ':1]'`。程序在拿到控制权之前退出，报错完全不指向根因。
2. 12 个 scholarly 补丁点没有任何生效校验：上游改名/改签名时不报错，只会静默失去浏览器头、限速等待或分页解析。已有活样本：`scholarly._citedby_long` 补丁从未被执行。

### 实现

- `crawler/common.py: sanitize_no_proxy()`：把 `NO_PROXY`/`no_proxy` 中的 `[IPv6]` 规范化为裸 `::1`（端口后缀丢弃——httpx 无法表达 IPv6+port，"该主机全部端口绕过代理"是安全方向）。幂等。
- `crawler/__init__.py` 在任何 `crawler.*` 子模块导入时执行一次；`scholar_citation.py` 在 `from scholarly import ...` **之前**显式调用（主入口先导入 scholarly，包初始化来不及生效）。
- `setup_proxy()` 额外回显最终生效的 `no_proxy`，便于确认规范化结果。
- `crawler/scholarly_session.py: assert_scholarly_patches_active()`：`patch_scholarly()` 结束时校验 9 个 hook（`_max_retries=1`、`_TIMEOUT=30`、`_get_page`、`_new_session`、`pm1/pm2._handle_captcha2`、`_SearchScholarIterator.__next__`/`_load_url`、`PublicationParser._citation_pub`），任一不符立刻 `RuntimeError`，提示 scholarly 版本不兼容。
- 移除不可达的 `scholarly._citedby_long` 补丁与 SessionContext 的 `current_year_segment`/`completed_year_segments`：scholarly 仅在对象带 `bib` 键时才走 `_citedby_long`，而 direct 的 citedby stub 没有该键，year 模式直接构造 `_SearchScholarIterator`；年份分段状态实际由 `citation_fetch.YearFetchSession` 持有。

### 验证

- 测试 174 → 180。新增 6 个：规范化与幂等、`httpx.Client` 在 `[::1]` 下构造成功（回归）、自检报错信息、`patch_scholarly` 全 hook 校验、`_set_retries` 失效时启动即报错。
- 本机 `NO_PROXY=localhost,127.0.0.1,::1,[::1]` 下：改动前 `python scholar_citation.py` 启动即崩、2 个测试报错；改动后同环境 180 个测试全过，`import crawler / scholarly / scholar_citation` 正常。

---

## 2026-10-04: 连续两次结果相同即停止重试（stall 检测）

### 问题

有一类论文**重试永远不会改变结果**：Scholar 自己的引用列表返回的条数少于它自己标的 "Cited by N"。例如 `Mirror-Generative`（0/49，已在浏览器确认是 Google 侧空页）、`PRIMT`(31/32)、`Getting more from less`(16/17)。在本次改动前，它们每轮都会重跑一次（0 行的那种白跑一次请求，少 1 条的那种白走整张列表），并长期占在 Fetch plan 里。

### 规则（用户定）

**连续两次得到相同结果，就在当前状态下不再重试**；"当前状态"指抓取结果的签名未变——Scholar 计数一变签名就变，自动恢复重试。

### 实现

- **签名**（`crawler/citation_cache.py: fetch_outcome_signature()`）：direct 为 `direct:{seen}/{scholar_total}`；year 为 `year:{Σseen}/{Σhist}={缺口}[{短年:seen/hist}]`（必须含短年，否则"填平 A 年、B 年仍缺"会被当成没变化）。
- **状态**（`crawler/output_state.py`）：新增持久化字段 `stall_signature` / `stall_count`；`record_fetch_outcome()` 在抓取正常返回后更新（相同 → +1，不同 → 重置 1）；`is_stalled()` = 计数达阈值且签名仍一致且无 `scholar_changed`。
- **新状态 `stalled`**：`resolve_citation_status_from_output()` 返回它（不进 need_fetch → 不发请求）；主循环打印 `-> stalled (same result N runs in a row)` 并保留已抓到的引用；运行摘要 `Stalled (skip): N`；计划末尾 `Skipping N stalled paper(s)`。
- **阈值**：`crawler/config.py: STALL_AFTER_ATTEMPTS = 2`。
- **中断不计入**：`record_fetch_outcome()` 只在抓取正常返回后调用，抛异常/被中断的尝试不算，避免"两次偶发封锁"就误停机。
- **状态重建要继承计数**：抓取成功后 `_paper_states[title]` 会被 cache 快照整体替换，快照不含 stall 字段；`inherit_stall_tracking()` 在替换处搬运，否则计数每轮从 1 重来、规则永不生效。
- **手动解锁**：`--fetch-mode force --skip N-1 --limit 1` 清状态后立即重试。

### 验证

- 测试 158 → 174；新增 16 个：签名（direct/year/含短年/无诊断）、计数与重置、阈值与 `scholar_changed`/结果变化的解除、`stalled` 状态、字段持久化、主循环跳过且保留引用、以及"连跑两轮 → 写盘 → 读回仍为 stalled"。
- 关键 4 个测试先 `git stash` 回退实现验证为红再转绿。
- 真实数据（247 篇）回归：状态分布 `complete 154 / partial 52 / skip_zero 41`，**无 stall**（已有状态没有该字段）→ 对现有抓取决策零影响；引用 9054 → 9054。

---

## 2026-10-04: 完善抓取日志（0 行页面不再静默）+ 修复"probe 年份无缓存时被丢弃"导致的漏抓

### 背景

排查 `Mirror-Generative Neural Machine Translation.` 长期 0/49 时发现：一次抓取跑完却拿到 **0 行**，日志里**什么都没有**，状态只记了 `termination_reason=iterator_exhausted`——和"这篇论文确实没有引用"完全无法区分。

两个信息丢失点：

1. **页面层**：`crawler/scholarly_session.py` 的行数统计原本是 `if page_size: print("Page items: N")`，**0 行时不打印任何东西**。而 scholarly 自身只会拦带 captcha id 的页面（`gs_captcha_ccl`/`recaptcha`/`captcha-form`/`rc-doscaptcha-body`），所以能走到解析层的 0 行页**必然不是验证码页**，其真实原因（空结果集 / 同意页 / 未识别的中间页）无从判断。
2. **落盘层**：`build_year_records()` 判断"哪些年份记录要保留"时读的是**外层** `year_ctx.probed_year_counts`，而 probe 实际写在内层 ctx（`_fetch_by_year` 自建），外层永远是 `None` → 于是"有 probe、但本次没抓到任何引用"的年份记录被**整体丢弃**。后果不只是丢日志：该年的 probe 数也从聚合 `histogram_total` 里消失，论文因此可能被判成 **complete**（例：2024 有 2/2、2026 probe=3 但页面 0 行 → 旧代码聚合只剩 2/2 → "完整"，2026 整年再也不会被重抓）。

### 修复

- **`crawler/scholarly_session.py`**
  - 新增 `citation_page_evidence(soup)`：返回 `{rows, results_container, result_banner, markers}`（markers 覆盖 captcha / consent / unusual_traffic / no_results），**永不抛异常**；
  - 新增 `format_page_evidence()` 与 `record_zero_row_citation_page()`；
  - `patched_load_url`：引用列表页出现 0 行时调用 `record_zero_row_citation_page()` → 打印 `Page items: 0 (no citation rows) [证据]` 并存入 `ctx.last_page_evidence`（过去这一行是静默的）；
  - `SessionContext` 新增字段 `last_page_evidence`。
- **`crawler/citation_fetch.py`**
  - direct 模式：拿到 0 行但 `scholar_total > 0` 时，termination 记为 **`empty_first_page`** 并打印明确说明（含 URL）；
  - year 模式：某年 probe > 0 但该年页面 0 行时，该年 termination 记为 **`empty_page`** 并打印说明；
  - `build_year_records()` 改用 `fetcher._live_probed_year_counts`（内层同步的实测 probe），必要时才回退外层 ctx —— 修掉上面第 2 条的信息（与完整性）漏洞。

### 验证

- 测试 145 → 158；新增 13 个：证据提取（满页/空页/验证码/中间页/consent/无 soup 不抛异常/格式化）、`record_zero_row_citation_page` 打日志并存证据、direct 的 `empty_first_page`（并保持"期望为 0 时不误报"）、year 的 `empty_page`、以及"probe 年份 0 行必须让论文保持 incomplete"。
- 三个 caller 侧测试 + "probe 年份被丢弃"测试都**先在旧代码上验证为红**（`git stash` 单文件回退）再转绿。
- 真实数据（247 篇）回归：`need_fetch` 仍为 52，引用 9054 → 9054，无状态翻转。

### 说明（未改行为）

本次只加**可观测性**，不改抓取/重试行为：0 行页面仍按原逻辑记为"本次无新引用"，只是现在会显式说明原因并在状态里可区分（`empty_first_page` / `empty_page`）。若要据此触发重试或换代理，属于行为变更，需另行决定。

### 后续确认：0/49 是 Google 侧问题

本次改动后，用户在浏览器直接打开 `Mirror-Generative` 的 `oi=bibs&cites=...` 链接，确认 **Scholar 自己的页面就返回空结果**（而作者页写 "Cited by 49"）。因此该篇的 0/49 既不是爬虫解析问题，也不是封锁/中间页——是 Google 侧"作者页计数 > 该 cites 链接可列出的条目"的不一致。该论文目前仍每轮重试一次（策略未改），只是日志与状态现在会明确显示为空页。

---

## 2026-10-04: 修复"被中断的抓取下次不再续传"（year 模式按年判定完整性 + 中断状态落盘）

### 问题

一次运行里某篇论文的详细引用没有抓完，下次运行这些未下载的引用不会再被续抓，且这一点体现在 Fetch plan 上（这些论文从计划里消失）。

### 根因（两条独立缺陷）

**1. year 模式用跨年聚合判定完整性，掩盖单年缺口**

`is_data_complete('year', summary)` 只比较 `seen_total >= histogram_total`（各年求和）。当某些年的 cached 超过 probe（Scholar 直方图与缓存桶天然会不一致）时，多出来的量会把另一年（真正没抓全）的缺口抵平 → 判 complete。`_plan_fetch_gap` 用同一口径算出 `needed = 0` → 被 `st != 'missing' and needed <= 0` 过滤 → 计划里"看不到"。

真实实例 `Deep matrix factorization`：2019/2020/2022–2025 各年 cached 超过 probe（合计 +21），抵平了 2021（220/222）与 2026（64/66）的缺口。

**2. 被中断的论文落盘的是"运行开始时的旧状态"，等于抹掉了"这次没抓完"**

`save_progress` 的 in-run 快照（含本次 live probe 与已抓到的引用）只存在于内存 `_mid_paper_state`；`_save_output` 只写 `_paper_states`（被中断的论文不会更新），写完还把 `_mid_paper_state` 清空。于是中断时：本次探到的缺口丢失、已抓到的引用丢失，论文按旧状态（seen ≥ 旧 target）落盘为 complete → 下次不再抓。

真实实例：2026-09-15 那次运行，第 21 篇 `Rethinking document-level NMT` 正在抓 2026 年（probe=5 / cached=4）时被打断，之后一直显示完整——那次只是靠残留的 `scholar_changed` 才被后来的运行救回来。

### 修复

- **`crawler/citation_cache.py`**：新增纯函数 `iter_year_records` / `year_record_gap` / `year_records_gap` / `year_records_shortfall_years` / `year_records_data_complete`（按年判定：每年 `seen_total >= histogram_count`，且仍要求聚合口径成立）。
- **`crawler/output_state.py`**：`PaperFetchState.is_complete()` 的 year 分支改用 `year_records_data_complete()`；`completeness_diag()` 追加 `; short years: 2026(4/5)`；新增 `year_shortfall_summary()`。
- **`crawler/citation_fetch.py`**：`_compute_data_complete()` 的 year 分支使用同一按年规则，落盘的 `complete_fetch_attempt` 不再与 `is_complete()` 自相矛盾。
- **`scholar_citation.py`**：
  - `_plan_fetch_gap()` year 分支改为"各年缺口之和"，并返回 `short_years` 供展示；Fetch plan 增加 `[short years: ...]` 注记
  - 计划里被过滤（无缺口）但**仍会处理**的论文单独汇总一行 `Also rechecking N paper(s) ...`，不再无声消失
  - `_save_output()` 优先使用本次运行的 in-run 快照（含已抓到的引用）；但仅当快照自带 `fetch_strategy` 时才允许覆盖旧状态——direct 模式中途 save 的快照还没有 `fetch_strategy`/`direct_fetch_diagnostics`，覆盖会把论文错判进 year 规则并报 complete（已加回归测试）
  - `run()` 起始处重置 `_mid_paper_state`
- `_complete_fetch_attempt` 改为三态（`None` = 未知/遗留），`from_dict` 不再把"键缺失"压成 `False`。

### 验证

- 测试 119 → 145；新增 8 个回归测试，每个都先在旧代码上复现失败再修复：聚合掩盖单年缺口 → partial；plan 缺口按年求和；中断论文落盘保留 live probe 与部分引用；重载后 partial 且计划显示 `2026(4/5)`；write 侧 cfa 与 `is_complete()` 一致；direct 中途快照不得覆盖旧状态；纯函数边界（空/字典形式/缺失字段）。
- 真实数据（247 篇）零影响：新旧规则下 `need_fetch` 均为 52 篇（当前数据中不存在"已落盘的单年缺口"）；`_save_output` 往返稳定（need_fetch 52→52，引用 9054→9054，无状态翻转）。
- 顺带撤回一个误判：先前怀疑的"plan 与 status 口径不一致"是验证脚本未复现 `cache_status` 的原地修改所致；逐条比对 2026-09-22 那次运行，计划中 15 篇全部被真正抓取。

### 影响面（重要）

本修复使**今后**中断的抓取能被续抓；对**已经**卡住的历史论文（如 `Academic paper recommendation` 54/55；`complete_fetch_attempt=False` 的 65 篇）不会自动重抓——它们的已落盘状态里没有可观测的单年缺口（差额来自 `scholar_total − histogram_total`，即 Scholar 两套计数的不一致；见 `_work_notes.zh.md` 对该差额含义的更正），若强行按 cfa 重抓会白跑 64 篇。如需清理，宜另做一次针对性补抓。

---

## 2026-08-13: 每次粘贴 cURL 时联动更新整套浏览器指纹（修复 Edge/Chrome 版本矛盾）

### 问题

用户粘贴了另一台电脑（Edge 151）的 cookie，但请求里浏览器指纹仍是硬编码的 Chrome 145：

- `_CURL_HEADER_ALLOWLIST` 故意排除了 `user-agent` / `sec-ch-ua` / `sec-ch-ua-full-version-list`（原注释：三者"必须保持彼此同步"），导致这三项永远不会从 curl 里更新
- 结果：Edge 151 签发的 cookie + Chrome 145 的 UA/sec-ch-ua → 指纹自相矛盾，属于风控可识别异常
- 日志证据：最新运行 `16:19` 注入新 cookie 后下一条请求仍立即 "Cannot Fetch" → **当前代理 IP 已被 Scholar 按 IP 级累计封锁**，cookie 换多少次都救不了当前 IP

### 修复

`crawler/scholarly_session.py`：
- 新增 `_BROWSER_IDENTITY_HEADERS`（user-agent / sec-ch-ua / sec-ch-ua-full-version-list），三者加入 `_CURL_HEADER_ALLOWLIST`
- 新增 `complete_browser_fingerprint()`：三者**全有或全无**整体采用 + UA↔sec-ch-ua 主版本一致性校验；不完整或版本矛盾时整组丢弃，回退到硬编码默认指纹，绝不产生部分覆盖的矛盾指纹

`crawler/interactive.py`：`inject_cookies_from_curl()` 在应用 header 前调用 `complete_browser_fingerprint()`。

启动自动加载（`curl.txt`）、交互式粘贴、403 重建 session（`_full_session_setup`）三条路径均采用最新指纹。

### 验证

- 新增 3 个测试（完整采用 / 部分缺失回退 / 版本矛盾回退），全量 122 个测试通过
- 用真实 `output/curl.txt` 模拟注入：user-agent → Edge 151、sec-ch-ua → Microsoft Edge v=151、full-version-list → 151.0.4129.72、sec-ch-ua-arch → x86、platform-version → 15.7.9，与 cookie 的浏览器完全一致

### 附注

当前 `output/curl.txt` 仍是完整登录态（SID / __Secure-*PSID / HSID / SSID / APISID / SAPISID / SIDCC 等 15 个账号认证 cookie），用户想用的"未登录" cookie 未生效。

---

## 2026-08-12: scholarly 超时从 5s 提升到 30s（修复 "Cannot Fetch"）

### 根因

用户报告"又不行了"。排查发现 httpx + cookies + headers 全部正常（三个端点 200），但爬虫实际运行时 profile 页也有 "Cannot Fetch from Google Scholar" 错误。

根因：**scholarly 的 `_TIMEOUT` 默认值 5 秒**，通过代理访问 Scholar 时偶发超过 5 秒即触发 TimeoutException → scholarly 内部 timeout 递增重试（5→10→15）→ 最终 `MaxTriesExceededException`。之前的 curl_cffi 429 问题叠加这个 5s timeout，导致一直以为是 TLS 指纹的锅——实际 curl_cffi 换了 httpx 后，429 没了但 5s timeout 还在。

### 修复

`crawler/scholarly_session.py` `patch_scholarly()` 中 `nav._TIMEOUT = 30`（直接设置属性，不用 `set_timeout` 方法以兼容测试 mock）。

### 验证（真实运行）

新运行（`_TIMEOUT=30`）vs 旧运行（`_TIMEOUT=5`）：

| | 旧（5s） | 新（30s） |
|---|---|---|
| Profile 页 1 | ✅ 200 | ✅ 200 |
| Profile 页 2 | ❌ "Cannot Fetch" | ✅ 200 |
| Profile 页 3 | ❌ "Cannot Fetch" | ✅ 200 |
| 引用页 probe | 未到达 | ✅ histogram 完整 |
| 年份抓取 | 未到达 | ✅ 采集到实际引用 |

完整 profile 3 页翻页 + 引用页 probe + 年份抓取全部成功，真正采集到了引用数据。

### 为什么之前没发现

之前 curl_cffi 429 时日志也报 "Cannot Fetch"，但那个是 curl_cffi 的 429 被 scholarly 的 403 处理路径吞没 + PageVisit retry 后最终 MaxTries。两个问题（curl_cffi 429 + scholarly 5s timeout）叠加，换了 httpx 后还剩 timeout 问题。这次对照实验（直接 httpx 200 vs 爬虫失败）精准定位了残余的 timeout。

---

## 2026-08-11: 交互式 cookie 粘贴失败重试

### 问题

用户在粘贴 cURL 时可能误操作（复制了错误的请求，如非 Scholar 资源或缺少 cookie 头）。此前 `prompt_first_curl` / `try_interactive_captcha` 在检测不到 cookies 时直接跳过，导致 cookies 注入失败、后续请求被 Scholar 拦截，用户只能重启程序。

### 修复（`crawler/interactive.py`）

- 新增共享辅助函数 `_inject_with_cookie_retry(inject_fn, skip_message, retry_message)`：循环读取粘贴内容，直到检测到 cookies（`inject_fn` 返回 > 0）或用户按 Enter 跳过
- `prompt_first_curl` / `try_interactive_captcha` 重构为调用该辅助函数，不再单次读取即放弃
- 重试提示语明确说明可能复制了错误的请求，引导用户从 DevTools 重新复制

### 验证

- 场景 1（误操作→重试成功）：第一次粘贴无 cookies → 提示重试 → 第二次粘贴有 cookies → 注入成功，读取 2 次
- 场景 2（用户跳过）：按 Enter → 立即返回 False，读取 1 次
- 119 个测试全部通过

---

## 2026-08-11: HTTP 客户端从 curl_cffi 改为 httpx（解决引用页 429）

### 根因：curl_cffi 被 Scholar 的 `/scholar?cites=` 端点识别

用户澄清浏览器和命令行走同一个 7890 代理后，之前的"代理 IP 限流"结论被推翻。通过对照实验彻底定位：

| 客户端 | profile 页 `/citations` | 引用页 `/scholar?cites=` |
|--------|------------------------|------------------------|
| 标准 curl (libcurl) | ✅ 200 | ✅ 200 |
| **httpx 0.27.2** (scholarly 原生) | ✅ 200 | ✅ **200** |
| **curl_cffi** (所有指纹: chrome110/124/131/145/edge101/safari) | ✅ 200 | ❌ **429/超时** |
| 浏览器 Edge 150 | ✅ | ✅ |

**同一代理（185.94.29.86）、同一 header、同一 cookies**，唯一差异是 HTTP 客户端库。Scholar 的引用搜索端点有更严格的反爬检测，能识别出 curl_cffi 的 TLS/HTTP2 指纹与真实浏览器/标准库的差异——而 profile 端点不查。

**关键发现**：之前投入的 chrome145/conda-forge/sec-fetch-site 修复都是对的（profile 页 200 证明链路正确），但 curl_cffi 本身是瓶颈——任何 impersonation 目标都无法通过引用端点检测。

### 修复：保留 scholarly 原生 httpx，移除 curl_cffi

`crawler/scholarly_session.py`：
- `_make_http2_session()` 从 `curl_cffi.Session(impersonate=chrome145)` 改为 `httpx.Client(http2=True, follow_redirects=True)`
- 移除 `_IMPERSONATE_TARGET`，`_BROWSER_HEADERS` 保留（注入到 httpx session）
- 移除 curl_cffi 依赖（requirements.txt 删除 `curl_cffi==0.15.0`）
- `_CURL_HEADER_ALLOWLIST` 注释更新

### 验证（真实运行）

`./run.sh --author HF3-E9kAAAAJ --limit 1 --fetch-mode force`：
- Profile 页 200，cookies 注入 2 个
- **引用页探测成功**：`histogram incomplete (hist_total=1340, scholar_total=1347)`
- **年份直方图完整读取**：`2018:37, 2019:107, ..., 2026:55`
- **2017 年抓取成功**：`Year 2017 done: 3 new in year`（采集到 3 条真实引用）
- 逐年份继续抓取正常

**对比之前 curl_cffi**：同样 URL 直接 429，引用页探测、年份抓取全部失败。

### 环境说明

curl_cffi 0.14.0（pip）/ 0.15.0（conda-forge）均已验证在引用端点上失败。httpx 0.27.2（scholarly 原生，conda-forge）成功。scholarly 依赖链中 httpx 本来就存在，无需新增依赖。

---

## 2026-08-11: Fetch plan 过滤无缺口论文 + 下载问题根因定位（代理 IP 限流）

### Fetch plan 不再输出 cached==target 的无更新论文

**问题**：Fetch plan 列出了大量 `cached=N, target=N`（无缺口）的论文，看起来"没有更新需求"却出现在列表中。

**根因**：部分论文 `cached == scholar_total` 且 `is_complete() == True`，但 `scholar_changed` 标志残留（上次运行引用数变化时标记，未随 fetch 完成清除），导致 `need_fetch()` 返回 True → 进入抓取计划。这些论文数据实际完整，无真实缺口。

**修复**（`scholar_citation.py`）：
- 新增 `_plan_fetch_gap(strategy, cached, scholar_total, cached_count)`：基于 diagnostics 计算真实缺口 `needed = max(0, target - seen)`（year: histogram_total - seen_total；direct: scholar_total - seen_total），无 diagnostics 时回退到 `scholar_total - len(citations)`
- Fetch plan 循环跳过 `needed <= 0` 的论文（非 missing），只显示真正需要获取新数据的论文
- 显示格式增强：`cached=X, seen=Y, target=Z, +N needed`，`missing` 显示 `target=N (first fetch)`

**效果**：75 篇需抓取论文中，52 篇有真实缺口（显示），23 篇无缺口（过滤）。此前 5 篇 cached==target 的论文（Adaptive NNMT 139/139、Question translation 63/63 等）全部正确过滤。

### 下载问题根因定位：代理 IP 被 Scholar 限流（429）

**问题**：换 curl_cffi 0.15.0（conda-forge，chrome145）后仍无法下载 citations。

**排查过程**（运行真实爬虫测试）：
1. Profile 页面正常（HTTP 200，含 "Shujian Huang (黄书剑)"）→ **TLS/headers/cookies 全部正确**
2. Citations 页面 HTTP 429（`unusual traffic`）→ **IP 级限流**
3. 出口 IP 对比：代理 185.94.29.86（海外）vs 直连 202.119.41.110（南京）
4. 直连 Google 超时（被墙），必须走代理

**结论**：下载失败的根因**不是** TLS/cookies/headers（都已对齐 Chrome 145），而是**代理出口 IP 185.94.29.86 被 Scholar 限流**。用户浏览器能访问是因为浏览器走了不同的代理节点（不同出口 IP）。**解决方案：在代理工具（Clash 等）中切换节点，更换出口 IP**。

---

## 2026-08-11: TLS 指纹对齐 chrome145（conda-forge 0.15.0）+ sec-fetch-site 修复 + Fetch plan + 环境 conda 化

### 根因排查：curl_cffi 版本与 TLS 指纹不匹配

用户报告「浏览器可以访问，但 crawler 仍被 block」。深入排查发现的问题：

1. **pip 版 curl_cffi 0.15.0/0.16.0 在 macOS arm64 上损坏**：`import curl_cffi` 即崩溃（0.15.0 报 `_CFRelease` 符号缺失，0.16.0 报 `_CFArrayAppendValue` 符号缺失）。这是 PyPI wheel 编译时未链接 CoreFoundation 框架。
2. **pip 0.14.0 不支持 `chrome145`**：降级到 0.14.0 后实测 `chrome145` 抛 `ImpersonateError`，TLS 指纹回退到无伪装状态 → Google 在 TLS 层识别出爬虫。pip 0.14.0 支持的最高 Chrome 目标为 `chrome131`。
3. **Cookie 注入后 `sec-fetch-site` 不一致**：从浏览器粘贴 cURL 注入 cookie 后，`sec-fetch-site` 仍为 `'none'`（跨站导航），但 cookie 来自已在 Scholar 页面上的浏览器（应发 `same-origin`）。"有 session cookie" + "声称跨站访问" = 自相矛盾，触发反爬检测。

### 关键发现：conda-forge 版 curl-cffi 0.15.0 完全可用

**初版方案误以为 conda-forge 的 0.15.0 与 pip 版同样损坏，将 TLS 目标降为 chrome131。实测发现 conda-forge 用自己的编译链正确链接了 CoreFoundation，`import` 正常且支持 `chrome145`**（0.15.0 最高目标）。因此最终方案：

- 用 `conda install -n scholar curl-cffi=0.15.0 -c conda-forge` 安装（弃用 pip 0.14.0）
- `_IMPERSONATE_TARGET` 保持 `chrome145`，`_BROWSER_HEADERS` 对齐 Chrome 145

### 修改

- **`crawler/scholarly_session.py`**：
  - `_IMPERSONATE_TARGET` 最终为 `chrome145`（与 conda-forge 0.15.0 匹配）
  - `_BROWSER_HEADERS` 对齐 Chrome 145（user-agent、sec-ch-ua、sec-ch-ua-full-version-list、sec-ch-ua-platform-version）
  - `_full_session_setup()` 增加 `if ctx.injected_cookies:` 时覆盖 `sec-fetch-site: same-origin`
  - 代码注释记录 pip/conda-forge 版本差异
- **`crawler/interactive.py`**：`inject_cookies_from_curl()` cookie 注入成功后设置 `sec-fetch-site: same-origin`
- **`requirements.txt`**：`curl_cffi==0.15.0`（附注释：macOS arm64 必须用 conda-forge 版）

### 新增：Fetch plan 预检清单

- **`scholar_citation.py`** `run()` 汇总统计后新增 Fetch plan 段落：逐篇列出论文、策略（YEAR/DIRECT）、已缓存数、目标引用数、缺口（+N needed）、Scholar 计数变化（old→new）。仅在有需要抓取的论文时显示。

### 环境 conda 化

按用户要求，scholar 环境中 requirements.txt 依赖从 pip 版转为 conda-forge 版：

| 包 | 之前 | 现在 |
|----|------|------|
| scholarly | pip 1.7.11 | conda-forge 1.7.11 |
| openpyxl | pip 3.1.5 | conda-forge 3.1.5 |
| httpx | conda 0.28.1 | **conda-forge 0.27.2**（对齐 requirements.txt）|
| requests | pip 2.32.5 | conda-forge 2.34.2 |
| selenium | pip 4.41.0 | conda-forge 4.46.0 |
| free-proxy | pip 1.1.3 | conda-forge 1.2.2 |
| curl-cffi | pip 0.14.0 | **conda-forge 0.15.0**（chrome145）|

**踩坑**：pip 卸载后直接 `conda install` 会报 "already installed" 但实际文件缺失（pip 删除了 site-packages 文件，conda 只更新了 metadata）。修复方法：`conda remove --force` 清理不一致的 metadata 后再 `conda install`。涉及的三个包（requests、selenium、free-proxy）均按此流程处理。

### 其他清理

- 删除根目录残留的过期 `curl.txt`（74 字节，内含假 cookie `SID=abc`）。代码只读 `output/curl.txt`，不会误读，但该文件易造成混淆。

---

## 2026-07-05: 结构化日志 + 配置集中化 + 项目规范化

- **`crawler/log_utils.py` 新增**：`setup_logging(verbose, log_file)` 配置 console + file handler，支持日志级别过滤。`--verbose` / `-v` 参数开启 DEBUG 级别输出（走 stderr，不干扰 stdout 通过 TeeStream 写入日志文件）。新增 `get_logger()` 工具函数。现有 `print()` 调用全部保留，通过 TeeStream 继续写入日志文件；新增代码使用 `logger.info()` / `logger.debug()` / `logger.warning()` / `logger.error()`。
- **`crawler/config.py` 新增**：集中管理所有可调优参数（延迟、阈值、路径），提供单一配置入口。`crawler/common.py` 中的常量已迁移至此并保持向后兼容 re-export，现有代码无需修改。
- **`run.sh` 新增**：便捷入口，自动检测 conda 环境。
- **`.gitignore` 修正**：移除 `CLAUDE.md`（纳入版本控制），`.claude/` 目录已足够保护敏感配置。
- **CLAUDE.md 更新**：新增模块文档、`-v` 示例、`run.sh` 用法；依赖图更新。

## 2026-06-16: captcha 计数修正 + year_records 保存

- **captcha 计数修正**：`inject_cookies_from_curl` 在每次注入 cookie 时都会递增 `captcha_solved_count`，但该函数不仅在 captcha 恢复时被调用，也在程序启动加载 `curl.txt` 和首次 curl 提示时被调用。修复：将计数器递增从 `inject_cookies_from_curl`（`crawler/interactive.py`）移至 `_try_interactive_captcha`（`scholar_citation.py`），只在 captcha 成功解决后才递增。同时移除 `inject_cookies_from_curl` 的 `captcha_solved_count_ref` 参数和日志中的 `Captcha solves: N` 输出。
- **exact 模式 `force_year_rebuild`**：`force_year_rebuild = (self.fetch_mode == 'exact')`。在 exact 模式下，重新抓取的年份完全替换旧缓存数据，而非与旧数据合并。防止旧引用超过 probe 数量后持续存在——例如上次多抓了 3 条引用（seen > probe），normal mode 会保留它们，但 exact mode 会丢弃，以 probe 为准。
- **`save_progress` 补充 `year_records` 字段**：进度保存时写入 `year_records`（`year_records_to_save`），确保断点续传时 year_records 数据不丢失。

## 2026-06-05: CSS 选择器 `class_` 精确匹配修正

- **`class_='gs_r gs_or'` → `soup.select('div.gs_r.gs_or')`**：BeautifulSoup 的 `class_='gs_r gs_or'` 做的是 class 属性的**精确字符串匹配**，只匹配 `class="gs_r gs_or"` 的元素。但很多结果行还包含 `gs_scl`，实际 class 为 `"gs_r gs_or gs_scl"`，被精确匹配误判为不匹配。修改为 CSS 选择器 `div.gs_r.gs_or`，浏览器语义：同时拥有 `gs_r` 和 `gs_or` 两个 class 即匹配（真正的 AND 语义）。

## 2026-06-05: curl_cffi TLS 指纹 + 选择器修正 + 429 处理 + header 同步

- **`curl_cffi` 替换 `httpx`**：`_make_http2_session()` 改用 `curl_cffi.requests.Session(impersonate='chrome124')`，模拟 Chrome 124 的 TLS 握手。Google 从 TLS 层面无法区分 crawler 和真实浏览器，不再需要 cookie/header 的各种 workaround。
- **CSS 选择器修正**：`patched_load_url` 中用 `gs_r gs_or`（至少两个 class）替代 scholarly 原生的 `gs_r gs_or gs_scl`（要求三个 class）。比原始宽（捕获末尾元素），比 `div.gs_r` 窄（不匹配错误页面元素）。
- **429 频率限制处理**：所有重试耗尽后进入 5-10 分钟静默冷却，而非 proxy switch 或 captcha 提示。
- **`sec-fetch-*` header 同步**：加入 curl allowlist，消除 `sec-fetch-site: same-origin` vs `none` 的不一致。
- **cookie 注入前清理旧 cookie**。
- **no-probe 年份 skip**。
- **`--fetch-mode exact`**。

- **429 频率限制特殊处理**：Google 返回 "unusual traffic" (429) 而非 captcha 时，不再弹出验证码提示。所有重试耗尽后进入 5-10 分钟静默冷却等待，而非 24 小时 proxy switch 阻塞。直接测试验证 cookies + URL 均正确，问题仅在请求频率。
- **`sec-fetch-*` header 同步**：将 `sec-fetch-site` 等 5 个 header 加入 curl allowlist。浏览器 curl 的 `sec-fetch-site: none` 与 crawler 硬编码的 `same-origin` 不一致，Google 据此判断非浏览器访问。
- **cookie 注入前清理旧 cookie**：`inject_cookies_from_curl` 注入前先 `session.cookies.clear()`，防止失败请求残留的追踪 cookie 污染新会话。
- **no-probe 年份 skip**：probe 没有数据的年份不再尝试抓取，直接跳过。
- **`--fetch-mode exact`**：年份级别精确匹配，`seen == probe` 才跳过。
- **CSS 选择器**：`div.gs_r` 替代 `gs_r gs_or gs_scl`，确保所有结果行都被捕获。
- **跨年份新引用去重**：`counted_new_keys` 集合防止重复计数。

## 2026-06-05: `--fetch-mode exact` + CSS 选择器修正 + no-probe 年份 skip (initial)

- **新增 `--fetch-mode exact`**：年份级别精确匹配，`seen == probe` 才跳过（而非 `>=`）。`seen > probe` 时也会重新抓取，捕获 Scholar 年份归类漂移。
- **CSS 选择器修正**：`patched_load_url` 中用 `div.gs_r` 替代 scholarly 原生的 `gs_r gs_or gs_scl`，不再按 CSS class 白名单过滤，确保所有结果行都被捕获。
- **无 probe 数据的年份 skip**：当 histogram 完整但不包含某年份时，若缓存已有数据则跳过，避免无效访问。
- **跨年份新引用去重**：`counted_new_keys` 集合防止同一引用跨多个年份桶重复计数。

## 2026-06-02: 页面等待与重试机制修复 + _max_retries=0 回退

### 问题链路
用户报告爬虫在 profile 阶段长时间卡住（从 "Waiting 54s" 到 "Blocked fetching" 间隔 1 小时），以及无法访问 Scholar 页面。

### 根因分析（按发现顺序）
1. **PageVisit 丢失 unified_sleep**：`384e240` 引入 PageVisit 时删除了 `unified_sleep` 机制——该机制拦截 scholarly `_get_page` 内部的 60-120s 等待，替换为 45-90s `rand_delay`，并限制每页最多 1 次 sleep。丢失后 scholarly 和 PageVisit 的等待叠加。
2. **`_max_retries=0` 的致命错误**：处理问题 1 时，误以为 `_max_retries` 是重试次数，设成 0 想禁止 scholarly 内部重试。但 scholarly `_get_page` 的 while 条件是 `while tries < self._max_retries`，0 导致 `0 < 0` 永远为 False，HTTP 请求从未发出。
3. **curl cookie 解析只支持 `-b` 格式**：现代浏览器（Chrome/Edge）输出的 cURL 使用 `-H 'cookie: ...'` 格式，解析器不认识，直接返回 0。
4. **user-agent 指纹不一致**：curl 中的 `user-agent` 不在 allowlist，cookies 来自 Edge/146 但 user-agent 仍是硬编码的 Edge/145，Google 检测到浏览器版本冲突。

### 修复列表
- 恢复 `unified_sleep` 为 `_fetch_with_sleep_limit()` 闭包，拦截 scholarly 内部 sleep，替换为 `rand_delay`，限制每页 2 次 sleep
- **回退 `_max_retries=0`** 为 `_max_retries=1`（即 `nav._set_retries(1)`），确保 while 循环至少执行一次
- 第一个页面跳过等待（`total_page_count == 1` 时 `_limited_sleep` 的第一个 sleep 不做 rand_delay）
- captcha 提示前移除无效的 45-90s 等待
- curl cookie 解析增加 `-H 'cookie:'` 格式支持
- `user-agent` 加入 curl header allowlist，保持浏览器指纹一致

## 2026-05-19: 修复 scholar_changed 同次运行失效 + Year done 日志歧义

- **`cache_status` 中 `scholar_changed` 同次运行不生效**：`_citation_status()` 在 `mark_scholar_changed()` 之前被调用，导致本次检测到引用数变化的论文仍需等到下一次运行才会被重新抓取。修复：重构 `cache_status`，先更新 `PaperFetchState`（`num_citations_on_scholar` + `scholar_changed`）再调用 `_citation_status()`。
- **Year done 日志只显示 year_new_count**：`Year XX done: N new citations` 中的 N 是年份桶新增（`year_new_count`），而非真正的新引用（`_new_citations_count`），与 Paper Done 和 wait status 中显示的计数不一致。修复：改为同时显示两个值：`N new in year, M truly new this paper`。

## 2026-05-17: 文档修正 — 过期引用和错误示例

- `_work_notes.zh.md`：修正 7 处过期/错误内容
  - `_output_fetch_state` / `_output_citations` → `_paper_states`
  - "三层内存结构" → "两层内存结构"
  - `direct_fetch_diagnostics` 示例从旧嵌套格式改为当前扁平格式
  - `direct_summary` → `direct_fetch_diagnostics`
- `README.md`：`output_state.py` 描述加入 `PaperState`

## 2026-05-16: PaperState 封装 — 合并 fetch state 与 citations

- 新增 `PaperState` dataclass（`crawler/output_state.py`）：包含 `fetch: PaperFetchState` + `citations: list`
- `_output_fetch_state` + `_output_citations` 两个独立 dict → 单个 `_paper_states: {title: PaperState}`
- `cache_status` 简化为直接读取 `PaperState.fetch` 和 `PaperState.citations`
- 修复 `restore_direct_diag_from_citations` 中对只读 property 的错误赋值

## 2026-05-15: 删除 `restore_from_cache_snapshot`，`cache_status` 直接更新 PaperFetchState

- `restore_from_cache_snapshot` 被删除——其功能完全等同于 `PaperFetchState.from_dict(cache_snapshot)`，存在多余
- `cache_status` 现在直接在 `PaperFetchState` 对象上更新 `num_citations_on_scholar`、`complete_fetch_attempt` 和 diagnostics，不再只修补临时的 synthetic dict
- 设计原则：`_output_fetch_state` 中的 `PaperFetchState` 是唯一权威对象，dict 仅用于接口兼容

## 2026-05-15: 修复 `restore_from_cache_snapshot` 遗漏字段（已被后续重构替换）

- `restore_from_cache_snapshot()` 漏掉了 `complete_fetch_attempt`、`fetch_strategy`、`num_citations_on_scholar` 三个字段
- 导致 fetch 成功后输出 JSON 中 `complete_fetch_attempt` 始终为 false，`fetch_strategy` 不随阈值变化更新
- 修复：从 `cache_snapshot` 中同步这三个字段

---

## 2026-05-14: 代码规范清理 — 删除死代码、消除冗余、修复 Bug、更新文档

- **死代码删除**：`DirectFetchSession`、`Citation`、`YearDiagnostics`、`DirectDiagnostics`、`extract_fetch_state`、`build_profile_payload`/`save_profile_json`、`citation_status`、`refresh_reconciliation_status`、`_resort_publications`、`_effective_scholar_total` 的未使用参数
- **冗余消除**：合并 `_direct_fetch_diagnostics` 包装器、`_direct_fetch_*_message` 函数；`year_records` 解析逻辑提取为 `index_year_records()`
- **Bug 修复**：`year_fetched_citations` → `year_batch.citations`（未定义变量 NameError）
- **封装性改进**：`restore_from_cache_snapshot()` 封装私有字段写入；`to_paper_fetch_state()` 统一类型分派
- **参数精简**：删除 `rehydrated_probed_year_counts`/`rehydrated_probe_complete`/`rehydrated_year_fetch_diagnostics`（始终为 None/False/None）
- **文档修正**：测试数 127→119、删除 test_citation_page_stop.py 引用、PaperFetchState 字段数 10→11、依赖映射补全、版本约束修正
- 测试从 126 精简到 119（删除冗余/死代码相关测试）

---

## 2026-05-12: 代码规范 — 消除 4 处冗余代码 + 1 个 Bug 修复

### Issue 1: 删除 `_direct_fetch_diagnostics` 冗余包装器
- 删除 `citation_fetch.py` 中的 `_direct_fetch_diagnostics()`（只是 `_build_direct_fetch_diagnostics()` 的平凡包装器）
- 删除 `scholar_citation.py` 中对应包装器方法
- `test_citation_status.py` 中相关测试改为直接调用 `_build_direct_fetch_diagnostics`

### Issue 2: 合并 `_direct_fetch_summary_message` 和 `_direct_fetch_log_message`
- 两个函数体完全相同，仅前缀字符串不同
- 合并为 `_direct_fetch_diagnostics_message(diagnostics, prefix=...)`
- `citation_fetch.py` 和 `scholar_citation.py` 中两处调用点改为使用新函数并传入不同 prefix

### Issue 3: 提取 year_records 解析逻辑为共享函数
- `scholar_citation.py` 中相同的 `for rec in yr` 解析模式出现了 3 次
- 提取为 `index_year_records()` 放入 `crawler/output_state.py`
- `scholar_citation.py` 导入为 `_os_index_year_records`，3 处调用点均已替换

### Issue 4: 修复 `year_fetched_citations` 未定义变量 Bug
- `crawler/citation_fetch.py:875,879` 中使用 `year_fetched_citations`，但该变量从未在 `fetch_by_year` 中赋值
- 当 `stop_partial_resume_once_satisfied` 和 `resuming_partial_year` 都为 True 时会引发 NameError
- 替换为 `year_batch.citations`（同一函数体内已在使用的正确变量）

---

## 2026-05-12: 封装性修复 — PaperFetchState 私有字段不再被外部直接赋值

### 问题
`scholar_citation.py` 在 fetch 完成后有 4 处直接赋值 `PaperFetchState` 的私有字段：
- `pst._year_records = yr`
- `pst._direct_fetch_diagnostics = dfd`
- `pst._year_fetch_diagnostics = yfd`
- `pst._fetched_at = cache_snapshot.get('fetched_at') or datetime.now().isoformat()`

这违反了封装原则。

### 修复
- 在 `crawler/output_state.py` 的 `PaperFetchState` 类中添加 `restore_from_cache_snapshot(cache_snapshot)` 方法，将所有私有字段更新集中在一个方法内
- 修改 `scholar_citation.py` 中对应的代码，使用 `pst.restore_from_cache_snapshot(cache_snapshot)` 替换所有 4 处直接赋值
- 新方法遵循 chainable 惯例（返回 self）

### 影响文件
- `crawler/output_state.py`: 添加 `restore_from_cache_snapshot()` 方法
- `scholar_citation.py`: 替换直接私有字段赋值为方法调用

---
## 2026-05-13: 大规模重构 — 删除 cache 文件、rehydrate 函数，强化 PaperFetchState 封装

### 删除 cache 文件体系

- `save_progress` 不再写磁盘，改为存入 `fetcher._mid_paper_state[title]`（内存 dict）
- `_load_citation_cache` 改为从 `_mid_paper_state` 读取，不再访问文件系统
- 删除：`citation_cache_path()`、`cache_dir`、cache 目录创建和清理、`json.dump` 写入
- 所有中间状态通过 `_mid_paper_state` + `_output_fetch_state` + `_output_citations` 管理

### 删除 rehydrate 函数

- 删除 `rehydrate_year_fetch_diagnostics`：`_resolve_refresh_strategy` 直接从 `year_records` 读取 per-year 列表
- 删除 `rehydrate_probe_metadata`：probe 永远在 `fetch_by_year` 中新鲜执行，不再读缓存
- `_resolve_refresh_strategy` 优先从 `PaperFetchState` 属性读取（`year_records`、`direct_fetch_diagnostics`、`num_citations_on_scholar` 等），dict 仅作为 fallback

### Paper Done 日志增强

- 显示 fetch target 比较：`year: seen_total=N ≥ histogram_total=M` 或 `direct: seen_total=N ≥ scholar_total=M`
- 加入 per-paper new 计数

### 其他修复

- `year_new_count` 改为年份桶增量（比较 `old_year_identity_keys` 而非全局 `old_cache_identity_keys`）
- Year fetch 日志显示 `seen`（判断依据）而非 `cached`（不含 dedup）
- `_new_citations_count` 每篇论文重置，避免跨论文累加
- Fetch 完成后将 diagnostics 从 `_mid_paper_state` 同步到 `_output_fetch_state`

---

## 2026-05-12: 日志一致性修正 — 判断依据与打印值统一

- Year `fetching` / `resuming` 日志之前显示 `cached=320`（不含 dedup），但跳过判断使用的是 `seen_total=321`（含 dedup）→ 改为显示 `seen`，与判断逻辑一致
- Paper `Done` 日志加入 `N new this paper`，与 progress 行和 year-done 行形成完整的 per-year → per-paper → per-run 三级新引用计数
- `_format_completeness_diag` 优先使用 PaperFetchState，避免重新从 dict 构建

---

## 2026-05-12: 修复 year 跳过判断失效 — 从 year_records 直接读取 per-year 数据

- 输出文件中 `year_fetch_diagnostics` 是 summary（8 个汇总字段），`year_records` 才是 per-year 条目
- `_resolve_refresh_strategy` 原本调用 `rehydrate_year_fetch_diagnostics(cached)` 从 dict 中提取 per-year 数据，但函数读取了 summary 字段，格式错配返回 None
- skip 逻辑回退到 `cached_year_counts`（丢失 dedup_count），导致 `seen_total >= histogram` 为 True 的年份无法跳过
- 重构：`_resolve_refresh_strategy` 直接从 `cached.get('year_records')`（由 `PaperFetchState.to_dict()` 提供）读取 per-year 列表，转换为 `{year: diag}`，不再绕道 `rehydrate_year_fetch_diagnostics`
- `rehydrate_year_fetch_diagnostics` 保留为 fallback（优先读 `year_records`），供旧格式数据和 retry 路径使用

---

## 2026-05-12: 修复 year_new_count 统计为年份桶增量（而非跨年去重）

- `year_new_count` 之前用 `old_cache_identity_keys`（全局旧缓存）做 `is_new` 判断
- 当某引用从旧缓存的 2024 年"移动"到 2026 年时，`is_new=False`，被错误地排除
- 用户看到 `cached=20, probe=23` 期望 3 个 new，但实际只计入 1 个（跨年去重过滤了 2 个）
- 修复：新增 `old_year_identity_keys`（仅包含该年份旧桶中引用的 identity key），`year_new_count` 计数时使用该年份范围的 key 集合 — `is_new=True`（全局新）或 citation 不在 `old_year_identity_keys` 中（年份桶新）均计入
- `fetcher._new_citations_count` 保留跨年去重语义（真正的新引用），进度行同时显示两种计数
- 同步修复：`_new_citations_count` 在每个 paper 前重置，避免跨 paper 累加

---

## 2026-05-12: 修复 new citations 跨 paper 累加导致进度日志计数偏差

此问题仅为症状。真正的根因是 `year_new_count` 使用了错误的比较范围（全局旧缓存 vs 年份桶），详见上方条目。

旧记录保留如下：

- `_new_citations_count` 之前在整个 run 中只重置一次，导致第 N 篇 paper 的进度日志 `N new across run` 包含了前面 papers 的 new 总数
- 而 `year_new_count` 是每个 paper 每个 year 独立计数 → 两者数值不一致
- 修复：每个 paper 处理前重置 `_new_citations_count`，新增 `_run_new_citations_total` 记录 run 级别总计
- 进度日志文本 `new across run` → `new this paper` 以消除歧义

---

## 2026-05-12: CLAUDE.md 去重 — 精简项目结构为引用

- CLAUDE.md 中冗长的树形项目结构（55 行）替换为引用 `_work_notes.zh.md` 和 `README.md`
- 保留 Architecture overview、dependency map、testing notes 等 CLAUDE.md 独有内容
- 修正 Architecture overview 中过时引用：`FetchContext` → `PaperFetchState`/`YearFetchSession`、`--recheck-citations` → `--fetch-mode`、`publications.json` 缓存 → profile JSON
- 关联：修正前次遗漏的 stale 模块引用和测试计数（fetch_context.py、121/107 → 127）

---

## 2026-05-12: 文档修正 — 过期模块引用和测试计数

- CLAUDE.md、`_work_notes.zh.md` 中 `fetch_context.py` → `fetch_session.py`（FetchContext 已删除）
- 各文档项目结构中补充缺失模块：`fetch_session.py`、`page_visit.py`、`citation_models.py`、`output_state.py`、`pub_info.py`
- 测试计数统一为 127（之前 CLAUDE.md/README 为 107，`_work_notes.zh.md` 为 121）
- CLAUDE.md 移除过时的 `refactor/modularize` 分支引用，更新依赖映射

---

## 2026-05-09: 状态封装 + cache 清除 + scholar_changed 标志

### 字段私有化

- `PaperFetchState` 10 个字段 → `_field` 前缀，只读 property，通过 `from_dict()`/`restore_*()` 修改
- `BatchFetchSession` 8 个字段 → `_field` 前缀，只读 property，内部 `_run_once()` 修改

### 彻底移除 cache 依赖

- `_build_entry` 不再从 cache 合并 diagnostics
- 每次运行结束时 `shutil.rmtree(cache_dir)` 删除所有缓存
- 同次运行 retry 仍读取 cache（`save_progress` 写入的进度）

### scholar_changed 标志

- `PaperFetchState._scholar_changed`：引用总数变化时在 `cache_status` 中设置
- `need_fetch()`：`scholar_changed` 为 True 或 `is_complete()` 为 False 时返回 True
- 抓取成功后 `clear_scholar_changed()`，中断则保留到下次运行

### fix_diag_from_year_record.py

- 使用 `PaperFetchState.from_dict()` → `restore_*()` → `to_dict()` round-trip 修复输出文件
- Year 模式从 `year_records` 累加重建 `year_fetch_diagnostics`
- Direct 模式从 citations 计数重建 `direct_fetch_diagnostics`

### 诊断格式统一

- `year_fetch_diagnostics` 和 `direct_fetch_diagnostics` 本身就是 summary，不再有 `summary` 子键
- `_normalize_year_summary_dict` 兼容三种格式（新扁平格式 + 旧嵌套 summary + records 推导）

---

## 2026-05-09: 彻底移除 cache 文件回退读取

### _citation_status 不再读取 cache 文件

`_citation_status` 和 `cache_status` 在输出文件状态缺失时直接返回 `'missing'`，不再回退读取 per-paper cache 文件。cache 文件仅用于同次运行内的中断恢复。

### force mode 简化

只需清除输出文件的 `_fetch_state` 即可使论文被重新抓取，无需删除 cache 文件。

### 兼容性修复

- `_normalize_direct_diagnostics` 处理旧格式（无 `summary` 子键的扁平 diagnostics），同时识别旧字段名 `reported_total` / `yielded_total`
- `PaperFetchState` 新增 `num_citations_seen` 字段用于旧 cache 的向后兼容
- `is_complete` 推断策略时优先检查已有的 diagnostics，而非仅依赖引用数

---

## 2026-05-08: YearFetchSession 替换 FetchContext + force mode 修复

### YearFetchSession 替换 FetchContext

`crawler/fetch_session.py` 中的 `YearFetchSession` 合并了 `FetchContext` 的全部字段：
- `completed_year_segments`、`partial_year_start`、`dedup_count`
- `probed_year_counts`、`probed_year_count_complete`、`cached_year_counts`、`year_fetch_diagnostics`
- 新增 `baseline: PaperFetchState`（跨运行状态引用）
- `FetchContext` 文件已删除

### 恢复页面访问前随机等待

`patched_get_page` 中 `PageVisit.fetch()` 调用前增加 `rand_delay()`，恢复 45-90s 随机等待。

### force mode 语义变更

`--fetch-mode force` 不再删除 per-paper cache 文件，改为从 output file 的 `_fetch_state` 中清除对应论文的状态。

---

## 2026-05-08: PageVisit + BatchFetchSession 页面访问层重构

### PageVisit — 统一页面访问错误恢复

新增 `crawler/page_visit.py`：

- **`PageVisit(ctx)`**：封装单次 Scholar 页面访问
  - `fetch(fn, url, label)` — 调用 `fn()` 获取页面，自动处理所有错误
  - 三层恢复：captcha 解决 → 自动重试 → proxy 切换
  - KeyboardInterrupt 始终立即传播

- 集成到 `patched_get_page`：所有 scholarly HTTP 请求均通过 `PageVisit`，替换了之前的 `unified_sleep` hack
- 移除 `scholarly_session.py` 中不再需要的 `MaxTriesExceededException` import

### 错误处理层级

```
_run_main_loop        ← 论文级：MAX_RETRIES + 最终 proxy switch 兜底
  └─ YearFetchSession  ← 年份级：年份顺序 + 续传
       └─ BatchFetchSession ← 翻页级：分页迭代 + max_retries
            └─ PageVisit     ← 页面级：captcha / proxy switch / 重试
```

---

## 2026-05-08: BatchFetchSession 引入 + Direct fetch 迁移

### 新增 `crawler/fetch_session.py`

三个 dataclass：

- **`BatchFetchSession`**：封装单次分页抓取。给定 URL，`run(fetcher, ...)` 自动翻页、提取 citation、dedup、track 翻页位置。支持 `start_index` 续传和 `iterator` 注入（供测试 mock）
- **`DirectFetchSession`**：包装一个 `BatchFetchSession` + `PaperFetchState` baseline
- **`YearFetchSession`**：管理年份列表 + per-year `BatchFetchSession`，只需维护 `pending_years` + `current_batch`

### Direct fetch 迁移

`fetch_citations_with_progress` 中 direct 路径已改用 `BatchFetchSession`：
- 创建 `BatchFetchSession(url=...)`
- 通过 `fetcher._iter_direct_citedby()` 获取 iterator（保留测试 mock 路径）
- `batch.run()` 处理翻页 / dedup / 进度回调
- `save_progress` 接受 `batch` 参数，从 batch 同步 citations 和 dedup

---

## 2026-05-08: save_progress 参数清理 + 统一 is_data_complete

### save_progress 变量整理

- 参数 `complete` → `fetch_finished`（抓取循环是否结束，不等同于数据完整）
- 移除 `effective_complete` / `materialize_replace` 中间变量：`materialized_citations(fetch_finished)` 直接决策新旧引用替换/合并
- 移除 `data_complete` 中间变量：改为调用 `_compute_data_complete()` 函数
- 移除 `cache_data['complete']` key（与 `complete_fetch_attempt` 冗余）

### 统一 is_data_complete

`crawler/citation_cache.py` 新增 `is_data_complete(strategy, summary)`：
- Year 模式: `seen_total >= histogram_total`
- Direct 模式: `seen_total >= scholar_total`
- `PaperFetchState.is_complete()` 和 `_compute_data_complete` 均委托此函数

### 命名修正

- `build_materialized_year_fetch_diagnostics` → `build_year_records`（函数实际构建的是 per-year 记录）
- `year_fetch_diagnostics_to_save` → `year_records_to_save`
- `_synced_save_progress(complete)` → `_synced_save_progress(fetch_finished)`

### _build_entry 修复

`fetch_complete` 改为使用 `PaperFetchState.is_complete()`（数据完整性），而非 `complete_fetch_attempt`（过程是否跑完）。

---

## 2026-05-08: 修复 profile 中 author/url 为 N/A

### 根因

Scholarly 的 `_citation_pub()`（用于解析作者页论文列表）不提取 `bib['author']` 和 `pub_url`。它只读取 `gs_gray[1]`（venue），丢弃了 `gs_gray[0]`（authors）；也从标题链接提取 `author_pub_id` 但不保存 href 为 `pub_url`。这些字段只在后续对每篇论文单独调用 `fill()` 时才会被设置，但 `scholarly.fill(author, sections=['publications'])` 并不会对每篇论文调用 `fill()`。

### 修复：monkey-patch `_citation_pub`

在 `crawler/scholarly_session.py` 的 `patch_scholarly()` 中新增 monkey-patch：

- 从 `gs_gray[0]` 提取作者名字符串，写入 `bib['author']`
- 从标题链接 `gsc_a_at` 的 `href` 提取 `pub_url`，补全为绝对 URL（`https://scholar.google.com/...`）

此 patch 不需要额外 HTTP 请求——数据在原有 HTML 解析中已存在，只是被 scholarly 丢弃了。

---

## 2026-05-08: AuthorProfile dataclass + 移除只写缓存

### AuthorProfile dataclass 封装

`crawler/profile_io.py` 新增 `AuthorProfile` dataclass，封装 profile 阶段的所有数据：

- **字段**：`author_info`、`publications`、`fetch_time`、`change_history`
- **计算属性**：`total_publications`、`total_citations`、`citation_count_summary`
- **方法**：`from_dict()` / `to_dict()`（序列化）、`load(path)` / `save_json(path)`（文件 I/O）、`append_history(prev)`（变更追踪）
- Profile JSON 格式不变，`from_dict` 通过 `PubInfo.from_dict().to_dict()` 规范化旧数据

### 移除只写缓存文件

- `basics_cache`（`scholar_cache/.../basics.json`）：只写不读（basics 每次从网络拉取），移除 `save_basics_cache()` / `load_basics_cache()` 方法及文件路径
- `pubs_cache`（`scholar_cache/.../publications.json`）：前次提交已移除读取，本次移除 `save_pubs_cache()` / `load_pubs_cache()` 方法及文件路径
- `AuthorProfileFetcher` 不再创建 `cache_dir`

### profile_io 接口简化

- `save_profile_xlsx()` 接受 `AuthorProfile` 实例替代 5 个独立参数
- `build_profile_payload()`、`save_profile_json()` 逻辑移入 `AuthorProfile`；旧函数保留以兼容 `scholar_citation.py` 的 import
- `scholar_citation.py` 中移除未使用的 profile_io import

---

## 2026-05-08: 移除 --force-refresh-pubs + pubs_cache 依赖清理 + profile Excel 增强

### 移除 --force-refresh-pubs 参数

与 `--fetch-mode force` 功能重叠。`author_fetcher.py` 中已有自动检测引用总数变化并强制刷新 publications 的逻辑，不需要单独的手动参数。涉及 5 个文件。

### 输出文件作为唯一跨运行状态源

Profile 和 citation 阶段统一：跨运行状态只从输出文件（profile JSON / citations JSON）读取，不再依赖中间 cache 文件。

- **`fetch_publications()`**：不再读取 `pubs_cache`，改为接受 `prev_publications` 参数，从 `prev_profile`（来自 profile JSON）获取上一轮的 publications 列表
- **Citation 阶段 `url_map`**：从 profile JSON 的 `publications` 构建，不再读取 `pubs_cache`
- **移除死代码**：`scholar_citation.py` 中 `self.pubs_cache` 属性、`self._pubs_data` 属性、`_save_output` 中的 `pubs_cache` 回退读取

### PubInfo 健壮性增强

- `from_scholarly()` 处理 `bib['author']` 为 list 的情况（scholarly 的 `_citation_pub()` 不设置 author，`_scholar_pub()` 中 `_get_authorlist` 返回 list；只有后续 `fill()` 或 bibtex update 才转为 string）。list 以 `'; '.join()` 转为 string
- venue 增加 `bib.get('journal')` fallback

### Profile Excel 增强

- Publications 表新增 **Authors** 列（E 列），Link 移至 G 列
- 空值显示修复：`pub.get('url') or 'N/A'` 替代 `pub.get('url', 'N/A')`，对 `PubInfo` 产生的空字符串正确显示为 'N/A'。Year、Venue、Authors 同理

---

## 2026-05-07: 命名统一 + 运行时状态封装

### 命名标准化

- `strategy` = `year` / `direct`（`fetch_policy['strategy']`、`fetch_strategy`）
- `mode` = `rough` / `normal` / `force`（`self.fetch_mode`、`--fetch-mode`）
- `fetch_policy['mode']` → `fetch_policy['strategy']`（9 个文件，44 处修改）

### ResumeState 运行时 dataclass

`crawler/citation_models.py` 新增：
- **`ResumeState`**：统一 direct 和 year 模式的断点续传位置（`next_index`, `source_scholar_total`, `citedby_url`），提供 `page_start()` / `in_page_skip()` / `request_url()` / `is_valid()` + `from_dict`/`to_dict`
- **`FetchPolicy`**：替代 `resolve_citation_fetch_policy` 返回的 dict，`strategy` / `pub_year` / `reason` + dict-compat

`citation_fetch.py` 中 5 个 resume 函数改为委托 `ResumeState`（消除重复 dict 构造/校验逻辑，22 行新增 65 行删除）；`citation_strategy.py` 返回 `FetchPolicy` 对象。

### 控制流改为 mode 驱动

`fetch_by_year` 中的 `ctx.probed_year_count_complete`、`bool(probed_year_counts)` 等值存在性检查改为 `is_year` mode 标志驱动。

### Direct mode histogram=0

Direct mode 无 probe，year_records 中 `histogram_count=0`，summary 中 `histogram_total=0`。

---

## 2026-05-07: year_records 独立 + citation_models + PubInfo

### year_records 从 year_fetch_diagnostics 分离

`year_fetch_diagnostics` 现在只包含 8-field summary，per-year 条目移至新顶层字段 `year_records`（按年份排序的列表）。`_FETCH_STATE_KEYS` 新增 `year_records`，共 10 个字段。

### PubInfo dataclass

`crawler/pub_info.py`：封装 `pub` 的 8 个字段（`no`, `title`, `year`, `venue`, `authors`, `num_citations`, `url`, `citedby_url`）。`from_scholarly()` 替代 `bib.get('xxx', 'N/A')` 默认值。

### citation_models.py

`crawler/citation_models.py`：`Citation`、`YearRecord`、`YearDiagnostics`、`DirectDiagnostics` 四个 dataclass，各带 `from_dict`/`to_dict` 和 dict-compat 方法。当前在 I/O 边界使用，内部逐步迁移。

### 移除 profile 阶段间延时 + 论文间延时

Profile Phase 1→2 延时和论文间延时已移除（每页访问前已有 45-90s 等待）。

---

## 2026-05-07: PaperFetchState dataclass 重构

引入 `PaperFetchState` dataclass（`crawler/output_state.py`），封装 `_fetch_state` 的持久化字段，替代裸 dict。

**新增方法**：
- `from_dict()` / `to_dict()` — 序列化，入出两端均规范化 diagnostics 字段
- `is_complete()` — year/direct 统一 completeness 判断
- `completeness_diag()` — 替代 `_format_completeness_diag` 逻辑

**规范化**：
- `direct_fetch_diagnostics.summary` 严格限制为 5 字段
- `year_fetch_diagnostics` 按年份排序，per-year 条目限制为规范 keys，剔除 `underfetched`/`mode`/`underfetch_gap`

**多态兼容**：`_citation_status()`、`cache_status()`、retry logic 同时接受 PaperFetchState 和 dict。

**修复**：`_build_entry` 合并 cache 时补充 `fetched_at`、`complete_fetch_attempt` 字段（之前漏合并导致输出文件保留旧值）。

---

## 2026-05-07: 修复 year 模式 seen_total 错误包含 unyeared

**Bug**：`build_citation_count_summary` 中 year 模式的 `seen_total = diag_seen + cached_unyeared_count`，导致 year summary 的 `seen_total` 多计了 unyeared 引用。

**根因**：Year fetch 中 unyeared 引用在 `_resolve_refresh_strategy` 阶段被故意丢弃（`drop_cached_unyeared`），因为它们无法归入年份桶参与 histogram 对比。因此 `seen_total` 应该只反映有年份的引用（`= diag_seen`，各年份 seen 的累加值），不应该加回 unyeared。

**修复**：year 模式 `seen_total = diag_seen`；direct 模式 `seen_total = cached_total + dedup_count`（不丢弃 unyeared）。

---

## 2026-05-07: 修复 direct_fetch_diagnostics.summary 被 year 字段污染

`fix_output_fetch_state.py` 的 direct summary 同步只更新个别字段，不清理旧 buggy 运行残留的 year 模式字段（`histogram_total`、`cached_year_total`、`cached_unyeared_count`、`scholar_unyeared_count`），且 `seen_total` 只在 `None` 时才修正。

修复：direct summary 完全重建为 5 字段（`scholar_total`、`cached_total`、`seen_total`、`dedup_count`、`termination_reason`），`seen_total` 强制重算为 `cached_total + dedup_count`。

### 中文文档重命名

`update_history.md` → `_update_history.zh.md`、`WORK_NOTES.md` → `_work_notes.zh.md`、`user.md` → `_user.zh.md`。更新了 CLAUDE.md、README.md、approach.md 和 memory 中所有引用。

---

## 2026-05-06: 重试状态修复、冗余字段清理、诊断日志完善

### 重试时缓存状态丢失

重试时 `retry_strategy_cached = latest_output_state if latest_output_state else latest_cache`，当 paper 在 output state 中时直接使用 output state（不含 `citations` 数组），忽略了缓存文件中 `save_progress` 保存的最新引用。

修复：`retry_strategy_cached = latest_cache if latest_cache else latest_output_state`，缓存文件优先。

### direct_resume_state 页对齐

`direct_resume_state.next_index` 保存精确位置（如 7），重试时跳过前 7 个 item，但跳过的 item 可能未在 `old_citations` 中，导致丢失。

修复：`_build_direct_resume_state` 将 `next_index` 对齐到页边界（`_page_aligned_start`），重试从页开头重新抓取，已保存的引用通过 `old_citations` 去重。

### 论文间延时移除

每次页面访问前已有 45-90s 延时，论文之间的额外延时是冗余的。移除 `time.sleep(d)`，只保留状态日志。

### resolve_citation_status_from_state 无 diagnostics 时的 fallback

当 `direct_fetch_diagnostics.summary` 或 `year_fetch_diagnostics.summary` 缺失时，原逻辑直接返回 `partial`，未使用已有的 `current` / `num_seen` 进行判断。

修复：当 diagnostics summary 不可用时，fallback 到 `num_seen >= current`（当前 scholar total）判断 complete/partial。

### fix_output_fetch_state.py 多项修复

- `fetch_strategy` 强制按阈值重新评估（已有 `year` 但引用数 < 50 的论文纠正为 `direct`）
- `direct_fetch_diagnostics.summary` 为 `None` 时触发 repair
- `num_citations_seen` 不再从 `new_summary`（per-year 派生）设置，直接模式从 `direct_fetch_diagnostics.summary.seen_total` 取实际记录值

### Direct fetch 日志缩进统一

Direct fetch 的 item 行从 8 空格改为 10 空格，与 year fetch 一致。

### `num_citations_seen` 和 `cached_year_counts` 从 output 中移除

两个字段均可从 diagnostics summaries 推导，不需要作为顶层字段持久化：

- `num_citations_seen`：直接模式从 `direct_fetch_diagnostics.summary.seen_total`，年份模式从 `year_fetch_diagnostics.summary.seen_total`
- `cached_year_counts`：从 `year_fetch_diagnostics` 每个年份条目的 `cached_total` 累加

修改：`_FETCH_STATE_KEYS` 移除这两个字段；`derive_citation_cache_state` / `_resolve_refresh_strategy` / `_format_completeness_diag` 改为从 diagnostics summary 读取。

### `underfetched`/`underfetch_gap` 清理

这些字段已在日志中临时计算（不持久化），`fix_output_fetch_state.py` 清理了旧数据中残留的字段。

---

## 2026-05-06: 每篇论文抓取判定诊断日志

新增 `_format_completeness_diag(st, cached)`，在每篇论文标题下打印诊断信息：

```
  direct: seen_total=49 ≥ scholar_total=49 → complete
  year: seen_total=1343 ≥ histogram_total=1340 → complete
  direct: seen_total=45 < scholar_total=46 → partial
```

---

## 2026-05-05: Direct/Year summary 分离 + seen_total 使用记录值

### Direct/Year 两种 summary 分离

`save_progress` 中将 `count_summary`（per-year 派生值）直接覆盖到 `direct_fetch_diagnostics.summary`，导致 direct 模式的 summary 包含了 per-year 派生字段。

修复：
- `save_progress`：direct summary 只同步 `scholar_total`、`cached_total`、`seen_total`、`dedup_count` 五个顶层计数器
- `_build_direct_fetch_diagnostics`：新增 `seen_total` 参数，不再内部计算 `cached_total + dedup_count`
- `build_citation_count_summary`：year summary 的 `seen_total` 加上 `cached_unyeared_count`
- `_build_entry`：不再覆盖 summary 中的 `seen_total` 和 `dedup_count`

### seen_total 使用实际记录值

`seen_total` 应该是每次获取过程中记录的值，不应该通过 `cached + dedup` 进行计算。`_build_direct_fetch_diagnostics` 改为接受外部传入的 `seen_total` 参数。

### fix_output_fetch_state.py 多轮增强

- 合成条件从 `not yfd` 改为 `not has_year_entries`，处理只有 `summary` 键的 yfd
- 合成不再要求 `probed_year_counts` 存在
- `fetch_strategy` 基于引用数阈值（50）推断，不因合成 per-year 条目而误判
- 空 `_fetch_state` / `None` 正确初始化
- direct summary 同步时使用顶层计数器

---

## 2026-05-05: 日志优化 + 迁移脚本增强

### 日志去重

删除了三处重复/冗余的日志输出：`Year histogram summary`、`Prior run diagnostics`、`Direction: oldest→newest`。

### `num_citations_seen` 缺失时的 fallback

旧版缓存可能没有 `num_citations_seen` 字段，导致完整性检查失效。修复：从 `year_fetch_diagnostics` 中各年份 `seen_total` 求和来推导。

### captcha URL 显示错误

自动翻页时被阻止的页面 URL 显示为迭代器初始 URL 而非实际被阻止的页面。修复：根据实际位置重新构造 URL。

### `save_output` 中 `_fetch_state` 不更新

`_build_entry` 对已有 output state 的论文直接复制旧的 `year_fetch_diagnostics`，从不更新。修复：从当前运行的 cache 文件合并最新值。

### `citation_count_summary` → `summary` 嵌套

`citation_count_summary` 重命名为 `summary`，嵌套在 `year_fetch_diagnostics` (year mode) 或 `direct_fetch_diagnostics` (direct mode) 下。

### 字段重命名与清理

- `scholar_total` → `histogram_count`（year_fetch_diagnostics 逐年条目）
- `reported_total` → `scholar_total`、`yielded_total` → `cached_total`（direct_fetch_diagnostics）
- `unyeared_count` → `scholar_unyeared_count`
- 移除 `underfetched`/`underfetch_gap`/`completed_years_in_current_run`
- 移除 `probed_year_total`、`probe_complete`
- 新增 `fetch_strategy: "year"` / `"direct"` 顶层标记

---

## 2026-05-05: summary 嵌套 & cites_id fallback 修复

- `citation_count_summary` 重命名为 `summary`，作为 `year_fetch_diagnostics` 或 `direct_fetch_diagnostics` 的嵌套子字段
- **cites_id fallback**: scholarly 的 `_scholar_pub()` 不设置 `cites_id`，导致 73.7% 引用缺 `cites_id`。新增三级回退：`cites_id` → `citedby_url` 解析 → `url_scholarbib` 解析（提取 `cid`）

---

## 2026-05-05: complete/partial 判断简化 & 字段清理

- **complete/partial**: year 模式 `histogram_total <= seen_total` → complete；direct 模式 `scholar_total <= seen_total` → complete
- **年度重新获取**: 仅当本 run 已完成 或 `seen >= histogram_count` 时跳过
- **fetch policy 简化**: 仅用引用数阈值（<50 → direct，≥50 → year）
- **`_fetch_state` 字段清理**: 移除 `num_citations_cached`、`dedup_count`、`complete`、`completed_years`、`probed_year_counts` 等
- **direct→year 过渡**: 从缓存引用合成 year_fetch_diagnostics
- **direct_resume_state**: 仅 cache 文件保留（within-run resume），输出文件不保存

---

## 2026-05-03: 输出状态边界情况修复 + skip/limit 时状态更新

### 彻底修复输出状态读取的边界情况

1. `extract_fetch_state` 不补充缺失字段 → 导致 `actual_cached=0`、`num_seen=None`
2. `promoted_scholar_total` 缺失时回退到 0 → 兜底逻辑永远不触发
3. `load_output_fetch_state` 缺少 `AttributeError` 捕获

### skip/limit 时 _fetch_state 更新

profile 重新获取后，被 skip/limit 排除的论文 `num_citations_on_scholar` 保持旧值。修复：`cache_status` 强制用当前 profile 计数覆盖。

---

## 2026-05-01: 输出文件成为跨运行状态来源

per-paper 缓存文件同时承担"单次运行中断恢复"和"跨运行策略决策"两个职责。解耦：
- 缓存只做 within-run resume
- 输出文件 (`_fetch_state` 字段) 做跨运行决策

新增模块：`crawler/output_state.py`；新增测试：`tests/test_output_state.py`。

---

## 2026-05-01: 修复 cites_id 全为 null

scholarly 的 `_scholar_pub()` 不设置 `cites_id`。修复：fallback 到 `citedby_url` 中 `cites=` 参数提取。

---

## 2026-04-30: Year-based fetch 每页丢失 1 条

两种分页机制冲突：scholarly 的 `_SearchScholarIterator` 自动分页与我们的 `while True` 手动分页。修复：满页时也 break，分页控制权完全交还给 while True 循环。

---

## 2026-04-29: Cookie 跨次持久化 + profile 请求减少

- `output/curl.txt` 自动保存/加载 Scholar session cookie
- `fetch_publications` 复用 `fetch_basics` 的 author stub，每次 profile 抓取从 3 次 HTTP 请求减为 2 次
- Selective refresh 原因日志

---

## 2026-04-28: Direct fetch Progress saved 去重 + Cookie 持久化

- `_WrappedDirectIterator` 新增 `_items_in_current_page`，只在完整页打印 "Progress saved"
- 日志措辞改为 `Progress saved: N fetched this paper, M new across run`
- `author_fetcher.py` citation changes 从最多 5 条改为全量展示

---

## 2026-04-18: 分层缩进 year-based fetch 日志

三层体系：6 格（年份边界）、8 格（页面级）、10 格（页面内引用）。

---

## 2026-04-17: 修复 year_fetch_diagnostics dedup_count 跨次运行丢失

内外两个 FetchContext 不同步：`_fetch_by_year` 创建独立内部 ctx，`save_progress` 闭包读外部 ctx。修复：wrapper 同步内部 ctx → fetcher 属性 → save_progress。

---

## 2026-04-16: Histogram 权威化 + 策略简化

- `probe_complete` 降级、selective_refresh 大幅简化
- resume/update 合并为统一 fetch 策略
- dedup 不再跨 run 累计
- 移除 live citation count promotion 机制
- 移除 Refresh check 和 escalation 逻辑
- `drop_cached_unyeared` 恢复为所有 year-based fetch 都 drop

---

## 2026-04-15: 模块化重构完成 + fetch-mode

- 五轮模块化重构：拆出 12 个 crawler/ 模块 + 9 个测试文件
- `--fetch-mode {rough,normal,force}` 替换 `--recheck-citations`
- 共享 HTTP/2 session（profile + citation 阶段）
- 多项日志修复

---

## 2026-04-14: 模块化重构（第一至五轮）

- 第一轮：拆出 `scholar_common.py`、`scholar_profile_io.py`
- 第二轮：新建 `citation/cache.py`、`citation/strategy.py`
- 第三轮：统一到 `crawler/` 包 + 测试目录拆分（105 tests）
- 第四轮：拆出 citation_identity、citation_io、author_fetcher、cli
- 第五轮：拆出 interactive、scholarly_session、fetch_context、citation_fetch

---

## 2026-04-13: Citation 状态判定改为计数与 diagnostics 优先

`complete` 不再主导运行时流程。direct `seen >= scholar_total` 与 year histogram/diagnostics 满足关系决定 complete。

---

## 2026-04-11: post-fetch retry 限制 + direct early-stop 修复

- post-fetch 异常重试只允许一次
- direct fetch early-stop 计数改用 `fresh_citations` 而非 materialized cache

---

## 2026-04-10: 修复 year-based retry 死循环 + citation completeness 收口

- `_fetch_by_year` 外层的 reconciliation retry 死循环修复
- `_citation_status` 对 promoted totals 的误判修复

---

## 2026-04-08: 输出一致性修复 + cites_id 升级

- JSON / Excel 导出不一致修复
- cites_id 三级 fallback（title+venue/authors）
- 新增运行日志镜像

---

## 2026-04-04: citation accounting 语义切换为 histogram-authoritative

year-based 路径不再以 `cached_total == scholar_total` 作为完成条件，而是以 `cached_year_counts == probed_year_counts` 为准。

---

## 2026-04-01: year probe histogram 完整性语义 + 保守回退

probe 校验 full histogram DOM 的年度计数总和是否等于 Scholar 总数；不一致时回退为保守年份范围。

---

## 2026-03-31: 引用去重键升级 + 持久化年份分布

- 去重键从 title-only → `title + venue` / `title + authors` / `title`
- per-paper cache 新增 `probed_year_counts`、`cached_year_counts`

---

## 2026-03-28: Interactive 模式等待缩短实验参数化

`--accelerate SCALE` 参数，统一作用于所有 deliberate waits。

---

## 2026-03-26: CLI 语义清理

`--force-refresh-citations` → `--recheck-citations`；删除 `--hard`。

---

## 2026-03-25: 原地重试机制重构 + citation year probe 主数据源修正

probe 完整图 DOM 数据源修正：`#gs_md_hist .gs_hist_g_a` 节点。

---

## 2026-03-24: SSH/tmux 粘贴 cURL 卡死修复 + probing year 修复

ICANON-only 方案解决 SSH/tmux 下粘贴 cURL 卡死问题。

---

## 2026-03-23: `--hard` 参数 + `--help` 完善

---

## 2026-03-21: 交互式 captcha + cookie 跨阶段传递

- `--interactive-captcha` 模式
- profile → citation 过渡时复制 cookies

---

## 2026-03-20: httpx 降级至 0.27.2 + 浏览器请求还原 + 强制长休息

- httpx 0.27.2 修复 session 刷新
- 浏览器 headers 完整模拟
- 每 8-12 页强制 3-6 分钟长休息

---

## 2026-03-14: `as_sdt` 参数修正 + 随机化抓取顺序

`as_sdt=0,5` 替代 scholarly 默认的 `,33` 地区过滤。

---

## 2026-03-12: 修复漏抓引用 + captcha 交互改进

---

## 2026-03-10: 引用去重 + early stop 优化 + force refresh 参数

---

## 2026-03-09: 年份级查询 + session 刷新 + 日志增强

---

## 2026-03-08: 心跳超时 + 统一等待 + 项目重组

- 心跳 10s 检测，80s 超时 → `os._exit(1)`
- 所有主动等待 30-60s
- 两个脚本合并为 `scholar_citation.py`

---

## 2026-03-07: 项目初始化

- 第一步：作者主页采集脚本
- 第二步：论文引用采集 + 限流对策

## 2026-10-14 — NO_PROXY 消毒改为共享引擎（跨仓库共享代码）

- `code/lib_env.py::sanitize_no_proxy()` 改为**策略包装**：引擎抽到 `code/shared/lib_env.py`
  的 `sanitize_entries()`，由本仓库（阶段 1）作为宿主，3.a.1 / 3.a.2 / 3.b 经各自的
  `code/_shared.py` 消费同一个引擎。
- 本仓库的行为**一字未改**：解括号 `[::1]`→`::1`（带端口的丢端口）、返回被改写的条目数、幂等。
- 为什么共享引擎而不是统一语义：3.x 那三份是「丢弃 + bool」，两套语义都被各自测试钉死，
  按「整体搬迁不改语义」只能共享引擎、把策略留给调用方。
- 新增 `tests/test_lib_env_shared.py`（3 例）：引擎同源、包装确实委托、行为回归。全套 266 例通过。

---

## 2026-10-14（第二轮）: 阶段 1 抓取器审计修复（5 项）

另一轮审计逐行核实出的 5 个问题，一次修完；全套测试 **266 → 273 例 OK**。

### ① 探针页数重复计数

- 根因：`probe_citation_start_year()` 在调 `nav._get_soup()` 前手动 `ctx.total_page_count += 1`，
  而 `nav._get_soup()` 内部走 `nav._get_page()` —— 已被 patch 成 `patched_get_page()`，
  那里**也**计数一次。于是每次探针算两页，8–12 页长休息与 10–20 页刷新大约提前一半触发。
- 改动：删掉探针里那一次手动计数，只保留 `patched_get_page()` 里的唯一一处。
- 测试：`tests/test_scholar_patch.py::test_probe_counts_one_page_through_real_get_soup`
  —— 用**真实** `scholarly.Navigator._get_soup` + 打桩底层 `_get_page`（不打桩 `_get_soup`），
  断言 `total_page_count`/`curl_page_count` 各只 +1。

### ② 抓取失败不再把 profile 覆盖成 0 篇

- 根因：`fetch_publications()` 失败时 `return []`，与"该作者确实没有论文"无法区分；`run()`
  随后无条件 `save_profile()`，于是引用总数变化（`force_refresh=True`）时的抓取失败会把
  已有 profile 写成 0 篇，且看不出是失败。
- 改动：失败返回 `None`；`run()` 里"失败 **且** 旧 profile 有 publications"时**拒绝覆盖**——
  不写 JSON/Excel，内存里保留旧列表，打印
  `Failed to fetch publications; keeping the previous N publication(s) from <path>` 后继续
  （Phase 2 用盘上的旧 profile）；旧 profile 本来就没有 publications 时行为不变（照旧保存）。
- 测试：`tests/test_profile.py::AuthorProfileFetchFailureTests`（2 例）：旧 profile 逐字节未改写 +
  告警；旧 profile 无 publications 时仍照常写入新 basics。

### ③ 换代理等待 24h 也受 `--accelerate` 缩放

- 根因：`interactive.wait_proxy_switch(max_hours=24)` 不受加速系数影响，`--accelerate` 只缩放了
  `rand_delay`/cooldown/长休息；非交互模式下一旦被拦，单篇论文最多阻塞 24h（多篇即数天）。
- 改动：`wait_proxy_switch(max_hours=24, scale=1.0)` 内部 `max_hours *= scale`（默认行为不变）；
  加速系数在**唯一一处**接线：`PaperCitationFetcher._wait_proxy_switch()` 传 `scale=self._delay_scale`。
  `page_visit.py` 与探针都通过 `ctx.wait_proxy_switch_fn()` 这个**无参**回调走到该包装方法，
  因此不需要（也不应该）改这两个调用点的签名。
- 测试：`tests/test_page_visit.py::test_wait_proxy_switch_shortens_with_accelerate_scale`
  （假时钟 + 打桩 `select.select`：24h×1.0 与 24h×0.1）；
  `tests/test_scholar_patch.py::test_wait_proxy_switch_scales_with_accelerate`（断言包装方法把
  `_delay_scale` 传下去）。

### ④ 被替换掉的 httpx client 现在会 close()

- 根因：`code/scholarly_session.py` 全文没有 `.close()`：初始替换 scholarly 原生 session、软刷新
  `patched_new_session()` 里"建一个立刻丢掉"、captcha `patched_handle_captcha2()` 重建
  都把旧 client 的连接池丢给 GC。
- 改动：新增局部 `_close_quietly()`（无 `close()`（测试替身）/重复 close 都不致命），在三处
  替换/丢弃前调用。**有意不关**的一个：scholarly `_get_page()` 的 403 重试分支把旧 session 存在
  局部变量里，继续用它发下一次请求——关掉它会变成"用已关闭的 client"（该 client 其实已被
  scholarly 自己的 `pm._new_session()` 关掉，这是 scholarly 的既有行为，不在本仓库修）。
  captcha 重建时同一个新 client 会同时占据 `_session1`/`_session2`，关闭旧的两个前后不会关到新的。
- 测试：`tests/test_scholar_patch.py::test_replaced_httpx_clients_are_closed`（初始替换 / 软刷新 /
  captcha 三条路径的旧 client 都收到 `close()`，新 client 未被关闭）。
- 已知偏差：`pm._session` 会因初始替换而被提前关闭；`scholarly` 的请求路径只读
  `nav._session1/_session2`（`pm._session` 仅被我们已替换掉的 webdriver 版 `_handle_captcha2`
  使用），且 httpx 重复 `close()` 幂等，所以无功能影响。

### ⑦ 干净安装 ImportError：requirements 声明 http2 extra

- 根因：`requirements.txt` 只写 `httpx==0.27.2`，而 `_make_http2_session()` 用
  `httpx.Client(http2=True)`；httpx 0.27.2 在缺 `h2` 时构造即抛 `ImportError`。本机 conda
  环境恰好装了 `h2`，所以一直没暴露。
- 改动：`httpx[http2]==0.27.2`（对外行为不变）。README 依赖行与说明、AGENTS.md 依赖节同步。
- 测试：`tests/test_scholar_patch.py::test_requirements_declare_the_httpx_http2_extra`（源码级守卫）。

### 文档漂移

- `AGENTS.md` 目录树里删掉不存在的 `environment.yml`；测试例数 266 → 273；
  「Interactive recovery」补一句"24h 窗口随 `--accelerate` 缩放"；依赖节改为 `httpx[http2]==0.27.2`。
- `README.md`：依赖行、http2 extra 说明、"Proxy Switch Wait" 条目同步。

## 2026-10-14: venue_full —— 从出版详情页取完整 venue（只加不覆盖）

### 问题

Google Scholar 的**引用列表页**（`scholar?cites=…`）给的 venue 是**截断**的（`Proceedings of the …`）：
本 profile 实测 **106/241** 条被截断。而对**我们自己 profile 里的论文**，Scholar 还有一张**详情页**
（`citations?view_op=view_citation&citation_for_view=<author>:<token>`），字段里给的是完整全称
（实测 `user=HF3-E9kAAAAJ`、`citation_for_view=HF3-E9kAAAAJ:xtoqd-5pKcoC`：HTTP 200、89 KB，
`Conference = Proceedings of the 2024 Conference of the North American Chapter of the Association for
Computational Linguistics: Human Language Technologies (Volume 1: Long Papers)`）。
在此之前 `code/` 里 `view_citation` / `citation_for_view` **0 命中** —— 这个页面从未抓过。

### 改动

- 新增 `code/venue_detail.py`：`citation_for_view` token 解析、详情页「标签-值配对」解析
  （DOM 配对，避开页面开头 `<style>` 里的 `.gsc_oci_value{…}` 误判）、按 token 的 JSON 缓存、
  以及逐条降级的编排函数。
- `code/pub_info.py`：`pub` 新增 3 个字段 `citation_for_view` / `venue_full` / `venue_full_source`
  （`to_dict()` 固定 schema；`from_dict()` 从存储字段或 `url` 恢复 token，旧 profile 无需重抓；
  `from_scholarly()` 优先采用 scholarly 的 `author_pub_id`）。**`venue` 一个字节都不改。**
- `code/author_fetcher.py`：新增 `fetch_venue_details()`，由 `run()` 在 publications 定稿后、
  写 profile 之前调用；抓取走既有 patched session（`nav._get_soup`），单条失败/无 venue 字段只计数、
  不写 `venue_full`、不中断抓取。
- 测试：新增 `tests/test_venue_detail.py`（37 例，hermetic、不联网）。全套 **273 → 310 例**，全绿。
- 文档：`AGENTS.md`（新增模块说明 / Phase 1 说明 / 依赖图 / 测试表 / 例数 20 模块 16 文件 310 例）、
  `README.md`（Features 条目、Output Files 表加缓存文件、新增「Full Venue Strings (`venue_full`)」节、
  项目结构、例数 256 → 310）。

### 为什么绝不覆盖 `venue`

`venue` 参与元数据身份键（`code/citation_identity.py` 的 `meta\t{title}\t{venue}`，下游 3.a 各阶段
同口径，K123/K125 同类教训）。改写它会让历史身份键漂移、把已经分析过的数据重新判成"不符"。
所以 `venue_full` 是**纯增量**字段，下游 3.a.1 以后可以优先采用它（本轮不改下游，已记入
`issues.md`）。

### 真实覆盖率实测（2026-10-14，`--author HF3-E9kAAAAJ`，`--accelerate 0.3`）

跑法：`python -m code.scholar_citation --author HF3-E9kAAAAJ --accelerate 0.3`（Phase 1 的
详情页抓取约 20 s/请求），Phase 1 未跑完即被 Scholar 限流，按用户要求停下（见下）。

| 口径 | 总数 | 拿到 `venue_full` | 抓取失败/未抓到 | 无 venue 标签 | 无 token |
|------|------|------------------|------------------|---------------|----------|
| 全部 publication | 241 | **81**（cache `status=ok`） | 160（未跑到，被限流中断） | 0 | 0 |
| 原 `venue` 被截断（含 `…`） | 106 | **43** | 63（未跑到） | 0 | 0 |

- 缓存 `output/venue_detail_cache.json`：81 条全部 `status=ok`；标签分布 `conference` 44 /
  `journal` 29 / `book` 8。**没有一个 `venue_full` 里还带截断号 `…`**。
- 限流经过：约 30 分钟、约 **75 个详情页**成功后（页计数 87）Scholar 开始返回
  `Cannot Fetch from Google Scholar.`（scholarly 耗尽重试）；`PageVisit` 的 3 分钟冷却
  （`--accelerate 0.3` 缩放后）也未能恢复。**没有出现 captcha**（`0 captcha solves`）。
  按用户「遇限流就停、不要硬闯」的要求停进程，未再重试。
- 因 Phase 1 未跑完，本轮**没有重写** `author_<ID>_profile.json`（仍是 2026-10-13 的版本）：
  结果只落在缓存里。缓存命中不发请求，所以下一次（限流解除后、用默认延迟）跑到 Phase 1 末尾时
  会直接复用这 81 条并继续抓剩下的，最后一次性写进 profile。
- 5 条前后对照样例（`venue` → `venue_full`）：

| no | venue（截断） | venue_full | 标签 |
|----|---------------|------------|------|
| 4 | Proceedings of the 2024 Conference of the North American Chapter of the …, 2024 | Proceedings of the 2024 Conference of the North American Chapter of the Association for Computational Linguistics: Human Language Technologies (Volume 1: Long Papers) | conference |
| 5 | Proceedings of the 2019 Conference of the North American Chapter of the …, 2019 | Proceedings of the 2019 Conference of the North American Chapter of the Association for Computational Linguistics: Human Language Technologies, Volume 1 (Long and Short Papers) | conference |
| 9 | Proceedings of the AAAI conference on artificial intelligence 35 (15), 13745 …, 2021 | Proceedings of the AAAI conference on artificial intelligence | journal |
| 13 | Proceedings of the 53rd Annual Meeting of the Association for Computational …, 2015 | Proceedings of the 53rd Annual Meeting of the Association for Computational Linguistics | journal |
| 23 | Proceedings of the 29th ACM international conference on information …, 2020 | Proceedings of the 29th ACM international conference on information & knowledge management | book |

  另注：`book` 标签下的两条（no.23 / no.27）实际都是会议论文集，说明"标签集合"这一判定是必要的
  —— Scholar 不保证按论文类型给标签。

## 2026-10-14: `cid` + `cite` —— 施引条目的五种引用格式与 BibTeX（`--cite-formats`）

### 问题

引文列表页对每条施引条目只给一行缩写：作者是 `H Wang, F Zhang` 这样的首字母串，venue 被截断成
`Proceedings of the 2025 …`。上一轮已经从**出版详情页**解决了我们**自己论文**的 venue 截断
（`venue_full`），但**施引条目**（全库数千条）的缩写作者与截断 venue 一直没有来源。

### 改动

1. **`cid`（纯解析，无条件落盘）**：每条结果行都有 Scholar 的 `data-cid`，scholarly 把它放在
   `url_scholarbib` 里。`code/citation_identity.py` 新增公开函数 `extract_cid_from_scholarbib()`，
   并让 `extract_citation_info()` 多输出一个 `'cid'` 字段。**不发任何请求**，也不改动
   `title`/`authors`/`venue`/`year`/`url`/`cites_id`。
2. **`code/cite_format.py`（新模块）**：按 `cid` 请求 Cite 对话框
   （`/scholar?q=info:<cid>:scholar.google.com/&output=cite&scirp=0&hl=en`，一次拿全部五种格式），
   DOM 配对解析 MLA/APA/Chicago/Harvard/Vancouver，并从同一份响应里取**带签名**的 `scholar.bib`
   链接再取一次，解析成结构化 BibTeX（`author` 是 ` and ` 分隔的全名列表）。
   结果写进**新增**字段 `citation['cite']`；`citation['cid']` 之外一个旧字段都不动。
3. **`--cite-formats`（默认关闭）**：`cli.py` 新开关 → `PaperCitationFetcher(cite_formats=…)` →
   `_save_output()` 在写 JSON 前对最终 citations 跑一次富化。默认关闭是因为成本：**每个施引条目
   1 次请求**（BibTeX 再 1 次），全库数千次，与 venue 详情页的 241 量级不是一个成本级。
4. **缓存/续跑**：`output/cite_format_cache.json`（key = `cid`），原子写、命中不发请求、
   **失败不写缓存**；Cite 页成功而 BibTeX 失败时保留签名 URL，下轮只重试那一次请求。
5. **抓取礼仪**：沿用既有 patched session（`nav._get_soup()` / `nav._get_page()`），
   延迟 / `--accelerate` / captcha / 代理等待照旧；**没有**新增强制长休息（与 venue 详情页同一性质，
   产品决策记在 `issues.md` 第六节）。

### 为什么不覆盖 `venue` / 不用 `cid` 参与身份

`venue` 参与元数据身份键，`cites_id` 参与引用身份键（`citation_identity_keys()` /
`citation_output_identity_keys()`），改写或新增参与键都会让历史身份漂移（K123/K125 的同一条教训）。
所以 `cid` 与 `cite` 都是**纯增量**，去重语义与下游身份校验完全不变。

### 测试与文档

- 新增 `tests/test_cite_format.py`（71 例）：`cid` 持久化与旧数据兼容、五格式 DOM 配对
  （`<style>` 干扰 / 缺字段 / `&quot;`、`&amp;` 实体 / `<i>` 拼接间距）、BibTeX 结构化解析、
  缓存命中不重复请求、失败不写缓存、`venue`/`cites_id`/`authors` 逐字节不变、`--cite-formats` 接线。
  全套 310 → **383** 例，全绿。
- `AGENTS.md`（模块说明 / 依赖图 / Phase 2 / 测试表 / 例数）、`README.md`（Features、CLI、
  Output Files、新章节 Citation Formats & BibTeX、Project Structure）、`issues.md` 第六节同步。
- 小样本真实实测另行记录在本文件与 `_work_notes.zh.md`（2026-10-14 第二次追加）。

## 2026-10-14: 新增抓取路径的成本控制 —— 1/10 延迟 + 「已经完整就不抓」

### 问题

`venue_full`（出版详情页）与 `cite`（Cite 对话框）两条新路径都按「每请求 45–90 s」的通用延迟跑：
241 篇 publication 光等待就是数小时；而其中相当一部分记录的 venue 本来就已经完整，抓来的详情页
只能补卷期/页码。两条路径都是**一次性、非分页**的页面，与引用列表页的节奏需求并不相同。

### 改动

1. **1/10 延迟，只有一处定义**：`code/config.py` 的 `DETAIL_PAGE_DELAY_FACTOR = 0.1`；
   `code/scholarly_session.py` 的 `detail_path_delay_factor(url)` 是唯一判据（详情页 / Cite 对话框 /
   签名 BibTeX 下载 → 0.1，其余 → 1.0）；`patched_get_page()` 里
   `rand_delay(ctx.delay_scale * detail_path_delay_factor(request_url))` 是唯一计算点 ——
   **有效延迟 4.5–9 s/请求**，`--accelerate` 仍在其上相乘。引用列表页分页与 profile 页保持 45–90 s
   与强制长休息；两条新路径不得自带延迟（源码级守卫）。
2. **`code/venue_quality.py`（新模块）**：「这条记录还值得再抓吗」的唯一判据 ——
   `is_complete_venue()`（非空 + 无 `…`/`...` + 非预印本源）、`is_preprint_venue()`
   （arXiv/Preprint/bioRxiv/medRxiv/SSRN/TechRxiv/Research Square/preprints.org + 缺失值）、
   `has_full_author_names()`（given name ≥ 3 字母，排除 `van`/`von`/`de` 这类介词）。
3. **pub 级跳过**：`venue` 已完整 → 不请求、不写缓存、`venue` 逐字节不变。
4. **条目级跳过**：venue 已完整**并且** authors 已是全名 → 不请求、不写缓存；**已缓存的对话框仍复用**
   （避免重跑把上一轮付过钱的 `cite` 抹掉）。两个 stats 都新增 `skipped_complete` 并打进汇总行。
5. **风险与限流实测**：这套 1/10 延迟按量限流下会**更早**被拦（实测 3 分钟冷却 ✗、约 15 分钟 ✗），
   可用性依赖缓存 + 续跑 + 被拦即停。诚实代价已写进 `README.md` / `AGENTS.md` / `issues.md`
   （第七节，含冷却实测时间线）。

### 测试与文档

- `tests/test_scholar_patch.py` +8 例（打桩 `rand_delay` 与 `sleep` 断言实际缩放值，含 `--accelerate`
  叠加与纯判据边界），新增 `tests/test_venue_quality.py` 27 例（判据矩阵、四种组合、跳过零请求、
  跳过不写缓存、混合列表只请求需要的、缓存复用、字段逐字节不变）。全套 383 → **418** 例，全绿。
- `AGENTS.md`（patch 层延迟说明 / 新模块 / 依赖图 / 测试表 / 例数）、`README.md`（Features、限流一节、
  venue_full 与 Citation Formats 两节、Project Structure）、`issues.md`（第六节取舍 + 第七节冷却实测）
  同步。

## 2026-10-14: 修 `--cite-formats` 被 `has_pending_work()` 短路吞掉

`main()` 在「引用总数/论文数未变且没有待抓引文」时会整段跳过 Phase 2，而格式富化在 Phase 2 的
`_save_output()` 里 —— 于是开了 `--cite-formats` 也可能再也不执行。现在短路会先问新增的
`has_cite_format_work()`（`cid` 存在 + 不在 `cite_format_cache.json` + 仍需要对话框 → 有待办），
有待办就继续跑 Phase 2（引文照旧走缓存，只做格式那一步）。

## 2026-10-15: venue_key（规范发表地名 + 年份）与存量归一化脚本

新增 `code/venue_key.py`：`venue_key` = 规范发表地名 + 年份（`ACL2026`、`Findings of ACL2026`），
供下游做论文去重/唯一性判断；规范名与匹配算法沿用 3.a.2 已有的词表（51 会议 + 30 期刊，
`VENUE_PRESTIGE` + `VENUE_ALIASES` + `_venue_match` 的语义），**Findings 按主会分条且独立于主会**，
`TACL` 期刊不被 `ACL` 会议吞掉，两处拼写变体合并（`NIPS` → `NeurIPS`、`ACMMM` → `ACM MM`）。
认不出的 venue 先用自身串当 key（`venue_key_source='raw'`）等待人工确认，占位值（空/`NA`/`N/A`）
**不给 key**。年份取 venue 串里第一个 4 位年份，缺失才退回记录自身 `year`。

- `code/pub_info.py`：`venue_key` / `venue_key_source` 为**派生字段**（`venue_full or venue` + year），
  在 `to_dict()` 时重算 —— 所以详情页晚到、或历史 profile 里有旧值，都不会写出陈旧 key。
- `code/citation_identity.extract_citation_info()`：每条施引条目同样写这两个字段（只增不改，
  `title`/`authors`/`venue`/`year`/`url`/`cites_id` 一字不动）。
- 新增 `code/data_upgrade/normalize_venue_key.py`：把规则应用到**存量**输出（默认 dry-run，
  `--apply` 才写，只改这两个派生字段，备份 + `manifest.json`，幂等），并导出每个"认不出的 venue"
  连计数（`--review-file`）供人工审阅后扩表。
- 测试：`tests/test_venue_key.py` 18 例、`tests/test_normalize_venue_key.py` 8 例；全套 **449 例**全绿。
- 存量应用实测（作者 `HF3-E9kAAAAJ`）：profile 241 篇 → canonical 120 / raw 117 / 无 venue 4；
  引文 9,269 条 → canonical 354 / raw 7,690 / 无 venue 1,225；备份
  `output/venue_key_backup_20261014_194422/`，审阅清单 `output/venue_key_review.json`。
  引文侧 raw 居多是因为 Scholar 的引用列表页把 venue 截到约 25 字符（`Proceedings of the …` x556），
  这些串彼此不可区分，**不宜直接当去重键** —— 已在 `issues.md` 记下待决。
- `AGENTS.md` / `README.md` 同步（新模块、两个字段、CLI、测试表、例数 418 → 449）。

## 2026-10-15（续）: venue 词表扩到 168 条；期刊 key 不带年份

用户口径："其他会议包括 EACL、ICASSP 等，同理类推；期刊的 venue_key 为期刊的缩写名称
（TACL、TASLP、Nature Machine Intelligence 等）"。

- **规则细分**：会议 key = 规范名 + 年份（`ACL2026`/`ICASSP2025`）；**期刊 key = 缩写名、无年份**
  （`TACL`/`TASLP`/`Nature Machine Intelligence`）。实现是 `resolve_venue_key()` 里按
  `VENUE_CANONICAL[...][1]` 的类型分支（一行）。
- **扩表 81 → 168 条（84 会议 + 84 期刊）**，新增的正是真实数据里未识别的那批：
  语音/机器翻译/NLP/ML/视觉会议（ICASSP、INTERSPEECH、SLT、ASRU、Odyssey、IJCNN、ICANN、PAKDD、
  ACML、LREC、CCMT、CWMT、WMT、AMTA、EAMT、IWSLT、NLPCC、CCL、IJCNLP、PACLIC、IALP、CIPS-SIGHAN、
  NLP-NABD、LT4HALA、ALP、ALT、PMLR、RANLP、SIGDIAL、INLG、ICMI、ICME、ICPR、BMVC、WACV）
  与期刊（TASLP、TALLIP、TKDD、TNNLS、TCYB、TIST、TMM、CSUR、JAIR、JCST、FCS、SCIS、LRE、
  Neurocomputing、Neural Networks、Machine Learning、Pattern Recognition、KBS、KAIS、ESWA、
  Applied Intelligence/Soft Computing、Computer Speech & Language、Information Sciences/Fusion/
  Processing & Management、IEEE Access、Applied Sciences、Electronics、Mathematics、Symmetry、
  Sensors、Information、Scientific Reports、PeerJ CS、Procedia CS、The Journal of Supercomputing、
  Cognitive Computation、Complex & Intelligent Systems、Bioinformatics、AI Open、
  Nature Computational Science、eLife，以及中文期刊：中文信息学报、小型微型计算机系统、软件学报、
  电子学报、计算机研究与发展、计算机科学、模式识别与人工智能、自然言語処理）。
- 顺带修好的口径问题：`CCMT`/`CWMT`/`WMT` 共用词组、`TACL` 与 `ACL`、`Science` 与 SCIENCE CHINA、
  `Nature` 与 Nature 子刊 —— 全靠"按文本长度降序 + 匹配语义"分开，并补了 KDD/CIKM 的
  `… international conference on …` 写法别名与 `中文信息学报` ←→ `Journal of Chinese Information
  Processing` 这类同刊两名的别名。
- **存量重跑**（`normalize_venue_key --apply`，备份 `output/venue_key_backup_20261014_194909/`）：
  pub 120 → **190** canonical（raw 117 → 47，无 venue 4 不变）；
  引文文件整体 354 → **1255** canonical（其中纯引文 234 → 1065，raw 7690 → 6789）。
  幂等复跑 0 改动。剩余 raw 主要是 Scholar 在引文列表页截断的串（`Proceedings of the …` 556 条等）
  与 arXiv 预印本（pub 侧 40/45 个不同值都是 arXiv id）。
- 测试 449 → **453 例**全绿（新增期刊无年份、扩表会议、CCMT/CWMT/WMT 分离、中文期刊同刊两名合并）。

## 2026-10-15（续 2）: arXiv 作为 venue key、删除裸 Findings 兜底

用户口径：`arxiv` 的 venue 就写 `arXiv`；不存在裸的 `Findings` venue，未注明主会的 Findings 视为
`Findings of ACL`。

- `code/venue_key.py`：新增 `PREPRINT_SERVER_KEYS`（当前只有 `('arxiv', 'arXiv')`，大小写不敏感子串
  匹配）与 `preprint_venue_key()`；`resolve_venue_key()` 的顺序是 **词表 → 预印本服务器 → raw**，
  所以"已知会议 + arXiv id"仍判会议。删除 `'Findings'` 键（168 → 167 条），把裸词组
  `Findings of the Association for Computational Linguistics` 加为 `Findings of ACL` 的别名
  （宿主明确的写法更长 → 仍优先命中自己的主会）。
- 存量重跑（`--apply`，备份 `output/venue_key_backup_20261014_195858/`）：
  pub canonical 190 → **229**、raw 47 → **8**（7 个不同值）；引文侧 canonical 1,065 → **2,491**、
  raw 6,742 → **5,324**（截断串仍是主体：`Proceedings of the …` 556 / `Findings of the …` 207 /
  `IEEE Transactions on …` 138）。
- 测试 454 → **456 例**（arXiv 的各种写法 + 裸 Findings 归 ACL + 表里不再有 `Findings` 键）。

## 2026-10-15（续 3）: 其余预印本服务器按服务器名建 key；修掉宿主名误命中会议

用户口径："其他预印版服务器也按照一样逻辑命名"。

- `PREPRINT_SERVER_KEYS` 扩为 8 条：`arxiv`→`arXiv`、`biorxiv`→`bioRxiv`、`medrxiv`→`medRxiv`、
  `ssrn`→`SSRN`、`techrxiv`→`TechRxiv`、`research square`/`researchsquare`→`Research Square`、
  `preprints.org`→`preprints.org`。只写 `Preprint` 的仍 raw（没点出服务器名）。
- **修 bug（自测发现）**：`venue_match()` 的短全大写缩写分支只看词边界，于是 `www.researchsquare.com`
  会被判成 `WWW` 会议（`WWW2023`）、`kdd.org` 判成 `KDD`、`iclr.cc` 判成 `ICLR`。改为缩写两侧
  额外拒绝相邻的点（`(?<![\w.])KW(?![\w.])`）；`WWW 2024` / `KDD 2020` / `ACL 2024` / `Ijcai 17` 等
  真实写法不受影响。当前数据零影响（venue 含 `www.` 的 0 条，12 个 `WWW*` 全是真的 Web Conference）。
- 存量重跑（`--apply`，备份 `output/venue_key_backup_20261014_200331/`）：引文侧新增 59 条 canonical
  （bioRxiv 37 / SSRN 21 / medRxiv 1）→ canonical 2,491 → **2,550**、raw 5,316 → **5,257**；
  pub 侧不变（229 / 8 / 4）。幂等复跑 0 改动。测试 456 → **459 例**全绿。

## 2026-10-15（续 4）: `venue_key_source` 取值改名 `canonical` → `normalized`

用户要求"叫做 normalized"。改动：`code/venue_key.py` 的 `SOURCE_CANONICAL = 'canonical'` →
`SOURCE_NORMALIZED = 'normalized'`（语义不变）；数据修复工具的统计键与打印标签同步
（`normalized` / `raw` / `no venue`）；两个测试文件与 `README.md` / `AGENTS.md` / `issues.md`
里的取值引用同步（措辞上，key 本身也统一说 "normalized 的 key"）。
**存量迁移**：`normalize_venue_key --apply`（备份 `output/venue_key_backup_20261014_201404/`）
更新 229 条 pub + 2,779 条引文文件记录，改完后字段分布 = `normalized` 229+2,550、`raw` 8+5,257、
`null` 4+1,221；幂等复跑 0 改动。下游无人读取该值（全仓 grep 确认），故无兼容性问题。
`VENUE_CANONICAL` / `canonical_venue()` 名字保留（指"规范名"、与 3.a.2 对齐）。

## 2026-10-15（续 5）: Cite 对话框步骤默认开启（用户要求"新抓的数据必须带该信息"）

用户口径："请保证 scholar 新抓下来的数据中获取了该信息"（指 `cite.chicago` 等 Cite 对话框数据）。

- `code/config.py`：新增常量 `CITE_FORMATS = True` 与 `resolve_cite_formats(cli_value, config_path)`
  → 返回 `(enabled, source)`，优先级 **命令行 > `crawler_config.json` 的 `cite_formats` 键 > 默认开启**
  （与 `resolve_proxy_config` 同一套写法）；`code/common.py` 相应再导出。
- `code/cli.py`：`--cite-formats` 默认值改为 `None`（"未指定"），新增 `--no-cite-formats`
  显式关闭；help 写明"默认开启、关掉就只有列表页的缩写作者与截断 venue"。
- `code/scholar_citation.py`：`PaperCitationFetcher.__init__` 的 `cite_formats` 默认改为 **True**；
  `main()` 用 `resolve_cite_formats()` 解析并把生效值传给 fetcher（debug 日志记来源；
  `--no-cite-formats` 时打印一行提示）；短路消息与横幅措辞改为不再依赖 `--cite-formats`。
- 测试：`ResolveCiteFormatsTests`（4 例：默认开 / 配置文件可关 / CLI 覆盖文件 / 其它键不影响）、
  `CliWiringTests` 更新与新增（未指定为 `None`、`--cite-formats` 开、`--no-cite-formats` 关、
  fetcher 默认开、显式覆盖两侧）；全套 **459 → 464 例**全绿。
- 文档：`AGENTS.md`（CLI、配置约定、Phase 2、`cite_format.py` 模块段、测试表）、`README.md`
  （Features、CLI 参考、Citation Formats 一节标题与正文）；根 `AGENTS.md` 数据契约补一句
  `citation['cite']` 的现状。
- **未做真机验证**：这类改动要真跑一次抓取才能看到对话框请求的成功率（当前 Scholar 限流状态未知），
  留待下次运行；行为上"失败不写缓存、下次重试、不中断主流程"由既有 38 例测试覆盖。

## 2026-10-15（续 6）: `venue_key` 引文侧优先用 Cite 对话框的完整 venue

用户确认"这两个都是"（既确认 Cite 默认开启，也要 `venue_key` 改用对话框里的 venue）。

- `code/venue_key.py`：新增 `cite_dialog_venue(citation)`（返回 `(venue 文本, bibtex 字段)`，字段优先级
  `journal` → `booktitle` → `series`；占位值/空值跳过；**只认 BibTeX**，五种格式化串不解析）与
  `citation_venue_key(citation)`（有对话框 venue 就用它算 key，否则沿用原逻辑）。
- `code/cite_format.py`：写完 `citation['cite']` 之后立即用 `citation_venue_key()` 刷新
  `venue_key` / `venue_key_source`（对话框没给 venue 字段时保持原值）。
- `code/data_upgrade/normalize_venue_key.py`：引文侧改用同一个 `citation_venue_key()`，所以存量行只要
  已有 `cite`，重跑脚本就会升级它的 key（当前 0 条有 `cite` → 实测仍是 0 改动、幂等）。
- 测试 465 → **474 例**全绿：`CiteDialogVenueTests` 6 例（journal/booktitle/series 优先级、已知会议 →
  `ACL2025` 归一化、占位值与无关字段忽略、格式化串不解析、无 `cite` 时行为不变）、
  `test_cite_format` 2 例（保存时 key 跟着 BibTeX 走：`Cybersecurity` / `EMNLP2024`）、
  工具 1 例（带 `cite` 的行被升级为 `ACL2024` 且 `venue` 一字不改）。
- 文档：crawler `AGENTS.md` / `README.md`；根 `AGENTS.md` 契约段与 `KNOWN_ISSUES.md` D18 补记。

## 2026-10-15（续 7）: 修 K78（direct 中断快照）+ 对齐 crawler 相关过期文档

**K78 —— 影响比台账描述更重**：direct 模式执行中每页落盘、以及 Ctrl+C/限流停车时的那次落盘，
都发生在 direct 诊断构建之前，于是快照写成 `direct_fetch_diagnostics: null` + `fetch_strategy: null`
（`code/citation_fetch.py`）。重新装载时 `PaperFetchState._infer_strategy_and_summary()` 会因
`year_fetch_diagnostics` 恒存在（direct 模式记录里 `histogram_count` 全为 0）而**推断成 year**，
于是 `is_data_complete('year')` 拿 `seen >= histogram_total(0)` 判为**完整** →
`need_fetch()` 返回 False，**剩余引用再也不会补抓**。实测复现：2/25 条时快照重载 → strategy=year、
`is_complete(25)=True`；修复后 → strategy=direct、`is_complete=False`、`need_fetch=True`。
- 修法：`save_progress()` 在 direct 模式下、诊断尚未构建时用**当前已知值**构建一份
  （`termination_reason='interrupted'`）；抓完后 post-loop 的构建仍会用真实 reason 覆盖。
- 测试：`tests/test_direct_fetch.py::test_partial_save_records_direct_diagnostics_so_it_never_reads_as_complete`
  （先红后绿）。全套 **474 → 475 例**全绿。
- **现有数据未受影响**：实测 `output/` 里 241 篇中 direct 模式 **169 篇全部带 `direct_fetch_diagnostics`**，
  缺 `fetch_strategy` 的 36 篇都是 0 引用（skip_zero），**坏形状 0 例**。
- **残留（未做）**：`_infer_strategy_and_summary()` 的"有 year 诊断就推断 year"这条**结构陷阱**仍在 ——
  将来任何"缺 `fetch_strategy` 的 direct 快照"仍会被误读。要根治得让 year 推断要求
  "存在真实 probe（`histogram_count > 0` 或 `probed_year_counts` 非空）"，改动面比本次大，留给下一轮。

**三处过期文档对齐**（K80 + 我上一轮发现的）：
- crawler `_work_notes.zh.md`「项目结构」节：测试数 174 → **475**、逐文件清单改为指向 AGENTS.md
  （那里是唯一权威，避免两处各自过期）、`requirements.txt` 去掉已移除的 `curl_cffi`、
  模块树补上 `config.py`/`log_utils.py`/`lib_env.py`/`venue_detail.py`/`venue_quality.py`/
  `venue_key.py`/`cite_format.py`、CLI 表补 `exact`/`-v`/`--cite-formats`/代理与配置文件。
- crawler `issues.md` 六.1：改为"**默认开启**（2026-10-15 用户定）"并写清成本边界（只有带 `cid` 的
  条目计费、已完整条目零请求、缓存续跑）与 `venue_key` 的连带变化。
- 根 `TO_RUN.md`：第 3 条的 `--paper 155` 改成真正的 `--skip 154 --limit 1`（crawler 没有 `--paper`，
  实测 `pub.no == 位置+1`）、第 4 条按实测重写（143 已有 / 92 篇按设计零请求跳过 / **真待抓只剩 6 篇**）、
  新增第 5 条 = **K76 的验证通道**（year 模式论文对照 Scholar 直方图，并确认 direct 模式下该字段无信息量）。

## 2026-10-15（续 8）: papers 物理位置在阶段 1（用户搬迁）—— 代码与文档同步

用户把论文数据树搬到 `output/author_<ID>_papers/`，阶段 2/3/4 经符号链接读写。本仓库的改动：

- **`code/config.py`**：新增 `papers_root(output_dir, author_id)` 与
  `ensure_papers_root(output_dir, author_id)` —— 全流水线**唯一**给出这个物理路径的地方，
  只建不删、幂等；`code/common.py` 再导出。
- **`code/scholar_citation.py`**：`main()` 每次运行幂等确保该目录存在（`logger.debug` 报路径）。
- **测试 484 → 487**：`PapersRootTests`（路径形状 / 幂等且不碰目录内既有内容 / `main()` 真的接线）。
- **文档**：`AGENTS.md` 的目录治理节写明"物理位置在本仓库 output 下、消费方一律经各自的
  `papers` 链接、本阶段负责创建"；`README.md` 输出表加一行说明该目录里有什么。

## 2026-10-15（续 9）: 论文目录布局逻辑的宿主搬到阶段 1（Y-6 步骤 1）

- **新增 `code/shared/papers_layout.py`（本仓库成为宿主）**：阶段 2 `code/renumber_papers.py`
  的**库部分逐字搬移**（`plan` / `apply_plan` / `merge_into` / `remap_progress` / `reconcile` /
  `target_dir_name` / `norm_title` / `dir_titles` / `sanitize_filename` 等，643 行）。
  **只用标准库**：`MAX_FILENAME_LEN` / `OUTPUT_DIR` / `BASE_DIR` 改成**调用时按需解析**
  （原来是 `from code import config as _cfg` 直接引用，共享件不能这么做）。
- **`sanitize_filename` 的唯一实现**搬到此处（验收：对 11 个刁钻输入与原实现逐字一致）。
- **阶段 2 侧**：`code/renumber_papers.py` → 薄再导出 + CLI（135 行）；`code/utils.py` 的
  `sanitize_filename` → 一层委托（默认值仍取本项目 `MAX_FILENAME_LEN`）。
- **测试**：阶段 1 **487 → 491**（新增 `tests/test_shared_papers_layout.py` 4 例：只 import 标准库、
  路径注入可用、消毒行为、`target_dir_name` 含序号与 slug）；阶段 2 **534 → 539**
  （新增 `tests/test_shared_papers_layout.py` 5 例守卫：同一对象 / 无实现副本 / 两个入口都接在共享件上）。
  **阶段 2 原 534 例一字未改地通过** —— 这是"对外 API 与行为不变"的验收标准。
- **前置修复**（上一轮）：`code/_shared.py` 的宿主解析加"挂载点内可达"的第二条候选
  `<容器根>/stage1_code`（远程 SSHFS 下 `parents[3]` 在挂载点之外，看不见阶段 1 的代码）。

## 2026-10-15（续 10）: 省请求 —— 已保存 bib 与线上 venue 一致时跳过 cite/bib（用户要求）

- **`code/venue_quality.py`**：新增 `venue_consistent_with_saved_bib(citation)` 与常量
  `SAVED_BIB_VENUE_MIN_PREFIX = 12`；`citation_needs_cite_dialog()` 改为三情形：
  ①已保存 bib 与线上 venue 一致 → 两个请求都省；②venue 已完整且 authors 已全名 → 跳过；
  ③其余才抓。**判据仍是纯函数**（不看缓存、不发请求），所以抓取侧与 `has_cite_format_work()`
  共用同一份判断，跳过是全局一致的。
- **比对规则（刻意保守）**：折叠（去 `…`/`...`、压空白、casefold、去首尾标点）后相等，
  或短的一侧是另一侧的前缀**且至少 12 字符** —— 线上 venue 常被截到 ~25 字符、是完整串的前缀；
  `IEEE` 这类短串跟谁都是前缀，所以宁可多抓一次也不误跳过；线上 venue 缺失/占位 → 不一致。
- **测试 491 → 499**：`tests/test_venue_quality.py::SavedBibSkipsTheDialogTests` 8 例
  （截断前缀一致 / 完全相同 / 年份变了要更新 / 期刊 `journal` 字段同样算 / 没有保存的 bib
  行为不变 / 线上 venue 缺失仍抓 / 过短共享前缀不认 / 大小写与空白无关）。

## 2026-10-15（续 11）: Y-6 步骤 2 —— 存量修正逻辑搬进阶段 1（第二次尝试，成功）

- **`code/shared/papers_repairs.py`（新，宿主=阶段 1）**：阶段 2 `repair_progress_locations.py` /
  `repair_citation_filenames.py` 的库部分逐字搬移；两个原本都叫 `repair` 的入口去歧义改名。
- **符号解析 = 消费方模块优先**：入口收私有 `_consumer`（薄模块传自身模块），并设为模块级 ambient
  值供内部助手用；`_resolve(name)` 依次 ①消费方模块属性 → ②本模块同名定义 → ③阶段 2 候选模块
  （`citation_downloader` / `progress` / `utils` / `tool_log`）。这样阶段 2 的
  `patch.object(<薄模块>, "_is_valid_pdf_file" / "sha256")` **继续生效**。
- **阶段 2 侧**：两个模块 → 薄再导出 + CLI + 消费方注册；`tests/test_dir_snapshot.py` 的源码级守卫
  **改指向实现所在文件**（`../../google-scholar-citation-crawler/code/shared/papers_repairs.py`）；
  新增 `tests/test_shared_papers_repairs.py`（4 例守卫）。
- **测试**：阶段 2 **539 → 543**（原 539 例一字未改地通过 ✓）。
- **第二次尝试踩到的坑（已全部修掉，供下次搬移参考）**：① 函数签名**跨行**，正则要匹配到 `):`；
  ② 内部助手拿不到 `_consumer` → 需要模块级 ambient 值；③ 生成时把 `, _consumer` 加到**所有**调用上
  → 助手作用域 NameError（统一改走 ambient）；④ 薄模块漏了 CLI 段要用的模块别名
  （`_cfg` / `CFG` / `CD` / `tool_log` / `_utils` / `_dt`）与 `tool_log` 的**惰性导入**语义
  （`repair_progress_locations` 原来在 `main()` 里才 import，模块级导入会改变日志行为）。

## 2026-10-15（续 12）: Y-6 步骤 3 的接线写完但**因一个真问题回滚**（待决策）

- 写了 `code/papers_maintenance.py`（创建/编号/改名/归档，模式 off / dry-run / apply，
  默认 dry-run）+ `code/config.py` 的 `resolve_renumber_papers()`（CLI > 文件 > 默认）+
  `--renumber-papers` 开关 + `main()` 在 Phase 1 之后、Phase 2 之前接线 + 10 例测试。
- **第一次 apply 跑通了，但幂等测试红了**：新建的空目录在下一轮 `plan()` 里被当孤儿归档、
  随即又被建回来 → 每轮归档+重建一次。根因：认领靠 `paper_meta.json`（阶段 2 的契约文件），
  阶段 1 建的空目录匹配不上。
- **已全部回滚**（模块、测试、config/cli/common/scholar_citation 的改动），阶段 1 恢复
  **499 例全绿**、工作区干净；问题与四个候选做法记在 `_work_notes.zh.md` 与 `KNOWN_ISSUES.md`。

## 2026-10-15（续 13）: Y-6 步骤 3 —— 阶段 1 接管论文目录创建 + `paper_meta.json`（用户定）

- 用户定案：① `paper_meta.json` 的**创建交给阶段 1**；② 顺带在 meta 里补 `venue_full` 与
  `venue_key`（不做 pub 侧的 BibTeX 抓取 —— 用户确认那是误会，pub 侧本来就没有 bibtex）。
- **共享件**新增 `paper_meta_from_pub(pub, total_collected=None)`：`paper_meta.json` 的**唯一构造器**
  （pub 七字段 + `venue_full` / `venue_full_source` / `venue_key` / `venue_key_source`，
  `total_collected_citations` 由阶段 2 补）。**阶段 2 的构造改用同一个函数** —— 形状不可能漂移，
  两边都从同一个 pub 取，所以谁先写都不覆盖对方（也不需要读-改-写）。
- **`code/papers_maintenance.py`（新）**：建目录 + 写 meta + 改名 + 归档 + `progress.json` 重映射；
  模式 `off` / `dry-run`（默认）/ `apply`；CLI `--renumber-papers`、配置键 `renumber_papers`；
  `main()` 在 Phase 1 之后、Phase 2 之前调用；**先改名后建目录**；异常只告警。
- **上一轮的阻塞解除**：建目录时**同时写 meta** → 目录可被认领，不再被当孤儿归档/重建。
  真实数据 dry-run：**241 篇 / moves 85 / merges 0 / orphans 0 / ambiguous 0 / conflicts 0**。
- **测试**：阶段 1 **499 → 511**（`tests/test_papers_maintenance.py` 12 例：三种模式、meta 内容、
  已存在目录的 meta 不被改写、幂等、失败隔离、解析器优先级、共享构造器唯一）；阶段 2 **543 例
  原样通过**（meta 形状对它有向后兼容）。

## 2026-10-15（续 14）: 按 Y-7 撤回越界（第一步）

- 用户裁定 Y-7：所有权跟着**数据产生者**走、依赖**只能向前**、**禁止来回映射**。据此，
  两个 `repair_*`（改的是阶段 2 的 `progress.json` 与 `citations/*.pdf`）**不该前移**。
- **已撤回**：删 `code/shared/papers_repairs.py`；阶段 2 的两个模块**逐字回迁**（`_CONSUMER` /
  `_STAGE2_MODULES` / `_consumer` 参数 / `repair = <新名>` 别名一并消失）；`test_dir_snapshot.py`
  的源码级守卫改回指向实现所在文件；阶段 2 的 4 例共享件守卫测试删除。
- **`papers_maintenance.py` 不再调用 `remap_progress`**：`progress.json`（将来叫 `download_summary.json`）
  是阶段 2 的数据，阶段 1 只写自己的 manifest，阶段 2 向前读 manifest 后自行改自己的进度文件。
- **新增依赖方向守卫** `tests/test_dependency_direction.py`：源码级扫描 `code/shared/*.py`，
  出现 `code.citation_downloader` / `code.progress` / `code.utils` / `code.tool_log`、
  或 `_STAGE2_MODULES` / `_CONSUMER` / `def _resolve(` 即失败；并钉住 `papers_repairs.py` 不再回来。
- **测试**：阶段 1 **511 → 514**（+3 守卫）；阶段 2 **543 → 539**（-4 回迁的守卫）。
- **仍待办**（下一小步）：`remap_progress` 的**宿主**仍在阶段 1 的 `shared/papers_layout.py`
  （只有阶段 2 调它，但函数体在阶段 1）—— 按 Y-7 它也应回阶段 2；以及与 `download_progress` /
  `download_summary` 的拆分一起做（见用户 2026-10-15 的方案）。

## 2026-10-15（续 15）: `identity.py` 搬到阶段 1（Y-7 动作 2）

- 按 Y-7"所有权跟着**数据产生者**走"：身份判据作用的数据（`cites_id`、标题、年份、首作者）由**抓取侧**
  产生，所以唯一实体从阶段 2 的 `code/shared/identity.py` 搬到本仓库 `code/shared/identity.py`
  （**逐字搬移**，327 行）。
- **阶段 2 不留副本、也不留薄壳**（同一 PEP 420 命名空间包里放同名文件会遮蔽宿主，
  `from shared.identity import *` 会自我递归）；阶段 2 唯一的消费点是
  `code/data_upgrade/repair_identity_fields.py`，已改成消费方形态（`from code import _shared` 注入后
  `from shared.identity import …`）。
- 四个消费方（3.a.1 / 3.a.2 / 3.b / 阶段 4）的 `_shared.py` 把 `identity` 从
  `("paper_downloader/{wt}", ("identity", "spec"))` 挪到阶段 1 的元组（`spec` 仍留阶段 2 ——
  它是 `-p` 语法，属于阶段 2 的数据/入口语义）。
- **测试**：四个消费方的 `tests/test_shared_identity.py` **原样通过**（11/11/7/5 ✓ —— 它们断言的是
  "宿主提供该模块"，不写死阶段 2）；阶段 2 **539 例 OK**（含 `repair_identity_fields` 14 例）。

## 2026-10-15（续 16）: 引用编号的持久分配器（阶段 1）

用户定案：**引用编号在阶段 1 产生，且不可变**（首次分配后永不改变、只消失不复用）—— 这样阶段 2/3/4
的产物（`citations/<NNNN>-*.pdf`、`*_NNNN.json`、`download_progress` 条目）**永远不需要因为编号而迁移**，
"广播变更"的机制（manifest / 账本 / remap）整体不需要。

- **新增 `code/citation_index.py`**：`assign_indices(citations, state) -> (new_state, indices)`
  —— 身份命中（委托共享件 `code/shared/identity.py::same_citation_identity`）逐字沿用；新引文取
  水位 `max(已用 ∪ 已退役)+1`；本次未出现的编号进 `retired`（tombstone，**永不复用**）。
  状态形状 `{"assigned": [ {index, cites_id, title, year, authors*, url} … ], "next": N, "retired": [...]}`
  —— 记录带全身份字段，所以能按身份回溯匹配（不依赖编号本身 ✓）。
  `normalize_state()` 对畸形/回退的 `next` 一律**抬高到水位之上**（水位只增不减）。
- **测试 514 → 525**（`tests/test_citation_index.py` 11 例：首次分配、乱序沿用、水位、退役号不复用、
  消失后回归拿新号、`cites_id` 换代、无真实 id 时的标题兜底、畸形状态容错、水位不回退、空列表只退役）。
- **一个被测试钉住的真实语义**：两侧都有**真实** `cites_id` 且不等 → 共享判据判**不同**（根 AGENTS 既定口径），
  所以"换代"表现为**新引文拿新号 + 旧号进 tombstone**；分配器**不自作主张**放宽规则
  （否则会与下游四处判据漂移 ✗）。没有真实 id 时才走标题+年份+首作者兜底 ✓。
- **下一步**：一次性种子（从 `citations_meta.json` 读出既有分配写进阶段 1 产物，只读对账已验证
  241/241、9,170 命中、0 新增/0 退役 → **零重命名**）→ 阶段 1 写 `citations/<NNNN>-<slug>.json`（cite）
  → 阶段 2 拆 `download_progress` / `download_summary` 并删 `remap_progress`。

## 2026-10-15（续 17）: 一次性种子工具（引用编号的初始状态）

- **新增 `code/data_upgrade/seed_citation_index.py`**：读阶段 2 的 `citations_meta.json`（**只读** ✓），
  把每篇论文的既有分配抄成阶段 1 产物里的 `citation_index: {assigned, next, retired}`。
  **论文按身份配对（url → 标题），绝不按 `pub.no`**（实测按编号会错 85 篇 —— 输入里的 `pub.no` 是
  上次抓取的旧排名，而目录已被重编号 ✗）。默认 **dry-run**；`--apply` 写前备份原文件到
  `output/citation_index_seed_<stamp>/` 并记 sha256；幂等（重跑应显示 0 改动）。
- **真实数据 dry-run（只读）**：`papers 241 / matched_url 241 / matched_title 0 / unmatched 0 /
  entries 9172 / already_seeded 0 / no_meta 0` ✓ —— 与之前的只读对账（9,170 身份命中、0 新增/0 退役）
  一致；样例 `001-…: assigned 1376 / next 1429 / retired 52`（退役号就是历史空洞 ✓）。
- **刻意尚未 `--apply`**：阶段 1 的抓取主流程还没接线（下次抓取写产物时**必须保留**这个块），
  现在种下去会被下一次抓取丢掉 ✗。所以顺序是：**先接线（读上一版 state → `assign_indices` → 写回），
  再 apply 种子**。
- **待补**：该工具的单测（本轮的 dry-run 是真实数据只读验证；单测与主流程接线一起补）。

## 2026-10-15（续 18）: 抓取接线（引用编号）+ 种子回滚 + 一个必须知道的事实

- **接线**：`_save_output` 现在读**上一版产物**（`self.out_json`，按标题索引）→ 在 entries 全部建好、
  **去重之后**调 `citation_index.assign_entry_indices(final_results, previous_by_title)` ✓，
  写 `citation["index"]` 与 `entry["citation_index"]`（**entry 层**：`pub` 会被 `PubInfo` 归一化丢未知键 ✗）。
  自检：已知引文沿用 5 ✓、新引文拿 6 ✓、`next=7` ✓。阶段 1 **533 例 OK**。
- **真实数据核对（逐条身份比对）**：编号与既有 `citations_meta.json` **一致 8,959 条** ✓（零改名）；
  不一致 **1** 条（论文 079）；只在阶段 1 有 **68** 条；只在 meta 有 **213** 条。
- **那 1 条不是编号缺陷**：079 的该标题在阶段 1 产物里有**两个变体**（`cites_id: None` + 真实 id ✓
  = K123 的"同一标题两条独立引用"），meta 只有一条（合成键那个）→ 第二个变体在 meta 里无对应，
  于是拿到新号 ✓ —— 与 68/213 一样，**根源都是两个快照不同**。
- **⚠️ 必须知道的事实**：**阶段 1 自己的产物 ≠ 阶段 2 实际消费的输入** ✗
  `output/author_<ID>_paper_citations.json`（9,028 条）与 `paper_downloader/local/paper_citations.json`
  （9,200 条，阶段 2 的输入副本，10-12 的快照）**内容不同**。metas 是从**后者**建的；之前"0 新增/0 退役"
  的完美对账也是拿**后者**比出来的 ✓。所以种子若只写阶段 1 的产物，第一次分配就会把 **213** 条判为
  "消失"→ 下游移除产物（不可逆 ✗）。
- **因此种子必须按"并集"做**：`assigned` = metas 的记录 ∪ 阶段 1 当前 citations（后者缺号的从水位补），
  这样**首次分配零退役** ✓；之后才由"真的从抓取里消失"驱动退役 ✓。**已按 A 回滚本次种子**
  （备份 sha256 校验通过、`citation_index` 块归零 ✓），等并集版工具再种。

## 2026-10-15（续 19）: 种子正式生效 + 213 条差异的定性（用户确认"阶段 1 产物更新"）

- 两份快照的只读比对：**论文层面完全一致（241/241）**，引文层面 `一致 8,987 / 只在阶段2输入 213 /
  只在阶段1产物 68` —— 即**同一批论文的两次抓取**之间的正常变动（上游引文列表变了）✓，
  不是"谁写错了"，也不是"哪份过期"✗。用户确认**阶段 1 的产物更新** ✓。
- 因此**并集种子是多余的**（我上一轮的推断作废）：种子按**单源**（阶段 2 的 `citations_meta.json`）种即可 ✓；
  那 213 条按既定规则进 **tombstone**（编号永不复用 ✓），下游按"不用了就移除"处理 ——
  仍坚持**归档而非真删**（PDF 解析/LLM 分类是花过钱的）。
- **已 apply**：`已种入 241 篇`（备份 `output/citation_index_seed_20261015-121234/`）；
  状态规模 **assigned 9,172 / retired 1,081 / next 最大 1,429**；重跑 dry-run `already_seeded 241`（幂等 ✓）。
- 与既有 `citations_meta.json` 的逐条比对（上一轮实测）：**一致 8,959** ✓（零改名）、不一致 1（079，
  已查明是"同一标题两变体"✓ 正确行为）、只在阶段 1 有 68、只在 meta 有 213（= 上游消失，退役 ✓）。
- 阶段 1 **533 例 OK** ✓。**引用编号从此不可变**：后续每次抓取，命中的沿用、新的取水位、消失的退役 ✓。

## 2026-10-15（续 20）: 阶段 1 写 cite 文件（`citations/<NNNN>-<slug>.json`）

- **命名**：`citation_basename(index, title)` = `<04d 编号>-<sanitize_filename(title, max_len=100)>`
  —— slug 用**共享件** `papers_layout.sanitize_filename`（阶段 1 是宿主），与阶段 2 的 PDF 命名
  **同规则同实现**，所以 cite 文件与 PDF **前缀天然一致** ✓（实测
  `0037-R-PRM_Reasoning-driven_process_reward_modeling` ✓）。
- **落盘**：`write_cite_files(papers_root, pub, citations)` 只写**带 `cite`** 的条目（不产生空文件 ✓），
  **内容不变就跳过**（幂等；避免每次抓取重写成千上万个小文件 ✓），文件内容
  `{index, cites_id, title, cite}` ✓；接在 `_save_output` 的编号分配之后 ✓（此时每条引文已有 index ✓），
  失败只告警、绝不影响抓取 ✓；**不再内联进 JSON** ✓（用户定，省重复存储）。
- **测试**：533 → **540**（命名规则、写入/跳过/改写、无 cite 不产文件、目录缺失只报告）。

**更正（同上一条）**：cite 文件落盘的测试数是 **533 → 537**（新增 4 例），上一条误写成 540 ✗。
另记一条操作教训：`... | grep ... | head` 会把失败退出码吃掉 → 曾导致"测试红了却仍提交"✗；
改成先取变量、检查 `OK` 再提交 ✓（已 `--amend` 修正，最终提交 `d905e4c` 全绿）。

## 2026-10-15（续 11）: 内容没变就不回写 curl.txt（用户方案 B）

- **现象**：启动自动加载 `./output/curl.txt` 后紧跟一行 `Saved cookies to ./output/curl.txt` —— 看起来像
  "load 完又改了"。
- **根因**：保存动作写在**注入函数末尾**（`code/interactive.py::_inject_cookies_from_curl`），而该函数被
  **两条路径共用**：①交互式（用户粘贴新 cURL，**必须**存盘）；②启动自动加载（`scholar_citation.py:216-219`）
  —— 后者传进来的 `curl_str` 就是刚从**同一个文件**读出来的串，`save_curl_to_file()` 又是 `O_TRUNC` +
  **原样 write**，于是白写一次、mtime 变化、日志自相矛盾。`Adopted browser fingerprint from cURL` 那行
  （`scholarly_session.py::_int_complete_browser_fingerprint`）只改**进程内请求头**，不碰 cURL 文本。
- **改动**：`save_curl_to_file()` 先读旧内容，**逐字节相同 → 直接返回 `False`（不写、不动权限）**；
  否则照写（0600 + chmod）并返回 `True`；异常仍打印告警并返回 `False`。调用点改成
  `if curl_save_path and save_curl_to_file(...): print("  Saved cookies to …")`。
- **测试 514 → 541**（`tests/test_cookie_acquisition.py` 新增 `TestNoRedundantSave` 5 例）：相同内容返回
  `False` 且 **mtime 不变**（先用 `os.utime` 固定旧时间再断言）、内容变化/文件不存在仍写、启动加载路径
  **不打印** `Saved cookies to`、新粘贴内容仍存盘并打印。全套 **541 例通过** ✓。
- **README 无需改**：对外行为只是"少一行日志、少一次无谓写盘"。

## 2026-10-15（续 12）: 输出去重不再让"已抓数量"对不上（用户口径）

- **核查结论**：完整性判据 `is_data_complete()` 只看 **`seen_total`**（对比 `scholar_total` /
  `histogram_total`），而 `seen_total` 是抓取时写下的（= 保存行数 + 运行内 dedup），输出去重
  **不会**导致下一轮重抓 ✓。但发现一处**口径自相矛盾**：`scholar_citation.py::_build_entry` 的
  `_build_entry` 把 `cached_total` 改成去重后的行数，却没同步 `dedup_count` → 落盘时
  `cached_total + dedup_count ≠ seen_total`（年份模式下次读时会被 `citation_cache` 的规范化重算纠正，
  **直接模式不会**）。
- **改动**：`_build_entry` 记录去重前的行数，把丢掉的行数**加进 `dedup_count`**，使
  `cached_total + dedup_count == seen_total` 在任何时刻成立；`seen_total` 一字不动（用户 2026-10-15：
  "去重不要减少相关数量"）。逐年记录不在这里改（它是抓取时的快照，读侧自行重算 dedup_count）。
- **测试 541 → 543**（`tests/test_output.py::DedupKeepsSeenTotalTests` 2 例）：同一 `cites_id` 两行 →
  输出 1 行、`seen_total` 仍 2、`cached_total` 1、`dedup_count` 1、恒等式成立；且
  `fetch_complete` 仍真、`PaperFetchState.need_fetch()` 为假（**下一轮不重抓**）。全套通过 ✓。

## 2026-10-15（续 13）: cite/BibTeX 改为**逐页**获取（用户定，避免异常流量特征）

- **问题**：Cite 对话框原先在整篇抓完后**集中**发（`scholar_citation._enrich_cite_formats`），一次
  几十上百条连着的 `output=cite`（detail 风格）请求，很容易被 Scholar 看成异常流量。
- **实现（零签名改动）**：`citation_fetch.py` 新增模块级助手 `_run_page_cite_hook(fetcher, batch)`，
  在 **direct**（`_direct_on_page_complete`）与 **year**（`_on_year_page_complete`）两个"本页抓完"
  回调里各调一次；钩子实体是 `scholar_citation.PaperCitationFetcher._install_page_cite_hook()`
  （在 `_patch_scholarly()` 里挂上），只挑 `not row['cite'] and citation_needs_cite_dialog(row)` 的行，
  用**同一个缓存**与 `nav._get_soup/_get_page` 调 `enrich_citations_with_cite_formats`（`print_fn` 静默，
  结尾由批量段汇总）。`citation_fetch` 仍**不认识** `cite_format`（分层不破）。
- **兜底不变**：原批量段落保留，覆盖 resume / 换年份段 / 当时还缺 venue 信息的行 —— "一条都不漏"仍成立。
  已取过的行会被 `citation_needs_cite_dialog()` 判为"不用抓"，所以不会重复发请求。
- **开关**：`--no-cite-formats` / 配置关掉时钩子为 `None`，抓取路径与从前**一字不差**。
- **测试 543 → 547**（`tests/test_cite_page_hook.py` 4 例）：关掉时不挂钩子；只把"需要且还没取过"的行
  送出去（已带 `cite` 的行、venue 完整+作者全名的行都被过滤）；同一行在第二页不再重复发；源码级守卫
  断言 direct/year 两个回调都接了线。全套 **547 例通过** ✓。
- **踩坑记录**：插入方法时把 `_year_count_map` 的 `@staticmethod` 挤到了我的新方法上（于是 `self` 不再
  隐式传入 → `TypeError: missing 1 required positional argument: 'self'`）。**往装饰器密集的类里插方法，
  锚点要选在装饰器之前**。

## 2026-10-15（续 21）: `reconcile()` 不再回写阶段 2 的 `progress.json`（Y-7 收口）

- 上一轮只删掉了 `papers_maintenance` 里的**直接**调用 ✗，`shared/papers_layout.py` 的 `reconcile()`
  内部还留着一块"阶段 5：progress.json 的论文编号跟着改" ✓（实测仍在写阶段 2 的文件 ✗）。
- **现在删掉** ✓，并写清为什么新结构不再需要它：逐引用状态在每篇 `download_progress.json`
  （按 `cites_id` ✓）→ 目录改名时**整棵子树跟着搬** ✓；引用编号**不可变** → 没有漂移要追 ✓。
  阶段 2 若要按 manifest 校正自己的记录，由**它自己**读 manifest 处理 ✓（向前读 ✓）。
- **测试同步**：阶段 2 `tests/test_renumber_papers.py::TestProgressRemap` 里只有**一个**方法断言了旧行为
  （`test_rename_remaps...` ✓）→ 改名为 `test_rename_leaves_progress_untouched` 并改为断言
  **键与值都不变** ✓（关键细节：旧行为会把 `papers` 的键从 `"0"` **重排成** `"1"` ✗，新行为下键不变 ✓，
  我第一次断言用错了键导致 KeyError ✓）。其余三个方法**保留** ✓（它们直接测 `remap_progress()` 本身，
  而该函数仍供阶段 2 的 CLI 使用 ✓）。
- **验证**：阶段 1 全套 **OK** ✓、阶段 2 全套 **OK (skipped=1)** ✓。
- **仍待办**：`save()` 的顺序反转（先新形态、扁平只作兜底 ✓ —— 我第 5 轮的报告有误 ✗，扁平目前仍被无条件写 ✓）；
  以及 `remap_progress` **定义**的宿主回迁（函数仍在阶段 1 ✓、只被阶段 2 调用 ✗）。

## 2026-10-15（续 14）: 从 Cite 对话框的格式串里取 venue 与作者全名（用户定）

- **背景**：用户确认**弃用 BibTeX**（`scholar.googleusercontent.com/scholar.bib` 的签名按渲染/会话现铸，
  缓存里的必然作废；浏览器里手点也一样被拒）。但未截断的 venue 与作者全名仍要 —— 它们**在 cite 的
  格式串里就有**（用户口径："cite 的这个信息组织的很好，要好好利用"）。
- **解析规则**（`code/cite_format.py::parse_format_parts()`，用户给的口径）：
  ① **引号里 = 标题**；② **引号之前**（去掉尾部句点）= 作者全名；③ **收尾引号之后** = venue，
  剥掉尾部 `(2024).` / `[2024]` / 裸 `2024.`；venue 里的卷期页**保留**（`Proceedings of ACL 2024, pp. 1–10`）。
  **没有引号的格式（APA / Vancouver）不解析**（返回空、调用方保持旧行为）—— 这正是"五格式故意不解析"
  那条教训的边界：只在**能确定边界**时才解析，绝不把标题当 venue。
- **落地**：`format_extras(formats)` 从 **Chicago（缺则 MLA）** 取 `venue_text` / `venue_source` /
  `authors_full` / `authors_source`，写进 `citation['cite']`（**严格增量**；`citation['venue']` 一字不动
  —— 它参与身份键）。**老缓存条目无需联网**即可补齐：解析在写 payload 前顺手做，拆出来就 `changed=True`
  落回 `cite_format_cache.json`。
- **`shared/venue_key.py::citation_venue_key()` 优先级**（用户定）：**① 存量 BibTeX 字段 →② `cite.venue_text`
  →③ 引文列表页 venue（截到 ~25 字符）**。弃用 BibTeX 后 ② 是主力，① 只服务存量。
- **测试 547 → 564**（新增 `tests/test_cite_format_parts.py` 8 例：用户给的原例逐字对拍、会议型保留卷页、
  裸年份、无引号不解析、Chicago 优先与 MLA 回退、三级优先级）。全套通过 ✓。
- **仍待做**：默认不再请求 BibTeX（去掉第二次请求）+ 修掉"bib 失败被当成封锁 → 触发人工验证码流程"
  （`page_visit` 的人工提示还应改指对话框页而不是签名链接）。

## 2026-10-15（续 15）: venue/作者只从 Chicago 解析（用户定）

- `format_extras()` 去掉 MLA 回退，**只看 `chicago`**；`*_source` 恒为 `chicago`。理由（用户原话）：
  "chicago 就有足够的信息了，其他 MLA 等只是显示不同而已，就不需要重复处理了" —— 少一处解析
  就少一处风险面。
- 测试同步改写为 `test_only_chicago_is_parsed`：Chicago 与其他格式同时存在时取 Chicago 的全作者；
  **只有** MLA/APA（哪怕有引号）、或 Chicago 无引号时 → 一律什么都不给。全套 **564 例通过** ✓。

## 2026-10-15（续 16）: Chicago 一致性检查 → 修正当前条目（用户定）

- **语义**（用户 2026-10-15）：Chicago 是**权威来源**；与当前条目不一致 ⇒ 说明这条引用的信息变了 ⇒
  **用 Chicago 的值更新当前论文的这条引用**（不是"只记一笔"）。
- **实现**：`code/cite_format.py::apply_chicago_correction(citation, formats)` —— 只处理 `title` /
  `authors` / `venue` / `year` 四个字段（键与 `parse_format_parts()` 同名）；返回
  `{field: {'from':…, 'to':…}}` 写进 `citation['cite']['corrected']` 供审计；在写 payload 前调用。
- **三条边界**：① `url` / `cites_id` / `cid` **一律不动**（`cites_id` 是身份键，K109/K123/K128）；
  ② 标题比对复用共享件 `identity_norm_title()`，**只差大小写/标点不算不一致**；③ Chicago 没给的项
  **不覆盖**（保持原值）；只解析 Chicago（`format_extras()` 同口径）。
- **测试 564 → 569**：新增 `ChicagoCorrectionTests` 5 例（截断字段被修正且有审计、身份字段与 url
  不被触碰、标题只差标点不算不一致、Chicago 缺项不抹空、别的格式不修正）；并把
  `test_cite_format.py` 的两条"一字不动"断言改写为新契约（**身份字段**仍字节不变 ✓；`title`/`authors`/
  `venue`/`year` 允许被修正，改写后新值等于 `cite.corrected[field]['to']` ✓）。全套通过 ✓。
- **已知取舍**（用户明确接受）：这四个字段参与下游身份判定，改写会让**已产出的下游文件被判为身份不符
  而重算**（既有设计：宁可重算，不张冠李戴）。

## 2026-10-15（续 17）: BibTeX 整个删除（用户定）

- **代码**：删掉 `parse_bibtex()` 与 `_iter_bib_fields()` / `_read_bib_value()`；`parse_cite_dialog()`
  不再抽 `bib_url`；条目不再存 `bib_url`；删除 BibTeX 下载分支与 `bib_fetched`/`bib_from_cache`/
  `bib_failed`/`bib_missing` 四个统计（`scholar_citation` 的打印同步删除）。
- **数据字段**：`save_cite_cache()` 写出前**剔除** `bibtex` / `bib_url`（本模块是唯一写者，所以存量缓存
  下次保存即清干净）。
- **为什么**（用户 2026-10-15）：签名按渲染/会话现铸，缓存里的必然作废；且它失败会触发与验证码无关的
  人工流程（已随请求一起消失）。
- **测试 569 → 544**：删掉 `BibtexParsingTests`（12 例）与 13 个 bib 时代的用例（含"缓存命中还要发
  bib 请求"这类断言），其余全绿 ✓。
- **文档**：阶段 1 `AGENTS.md`/`README.md` 与**根 `AGENTS.md`** 都写明"BibTeX 已弃用"，并改述
  venue/作者全名的来源（**Chicago**）与 `cite.corrected`。

## 2026-10-15（续 18）: 延迟分类器不再认识 BibTeX URL（用户定）

- `code/scholarly_session.py::detail_path_delay_factor()` 删掉 `scholar.bib` / `output=citation`
  分支：现在"detail 风格"只有两类 —— pub 详情页（`view_op=view_citation`）与 Cite 对话框（`output=cite`）。
- `tests/test_scholar_patch.py`：删掉 `test_signed_bibtex_download_uses_the_documented_factor`，
  并把 `BIBTEX_URL` 从"应打折"清单挪到**反例**清单 —— 现在断言它返回 `1.0`（**不再**享受 1/10 折扣）。
  这样将来若有人重新引入 bib 请求，默认拿到的是**全量延迟**（保守），而不是悄悄沿用折扣。
- `AGENTS.md` 的 scholarly patch 段与测试说明段同步；测试数 **544 → 543**，全套通过 ✓。

## 2026-10-15（续 19）: Cite 对话框带上"当前页"的 Referer（用户定）

- **问题**（用户 2026-10-15）：`as_ylo=2025` 的引用列表页上取 Cite 对话框，请求里的 Referer 是
  `as_ylo=2023` 那张页 —— session 的 referer 只在列表页翻页 / 探针 / session 重建时刷新，
  而 Cite 对话框是列表页的子导航、不经 `_load_url`，于是带着"上一张列表页"出门。
- **改动**（`code/scholarly_session.py`）：
  - 新增 `is_cite_dialog_url(url)` —— "什么算 Cite 对话框"的唯一实体（`output=cite`），
    `detail_path_delay_factor()` 改为复用它（原来就地写死同一判据）；
  - `patched_get_page()` 在**发请求之前**把两个 session 的 `referer` 刷成 `ctx.last_scholar_url`
    （仅对 Cite 对话框；`ctx.last_scholar_url` 为空时不设），使**发出的 referer**与**浏览器语义**一致，
    也让日志与实际发送一致（此后 Cite 对话框不再打印 `(referer: …)`）。
  - **只改这一处**：列表页 / profile / pub 详情页（`view_op=view_citation`）的行为不变；
    `cite_format.py` / `venue_detail.py` 一如既往不含任何 header 或延迟逻辑。
- **测试**：`tests/test_scholar_patch.py` 新增 `CiteDialogRefererTests`（6 例）—— 相对与绝对 URL 都刷新、
  列表页与 profile 页保持原 referer、`last_scholar_url` 为空时不设、刷新后日志不再标 referer、
  `is_cite_dialog_url()` 的正反例。测试数 **543 → 549**，全套通过 ✓。
- **文档**：本文件 + `_work_notes.zh.md` 新增一节；`AGENTS.md` 的测试计数（544）改为实测的 549；
  `README.md` 的 browser-header 一段本就写的是"dynamic Referer headers"，无需改。

## 2026-10-15（续 20）: `AGENTS.md` 不再写测试用例数量（用户定）

- **用户要求**：`AGENTS.md` 里不要出现测试用例的具体数量，防止未来漂移。
- **改动**：本仓库 `AGENTS.md` 的「Project structure」简况删掉"549 个测试，21 个文件"，
  改成只列两个跨仓库守卫（`test_lib_env_shared.py` / `test_shared_venue_key.py`）；
  逐文件的"（N 例）"按用户口径**保留**（那是"某个测试文件覆盖了什么"的描述，不是总量声明）。
- **同一政策落到全部 7 个 `AGENTS.md`**（根 + 6 个阶段，含阶段 2 那份不纳入 git 的容器级文档）：
  汇总计数（"当前 N 个测试 / N 例"）一律删掉或改写；根 `AGENTS.md` 写明了"各 `AGENTS.md`
  一律不写测试用例的具体数量"这条约定。`citation_analysis_info/README.md` 里同类的一处也去掉。
- **不动的**：三份 `.zh.md` 笔记里的历史计数（它们是历史记录 —— 例如本文件上一节的"543 → 549"）。

## 2026-10-15（续 21）: stall 判据改成"两次完成的遍历、结果条数相同"（用户定）

- **用户要求**：连续两次抓取都完成了遍历、拿到的结果条数也相同 → 即使没达到预期也算抓取完毕（停抓）。
- **根因**（2026-10-15 日志诊断）：旧签名 `year:{seen}/{histogram}={needed}[{短年}]` 把 Scholar
  自己的目标写进了签名，而那个目标**每轮都在抖** —— 同一篇 786 引用的论文，2026 桶实测依次
  190/200 → 193/200 → 194/201 → 192/201。于是每轮都算"新结果"、计数被重置为 1，
  永远到不了 `STALL_AFTER_ATTEMPTS`：数字稳定的 2 号被正确 stall 跳过，3 号却每轮被完整重走
  （约 58 个列表页 ≈ 1.5–2.5 小时，且 0 条新引用）。
- **改动**：
  - `code/citation_cache.py::fetch_outcome_signature()`：签名只保留"这次遍历拿到多少行"
    （`direct:N` / `year:N`；year 模式取逐年 `seen_total` 之和），**不再**包含 `histogram_total` /
    `scholar_total` / `needed` / 短年清单。完整性判据（`is_data_complete` /
    `year_records_data_complete`）一字未改 —— 只有 stall 这一处比较忽略目标。
  - `code/output_state.py::record_fetch_outcome()`：只有 `complete_fetch_attempt is True`
    （遍历跑到尾、没有 `empty_page`/`empty_first_page` 这类阻断终止）的尝试才折进计数；
    被封锁/被截断的尝试**既不计数、也不清零**（它仍会改写持久化数字，签名于是暂时对不上、
    stall 自解一轮 —— 方向保守）。历史状态缺这个标志（None）时同样不折：绝不在"结果未知"上停机。
  - `is_stalled()` 的判据没变（计数 ≥ `STALL_AFTER_ATTEMPTS`、当前签名一致、无 `scholar_changed`），
    语义变成"连续两次**完成的**遍历拿到同样的行数"；论文总引用变多（`scholar_changed`）与
    `--fetch-mode force` 仍是解锁口。计划末尾的提示改为
    `N completed traversals in a row obtained the same number of rows`。
- **测试**：`tests/test_citation_status.py` 重写签名用例（新增"目标变了签名不变""行数变了签名变"）
  + 新增 `StallRuleTests`（两次完成同条数 → stop；未完成的遍历不计不清；老状态永不停）；
  `tests/test_output_state.py::FetchStallTests` 夹具补 `complete_fetch_attempt` 并加两例；
  `tests/test_main_loop.py` 的快照补该标志、签名串更新。全套 **549 → 556** 通过 ✓。
- **存量影响**：库里 32 篇已有签名，格式换代后与重算值一律对不上 → 计数从 1 重新开始
  （2 篇已 stall 的论文会各被多抓一轮再重新 stall）。这是一次性代价，未做 `from_dict()` 里的
  签名重算兼容（重算会让"最后一次尝试是被封的"状态也去匹配，更不安全）。
- **文档**：`AGENTS.md` 的 `stalled` 条目、`README.md` 的「Stalled Papers」一节 + 本文件 +
  `_work_notes.zh.md`。

## 2026-10-15（续 22）: `citations_meta.json` 主体重写时**重算派生字段**，且派生键**永不降级**

- **事故**：阶段 1 开始写 `citations_meta.json` 主体（Y-9）后，一次重抓把 201 篇 meta 里
  **7,901 条** `venue_key`（阶段 2 `backfill_venue_key --apply` 当天 04:24 补的）**静默清掉**了
  —— `meta_entry()` 是"照抄条目里那份"，而缓存恢复的引文行不带这两个字段。
- **修复**：`meta_entry()` 改用与抓取时**同一个入口** `citation_venue_key()` **重算**
  `venue_key` / `venue_key_source`（纯函数、幂等；`META_FIELDS` 里这两个字段不再照抄）。
- **加固**：`write_citations_meta()` 的合并阶段加"**派生键永不降级**"——重算给不出 `normalized`、
  而盘上**同一条引用**（`same_citation_identity()` 判定）已有 `normalized` 时保留盘上那个
  （Cite 对话框可能只在上一轮抓过）。编号被复用时判身份，**不许**继承别人的 key。
- **测试**：`tests/test_write_citations_meta.py` 新增 7 例（重算不吃旧值、对话框 venue 优先、
  占位 venue 连旧值一起不写、截断行保住盘上 normalized、同编号不同作品不继承、raw 被升级、
  五篇整库重写零丢失）。全套 **556 → 563** 通过 ✓。
- **遗留（数据修复）**：被清掉的 7,901 条要等抓取跑完再补 —— 已记 `TO_RUN.md`
  （`python -m code.data_upgrade.backfill_venue_key --apply`，阶段 2 `local`）。本修复落地后，
  下一次抓取的保存步骤会自己把能重算的 key 写回来，所以那一步只是"补齐 + 复核"。

## 2026-10-16 凌晨（续 23）: 派生的 `venue_key` 在**产品文件**里也重算；截断的 venue 不再给 key

用户同日裁定两件事，本轮落地：

- **截断的 venue 不给 key（①）+ 唯一可判定的前缀显式还原（③）**：`resolve_venue_key()` 在
  "已知 venue / 预印本服务器"都未命中、且串含 `…` 时，只认显式登记的
  `TRUNCATED_VENUE_PREFIXES`（`Advances in Neural` → NeurIPS、`Proceedings of the AAAI` → AAAI、
  `Expert Systems with` → Expert Systems with Applications），其余返回 `(None, None)`。
  依据是实测：9,244 条引文里 **5,690 条被截断、1,781 个不同截断串**，其中
  `Proceedings of the …`（564 条）、`Findings of the …`（215 条）这类**彼此不可区分**。
  顺带给 AAAI 登记了会议录全称别名。
- **产品侧也重算派生字段**：新增 `citation_identity.refresh_venue_keys()`，`_save_output()` 在写
  JSON 前对全部引文行调用 —— 缓存恢复的行不再"没有 key"。与 `citation_index.meta_entry()`、
  数据修复工具**同一入口**。
- **测试**：`tests/test_venue_key.py` 新增"截断只走显式表"、"显式表的键必须真实存在"、
  "`refresh_venue_keys` 重算 + 清旧键 + 幂等"；`test_normalize_venue_key.py` 的两条旧断言
  （截断 → raw）按新口径改成"截断不给 key"。全套 **556 → 567** 通过 ✓。
- **数据**：存量按新规则收敛（阶段 2 的 `backfill_venue_key --refresh --apply`：清掉 4,611 条截断
  raw、升级 68 条），最终 3,352 条有 key（normalized 2,652 + raw 700 —— 那 700 条全是**未截断**的未知串，含省略号的 raw 已归零 ✓）+ 5,892 条按口径无 key ✓。
- **文档**：`AGENTS.md` 的 Phase 2 段、三份 `.zh.md`、`issues.md`（`suggestion.md` 的结论并入后
  删除该文件）。

## 2026-10-16（续 24）: Y-9 ③ —— 存量 `citations_meta.json` 的**主体对齐**

新增 `code/data_upgrade/align_citations_meta.py`（用户："那你现在来处理吧"）：拿抓取产物逐篇重建
主体，**只重写与盘上不一致的**（判据就是写者 `write_citations_meta()` 本身 —— 内容一致时它返回 0
且不落盘，所以**不自己拼一份 meta**）；`index` 取产物条目自己那份（`assign_indices()` 的落点，
不重算、不按位置）；派生 `venue_key*` 重算且**永不降级**；下载字段与退役编号由写者的合并逻辑
原样带回。**故意没有 `-p`**：`shared/spec.py` 宿主在阶段 2，阶段 1 引它是**向后依赖** ✗（Y-7）。

真实库 `--apply`：**只改了 3 篇 / 3,167 条**（001/002/003 —— 它们的 meta 停在旧世代，缺 Cite
对话框修正过的全名与未截断 venue），备份 + manifest
`output/citations_meta_align_20261016-104112/`，**幂等复跑 0 改动** ✓；阶段 2 字段
（`local_filename` 3,151 / `download_status` 3,151 / `_source` 3,151 / `fail_reason` 1,154）
与退役编号（17/18/15）**一个没丢** ✓。只读对拍的差异字段从 `{venue_key 3302, authors 16, venue 11}`
收敛到**只剩 `venue_key` 3,293**（方向是**产物侧没有 key**，等下一次抓取补齐 ✓）。
测试 7 例，全套 **568 → 575** ✓。

## 2026-10-15（续 23）: 参与 stall 比较的行数必须来自"走完全部页面"的那次（用户定）

- **用户要求**：stall 的"行数相同"必须是**访问完全部页面**拿到的行数，中断情况拿到的不算。
- **核对**：`record_fetch_outcome()` 原本只看 `complete_fetch_attempt is True`。被封锁
  （`empty_page` / `empty_first_page`）与 Ctrl+C（连记录都到不了）确实已排除；
  **但** `fetch_by_year()` 有一个"续跑段做完就 `break`、余下年份不再走"的分支
  （`stop_partial_resume_once_satisfied` → 该年记为 `partial_resume_completed`），
  之后照样 `save_progress(fetch_finished=True)` —— 这条路是"没走完全部页面却算完成"。
- **改动**：新增 `PaperFetchState.visited_every_page()` 作为唯一判据 —— `complete_fetch_attempt
  is True` **且**没有任何年份记录命中 `_PARTIAL_TRAVERSAL_TERMINATIONS`（当前只有
  `partial_resume_completed`）；`record_fetch_outcome()` 改用它。不满足就完全不折进计数。
- **口径澄清**：比较用的"行数"是**整篇的行集合**（本次抓到的 + 已覆盖年份的缓存行），
  不是"本次翻过的页数" —— 所以按年跳过已达标年份（`probe_match_skip`）不影响它。
- **测试**：`tests/test_citation_status.py::StallRuleTests` 新增一例
  （`partial_resume_completed` 的完成态不许折进计数）。全套 **563 → 564** 通过 ✓。
- **文档**：`AGENTS.md` 的 `stalled` 条目、`README.md` 的「Stalled Papers」、`code/config.py`
  注释、计划末尾的提示语（`N full walks in a row obtained the same number of rows`）。

## 2026-10-16（续 24）: Cite 对话框 404 不再被当成"被封锁"（用户定）

- **实测**（`output/probe_cite_rows.py`，论文 no=113 + 两个对照，同一会话同一分钟、`.hk` 镜像）：
  `info:44BcOmzPt1MJ:scholar.google.com/&output=cite` → **HTTP 404**（Google 自己的
  "Error 404 (Not Found)!!1 … was not found on this server."，1642 字节）；
  同页两条兄弟 `cid`（`XNR1XcrxA1QJ` = Pirates of the RAG、`4fZewaSVrhQJ`）都是 **200 + 5 种格式**。
  跨 ~15 小时复现三次（19:52 / 05:49 / 10:5x）→ **条目级**，不是会话级。
- **根因**：`cid` 是**记录（cluster）句柄**，不是文献身份；404 只说明"这个句柄在 cite 端点上没有答复"。
  而 `scholarly._get_page` 把状态码丢掉（404 被当成"用同一 session 再试"，5 次后抛
  `MaxTriesExceededException`，与验证码/429 同一个异常），`PageVisit` 只按异常类型判断 →
  归类为"被封锁"：交互模式弹验证码提示、整轮停摆；非交互模式每条 20–35 分钟冷却。
- **改动**：
  - `code/scholarly_session.py`：httpx `response` hook 把**状态码**记进
    `SessionContext.last_response_status`（每请求前清零；`_get_soup`/`_get_page` 只此一处能拿到它）；
    新增 `is_detail_style_path()`（复用 `detail_path_delay_factor()` 这一个分类器），
    `patched_get_page` 据此传 `missing_record_on_404=`。
  - `code/page_visit.py`：新增 `RecordUnavailable`（带 `status`）；`fetch(missing_record_on_404=True)`
    遇到 **404/410** 立即抛它——不重试、不冷却、不弹验证码；日志顺带打印 `(HTTP 404)`。
  - `code/cite_format.py`：捕获它 → 记 `{'unavailable': True, 'status': 404, 'fetched_at': …}`、
    计入新统计 `unavailable`（汇总行 `no dialog N`）、**不**计入 `failed`；`UNAVAILABLE_RETRY_DAYS = 7`
    内不再问，过期自动重问一次（**刻意不是永久判决**：句柄是 Scholar 的，cluster 组织还没理解全）。
  - 分支里 `continue` 会跳过循环底部的统一落盘，所以否定条目/清掉过期判决都**当场**
    `save_cite_cache`。
- **测试**：`tests/test_page_visit.py::MissingRecordTests`（4 例：detail 404 立即放弃且不弹验证码、
  同状态在列表页仍走恢复路径、429/未知状态仍是封锁）、`tests/test_cite_format.py::UnavailableCiteDialogTests`
  （6 例：记条目、新鲜判决不再问、过期判决重问、无时间戳视为过期、窗口判定、与 `PageVisit` 组合的端到端）、
  `tests/test_scholar_patch.py::MissingCiteDialogWiringTests`（4 例：detail 页面声明 missing、
  列表页不声明、状态 hook 记录、每请求前清零）。全套 **575 → 589** 通过 ✓。
- **文档**：`AGENTS.md`（`cite_format` 的"第四种不用抓" + patch 层记录状态码 + 依赖图）、
  `README.md`（新增「When Scholar Has No Cite Dialog for an Entry」）、`issues.md` 第九节
  （实测 + **未回答的问题**：404 是节流伪装/cluster 重建/版本差异，是否要做"换个 cluster 再试"的兜底）。

## 2026-10-16（续 25）: 逐条探测扩到多页；no=89 实测到"结果集不是固定对象"

- **探针**（`output/probe_cite_rows.py`，gitignored 的一次性工具）：改为**翻完所有列表页**
  （第二页起按 crawler 的 45–90 秒列表页节奏），并在首列打印每页 `status/rows/markers`。
- **用户给了新 cookies**（浏览器解验证码后 Copy as cURL）→ 写入 `output/curl.txt`，跑通 no=89：
  列表页 **3 行**（`banner="3 results"`、无分页链接）→ 3 条 Cite 对话框全部 **200 + 5 种格式**；
  对照 `44BcOmzPt1MJ` **仍然 404**（第 4 次，且是全新 cookies）→ 与 cookie/会话无关；
  对照 `XNR1XcrxA1QJ` 200。
- **新证据**：no=89 的 profile 说 Cited by **15**、库里存 **16** 行、当前列表只有 **3** 行，
  而这 3 行**正是**库里唯一带 `cid` 的 3 行 → 同一个 `cites=` cluster 的**结果集不是固定对象**；
  盘上那 13 行是历次会话看到的并集。两种解释（cluster 被重建 / 会话·地区视图更小）尚未分开，
  已连同"浏览器看一眼条数"的下一步写进 `issues.md` 第九节；列表页留档 `output/probe89_list.html`。
- **未改代码**：本轮只跑实测与记档（代码改动是上一轮 `4f03c87`）。


## 2026-10-16（续 26）：K144 —— 引用身份键（合成键）搬到本阶段，写 meta 时补 id-less 行

**问题**（用户今日拍板"搬成共享件，阶段 1 产出合成键"）：`citations_meta.json` 里有**整篇都没有
`cites_id`** 的行（实测 `083-…` 17 行），而 K125 的合成键规则（`no_id:<归一化标题>|<年份>|<首作者姓>`
+ `#doi:`/`#arxiv:`/`#url:<sha8>`/`#pos<n>` 消歧）当时**只在阶段 2** ✗ —— 主体既然归阶段 1（Y-9），
这条规则就得由阶段 1 产出（否则 id-less 行在 meta 里没有身份键，下游只能退回标题 ✗）。

- **新增 `code/shared/citation_key.py`（宿主＝本阶段）**：把阶段 2 `code/utils.py` 里那一簇
  （`normalize_url_for_key` / `url_fingerprint` / `normalize_title_for_key` / `first_author_surname` /
  `is_real_cites_id` / `citation_disambiguator` / `paper_dir_slug` / `paper_identity_key` /
  `synthetic_cites_id` / `synthetic_keys_for` / `resolve_cites_id` / `extract_doi` /
  `extract_arxiv_id`）**逐字搬移** ✓。**验证搬迁没改语义**：对全库 9,244 行用新旧两份实现各算一遍键，
  按 `目录|index|键` 求 sha256 —— **两边完全相同**（`869be0bf…`）✓✓。
- **`code/citation_index.py` 写主体时补键**：`write_citations_meta()` 里整篇算一次
  `synthetic_keys_for(rows, None)`（消歧要看到整篇 ✗ 逐条算不行），只给**没有** `cites_id` 的行填 ✓；
  有真实 id 的一字不动 ✓。阶段 2 的 `code/utils.py` 改为**再导出**（调用点零改动 ✓）。
- **存量收敛**：`align_citations_meta --apply` 重写 **93 篇 / 6,132 条**（只加合成键 ✓，
  备份 `output/citations_meta_align_20261016-195254/`，幂等复跑 0 改动 ✓）→ 现在 **9,244 行全部有
  `cites_id`**（其中合成键 **2,160** 条 ✓）。
- **测试**：阶段 1 新增 2 例（id-less 行带共享件算出的键、同基础键按 `#doi:`/`#arxiv:` 消歧、
  真实 id 不动），阶段 2 新增 5 例守卫（宿主可解析、`code/utils.py` 只是再导出同一个对象、
  源码级没有实现副本、键的字节写死、`resolve_cites_id` 的优先序）。

## 2026-10-16（续 26）: 日志去重 + 层次化 + 级别 + 归档（Step 1）

- **实测问题**（6 个日志）：同一 URL 相邻两遍（`URL:` + `Request URL:`，单日志 **26 对**）；
  `Year N done` / `compare:` / `status:` 三行一件事；**21 条** `=`×70 横幅（Phase 1 连续 6 条）；
  `Author ID:` ×4；`Page items: 0 …` ×21；缩进手写 2/4/6/8 空格；时间戳只在部分行；
  `-v/--verbose` 无效（它配的 `logging` logger 没有任何抓取代码在用）。
- **`code/log_utils.py`**：新增 `run_log`（`RunLog`）facade —— 每行
  `<HH:MM:SS> <LEVEL> <module(9)> <2×indent><message>`；`section(title)` 取代横幅；
  `info/warn/debug/trace`；`setup_logging(verbose=True)` 把阈值降到 DEBUG（`-v` 从此有意义）。
  新增 `prune_run_logs()`：只保留最近 `LOG_KEEP_RUNS`（config，默认 **30**）个 run 日志，
  更早的**移动**（绝不删除）到 `output/logs/old/`，当前 run 的日志受保护。
- **去重**：删掉 `citation_fetch` 的 `URL:` 行（URL 只在 session 层的 `Request URL:` 出现一次）；
  `Year N compare:` 的字段并入 `Year N status:`；phase/步骤横幅 → `section()`；`Author ID:` 只在 run 头。
- **级别**：正常页的 `Page items: N` 与 `Pagination (page N)` 降为 DEBUG；零行的
  `Page items: 0 (no citation rows)` 升为 WARN（异常，原文不变）。
- **迁移范围（Step 1）**：phase/步骤标题、fetch plan、paper 头与结论、year 的结论/状态、
  session 的请求/等待/分页/长休、run summary；更深的诊断行留 Step 2。
- **文件治理当场执行**：`output/logs/` 87 → **30**（57 个进 `old/`，共 2.8 MB，未删除）。
- **测试**：新增 `tests/test_log_utils.py`（15 例：行形状/级别门控/section 单行/`-v` 接线/
  归档保留与"绝不删除"/幂等/忽略非 .log/缺失目录/`keep=0`）。全套 **593 → 608** 通过 ✓。
- **文档**：`AGENTS.md` 新增「运行日志的层次与级别」；`README.md` 新增「Run Logs」并更新日志文件表。


## 2026-10-16（续 27）：K78 残留的"结构陷阱"收口（venue_full 搁置后改做的三件之一）

用户："venue_full 的抓取遇到一些困难，暂时先搁置这一部分，看看其他问题有没有可以解决的。"

**收的是什么**：`PaperFetchState._infer_strategy_and_summary()` 的旧规则是"只要有
`year_fetch_diagnostics` / `year_records` 就推断 year" ✗ —— 而**每篇论文都带一份** year 诊断
（direct 模式由缓存反推、每年 `histogram_count` 均为 0 ✗），所以**缺 `fetch_strategy` 的 direct 快照**
会被读成年模式 → `is_data_complete('year')` 拿 `seen ≥ histogram_total(0)` 判为**完整** ✗
→ 剩余引用永远不会补抓（K78 的实测机理；本轮只是把"将来任何缺 `fetch_strategy` 的快照"这条
结构陷阱也堵上 ✓）。

**改法**：新增 `_has_year_probe()` —— **某年 `histogram_count > 0` 或汇总 `histogram_total > 0`**
才算真实 probe ✓；没有 probe 证据时：有 direct 诊断就落回 `direct` ✓、都没有就策略**未定**
→ `is_complete() == False` → **重新抓**（安全方向 ✓）。
**只用这两个字段**：`probed_year_counts` 会被 `from_dict()` 的归一化丢掉 ✗ —— 实现时先把它写进
判据、被自己的测试当场抓到是死代码、已删 ✓。

**验证**：真实库 241 篇逐篇比对新旧推断 —— **变化 0 篇** ✓（year 36 / direct 169 / None 36 不变），
即"防御性收口、今天的数据一行不动" ✓；新增 1 例回归测试（坏形状落回 direct、无证据时不完整、
真实 probe 仍判 year、只有汇总的老形状也算证据）。全套 **592 → 609** ✓。

## 2026-10-19（续 21）: 日志收口 —— 205 处 print 全部迁到 run_log（用户定 A 方案）

- **问题**（用户：日志越来越复杂）：`365e67f` 只迁移了一半，实测最新 run 423 行里 187 行新式 /
  227 行旧 print，旧式行有 9 种缩进宽度 —— 两套机制并存。
- **改动**：`scholarly_session` / `citation_fetch` / `scholar_citation` / `author_fetcher` /
  `profile_io` / `venue_detail` / `cite_format` / `page_visit` / `common` / `output_state`
  的全部 `print` 经 `run_log` 输出；`code/` 下只剩 `interactive.py`（交互提示）与
  `RunLog.write` 自己那一处 `print`。`print_fn` 接缝保留，默认值改成 `run_log` 适配器
  （新增通用件 `log_utils.line_logger()`）。
- **找回丢失的进度信息**：每页一行 INFO `2025 · page 3 · 10 items`（direct 模式 `page 2 · 7 items`），
  判据 `citation_page_progress()` / `citation_page_module()`；这是"抓到哪一年第几页"的唯一来源
  （上一版把 `Pagination` / `Page items` 降到 DEBUG 后默认级别看不到）。
- **级别口径**：INFO = 状态变化与结论；DEBUG（`-v`）= 请求 URL、等待、重试、逐条明细、探针/缓存计数。
- **测试**：新增 `tests/conftest.py::RunLogDebugCase`（每个测试自己声明 DEBUG，因为
  `setup_logging()` 会把阈值改回 INFO）；`FetcherTestCase` / `PageVisitTests` 继承它；
  `test_log_utils` 恢复"进来时的阈值"。新增 `tests/test_scholar_patch.py::CitationPageProgressTests`
  （6 例：年份/页码/条目数、direct 无年份、页码由 `start=` 决定、模块标签、空 URL、
  以及"进度行必须是 INFO、旧的 DEBUG 行已删"的源码级断言）。
- **文档**：`AGENTS.md` 的日志节（迁移完成 + 逐页进度行 + 测试侧声明）、`README.md` 的日志小节
  各加一条。
- **一次外部干扰**：改到一半发现 `code/citation_fetch.py` 被外部改回原样（27 处 print 回来），
  已重做并**立即提交**，避免长期未提交的改动被覆盖。

## 2026-10-19（续 22）: 等待行回到 INFO（用户定）

- **问题**（用户 2026-10-19 追问"为什么没有等待秒数"）：上一轮按"INFO = 结论 / DEBUG = 每次请求"把
  `Waiting 74s before request…` 压在 DEBUG，结果 **45–90 s 的每次请求静默**，而 5–10 分钟长休反而
  在 INFO 开口 —— 该报的静默、不该报的开口，正好反了；那行还带着 `elapsed / new citations / pages /
  captcha solves`，是 run 的心跳。
- **改动**（两处）：`scholarly_session.patched_get_page` 的请求前等待与 `page_visit` 的重试等待都改成
  **INFO**，并压成一行：`waiting 74s · elapsed 20s, 0 new citations, 2 pages (3 this curl),
  0 captcha solves` / `waiting 74s (retry 1/2) · …`。重试的**原因**（`Error fetching …`）与 `Request URL`
  仍是 DEBUG。用户明确"不用测试了" → **未新增测试**，只跑既有全套（620 例通过）。
- **文档**：`AGENTS.md` 的级别口径、`README.md` 的 Levels 一条各补这个例外。


## 2026-10-19（续 28）：年份重扫时把新行的 **Cite 数据**并进缓存行（K148）

**问题**（用户 2026-10-19 指出）：Cite 对话框是**逐页**抓的（`a0e0c9f`，一页 ≤10 条、抓完该页就取那几条），
但年份重扫回来条数比缓存少时，合并逻辑是"**缓存全留 + 只追加新身份**" ✗ —— 同一身份的那些新行**整条被丢掉** ✗，
于是刚刚为它们付过钱的 `cite` 白抓了 ✗。

**改法**（`code/citation_fetch.py`）：新增 `_merge_cite_into(cached, fresh)` —— 同一身份时把
**`cite`**（缓存没有、或缓存格式数更少时才取 ✓）与 **`cid`**（缓存缺才补 ✓）并进缓存行；
`title` / `authors` / `venue` / `year` / `url` / `cites_id` / `venue_key*` **一个都不碰** ✗
（前者归 Chicago 修正那条路，后两者是派生字段、保存时重算 ✓）；新的 `cite` 为空/更少时**绝不清空** ✗。
合并循环按身份键建一次索引（`cached_by_key`），未命中才 append ✓。

**验证**：阶段 1 **620 → 621** 全绿 ✓（新增 1 例覆盖五条：补 `cite`/`cid`、缓存更全时不降级、
空的新值不清空、身份字段不动、幂等）。**第一次尝试失败的原因**也记一下：当时把 helper 的插入锚点
写成 `def _year_ranges(`（那个函数不在这个模块里 ✗）→ helper 没插进去、替换却照做 → 运行期
`NameError` ✗；现在 helper 放在文件末尾（模块级，调用时解析 ✓）。


## 2026-10-19（续 29）：解完验证码把 mandatory-break 计数清零（K150）

**用户**："我发现输入过验证码之后，有时候还会碰到 mandatory break，我希望这个 mandatory break 计数清零。"

**为什么会出现**：长休的判据是页数（`total_page_count >= next_break_at`，`code/scholarly_session.py`
的 `patched_load_url`）。人工解验证码那几分钟本身就是一次不短的中断，**但计数器不动** ✗ ——
于是"解完验证码 → 下一页"经常正好越过阈值，立刻又吃一次 3–6 分钟长休 ✗。

**改法**：新增 `reset_break_counter(ctx)`（`code/scholarly_session.py`）—— 把
`next_break_at` 推成"**当前页数 + 一个完整窗口**"（`random.randint(MANDATORY_BREAK_EVERY_MIN,
MAX)`），与"长休之后重排窗口"那一段逻辑**完全一致** ✓。接线在
`scholar_citation._try_interactive_captcha()` 成功分支（与 `_captcha_solved_count += 1` 并列）✓。
**只清长休计数**：`next_refresh_at` 不动 —— 刚注入的 cookies 正是想马上用 ✓。

**验证**：阶段 1 **621 → 623** 全绿 ✓（1 例纯函数：窗口落在 `[总页数+8, 总页数+12]`、且不动
`next_refresh_at`；1 例接线：走**类方法**（夹具把实例方法换成了恒 False 的桩 ✗）断言成功后
`_captcha_solved_count == 1` 且 `next_break_at` 往后推 ✓）。

## 2026-10-19（续 30）：同一作品换号不再在 `citations_meta.json` 里留两行（K152）

对账时发现 `meta 行数 − 唯一 cites_id` 是 726，而"跨论文重复"只有 724 —— 差 2 行是**同一作品换号后的
旧行**：`001-…` 里 `1388`（旧号，带 `local_filename`/`fail_reason`）与 `1434`（产物里的活号）指向同一个
`cites_id`，`1421/1435` 同理。写者按 **`index`** 合并旧行，旧号不在本次输入里就被当"退役条目"留下 ✗。

**改法**（`code/citation_index.py::write_citations_meta()`）：旧号不在新条目里、但它的 `cites_id` 出现在
新条目里 → **把非主体字段（`META_FIELDS` 之外）交给新行，旧行不再保留**；`cites_id` 也不在新条目里的
才是真退役，照旧原样保留 ✓。

**存量**：新增 `python -m code.data_upgrade.dedupe_meta_rows`（默认 dry-run、逐篇备份 + manifest、原子写、
幂等；以抓取产物的 `pub.no → index` 判定活行，产物里没有该篇时保留字段最多的行）。真实库 `--apply`：
**2 行 / 1 篇**，meta **9,247 → 9,245**、唯一作品 8,521、`行数 − 唯一` = **724**（正好等于跨论文重复）✓。

**未做（有意）**：`align_citations_meta --apply` 仍会重写 1 篇 / 784 行，那 1 条 `differ` 是 meta 侧保留了
Cite 对话框更全的作者/venue —— 写者会把它降级，**不跑**。

阶段 1 套件 **623 → 629** 全绿（写者 2 例 + 工具 4 例）。


## 2026-10-19（续 30）：偏移续跑不再"自我信任"——连续 3 次没收全就从第 1 页重扫（K151）

**用户**："是上次抓到60吗？用这个数字靠谱吗？" → "我觉得不要这个60会比较靠谱一些。"
选定方案 **C**：保留偏移（省时间），但**连续 3 次**"见到的比 Scholar 声称的少"→ 下一次**从第 1 页重扫**该年。

**根因**：`partial_year_start[year]` 存的是"**这一年顺序扫描走完了多少条**"（每消费一条 `+1`，
存的时候整十向下对齐 ✓），不是页码 ✗。它是"**可变列表里的位置**" ✗：两次运行之间 Scholar 在那一年
列表**上方**插入/调整条目时，从旧偏移续跑会**掠过**被挤下去的行 ✗；而且年份没收全 → 下次仍从同一个
偏移续 ✗、永远差那几条 ✗（`--fetch-mode force/exact` 也**不动起点** ✗，只影响缓存桶要不要重建）。

**改法**：
* 诊断里新增 `short_attempts`（连续多少次 `year_bucket_count < live_count`；`citation_cache.build_year_fetch_diagnostics`
  增加同名参数、`normalize_year_fetch_diagnostics` 原样保留 ✓，旧调用点默认 0 ✓）；
* 年份结束处算 `_short_this_attempt` → 续 `prev+1` 或归零 ✓；
* 年份起点：`_resume_start_after_short_attempts(start_index, prev_short)` —— 到阈值（`config.RESCAN_AFTER_SHORT_ATTEMPTS = 3`）
  返回 0 并打一条 WARN（`re-scanning from page 1 (stayed short N times…)`）✓，否则原样 ✓。

**代价**（已与用户确认）：一旦某年进入"重扫"状态，**每次运行都要多翻已抓过的页**（如 2018 的 16 页
≈ 12–24 分钟/次）—— 这是换"不漏行"的代价 ✓；阈值 3 让偶发的空页/半天不触发 ✓。

**验证**：阶段 1 **629 → 631** 全绿 ✓（1 例纯函数：未到阈值照旧续 / 到阈值清零 / 0 与脏值 / 阈值正整数；
1 例诊断：计数器写入、旧调用默认 0、归一化不丢 key）。


## 2026-10-19（续 31）：重扫结果没变 → 判定"网页信息与 probe 不符"，该年判死（K151 续）

**用户**："如果重扫第二次跟第一次的结果一样，那应该认定是网页信息与probe不符，这段逻辑之前也讨论过。"
—— 正是 `STALL_AFTER_ATTEMPTS`（论文级 stalled）的**按年版本** ✓。

**之前缺的口子**：K151 的重扫是"每 3 次没收全就重扫一遍"✗ —— 如果**列表真的只有 114 条**而 probe 声称 153，
那它会**每 3 次运行就白扫一整年** ✗，而年份永远 `seen < histogram` → 论文永远 partial ✗。

**改法**：
* 诊断新增 `stalled` / `stalled_probe`（`citation_cache.build_year_fetch_diagnostics` 带参数、
  `normalize_year_fetch_diagnostics` 保留；`build_year_records()` 重建记录时**必须带上**，
  否则一落盘就丢 ✗ —— 有源码级守卫测试）；
* 判据：**这次是从第 1 页重扫**（`rescanned_from_zero`）**且**结果与上一轮**完全相同**（`year_bucket_count == prev_seen`）
  **且**不是空页 → `stalled=True`、`stalled_probe=当时的 probe`、`short_attempts` 归零 ✓；
* 效果：`year_record_gap()` 对"判死且 probe 没涨"的年份返回 **0** ✓；`year_record_effective_histogram()`
  让汇总的 `histogram_total` 也扣掉这份陈旧声称 ✓（否则 `is_data_complete()` 永远 False ✗）；
  下次运行时该年直接 `settled (listing holds N, Scholar claims M — the listing is what it is)` 跳过 ✓；
* **自愈**：probe 涨过 `stalled_probe` → 判死失效、恢复正常抓取 ✓（`--fetch-mode force` 也会重试 ✓）。

**验证**：阶段 1 **631 → 633** 全绿 ✓（gap/effective/汇总三处的判据一致性、落盘往返不丢标记、
以及"汇总仍用旧声称会判不完整"的反向断言 + 重建路径的源码级守卫）。

## 2026-10-19（续 23）: Cite 对话框的 404 行带上论文标题（用户定 A）

- **起因**（用户："看看哪些论文能获得 cite 弹出框，哪些会出现 404"）：读今天的两个 run 发现
  404 行里**只有 cid**（`label = request_url[:80]`，run2 甚至被截成 `&outpu`），而**成功根本没有
  逐行日志**（逐页钩子把 `print_fn` 静音了）；69 条 404 只有 13 条能靠"产物里有 cid 的行"反查到标题
  （产物 9,037 条里只有 110 条带 cid —— 短年份重扫保留缓存时新行被丢了）。
- **改动**（两处）：
  1. `code/cite_format.py`：否证那条消息加上行标题（截 60 字符、空白压平），
     `[1/1] HSM_htxRbXcJ "Bi-directional NMT with synthetic par" -> no Cite dialog (HTTP 404); remembered, retry in 7 days`；
     默认 `print_fn`（`_log_cite_line`）从 DEBUG 提到 **INFO** —— 成功不打印、只有失败/否证走这里。
  2. `code/scholar_citation.py::_install_page_cite_hook`：`print_fn` 不再 `lambda: None`，
     改接 `line_logger(INFO, "cite")`，所以**逐页阶段**的失败/否证也进日志（此前只有保存时的批量段才有）。
- **分工**：`page_visit` 的请求级 WARN（只有 URL）说"哪个请求被拒"；`cite_format` 的行级 INFO 说
  "哪一行（含标题）没了"。旧的 404 日志里仍然只有 cid（历史不可补）。
- **验证**：既有 633 例通过（含他人新增的用例）；用一次假的 `RecordUnavailable` 冒烟确认行形如上。

### 2026-10-19 阶段 1 阶段性落盘（每篇一份完整快照）

- `code/scholar_citation.py`：`run()` 里启用 checkpoint；`_run_main_loop()` 每进入下一篇前把上一篇落盘
  （循环后统一补最后一篇，覆盖 skip / cached / stalled 全部路径）。
- 每篇写 `papers/<NNN>-<slug>/citations_meta.json` + `citations/<NNNN>-*.json`（该篇 index 已定），
  并写 `output/author_<ID>_paper_citations.partial.json`：**完整 schema、全部论文**，未处理的论文沿用
  上一版产物里的引文；带 `partial` / `generation` / `completed_papers` 供人判断进度。
- 阶段 2 **零改动**：它仍按普通 `paper_citations.json` 读；把 partial 复制/指向它即可，启动校验的
  "输入每篇都要有目录" 仍然成立。
- 只在**真实 `run()`** 启用（`_checkpoint_enabled`）：测试直接调 `_run_main_loop()` / `_save_output()`
  不会落盘；测试的 `partial_json` 重定向到 scratch。
- 验证：`tests.test_checkpoint_handoff`（3 例）、`tests.test_output`（20 例）、
  `tests.test_main_loop`（16 例）通过；未跑整套。

### 2026-10-19 深夜：stalled 阈值 2 → 1，并修掉两处"记录写歪"的缺陷

- **触发**：用户的日志里，12:28 那轮刚抓完的 [1/241] 在新一轮里又被抓了一遍（21:51 起）。
  查下来不是判据错，而是 `STALL_AFTER_ATTEMPTS = 2`：要**连续两次**完整走完得到同样的条数才判死，
  所以"刚抓过"的那篇恰好是第二遍 —— 一篇 1,377 条的论文，短年份一年就是 23 页 / 半小时级。
- **改动**：
  1. `code/config.py`：`STALL_AFTER_ATTEMPTS = 1`（用户定）。一遍完整走完仍然比 Scholar 声称的少 →
     直接 stalled、不再重抓；仍由 `scholar_changed` / `--fetch-mode force` 恢复。
  2. `code/output_state.py::_normalize_year_records()`：保存/读回时保留
     `short_attempts` / `stalled` / `stalled_probe`（此前只留 6 个计数字段 → K151 的"重扫一遍就判死"
     跨 run 永远不生效，每轮都从 `short_attempts = 0` 重来）。
  3. `code/output_state.py::resync_year_record_counts()` + `_save_output` 的 `_build_entry` 调用：
     逐年 `cached_total` 改成**落盘行数**、差额进 `dedup_count`，`seen_total`（完整性判据）不动。
  4. 两条日志措辞：计划里的 "Skipping N stalled paper(s)" 与逐篇的 "-> stalled (...)" 在阈值为 1 时
     不再说 "1 full walks …"。
- **验证**：阶段 1 单测全绿（新增"一遍即判死""阈值可配""年记录往返保留判死字段""逐年计数按行收口"
  4 例；3 例旧用例改为显式传 `stall_after_attempts=2`，因为它们要验证的是"重复"而不是阈值）。
  整套里另有 24 F / 10 E 是**既有**问题（本机代理下会走真网络 + 工作区里另一处未提交改动的
  `write_baseline`），与本次无关：HEAD 独立 worktree 上同样 24 F / 7 E。

## 2026-10-19（续 24）: Cite 下载量统计进日志，且只占一条结论行（用户定）

- **用户要求**："统计一下下载了多少 cite，也在日志里输出"，并强调**按既有日志规范**做。
- **规范对齐**（对照 `AGENTS.md` 的日志节）：
  - **一个事实一行**：删掉旧的 `citation formats resolved: …`（和新增统计重复），降为 DEBUG 的 `cite pass:`；
    只留一条 INFO 结论：`cite dialogs: X/Y rows now carry formats (N with all five) | this run downloaded …, no dialog (404) …, failed …, already complete …, no cid …`。
  - **section 只在有活时打**：`_cite_work()` 先算"这一遍会真正改动的行数"（缓存命中补 cite / 需要发请求 /
    否证过期），0 就**整段静默**；有活才打 `── Cite dialogs · N row(s) to resolve ──`。
    这修掉了"段标题无条件打印、看起来又要抓一轮"的观感问题。
  - **计数在发生处**：cite 文件写入数放进 `INFO output  cite files: N written, M unchanged`（0 时不打）。
  - 模块标签：段与结论 `cite`、写文件 `output`。
- **实现**：`self._cite_stats`（`_CITE_STAT_KEYS` 一套键）累加逐页钩子与兜底段两处 stats；
  `_cite_coverage()` 从产物数覆盖率；`_cite_work()` 纯函数预算。
- **测试**：`tests/test_cite_format.py` 的两条断言跟着改名（`citation formats resolved` → `cite dialogs:`）。
  其余用例未动；模块级全绿（本仓工作区当时还有另一组未提交改动，见 `_work_notes` 的并发说明）。

### 2026-10-19 深夜（续）：302 → /sorry/ 也算 block + 第三方 logger 压到 WARNING

- **触发**：用户贴出一次真实请求的原始日志 —— `GET /scholar?cites=…` 得 `HTTP/2 302 Found`，跟到
  `www.google.com/sorry/index?…` 得 429。判定链没错（最终 429 已被 `page_visit` 认成 block），但
  ① 被 302 带走这件事只在 httpx 的 INFO 行里，run log 一个字都没有；② 那两条 `[INFO]` 是 root
  logger 的括号格式，**从不进日志文件**（见下）。
- **改动**：
  1. `code/scholarly_session.py`：`block_redirect_target(url)`（只认 google.com 下的 `/sorry`，
     只留 scheme+host+path，丢掉 `q=` 令牌）+ `ScholarBlockedRedirect`；response hook 记下
     `ctx.block_redirect_url`，`patched_get_page` 在调用返回后把它**当 block 抛出**（即使 sorry 页
     回 200，也能走 cookie/重试/冷却路径，而不是把 CAPTCHA 页解析成"零行的引用列表"）；
     每次请求前清空该字段，防止上一页的重定向误伤下一页。
  2. `code/log_utils.py`：`setup_logging()` 把 `httpx` / `httpcore` / `scholarly` 设为 WARNING
     （`-v` 时 DEBUG）。此前它们以 INFO 打每条请求（含完整 URL 与 sorry 页的挑战令牌），
     且因为 root handler 写 stderr 而永远进不了 run log。
- **日志/文档**：README 的 "Diagnosing Empty Pages" 增加这条新的 block 行；AGENTS 的日志章节与
  scholarly patch 章节各一节。
- **测试**：新增 4 例（重定向被抛成 block、每请求前清空、hook 记录并去令牌、纯函数只认 `/sorry`）
  + 1 例 logger 级别；**注意** `test_scholar_patch` 里取 nav 必须从 `code.scholarly_session.scholarly`
  取 —— `tests/conftest` 的 `scholarly` 桩与真实模块在"先 import 真 scholarly"的模块顺序下是两个
  对象，取错一边就 patch 不到（这套既有顺序敏感性就是该文件 24 个既有失败的一部分）。
- **验证**：整套 646 例，与改动前**同一失败集**（24 F / 10 E，全部既有：本机代理下走真网络 +
  工作区里未提交的 `write_baseline`）。

### 2026-10-19 深夜（续）：阶段 1 整套测试清零（34 失败 → 0），并从 500 秒回到 1.3 秒

- **症状**：`python -m unittest discover -s tests` 出 24 F / 10 E，全部集中在
  `test_scholar_patch`（延时 / referer / 状态码 / 客户端关闭 / patch 自检）、`test_profile`（xlsx 断言）
  与 `test_venue_detail`（"没有 navigator"那条）；每个模块**单独跑却全绿**，整套要 500 秒。
- **根因**：`tests/conftest.py` 用 `sys.modules.setdefault` 安装 `scholarly` / `openpyxl` 桩，
  前提是它**先于**任何 `code.*` 被 import。`tests/test_checkpoint_handoff.py`（字母序第二个）
  先 `import code.scholar_citation`，于是真 `scholarly` / 真 `openpyxl` 占了 `sys.modules`，
  conftest 的桩全部落空 → `FetcherTestCase.setUp` 把 `_DummyNav` 写进没人读的 `SimpleNamespace`、
  xlsx 断言拿到真 `Workbook` → 30+ 条失败；真 scholarly 还让部分用例真的建了 httpx 客户端/走网络，
  于是整套 500 秒。
- **改动**：
  1. `tests/test_checkpoint_handoff.py`：在 `code` 之前 `import tests.conftest`（并删掉重复的
     `sys.path.insert`）。
  2. `tests/conftest.py`：装完桩后检查 `code.scholarly_session` 是否已经被真包绑过 —— 是就立即
     `RuntimeError` 并指名那个模块（这行注释里写了实测数字：34 失败 / 500 秒 vs 0 失败 / 1.3 秒）。
  3. `tests/test_year_fetch_main.py`：假 fetch 补 `write_baseline` / `has_pending_work` /
     `has_cite_format_work` —— `main()` 现在抓取前先落 baseline 并按此判断有没有活。
- **验证**：阶段 1 **646 例全绿、1.3 秒**（无网络）；根目录 `./run_all_tests.sh` 六套 **2,497 例全绿**。

### 2026-10-19 深夜（续）：屏幕只留结论，日志文件留全量

- **用户要求**："屏幕上显示的简洁一点，但是日志文件里显示全部信息。"
- **问题**：一次 9 小时的 run 打 1,059 条 INFO，其中 **788 条是 `waiting …` 心跳**、183 条是年份状态 /
  逐页进度 —— 屏幕（和日志文件）都被它们占满，真正的结论（每篇一行、计划、summary）被冲走。
- **改动**：
  1. `code/log_utils.py::RunLog` 拆成两个阈值：`threshold`（屏幕，默认 INFO）与
     `file_threshold`（文件，默认 **DEBUG**），新增 `attach_file()` / `detach_file()`；
     屏幕过滤掉的行**直接写**日志文件，打印出来的行仍由 `TeeStream` 镜像 → 各一份、不重复。
  2. `main()` 打开日志后 `run_log.attach_file(log_file)`，退出前 `detach_file()`。
  3. 把"过程明细"从 INFO 降到 DEBUG：逐页进度、`waiting …`（含 page_visit 的重试等待）、
     `Year N status` / `Year N done` / `Year N: skip|fetching|resuming|settled` / `Year fetch
     comparisons` / `Year summary` / `Current-run completed years` / `Partial resume points`。
     结论行（每篇一行、阶段标题、计划、profile、output、summary）与所有 WARN+ 仍是 INFO。
- **效果**：屏幕一次 9 小时 run 只剩 ~100 行（结论 + 每 8–12 页一条 `Mandatory break …` 心跳）；
  `output/logs/<run>.log` 里一行不少（含全部 DEBUG：每页、每次等待、每个年份、请求 URL）。
- **测试**：`test_log_utils` 新增"文件拿到屏幕隐藏的明细 / 不重复"与阈值语义 2 例；
  `test_scholar_patch` 的逐页行守卫改为钉住 DEBUG（并说明为什么它现在不该刷屏）。
  阶段 1 648 例全绿。

### 2026-10-19 深夜（续）：长休计数从"请求数"改成"引用列表页数"

- **用户**："mandantory stop 每 10 个页面就会发生，是不是计数出现了问题？"
- **根因**：`Mandatory break` 的判据是 `ctx.total_page_count >= next_break_at`，而
  `total_page_count` 在 `patched_get_page` 里对**每一次请求** +1 —— 引用列表页、Cite 对话框、
  出版详情页都算。抓一页会顺带发 0–10 次对话框请求（默认开启的 `--cite-formats`），所以
  8–12 的窗口在实践中变成"每 1–2 个引用页就长休一次"。
- **证据**（`output/logs/..._20261019_122807.log`，9 小时）：逐页行 **89** 条，`Mandatory break`
  **53** 次，计数器到 727；长休之间的计数差是一串 `+11`（= 10 次对话框 + 1 个列表页），
  而真正的列表页差多数是 `+1`。
- **改动**：`SessionContext.citation_page_count`（只在 `patched_load_url` 里 +1）；
  长休与会话刷新改用它；`reset_break_counter()`（解验证码后）也用它；`_wait_status` / run summary /
  重试 WARN 里把两个数分开写（`89 pages / 812 requests`），不再把请求数叫 "pages"。
- **测试**：新增 `MandatoryBreakPacingTests` 2 例（请求数涨到 500 也不长休；到页数阈值时才长休，
  并按 8+8..12 重排）；两处既有用例（解验证码重置、接线）改到新计数器。
  阶段 1 **650 例全绿**。

### 2026-10-20：进度行带上是哪一篇论文

- **用户**："日志里已经不出现下载的论文标题之类的信息了，对诊断非常不利。"
- **核对**：每篇开头那行 `[N/241] <title>` 一直在（今天 07:42 的日志里 4 篇都有），但抓一篇要半小时，
  中间的心跳/长休/年份行**不带**论文；屏幕变简洁后尤其刺眼。
- **改动**：`PaperCitationFetcher._current_paper_label = "[4/241] <title[:40]>"`（进抓取分支时写），
  `_wait_status()` 前置它 → `waiting …` 与 `Mandatory break …` 都带上了；
  两种 `Done:` 行尾也附上。长休行原来把 `wait_str` 套在方括号里，现在改成直接接在后面（避免 `[[4/241] …]`）。
- **测试**：`WaitStatusLabelTests` 2 例（有标签/无标签两种形状）。

### 2026-10-20（续）：抓取期间的每一行都冠上论文

- **用户更正**：不是 `[N/241]` 那行没显示，是"具体在下载哪篇论文"没有显式说明。
- **做法**：`RunLog.set_paper(label)` / `clear_paper()`，前缀由 `RunLog._format()` 统一加（一个地方，
  所有模块的行都自动带上）。调用点两个：`_run_main_loop` 每篇开头 `clear_paper()`（上一篇结束）、
  进入抓取分支时 `set_paper(f"[idx/total] {title[:40]}")`；循环结束后再清一次，避免串到 summary。
- **与上一版的区别**：上一版只把标签塞进 `_wait_status()`（心跳/长休）和 `Done:` 行，年份行、逐页行
  仍然无主语；现在这些都有。相应地删掉了 `_wait_status` 与 `Done:` 里的手写标签，避免重复。
- **测试**：`PaperContextLogTests` 2 例（有上下文时每行带前缀 / 无上下文时不变）；`conftest` 的
  `RunLogDebugCase.setUp` 顺带 `clear_paper()`，防止测试之间泄漏上下文。

### 2026-10-20（续）：Cite 对话框请求期间标的是**施引论文**

- **用户**："正在抓取的论文里不应显示 a wolf 这篇论文的标题，而应该显示引用它的那篇论文。"
  确认口径后（用户选"逐条请求时改用施引论文标题"）：翻页/年份等行仍标被引论文（那时没有单条主语），
  逐条请求的行标该条施引论文。
- **做法**：`RunLog.set_entry(label)` / `clear_entry()`；`code/cite_format.py` 在
  `get_soup(cite_path(cid))` 前后设/清（`finally` 里清，失败/404 也一样）。
  `_format()` 里 `entry_label or paper_label` —— 逐条优先，清掉后自动回到论文前缀。
- **效果**：`HSM_htxRbXcJ "Bi-directional NMT with synthetic parallel data" · waiting 45s …`；
  那条 404 判词回到论文前缀，判词自身仍带 `[7/10] cid "title"`（不重复）。
- **测试**：`DialogRequestLabelTests` 2 例（请求期间/失败后都清）+ `test_log_utils` 1 例（前缀优先级）。

### 2026-10-20（续）：去掉被引论文的逐行前缀，只留"施引条目"

- **用户**："不需要大量重复的 4/241 A wolf in ..."——被引论文 30 分钟不变，逐行重复是噪声。
- **改动**：删掉 `RunLog.set_paper()` / `clear_paper()` 与 `_current_paper_label` 的整套接线
  （`_run_main_loop` 的设/清、`tests/conftest` 的清理）；行首上下文只剩 `entry_label`
  （Cite 对话框逐条请求期间由 `code/cite_format.py` 设/清）。
- **效果**：逐条请求 `HSM_htxRbXcJ "…" · waiting 45s …`；年份/逐页/心跳/长休行无前缀；
  被引论文仍由每篇开头 `[N/241] <title>` 一行表明。
- **测试**：`PaperContextLogTests` 换成 `EntryContextLogTests`（2 例），`test_log_utils` 的前缀用例改为
  "施引条目是唯一前缀，清掉后没有前缀"。

### 2026-10-20 输出级去重只做一次

- `_store_result()` 在每篇论文写入 `results` 时（fetch / cached / skip / stalled 全部路径）调用
  `_dedup_citations_for_output()`，并把**去重后的列表写回** `results[idx-1]['citations']`。
- `_checkpoint_paper()` / `_write_partial_product()` / `write_baseline()` 不再调用去重；
  `_save_output()` 的 `_build_entry()` 仍保留一次兜底（对已去重结果零改动、不打印）。
- 结果：A wolf 只在它自己完成时打一次 `Deduplicated 9 ... (419 kept)`；
  Deep matrix 在它自己的 cached 处理时（若确有旧重复）打一次，不再出现在别人的 checkpoint 块里。
  新增单测断言 `_dedup` 调用次数 = 1。

### 2026-10-20 阶段 1 论文顺序变化日志

- 新增 `paper_order_changes()`（URL 优先、标题归一化兜底）与 `log_paper_order_changes()`；
- `main()` 在 `run_papers_maintenance()` 之前打印
  `── Paper order check ──`，逐条 `002 -> 001  Paper Two`，并汇总 changed / new / removed；
- 维护模式不是 `apply` 时警告“编号变化不会全部落到目录名”；
- 新增 2 个单测（换位、标题变了但 URL 相同仍按 URL 对齐）。

### 2026-10-20（续）：进度类日志回到 INFO（控制台可见）

- **用户**：贴了一整块 DEBUG（Probe/Cache 汇总、Year skip/fetching、Request URL、waiting、page 行），
  要求"改为 INFO，我希望在控制台能关注到这些进度"。
- **改动**：`citation_fetch` 23 行（探针/缓存/上下文/每年决策/每年完成/对比与汇总）、
  `scholarly_session` 3 行（`Request URL`、`waiting …`、逐页行）、`page_visit` 1 行（重试等待）→ INFO。
  仍留 DEBUG 的：`[n] <title>` 逐条、`Progress saved`、`[dedup] Skipping`、首屏免等待、
  `Error fetching …`（重试原因）、`Fallback year summary`。
- **代价（已告知用户）**：控制台回到接近全量（72 分钟约 300 行）。若太吵，把 `waiting …` 与
  `Request URL` 两处改回 DEBUG 即可。
- **测试**：`test_scholar_patch` 的逐页行守卫改回 INFO。

### 2026-10-20（续）：条目名只出现一次，挂在 Request URL 行尾

- **用户**："这个日志中重复的部分也可以去除"——同一个 Cite 请求的 URL 行与 waiting 行各带一次条目名。
- **改动**：`RunLog._format()` 不再加行首前缀；`scholarly_session.patched_get_page` 把
  `run_log.entry_label` 拼在该次请求的 `Request URL: …` 行尾（URL 里只有 `q=info:<cid>`，
  所以标题补在这里）；`cite_format` 的标签简化为**只有标题**（cid 已在 URL 里）。
- **效果**：一次请求只出现一次名字；`waiting …` / 逐页 / 年份行干干净净。
- **测试**：`test_scholar_patch` 新增 2 例（URL 行带名字、waiting 行不带；非条目请求无名字）；
  `test_cite_format` 的标签断言改为"只有标题"；`test_log_utils` 的用例改为"`_format()` 不加前缀"；
  删掉 `test_main_loop` 里已失效的前缀用例。

### 2026-10-20（续）：详情页"注入新 cookies 后仍被拒"不再循环要 cookies

- **用户报告**：某个 Cite 对话框一直 HTTP 403，输入 cookies 后仍反复要求输入；是否为 bug。
- **诊断**（`output/logs/…_120525.log`）：该 cid（`PN0gWAon6FMJ`）13:39:55 回 429、注入后 15:07 / 15:14
  两次 403；同一会话里更早的两个兄弟对话框正常返回 → **记录级**拒服务，不是会话被封。
  旧逻辑：`PageVisit` 只在 404/410 走 `RecordUnavailable`，403 一律进交互提示，注入成功后重置
  `captcha_attempted` → 无限循环。
- **修复**：`PageVisit.fetch` 记 `injections`；对 `missing_record_on_404=True`（详情页）在
  **注入成功之后**仍失败且有 HTTP 状态 → `RecordUnavailable`（WARN 说明"是这条记录，不是会话"）。
  注入之前的行为不变（429 仍走提示/冷却）。
- **测试**：`test_page_visit` 新增 2 例（注入后仍拒 → 放弃且只提示一次；别的记录照常提示）。

### 2026-10-20（续）：中断报告如实化 + 先写产物再抓对话框 + 从快照续跑

- **背景**：一次二段 Ctrl+C 让保存停在写 JSON 之前，而 `__main__` 仍打印"Progress has been saved
  to cache"；而且那行在日志文件关闭后才打印，日志里根本看不到。
- **① 消息**：`run()` 记录 `_save_completed` / `_save_stage`，中断后 `_report_saved_state()`
  打印磁盘实况（产物/快照/缓存的时间戳、快照覆盖篇数、停在哪一步）；`__main__` 兜底改成"看上面清单"。
- **② 顺序**：`_save_output` **先写 JSON**，再做 Cite 对话框那一步，完成后重写一次带对话框的版本。
- **③ 二段 Ctrl+C**：`finally` 里捕获，不再让进程死在写 JSON 上（`_save_stage` 说明停在哪）。
- **④ 续跑**：新增 `_resume_product_path()` —— 产物与快照取 mtime 较新的那个，用于
  `_paper_states`、索引分配、`has_cite_format_work()`、checkpoint 索引；被中断的运行不再重抓已抓论文。
- **测试**：`test_checkpoint_handoff` 新增 5 例（先写产物/中断报告/完成报告/新快照优先/旧快照忽略）。

### 2026-10-20（续）：`papers/` 使用锁（阶段 1 ↔ 阶段 2 互斥提醒）

- **背景**：阶段 1 每轮开头改论文目录名（默认 `apply`）；阶段 2 拼路径只认输入快照的 `pub.no` + 标题，
  写盘前 `makedirs` → 两者同时跑会把旧名字目录重建，数据被拆成两套（"不受控的目录改变"）。
- **新增共享件** `code/shared/stage_lock.py`（阶段 1 宿主，只用标准库）：`acquire/read/release/is_live/
  describe`，锁文件 `<papers 根>/.stage2.lock`；同主机看 pid、跨主机看文件年龄（24h）。
- **阶段 1**：`papers_maintenance.run()` 在 `apply` 前读锁，活锁 → 降级为 dry-run（只报告计划）并提示
  重跑时机；新增 `--renumber-papers force`（配置键也接受 `force`）可越过。
- **阶段 2**：通过启动校验后 `acquire()` + `atexit.release()`；共享件不可用只降级告警。
- **测试**：阶段 1 `tests/test_stage_lock.py`（10 例）；阶段 2 `tests/test_stage_lock_wiring.py`（3 例，
  含"先过启动校验再写锁、任何写操作之前拿到"的源码级守卫）。

### 2026-10-20（续）：年份计划不再被缓存里的脏年份拖成 120 年

- **现象**（`…_run_20261020_154808.log`）：paper 2 出现 `Year 1908: fetching (seen=None, probe=?)`，
  随后每年一条 `as_ylo=1908` …，全部 `Page items: 0`（`Year 1908 done: no new citations`）。
- **根因**：`citation_fetch` 里 `start_year = min(cache_min, probe_start)`，而 paper 2 的缓存带
  `1907:1`（另有 `2050:1`、`2090:1`）→ 计划 1907–2026（120 年）；那些年份不在直方图里（probe=0），
  每年注定零行，却各烧一次请求（约 85 s）。探针本身是对的（`conservative start_year = 2017`）。
- **修复**：新增 `cache_year_floor()`（只在 `[min(hist), max(hist)]` 内放宽；探针不可用时退回旧行为）
  与 `out_of_range_cache_years()`（把范围外的年份 WARN 出来，不再静默）；两处放宽点都改用它。
  实测同一份数据：计划 **10 年**（2017–2026），并告警 `Cache has 3 year(s) outside the probe's
  range (1907, 2050, 2090)`。
- **测试**：`CacheYearFloorTests` 6 例（脏老年份/未来年份/无探针退回/空缓存/范围外报告/事故复现）。

### 2026-10-20（续）：修"标题自带引号"被 Chicago 解析截断（解析规则 + 4 条存量行 + meta 对齐）

- **现象**（阶段 2 的 `output/download.log`）：`citations_meta.json 由阶段 1 生成，缺本次输入里的
  1 条引用（示例 On “human parity” and “super human perfo）→ 请重抓本篇`。核对后引用并没有丢。
- **根因**：`cite_format.parse_format_parts()` 的标题边界是 `[“"]([^”"]+)[”"]`（**非贪婪**），
  标题里自带引号时在第一个内嵌引号处停下 —— `title` 只剩前半截，后半截被当成 `venue`，
  再由 `apply_chicago_correction()` 写回条目（缓存命中也执行，所以每轮都会重新确认）。
  阶段 2 判"缺条目"用的是归一化标题，于是把"标题被截断"报成"缺引用"。
- **修复**：收尾引号改为**最后一个**（`[“"](?P<title>.+)[”"]`）；新增
  `tests/test_cite_format_parts.py::TitleWithEmbeddedQuotesTests`（5 例：内嵌弯引号 / 以弯引号开头 /
  内嵌直引号 / 转义引号 / 把写坏的行修回完整标题）。
- **存量修复**：新增 `code/data_upgrade/repair_chicago_titles.py`（默认 dry-run，`--apply` 才写 +
  备份 + manifest，幂等）：用对话框缓存里的 Chicago 原文重算，**只修"当前值恰好等于旧规则算出来的
  那个值"** 的行（4 条），同步 `cite.venue_text` 与派生的 `venue_key`，并刷新缓存条目里过期的
  派生字段；随后 `align_citations_meta --apply` 让 13 篇 `citations_meta.json` 的主体跟上产物
  （对拍差异 95 → 4，剩下 4 条是写者"`venue_key` 永不降级"的既有口径）。
- **测试**：新增 `tests/test_repair_chicago_titles.py`（10 例）；全量 `696` 例通过。

### 2026-10-20（续）：上一版修年份计划时用了探针之前的旧快照

- **用户**：16:35 的日志里仍出现 `Using cache min year 1907` / `Year 1908: fetching`。
- **根因**：`fetch_by_year()` 开头把 `year_ctx.probed_year_counts` 抓进局部变量（首轮为空），
  我在计划处用了这个局部变量 → `cache_year_floor()` 判定"没有直方图" → 退回"缓存最早年份"。
- **修复**：`fresh_probe_counts()` 在**用的时候**从 `year_ctx.probed_year_counts` 现取（探针会把
  结果写回它）；两处 floor 与 stray-year 告警都用它。
- **测试**：`PlanUsesTheFreshProbeCountsTests` 2 例，直接驱动 `_fetch_citations_with_progress`，
  断言计划是 `2017-2026`、没有任何 < 2017 的请求、且告警里点名 1907；修复前两条都失败。

### 2026-10-20（续）：可疑的空列表页重取一次

- **背景**：18:51 那次 2019 的第 9 页（`start=80`）返回 0 行、`markers` 为空，却不是
  `no_results`；直方图说 173 条、缓存 174 条 —— 更像被挡/截断。
- **改动**：`citation_page_evidence()` 之上新增纯判据 `empty_page_worth_retrying()`（有结果外壳、
  0 行、无 `no_results` 标记）；`patched_load_url` 对该类页面**重取一次**同一个 URL：第二次有
  内容就用第二次，仍为空则记录 "taking it as the end of this citation list" 并结束。
  只重试一次；`no_results` 页面不重试；完成判据（`seen >= histogram`）不变。
- **测试**：`EmptyPageRetryTests` 5 例（可疑空页重取后取到内容 / 仍为空则接受且只重试一次 /
  `no_results` 不重试 / 有内容不重试 / 判据函数本身）。

### 2026-10-21：中断报告按"产物写没写"分开措辞

- **背景**：10-20 那次中断里产物已于 07:44:41 写好（新顺序：先写 JSON 再跑 Cite 对话框），
  报告却打 "saving stopped at 'json': the product may be one run behind" —— 与事实相反。
- **改动**：`write_product()` 记 `_save_json_written`；`_report_saved_state()` 三态：
  完全写完 / 产物已写但被停在对话框重写（说明对话框在缓存里、下一轮进产物）/ 产物没写。
- **测试**：`test_checkpoint_handoff` 新增 1 例（产物已写时不得出现 "may be one run behind"）。

### 2026-10-21：删除 `author_<ID>_paper_citations.partial.json`

- **用户决定**（B 方案）：去掉全量快照。理由核对：全仓无人读它（阶段 2 只看 baseline），
  且它**不带 `_fetch_state`**（`load_paper_states()` 缺它就给空状态）→ 当不了续跑账本，
  却每篇重写 ~10 MB（241 篇 ≈ 2.4 GB/轮）。
- **改动**：删 `partial_json` / `_write_partial_product()` / `_checkpoint_generation()`；
  `_checkpoint_paper()` 只写该篇 meta + cite 文件；`_save_output()` 不再写快照；
  `_report_saved_state()` 不再列 snapshot；`_resume_product_path()` 删除，续跑/索引/
  `has_cite_format_work()` 一律读 `paper_citations.json`。
- **代价**：硬中断（kill -9/断电）后本轮已抓的论文下一轮重走一遍 —— 引用行仍在各篇
  `citations_meta.json` 与产物里，丢的是 crawler 的抓取状态。
- **测试**：`test_checkpoint_handoff` 改为断言"每篇只写 meta、不再产生 partial"、"收尾只有产物"；
  删掉两个从快照续跑的用例。701 例全绿。
- **文档**：AGENTS / README / 阶段 2 的 AGENTS / TO_RUN / KNOWN_ISSUES(K154 ③) 同步。

### 2026-10-21：列表页响应形状诊断 + 短走重走一次

- **背景**：`2021 · page 1 · 3 items` 后紧接 `3 < 220 cached`；同一 URL 事后直接取是 10 行 + 有 next，
  说明当时那份响应被截断，但日志里没有任何字段能证明（只有 0 行时才记 markers）。
- **① 诊断**：`SessionContext.last_response_bytes` / `last_response_tail_ok` 由响应钩子记录；
  `patched_load_url` 每个列表页加一行 DEBUG `page shape: …`（status/bytes/tail_ok/next/rows/markers）。
- **② 重走**：`BatchFetchSession.run(min_rows=…)`——年份模式传 `probe - start`，走完不够就重置
  （citations/start_index/dedup/new）**再走一次**，`short_walk_retried` 标记；两次一样不再重走，
  停车交给既有 `short_attempts → 重扫 → stalled`。直接模式不传 min_rows。
- **测试**：`ShortWalkRetryTests` 4 例（短则重走一次/第二次更好就用它/够数不重走/直接模式不重走）；
  `EmptyPageRetryTests` 增 1 例（page shape 行）；4 个旧用例按新行为更新。706 例全绿。

### 2026-10-21：阶段 2 锁的提示只在"真有活"时出现

- **现象**：日志里 `No paper position changes` 之后紧跟
  `[papers] 阶段 2 正在使用论文目录…本轮**不改名/不归档**` —— 没有编号变化就没有可争的目录名，
  这条提示只会让人以为出了问题。
- **改动**：`papers_maintenance.run()` 先按"只算不改"得出计划，`_plan_has_work()` 为真时才打印
  锁提示（apply 被降级 / force 照改不误），空计划时不打印；被锁降级时也不再补那句
  `dry-run：{…}`（那是用户显式 `--renumber-papers dry-run` 才需要的信息）。
- **测试**：`test_stage_lock` 增 1 例（活锁 + 无动作 → 一行都不打）。

### 2026-10-21：JavaScript 机器人校验页识别为 block（不再是"空页"）

- **现场**：`/scholar?cites=…` 返回 200、78 KB、0 行，正文是 "Please show you're not a robot"
  / "we can't verify that you're not a robot when JavaScript is turned off"，没有 `/sorry/` 跳转。
  旧逻辑只认 consent / unusual_traffic / no_results，于是它被记成 `Page items: 0 (no citation rows)`，
  年份按"走完了"处理，`PageVisit` 收不到异常 —— 既不冷却也不提示粘 cookies。
- **改动**：新增 `is_js_robot_check()`（DOM 锚点 `#gs_captcha_ccl` / `#gs_captcha_f` 优先，
  文本短语兜底）；`_PAGE_TEXT_MARKERS` 增加 `robot_check`（`page shape: … markers=robot_check`）；
  `patched_get_page` 命中时抛 `ScholarBlockedRedirect`（带说明文字），交给 `PageVisit` 冷却/提示。
  `ScholarBlockedRedirect` 新增可选 `reason`，默认文案不变。
- **坑**：`scholarly_session.py` 本身不 import bs4，字符串分支第一次写成了裸 `BeautifulSoup(...)`，
  被 `except Exception` 吞掉 → 永远返回 False。改成函数内惰性 import，并用真实拦截页验证（True）。
- **测试**：`BlockRedirectTests` 增 3 例（机器人页抛 block、普通页不算、evidence 带 `robot_check`）。

### 2026-10-21：放慢节奏（30% 等待 + 每 100 请求休 2 h）+ 每篇写入产物

- **背景**：换代理前 Scholar 对 `/scholar?cites=` 减量发放（满页比例 08h 17 次 → 12h 0 次），
  而一次抓取的请求 60–83% 是 Cite 对话框。用户定的方案是"拿时间换安全"。
- **① 等待比例**：`DETAIL_PAGE_DELAY_FACTOR` 0.1 → **0.3**，即 45–90 s 的页面等待对应
  13.5–27 s 的对话框 / 详情页等待。`--accelerate` 仍相乘。
- **② 长休**：新增 `LONG_REST_EVERY_REQUESTS = 100` / `LONG_REST_SECONDS = 2h`；
  `long_rest_due(ctx)` 按 `total_page_count`（所有请求，不只列表页）判定，命中就睡并打一行
  `Long rest after N requests (2.0 h)...`；0 可关。原有的"每 8–12 页休 3–6 分钟"保留。
- **③ 按论文写入**：`_checkpoint_paper` 现在把该篇的 `pub` / `citations` / `_fetch_state` 写进
  `author_<ID>_paper_citations.json` 本身（复用 `citation_index`，其余论文原样），原子写、
  失败只告警。产物每篇都最新 → 硬中断后可直接续跑；与已删除的 `*.partial.json` 不同，
  写的是下游真正读的那份文件。
- **测试**：`LongRestTests` 3 例（每 100 次 2 h / `--accelerate` 缩放 / 0 关闭）；
  `test_checkpoint_handoff` 增 2 例（每篇进产物、同篇重复调用幂等）；延时断言改为 13.5–27 s。
  阶段 1 715 例、六套 2,617 例全绿。

### 2026-10-21：Run summary 报"cite 覆盖率"

- **用户要求**：日志最后要能直接看出"多少条目有 cid、其中多少有 cite"。
- **实现**：`citation_id_totals(results)`（纯函数）数行级（`cid` / `cid + cite`）与篇级
  （每条引用都带 cid / 都带 cid+cite；没有引用行的论文不计入分子），`_save_output` 的
  Run summary 输出一行：
  `cite coverage: 1903/9197 rows carry a cid (and 1526 of those carry a Cite dialog) |
   papers: 1/241 fully cid'd, 1/241 fully cid'd + dialogued`。
- **测试**：`test_checkpoint_handoff` 增 1 例（行/篇两级计数，含"缺 cite"与"零引用"两种边界）。

### 2026-10-23：cid 是临时句柄 —— 旧句柄的 404 不再进黑名单

- **实测**：同一条引用列表 URL 隔一分钟再取，前几行的 `data-cid` 全变了；两天前成功抓过对话框的
  cid（`zTZCcV0bbKEJ`）现在返回 Google 的 404 页，而同一时刻刚从列表页取到的新句柄
  （`uoh-tTM3ZMoJ`）返回 200 + `gs_citr`。也就是说 `data-cid` 是**按渲染发放的临时句柄**，
  过期后 404 并不代表"这条记录没有对话框"。
- **后果**：`cite_format` 把过期句柄的 404 记成 `unavailable`（7 天不再问），累计 359 条被停用；
  22:55 那轮"10 个对话框只成 2 个"就是这么来的（那些 cid 都是产物里的旧句柄）。
- **① 清缓存**：新工具 `code/data_upgrade/forget_unavailable_cites`（默认 dry-run、`--apply` 写、
  备份 + manifest、幂等；`--before DATE` 只清更早的）。已执行：1851 → 1492 条，删 359。
- **② 护栏**：`enrich_citations_with_cite_formats(remember_unavailable=…)`——逐页钩子 True，
  保存兜底遍 False；旧句柄 404 只记一行 `handle is stale (not remembered); a re-walk mints a fresh one`。
  结论：**补 Chicago 只能靠重走列表页**（`--fetch-mode force`），单靠存下的 cid 注定失败。
- **测试**：`test_cite_format` 增 1 例（不记黑名单）；新 `tests/test_forget_unavailable_cites.py` 5 例
  （dry-run 不写 / apply 只删否证 + 备份 manifest / `--before` / 幂等 / 缓存缺失报错）。

### 2026-10-23：Cite 对话框日志去重 + 不再截断

- **问题**：一个 404 对话框打三条 —— `Request URL: …`（完整）、`WARN … no such record`（URL 被截到
  80 字符）、`INFO cite [n/N]`（标题被截到 60），标题/URL 都出现两次且各截一半。
- **改法**：`page_visit` 对 `RecordUnavailable` 只抛不打印（调用方知道是哪一行/哪一篇）；
  `patched_get_page` 的 `label` 不再 `[:80]`；`cite_format` / `venue_detail` 的逐行结论用完整标题；
  同时去掉这些消息里手写的缩进空格。
- **结果**：一条对话框两行，`Request URL: … · "完整标题"` + `[n/N] <cid> "完整标题" -> no Cite dialog
  (HTTP 404); remembered, retry in 7 days`；`venue_detail` 的逐篇结论同理。
- **测试**：`test_page_visit` 的 detail-404 用例改为断言"这一层不出声"。

### 2026-10-23：Cite 对话框的 404 按瞬时失败处理

- **实测**：同一个 cid、同一个 URL，第一次 404、隔一秒重发 200；4 个新 cid × 3 次 = 12/12 成功。
  用户从浏览器复制的对话框 URL（`#d=gs_cit&u=…&scirp=1/6`）与我们的拼法一致，`scirp` 不影响结果。
- **改动**：①`patched_get_page` 对 `is_cite_dialog_url()` 的请求多试一次（`RecordUnavailable`
  后重发，第二次仍失败才抛；日志 `Cite dialog answered 404 — asking once more`）；②`cite_format`
  的 404 分支**不写** `unavailable` 缓存，只记一行 `skipped this run, asked again next time`；
  ③删掉 `remember_unavailable` 参数（上一天的补丁），读取侧仍认旧条目、过期后自动重问。
- **测试**：`cite_format` 两个旧用例改成"跳过但不缓存 + 下次还会问"；新增
  `CiteDialogTransientRetryTests` 3 例（重试一次 / 两次后放弃 / 列表页不重试）。阶段 1 724 例全绿。

### 2026-10-23：Cite 连续 404 的刹车（暂停 + 收尾）

- **背景**：Cite 端点会阵发性地一律 404；重试一次能救单条，但整段坏窗口里继续打只是烧时间。
- **实现**：`code/config.py` 新增 `CITE_404_STREAK_PAUSE=3` / `CITE_PAUSE_SECONDS=15min` /
  `CITE_PAUSE_LIMIT=3`；`SessionContext` 增加 `cite_404_streak` / `cite_pauses`；
  `_note_cite_404_streak()` 在"重试用尽仍 404"时计数，满 3 次 → WARN + 暂停 15 分钟（按
  `delay_scale` 缩放）并清零；暂停超过 3 次 → 抛 `CiteDialogsStalled`。
- **收尾**：`run()` 捕获该异常，与 Ctrl+C 同样保存并打印"稍后再跑"；保存阶段的 Cite 段也会
  单独捕获，日志说明"产品已写、其余下次再补"。
- **测试**：`Cite404StreakTests` 3 例（连续失败暂停后收尾 / 成功清零 streak / 默认值开着）。
  阶段 1 727 例全绿。

### 2026-10-24：日志里补上"抓取成功"的证据

- **问题**：逐行 Cite 结论只打失败（成功静默），所以日志里全是 404，看不出到底抓到没有。
- **改动**：①`cite_format` 在解析成功（含缓存命中）后打一行 DEBUG：
  `[i/N] <cid> "完整标题" -> 5 formats (mla, apa, chicago, harvard, vancouver)`，缓存命中带 `· cached`；
  ②`_on_citations_page` 每页一条 INFO：`cite on this page: 8/10 resolved (fetched 6, cached 2),
  2 skipped (404), 0 failed`。
- **测试**：`CiteSuccessLogTests` 2 例（成功行列格式 / 缓存命中标 cached）；`PageCiteHookTests`
  增 1 例（每页结论行）。阶段 1 730 例全绿。

### 2026-10-27：不再走 scholarly 的"换会话再试一次"

- **现象**：同一个作者主页 URL（`cstart=100&pagesize=100`）在日志里出现两次，间隔约 70 秒。
- **根因**：`Navigator._get_page` 在副会话（`citations?` 类 URL 用 `_session2`）全部失败后，
  会 `return self._get_page(pagerequest, True)` 想换主会话再试；我们替换了 `nav._get_page`，
  这个递归就走进我们的补丁 → 同一 URL 再请求一次。但两套会话共用同一个出口代理、同一份 cookies
  与 header（scholarly 自带代理池未使用），这一跳注定失败，只多一次请求和一次完整等待。
- **改动**：`patched_get_page(premium=True)` 立即抛 `MaxTriesExceededException`，把失败交给
  `PageVisit`（重试/冷却/提示）。
- **测试**：`ProxyFallbackShortCircuitTests` 2 例（premium 重入不发请求且抛异常 / 普通页面照常）。

### 2026-10-28：Cite 对话框改为默认关闭（`--cite-dialog`）

- **背景**：点 Cite 对话框是一条施引条目一个请求，实测会极大加剧代理被判定/被封的风险。
- **改动**：`CITE_FORMATS = False`（默认关闭）；新增 `--cite-dialog` 开关，`--cite-formats` 保留为
  旧别名，`--no-cite-formats` / `--no-cite-dialog` 显式关闭；配置文件键改为 `cite_dialog`（旧键
  `cite_formats` 仍认）；`PaperCitationFetcher` 的 `cite_formats` 默认值改为 `None`，走配置解析。
  启动日志明确写"跳过（默认，加 --cite-dialog 才抓）"或"启用（每条引用一次请求）"。
- **下游核对**：`enrich_info`（3.a.1）把 `cite` 当 Strategy 0（全名 + 未截断 venue），缺失时自动退回
  PDF / DBLP / HTML / LLM；3.a.2 / 3.b / 阶段 4 不读 `cite`。没有 cite 时 `venue_key` 退回列表页
  venue（多为截断串，落 `raw`）。
- **测试**：`ResolveCiteFormatsTests` 改为钉"默认关 + 新键 `cite_dialog` 可开"；`CliWiringTests`
  改为 `--cite-dialog` 开启、旧别名仍可用、fetcher 默认 False。

### 2026-10-28：短走重试从尾部继续，而不是回到第 2 页

- **现象**：2026 年抓到 100 行（应有 213）时，`start=110` 连续两次空页 → 重走整段，从 `start=10`
  重新下载已抓过的页。
- **根因**：`BatchFetchSession.run` 的短走重试把状态回滚到本轮开头再走一遍。
- **改动**：保留已抓到的行，`_resume_offset = walked - SHORT_WALK_REWIND_ROWS(20)`（最后两页）继续；
  `_resume_skip` 跳过重取到的重复行；只有 `walked == 0` 才从头开始。日志改为
  `… retrying once, re-fetching the last 2 page(s) from row 80`。
- **测试**：`ShortWalkRetryTests.test_the_retry_restarts_near_the_tail_not_at_the_beginning`
  （第二次的起点是 (100, 80) 而不是 (100, 0)）。

### 2026-10-28：目录维护的实际动作要单独报一行

- **问题**：`Paper order check: No paper position changes` 只说"本轮与上一版 profile 比没变"，
  但更早的编号变化可能还没落地（上一轮被阶段 2 锁挡住、或用 dry-run 跑过），实际改名了 x 个目录却
  没有任何提示。
- **改动**：`papers_maintenance.report_applied(result)` 把 `moves` / `merges` / `orphans` / `created`
  汇总成一条 `Papers maintenance: … — from order changes that had not been applied to the tree yet`；
  `main()` 在维护后调用它并走 `run_log`（`dry-run`、`off`、无动作时返回 None，不打）。
- **测试**：`ReportAppliedTests` 3 例（改名/合并/新建 / 归档 / 无动作与 dry-run 静默）。

### 2026-10-28：歧义 / 冲突的目录要在日志里报出来

- **问题**：`ambiguous`（同标题多条、判据定夺不了）与 `conflicts`（目标名被另一篇占用）只写进
  `renumber_*/manifest.json`，日志里没有任何提示 —— 磁盘上会留下一个没人知道的旧目录（而且
  `ensure_paper_dirs` 照样建新目录）。
- **改动**：`papers_maintenance.report_leftovers(result)` 输出一条 WARN（含数量与 manifest 路径），
  `main()` 在维护后调用；`run()` 的返回值补上 `manifest` 供日志指路。
- **测试**：`ReportLeftoversTests` 3 例（歧义带 manifest / 冲突 / 无动作静默）。
- **未做**（用户未要求）：歧义时仍然会新建空目录，旧目录留在原地 —— 行为改动待定。

### 2026-10-29：统一"请求级"日志的缩进

- **现象**：`Page items: 0 …` 与 `Blocked fetching …` 同属一次请求，却差两个空格。
- **根因**：`page_visit` 的 6 条日志用 `indent=1`，而 session 层的 `Request URL` / `waiting` /
  `page shape` / `Page items` 用 `indent=2`。
- **改动**：`page_visit` 6 处 1 → 2；`author_fetcher` 的 `Waiting …s...` 同样改 2。
- **口径**（写进 AGENTS.md）：0 层 = run/phase/paper；1 层 = 年份/页码行与段标题；2 层 = 一次请求的
  全部事实；3 层 = 逐条明细。

### 2026-10-29：0 行的页也写出"第几页"，并与进度行同层

- **改动**：`record_zero_row_citation_page(ctx, soup, url=None)` 现在用
  `citation_page_progress(url, 0)` 生成位置前缀 —— `2025 · page 9 · 0 items (no citation rows)
  [banner='Articles Scholar']`；`module` 用 `citation_page_module(url)`，indent=1。
  随后的 `Page returned no rows … fetching it once more` / `Empty page again after one retry …`
  也移到 indent=1 与同一 module。
- **测试**：`test_record_zero_row_citation_page_logs_and_stores_evidence`（断言页码与年份）、
  新增 `test_the_zero_row_line_sits_at_the_page_level`（模块列 + 缩进），并更新两条旧断言。

### 2026-10-29：`citations_meta.json` 收归阶段 1 独占（零引用也写）

- **背景**：阶段 1 不写零引用的论文、阶段 2 又会补写（老路径），于是 207–209 三篇新论文没有文件，
  下游 3.a.1 打出 `❌ citations_meta.json not found, skipping`。
- **阶段 1**：`write_citations_meta()` 在 `citations == []` 时写 `[]`（幂等；已有条目原样保留）；
  只有"有行但算不出 `index`"才不建文件。
- **阶段 2**：删除 `save_citations_meta` / `_sync_own_meta_fields` / `_write_citations_meta_full` 与
  5 个只服务它们的辅助函数、8 个调用点；该文件只读。原先靠 meta 里 `local_filename` 的两处读点
  改为读 `download_progress.json`（旧库回落 meta），并保留"两处候选都列出来、按文件是否存在挑"的
  语义（`_declared_filenames()`）。
- **测试**：阶段 1 加 3 例（零引用写 `[]`、幂等、退役条目不被清空）；阶段 2 删掉 2 个只测旧写入行为
  的用例文件/类，端到端断言改为"阶段 2 不产生 meta"。

### 2026-11-11：适配升级后的依赖（bibtexparser 2.x / httpx 0.28 / Python 3.15）

- **症状**：`import scholarly` 直接失败 —— `ModuleNotFoundError: No module named
  'bibtexparser.bibdatabase'`（环境里 bibtexparser 已是 2.1.0）。
- **根因**：scholarly 1.7.11（PyPI 最新）仍按 1.x 写，模块顶层 `from bibtexparser.bibdatabase import
  BibDatabase`；2.x 把它换成了 `Library` / `Entry` / `parse_string` / `write_string`。
- **改动**：新增 `code/bibtex_compat.py` —— 2.x 上补出 `bibdatabase.BibDatabase`、
  `bparser.BibTexParser`、`loads`、`dumps`（v1 字典 ⇄ v2 `Entry` 转换）；1.x 时空操作。导入即安装，
  `code/lib_env.configure_third_party_env()` 再显式调一次，保证先于任何 `import scholarly`。
- **依赖**：`requirements.txt` 的 `httpx[http2]==0.27.2` 改为 `>=0.27,<0.29`（本项目只用
  `Client(http2=…, event_hooks=…)`；scholarly 只在它自己的代理模式里传已移除的 `proxies=`）。
- **脚本**：`run_all_tests.sh` / `preflight.sh` / `merge_analysis/run.sh` 不再写死
  `~/miniforge3/envs/scholar/bin/python`，改为 `find_scholar_python()` 探测（SCHOLAR_PYTHON →
  已激活的 scholar → 常见安装位置 → 问 conda）；`citation_analysis_info/run.sh` 的候选列表补上新位置。
- **测试**：新增 `tests/test_bibtex_compat.py`（6 例）；requirements 守卫改为"区间 + http2 extra"。

### 2026-11-11：文档统一"推荐 scholar conda 环境，pip 也可"

- **背景**：各级文档里的环境准备互相矛盾（有的只写 pip、有的写"只用 conda 不用 pip"），也没写没有 conda 时怎么办。
- **改动**：`README.md`「Requirements」与 `AGENTS.md`「Dependencies and runtime assumptions」统一为：
  推荐建一个名叫 `scholar` 的 conda 环境（Python ≥ 3.10，建议 3.11），每个阶段 `pip install -r
  requirements.txt` 装进同一个环境；**没有 conda 时用 venv + pip 同样支持**，只要
  `export SCHOLAR_PYTHON=<venv>/bin/python`。同时把 "Python 3.8+" 更正为 3.10+（代码用了 `str | None`）。

### 2026-11-11：1907/1908 这类"脏年份"不再进年份计划

- **现象**：paper 2（2017 年）的年份计划是 1907–2026，1908–1916 每年发一次 `as_ylo=` 全 0 行；
  缓存里还真的有一条 `year=1907` 的引用（2022 年的机器翻译论文）。
- **根因**：①该行的 Chicago 串是 `Automation and Remote Control 83, no. 12 (2022): 1897-1907`，
  `parse_format_parts()` 的"裸年份"规则把分页区间末尾的 `1907` 当成了年份，并写回条目；
  ②下一次抓取时**探针失败**（`no year data found on page`），`cache_year_floor()` 退回
  `min(cached)=1907`，计划被拉长成 1907–2026。
- **改动**：`parse_format_parts()` 优先取任意位置的括号年份、裸年份不再匹配分页区间
  （`1897-1907` / `1897 – 1907`）；新增 `plausible_year_floor(pub_year)`（`pub_year - 2`，
  未知 1990，夹到 `≤ current_year`），`cache_year_floor()` 先按下界过滤缓存，计划起点低于下界时
  WARN 并夹回；探针完整时，既不在直方图也没有缓存的年份记 `not_in_histogram_skip` 直接跳过。
- **测试**：`test_cite_format_parts` 新增 2 例（分页区间不是年份 / 只有区间时不给年份）；
  `test_year_fetch_main` 新增"探针失败也不计划 1907"，并更新"直方图完整时缺失年份跳过"。

### 2026-11-11：手工修正 paper 2 里三条被页码范围污染年份的引用

- **数据**：`author_HF3-E9kAAAAJ_paper_citations.json` 的 paper 2（WMT17 findings，2017 年）有三条引用的
  `year` 来自 Chicago 串的**页码范围**：`#72` `(2022): 1897-1907` → 1907（应为 2022）、
  `#132` `(2020): 2028-2050` → 2050（应为 2020）、`#854` `(2021): 2090` → 2090（应为 2021）；
  `venue` 也随之被截成 `… 1897-` 这种半截串。
- **改动**：用修好的 `parse_format_parts()` 从各自的 Chicago 串重算 `year` / `venue`（三条都得到完整
  venue），重算派生的 `venue_key` / `venue_key_source`，同步 `cite.venue_text`；`citations_meta.json`
  的三条；`cite_format_cache.json` 的三个缓存条目（键 `GlnuA32rB9IJ` / `AaE3j8TpQEkJ` / `iaf9vkIRRskJ`）；
  `_fetch_state.year_records` 把 1907 / 2050 / 2090 三条记录并回 2022 / 2020 / 2021（各 +1
  `cached_total` / `seen_total`），并按新 JSON 重写 `author_…_paper_citations.xlsx`。
- **核对**：年份记录与实际行数逐年相等；产物里再没有 < 1990 的年份（2027 那三条是 Scholar 真实的
  提前出版年份，未动）；xlsx 三张表行数与备份一致。
- **备份**：`output/backup_year_fix_manual/`（原 JSON / meta / 缓存 / xlsx + `manifest.json`）。
  `author_…_paper_citations.partial.json`（10-21 的遗留文件，没有代码读它）未改。

### 2026-11-12：一轮跑下来 0 个列表页 —— 探针失败被当成"每年都没有"

- **现象**：11-12 的运行只读 histogram、不访问任何 `as_ylo=` 页面；日志里每篇论文都是
  `Year 20xx: skip (seen=N, not in histogram)`，`0 pages / N requests`。
- **根因一（逻辑）**：`histogram_authoritative` 取 `probed_hist_total > 0`，而
  `_build_citation_count_summary()` 在探针失败时会用 `year_fetch_diagnostics`（上一轮记录）顶替
  `histogram_total`，于是"探针没数据"被判成"直方图很权威"，每一年都被判"不在直方图里"而跳过。
  现在权威性只看**本次探针**；探针失败时改用上一轮记下的逐年计数做参照（只补短的年份），
  连记录都没有的年份才照常抓。
- **根因二（识别）**：探针拿到的其实是 Google 的"会话校验"过渡页 —— 200、约 82 KB、
  `<title>Verifying...</title>`、"Verifying your request… Please wait while we verify your session."、
  零结果行、无验证码表单、无 `/sorry/`。旧逻辑当成"列表空了"。新增
  `is_session_verification()`，`patched_get_page` 抛 `ScholarBlockedRedirect` 交 PageVisit 冷却 /
  提示换 cookies。
- **日志**：探针失败从 INFO 变 WARN，并带上 `[rows=…, container=…, markers=…]`。
- **测试**：`test_year_fetch_main` 新增两例（探针失败只补短年份 / 无记录时保守抓）；
  `test_scholar_patch` 新增"会话校验页 = 封锁"。

### 2026-11-12：校验页的提示文案 + 回退被挡那一轮写脏的状态

- **背景**：实测证明 Google 这道门认的是 `__Secure-ENID`（浏览器过完 `/sgsync` 会轮换它），
  换一枚新 cookie 后同一客户端对任意 `cites=` 都能拿到结果 —— 与 TLS 指纹/浏览器无关。
  早上 08:50 粘的那份 cURL 是从**作者主页**复制的，主页不走 sgsync，所以没有这枚新 cookie。
- **文案**：`interactive.py` 的提示改成"验证码就解掉 / `Verifying your request…` 就等它自己跳回结果页"，
  并明确"从 Network 里挑**当前这条 URL** 的请求复制（作者主页的 cURL 不行）"；
  `ScholarBlockedRedirect` 的 reason 直接写明 `__Secure-ENID` 过期。
- **数据回退**：11-12 08:49 那轮跑到 09:56（245/245、0 新增、18 页 / 53 请求），把 33 篇的
  `_fetch_state` 写成了"已处理"——16 篇每年 `no_probe_data_skip`，另 17 篇把
  `scholar_changed` / `complete_fetch_attempt` 从"需要重抓"改成了"已处理"。
  已按 `output/backup_year_fix_manual/`（11-11 10:49）逐篇回退，引用行逐篇一致，9303 条不变；
  顶层 `fetch_time` 也回到 11-11。原件与清单在 `output/backup_state_revert_20261112-1045/`。

### 2026-11-28：等 cURL 时每 12 小时自动重试一次该请求

- **需求（用户）**：等待粘贴 cURL 每超过 12 小时就重试一次访问；仍被 block 就继续等，解除了就继续跑。
  目的是别因为人忘了处理而白等一整天。
- **实现**：`code/config.py::CURL_RETRY_AFTER_HOURS = 12`；`_read_multiline_input()` 新增
  `overall_timeout`（超时返回 `None`，与"回车跳过"的 `[]` 区分）；`_inject_with_cookie_retry()` 新增
  `on_wait_timeout`，返回 True 时把控制权交回调用方去重发；`try_interactive_captcha()` 用 12 小时装好
  reader/回调，并在提示里说明这一行为；`_try_interactive_captcha()` 按 `ctx.delay_scale` 缩放后传下去。
- **行为**：`PageVisit` / 探针拿到 True 就重发同一条请求 —— 通了就正常继续；仍被挡就重新弹提示、重新
  计时。两次重试之间日志各两行，说明"等了 N 小时，正在重试"。
- **测试**：`test_cookie_acquisition.py` 新增 3 例（超时=重试 / 超时后继续等 / 12 h 参数传到 reader）；
  顺手补上该文件缺失的 `tests.conftest` 前置导入（否则单跑该文件会因 bibtexparser 2.x 装不上
  `bibdatabase` 而 import 失败）。

### 2026-11-28：阶段 1 / 阶段 2 的浏览器工具版本统一

- **背景**：阶段 1 的 `browser` 兜底（`try_browser_harvest`）与阶段 2 的下载阶梯都用 playwright /
  Edge，但阶段 1 之前**没有** playwright，阶段 2 的文档也没写版本，还是 conda-forge 的旧数字
  （1.64.0 / 0.15.0）。
- **环境**：`scholar` 环境装上 playwright 1.65.2（+ greenlet 3.5.6）与 curl-cffi 0.17.0；
  两阶段都走 `executable_path=<系统 Edge>`，**不用** playwright 自带 chromium（缓存里的 1208 与
  1.65.2 需要的 1255 不匹配，恰好印证这一点）。
- **文档**：`README.md`（Requirements 段）与 `AGENTS.md`（Dependencies 段）写明"浏览器兜底是可选依赖、
  版本与阶段 2 一致"；根 `README.md` / `AGENTS.md`、阶段 2 `requirements.txt` / `README.md` /
  `AGENTS.md` 写同一张版本表。
- **副作用**：阶段 2 的 4 个走真实 `main()` 的用例原本因 playwright 缺席而跳过"自动拉起 CDP 浏览器"，
  现在会真的启停用户浏览器（套件从 20 s 变成挂死）。已在阶段 2 加 `tests/_hermetic_browser.py`
  把 `HAS_PLAYWRIGHT` 钉成 False，套件恢复 20 s。

### 2026-11-29：完整性判据与日志改用本轮 Scholar 计数

- **现象**（用户发现）：同一篇论文相邻两行 `direct: seen_total=4 ≥ scholar_total=4` 与
  `fetch (4 cached, seen=4, scholar=5 unchanged; recheck (direct))` —— 一个说 4 一个说 5。
- **根因**：`PaperFetchState.completeness_diag()` 与 `is_complete()` 都读快照里存的
  `direct_fetch_diagnostics['scholar_total']`（上一轮抓取时 Scholar 报的数），而决定要不要抓的那条
  路径用的是本轮 profile 的 `num_citations`。`is_complete()` 虽然接受 `current_scholar_total` 参数，
  但**从未使用它**。
- **后果**：不只是日志难看 —— 少了 1 条却判"完整"；只因调用方另外设了 `scholar_changed` 才没漏抓，
  若那面旗没置上（旧快照、手工改过的状态），这篇会被永久跳过。
- **修复**：`is_complete()` 在 direct 模式下优先用传入的当前值；`completeness_diag(scholar_total=…)`
  与 `_format_completeness_diag(..., scholar_total=…)` 把本轮 `num_citations` 带进三个调用点。
  year 模式不变（它看探针的 `histogram_total`）。
- **回归**：`tests/test_output_state.py` 两条（涨了就不完整；diag 用当前值并显示 `<`），套件 761 全绿。

### 2026-12-06：回退"等 cURL 每 12 小时重试一次"

- **回退对象**：`f4fc593`（`CURL_RETRY_AFTER_HOURS`、`_read_multiline_input(overall_timeout=…)`、
  `_inject_with_cookie_retry(on_wait_timeout=…)`、`try_interactive_captcha(retry_after_hours=…)`）。
- **原因**（用户实测）：那 12 小时的重试只是拿**同一份已经失效的 cookie** 把请求再发一次。
  cookie 的失效是轮换/惩罚窗口造成的，不会因为时间流逝而自己复原成"可用"，所以重试必然还是
  校验页 —— 白等一天，还多一次被挡的记录。
- **保留**：`tests/test_cookie_acquisition.py` 里那条 `from tests.conftest import patch`（它只是
  为了单独跑本文件时先装第三方桩，与这个功能无关；回退时被一起删掉了，已补回）。

### 2026-12-18：year 模式的 `seen_total` 改回"看过的行数"；`pages=` 改读真正的计数器

- **现象**（用户指出）：2018 年日志 `histogram=153, seen=152, dedup=1`，而 15 页 ×10 + 第 16 页 ×3
  = 153 行都抓到了。根因是 `citation_fetch.py` 在 year 完成时用
  `year_diag['seen_total'] = year_bucket_count`（不同作品数）覆盖掉
  `_build_year_fetch_diagnostics` 算的 `cached_total + dedup_count`（看过的行数）。
  这个覆盖来自 2026-10-08 那次修 resume 的提交，注释里说"续跑时 dedup 会把 cached 里的行再算一遍"。
- **改法**：`fetch_session._run_once` 区分"与续跑带进来的缓存身份相同"（`seen_keys`，静默跳过、
  不计 dedup）和"与本次新抓的行相同"（才是列表里的重复行，计 dedup）；去掉
  `seen_total = year_bucket_count` 的覆盖，`_short_this_attempt` / `_stall_now` 也统一用
  `seen_total`（存下来的 + dedup）。direct 模式本来就是 `len + dedup`，现在两边一致。
- **连带**：`test_save_progress_wrapper_syncs_inner_ctx_dedup_to_fetcher` 以前断言
  `seen_total == 1`（旧口径），改成 2 / cached 1 / dedup 1；新增续跑重读不计 dedup 的回归用例。
- **数据**：2018 那条历史记录被 normalize 成了 `seen=152, dedup=0, short_attempts=3`（这正是
  覆盖的后果）；下次运行会按 `RESCAN_AFTER_SHORT_ATTEMPTS=3` 从第 1 页重扫，新逻辑下会算成 153/153。

### 2026-12-18：Year 状态行的 `pages=` 永远是 0

- `pages={year_ctx.current_paper_page_count}` —— `YearFetchSession` 是 dataclass，**没有**
  `current_paper_page_count` 这个字段；每年开始时 `year_ctx.current_paper_page_count = 0` 只是挂了
  一个动态属性，`patched_load_url` 里 `+1` 的是 `SessionContext` 上的同名属性，读的却是另一个对象。
- 由来：cb8ec73（2026-04-17）把 `pages={fetcher._total_page_count}` 改成 `ctx.current_paper_page_count`
  时，`fetch_by_year` 的 `ctx` 已经是 `FetchContext`（后来叫 `YearFetchSession`），不是 `SessionContext`。
  从此这个数一直是 0。
- **改法**：每年开头清 `fetcher._session_ctx.current_paper_page_count = 0`，状态行读同一个对象。
  新增回归用例：页完成回调里给该计数器 +1，状态行应为 `pages=1`。

### 2026-12-18：seen/dedup 分两层——轮内自检 + 年记录用位置游标

- **轮内（`BatchFetchSession`）**：新增 `_rows_seen`（解析成功、进入去重判断的行）与 `_added_count`
  （真正追加进 list 的行）；`counts_consistent()` 断言 `rows_seen == dedup_count + added_count`；
  `dedup_count` 恢复为**本轮实际重复**（包括续跑按页对齐重读到的缓存行——它们确实"本轮又拿到一次"）。
  year / direct 抓完各打一条 WARN（若不自洽）。
- **年记录（持久化）**：`seen_total = max(BatchFetchSession.start_index, 桶长度)` —— 位置游标跨中断
  累计、含重复行；`dedup_count = seen_total − cached_total`（派生的"累计多出来的行"）。
  修掉中断场景：11 行（1 重复）断在第 1 页后，续跑原来报 seen=10/11（那一轮的 dedup 没落盘），
  现在 seen=11/11 且 is_complete。
- **`normalize_year_fetch_diagnostics`**：仍以 seen 为准，但 seen/cached/dedup 对不上时打 WARN
  "inconsistent diagnostics" 再修回（旧快照才可能触发；现有 400 条 year record 全部一致）。
- **测试**：新增 11 行中断续跑回归、BatchFetchSession 计数恒等式用例；改了旧
  `test_resuming_a_year_page_…` 的说明（年记录 dedup=0 是 seen−cached，不代表本轮没重读）。

### 2026-12-18：Bucket — 年份持久化数据的独立类型

- **背景**：user 明确"fetchsession 都是用于当轮抓取的"；此前年份持久化数据散在
  `old_year_buckets`（行）、`year_fetch_diagnostics`（诊断）、`partial_year_start`（续跑位置）三个字典里，
  而且 `BatchFetchSession` 被缓存播种（把行也装进去）—— 它就不再只是"一轮抓取"。
- **新增 `Bucket`（`code/fetch_session.py`）**：`year` / `citations`（行，去重后） / `histogram_count` /
  `seen_total`（位置游标） / `termination_reason` / `short_attempts` / `stalled` / `stalled_probe` /
  `resume_offset`；`cached_total` 与 `dedup_count` 是**只读派生**（不再两处各写一遍）。
- **转换函数**：`Bucket.from_persisted(...)` / `.diagnostic()` 对接落盘形状；
  `Bucket.new_session(fetcher, url, start_index=…)` → 只有位置 + 已有身份（续跑时才给）的空 session；
  `Bucket.absorb(session, fetcher, replace=…)` ← 本轮新增行（按身份合并 / replace 重建，同身份补 cite/cid）；
  `Bucket.preview_citations(session, fetcher)` 给中途保存用的并集预览。
- **`BatchFetchSession`**：新增 `_known_keys`（`run(seen_keys=…)` 省略时用它）；year 循环不再
  `_citations=list(旧桶)` / 不再传 `seen_keys`。
- **`fetch_by_year`**：循环开始时把年份数据读成 `buckets`，逐年 `Bucket` 改诊断、写回
  `year_fetch_diagnostics[year]`（唯一出口是 `bucket.diagnostic()`）；`empty_page` / 截断保留 /
  `force_year_rebuild` 统一走 `Bucket.absorb(replace=…)`。
- **测试**：`tests/test_bucket.py`（转换、续跑位置、absorb/replace/空页/同身份合并）；全套 768 OK。

### 2026-12-18：exact 模式忽略上次中断留下的续跑 offset

- **bug**：`--fetch-mode exact`（`force_year_rebuild=True`）重建整年时，`partial_year_start` 仍被读入并
  作为 `start_index`；这一轮 `Bucket→absorb(replace=True)` 把桶换成"从 offset 之后抓到的 suffix"，
  前缀被丢掉；而 `seen_total` 用绝对位置仍能数到 histogram → 年被判"完整"但缺前半段。
- **修**：`fetch_by_year` 里 `force_year_rebuild` 时把 `_bucket.resume_offset` 当 0（并打一行 INFO），
  `rescanned_from_zero` / `resuming_partial_year` 同源。`--fetch-mode force` 本来就清空状态，不受影响。
- **测试**：`test_exact_mode_ignores_a_saved_resume_offset`（从 0 抓、20 条齐全、offset 清空）与
  `test_normal_mode_still_resumes_from_the_saved_offset`（普通模式仍从 10 续），去掉修法时前者会失败。

### 2026-12-18：Bucket → PaperBucket；YearFetchSession 清掉未用字段

- `Bucket` 改名 `PaperBucket`（`code/fetch_session.py`，同步 `citation_fetch.py` / 测试 / AGENTS / README）。
- `YearFetchSession` 只留当轮真正被读的字段：`completed_year_segments` / `partial_year_start` /
  `probed_year_counts` / `probed_year_count_complete` / `cached_year_counts` / `dedup_count` /
  `year_fetch_diagnostics` / `counted_new_keys`；删除 `baseline` / `pending_years` / `current_batch` /
  `year_records` / `resume_from` / `fetch_policy` 及 `completed_years` / `all_citations` /
  `_replace_year_bucket` / `from_baseline`；两个构造点去掉 `baseline=`。
- 同日的 exact 模式修复（`--fetch-mode exact` 忽略上次保存的 resume offset、从第 1 页重抓整年，
  带两条测试）是单独的一条提交，见上一条；本条不含它。
- 全套 770 OK。

### 2026-12-18：direct 模式也走 PaperBucket（与 year 同口径）

- `PaperBucket` 支持 direct：`year=None`；目标条数统一为 `target_total`（year 写回 `histogram_count`、
  direct 写回 `scholar_total`）；`diagnostic()` 按模式输出 year / direct 两种诊断字典。
- direct 抓取改为：`from_persisted(None, old_citations, {scholar_total}, resume_offset=direct_next_index)`
  → `new_session()` → 跑完 `absorb(replace=……)` → `diagnostic()` 存 `direct_fetch_diagnostics`；
  每页/中断的中途保存也用 `preview_citations()` 走桶口径。替换规则与 year 相同：从头扫且本轮行数
  ≥ 桶 → 替换，否则按身份并集；`empty_first_page` 与 year 的 `empty_page` 一样不动桶。
- 口径变化：direct 的 `seen_total = max(位置游标, 桶大小)`、`cached_total = 桶.citations 数`、
  `dedup_count = seen − cached`（不再用 `len(fresh)+dedup` 与 `len(fresh)`）；中途保存与最终保存一致。
- 顺带修正：同一轮内续跑的 direct `BatchFetchSession` 起始位置用绝对偏移，保存的
  `direct_resume_state.next_index` 不再是后缀内的相对值（连断两次会从错误位置续）。
- 测试：更新 direct 日志/快照断言（旧 4 + 新 3 → `seen_total=7`），新增 direct 桶诊断与绝对续跑位置用例；
  全套 772 OK。

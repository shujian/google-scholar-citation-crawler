# Work Notes: Google Scholar Citation Crawler

本文档记录开发中的关键技术细节、架构决策和踩坑记录。按时间顺序的更新历史见 [_update_history.zh.md](_update_history.zh.md)。

## 2026-10-14: 数据修复工具为什么单独放 `code/data_upgrade/`

**问题**：`fix_diag_from_year_record.py` / `fix_output_fetch_state.py` 平铺在 `code/` 下，与
`output_state.py` / `citation_*.py` 这些主线模块同级，看不出它们**不在抓取流程里**。

**做法**：`code/data_upgrade/`（带 `__init__.py`）承载一次性数据修复/升级工具；主线入口
`python -m code.scholar_citation` 一字未动。**这些是数据修复/升级工具，与主线入口分开。**

**坑（移动会真实踩到）**：两个脚本为了支持「直跑脚本路径」都有一段 `sys.path` 引导：
`sys.path.insert(0, dirname(dirname(abspath(__file__))))`。原先脚本在 `code/` 下，两层 `dirname`
正好是项目根；移进 `code/data_upgrade/` 后必须改成**三层**，否则直跑时 sys.path 里进的是 `code/`
自身、`from code.output_state import PaperFetchState` 解析不到（`code` 会落到标准库）。
模块形式 `python -m code.data_upgrade.fix_*` 本身不受影响（cwd 已在 sys.path），但两种形式都要保住。

**「无引用」的核实口径**（先验证再搬）：`grep -rn "<模块名>" code/ tests/ *.md`，两个候选的命中只有
文档清单 + 模块自身；`run.sh`、容器根 `preflight.sh`、`run_all_tests.sh` 均无引用 → 可搬。
**被 import 的就必须留原地**：反例是 3.b 的 `json_to_md.py` —— 它被
`tests/test_build_md_status.py`（`from code.json_to_md import build_md`）与
`tests/test_atomic_save.py`（`import code.json_to_md as jm`）import，且是正式报告生成路径，
所以判定**不搬**（本次跨仓库任务里 3.b 因此无改动）。

**副作用检查**：`tests/test_no_env_config.py::_iter_code_modules()` 只 `os.listdir(CODE_DIR)`
顶层 `.py`、**不递归** —— 搬进子目录的模块不再被该守卫扫描。这两个脚本本来就不读环境变量，
边界没有因此松动；但**今后往 `code/` 的任一子目录加「读环境变量」的模块，该守卫不会报错**
（遗留弱点，本轮未扩大守卫范围）。

## 2026-10-13: 「输出期去重」的身份键：标题不是身份

**为什么输出期还要去重**：抓取期 `fetch_session` 用 `citation_identity_keys()`（含 `cites_id` 键）
去重，但跨运行合并是"新结果与缓存取并集、绝不删行"（保权威性），所以同一 cluster 会在两次抓取
之间以"arXiv 版 + 正式版"两套元数据各留一行 —— 输出期去重就是为了收掉这种**同 cluster** 的重复。

**坑**：输出期那条身份键里额外塞了一个 `title\t<归一化标题>`，本意是"同一个 cluster 换过元数据
或没 id 时也能收掉"，实际效果是**把不同 cluster 的同名条目也收掉了**：实测旧快照因此从 9200 掉到
8971（229 条），其中 201 条是同标题、**不同** `cites_id` 的两条独立条目（K123 要求各留一条）。

**现在的口径**（`citation_output_identity_keys()`）：

| 行的情况 | 身份键 | 结果 |
|---------|--------|------|
| 有真实 `cites_id` | `cites_id\t<id>`（**只发这一条**） | 同 id 才合并 |
| 无真实 `cites_id` | `meta\t<title>\t<venue>` 或 `…\t<authors>`（全等） | 全等才合并 |

有 id 的行与无 id 的行永不互相匹配（一侧换过 id 的"同一条"会各留一行 —— 保守，符合
"宁可两条、不可误合"）。真实快照：9200 → 9172，折叠的 28 条**全部**同 `cites_id`；无 id 的
2191 条一条未丢。

**回归测试**：`tests/test_output_dedup.py` 的 `OutputDedupSnapshotRegressionTest` 直接读
`paper_downloader/main/paper_citations.json`（只读、文件不存在即 skip，保持 hermetic），断言的是
**语义**（"只有同 id 才允许折叠、无 id 一条不丢"）而不是 9172 这个数字 —— 该快照每天重抓都会变。

## 2026-10-08: "看起来像 id 的哨兵值"比空值更危险

scholarly 用行的 `data-cid` 拼 `url_scholarbib`；行没有被建 cluster 时属性缺失，`.get()` 返回 `None`，于是 URL 里出现 `info:None:scholar.google.com`。原正则 `info:([^:]+):` 会**成功匹配**并把 `'None'` 当 cluster id 存下来。

为什么比"取不到"更糟：`cites_id` 同时是**身份键**和下游的**主键**。空值只是退化为 `title+venue` 兜底键；而 `'None'` 会让所有这类行共享同一个键 `cites_id\tNone` —— 不同论文被当成同一条被去重，下游还会拿一个不存在的 id 去查 progress。

判据：**解析外部 id 时，正则匹配成功 ≠ 取到了合法值**。凡是把字符串当标识符的地方，都要显式排除"空、None、null、n/a"这类占位串，并且最好收敛到一个 `_clean_*` 函数（本次是 `_clean_cites_id`），让所有入口共用。

---

## 2026-10-08: 一个布尔字段不能同时回答两个问题

`complete_fetch_attempt` 被三个地方读作"本次抓取是否正常跑完"，却被 `_compute_data_complete()` 按"数据是否完整"写。两个问题在不同时点取数（写快照时 vs 读状态时），于是同一个文件里 `fetch_complete` 与它互相矛盾 68/247 篇——**不是有人写错，而是一个名字承担了两个语义**。

落地约定：
- `fetch_complete`（输出条目）= **数据完整性**，唯一权威是 `PaperFetchState.is_complete()`；
- `_fetch_state.complete_fetch_attempt` = **本次尝试是否干净跑完**（`empty_page`/`empty_first_page` 记为 False）；
- `rough` 模式要的是后者，`need_fetch()`/状态判定要的是前者。

同类教训：`seen_total` 也曾同时被当作"去重行数"和"缓存+重复数"。**给字段定语义时先问：谁读它、要回答什么问题**；一个字段被两类读者用时，拆开而不是折中。

### 派生结论：状态不能压过证据

"诊断说完整"是**声明**，"citations 数组里有行"是**证据**。只信声明时，一篇 0 行的论文会被判 complete 并永远跳过。规则：**声明与证据冲突时，以证据为准，并且冲突本身要能触发重抓**（`resolve_citation_status_from_output()` 在诊断为完整但数组为空时返回 partial）。
同理，Excel 的行号不能用数据里的编号（`pub['no']`）而要用位置——编号缺失或重复时位置仍然唯一。

---

## 2026-10-08: "两份入口"与"先问后加载"——两个反复出现的结构性坑

### 一份入口只能有一个

`code/cli.py` 曾复制了 `scholar_citation.main()` 的实现并分叉出必崩代码（对 `AuthorProfile` 调 `.get()`），而且**死代码不会自己暴露**：它没有调用方、没有测试，只在阅读时才发现。判据：**同一职责若有两份实现，删掉非活路的那份**，而不是让它们"保持一致"。

### 决策函数的输入必须已经就绪

`has_pending_work()` 在 `main()` 里先于 `run()` 被调用，而它依赖的输出状态是在 `run()` 里加载的。结果：判断恒为"有活"，短路分支成为死代码，且没有任何报错。
→ 判据：**任何"根据状态做决定"的方法，要么自己保证输入就绪（本项目选择在方法内按需加载），要么在签名上强制传入**。不要依赖"调用顺序恰好正确"。

### 开关的三种坏状态

`-v` 被接受但从不生效（接线在死代码里）；`--accelerate` 在缺少另一个开关时被静默忽略（README 又把它列为独立开关）；`--limit 0` 因 falsy 从"0 篇"变成"全量"。
→ 判据：**显式传入的参数要么生效、要么报错，不能静默改变含义**。范围校验放在 `parse_args()`：非法值直接 `parser.error`，比在深层的 `if self.limit and ...` 里靠真值判断安全得多。

---

## 2026-10-08: 写盘路径的三条硬规则

1. **状态文件必须原子写**：本项目把"跨轮状态"放在输出 JSON 里，半截文件读回就是"没有任何状态"（citations 输出）或直接崩（profile）。`write_json_atomic()`（tmp + fsync + `os.replace`）是唯一写入方式；读取侧遇到坏文件要**备份 + 明确告警**，不能静默 `{}` —— 静默会让"整库重抓"看起来像正常运行。
2. **附属产物不能阻断主产物**：Excel 是给人看的视图，它的失败只应降级为警告。原实现的失败点在 JSON 之后且无保护，于是"数据已存但进程报错退出"，还会盖掉末尾的 Done 汇总。
3. **`_save_output` 必须幂等**：退出路径会保存两次（显式 + `finally`）。幂等的前提是"不销毁下次保存还需要的内存态"——原实现在保存里清空 `_mid_paper_state`，第二次保存就退化成运行前旧状态。规则：**清理放在运行开始，不放在写出里**。

另外：profile 报告某篇 `num_citations == 0` 时，`skip_zero` 分支不得覆盖 `citations: []` —— "Scholar 说 0"和"我们没抓到"是两回事，前者不应删除已抓到的数据。

---

## 2026-10-08: 续抓的三条状态通道，哪些能跨运行、哪些不能

### `_start_index` 的语义（最容易写错的一处）

它同时被当作两样东西用：**页对齐重取的依据**（`page_start` + `in_page_skip`）和**已保存条数**（重试跳过）。这两者在正常情况下相等，只在"某行被消费后失败"时分离。此时必须把游标退回——否则重试会跳过那一行（静默丢一条引文）。
→ 规则：**append 之前的失败要回退，append 之后的失败不回退**。这是"游标语义"与"保存语义"同源导致的必然歧义，改代码时先想清楚这一点。

### `seen_total` 必须按"去重后的行数"记

年扫描续抓时会用该年缓存**播种** batch，因此"返回行里已缓存的部分"会被登记为 dedup；而 `seen_total = cached_total + dedup` 会把它们算第二遍。缓存桶已是 `cached ∪ new`，所以 `seen_total` 只能等于桶的行数，dedup 只能是诊断信息。
→ 判据：**任何"缓存数 + 重复数"的口径，都要先确认重复项是否已在缓存数里**。本项目在 direct（batch 不从缓存播种，dedup 是批内重复）与 year（batch 从缓存播种）两条路径上的答案不同，helper 不能共用同一个公式。

### 哪些续抓状态可以跨运行持久化

| 状态 | 能否跨运行 | 原因 |
|---|---|---|
| `partial_year_start`（年内偏移） | **能** | 它只描述"这一年在哪个位置断了"，而该年按定义仍不完整；probe 变大时正好从断点继续 |
| `direct_resume_state`（direct 偏移） | 只同 run | 跨运行信任旧偏移，等于假设列表头部没变；direct 列表短，重走代价可接受 |
| `completed_years`（本 run 已完成年份） | **不能** | 年份循环的"已完成"判断在 probe 比较**之前**，跨运行保留会让 probe 说"这年变多了"的年份也被跳过 |

### year 模式的 materialize 不能被"变小即合并"覆盖

`_materialize_citation_cache` 的"结果比缓存小就按 identity 合并"是为 **direct**（fresh 就是整份列表）设计的。year 模式已经在逐桶做 replace/merge 决策，再套一层合并会把 `--fetch-mode exact` 有意缩小的桶又填回去。故加 `authoritative` 参数由调用方声明语义。

---

## 2026-10-08: 页面级重试必须有退出条件（PageVisit 的无限循环）

### 为什么"无限重试"看起来安全，实际最危险

`PageVisit.fetch()` 只 `continue`、从不 `raise`，于是**所有上层放弃逻辑都成了死代码**：`scholar_citation` 的 `MAX_RETRIES` 分支不可达、`wait_proxy_switch_fn` 无人调用、日志里"Rate-limit cooldown"每 5-10 分钟一行却永远没有结论。生产日志里 182h/59h 的单轮运行、6 页请求就是这种空转的直接证据。

判据：**"重试"必须有一层负责终止**。页面级只做"短重试 + 冷却"，冷却若干次后把控制权交回上层（上层的重试预算、退出码、存档逻辑都在那里）。

### 三个 stdin 陷阱（无人值守时同时出现）

1. 非 TTY 下不要走交互提示：`prompt_first_curl()` 有 `isatty()` 守卫，`try_interactive_captcha()` 漏了 → 在 `except` 分支里再抛异常，直接终止整轮。
2. `sys.stdin.fileno()` 必须在 `try` 内：真实管道/重定向下它会抛 `io.UnsupportedOperation`。
3. `select([stdin])` 在 stdin 已 EOF 时**恒为可读**，`readline()` 恒返回空串 → 24 小时 100% CPU 空转。空串必须当作"stdin 已关闭"处理，而不是"用户没输入"。

---

## 2026-10-08: stall 计数为什么一直没落盘（"内存正确、写出被覆盖"）

### 症状与定位

`stalled` 状态在代码、文档、测试里都存在，生产上却从未出现：247 篇输出里 `stall_signature` 全为空、76 个 run 日志里 `stalled` 0 次，`Mirror-Generative`(0/49) 从 8 月到 10 月每轮仍被计划 `+49 needed`。

链路是"写两次、后一次覆盖前一次"：

1. 抓取成功后主循环把 `_paper_states[title]` 换成 `PaperState(fetch=from_dict(快照).inherit_stall_tracking(旧))`，然后 `record_fetch_outcome()` 更新计数 —— 内存里正确。
2. 收尾 `_save_output()` 的 `_freshest_fetch_state()` **优先取 in-run 快照**（快照带 `fetch_strategy`，因为 year 模式总要带 live probe），再用 `PaperFetchState.to_dict()` 序列化 —— 而 `save_progress()` 构建的快照里没有 stall 字段（那时也还没有：快照在抓取过程中写，`record_fetch_outcome()` 在抓取返回后才调用）。于是计数被静默清零。

### 修法与验证方法论

- 修法：`_freshest_fetch_state()` 在用快照作为数据源时，从 `paper_states[title]`（抓取后状态）**额外搬运** `stall_signature`/`stall_count`；数据源本来就是 `paper_states` 时不动。
- 关键点：签名必须取自**快照派生的状态**，因为下一次运行对比的是落盘后的状态。测试里显式用 `PaperFetchState.from_dict(mid_snapshot).current_outcome_signature()` 生成签名，这样测试同时钉住"签名跨写盘/读回不漂移"。
- 方法论：**回归测试必须走生产路径的那条分支**。原测试 patch 了 `_load_citation_cache` 却从不设置 `_mid_paper_state`，于是 `using_snapshot` 恒为假——测试覆盖的是"没有快照"的分支，而生产永远有快照。凡是"同一份状态有两个来源、按条件二选一"的代码，测试必须显式覆盖**两个**来源，而不是让 mock 顺带决定走哪条。

---

## 2026-10-08: 「抓取返回值」与「权威性」的判定原则

### 一条通用规则

**一次抓取的返回值只能覆盖它确实覆盖到的数据；返回条数少于已缓存时必须合并，不能替换。**

原因：HTTP 200 + 无异常 ≠ 拿到了完整列表。空页（consent/拦截/未识别中间页）与截断页都会"静默成功"，而 year 模式的年份桶、direct 模式的整体列表都以"fetch 正常结束"为权威信号。旧实现在 year 模式下用空桶替换该年缓存（删数据），在 direct 模式下用 fresh 整表替换（同样删数据），两者只有在"整份列表为空"时才有兜底。

落地判据（按数据形状，而不是按"是否抛异常"）：
- 明确信号（`empty_page`）：该年 probe>0 却 0 行 → 完全不碰该年桶，且该年不计入 `completed_year_segments`（本 run 不重试意味着下轮才重试，这符合"空页是临时状态"的判断）。
- 弱信号（返回条数 < 缓存条数）：按 identity 合并（缓存行 + 新行），保留 `--fetch-mode exact` 的权威重建语义。
- 权威信号（返回条数 ≥ 缓存条数）：整表替换，允许丢掉 Scholar 不再返回的陈旧行。

### probe 权威性与"不在直方图里"

`no_probe_data_skip` 的语义是"该年不在 Scholar 直方图里 → 没有新内容"。这只有在**直方图对本篇论文权威**时成立。探测失败时 `scholarly_session.probe_citation_start_year()` 的回退路径（DOM 选择器失配走 Fallback 1/2/3）只收集年份集合、**不写 `probed_year_counts`**，于是下游拿到空字典——此时"不在直方图里"退化为"我们什么都不知道"，必须抓取而不是跳过。
→ 判据：跳过需要 `histogram_authoritative = Σprobe > 0`；否则打印原因并抓取。该分支原先也不看 `--fetch-mode`，所以 `force` 都救不回来，这是"静默缺口"的根源。

**同一份状态在两处被解读时的配套要求**：既然"探测失败"要退化为"什么都不知道"，那么探测函数必须在**所有出口**（含失败 return）清空 `probed_year_counts`。原实现的复位写在"页面取回成功之后"，失败路径直接 return，于是上一篇论文的直方图被当作这一篇的期望值使用——这是"同名不同物"在 probe 上的第三次复发（前两次是 `partial_year_start`、`dedup_count`）。

---

## 2026-10-08: NO_PROXY 与 scholarly 补丁的启动期契约

### 为什么必须在 import scholarly 之前处理 NO_PROXY

httpx 0.27.2 在 `Client.__init__` 里把 `NO_PROXY` 的每一项解析成 URLPattern：非 IPv6 形态才走 `all://*{host}`。`is_ipv6_hostname('[::1]')` 为假（带方括号），于是生成 `all://*[::1]`，`URLPattern` 构造时抛 `InvalidURL: Invalid port: ':1]'`。scholarly 的 Navigator 是 import 期单例，其 ProxyGenerator 立刻建 `httpx.Client`，所以失败点在 `import scholarly`，不在我们的代码里。

→ 任何依赖 httpx 的进程都不能假设环境干净。规范化必须放在"包被导入时"和"主入口导入 scholarly 之前"两处，且必须幂等（两处都会执行）。

### 补丁点自检：为什么值得在启动时直接 raise

12 个补丁点里多数属于"赋值成功但语义可能变"的类型。属性被改名 → `AttributeError`（响亮）；符号还在但语义变了 → 静默失效。`_citedby_long` 就是活样本：文档里写了半年"按年份分段加延迟/续跑"，实测一次都没执行（scholarly 只在对象带 `bib` 键时才走到它，而 direct 的 citedby stub 没有该键）。

→ 判断一个补丁点该不该保留的标准：先用 grep 证明补丁体在真实调用路径上可达，再写进文档。自检只能覆盖"改名"这一类，但成本极低（9 次身份比较），能把"升级 scholarly 后悄悄失去限速/浏览器头"变成启动错误。

---

## 2026-10-04: "重复结果就停止重试"（stall）的设计与边界

### 规则与实现

需求（用户定）：**连续两次得到相同结果，在"当前状态下"不再重试**。"当前状态"用**结果签名**表达——签名只包含会随抓取变化的量，因此 Scholar 计数一变，签名就变，自动恢复重试。

- 签名（`code/citation_cache.py: fetch_outcome_signature`）
  - direct：`direct:{seen}/{scholar_total}`（例 `direct:0/49`）
  - year：`year:{Σseen}/{Σhist}={缺口数}[{短年:seen/hist},...]`（例 `year:241/235=2[2026:64/66]`）——**必须带上短年**，否则"填平 A 年、B 年仍缺"会被误判为"没变化"。无 diagnostics → 返回 `''`（不参与判定）。
- 状态（`code/output_state.py`）：`_stall_signature` + `_stall_count`，随 `_fetch_state` 持久化；`record_fetch_outcome()` 在每次抓取返回后更新（相同 → count+1，不同 → 重置为 1）；`is_stalled()` = `count >= STALL_AFTER_ATTEMPTS(2)` 且当前签名与记录一致且无 `scholar_changed`。
- 状态值：`resolve_citation_status_from_output()` 新增 **`stalled`**（仍在 need_fetch 之外 → 不发请求）。主循环打印 `-> stalled (same result N runs in a row)` 并保留已抓到的 citations；运行摘要打印 `Stalled (skip): N`；计划末尾打印 `Skipping N stalled paper(s)`。
- 阈值：`code/config.py: STALL_AFTER_ATTEMPTS = 2`（经 common 再导出）。

### 三个必须注意的边界

1. **中断不计入**：`record_fetch_outcome()` 只在抓取**正常返回**后调用；抛异常/被 Ctrl+C 的尝试到不了那里。所以封锁、验证码这类"报错型失败"不会把论文判成 stall（否则两次偶发失败就会误停机）。
   但**"0 行/短页型"失败是正常返回的**——如果连续两次都是"页面被静默截断"，会被判 stall。这是该规则的固有权衡（用户明确接受 2 次采样）。
2. **状态重建必须继承计数**：每次抓取成功后 `_paper_states[title]` 会被 `save_progress` 写的 cache 快照**整体替换**，而快照不知道 stall 字段——不处理的话计数每轮都从 1 重新开始，规则永远不生效。`inherit_stall_tracking()` 在替换处搬运；相关回归测试 `test_two_identical_outcomes_stall_the_paper_across_runs` 覆盖"连跑两轮后写盘再读回仍 stalled"（同时验证签名跨持久化不漂移）。
   → **2026-10-08 更正：这一条只做对了一半。** `inherit_stall_tracking()` 让内存里的计数正确，但**落盘**时 `_save_output._freshest_fetch_state()` 又会用 in-run 快照覆盖（快照带 `fetch_strategy` 却没有 stall 字段），刚记下的计数被丢掉 —— 生产数据里 247 篇没有一条带 `stall_signature`，`stalled` 一次都没出现。那个回归测试之所以是绿的：它 patch 了 `_load_citation_cache`，从不填充 `_mid_paper_state`，于是走了 `paper_states` 回退分支，恰好绕开了出问题的分支。详见下方 2026-10-08 节。
3. **手动解锁口**：`--fetch-mode force --skip N-1 --limit 1` 会清掉该论文状态（stall 字段随状态一起消失）→ 立即重试。若某次 stall 是误判（例如让代理换了 IP、Scholar 页面变正常），用这个恢复。

### 与"作者页计数 > 实际可列出条目"的关系

`Mirror-Generative`（0/49）经用户在浏览器确认是 Google 侧空页；同族的 `PRIMT`(31/32)、`Getting more from less`(16/17)、`Learning to generate personalized…`(16/17)、`LLMs are limited in out-of-context…`(8/9) 是"少 1 条"。这些论文在**连续两轮**产出同一签名后会自动停抓（此前每轮白跑一次请求/整张列表）。当前已有数据里没有任何 stall 字段 → 首次生效前它们各需再抓 2 轮。

---

## 2026-10-04: "0 行页面"的诊断设计，以及 probe 年份记录为什么不能丢

### 0 行页面为什么必须显式记录

一次请求完全成功（HTTP 200、无异常）却解析出 **0 行**，与"这篇论文确实没有引用"在抓取路径上**无法区分**：迭代器直接 StopIteration，批量层只看到"列表耗尽"。而 scholarly 自身只拦带 captcha id 的页（`gs_captcha_ccl` / `recaptcha` / `captcha-form`，以及会抛 `DOSException` 的 `rc-doscaptcha-body`），所以能走到解析层的 0 行页**必然不是验证码页**——真实原因只剩：空结果集 / 同意页 / 未识别的中间页（重定向由 scholarly 的 302 分支在会话内跟随）。

因此诊断点必须放在**唯一能看到原始页面的地方**：`patched_load_url`。原来的写法

```python
if page_size:                       # 0 行 → 什么都不打印
    print(f"        Page items: {page_size}")
```

把已经算出来的关键事实丢掉了。现在改为：引用列表页 0 行时调用 `record_zero_row_citation_page()`，打印
`Page items: 0 (no citation rows) [no results container; banner='...'; markers=...]`
并把证据存进 `ctx.last_page_evidence`。证据字段：`rows` / `results_container`（是否有 `#gs_res_ccl_mid`）/ `result_banner`（`gs_ab_mdw` 里的结果计数或提示文案）/ `markers`（captcha、consent、unusual_traffic、no_results）。

随后由**知道期望值的调用方**下判断，把术语写进状态，便于事后区分：

| 场景 | termination_reason |
|---|---|
| direct：0 行但 `scholar_total > 0` | `empty_first_page` |
| year：某年 probe > 0 但该年 0 行 | `empty_page` |
| 期望本来就是 0（空年份 / 首次就无引用） | 保持 `iterator_exhausted`，不误报 |

注意：`termination_reason` 只被存储/展示，**任何代码都不据此分支**，所以新增取值是安全的（各 normalizer 都以 `iterator_exhausted` 为默认值原样透传）。

### probe 年份记录被丢弃 → 不只丢日志，还会误判完整

`build_year_records()` 里"哪些年份记录保留"的过滤条件原本读**外层** `year_ctx.probed_year_counts`：

```python
for year, diagnostic in list(diagnostics.items()):
    if year not in year_counts and year not in (year_ctx.probed_year_counts or {}):
        diagnostics.pop(year, None)          # ← 外层永远是 None
```

而 probe 只写在内层 ctx（`_fetch_by_year` 自建并同步到 `fetcher._live_probed_year_counts`），外层 ctx 的 `probed_year_counts` 恒为 `None`（`fetch_citations_with_progress` 里创建时显式写死）。于是当一次抓取**完全没抓到引用**时，所有年份记录会被清空——正好是最需要证据的情形（`empty_page` 被抹掉）。更严重的是第二个后果：

`build_citation_count_summary()` 在存在逐年记录时，`histogram_total = Σ 各年 histogram_count`。丢掉"有 probe、无缓存"的年份记录，也就把**那几年的 probe 数从聚合里删掉**，聚合因此可能满足 `seen ≥ hist` → 论文被判 complete → 该年永远不再重抓。可复现的例子：2024 抓到 2/2、2026 probe=3 但页面 0 行 —— 旧代码聚合只剩 2/2，判"完整"；修复后保留 2026(0/3)，判"未完成"并重抓。这条路径**要求"某年被 probe 说有引用、而该年一次抓取后仍为 0"**，与"详细引用下载没有完成"的现象一致，是此前"永远 complete"类问题的可达成因之一（`_update_history.zh.md` 与本文档都已更正先前过强的归因）。

### 排查方法论补充

- **"静默成功"比报错更危险**：凡是"请求成功但结果为空/异常小"的地方，都要在**知道期望值**的那一层留下可区分的记录（本项目的期望值来源：direct 的 `scholar_total`、year 的该年 probe 数）。
- **同一份状态在两处被解读时，先对齐口径来源**：内层/外层 ctx、live 与持久化 probe 这类"同名不同物"的字段，是本项目反复出问题的形式（此前 `partial_year_start`、`direct_resume_state`、`dedup_count` 都有同类记录）。
- 审查日志时注意：**没打印不代表没发生**。本次两个信息丢失点都是"算出来了但不打印/不保留"。

---

## 2026-10-04: 完整性判定为什么必须"按年"，以及中断状态为什么会丢

### year 模式：聚合 `<` 单年

`histogram_total`/`seen_total` 都是各年求和，因此 `Σseen ≥ Σhist` **不蕴含** 每年 `seen ≥ hist`。缓存桶与 Scholar 直方图本来就不一致（缓存里可能有直方图不列的年份、或某年多于 probe），于是"某些年多出来的量"会抵平"另一年真正没抓全的缺口"。

判定口径必须与抓取时的跳过口径一致：`fetch_by_year` 决定跳过某年用的就是 `prev_seen >= live_count`（该年自己的数），所以完整性也必须逐年比较，否则会出现"抓取逻辑认为该年该抓、完整性逻辑认为整篇已完成"的自相矛盾，而赢的总是后者（状态被写成 complete → 不再进 need_fetch）。

落地：
- `year_records_data_complete(records, summary)` = 聚合成立 **且** 每年 `seen_total >= histogram_count`（无 records 时退化为原聚合规则，保持旧状态兼容）。
- `year_records_gap(records)` 返回 `(各年缺口之和, Σseen, Σhist)`；Fetch plan 的 `needed` 用它，展示时附 `[short years: 2026(4/5)]`。
- 逐年的 `seen_total` 在 `_normalize_year_fetch_diagnostics` 里取 `max(记录值, cached+dedup)`，因此只要该年确实抓够过就不会误报缺口——不会引入"永久 incomplete"式的反复重抓。

### 中断状态：`_mid_paper_state` 是内存态，落盘的是运行前旧状态

- `save_progress()` 把每篇论文的完整快照（含本次 live probe 的 `year_records`、已抓到的 `citations`、`direct_resume_state`）写进 `_mid_paper_state`，**只在内存**。
- 正常收尾时 `_save_output()` 从前一处读到的快照刷新 `_paper_states[title]`，所以"成功的抓取"没问题；但被中断的论文不会走到那一步，`_save_output` 只能写运行开始时的旧状态，并且随后把 `_mid_paper_state` 清空 → 本次的 probe/引用/断点全部蒸发。
- 后果：不仅断点丢失（`partial_year_start`、`direct_resume_state` 本来就不跨运行持久化），更严重的是**论文被判为完整**，于是下次连"要不要重抓"都不会问。

落地：`_save_output()` 优先取 in-run 快照（状态与 citations 都取），但**只允许自带 `fetch_strategy` 的快照覆盖旧状态**。原因（踩过的坑）：direct 模式中途 save 的快照里 `fetch_strategy`/`direct_fetch_diagnostics` 都还是 `None`（它们要等 batch 跑完才建），而 `_infer_strategy_and_summary()` 会因为存在 `year_records` 把它推断成 year 模式，再按 year 的按年规则判成 complete —— 一篇只抓到 30/45 的 direct 论文就会被写成完整。回归测试 `test_save_output_ignores_direct_snapshot_that_lacks_diagnostics` 固定这个行为。

### `complete_fetch_attempt` 改为三态（None=未知）

历史遗留：该字段 2026-04-17 引入，5 月才补齐"从快照恢复"，期间落下的 `False` 既可能表示"真没跑完"，也可能是"当时没写对"。文件里 `false` 与"键缺失"（旧状态）被 `bool(...)` 压成同一个值，无法区分。现在 `from_dict` 把缺失/`null` 映射为 `None`（未知），显式布尔才是确定值；写入侧用与 `is_complete()` 相同的按年规则计算，保证文件不自相矛盾。**注意：`complete_fetch_attempt == False` 目前不参与任何"要不要抓"的决策**——若要据此重抓，会波及 65 篇陈旧状态（其中只有 1 篇真有可观测缺口）。

### 排查方法论（本次踩的坑）

1. **不要用 `len(citations) vs scholar_total` 判断"抓全没有"**：year 模式不覆盖 unyeared 引用（`histogram_total` 天然小于 `scholar_total`），direct 模式的 dedup 会让 `seen > cached`。权威口径是 diagnostics 的 `seen_total`。
2. **复现 `cache_status` 的原地修改**再做离线验证：它会把 `num_citations_on_scholar` 同步成档案页计数、必要时置 `scholar_changed`。少了这一步，status 会算成 complete，从而得出"plan 与 status 不一致"的假结论（本次已撤回）。
3. **日志解析要锚定行首**：`^\[(DIRECT|YEAR)\]` / `^\[N/247\]`，否则会把日志里其他位置的同名文本当成计划项，得出错误的"计划里 X 却没抓"。
4. 验证"新规则会不会引发大规模重抓"：用真实输出跑一遍 `run()`（`_run_main_loop` 打桩），对比新旧规则的 `need_fetch` 集合。本次为 52 → 52（零新增）。**打桩时务必照抄 `results[:] = [None] * len(publications)`**，否则 `_save_output` 会把空结果写出去（本次在临时副本上踩到过，真实输出未被波及）。

### 已知未修（需产品决策）

- **`scholar_unyeared_count` 的真实含义**：它是 `scholar_total − histogram_total`，即 Scholar 自己的"Cited by N"与它自己直方图各年之和的差，**不是**"我们抓不到的无年份引用"。命名有误导性：year 模式在年份批次里会做 year 回填（`code/citation_fetch.py:843` 传 `fallback_year=year`，`citation_identity.py:101` 在 bib 无 `pub_year` 时用它），因此"在某年标签下抓到的引用会被填上该年"并正常计入该年 `seen`；对差额代码也不是放弃，而是放宽遍历起点（conservative start_year）。
  直方图本身并不可靠，双向都会错：真实数据里存在 `cached_total > histogram_count` 的年份（如 `Deep matrix factorization` 2024 cached 177 / probe 169，`Adaptive nearest neighbor` 存 143 > "Cited by" 141），说明年份查询能返回比直方图更多的条目。
  **未验证**：那些差额引用是否在任何年份标签下都不会被返回（若确实不会，year 模式就系统性覆盖不到它们，需要一条全量/无过滤通道）。验证方法：挑一篇这样的论文做一次无过滤（direct）全量抓取，与 year 模式的结果比对。
- **direct 模式中断**：快照里没有 dfd，因此只能保住"已抓到的引用"，缺口仍靠旧状态判断（若旧状态完整、只因 `scholar_changed` 才重抓，中断后可能丢掉这次重抓）。彻底解法是让 `save_progress` 在 direct 中途也生成一份 `direct_fetch_diagnostics`。
- **`Mirror-Generative` 类（0/N）**：**已确认是 Google 侧问题**——用户在浏览器直接打开该 `oi=bibs&cites=...` 链接，Scholar 自己的页面就返回空结果（作者页却写 "Cited by 49"），所以既不是爬虫解析、也不是封锁/中间页。诊断已就位（日志会打印 `Page items: 0 (no citation rows) [证据]`，状态记为 `empty_first_page`），但**重试策略未改**：该论文每轮仍会发一次请求并支付延迟（约 1 页），只是现在日志和状态都明说了是空页。若要收敛（例如连续 N 轮空页后标记为"Scholar 无此列表"并暂停重抓、待引用数变化时再试），属行为变更，需另行决定。
  同族的另外 4 篇（`PRIMT` 31/32、`Getting more from less` 16/17、`Learning to generate personalized…` 16/17、`LLMs are limited in out-of-context…` 8/9）是"页面能返回但比作者页计数少 1"的情形，未逐篇在浏览器确认，但很可能是同一个"作者页计数 > 实际可列出条目"的成因。

---

## 2026-08-13: 浏览器指纹（UA/sec-ch-ua）从 cURL 联动采用的设计

### 为什么之前写死 Chrome 145

`_CURL_HEADER_ALLOWLIST` 的原设计注释：user-agent / sec-ch-ua / sec-ch-ua-full-version-list "必须保持彼此同步"，所以禁止从 curl 覆盖。这个顾虑本身成立，但结论错误——真正该做的是把它们**作为一组整体**从 curl 采用，而不是永远写死默认值。

### 新设计：全有或全无 + 版本一致性

`complete_browser_fingerprint(header_overrides)`（在 `code/scholarly_session.py`）：

1. **完整性**：三者任一缺失 → 整组丢弃（保留硬编码默认指纹），避免部分覆盖产生新的矛盾
2. **版本一致性**：正则 `\b(?:Edg|Edge|Firefox|OPR|Chrome)/(\d+)` 提取 UA 主版本，与 `sec-ch-ua` 中所有 `v="(\d+)"` 比对；UA 版本不在集合中 → 整组丢弃
3. **通过**：打印 `Adopted browser fingerprint from cURL`，三者在 session headers 中生效

### 覆盖的三条路径

- 启动 `_patch_scholarly` → `_inject_cookies_from_curl(saved_curl)`（从 curl.txt 自动加载）
- 交互式粘贴（`prompt_first_curl` / `try_interactive_captcha`）
- 403 重建 session：`_full_session_setup` → `_apply_browser_headers` 先应用硬编码默认、再 `update(ctx.injected_header_overrides)`，注入值覆盖默认值

### 测试与实现不一致的修复

`tests/conftest.py` 手工维护的 allowlist 已包含 `sec-ch-ua` / `sec-ch-ua-full-version-list` 但不含 `user-agent`，与生产 `_CURL_HEADER_ALLOWLIST` 漂移。改为 setUp 时直接引用 `_CURL_HEADER_ALLOWLIST` 常量，避免再次漂移。

### 排查方法论沉淀：cookie vs IP 级封锁的判别

当"刚注入另一台电脑的新鲜 cookie，下一条请求立即仍被 block"时，说明封锁对象是 **IP**（Scholar 的 sorry/429 是 IP 级累计计数），cookie 无法解除。判别依据：注入 cookie 后 `curl_page_count` 从 1 开始，第一个请求无延迟立即发出仍被拒。换 IP 才能解除。

### 操作注意（非代码）

- 当前 `output/curl.txt` 是登录账号 cookie（SID 全家桶 15 个），抓引用不需要登录，建议改用**未登录浏览器**的匿名 cookie（NID/AEC 即可），并注意勿把真实凭据留在仓库。
- 同一 IP 换 cookie 无法解除封锁，必须换代理 IP。

---

## 2026-08-11: 交互式 cookie 粘贴的误操作防护

### 设计

`_inject_with_cookie_retry()` 是共享的"粘贴直到成功或跳过"循环：

- **成功判定**：`inject_fn` 返回注入的 cookies 数 > 0
- **跳过**：按 Enter（空输入）→ 返回 False
- **重试**：`inject_fn` 返回 0（无 cookies）→ 打印重试提示，重新进入读取循环

### 为什么用无限重试而不是次数上限

交互式场景下用户随时可 Ctrl+C 退出或按 Enter 跳过，无限循环不会卡死。次数上限反而可能让用户在关键 captcha 恢复时被迫放弃。每次重试提示都说明"可能复制了错误的请求"，引导用户从 DevTools 重新复制。

### 与 scholar_citation.py 的接线

`prompt_first_curl` / `try_interactive_captcha` 接收的 `inject_fn` 是 `PaperCitationFetcher._inject_cookies_from_curl`（返回 cookies 数），辅助函数用它判定成功/重试，无需改动调用方签名。

---

## 2026-08-11: curl_cffi 全面失败 → 改用 scholarly 原生 httpx（最终结论）

### 为什么 curl_cffi 无论如何都被 429

**现象**：crawler 引用页（`/scholar?cites=`）429，但 profile 页（`/citations`）正常；浏览器和命令行走同一代理。

**对照实验**（同一代理 185.94.29.86、同一 header、同一 cookies）：
- 标准 curl (libcurl) → 引用页 200 ✅
- httpx 0.27.2 → 引用页 200 ✅
- **curl_cffi（所有 impersonation 目标）→ 引用页 429/超时** ❌

**结论**：curl_cffi 的 TLS/HTTP2 指纹在 Scholar 的引用搜索端点（`/scholar?cites=`）被识别。这个端点反爬检测比 profile 页严格得多。TLS 指纹模拟（chrome145 等）无法通过——**问题在库本身，不在指纹目标选择**。

**教训**：TLS 指纹模拟不是万能的。Google 的反爬除了看 TLS 指纹，还会综合 HTTP/2 帧细节、请求时序等。curl_cffi 模拟 Chrome 145 指纹与真实 Chrome 存在微小差异（如 ECH 扩展配置不完整），在宽松端点不触发、在严格端点（引用搜索）触发。

### httpx 替代方案

scholarly 原生就用 httpx.Client（`_session1`/`_session2`）。改造极简：

```python
def _make_http2_session():
    return httpx.Client(http2=True, follow_redirects=True)
```

- httpx 的 `session.headers.update()` / `session.cookies.set()` / `cookies.clear()` 与 curl_cffi 完全兼容（interactive.py 的 cookie 注入无需改动）
- `_BROWSER_HEADERS`（Chrome 145 headers）照常注入
- httpx 已在 scholarly 依赖链中，无需新增

### 经验总结

1. **排查顺序**：先排除 TLS/header/cookie（profile 页 200 证明链路对），再怀疑 HTTP 客户端库。对照实验（不同库同配置）是决定性手段。
2. **不要迷信 TLS 指纹模拟**：curl_cffi 声称"浏览器不可区分"，实际在 Scholar 引用端点上失败。scholarly 原生的 httpx 反而成功。
3. **proxy 出口 IP 的验证方法**：`httpbin.org/ip` 看出口 IP，`--noproxy '*'` 绕代理看真实 IP，`scutil --proxy` 看系统代理，FlClash 控制 API（`127.0.0.1:9090/configs`）看 TUN 状态。

---

## 2026-08-11: 下载失败定位 = 代理 IP 限流（非 TLS/cookie）+ Fetch plan 缺口语义

### 429 限流的排查方法论

**现象**：浏览器能访问 Scholar，但爬虫 citations 页面报 `Cannot Fetch from Google Scholar`。

**排查层次**（从协议栈自顶向下）：
1. **TLS/headers/cookies** → 用爬虫的 patched session（curl_cffi chrome145 + 注入 cookies）直接请求：
   - Profile 页面 HTTP 200，含作者名 → TLS/headers/cookies **正确**
   - Citations 页面 HTTP 429 → **IP 级限流**
2. **网络路径** → 对比出口 IP：
   - 代理出口：185.94.29.86（海外，被 Scholar 限流）
   - 直连：202.119.41.110（南京，Google 被墙，连接超时）

**结论**：爬虫必须走代理（直连被墙），但当前代理节点 IP 已被 Scholar 标记（429）。换代理节点即可。**这不是代码问题**——profile 200 已证明整条 TLS/header/cookie 链路正确。

**区分手段**：profile 页面 vs citations 页面。Scholar 对普通页面和 citations 搜索结果页的限流策略不同——citations 页（`/scholar?cites=`）触发频率限制更敏感。测试时务必分别请求两类 URL，不要只测首页。

### scholar_changed 残留导致完整论文被重复抓取

`cached == scholar_total` 且 `is_complete() == True` 的论文，因 `scholar_changed` 标志残留（上次引用数变化时 `mark_scholar_changed`，fetch 中断未 `clear`），`need_fetch()` 仍返回 True。这些论文数据完整、无真实缺口，重抓只是浪费请求（且加重限流）。

Fetch plan 修复仅过滤了**显示**。深层问题（`scholar_changed` 残留导致重复抓取）仍在——完整论文仍会被程序重抓。若后续需要，可在 `cache_status` 中对 `is_complete()` 且 `seen >= target` 的论文清除残留的 `scholar_changed`。

### Fetch plan 缺口语义

真实缺口 `needed = max(0, target - seen)`，其中：
- year 模式：`target = histogram_total`，`seen = seen_total`
- direct 模式：`target = scholar_total`，`seen = seen_total`

**不要用 `len(citations) vs scholar_total` 算缺口**——year 模式下 cached 可能含 unyeared 条目（不算 seen），direct 模式下 dedup 使 `seen > cached`。基于 diagnostics 的 seen/target 才是权威。

---

## 2026-08-11: curl_cffi TLS 指纹与 conda 环境踩坑

### curl_cffi 版本与 TLS 目标的关系

| curl_cffi | 支持的最高 Chrome | 备注 |
|-----------|------------------|------|
| 0.13.0 | chrome131 | 仅 Python 3.9（base env 实测）|
| 0.14.0 | chrome131 | **scholar 环境当前版本**，macOS arm64 可正常导入 |
| 0.15.0 | chrome150+ | **在 macOS arm64 上损坏**：`_CFRelease` 符号缺失，`import curl_cffi` 即崩溃 |

关键教训：
- `Session(impersonate='chrome145')` **创建 session 不报错**，但发起实际请求时才抛 `ImpersonateError`。因此**必须实测请求**（`s.get('https://httpbin.org/ip')`）验证目标可用，仅创建 session 不够。
- 不支持的目标会静默回退到无 TLS 伪装 → Google 在 TLS 层直接识别爬虫。这与 headers/cookies 是否正确无关。
- `_BROWSER_HEADERS` 的 user-agent / sec-ch-ua / sec-ch-ua-full-version-list 必须与 `_IMPERSONATE_TARGET` 版本严格一致（如 chrome131 → Chrome/131.0.6778.86）。

### sec-fetch-site 一致性规则

`sec-fetch-site` 取值与是否已建立会话强相关：
- **冷启动**（无 cookie）：`'none'`（首次导航从外部进入）
- **已注入浏览器 cookie 或已访问过 Scholar 页面**：`'same-origin'`（后续都是同源导航）

Cookie 注入和 session 重建（`_full_session_setup`）时必须显式覆盖为 `same-origin`，否则"有 session cookie" + "声称跨站"的自相矛盾会成为反爬信号。

### conda 环境中 pip→conda 迁移的坑

**场景**：`pip install` 的包卸载后，`conda install` 报 "All requested packages already installed"，但实际 `site-packages` 文件缺失。

**根因**：pip 卸载删除了 site-packages 中的实际文件，但 conda 的 `conda-meta/*.json` 记录仍存在（或 conda 求解器把已卸载的包视为已满足版本约束）。conda 不会主动替换/补全被 pip 删掉的文件。

**修复**：`conda remove --force <pkg>` 清理不一致的 metadata → `conda install <pkg>` 重新完整安装。涉及包：requests、selenium、free-proxy。

**验证技巧**：`conda list` 显示 conda-forge 来源 ≠ 文件完整。用 `importlib.util.find_spec` 或直接 `import` 验证；检查 `site-packages/<pkg>/` 是否存在实际 `.py` 实现（曾出现 selenium 只剩 `.pyi` 存根、requests 只剩 `_types.py` 的情况）。

### curl-cffi 必须用 conda-forge 版本（关键发现）

**pip 版 0.15.0/0.16.0 在 macOS arm64 上全部损坏**：`import curl_cffi` 崩溃，0.15.0 报 `_CFRelease` 符号缺失、0.16.0 报 `_CFArrayAppendValue` 符号缺失。这是 PyPI wheel 编译时未正确链接 CoreFoundation 框架。

**但 conda-forge 编译的 0.15.0 完全可用**！conda-forge 用自己的编译链（正确链接了 CoreFoundation），`import` 正常，且支持 `chrome145`（0.15.0 最高目标）。已通过临时 conda 环境实测验证。

**结论**：curl-cffi 必须用 `conda install -n scholar curl-cffi=0.15.0 -c conda-forge` 安装，不能用 pip。代码 `_IMPERSONATE_TARGET` 用 `chrome145`（最高支持目标）。若用 pip 0.14.0（可用但最高仅 chrome131），需把 TLS 目标和 headers 一起降回 131。

---

## 2026-07-05: 结构化日志系统 + 配置集中化

### `code/log_utils.py` — 日志架构

**背景**：项目原先使用 `TeeStream` 类 + `sys.stdout` 替换来同时输出到控制台和日志文件。这导致所有 `print()` 输出混在一起，无法区分日志级别，没有 `--verbose` 控制。跨项目评审（与 citation_analysis_content 对比）建议迁移到 Python `logging` 模块。

**设计决策**：
1. **双路径并存，逐步迁移**。TeeStream 继续捕获所有 `print()` → stdout + log file。Logging `FileHandler` 写入同一 log 文件，但仅处理 logger 输出。两者不重复（logger → FileHandler，print → TeeStream，独立路径）。全部迁移完成后再移除 TeeStream。
2. **Console 使用 stderr**。`StreamHandler(sys.stderr)` 输出结构化日志到 stderr，避免污染 stdout（stdout 仍由 TeeStream 管理，用于 `print()` 输出）。
3. **文件 handler 始终写 DEBUG 级别**。即使 console 为 INFO，文件始终记录完整日志，便于后期排查。
4. **日期格式区分**。Console 用 `%H:%M:%S`（简洁），文件用 `%Y-%m-%d %H:%M:%S`（多天运行可辨识）。

### `code/config.py` — 配置集中化

**背景**：原先所有调优常量散落在 `code/common.py` 顶部，没有单一配置入口。

**实现方式**：
- `code/config.py` 为配置的 canonical 来源
- `code/common.py` 通过 `from code.config import ...` 重新导出所有常量
- 所有现有 `from code.common import DELAY_MIN, ...` 无需修改
- 新增代码建议直接 `from code.config import ...`

### `run.sh` — 便捷入口

自动检测 conda 环境，若无 conda 则使用系统 python。

### 项目结构更新

```
code/
  ├── config.py          # 新增：集中配置（canonical 来源）
  ├── log_utils.py       # 新增：结构化日志
  ├── common.py          # 修改：常量迁移至 config.py，保持 re-export
  └── cli.py             # 修改：新增 --verbose / -v 参数，setup_logging() 集成
```

## 2026-06-16: exact 模式 `force_year_rebuild` + `year_records` 修复 + captcha 计数修正

- **captcha 计数修正**：`inject_cookies_from_curl` 是 cookie 注入的通用入口，在三种场景下被调用：程序启动加载 `curl.txt`、首次 curl 提示、captcha 恢复。之前该函数每次调用都递增 `captcha_solved_count`，导致启动加载 cookie 被误计为 1 次 captcha solve。修复：将计数器递增从通用注入函数移至 `_try_interactive_captcha`（仅在实际 captcha 恢复时调用），同时移除 `inject_cookies_from_curl` 的 `captcha_solved_count_ref` 参数。
- **exact 模式年份数据替换而非合并**：normal 模式下，年份重新抓取后新旧数据合并（`materialized_citations(fetch_finished=False)` 合并 new + old）。但 exact 模式要求 `seen == probe` 才跳过，如果 `seen > probe` 就重抓，重抓后应该以新数据为准，丢弃旧数据中超出 probe 的部分。修复：`force_year_rebuild = (self.fetch_mode == 'exact')`，materialize 阶段用 `force_year_rebuild=True` 触发完全替换。
- **`save_progress` 中的 `year_records` 补充**：`year_records_to_save` 在 progress save 时缺失，导致断点续传时 year_records 数据无法从 `_mid_paper_state` 恢复。已补充到 `save_data` dict 中。

## 2026-06-05: BeautifulSoup `class_` 精确匹配陷阱

### 问题

`cea24c7` 中将 CSS 选择器从 `div.gs_r`（过宽，匹配错误页面元素）改为 `class_='gs_r gs_or'`。但 BeautifulSoup 的 `class_` 参数做的是**精确字符串匹配**：

- `class="gs_r gs_or"` → 匹配
- `class="gs_r gs_or gs_scl"` → **不匹配**（多了 `gs_scl`）

Google Scholar 的结果行 class 经常包含第三个 class `gs_scl`，导致部分结果行被漏掉（每页最后一条）。

### 修复

`2fa9c58`：`soup.find_all('div', class_='gs_r gs_or')` → `soup.select('div.gs_r.gs_or')`。CSS 选择器 `div.gs_r.gs_or` 匹配同时拥有 `gs_r` 和 `gs_or` 两个 class 的元素，不管还有没有其他 class（真正的 AND 语义）。

### curl_cffi TLS 指纹

`04d5797`：`_make_http2_session()` 从 `httpx` 切换到 `curl_cffi.requests.Session(impersonate='chrome124')`。`curl_cffi` 模拟 Chrome 124 的 TLS 握手签名（包括 cipher suites、extensions 顺序等），Google 无法从传输层区分 crawler 和浏览器。这解决了即使 cookies/headers 完全正确，crawler 仍被阻止的问题——根因在 TLS 指纹不一致。

## 2026-05-12: 代码规范修复

- **`index_year_records()`**: 从 `scholar_citation.py` 中重复 3 次的 year_records 解析逻辑提取的共享函数，位于 `code/output_state.py`。接受一个 year records 列表，返回 `{year: record}` 字典。
- **`_direct_fetch_diagnostics_message()`**: 合并了原 `_direct_fetch_summary_message` 和 `_direct_fetch_log_message`，通过 `prefix` 参数区分不同场景。
- **Bug**: `fetch_by_year` 中的 `year_fetched_citations` 变量从未赋值，已替换为 `year_batch.citations`。

## 开发环境

- **Conda 环境**: `scholar` (`/Users/huangshujian/miniforge3/envs/scholar`)
- **Python**: 3.11
- **scholarly package**: `/Users/huangshujian/miniforge3/envs/scholar/lib/python3.11/site-packages/scholarly`
  - 关键文件: `publication_parser.py` (PublicationParser, _SearchScholarIterator)
  - 关键文件: `_scholarly.py` (scholarly core)

## 项目结构

```
google-scholar-citation-crawler/
├── run.sh / my_citation.sh      # 薄启动脚本（python -m code.scholar_citation）
├── output/                      # 运行期产物：抓取产物 + logs/
├── code/                        # 唯一代码目录（包名 code）
│   ├── scholar_citation.py      # CLI 入口 + PaperCitationFetcher 编排器
│   ├── __init__.py
│   ├── common.py                # 常量 + 无状态工具函数
│   ├── author_fetcher.py        # AuthorProfileFetcher
│   ├── profile_io.py            # profile JSON / Excel 输出
│   ├── config.py                # 集中配置常量 + crawler_config.json 读取/解析
│   ├── log_utils.py             # 结构化日志（setup_logging / get_logger）
│   ├── lib_env.py               # 第三方库环境摆设 + NO_PROXY 规范化（唯一 os.environ 豁免）
│   ├── citation_cache.py        # year-count / diagnostics 纯函数
│   ├── citation_strategy.py     # fetch policy、refresh 策略、reconciliation
│   ├── citation_identity.py     # citation 去重键与信息提取
│   ├── citation_io.py           # cache I/O、status 推导、citations Excel 输出
│   ├── citation_fetch.py        # fetch_citations_with_progress + fetch_by_year
│   ├── fetch_session.py         # BatchFetchSession, YearFetchSession
│   ├── page_visit.py            # PageVisit — 每页 captcha/proxy/retry 恢复
│   ├── scholarly_session.py     # SessionContext + scholarly monkey-patch + year probe
│   ├── interactive.py           # cURL cookie 注入、captcha 提示、proxy-switch 等待
│   ├── citation_models.py       # YearRecord, ResumeState, FetchPolicy
│   ├── output_state.py          # PaperFetchState / PaperState dataclass + 输出文件 _fetch_state 读写
│   ├── venue_detail.py          # 出版详情页 → pub['venue_full']（按 token 缓存）
│   ├── venue_quality.py         # 「venue 是否已完整 / 是否预印本源 / 作者是否全名」纯判据
│   ├── venue_key.py             # venue → 身份键 venue_key（会议=名+年、期刊=缩写、预印本=服务器）
│   ├── cite_format.py           # Cite 对话框五格式 + BibTeX → citation['cite']（默认开启）
│   ├── pub_info.py              # PubInfo dataclass（pub 字段规范化）
│   ├── cli.py                   # parse_args() + _run_main(args)
│   └── data_upgrade/            # 一次性数据修复/升级工具（**与主线入口分开**，不算主线模块）
│       ├── __init__.py
│       ├── fix_diag_from_year_record.py  # python -m code.data_upgrade.fix_diag_from_year_record <output_json>
│       ├── fix_output_fetch_state.py     # python -m code.data_upgrade.fix_output_fetch_state [output_dir]
│       └── normalize_venue_key.py        # python -m code.data_upgrade.normalize_venue_key [--apply]
├── tests/                       # 单元测试（当前 475 个，不需要网络）
│   ├── conftest.py              # 共享 stubs + FetcherTestCase 基类
│   └── test_*.py                # 20 个文件，每个覆盖一个功能域
│                                #   （逐文件清单见 AGENTS.md 的「Testing notes」—— 那里是唯一权威，
│                                #    本节不再复制一份，免得两处各自过期，K80）
├── _update_history.zh.md        # 按时间顺序的更新历史
├── _user.zh.md                  # 用户输入记录
├── requirements.txt             # scholarly>=1.7, openpyxl>=3.1, httpx[http2]==0.27.2
│                                #   （curl_cffi 已于 2026-08-11 弃用并从依赖中移除，见下文「curl_cffi 全面失败」记录）
└── README.md                    # 对外功能说明
```

### 输出文件

- `author_{id}_profile.json` / `.xlsx` — 作者信息 + 论文列表
- `author_{id}_paper_citations.json` / `.xlsx` — 逐篇引用列表
- `output/curl.txt` — Cookie 持久化

---

## 快速使用

```bash
# 安装依赖
pip install -r requirements.txt

# 日常使用
python -m code.scholar_citation --author YOUR_AUTHOR_ID

# 测试少量
python -m code.scholar_citation --author YOUR_AUTHOR_ID --limit 2
python -m code.scholar_citation --author YOUR_AUTHOR_ID --limit 1 --skip 1
```

### CLI 参数

| 参数 | 说明 |
|------|------|
| `--author` (必填) | Scholar author ID 或完整 URL |
| `--output-dir` | 输出目录，默认 `./output` |
| `--skip M` | 跳过前 M 篇论文（按引用数降序） |
| `--limit N` | 在 skip 之后处理 N 篇 |
| `--fetch-mode` | `rough` / `normal` / `exact` / `force`（默认 normal） |
| `--interactive-captcha` | 交互式验证码恢复 |
| `--cite-formats` / `--no-cite-formats` | 施引条目的 Cite 对话框五格式 + BibTeX（**默认开启**，见 `code/cite_format.py`） |
| `--proxy-url` / `--no-proxy` / `--config PATH` | 代理与配置文件（优先级：参数 > `crawler_config.json` > 默认） |
| `--accelerate SCALE` | 等待倍率（默认 1.0，0.1 = 10× 快） |
| `-v` / `--verbose` | 打开 debug 日志 |

---

## 运行流程

**跨运行状态原则**：每次运行只从**输出文件**（profile JSON、citations JSON）读取上一轮状态。同次运行内的中断恢复通过内存 (`_mid_paper_state`、`_paper_states`) 实现，不再使用磁盘缓存文件。

1. **Profile 阶段**（每次都运行）
   - 阶段1：获取作者基本信息（name, affiliation, citation stats）
   - 阶段2：获取所有论文列表（含 citedby_url）。引用数未变时复用 `prev_profile['publications']`（来自输出文件，不读 `pubs_cache`）
   - 增量比较：与上次 profile 对比，发现新增论文、引用数变化
   - 保存 JSON + Excel + 追加 history
   - 保存 JSON + Excel + 追加 history

2. **智能跳过判断**
   - 比较本次与上次的 `total_citations` 和 `total_publications`
   - 都没变 → 跳过 citation 抓取

3. **Citation 阶段**（有变化时才运行）
   - 逐篇获取引用来源列表
   - 增量缓存 + 中断续传
   - 保存 JSON + Excel

---

## 等待与超时机制

### 统一等待策略

所有主动等待统一使用 45-90 秒随机值（`rand_delay()`）：
- Profile 阶段：搜索作者后、两阶段之间
- Citation 阶段：翻页时、年份段切换时

每次主动等待都会输出等待信息。论文间没有额外延时（每页请求前已有足够延时）。

### 心跳超时机制

- **心跳间隔**：10 秒检查一次（`HEARTBEAT_INTERVAL = 10`）
- **超时阈值**：80 秒无响应（`HEARTBEAT_TIMEOUT = 80`）
- **超时处理**：保存进度后 `os._exit(1)` 强制终止

### 主动等待与超时计时的关系

关键设计：主动等待不计入超时计时。
- 进入主动等待前设 `_deliberately_waiting = True`，心跳线程跳过检查
- 主动等待结束后设 `_deliberately_waiting = False`，**同时重置 `_last_activity = time.time()`**

---

## scholarly 限流对策

### Monkey-patch（运行时替换，不修改 scholarly 源码）

1. **翻页随机延迟**：替换 `_SearchScholarIterator._load_url`，每次翻页前等待 45-90 秒
2. **年份切换随机延迟**：替换 `scholarly._citedby_long`，按年份分段时加延迟
3. **Session 刷新**：随机 10-20 页刷新 scholarly 内部 httpx session

### citedby_url 前缀修正

scholarly 的 `_get_soup` 会在 URL 前拼接 `https://scholar.google.com`，但缓存中的 `citedby_url` 已是完整 URL，需要先剥掉前缀。

### scholarly pub_obj 必需字段

```python
pub_obj = {
    'citedby_url': citedby_url,
    'container_type': 'Publication',
    'num_citations': num_citations,
    'filled': True,
    'source': 'PUBLICATION_SEARCH_SNIPPET',
    'bib': {'title': title, 'pub_year': year},
}
```
- `num_citations <= 1000`：走 `PublicationParser.citedby()` → 只用 `citedby_url` + `filled`
- `num_citations > 1000`：走 `_citedby_long()` → 按年份分批抓取

---

## 运行状态管理

### 两层内存结构

所有中间状态通过两个内存结构管理，不使用磁盘缓存文件：

| 结构 | 类型 | 内容 | 生命周期 |
|------|------|------|---------|
| `_paper_states` | `{title: PaperState}` | `PaperState(fetch=PaperFetchState, citations=list)` — 每篇论文的 diagnostics + 引用列表 | 从输出 JSON 加载，运行中逐篇更新，结束时写回 JSON |
| `_mid_paper_state` | `{title: cache_dict}` | 当前论文的中间进度（`save_progress` 写入） | 每页更新，retry 时读取，运行结束时清空 |

`PaperState` 是一次查询即可获取全部论文数据的封装类，取代了之前 `_output_fetch_state` + `_output_citations` 两个需要分别按相同 key 查询的 dict。

### 命名约定

- **`strategy`** = `year` / `direct`（`fetch_policy['strategy']`、`fetch_strategy`、`PaperFetchState.fetch_strategy`）
- **`mode`** = `rough` / `normal` / `force`（`--fetch-mode` CLI 参数、`self.fetch_mode`）
- `direct_resume_state` 中的 `'mode': 'direct'` 已移除，改用 `ResumeState` 对象

### 核心 dataclass 一览

| 类 | 位置 | 用途 | 字段数 |
|-----|------|------|--------|
| `AuthorProfile` | `profile_io.py` | 输出文件 author profile | 4 + 3 计算属性 |
| `PaperState` | `output_state.py` | 运行时论文状态容器（fetch + citations） | 2 |
| `PaperFetchState` | `output_state.py` | 输出文件 `_fetch_state` | 11 |
| `PubInfo` | `pub_info.py` | 输出文件 `pub` | 8 |
| `YearRecord` | `citation_models.py` | 单年抓取记录（I/O） | 6 |
| `ResumeState` | `citation_models.py` | 断点续传位置（运行时） | 3 |
| `FetchPolicy` | `citation_models.py` | 抓取策略决策（运行时） | 3 |

### 输出文件 `_fetch_state` 字段（11 个）

```json
{
  "title": "...",
  "pub_url": "...",
  "citedby_url": "...",
  "fetch_strategy": "year" | "direct",
  "num_citations_on_scholar": 1200,
  "scholar_changed": false,
  "complete_fetch_attempt": true,
  "year_fetch_diagnostics": {
    "histogram_total": 1200, "scholar_total": 1210,
    "cached_total": 1195, "cached_year_total": 1195,
    "seen_total": 1205, "cached_unyeared_count": 0,
    "dedup_count": 1, "scholar_unyeared_count": 10
  },
  "direct_fetch_diagnostics": {
    "scholar_total": 46, "cached_total": 46,
    "seen_total": 46, "dedup_count": 0,
    "termination_reason": "iterator_exhausted"
  },
  "year_records": [
    {"year": 2024, "histogram_count": 50, "cached_total": 49,
     "seen_total": 50, "dedup_count": 0, "termination_reason": "short_page_stop"},
    {"year": 2025, ...}
  ],
  "fetched_at": "2026-05-07T12:00:00"
}
```

**关键设计**：`year_fetch_diagnostics` 是纯 summary（8 字段），per-year 条目在 `year_records`（独立顶层列表）。`direct_fetch_diagnostics` 是扁平 5 字段结构（不含 `histogram_total` 等 year 字段）。

### 不在 output 中的字段

`num_citations_seen`、`cached_year_counts`、`dedup_count`、`complete` — 均可从 diagnostics 推导。

### 数据流：year_records → diagnostics

```
fetch 过程:
  year mode: per-year fetch → YearRecord (histogram_count 来自 probe)
  direct mode: 引用抓取 → YearRecord (histogram_count=0, 无 probe)

save_progress:
  YearRecord 列表 → build_citation_count_summary → year_fetch_diagnostics (summary)
  direct fetch → _build_direct_fetch_diagnostics → direct_fetch_diagnostics

输出:
  PaperFetchState.to_dict() → 规范化所有字段 → 写入 output JSON
```

### normalize 调用链

`from_dict` 入口 → `_normalize_year_summary_dict`（year summary）→ `_normalize_direct_diagnostics`（direct summary）→ `_normalize_year_records`（per-year 列表）。`to_dict` 出口同样调用这些函数，入出两端规范化。

### partial_year_start 的语义

- **只在同一次运行内有效**，不写入缓存文件
- 当某一年处理到一半被中断，记录已处理位置
- 必须是**页面对齐的**（10 的倍数）
- 跨运行时永远为空 `{}`

### PaperFetchState 封装原则

`PaperFetchState` 所有字段以 `_` 前缀实现为私有字段，外部代码**禁止**直接赋值。访问和修改只能通过以下途径：

- **初始化**: `from_dict()` 类方法
- **更新**: `from_dict()` 整体重建 / `restore_year_diag_from_year_records()` / `restore_direct_diag_from_citations()`
- **标志位**: `mark_scholar_changed()` / `clear_scholar_changed()`
- **查询**: `need_fetch()` / `is_complete()` / 只读 property

Fetch 完成后用 `PaperFetchState.from_dict(cache_snapshot)` 整体替换实例；字段级恢复方法返回 `self` 以支持链式调用。

### cache_status 与 PaperFetchState 的关系

`cache_status(pub)` 闭包是获取 paper 状态的统一入口，返回 `(st, cached_dict, paper_state)` 三元组：

- **`paper_state`**（`PaperFetchState`）：权威对象。所有字段更新（`num_citations_on_scholar`、`mark_scholar_changed()`、diagnostics 修正）都直接作用于它
- **`cached_dict`**（`dict`）：从 `paper_state.to_dict()` 派生，额外包含 `citations` 列表（来自 `_paper_states[title].citations`），仅用于传递给 `_resolve_refresh_strategy` 的接口兼容
- **`st`**（`str`）：`missing` | `complete` | `partial` | `skip_zero`，由 `_citation_status()` → `need_fetch()` → `is_complete()` 决定

关键设计：`paper_state` 是 `_paper_states[title].fetch` 中的同一个对象引用，所以 `cache_status` 对它的修改会直接影响内存状态，即使该 paper 被跳过（`complete`）也会保持数据一致。

---

## Citation 状态判定

### complete/partial 规则

- **Year mode**: `year_fetch_diagnostics.histogram_total <= seen_total` → complete（`year_fetch_diagnostics` 自身就是 summary）
- **Direct mode**: `direct_fetch_diagnostics.scholar_total <= seen_total` → complete
- 无 diagnostics → `PaperFetchState.is_complete()` 已封装，内部 fallback

### Fetch policy 选择

- 引用数 < 50 → `FetchPolicy(strategy='direct')`
- 引用数 >= 50 → `FetchPolicy(strategy='year')`
- `FetchPolicy.is_year()` / `is_direct()` 辅助方法；`__getitem__`/`get()` 兼容 dict 访问

### 断点续传

- 统一用 `ResumeState`（`next_index`, `source_scholar_total`, `citedby_url`）
- `page_start()` 返回页对齐位置，`in_page_skip()` 返回页内偏移
- Direct 模式：单个 `ResumeState` → 内存 `_mid_paper_state`
- Year 模式：`completed_year_segments`（已完成年份集）+ `partial_year_start`（`{year: int}`，年份内断点位置）

---

## Excel 工作表说明

### Profile Excel
| 工作表 | 内容 |
|--------|------|
| Author Overview | 基本信息、引用统计、历年引用趋势 |
| Publications | 所有论文（按引用数降序），含可点击链接 |
| Change History | 每次运行的快照记录 |

### Citations Excel
| 工作表 | 内容 |
|--------|------|
| Summary | 论文概览，含 Scholar 引用数 vs 已采集引用数 |
| All Citations | 所有引用来源的扁平列表 |
| Run Metadata | 运行级元数据（author_id, fetch_time, totals） |

---

## scholarly 内部机制

### 源码位置
`<python-env>/lib/python3.11/site-packages/scholarly/`

### citedby() 的两条路径

| 条件 | 路径 | 实现 |
|------|------|------|
| `num_citations <= 1000` | 简单路径 | `PublicationParser.citedby()` → `_SearchScholarIterator` 直接翻页 |
| `num_citations > 1000` | 长路径 | `_citedby_long()` → 按年份分段，每段用 `search_citedby(id, year_low, year_high)` |

### _SearchScholarIterator 翻页

- 每页 10 条结果
- `__next__()` 检查是否有 `gs_ico_nav_next` 按钮决定是否翻页
- `_load_url()` 调用 `_nav._get_soup(url)` → `_get_page()` 发起 HTTP 请求

### _citedby_long 按年份分段策略

- 从 `citedby_url` 中提取 publication ID（`cites=[\d+,]*`）
- `source == AUTHOR_PUBLICATION_ENTRY` 时：先 `fill()` 获取 `cites_per_year`，用 `_bin_citations_by_year()` 分组
- `source == PUBLICATION_SEARCH_SNIPPET` 时：逐年遍历（当前年 → 最早年）
- 单年仍超 1000 时只能拿到 1000 条（Scholar 硬限制）

### 403 / 限流处理（_navigator._get_page）

- **每次请求前**：`random.uniform(1, 2)` 等 1-2 秒
- **首次 403**：立即重试，新 session
- **后续 403**：`random.uniform(60, 120)` 等 60-120 秒
- **最多重试**：`_max_retries` 次（默认 5）
- scholarly 的 60-120 秒等待会超过心跳 80 秒超时 → 已通过 monkey-patch 解决

### `as_sdt` 参数说明

`as_sdt` 格式：`as_sdt=<类型>,<地区码>`
- 类型：`0`=排除专利，`7`=包含专利，`2005`=citation 搜索专用内部标志
- 地区码：`5`=全球默认，`33`=特定地区（会过滤部分结果）

当前方案：使用 `as_sdt=0,5`（排除专利 + 全球地区），配合 `sciodt=0,5`。

### 续传时 >1000 引用的问题

- `_citedby_long` 无法用 `&start=N` 跳页（按年份重新查询）
- 续传时只能逐条 skip 已有的引用，需要重新翻过所有已缓存的页面
- 大量重复请求极易触发 Scholar 限流

---

## `_scholar_pub` 不设置 `cites_id`

scholarly 的 `_scholar_pub()` 方法（用于 _SearchScholarIterator 解析 citedby 结果）从不设置 `cites_id` 字段，只设置 `citedby_url`（仅在引用有 "Cited by N" 链接时）。解决方案：三级 fallback — `pub['cites_id']` → `pub['citedby_url']` 解析 `cites=` → `pub['url_scholarbib']` 解析 `cid`。

---

## 关键 Bug 记录

### year_fetch_diagnostics dedup_count 跨次运行丢失（2026-04-17）

内外两个 FetchContext 不同步：`_fetch_by_year` 创建独立内部 ctx，`save_progress` 闭包读外部 ctx。修复：wrapper 同步内部 ctx → fetcher 属性 → save_progress。

### 分页机制冲突导致每页丢失 1 条（2026-04-30）

scholarly 的自动分页与手动分页冲突，`original_next` 自动加载下一页时丢弃当前页第 1 条。修复：满页时也 break，分页控制权完全交还给 while True 循环。

### cites_id 全为 null（2026-05-01）

`_scholar_pub()` 不设置 `cites_id`。修复：从 `citedby_url` 提取。

### 重试时 output state 覆盖 cache 导致丢失引用（2026-05-06）

`retry_strategy_cached` 优先使用 output state（不含 citations）。修复：缓存文件优先。

### _max_retries=0 导致 scholarly 循环不执行（2026-06-02）

**错误理解**：以为 `nav._max_retries` 是“重试次数”，设成 0 让 scholarly 不重试。

**实际情况**：scholarly `_get_page`（`_navigator.py:110`）的 while 条件是 `while tries < self._max_retries`。`_max_retries=0` 导致 `0 < 0` → False，循环体完全不执行，HTTP 请求从未发出，直接抛 `MaxTriesExceededException("Cannot Fetch from Google Scholar.")`。

**正确做法**：`_max_retries=1`（`nav._set_retries(1)`）确保循环至少执行一次。403/captcha 重试试用 `continue`（不增加 `tries`），不消耗重试预算。睡眠限制由 `_limited_sleep` 通过 `MAX_SLEEPS_PER_PAGE` 实现。

### curl 浏览器指纹一致性问题（2026-06-02）

**问题**：cookies 从浏览器 cURL 加载时，`sec-ch-ua` 被 allowlist 覆盖为正确版本（如 Edge/146），但 `user-agent` 不在 allowlist 中，保持硬编码的旧版本（Edge/145）。Google 检测到两个 header 声明的浏览器版本不一致，判定为机器人。

**修复**：将 `user-agent` 加入 `_CURL_HEADER_ALLOWLIST`。

**cookie 解析**：原始代码只识别 `-b '...'` / `--cookie '...'` 格式，现代浏览器输出 `-H 'cookie: ...'` 格式被忽略。增加 `-H 'cookie:'` 回退解析。

---

## 环境说明

- **Conda 环境**：`scholar`
- **关键包**：`scholarly==1.7.11`、`openpyxl==3.1.5`、`curl_cffi>=0.7`、`httpx==0.27.2`
- **TLS 指纹**：`curl_cffi.requests.Session(impersonate='chrome124')` 模拟 Chrome 124 的 TLS 握手签名，Google 无法从传输层区分 crawler 和浏览器
- **代理**：通过系统 `https_proxy` 环境变量生效，`curl_cffi` 自动读取

---

## 2026-10-11：cookie 获取机制的两处加固 + 可选自动收割

背景：用户要求对比阶段 2（paper_downloader）与阶段 1 的 cookie 获取机制、并在确认有实际便利后
互相借鉴。结论是"cookie 本身不通用（域名不重叠：scholar.google.com vs 出版商/机构），但机制互补"。

### 1. `curl.txt` 权限（借自阶段 2 的 cookies.txt 规则）

`save_curl_to_file()` 原名 `open(path, 'w')`，按 umask 落成 0644 —— 整段 cURL 里含
`-H 'cookie: ...'`（活的 `GSP`/`NID` 会话）与 UA 三件套，同机其它用户可读。
现改为 `os.open(..., 0o600)` + `os.chmod` 纠正历史宽松权限（对应 `output/curl.txt` 已存在
3,665 字节的旧文件）。`output/` 本来就在 `.gitignore` 里，所以这不是入库泄露，而是本机最小权限问题。

### 2. 粘贴值清洗

`inject_cookies_from_curl._parse_cookies()` 原样接受 `k=v`。若粘贴内容里混入换行
（DevTools 复制到多行、终端粘贴断行），值里会带 `\n` 并进入 session header 与 curl.txt。
新增模块级 `_strip_control()` 去掉 `\r\n\t`；空名直接丢弃。

### 3. 可选：从真实浏览器自动收割（借自阶段 2 的 `--attended`）

- 入口：cookie 提示处输入 `browser` + 回车（提示文案只在 `_playwright_available()` 为真时多打一行，
  没有 playwright 的用户看到的界面与行为**完全不变**）
- 实现：`try_browser_harvest(url, inject_fn=...)` 用 `sync_playwright()` 开**可见**浏览器
  （macOS 优先 Edge 可执行文件，root 时补 `--no-sandbox`）→ goto → 等人按回车 →
  `ctx.cookies(url)` 取 cookie + `navigator.userAgentData.getHighEntropyValues([...])` 取
  品牌/完整版本/平台 → `_build_curl_from_page()` **合成一段 cURL** →
  交给既有的 `inject_cookies_from_curl` 完成解析、白名单头、指纹一致性校验、会话注入与落盘
  （即：复用全部既有路径，存储格式不变）
- 失败面全部落回手工粘贴：没装 playwright / stdin 非 TTY / 浏览器起不来 / 收获 0 条 cookie /
  用户在重问循环里改贴 cURL
- 关键设计：**不引入硬依赖** —— playwright 只在 `try_browser_harvest` 内部 import，且先探测可用性；
  `_inject_with_cookie_retry()` 新增可注入的 `reader` 形参，让这套交互可以 hermetic 测试

### 不采纳的建议（附理由）

| 建议 | 为什么不采纳 |
|------|--------------|
| 改存 Netscape、丢弃原始 cURL | 原始 cURL 正是 UA/sec-ch-ua 三件套的载体（`complete_browser_fingerprint` 依赖它保持指纹一致），只存 cookie 反而更差 |
| 给 `session.cookies.set` 加域名限制 | 安全性有提升，但 GS 会跳 `googleusercontent` 等域，域写错会静默少发 cookie；风险高于收益，仅记录 |
| 阶段 2 侧也存 sec-ch-ua 三件套 | 出版商不校验该头，收益低于复杂度 |

### 测试

`tests/test_cookie_acquisition.py`：0600（含纠正旧权限）、往返、CR/LF 清洗、
`browser` 关键字路由、收割失败回落粘贴、空输入跳过、无 playwright/无 TTY 时不动作、
合成 cURL 含 cookie 与身份三件套且三件套在 `_CURL_HEADER_ALLOWLIST` 内。


## NO_PROXY 消毒：引擎与策略分离（2026-10-14）

四个仓库过去各有一份 `sanitize_no_proxy`，且**行为已分叉**（本仓库解括号 + 计数；3.a.1/3.a.2/3.b
丢弃 + bool），两边都有测试钉死，所以共享的是**引擎而不是策略**：

- 引擎（`code/shared/lib_env.py::sanitize_entries`，宿主＝阶段 1）：`env` 默认 `os.environ`、
  遍历两种大小写、`raw` 没有 `[` 就跳过、按 `,` 拆分并 trim、命中计数、`join` 后回写、幂等。
- 策略参数：`keys`（哪些变量）、`pattern`（编译好的正则，可带捕获组）、`unwrap`（命中后保留捕获组
  还是整条丢弃）、`count`（返回计数还是 bool）、`always_write`（含 `[` 但没命中时是否照样回写 ——
  本仓库历史行为是回写）。
- 跨仓库消费路径：3.x 各自的 `code/_shared.py` 把阶段 1 的 `code/` 追加进 `sys.path`（机制 A，
  `shared` 是 PEP 420 命名空间包），然后 `from shared.lib_env import sanitize_entries`。
- 解码细节：`ast.get_source_segment()` 会去掉首行缩进，改文件时要补回 4 空格，否则语法错误。


## 阶段 1 抓取器审计修复的技术细节（2026-10-14，第二轮）

### 探针为什么会被计两页（①）

`probe_citation_start_year()` 直接调 `nav._get_soup(citedby_url)`。scholarly 1.7.11 的
`Navigator._get_soup()` 实现是 `self._get_page('https://scholar.google.com' + url)` + BeautifulSoup，
而 `nav._get_page` 已被本仓库替换为 `patched_get_page()`，其中 `ctx.total_page_count += 1`。
所以"探针自己 +1"就是同一个 HTTP 请求被计两次。**判据**：只要请求最终经过 `nav._get_page`，
页数就已在那一处统计；任何在调用前手动加页数的代码都是重复计数。
探针测试若整体打桩 `nav._get_soup`（原有 `test_probe_failure_clears_previous_paper_histogram`
就是这样），就绕过了 `patched_get_page`，所以覆盖不到这条路径。

新用例的写法：保留 stub `nav`，但把**真实** `scholarly.Navigator._get_soup` 绑定到它
（`types.MethodType`），底层 `_get_page` 由 lambda 返回固定 histogram HTML。取真实函数需要在
`sys.modules` 里临时摘掉 scholarly stub、`importlib.import_module('scholarly')`，取完再把
stub 放回去（与既有 `test_real_scholarly_still_exposes_every_patched_hook` 同一套路）。

### 抓取失败的哨兵语义（②）

`fetch_publications()` 的返回值现在有三种含义：`[非空列表]` 抓到了、`[]` 抓到了但确实没有论文、
`None` 抓取失败。区分 `[]` 与 `None` 是必要的，因为 `run()` 的写盘决策依赖它。
`run()` 的规则：

- `None` + 旧 profile 有 publications → **完全不写**（JSON 逐字节不变），保留旧列表，打印告警，返回 True。
  选"完全不写"而不是"用旧 publications 写一份新 profile"，是因为后者会混搭"新 basics + 旧列表"，
  而且 `fetch_time`/`change_history` 都会动，旧文件就不再是可回退的权威快照。
- `None` + 旧 profile 没有 publications（或根本没有旧 profile）→ 与改动前一致，照旧保存空列表。
- 非 `None` → 原逻辑。

`main()` 在 `run()` 之后重新 `load_prev_profile()`，所以"没写盘"就意味着 Phase 2 拿到的是盘上那份
旧 profile（含旧 publications），不会出现"Phase 1 内存里有 0 篇 → Phase 2 按 0 篇写输出"的二次损坏。

### 加速系数的接线点（③）

`ctx.wait_proxy_switch_fn` 是**零参**回调：`page_visit.py` 与探针都写 `ctx.wait_proxy_switch_fn()`，
多个测试也用零参 lambda。改调用点签名会连带改这套约定，所以 scale 只在一个地方接线 ——
`PaperCitationFetcher._wait_proxy_switch()`（`ctx.wait_proxy_switch_fn` 的实际绑定对象）把
`self._delay_scale` 传给 `interactive.wait_proxy_switch(max_hours, scale)`。这样两个调用点、
以及未来任何经 ctx 的调用，都自动缩放。

测试用"假时钟"替代 `code.interactive.time`，并把 `select.select` 换成"把 timeout 加进假时钟、
返回空就绪列表"的桩，于是循环按虚拟时间走完：24h×1.0 → 86400s，24h×0.1 → 8640s（不真等）。

### close() 的边界：哪些旧 client 不能关（④）

三处替换都补了 `_close_quietly()`，但有一个**故意不关**的：

- scholarly `Navigator._get_page()` 的 403 分支是 `self._new_session(premium=...)` 然后 `continue`，
  而循环里发请求用的是**循环外读到的局部 `session` 变量**（指向替换前的那个 client）。
  这个 client 我们无法安全关闭，否则该次重试会变成"用已关闭的 client"
  （httpx 会抛 `RuntimeError: Cannot send a request, as the client has been closed.`）。
- 事实上它在生产里**已经**被 scholarly 自己关掉：`pm._new_session()` 会 `_close_session()` 掉
  `pm._session`，而 `pm._session` 恰好就是替换前的 `nav._session1`。这是 scholarly 的既有行为，
  本仓库不修；`PageVisit` 会把随之而来的异常当作一次失败尝试，下一次 `patched_get_page()` 读到的
  已是新 client，所以自愈。
- `patched_handle_captcha2()` 里新 client 同时占 `_session1`/`_session2`，关闭旧的两个时用
  `is not new_session` 排除新 client；旧的两个可能是同一个对象（上一次 captcha 重建造成的），
  httpx `Client.close()` 幂等（本机验证：连关两次 OK），所以重复关闭无害。
- `patched_new_session()` 关的是 `original_new_session()` **刚建出来又被我们立刻丢掉**的那个
  （生产里就是 `pm._session`）；scholarly 的请求路径只读 `nav._session1/_session2`，
  `pm._session` 只被我们已经替换掉的 webdriver 版 `_handle_captcha2` 使用，所以安全。

### requirements 的 http2 extra（⑦）

`httpx.Client(http2=True)` 在 0.27.2 上构造时就 `import h2`，缺包抛 `ImportError`（不是发请求时才抛）。
`httpx[http2]` 只是 extras 语法，装的东西与 `httpx` 相同外加 `h2`，所以对外行为不变。
守卫测试读 `requirements.txt` 断言 `httpx[http2]==`，把"干净安装能跑起来"钉在源码层。

## 2026-10-14: 出版详情页 → venue_full（抓取、解析、缓存）

### 页面与 token

- 详情页 URL 模板用 **scholarly 自己的** `publication_parser._CITATIONPUB`
  （`/citations?hl=en&view_op=view_citation&citation_for_view={0}`）。实测带不带 `&user=` 都返回同一页
  （都 200 / ~89 KB），所以不自己发明形状；`nav._get_soup()` 会**前置域名**
  （`'https://scholar.google.com' + url`），因此必须传**相对路径**（传绝对 URL 会拼成坏 URL）。
- token（`<author_id>:<token>`）**不必**从详情页找：作者 profile 页的标题链接
  （`a.gsc_a_at`，scholarly 的 `_citation_pub` 用正则 `citation_for_view=([\w-]*:[\w-]*)` 抽出）
  就是详情页链接。scholarly 存成 `publication['author_pub_id']`，我们的 patched
  `_citation_pub` 又把同一个 href 存成 `pub_url`。于是：
  - 新抓的 profile：`PubInfo.from_scholarly()` 用 `author_pub_id`，URL 兜底；
  - **旧 profile（没有该字段）也能用**：`PubInfo.from_dict()` 从 `url` 里解析。
  现存 `output/author_HF3-E9kAAAAJ_profile.json` 的 241 条里 241 条都能解析出 token（0 缺失）。
- 详情页是「自己 profile 的论文」，所以量级是**每篇源论文一次**（241），而不是每个施引条目一次（8,998）。

### 抓取机制（复用，不新起一套）

- 用 `scholarly._Scholarly__nav._get_soup(rel_path)` —— 与 **year probe** 完全同一入口，
  于是自动经过 `patched_get_page()`：请求前 `rand_delay(delay_scale)`（45–90 s × `--accelerate`）、
  `PageVisit` 的 captcha/重试/5–10 min cooldown/代理切换提示、页数计数与 session 刷新判定。
  本模块**不**直接碰 `page_visit.py` / `scholarly_session.py`（它们只在 patched session 里成立）。
- 调用位置在 **Phase 1**（`AuthorProfileFetcher.run()` 里、写 profile 之前）。`main()` 在 Phase 1
  之前就已 `_patch_scholarly()`，所以延迟等逻辑天然生效；放 Phase 2 的问题是
  `has_pending_work()` 为假时整段被跳过。
- `nav._get_soup` 不存在时（例如被单测替身/未 patch 的会话）只打印一行提示并返回 None，
  profile 照旧保存，`venue_full` 留空。

### 解析：为什么必须按「标签-值配对」

真实页面结构（实测抓下来的 89 KB 页面）：

```html
<div id="gsc_oci_table">
  <div class="gs_scl"><div class="gsc_oci_field">Authors</div><div class="gsc_oci_value">…</div></div>
  <div class="gs_scl"><div class="gsc_oci_field">Publication date</div><div class="gsc_oci_value">2024/6</div></div>
  <div class="gs_scl"><div class="gsc_oci_field">Conference</div><div class="gsc_oci_value">Proceedings of …</div></div>
  …
</div>
```

**坑（用户也踩过）**：页面 `<head>` 里有一大段 `<style>`，其中就有
`.gsc_oci_field{float:left;…}` 与 `.gsc_oci_value{margin-left:116px;…}`。任何
"`gsc_oci_value[^>]*>(.*?)<`" 式的朴素正则会把 CSS 文本当成字段值（还会把字段错位）。
因此解析用 BeautifulSoup DOM 配对：`div.gs_scl` → `gsc_oci_field`（标签）+ `gsc_oci_value`（值），
标签小写化，值 `get_text(' ')` 后再 `' '.join(split())` 规范化空白（换行/多空格/`\xa0` 都压成单空格）。
测试里专门放了一段写着 `.gsc_oci_value{…}` 的 `<style>` 来钉这个行为。

**标签集合**：实测同一作者多篇论文（TACL / ICLR / ACM TKDD / Nature Comput. Sci. / 中文信息学报 /
arXiv）**全部**把 venue 放在 `Journal` 行（连 ICLR 这种会议也是 `Journal => International Conference on
Learning Representations`），只有部分会议论文用 `Conference`。所以判定是**标签集合**而不是按论文类型映射：
`journal / conference / book / publication / periodical`，按页面顺序取第一个有非空值的。
本 profile 首轮 11 条命中里 `journal` 与 `conference` 都出现过。

**没有字段表 = 抓取失败，不是"没有 venue"**：captcha / consent / 跳转页没有任何 `gs_scl` 行，
`parse_detail_fields()` 返回 `{}`，调用方记为 `failed` 且**不写缓存**（下次重试）。
真正的"有表格但缺 venue 标签"才记 `no_venue_field` 并写缓存（避免每轮重复请求同一页）。

### 缓存与续跑

- `output/venue_detail_cache.json`：`{token: {status, venue_full, venue_label, fetched_at}}`，
  `status ∈ {ok, no_venue_field}`，用 `write_json_atomic()` **每抓一页写一次**（文件才几十 KB），
  所以 Ctrl+C/崩溃都不丢已抓到的进度。
- 命中缓存的 token **不发请求**；`failed` 的 token 不写缓存 → 下轮自动重试；
  缓存文件损坏只告警并按空缓存继续（不会让整轮抓取失败）。
- `KeyboardInterrupt` 不是 `Exception`，会继续向上抛（编排只 catch `Exception`），所以 Ctrl+C 立刻生效
  且已抓进度在缓存里。

### 边界与已知取舍

- **`venue` 绝不覆盖**：见 `_update_history.zh.md` 同日条目（身份键漂移）。
- 抓不到时写**空字符串**（不是 null、也不是删 key）：`PubInfo.to_dict()` 是固定 schema，
  下游 `.get('venue_full')` 语义稳定。
- **`--skip/--limit` 不限制详情页**：详情页按"每篇 publication"抓，属于 Phase 1；曾实现过窗口后主动
  回退（要改构造签名 + 既有测试替身，是用户未要求的额外行为）。缓存让"先试几篇再续跑"仍然可行
  （中途停掉即可）。
- **输出文件何时带上 `venue_full`**：`_save_output()` 用 `PubInfo.from_dict(pub).to_dict()` 重建
  `pub`，所以只要 Phase 2 跑过一次，`author_<ID>_paper_citations.json` 就会带上它；若某轮
  "无变化 + 无待抓" 直接跳过 Phase 2，输出文件保持旧内容（下次真跑才更新）。这一条已记入 `issues.md`。

### 详情页抓取的限流实测（2026-10-14）

- 实测：`--accelerate 0.3`（约 20 s/请求）连续抓 **75 个左右详情页**（约 30 分钟）后开始被限流
  （scholarly 抛 `Cannot Fetch from Google Scholar.`，无 captcha）；`PageVisit` 的 2 次快重试 +
  3 分钟冷却（缩放后）都没能恢复，冷却结束后同一篇仍失败。
- **为什么比引文列表页更容易被限流**：引文列表页走 `_SearchScholarIterator` → `patched_load_url()`，
  那里有「每 8–12 页强制长休息 3–6 分钟」；详情页走 `nav._get_soup()` → `patched_get_page()`，
  **只有 45–90 s 的请求前延迟，没有强制长休息**。year probe 也是同一个入口，所以这是该路径的既有性质，
  不是本次新引入的（本次只是把它的调用量从"每篇论文一次"放大到"每篇 publication 一次"）。
- 结论（给后续决策）：要跑完整 241 篇，用**默认延迟**（不加 `--accelerate`）并分成几轮跑；
  更稳的做法是给直接 `_get_soup` 路径也接上强制长休息（本轮**没做**，属于新行为，需要用户拍板，
  已记入 `issues.md` 第二节）。
- 续跑很便宜：`output/venue_detail_cache.json` 命中不发请求，重跑时已抓的 81 条直接复用。

## 2026-10-14: 施引条目的五种引用格式（`cid` / `cite` / `--cite-formats`）

**为什么**：引文列表页给每条施引条目一行缩写（`H Wang, F Zhang` + 截断 venue），而每条结果行的
**Cite 对话框**一次给全部五种格式：`/scholar?q=info:<cid>:scholar.google.com/&output=cite&scirp=0&hl=en`
（实测 `scholar.google.com` 与 `scholar.google.com.hk` 返回同一份约 2.7 KB 的 HTML）。其中
**Chicago 给全作者全名**、**Vancouver 给 venue 全称 + 卷期页码**、同一份响应里还有**带签名的 BibTeX 链接**。

**`cid` 从哪来（不需要额外请求）**：scholarly 解析结果行时把 `data-cid` 写进
`pub['url_scholarbib']`（`/scholar?hl=en&q=info:<cid>:scholar.google.com/&output=cite&scirp=<pos>&hl=en`）。
仓库原本只用它做 `cites_id` 的兜底（`_extract_cid_from_scholarbib`）；现在 `extract_citation_info()`
额外输出 `'cid'`（并暴露公开函数 `extract_cid_from_scholarbib`），**纯解析、零请求**，所以旧数据
「没有 cid」也能被识别（字段缺失 → `None`，与 `cites_id` 的缺省值同款）。

**页面结构（实测）**：

```html
<div id="gs_citt"><table>
  <tr><th scope="row" class="gs_cith">MLA</th><td><div tabindex="0" class="gs_citr">…</div></td></tr>
  <!-- APA / Chicago / Harvard / Vancouver 同款 -->
</table></div>
<div id="gs_citi">
  <a class="gs_citi" href="https://scholar.googleusercontent.com/scholar.bib?q=info:<cid>:…&scisdr=…&scisig=…">BibTeX</a>
  <a class="gs_citi" href="…scholar.enw…">EndNote</a> …  <!-- 还有 RefMan / RefWorks -->
</div>
```

- 解析按 DOM 配对（`th.gs_cith` → 它的兄弟 `td` → `div.gs_citr`），**不用正则**：页面可以带
  `<style>` 段提到 `.gs_citr{…}`，朴素正则会把它读成引用文本（与 `venue_detail.py` 的 `<style>` 坑同类）。
- 值用 `get_text()`（**无分隔符**）再规范化空白。**这个选择是实测出来的**：`get_text(' ')` 会把
  `<i>Cybersecurity</i>, <i>8</i>(1)` 拼成 `Cybersecurity , 8 (1)`（标点前多出空格），
  无分隔符拼接才等于页面上的 `Cybersecurity, 8(1)`。
- 实体交给 bs4 解码（`&quot;` → `"`、`&amp;` → `&`）；**只保留五个已知标签**，缺哪个就没有哪个 key
  （页面没有 `gs_cith` 行 = captcha/consent/跳转页 = 抓取失败，不写缓存）。

**BibTeX**：从同一份 Cite 响应里取带签名的 `scholar.bib` 链接，用 `nav._get_page(url)`（绝对 URL；
scholarly 自己的 `_fill_publication` 也是 `_get_bibtex()` + `_get_page()` 这么走的）拿纯文本，解析成
`{entry_type, key, <field>: value}`（支持嵌套花括号、`\{`、双引号值、裸值、跨行值）。
实测 `@article{zhang2025llms, …}` →
`{'entry_type': 'article', 'key': 'zhang2025llms', 'author': 'Zhang, Jie and … and Meng, Dan',
'journal': 'Cybersecurity', 'volume': '8', 'number': '1', 'pages': '55', 'year': '2025', 'publisher': 'Springer'}`。
**为什么值一次请求**：`bibtex.author` 是 ` and ` 分隔的全名列表，机器可切分，比从 Chicago 文本里
抽作者可靠；`journal`/`booktitle`/`volume`/`pages` 是结构化的 venue 证据。

**只增不改**：新增 `citation['cite'] = {mla, apa, chicago, harvard, vancouver, bibtex}`（缺的 key 不写），
`title`/`authors`/`venue`/`year`/`url`/`cites_id` 一字不动 —— `venue` 与 `cites_id` 参与身份键
（同一课在 `venue_detail.py` 与 K123/K125 已记过）。`cid` 同样**不进** `citation_identity_keys()` /
`citation_output_identity_keys()`，所以去重语义、论文内编号与下游身份校验都不受影响。

**接线与开关**：`--cite-formats`（默认**关**）→ `PaperCitationFetcher(cite_formats=…)` →
`_save_output()` 在写 JSON **之前**对全部 `final_results` 的 citations 跑一次
`cite_format.enrich_citations_with_cite_formats()`。放在这里而不是抓取循环里的三个原因：
①去重已完成，抓的就是最终要写出的那批；②中断（Ctrl+C）也会走到 `_save_output`，已抓到的格式照样落盘；
③缓存只 load/save 一轮（若放进 `_build_entry`，241 篇论文会反复读写同一个文件）。
**默认关闭**是因为成本：每个施引条目 1 次请求（BibTeX 再 1 次），全库是数千次量级，
与「每篇源论文一次」的 venue 详情页（241 量级）不是一个成本级 —— 见 `issues.md` 第六节。

**缓存与续跑**：`output/cite_format_cache.json`，key = `cid`：

```json
{"nYGTsUfPxnMJ": {"formats": {"mla": "…", "chicago": "…", "vancouver": "…"},
                  "bib_url": "https://scholar.googleusercontent.com/scholar.bib?…&scisig=…",
                  "bibtex": {"author": "…", "journal": "Cybersecurity", "volume": "8"},
                  "fetched_at": "2026-10-14T…"}}
```

- 每抓到一条就 `write_json_atomic()` 写一次，Ctrl+C / 崩溃都不丢已抓进度；命中缓存的 cid **不发请求**。
- **失败不写缓存**：请求异常、captcha/consent 页（没有五个标签）都记 `failed` 且**不缓存** → 下轮重试。
- 一个刻意保留的例外：**Cite 页成功但 BibTeX 下载失败**时，缓存保留该页与它的签名 URL（无 `bibtex`），
  下轮只用那一个请求重试 BibTeX，而不是重抓整页 —— 页本身成功了，不该丢；签名若过期只退化成
  「该条没有 bibtex」，不影响五种格式。
- 缓存损坏只告警并按空缓存继续（`venue_detail.py` 同款）。

**限流性质（与 venue 详情页同源）**：Cite 对话框走 `nav._get_soup()` → `patched_get_page()`，
只有 45–90 s 的请求前延迟，**没有**引用列表页那种每 8–12 页的 3–6 分钟强制长休息
（`patched_load_url()`）。`issues.md` 第二节第 5 条已就这条路径提过产品问题，本次沿用既有行为、
不新增机制。

**测试**：`tests/test_cite_format.py`（71 例）钉住 `cid` 持久化（含 `info:None:` 占位、无
`url_scholarbib` 的旧行、`cid` 不泄漏进 `cites_id`）、五个标签的 DOM 配对（`<style>` 干扰、顺序、
重复标签、未知标签、缺 `<td>`、空值）、实体解码与 `<i>` 拼接间距、BibTeX 解析（嵌套/转义花括号、
引号值、裸值、多行、截断、非 bibtex 文本）、优雅降级（请求异常、captcha 页、BibTeX 失败后只重试 bib、
KeyboardInterrupt 保留已抓内容）、缓存/续跑/原子写，以及 `--cite-formats` 接线
（关闭时零请求、开启时 `_save_output` 写出 `cite`、没有 navigator 也能写出输出）。
全套 310 → **383** 例。

## 2026-10-14: 新抓取路径的 1/10 延迟 + 「已经完整就不抓」（成本控制第二轮）

### A. detail 路径的请求前延迟缩到 1/10

- **唯一常量**：`code/config.py` 的 `DETAIL_PAGE_DELAY_FACTOR = 0.1`（连同"这是唯一一处定义"的
  说明与诚实代价一起写在常量注释里）。
- **唯一判据**：`code/scholarly_session.py` 的 `detail_path_delay_factor(url)` ——
  `view_op=view_citation`（出版详情页）/ `output=cite`（Cite 对话框）/ `scholar.bib` 或
  `output=citation`（带签名 BibTeX 下载）→ `0.1`，其余（引用列表页、年过滤页、profile 页）→ `1.0`。
- **唯一计算点**：`patched_get_page()` 里 `rand_delay(ctx.delay_scale * detail_path_delay_factor(request_url))`。
  **有效延迟 45–90 s → 4.5–9 s**；`--accelerate` 仍是**乘积**（`0.5 × 0.1 = 0.05`），语义没混。
- **为什么按 URL 分类而不是让调用方传参**：venue 详情页的调用方是 `AuthorProfileFetcher`（它**没有**
  SessionContext），cite 页在 `PaperCitationFetcher._save_output()` 里 —— 把"属于哪条路径"绑在
  「即将请求的那个 URL」上，就不必把 ctx / getter 一路往上传，而且天然覆盖了 BibTeX 这第二次请求。
  两条新路径因此**共用同一处定义**；`tests/test_scholar_patch.py` 有源码级守卫断言
  `venue_detail.py` / `cite_format.py` 里不存在 `time.sleep` / `rand_delay` / `DELAY_MIN`。
- **既有行为没动**：引用列表页分页与 profile 页仍是 45–90 s；`patched_load_url()` 的
  「每 8–12 页强制长休息 3–6 分钟」一字未改；首请求/注入 cookies 后首个请求仍不等待。
- **测试**（`tests/test_scholar_patch.py` 新增 8 例）：用**打桩的** `rand_delay`（记录 scale、返回定值
  7.0）+ 打桩的 `time.sleep`（记录"实际睡了多少"）断言四类 URL 的 scale 与 sleep 值，不真的睡；
  `--accelerate` 叠加（0.5 × 0.1）；纯判据边界（`''`/`None`/列表页/年过滤页/profile → 1.0）；
  两个新模块不得自带延迟。

### B. 「已经完整就不抓」

- **唯一判据**：`code/venue_quality.py`（纯函数、无环境变量、可单测）：
  `is_missing_venue()`（空/`NA`/`n/a`/`None`/`-`/`unknown`…）、`is_truncated_venue()`（`…` **和**
  `...`）、`is_preprint_venue()`（`arxiv`、`preprint`、`biorxiv`、`medrxiv`、`ssrn`、`techrxiv`、
  `research square`、`researchsquare`、`preprints.org`，大小写不敏感子串；空值也算"不是真 venue"）、
  `is_complete_venue()` = 非缺失 **且** 未截断 **且** 非预印本源。
  `has_full_author_names()`：列表页形态是 `<首字母> <姓>`，所以每位作者"最后一个 token 之前"都是
  given name，**任一位**出现长度 ≥ 3 的 token 即视为全名；`van/von/de/der/den/del/di/da/dos/la/le/
  ter/ten/bin/ibn/al/el/du/st` 这些介词要排除（否则 `J van der Berg` 会因 `van` 三字母被误判成全名）。
  两个调用点的薄包装：`venue_needs_detail(venue)` / `citation_needs_cite_dialog(citation)`。
- **pub 级（`venue_detail.py`）**：`is_complete_venue(pub['venue'])` → `stats['skipped_complete'] += 1`
  并 `continue`：**不发请求、不写缓存条目**；`venue` 逐字节不变，`venue_full` 保持空。
- **条目级（`cite_format.py`）**：**先查缓存，再判跳过** —— 缓存命中照样写进 `citation['cite']`
  （否则重跑会把上一轮付过钱的 `cite` 从输出里抹掉，等于数据倒退）；没有缓存且
  `citation_needs_cite_dialog()` 为假（venue 已完整**并且** authors 已是全名）→ 跳过，零请求、
  不写缓存。
- **两个 stats 都加 `skipped_complete`**，并打进各自的汇总行：
  `venue_full resolved: … already complete N` / `citation formats resolved: … already complete N`。
- **取舍（诚实写进 README/AGENTS/issues）**：跳过的条目**放弃** Cite 对话框本可补上的卷期/页码/年份；
  `venue_full` 实测**不是** `venue` 的超集（上一轮已证），所以"用详情页给完整 venue 补卷期"这条路
  本来也不成立。用户已知悉。
- **测试**（新增 `tests/test_venue_quality.py` 27 例）：判据矩阵（arXiv 三种写法 / preprint / bioRxiv /
  medRxiv / SSRN / TechRxiv / Research Square / 空值与 `N/A` / 含 `…` 与 `...` / 真 venue）；
  全名判据（首字母串、姓名介词、单 token 作者、空值）；四种组合；**跳过时零请求**（打桩的
  `get_soup`/`get_page` 一旦被调用就抛 `AssertionError`）；**跳过时不生成缓存文件**；混合列表只请求
  需要的那条、只给那条写缓存；缓存复用的例外；既有字段逐字节不变。

### 本轮限流实测与冷却结论（写进 issues.md 第七节）

venue 跑批在 15:05（第 88 页）触发整站限流；crawler 自带的 **3 分钟冷却 ×2 ✗**；本实验 15:20 第一条
请求即失败；15:22 search 端点返回 **captcha 表单**；15:35 profile **429** / cite 对话框 **403**。
**3 分钟 ✗、约 15 分钟 ✗**，更长的冷却（30/45/75 分钟）由后台 watcher 在测。所以 1/10 延迟的可用性
完全依赖「缓存 + 续跑 + 被拦即停」；若将来证明拦截是**按时间窗**而非按量，这个结论要重估。

全套测试 383 → **418** 例（`test_scholar_patch.py` +8、新增 `test_venue_quality.py` 27 例）。

## 2026-10-14: `--cite-formats` 的 `has_pending_work()` 短路坑

**坑**：`main()` 在「引用总数 + 论文数都没变」时若 `has_pending_work()` 为假就**整段跳过 Phase 2**，
而 `--cite-formats` 的富化跑在 Phase 2 的 `_save_output()` 里 —— 于是计数一旦稳定，开了这个开关也
**永远不会再执行**（缓存没覆盖的那些条目永远拿不到 `cite`）。

**修复**：新增 `PaperCitationFetcher.has_cite_format_work()`（只在 `cite_formats` 打开时有效）：
输出 JSON 缺失/不可读 → 视为有待办；否则逐条看 `cid` 存在、不在
`output/cite_format_cache.json` 里、且 `code.venue_quality.citation_needs_cite_dialog()` 为真
（venue 不完整或作者未全名）→ 有待办。`main()` 的短路改成两级：`has_pending_work()` 为假时
再看 `has_cite_format_work()`，仍有待办就打印
`No changes in totals, but --cite-formats still has citations outside its cache. Continuing...`
并照常进 Phase 2（各篇按 `complete` 走缓存、不重抓引文，只有格式那一步干活）。
`tests/test_year_fetch_main.py` 的 `FakePaperFetcher` 补了同名 stub（沿用 `has_pending_work` 的既有约定）。

## venue_key：规范发表地名 + 年份（2026-10-15）

**为什么**：下游判断"同一篇作品"时，标题/年份/作者/URL 之外还差一个维度 —— 发表地。
而 Scholar 把同一个发表地写成十几种形态（缩写 `ACL 2024`、全称 `Proceedings of the 62nd Annual
Meeting of the Association for Computational Linguistics`、期刊形态、以及被截断的 `…`）。
`venue_key` 就是把这些折叠成 **规范名 + 年份** 的唯一键。

**词表从哪来**：不新造标准 —— 3.a.2 已有 `VENUE_PRESTIGE`（51 会议 + 30 期刊）+ `VENUE_ALIASES`
+ `_venue_match()` 的匹配语义（多词子串；≤5 字符的全大写缩写要词边界，所以 `CL` 不会命中 `ACL`；
其它单名要整名，所以 `Science` 不命中 `Science China`），按文本长度降序尝试，所以
`Transactions of the Association for Computational Linguistics` 先命中期刊 `TACL` 而不会被会议
`ACL` 吞掉，`Findings of the Association for Computational Linguistics: ACL` 先命中
`Findings of ACL`（**独立于**主会 `ACL`）。两处**刻意合并**：`NIPS` → `NeurIPS`、`ACMMM` → `ACM MM`
（3.a.2 里它们是两个键、两个 tier 相同的会议；做去重键时同一会议不能有两个 key）。

**输入选哪个 venue 串**：pub 用 `venue_full or venue`（详情页的未截断名能救回列表页被截断的那批：
只用 `venue` 时 241 篇里仅 51 篇可识别，用 `venue_full` 后 120 篇）；施引条目没有详情页，
只能用列表页的 `venue`（因此 raw 居多）。

**年份**：取 venue 串里第一个 1990–2035 的 4 位年份（会议届次，如
`Findings of the …: ACL 2024, 8411-8423, 2024` → 2024；`Ijcai 17 (2017), 3203-3209, 2017` → 2017），
串里没有才退回记录自身的 `year`；两者都没有 → 只有规范名、没有年份。

**认不出的怎么办**：`venue_key` = venue 自身串 + `venue_key_source='raw'`。这是**可审阅的临时状态**：
`code/data_upgrade/normalize_venue_key.py --review-file …` 会导出所有不同取值连计数。占位值
（空/`NA`/`N/A`/`None`）**不给 key**（`NA` 当 key 会把上千条无关记录并成一条）。审阅后往
`VENUE_CANONICAL` 里补一行即可，重跑脚本覆盖。

**派生字段，不落状态**：`PubInfo.venue_key/venue_key_source` 是 property，`to_dict()` 时按
`venue_full or venue` 重算；`from_dict()` 不读回存过的值。好处是**不可能写出陈旧 key**（详情页
晚到、手工改过 venue 都会自动跟上），代价是每次序列化多一次匹配（纯字符串，可忽略）。

**存量修复工具** `code/data_upgrade/normalize_venue_key.py`：默认 dry-run（连备份目录都不建），
`--apply` 才写；只用 `write_json_atomic` 改这两个字段，其余键逐字节不变；备份目录
`output/venue_key_backup_<stamp>/` + `manifest.json`（原路径 + 改动前 sha256 + 计数）；
幂等（第二次跑 0 改动）。**踩坑**：备份目录的默认值最初写成相对 cwd 的 `output/…`，测试里
（`--output-dir` 指向临时目录）于是把备份写进了**本仓库真实的 `output/`** —— 已改为
`os.path.join(output_dir, …)`；另有两处小坑：未识别的计数器用了普通 dict 直接 `+= 1`（KeyError），
以及"无 venue 记录"因为 `.get()` 默认值相等而从未被写入显式 `null`（改成先判 `'venue_key' in record`）。

**引文侧的现实**：实测 9,269 条施引条目里 7,690 条是 raw —— Scholar 在引用列表页把 venue 截到约
25 字符（`Proceedings of the …` x556、`Findings of the …` x207、`IEEE Transactions on …` x138 …），
其中 2,912 个不同取值。**这些串彼此不可区分**（`Proceedings of the …` 可能来自任何会议），
所以直接把 raw 当去重键会误并 —— 已记进 `issues.md` 待你决定（截断的给 null / 补前缀规则 /
只信 canonical）。可辨识的那 354 条 canonical（如 `Neurocomputing`、`ACL 2024` 这类短名）不受影响。

## venue_key 二轮：会议"同理类推"，期刊 key 不带年份（2026-10-15）

**用户口径**：会议继续"名 + 年份"并"同理类推"（EACL、ICASSP 等）；**期刊 = 期刊缩写名**
（TACL、TASLP、Nature Machine Intelligence）。据此把 `resolve_venue_key()` 分成两支：
会议走 `f"{name}{year}"`，期刊直接返回 `name`（`VENUE_CANONICAL[name][1] == 'journal'`）。
理由：期刊是**连续出版物**，没有"2024 届"这种届次语义；年份信息仍在记录自身的 `year` 字段里，
不会丢。**若你其实想要 `TASLP2020` 形态，改这一支即可**（一行）。

**词表从 81 → 168 条（84 会议 + 84 期刊）**，全部来自"真实数据里仍未识别 + 同领域直接相邻"的取舍：
- 会议：ICASSP、INTERSPEECH、SLT、ASRU、Odyssey、IJCNN、ICANN、PAKDD、ACML、LREC、CCMT、CWMT、
  WMT、AMTA、EAMT、IWSLT、NLPCC、CCL、IJCNLP、PACLIC、IALP、CIPS-SIGHAN、NLP-NABD、LT4HALA、ALP、
  ALT、PMLR、RANLP、SIGDIAL、INLG、ICMI、ICME、ICPR、BMVC、WACV。
- 期刊：TASLP、TALLIP、TKDD、TNNLS、TCYB、TIST、TMM、CSUR、JAIR、JCST、FCS、SCIS、LRE +
  一批"没有通用缩写、直接用刊名"的（Neurocomputing、IEEE Access、KBS、ESWA、Information Sciences…）
  + 中文期刊（中文信息学报、小型微型计算机系统、软件学报、电子学报、计算机研究与发展、
  计算机科学、模式识别与人工智能）+ 日文期刊（自然言語処理）。

**踩坑与取舍**（都在测试里钉住）：
1. `CCMT`/`CWMT`/`WMT` 共用 "Machine Translation" 词组 —— Springer 的会议卷写法是
   `Machine Translation: 19th China Conference, CCMT 2023, …`，光靠 "China Conference on Machine
   Translation" 匹配不到（卷名里没有 "on Machine Translation"），所以补了别名
   `China Conference, CCMT` / `China Workshop, CWMT`（比另一个候选别名 `Machine Translation`
   更长 → 先命中），否则会被误判成《Machine Translation》期刊。
2. 与之相反，**没有**给 'Machine Translation' 建期刊 key：引文侧那 8 条 `Machine Translation`
   无法区分是期刊还是被截断的会议卷名 → 留 raw 让人看。
3. `Science China Information Sciences` 以前判不出（`Science` 的"整名"规则不命中），现在归到 `SCIS`
   （`SCIENTIA SINICA Informationis` 作别名 —— 同一刊中英两版）。
4. 单名期刊的锚定规则（`^name` + 结束/逗号）自动挡住了误配：`Information` 不会命中
   `Information Sciences`、`Patterns` 不会命中 `Pattern Recognition`。
5. `软件学报` ← `Journal of Software` 这条别名有**误并风险**（"Journal of Software: Evolution and
   Process" 之类会命中），但真实数据里就是 7 条 `Journal of Software`；已在 `issues.md` 记明，
   要收紧就删这一条别名。
6. 中文刊名之间的前缀关系没问题（`计算机科学` 用锚定规则，不会命中 `计算机研究与发展`）。

**存量结果**（`--apply`，备份 `output/venue_key_backup_20261014_194909/`，幂等复跑 0 改动）：
pub canonical 120 → **190**、raw 117 → **47**、无 venue 4；引文文件整体 canonical 354 → **1255**
（纯引文 234 → 1065）；引文侧 raw 仍以**截断串**为主（`Proceedings of the …` 556、`Findings of the …`
207、`IEEE Transactions on …` 138 …）—— 这些串里已经不含会议名，词表再扩也救不回来。

## venue_key 三轮：arXiv 与 Findings（2026-10-15）

**arXiv**：用户明确"arxiv 的 venue 就写做 arXiv"。实现是 `PREPRINT_SERVER_KEYS = (('arxiv','arXiv'),)`
+ `preprint_venue_key()`（大小写不敏感子串），`resolve_venue_key()` 里的顺序是
**规范词表 → 预印本服务器 → raw**。放在词表之后是刻意的：`ACL 2024 (arXiv:2402.18567)` 这类串
仍应判会议。好处是引文侧那 779 条被截断的 `arXiv preprint arXiv …`（id 已丢失、彼此不可区分）
终于有了一个真实语义的 key —— 预印本的"发表地"本来就是服务器，而不是某个年度届次，所以不带年份。
**只做了 arXiv**：bioRxiv / medRxiv / SSRN / TechRxiv / Research Square / preprints.org 同为预印本
服务器，但用户只点名了 arXiv，按"只做明确要求的事"留给 issues.md 待确认（实测引文侧还有
~1,488 条带这些标记，其中与被 arXiv 命中的 1,426 条有重叠）。

**Findings**：用户指出"不存在这个会议"，`Findings of the Association for Computational Linguistics`
这一条（3.a.2 的兜底键，原本映射到裸词组）在阶段 1 是**多余的甚至有害的** —— 它会把"没注明主会"
的卷按一个不存在的 venue 记账。删掉该键，把裸词组降级为 `Findings of ACL` 的**别名**：
宿主明确的写法（`… Linguistics: EMNLP`）文本更长 → 最长优先仍命中自己的主会；
裸写法（无冒号 + 主会）→ `Findings of ACL<年份>`。实测当前数据里没有任何一条曾落到裸 `Findings`
（`Findings2*` 命中 0），所以这次删除对存量 key 零改动，只是纠正未来行为。

## venue_key 四轮：其余预印本服务器 + 宿主名误命中（2026-10-15）

**服务器名单**：`PREPRINT_SERVER_KEYS` 从 1 条扩到 8 条（arXiv / bioRxiv / medRxiv / SSRN /
TechRxiv / Research Square（含 `researchsquare.com`）/ preprints.org）。语义与 arXiv 一致：预印本的
"发表地"就是服务器，所以 key = 服务器名、不带年份；`resolve_venue_key()` 里仍在**规范词表之后**判断，
所以"已知会议 + 预印本链接"这类串依旧判会议。**故意不为裸 `Preprint` 建 key** —— 它没点出任何服务器，
给了 key 反而会把一堆无关预印本并成一条。

**宿主名误命中（我自己测试时撞出来的）**：`venue_match()` 的短全大写缩写分支是
`(?:^|\b)KW(?:\b|$)`，而 `.` 是词边界 —— 于是
`https://www.researchsquare.com/article/rs-123/v1` 里的 `www` 命中了 `WWW` 会议（得到 `WWW2023`），
`kdd.org` → `KDD`、`iclr.cc` → `ICLR` 同理。修法是把两侧的边界换成
`(?<![\w.])KW(?![\w.])`：**域名标签不是 venue**。回归确认 `WWW 2024`、`KDD 2020`、`ACL 2024`、
`Ijcai 17 (2017)`、`NIPS 2019` 都照旧命中，456 例旧测试全绿。真实数据零影响（含 `www.` 的 venue 0 条，
12 个 `WWW*` 键都对应真的 Web Conference 串），属**未被触发的错误** —— 值得记一笔：把它放到
`researchsquare.com` 那种 URL 上就立刻错。

**存量**：引文侧 canonical 2,491 → 2,550（新增 59：bioRxiv 37 / SSRN 21 / medRxiv 1），raw 5,316 → 5,257；
pub 侧 229 / 8 / 4 不变。

## venue_key 五轮：取值改名 canonical → normalized（2026-10-15）

**动机**：用户看字段值时问"canonical 是什么意思"，随后要求改叫 `normalized`。取值属于**数据契约**，
所以三件事一起做：① 常量与取值改名（`SOURCE_CANONICAL` → `SOURCE_NORMALIZED`，值 `'canonical'` →
`'normalized'`）；② 工具与测试、文档全部同步；③ **存量数据用同一个工具迁移**（这是本工具第二次
证明"派生字段"的价值 —— 改规则或改口径只要重跑一次，不用重新抓取）。

**没跟着改的名字**：`VENUE_CANONICAL`（词表）与 `canonical_venue()`（函数）。理由：它们说的是
"规范**名**"这件事，而 `canonical` 在算法/CS 里的正典含义就是"等价类的唯一代表"；同时 3.a.2 里
有同名的 `canonical_venue()` / `VENUE_ALIASES`，两处术语对齐比字面统一更重要。取值则用
`normalized`（"已归一化"），因为它是给下游看的**结果标记**，语义是"这个 key 是归一化产物、
不是原串"。已在 `SOURCE_NORMALIZED` 上方写清这条区分。

**迁移实测**：229 条 pub + 2,779 条引文文件记录被改写（= 229 pub + 2,550 引文），备份
`output/venue_key_backup_20261014_201404/`，复跑 0 改动；字段分布
`normalized 229 / raw 8 / null 4`（pub）与 `normalized 2,550 / raw 5,257 / null 1,221`（引文）。
**踩坑**：改 `stats['canonical']` 时用了 `replace(..., 1)`，而工具里该模式出现两次 → 断言失败、
脚本中断（好在断言在写盘前，没有留下半成品）。这类"同名多处"要么不带 count、要么先 grep 计数。

## venue/citation 六轮：Cite 对话框步骤默认开启（2026-10-15）

**为什么改默认**：用户要"保证 scholar 新抓下来的数据中获取了该信息"。事实是：引文列表页给的信息**先天不全**
——venue 被截到中位 25 字符（全库 61.8% 带 `…`）、authors 是缩写（只有 6.2% 含任一全名）；
而 Cite 对话框一次请求就能给 **Chicago 全作者全名**、**Vancouver venue 全称 + 卷期页**，
BibTeX 再给一份全作者全名 + venue + volume/number/pages。**只增不改**、有缓存、可续跑、
失败不写缓存、条目"venue 已完整且作者已全名"时零请求跳过 —— 代价与风险都可控，所以把它从
可选改成默认，是让"新数据自带完整信息"的唯一直接办法。

**设计要点**：
1. **三态解析**：CLI 的 `--cite-formats` / `--no-cite-formats` 都 `default=None`（"未指定"），
   由 `resolve_cite_formats(cli, config_path)` 按 **CLI > 配置文件 `cite_formats` > `CITE_FORMATS=True`**
   解析并返回来源（`cli` / `config` / `default`），`main()` 记 debug 日志。这样"默认开"不是硬编码在
   调用点，而是可配置、可审计的一条链路 —— 与本仓库"零环境变量、参数 > 文件 > 默认"的既定约定一致。
2. **fetcher 默认也改成 True**，避免"main 说开、直接构造 fetcher 却是关"的分叉；要关就显式传
   `cite_formats=False`（测试即这么用）。
3. **短路不再吞掉这一步**：`has_cite_format_work()`（2026-10-14 加的）判定"有 `cid` 且不在缓存且仍需对话框"
   → 即使引文总数没变也继续跑 Phase 2；默认开启后它同时成了**存量回填**的入口。
4. **`cid` 是硬门槛**：对话框按 `cid` 寻址（`info:<cid>:scholar.google.com`），而 `cid` 只在
   2026-10-14 之后写入的条目上（现 39/9,028）。所以"保证"对**新抓的数据**成立；存量要么重抓
   （`--fetch-mode force`）、要么等它自然重抓。这一点已在 AGENTS/README 写明，避免误解成"全库立刻都有"。
5. **成本**：每条约 1 次（+ BibTeX 1 次）请求，详情类路径按 1/10 延迟（`DETAIL_PAGE_DELAY_FACTOR`），
   被拦即停/失败跳过，靠 `output/cite_format_cache.json` 续跑。要省请求：`--no-cite-formats`。

## venue_key 七轮：引文侧改用 Cite 对话框的 venue（2026-10-15）

**动机**：用户要"新抓的数据 venue 也是完整的"。引文列表页的 `venue` 被 Scholar 截到中位 25 字符
（全库 61.8% 带 `…`），而 Cite 对话框的 **BibTeX** 里有未截断的 `journal`（article）/
`booktitle`（inproceedings）/ `series` —— 这才是算 `venue_key` 该用的串。

**为什么只认 BibTeX、不解析那五种格式化串**：`chicago`/`vancouver`/`mla`/`apa`/`harvard` 里 venue 夹在
作者、**标题**、卷期/日期之间（如 `… Meng D. Cybersecurity. 2025 Feb 5;8(1):55.`），没有可靠分隔符；
一旦把标题当 venue，就会算出一个**错误的** `venue_key`，而 key 是要参与去重的 —— 错比 raw 更糟。
BibTeX 是结构化字段，零歧义，所以只用它；字段优先级 `journal` → `booktitle` → `series`
（article 用 journal、inproceedings 用 booktitle、`series` 只作兜底，如 LNCS）。

**实现与一致性**：`citation_venue_key()` 是**唯一判据**，被抓取侧（`cite_format` 写完 `cite` 后刷新）
与数据修复工具（`normalize_venue_key` 的引文分支）共用 → "先抓的行、后补的对话框"在下次跑脚本时自动升级，
不需要两条实现。`resolve_venue_key()` 保持原样（pub 侧与"没有 cite 的引文"行为一字未变）。

**边界**：① 对话框里没有 venue 字段（BibTeX 缺失或字段为空）→ 保持原来的 key（列表页那个），不猜；
② 年份仍按"venue 串里的第一个 4 位年份优先" —— 所以 `Proceedings of the 2024 Conference …` +
记录 year=2025 会得到 `EMNLP2024`（会议届次），这是既定口径，测试里已钉住（我第一版测试写错成 2025）。

## K78 复现与修复细节（2026-10-15）

**为什么"少个字段"会变成"少抓数据"**：`PaperFetchState._infer_strategy_and_summary()`
（`code/output_state.py:245`）的推断顺序是 `fetch_strategy` → 有 `year_fetch_diagnostics`/`year_records`
就当年模式 → 否则看 direct 诊断。而**每篇论文**（含 direct 模式）都会写一份 `year_fetch_diagnostics`
（`build_year_records()` 从缓存引用反推，direct 模式下每个年份的 `histogram_count` 都是 0，
`code/citation_fetch.py:316`）。所以：**没有 `fetch_strategy` 的快照一律被读成年模式**，
再配 `histogram_total = 0` → `is_data_complete('year')` 恒真 → `need_fetch()` False。

因此 K78 的修法必须同时解决两件事，缺一不可：
1. direct 模式下**每次落盘都带 `direct_fetch_diagnostics`**（本次：在 `save_progress()` 里就地构建，
   `termination_reason='interrupted'`；抓完后 post-loop 构建覆盖成真实 reason）；
2. `fetch_strategy` 那一行（`:438-442`）**依赖诊断是否存在**才会写 `'direct'` —— 诊断补齐后它才成立。
   （只补 1 不补 2 也够，因为二者同源；只补 2 不补 1 则 `is_complete` 会走 direct 分支，
   但快照仍缺诊断证据，报告/`stall` 签名会少信息。）

**验证方式**：用现成的 `tests/test_direct_fetch.py` harness 复现（中断迭代器 → 查 `_mid_paper_state`
→ `PaperFetchState.from_dict` 再问 `is_complete`/`need_fetch`）。这条"装载后行为"才是有意义的断言 ——
只断言快照里有某个字段是抓不住这类"写入端正常、读取端误判"的 bug 的。**真实数据未被咬到**：
169 篇 direct 论文全部带诊断，坏形状 0 例（若曾有，症状是"某篇引用数远小于 Cited by 却再不被重抓"）。

**成本**：本次改动只在 direct 模式多构建一个 5 字段小字典，无额外请求、无新配置键。

## papers 物理位置前移到阶段 1（2026-10-15，用户搬迁）

**为什么是"创建"这一步先落**：物理位置在本仓库的 output 下，按"谁拥有谁负责建"，
`main()` 每次幂等创建即可；**论文子目录与编号仍由阶段 2 的 `preflight_repairs` 做** ——
那部分（含 `renumber_papers` 的搬迁）按 `KNOWN_ISSUES.md` Y-6 的分步计划走，不混在这次改动里。

**踩坑（值得记）**：`find "$DIR"` 当 `$DIR` 是**符号链接**时**不跟随起始链接** → 计数恒为 0。
`preflight.sh` 的"数据目录存在：0 个文件，0 篇论文"就是这么来的（改成 `find -L` 后恢复 241 篇）。
同理记住：`os.listdir` / Python 的 `glob` **会**跟随；只有 `find`/`ls -d` 这类要显式 `-L`。

**给后续步骤的约束**：消费方一律经各自的 `papers` 符号链接，**绝不要在四个仓库里拼
`author_<ID>_papers` 这个物理路径**（那会把作者写死进代码）；换作者只改
`paper_downloader/papers` 一条链接。共享件搬迁时（`renumber_papers` 等）同理：路径走
调用时解析，不写死。

## Y-6 步骤 1 实施记录：papers_layout 搬进阶段 1（2026-10-15）

**机械搬移的两条硬约束**（下次搬别的东西会再遇到）：
1. **共享件不能 import 消费方的模块**。原文的库部分有三处 `_cfg`：`apply_plan()` 的
   `getattr(_cfg, "OUTPUT_DIR", …)`、`reconcile()` 的 `_cfg.BASE_DIR`，还有 `sanitize_filename`
   的默认上限 `MAX_FILENAME_LEN`。全部改成"调用时按需 import 消费方 `code.config`，取不到就退化"。
   **注意**：我第一次 grep 漏了 `getattr(_cfg, …)`（因为模式写的是 `_cfg\.`，而这里没有点）——
   搬完必须**真正跑消费方的测试**，不要只靠 grep 判断依赖清干净了。
2. **私有名要显式再导出**。阶段 2 的 CLI 段用到 `_read_json` / `_metadata_score` /
   `_candidate_match` / `_dir_stats` / `_MERGE_JSON_DIRS` / `_listing_sha1`，
   `from shared.x import *` 不带下划线开头，必须再写一行显式导入，否则 CLI 在运行时报 NameError
   （`--help` 看不出来）。

**验收标准写死**：搬移类改动的唯一验收是"消费方原有测试**一字不改**地通过"
（本次阶段 2 的 534 例 ✓）。另外 `sanitize_filename` 的行为用 11 个刁钻输入做了逐字对拍。

**测试样例**（用户指定）：`R-prm: Reasoning-driven process reward modeling` = pub.no **31**、
56 引用、`venue_key=EMNLP2025`（normalized）→ 端到端验证用 `--skip 30 --limit 1`。

## Y-6 步骤 2 的失败尝试与正确做法（2026-10-15，已回滚）

**试过什么**：把 `repair_progress_locations.py` / `repair_citation_filenames.py` 的库部分
机械搬进 `code/shared/papers_repairs.py`，把 7 个阶段 2 内部符号
（`ProgressTracker` / `STATUS_DOWNLOADED` / `snapshot_files` / `corpus_pdf_index` /
`paper_dirs_from_progress` / `_is_valid_pdf_file` / `slug_without_prefix` / `atomic_write_json`）
改成"调用时 `_stage2(name)` 解析"。**代码是对的**（语法/导入/别名都正常），
但阶段 2 的测试红了 —— 说明这个做法**破坏了消费方的可测性**，于是**回滚**（不留红的仓库）。

**两类真实障碍（下次必须先处理）**：
1. **测试打的补丁落在消费方模块上** ✗。例：`tests/test_repair_citation_filenames.py` 打桩
   `code.repair_citation_filenames._is_valid_pdf_file`（以及 `_utils.*`）；实现搬到共享件后，
   调用点走 `_stage2()` 从 `code.citation_downloader` 取符号 —— **补丁再也不生效**，
   于是 `test_validate_false_never_opens_pdf_files` 之类全红。
   **正确做法（下一轮采用）**：改成**消费方模块优先**的解析 —— 薄模块把阶段 2 的符号
   `from code.citation_downloader import _is_valid_pdf_file, …` 并把自己的模块对象传给共享件，
   `_stage2(name)` **先 `getattr(消费方模块, name)`**、再回退到候选模块列表。补丁落在消费方
   模块属性上就继续生效 ✓。这正是 3.a.1 `work_identity` 解析 `papers/` 根用过的同一套
   「`code.config` 优先 → 指名的消费模块 → 否则默认」约定，工作区里已有先例。
2. **源码级守卫盯的是消费方文件的源码** ✗。例：`tests/test_dir_snapshot.py::
   test_no_per_entry_isfile_in_hot_paths` 断言"热点路径里不许逐个 `isfile`"，它读的是
   `code/repair_citation_filenames.py` 的源码；实现搬走后那里只剩再导出，守卫要么失效、
   要么误报。**正确做法**：守卫的**目标文件**跟着实现走（指向
   `code/shared/papers_repairs.py`），断言内容不变 —— 按根 AGENTS 的说法，守卫应钉住
   "唯一实体在哪里"，而不是"某个仓库的某个文件里有没有这段字面代码"。

**教训**：搬移类改动的验收是"消费方测试**一字不改**地通过"，所以**动之前**要先扫两类东西：
① 测试里对**消费方模块属性**的 patch（`patch.object(<模块>, '<符号>')`）；② **读源码**的守卫
（`inspect.getsource` / 打开文件读）。这两类决定了搬移需要"消费方模块优先解析 + 守卫改指向"。

## 省 cite/bib 请求：先比 venue 再决定（2026-10-15 用户要求）

**为什么值得做**：cite 对话框是"每条施引条目一次请求 + bib 再一次"，量级远大于 pub 级抓取。
而**已保存的 bib 里本来就有全作者全名与未截断的 venue** —— 只要这条引文的发表地没变，重新访问
对话框不会带来任何新信息。所以在唯一判据的最前面加一条"已保存 bib 与线上 venue 是否一致"。

**为什么比对必须是"前缀 + 最小长度"而不是相等**：线上 venue 被 Scholar 截到中位 25 字符
（`Proceedings of the 2025 Conference on Empirical …`），而 bib 里是完整串 —— 直接比相等会
**永远不一致**，规则等于没写。反过来只判前缀又会让 `IEEE`（12 字符以下）这类短串匹配一切，
于是加了 `SAVED_BIB_VENUE_MIN_PREFIX = 12`：**宁可多抓一次，也不误跳过**（跳过是"省钱"，
误跳过是"数据少一块"，两者代价不对称）。

**接线位置**：`citation_needs_cite_dialog()` 是抓取侧（`cite_format.enrich_...`）与
"这一步还有没有待办"（`scholar_citation.has_cite_format_work()`）**共用**的判据 —— 所以只要
改这一处，跳过在两条路径上同时成立，不需要各改一遍（这也是当初把它做成纯函数的原因）。

## Y-6 步骤 2 第二次尝试：搬移清单（下次搬别的模块照做）

**生成的四处"必须对齐原文件"，我用测试才逼出来的**：
1. **入口签名可能跨行** → 用 `re.S` 非贪婪匹配 `^def name\(.*?\):`，别用 `[^\n]*`。
2. **内部助手也要能解析符号** → 入口设模块级 `_CONSUMER`，`_resolve(name)` 用它兜底；
   生成时**统一只传 name**（不要给每个调用都塞 `, _consumer`，助手作用域里没有这个变量）。
3. **薄模块要补齐 CLI 段的全部依赖别名**：`_cfg` / `CFG` / `CD` / `tool_log` / `_utils` / `_dt`
   —— 漏一个就 `NameError`（`--help` 甚至 `import` 都看不出来，只有真跑 `main()` 才炸）。
4. **惰性导入是有语义的**：`repair_progress_locations` 原文件在 `main()` 里才
   `from code.tool_log import redirect` —— 模块级导入会让"导入即重定向日志"，被
   `test_tool_log.py` 当场抓住。**搬移时逐行对齐原文件的 import 位置，不要凭 grep 结果自行上提。**

## Y-6 步骤 3 的拦路问题：**阶段 1 新建的空目录会被下一轮 plan 当孤儿归档**（2026-10-15，待用户决策）

**怎么发现的**：步骤 3 的接线（`code/papers_maintenance.py` + CLI/配置 + `main()` 调用）写完、
`apply` 模式第一次跑通了（改名 ✓、建目录 ✓），但"再跑一次应无改动"的幂等测试红了：
第二次 `apply` 又把 `002-C` 建了一遍。实测复现（纯 `plan()`，不落盘）：

```
新建空目录的名字 : 002-C
下一轮 plan      : moves=0 orphans=1 ambiguous=0 conflicts=0
   孤儿条目: 002-C | match= None
```

**根因**：共享件的认领逻辑靠目录内 `paper_meta.json` 的 url/标题（没有 meta 就匹配不上），
而 `paper_meta.json` 按数据契约是**阶段 2** 写的。于是阶段 1 刚建出来的空目录在下一轮
`plan()` 里 `match=None` → 被当成"当前输入里已不存在的论文" → `apply` 时**归档到 `papers/old/`**，
紧接着 `ensure_paper_dirs` 又把它建回来 → **每跑一轮就归档+重建一次**（不是崩溃，但是无意义的
反复搬动，还会让 `papers/old/` 无端膨胀）。

**已回滚**：接线与模块全部撤销，阶段 1 恢复 499 例全绿、工作区干净（不留红仓库）。

**四个可选做法（需要用户定）**：
1. **空目录不算论文目录**（我倾向这个）：`plan()` 里"归档孤儿"这一步跳过**空目录**
   （判据：目录里没有任何文件，或只有阶段 1 的占位标记）—— 语义干净（空目录没有可归档的数据），
   一次改共享件 + 补测试即可，且让整条链幂等；
2. 阶段 1 建目录时**顺手写一份最小 `paper_meta.json`**（`no`/`title`/`url`）—— 但那是阶段 2 的
   数据契约文件，得先确认阶段 2 会覆盖而不是"看到已存在就跳过"；
3. 阶段 1 建目录时写一个**自己的占位标记**（如 `.stage1_placeholder`），认领逻辑认它；
4. 阶段 1 **只改名/归档、不建目录**（创建仍留阶段 2，等 1-3 里某个方案定了再前移）。

**顺带记录一个有价值的既有事实**（与选项 1 相关）：`plan()` 的孤儿判定**只看能否认领**，
不看目录里有没有数据 —— 所以"手动建了个空目录"在今天的 `apply` 下也会被归档。

## Y-6 步骤 3 落地：目录创建 + `paper_meta.json` 都归阶段 1（2026-10-15）

**关键洞察（决定顺序）**：`plan()` 的认领靠目录内的 `paper_meta.json`。所以
**"建目录"和"写 meta"必须原子地一起做** —— 只建空目录会让下一轮把它当孤儿归档（实测
`moves=0 orphans=1`）；补上 meta 后同一场景变成 `moves=1 orphans=0` ✓。用户选的方案 = 这一步。

**执行顺序**：`reconcile(apply=True)`（先改名/归档）→ `ensure_paper_dirs`（再建缺的 + 写 meta）。
反了会失败：新建的目标目录与待改名的旧目录同时存在 → 共享件判成"同一作品的两个目录"（合并/歧义）→
这次改名放弃（实测 `moves=0`）。

**meta 的所有权划分**：`paper_meta_from_pub()` 在共享件里（宿主=阶段 1）是**唯一构造器**；
阶段 1 建目录时写全字段，阶段 2 收集完只补 `total_collected_citations`（它同样调这个函数，
只是传了 `total_collected`）→ 两边形状一致、互不覆盖、**不需要读-改-写**。
`venue_full` / `venue_key` / `venue_key_source` 只在 pub 真的有时才写键（不硬造空串）。

**默认模式是 `dry-run`**：每次抓取都会打印"目录与最新排名是否一致"的摘要（零写入）。
要落盘得显式 `--renumber-papers apply` 或配置 `renumber_papers: "apply"` —— 这是**改数据**的操作，
建议在阶段 2 空闲时做一次。

## Y-7 撤回越界：教训与守卫（2026-10-15）

**判据（用户裁定）**：先问"**这段逻辑改的数据由谁产生**"，再决定它放哪 —— 不是"哪个阶段最早需要它"。
`repair_progress_locations` / `repair_citation_filenames` 改的是阶段 2 的 `progress.json` 与
`citations/*.pdf`，所以它们**不该**被前移；为了让阶段 2 的 `patch.object(薄模块, …)` 继续生效而设计的
`_CONSUMER` / `_STAGE2_MODULES` / `_consumer` ambient 回指，**正是"搬多了"的补偿机制**（Y-7 明确禁止
"运行时按名字去消费方模块取"）。**判据一句话：补偿机制的存在本身就是越界的信号。**

**新增守卫**（`tests/test_dependency_direction.py`，源码级，照 `test_no_env_config.py` 的写法）：
阶段 1 的 `code/shared/*.py` 里出现阶段 2 的模块名（`code.citation_downloader` / `code.progress` /
`code.utils` / `code.tool_log`）即失败；另外钉住 `_STAGE2_MODULES` / `_CONSUMER` / `def _resolve(`
这三个"回指标志"不出现，以及 `papers_repairs.py` 不再回来。今天 `papers_layout.py` 满足 ✓。

**同类残留（下次一起清）**：`shared/papers_layout.py` 里的 `remap_progress()` 改的是阶段 2 的
`progress.json` —— 阶段 1 已不再调用它 ✓，但函数体仍在阶段 1 ✗。等做 `download_progress` /
`download_summary` 拆分时把它移回阶段 2（或按"去掉编号镜像"的方案整体废弃）。

## 阶段 2 进度拆分：迁移已落地（2026-10-15）

- `code/data_upgrade/split_progress.py`（阶段 2）：`progress.json` → 每篇 `download_progress.json`
  （按 `cites_id`；字段 `status` / `local_filename` / `size_bytes` / `reason`；**不含编号镜像** ✓）
  + 根 `download_summary.json`（键=目录名 ✓ 每次重新生成的投影）。
- **映射链**：`citations[cites_id].paper_index` → `papers[str(index)].paper_no` → 目录 `<NNN>-…` ✓
  （实测 241 篇 / 8,668 条 / 0 孤儿 / 0 无目录 / 四字段零丢失 ✓）。
- **加法语义**：原 `progress.json` **保留**（运行期还在读它）✓，`--apply` 先备份 + sha256 manifest ✓。
- **为什么不需要 remap**：状态按 `cites_id` 存、文件在论文目录内部 → 论文目录改名时**跟着搬** ✓；
  唯一带编号的是 PDF 文件名 → 由阶段 2 自己的 `repair_citation_filenames` 处理 ✓。
- 测试：`tests/test_split_progress.py`（映射/镜像剔除/summary 形状/缺目录计数/apply 加法性 ✓）。

## 为什么"加载 cookie"会跟着"保存 cookie"（2026-10-15，已修）

**结构原因**：保存被放在**注入函数**里，是为了让交互式路径（用户粘贴新 cURL）一次调用同时完成
"注入 + 落盘 + 打印"。加载路径复用了同一个函数，于是"读 → 注入 → 又写"。

**为什么值得修（不是洁癖）**：① 每轮启动都改 mtime，任何"这份 cookie 什么时候变的"这类观察都会失真；
② 日志自相矛盾会持续制造同一个疑问（用户这次就是这么问上来的）。

**实现要点**：`save_curl_to_file()` 变成**有返回值**的函数（`True`=真写了盘，`False`=内容相同或写入失败），
打印移到调用点。异常路径也返回 `False` 并照旧打印告警 —— 于是"写失败"不会伪装成"保存成功"。

**测试里如何断言"没写"**：直接比 `st_mtime_ns` 会受文件系统时间戳粒度影响，所以先 `os.utime(path, (1_000_000, 1_000_000))`
把 mtime 固定到一个旧值，再断言它**完全没变** —— 既证明没写盘，也不依赖时钟精度。

## 下载状态分离：从 `citations_meta.json` 出（2026-10-15，用户要求"先把数据准备好，后续改动才可测"）

- `code/data_upgrade/prepare_download_progress.py`（阶段 2）：按**一一对应**的语义把状态从
  `citations_meta.json` 分离成 `papers/<NNN>-<slug>/download_progress.json`（按 `cites_id`）：

  | meta | progress |
  |---|---|
  | `download_status` | `status` |
  | `local_filename` | `local_filename` |
  | `fail_reason` | `reason` |
  | —（meta 没有）| `size_bytes` ← 从既有 `progress.json` 派生的那份**补**（有才补 ✓）|

- **已 apply**：241 份（旧文件全部备份到 `paper_downloader/prepare_download_progress_20261015-123538/`
  + sha256 ✓）；**`citations_meta.json` 一个字没改** ✓。
- **行为等价核对（决定"后续改动可测"的关键）**：逐条比对 241 篇 / **9,172 条**引文 →
  **status 不一致 0、`local_filename` 不一致 0、缺文件 0** ✓✓
  （dry-run 里那 1 条 `status_changed` 是旧派生文件与 meta 的差异，现在已按 meta 对齐 ✓）。
- **测试缺口（如实）**：本工具目前只有真实数据核对 ✓，**没有单测** ✗ —— 与阶段 2 运行期切换一起补。

## 全局汇总只记计数（2026-10-15 用户口径）

用户明确：**全局的那份 `download_summary.json` 只汇总计数，不记具体引用**（所以"同一作品被多篇论文引用"
在这里**天然不会撞键** —— 全局根本没有键 ✓）。

- 新增 `split_progress.summary_from_paper_files(papers_root)`：**从每篇的 `download_progress.json`
  重建汇总** —— 每篇一行 `{paper_no, collected, 各状态计数}` + 顶层 `totals` ✓；状态桶
  `downloaded/failed/unavailable/skipped/pending`，**未知取值进 `other` 并计入总数** ✓（不静默丢 ✓）。
- **已重建**（旧 summary 备份到 `paper_downloader/download_summary_20261015-124849/` ✓）：
  `papers 241 / citations 9,172 / downloaded 6,070 / failed 2,871 / unavailable 51 / pending 180 /
  skipped 0 / other 0` ✓ —— 与逐文件统计**逐项相符** ✓（文件 241 份、条目 9,172、downloaded 6,070 ✓）。
- 这也再次确认：**改合成键（去掉源论文段）不会影响全局汇总** ✓（它不含键 ✓）。

## 合成键去掉源论文段（2026-10-15 用户定）

用户口径：**不需要源标识** —— 这个键标识的是"出现了**一条引用**"，应当只描述**被引用那篇作品**自己；
源论文的信息由**文件位置**承担（引用本来就存在某篇论文目录的文件里 ✓）。

- **构造点**：`code/utils.py::synthetic_cites_id()`（与 `data_upgrade.repair_synthetic_keys` 共用同一份 ✓）
  从 `no_id:<源论文稳定标识>|<归一化标题>|<年份>|<首作者姓>` 改为
  **`no_id:<归一化标题>|<年份>|<首作者姓>`** ✓（`paper_key` 参数保留但不再参与键；也不再要求它必须存在 ✓）。
  消歧后缀（`#doi:` / `#arxiv:` / `#url:<sha8>` / `#pos<n>`）**完全不变** ✓。
- **迁移（只删源段、其余逐字保留）**，已 apply 并核对：
  - `citations_meta.json`：**94 篇 / 2,191 个键** ✓；
  - `download_progress.json`：**94 份**（键同源 ✓）；
  - 仍在用的扁平 `progress.json`：**2,270 个键** ✓（不改它的话运行期按旧键找不到 ✗）；
  - 备份 + manifest：`paper_downloader/no_source_segment_20261015-131116/` ✓；
  - 核对：`download_progress` 条目 **9,172** ✓、**241/241 篇的键都在同篇 meta 里** ✓、**残留 `no_id:url:` 0** ✓。
- **为什么现在才安全**：全局汇总 `download_summary.json` 已改为**只记计数、不记键** ✓，所以"同一作品被多篇
  论文引用 → 键相同"在按论文存放的结构里不会撞键 ✓（旧的扁平全局表才会 ✗，它正在退役 ✓）。
- `download_summary.json` **无需改动** ✓（不含键 ✓）。

## 逐页取 cite/BibTeX：钩子怎么接的（2026-10-15）

**选点理由**：`citation_fetch.fetch_citations_with_progress()` 里，两种模式都已有"本页抓完"的回调
（`BatchFetchSession` 的 `on_page_complete`），它们拿到 `batch`（含本页累积的 `citations`）——
这就是"每页"的天然边界，比自己去解 `start=` 分页或拦 `patched_get_page`（那里只有 URL、没有行）干净得多。

**为什么用 fetcher 属性而不是参数**：`fetch_citations_with_progress` 的签名已经很长（resume、year_ctx、
进度回调…），而钩子是**可选**的；挂成 `fetcher._on_citations_page` 让"没挂 = 不启用"自然成立，
`--no-cite-formats`、离线补齐、单元测试都不需要传参。

**幂等靠判据不靠状态**：钩子不记"这行取过了"，而是复用 `citation_needs_cite_dialog()` ——
取回后该行 venue/作者已完整（或已保存 bib 与线上一致）→ 判据返回 False → 同一行在后续页不会再发请求。
所以传整页列表是安全的（这也是 `test_second_page_does_not_reask_the_same_row` 钉住的行为）。

## 为什么"venue 在 cite 里"也要谨慎解析（2026-10-15）

**当初不解析五格式的理由**：venue 夹在作者/标题/卷期之间，朴素正则会把**标题**当 venue，而 venue 要参与
`venue_key`（去重/身份维度）——错一次就是"张冠李戴"。

**现在能解析的理由**：带引号的格式（Chicago / MLA）给了**唯一确定的边界** ——
标题被引号括起来，于是"引号之前 = 作者"、"引号之后 = venue"两段都能切准。反过来，**没有引号就不猜**
（APA 斜体、Vancouver 无引号），返回空、退回列表页 venue。这条取舍写进了解析函数的 docstring 与测试。

**一个实现细节**：作者段我用的是"引号之前的全部文字、去掉尾部句点"，而**不是**用户的"第一个句号之前"。
例子里两者等价；但作者姓名缩写（`H. Wang`）会让"第一个句号"切早 ✗。差异只在这类名字上，结论更稳。

**另一个**：解析发生在**写 payload 之前**，所以 `changed=True` 会连带把 `venue_text` / `authors_full`
写回 `cite_format_cache.json` —— 于是**存量缓存条目不必重新联网**就能补齐这两个字段（下次跑自动补全）。

## 用 Chicago 修正字段时的两个坑（2026-10-15）

1. **键名混淆**：`parse_format_parts()` 返回的键是 `authors` / `venue` / `title` / `year`（**与 citation
   字段同名**），而 `format_extras()` 返回的是 `authors_full` / `venue_text` / `*_source`。第一版按
   `venue_text` 去取 ⇒ `None` ⇒ 静默跳过（只有 year 被改），测试才发现 ✗。**同一份信息两套键名，
   取值前先确认是哪一层的输出。**
2. **"只差标点"不算不一致**：Chicago 与列表页标题常有 `…`、尾句点、大小写差异。用共享件
   `identity_norm_title()` 归一后再比，避免把纯格式差异当成"信息变了"而做无意义的覆盖
   （那会让下游白重算一轮）。

## 删 BibTeX 时的两个操作教训（2026-10-15）

1. **别用"方法体里含某个词"来批量删测试** ✗：我第一次用 `re.search('bib', block, re.I)` 删"提到 bib 的
   测试"，结果把 `test_cid_comes_from_url_scholarbib`（名字里的 scholarbib！）以及 fixture 方法
   `__init__` / `_get_page` 一起删了 —— 整套测试塌方。正确做法：**按方法名单精确删**，删完立刻跑全套
   看残差，逐个改断言（这次残差是 8 个，全是字面的 `bib_url` / `bib_fetched` / `bibtex` 断言）。
2. **数据字段的清理点选"写出"而不是"读入"**：`save_cite_cache()` 一处剔除 `bibtex`/`bib_url`，
   比在读取路径逐条目改并维护 dirty 标记简单得多，而且效果相同（下次保存即落地）。

## 删功能时要顺手清掉"分类器里的遗留项"（2026-10-15）

BibTeX 请求删掉之后，`detail_path_delay_factor()` 里那条 `scholar.bib` 分支就成了**死代码**（永不命中）。
留着它无害，但有两个隐患：① 读代码的人会以为这条路径仍在使用；② 将来有人重新加回 bib 请求时，
它会**默默地**拿到 1/10 折扣（相当于"人味"变差却没人注意）。

处置方式：删分支，并在测试里把那条 URL 从"应打折"清单**挪到反例清单**（断言返回 1.0）——
这比单纯删掉断言更好：它把"这个 URL 现在不该享受折扣"这条意图**钉住**了。

## Cite 对话框的 Referer 比"当前页"晚一格（2026-10-15，用户要求只修这一处）

**现象**（用户 2026-10-15 贴的日志）：`as_ylo=2025` 那张引用列表页上第一行的 Cite 对话框请求，
Referer 却是 `as_ylo=2023` 那张列表页 —— 而且它是**当时 session 里唯一的 referer 值**。

**根因**：session 的 `referer` 头只在三处被刷新 —— `_SearchScholarIterator._load_url`（列表页翻页，
设的是 `ctx.last_scholar_url`，也就是**上一张**列表页）、`probe_citation_start_year`（探针）、
以及 session 重建时的 `_full_session_setup`。Cite 对话框是列表页的**子导航**
（`cite_format.py` 走 `nav._get_soup(cite_path(cid))`），**不经** `_load_url`，于是它带着
"上一张列表页"出门。`patched_get_page` 的打印条件是 `referer != ctx.last_scholar_url`，
所以日志里那行 `(referer: …as_ylo=2023…)` 必然出现 —— 那一行是**真话**，只是发出去的 referer
确实比"行所在的页"晚一格（浏览器点 Cite 带的是行所在页）。

**处置**（最小改动，只碰 Cite 对话框）：`patched_get_page` 在发请求**之前**判断
`is_cite_dialog_url(request_url)`，命中就把两个 session 的 `referer` 刷成 `ctx.last_scholar_url`
（为空则不设，冷启动保护）。`is_cite_dialog_url()` 是"什么算 Cite 对话框"的**唯一实体**，
`detail_path_delay_factor()` 也改用它（此前就地写死 `'output=cite' in text`），
避免"同一个概念两处各判一次"再次漂移。

**两个边界**：
1. 刷新后 `referer == ctx.last_scholar_url`，因此 Cite 对话框的日志**不再**打印 `(referer: …)` ——
   这是"日志与实际发送一致"的必然结果（打印逻辑本身就是为暴露"偏了一格"而写的）。
   列表页 / profile / pub 详情页的行为一字未改。
2. `ctx.last_scholar_url` 的语义是"最后一次成功加载的 Scholar 页"：**逐页钩子**下它就是行所在页（精确）；
   **批量兜底段**（`_enrich_cite_formats`，保存前那轮）下它是本轮最后访问的页（近似 —— 那些行本来就
   来自不同的页，浏览器也无唯一正解）。**未动** `view_op=view_citation`（pub 详情页）：同一类问题，
   但用户明确只要求修 Cite 对话框这一处。

**测试**：`tests/test_scholar_patch.py::CiteDialogRefererTests` 6 例（相对/绝对 URL 都刷新、
列表页与 profile 页不动、`last_scholar_url` 为空时不设、刷新后日志不再标 referer、
`is_cite_dialog_url()` 单一定义的正反例）。全套 543 → **549**，全绿 ✓。

## stall 的签名里为什么不能放 Scholar 的目标（2026-10-15）

**问题**：786 引用那篇（3 号）每轮都被完整重走 —— 逐年桶一直差几条，而 stall 从不触发。

**根因**：旧签名 = `year:{seen}/{histogram}={needed}[{短年}]`。`histogram_total` 是每次探针**现问**
Scholar 的，**本身就在抖**（同一篇论文的 2026 桶实测 190/200 → 193/200 → 194/201 → 192/201）。
签名因此每轮都不一样 → `record_fetch_outcome()` 总走 else 分支把计数重置为 1 → 永远到不了
`STALL_AFTER_ATTEMPTS`。对照：2 号（数字稳定）当天就被正确判成 `stalled` 跳过了。
**能抖的量不能当"同一结果"的判据。**

**新口径**（用户 2026-10-15）：签名只记**这次遍历拿到多少行**（`year:N` = 逐年 `seen_total` 之和、
`direct:N` = `seen_total`）；"完成了一次遍历"由现成的 `complete_fetch_attempt`
（`_compute_fetch_attempt_complete`：`fetch_finished` 且没有 `empty_page` / `empty_first_page`）
单独把关。目标与短年清单仍在计划/诊断里照常显示，只是不参与 stall 比较。

**为什么"未完成就不计数、也不清零"**：清零会让"干净—被封—干净"的交替永远回到 1 ——
在频繁被封的环境里等于永不停机；不折进去，则两次**完成的**遍历直接相邻比较，正好是用户要的口径。
被打断的那一轮仍会改写持久化数字（快照来自那次尝试），于是 `current_outcome_signature()` 与
存下来的签名暂时不一致、stall 自解一轮 —— 方向是保守的（证据不足时不停机）。
`complete_fetch_attempt` 是**三态**（True/False/None，None = 老状态）：None 一律不折。

**没做的事**：没有在 `from_dict()` 里重算签名来兼容旧格式。重算会把"最后一次尝试是被封的、
数字已经变了"的状态也拉去匹配，反而更不安全；格式换代的一次性代价（2 篇已 stall 的论文
各多抓一轮）可以接受。

**保留的既有权衡**：`short_page_stop`（返回 1–9 行）算"完成"，所以"Scholar 静默截断一页"
仍可能被连续两次判成同一结果而停机 —— 这是 2026-10-04 那节第 227 条写明、用户明确接受的固有
取舍（2 次采样）；`--fetch-mode force` 是解锁口。

**验证**：`tests/test_citation_status.py::FetchOutcomeSignatureTests` / `StallRuleTests`、
`tests/test_output_state.py::FetchStallTests`、`tests/test_main_loop.py` 的跨运行用例；
全套 549 → **556** 全绿 ✓。另用生产状态做过一次只读预演：32 篇旧签名全部换代
（例如 3 号 `year:771/777=12[…]` → 重算 `year:769`）。

---

## 2026-10-15（续 22）: `venue_key*` 是派生字段 —— 重算，且永不降级

**问题**（`citations_meta.json` 主体归阶段 1 之后暴露）：`meta_entry()` 原本是
`{field: citation[field] for field in META_FIELDS if …}` —— 把条目里那份 `venue_key` /
`venue_key_source` **照抄**下来。可是这两个字段是**派生字段**（`AGENTS.md` 一直这么写），
而 **缓存恢复的引文行不带它们**（`citation_fetch.py:234` 的 `old_citations = list(resume_from)`
原样带过，`:404-405` 直接进 `citations_to_save`；只有**本次真正抽出来**的行才经过
`citation_identity.extract_citation_info()` 现算）。于是：

```
2026-10-15 04:24  阶段 2 backfill_venue_key --apply → 201 篇 meta 补 7,901 条
                  （normalized 2,557 / raw 5,344 / 无 venue 1,271 不写）
2026-10-15 18:5x  一次重抓保存 → write_citations_meta() 按"照抄"重写 201 篇
实测：全库 meta 的 venue_key 从 7,901 掉到 168（130 raw + 38 normalized）
```

**修法一：重算**。`meta_entry()` 不再照抄这两个字段，改用**与抓取时同一个入口**
`code.shared.venue_key.citation_venue_key(citation)`（优先级：`cite` 对话框的 venue →
列表页 `venue`，+ `year`）现算；`META_FIELDS` 仍列出它们，但构造时跳过
（`DERIVED_META_FIELDS`）。这样"重抓"对派生字段天然幂等：输入相同 → key 相同 →
`write_citations_meta()` 的"内容没变不重写"照常生效；输入更好（新拿到 `cite`）→ key 升级。

**修法二：派生键永不降级**（与 3.a.1 的 `shared/venue_carry.merge_venue_key()` 同口径）。
重算有个固有弱点：若盘上的 `normalized` 来自**上一轮抓到过的 Cite 对话框**，而这次该行从缓存
恢复、没带 `cite`，重算只能退回列表页那个被截断的串（`Proceedings of the …` → `raw`）。
所以 `write_citations_meta()` 在合并阶段补一条：**盘上是 `normalized`、重算不是**时保留盘上那个。
**必须按身份判"同一条"**（`same_citation_identity()`）：编号会被复用（K123/K128），
同一编号换成别的作品时**不许**继承旧 key（有专门用例钉住）。

**没做的事**：没有动 `citation_fetch.py` 的缓存恢复路径（那是"抓取产物本身"的字段完整性问题，
改它要碰抓取热路径；`meta_entry()` 重算是更小、更靠下的修法）。抓取产物**自身**的引文行
仍可能不带 key —— 但 meta 是下游唯一读的那份（`venue_key` 的数据契约在 meta 上），
且阶段 2 的 `backfill_venue_key` 与阶段 1 的 `write_citations_meta()` 用的是同一个入口。

**验证**：`tests/test_write_citations_meta.py` 新增 7 例 —— 重算不吃旧值、`cite.venue_text` 优先
（`EMNLP2024`）、占位 venue 连旧值一起不写、截断行保住盘上 `normalized`（且复跑幂等）、
同编号不同 `cites_id` 不继承（落到 raw）、盘上 raw 被重算升级成 normalized、
整库五篇重写零丢失。全套 **556 → 563** 全绿 ✓。真实库的复核要等抓取结束（见 `TO_RUN.md`）。

---

## 2026-10-16 凌晨（续 23）: 截断的 venue 不给 key + 产品文件的派生键也要重算

**一、`venue_key` 的两处写者，都要"每次序列化重算"**

上一节修的是 **meta 侧**（`citation_index.meta_entry()`）。**产品侧**（
`output/author_<ID>_paper_citations.json`）同样有这个问题：`_save_output()` 把
`final_results` 直接序列化，而**缓存恢复的行**（`citation_fetch.py` 的
`old_citations = list(resume_from)` → `:404-405` 直接进 `citations_to_save`）不带这两个字段，
于是"上一轮抓到过 Cite 对话框"的 key 在一次重抓后消失 ✗。

修法：新增 `citation_identity.refresh_venue_keys(citations)`，在 `_save_output()` 写 JSON 之前
对**全部**引文行调用（`try/except` 包住，失败只告警、绝不阻断落盘 ✓）。它和
`citation_index.meta_entry()`、`backfill_venue_key`、`normalize_venue_key` 用的是**同一个入口**
`shared.venue_key.citation_venue_key()`，所以"派生字段"只有一条判据 ✓。

**二、截断的 venue 不给 key（用户 2026-10-15 定；本轮实现）**

实测依据（真实库 2026-10-16）：**9,244 条引文里 5,690 条含 `…`**，共 **1,781 个不同截断串** ——
最高频的恰恰是**彼此不可区分**的那些：`arXiv preprint arXiv …` 787（已归 `arXiv` ✓）、
`Proceedings of the …` 564、`Findings of the …` 215、`IEEE Transactions on …` 140、
`ACM Transactions on …` 79、`International Conference on …` 54 …
按旧口径它们各自成为 `raw` key，下游一旦拿它判"同一篇"就会**误并**（两条
`Proceedings of the …` 其实来自不同会议）✗。

新规则（`resolve_venue_key()` 的顺序不变，只在"都没命中"之后多一层）：

```
已知 venue（词表/别名，含长写法优先）      → normalized（会议带年份、期刊不带）
预印本服务器（含被截断的 `arXiv preprint arXiv …`）→ normalized（`arXiv` 等）
**被截断**（含 `…`）：
    命中 TRUNCATED_VENUE_PREFIXES → normalized
    否则                          → (None, None)   ← 不给 key ✗
未截断的未知串                      → raw（原行为一字未变 ✓）
```

`TRUNCATED_VENUE_PREFIXES` 是**显式表**（用户 ③ 的原话是"补显式规则，只对唯一可判定的前缀生效"），
每一条都能说出"为什么唯一"：
`Advances in Neural` → NeurIPS（只有它的全称这样开头）、
`Proceedings of the AAAI` → AAAI（只有 AAAI 的会议录这样开头）、
`Expert Systems with` → Expert Systems with Applications（另一个刊叫 `Expert Systems`）。
**没登记的**包括 `Proceedings of the …` / `Findings of the …` / `IEEE Transactions on …` /
`Transactions of the …` / `Computational …` —— 它们的前缀在现实中都指向多个发表地 ✗
（曾考虑"前缀在词表里唯一匹配就认"的自动规则：实测 `Transactions of the` → TACL、
`Computational` → CL、`IEEE/ACM Transactions` → TASLP 都是**表内唯一但现实不唯一**，
会制造新的假阳性，所以放弃自动规则、改用显式表 ✓）。顺带给 AAAI 登记了会议录全称别名
（`Proceedings of the AAAI Conference on Artificial Intelligence`），让未截断的那种也有确定匹配。

**三、存量收敛**：规则变了，盘上那些"以截断串为 raw key"的行要清掉。阶段 2 的
`backfill_venue_key` 新增 `--refresh`（逐条重算并**与盘上对照**；不再有效的键写 `clear` 记录、
连同源键一起进 manifest）。真实库：**183 篇 / 4,679 条** —— **清掉 4,611 条**截断 raw、
**升级 68 条**为 normalized；`--apply` 后幂等复跑 0 改动 ✓。收敛后的全库：**2,652 条 normalized + 700 条 raw**（那 700 条逐个核过，**全是未截断的未知串** ✓ —— 含省略号的 raw 已归零）+ 5,892 条按口径无 key（1,281 无 venue + 4,611 截断）。默认模式（只补缺失）**一字未变** ✓
（`plan_paper(..., refresh=False)` 才是默认）。

**四、测试**（全套 **556 → 567** ✓）：`test_venue_key.py` —— 截断只走显式表（四个歧义前缀
一律 `(None, None)`、三个显式前缀各得 key、截断的 arXiv 仍归 `arXiv`、未截断的未知串仍 raw）、
显式表的守卫（键必须真实存在于 `VENUE_CANONICAL`、前缀必须真的是某条表项的开头）、
`refresh_venue_keys` 的重算/清旧键/幂等/容错；`test_normalize_venue_key.py` 两条旧断言按新口径更新。

---

## 2026-10-16（续 24）: Y-9 ③ 存量主体对齐 —— "判据就是写者本身"

`code/data_upgrade/align_citations_meta.py` 的设计要点（也是**最容易做错的地方**）：

1. **不自己拼 meta** ✗。判定"这篇要不要重写"的办法是**调写者**：
   `write_citations_meta(paper_dir, rows, dry_run=True)` —— 内容一致它返回 0、根本不会落盘，
   所以"要不要写"和"写什么"永远是同一个实现 ✓。工具只负责**取产物 → 交给写者 → 备份 + manifest**。
2. **编号不另算** ✓：产物条目自带 `index`（抓取时 `assign_indices()` 的落点，不可变），
   这里既不从列表位置推、也不重跑分配器。
3. **不许丢别人的字段** ✓：`local_filename` / `download_status` / `fail_reason` / `size_bytes` /
   `_source` / `_page_authors` / `_discovered_pdf_url` / `_reconciled_from` 都由写者的
   "非 META_FIELDS 原样带回"逻辑保住；**退役编号**（产物里没有的 index）同样原样保留。
   实测复核：3,151 / 3,151 / 3,151 / 1,154 与 17/18/15 一个没少 ✓。
4. **不引阶段 2** ✗：`-p` 的解析器 `shared/spec.py` 宿主在阶段 2（它是最早的消费者），
   阶段 1 引它就是**向后依赖**（Y-7 禁止）→ 一次性迁移工具**故意不做 `-p`**，不为了便利开关
   新加注入器。整库跑一遍只需几秒。
5. **对拍只是报告** ✓：内部调只读的 `compare_citations_meta.compare()`，缺 `paper_meta.json`
   （夹具）之类的情况**不让迁移失败**（`try/except` 记进 manifest 的 `compare.error`）。

**真实库结果**：`--apply` 改 **3 篇 / 3,167 条**（001/002/003）。样例 `#1090`：
`authors='X Li, C Ma, G Li, …'` + `venue='IEEE Transactions on …'`（旧世代，截断）
→ `authors='Li, Ximing, Chen Ma, Guozheng Li, …'` + `venue='IEEE Transactions on Knowledge &
Data Engineering 35, no. 10 (2023): 1'`（Cite 对话框修正过的全名与未截断 venue ✓）。
对拍的差异字段 `{venue_key 3302, authors 16, venue 11}` → **只剩 `venue_key` 3,293**，
且方向是 `meta='SIGIR2018' normalized` / `out=''` —— **产物侧没有 key**（旧进程写的文件，
下一次抓取会经 `refresh_venue_keys()` 补上 ✓），**不是迁移残留** ✓。幂等复跑 0 改动 ✓。
**顺带记一个 venue 词表缺口**：上面那条 venue 因写成 `Knowledge & Data Engineering`（`&` 而非
`and`）而落到 `raw`，而词表里 `IEEE Transactions on Knowledge and Data Engineering` 本该命中
`TKDE` —— 是否在匹配时折叠 `&`/`and` 留待定（改共享件影响四个消费方，不在本次范围）。
**收口**：折叠落在 `venue_match()` 开头（`_fold_ampersand()`），**只改匹配用的两个操作数** ✓ ——
`venue_key()` / `citation_venue_key()` 的返回值与 `raw` 键仍是原串 ✗。选这里而不是
`normalize_venue_text()` 的原因：后者是**文本规范化**（结果会被序列化进键），改它会让历史 `raw` 键
漂移 ✗；匹配层折叠只影响"认不认得出来" ✓。真实库 9,244 条里只有 1 条受影响（TKDE），
已 `--refresh --apply` 升级 ✓。

## 2026-10-15（续 23）: stall 的"行数"必须来自一次走完全部页面的遍历

**用户口径**：两次运行的"行数相同"必须是**访问完全部页面**得到的那份行数，中断情况下的不算。

**逐条核过的路径**（`code/citation_fetch.py`）：

- 被封锁：年份返回 0 行而探针说有 → `empty_page`；direct 首页 0 行 → `empty_first_page`。
  两者都在 `BLOCKED_TERMINATIONS` 里 → `_compute_fetch_attempt_complete()` 给 `False` ✓ 已排除。
- Ctrl+C：`save_progress(fetch_finished=False)` 之后异常上抛，`record_fetch_outcome()` 根本到不了
  （它在主循环的 `except` 之外，只有 `break`（成功）才落到那里）✓ 已排除。
- **漏网的一条**：`fetch_by_year()` 尾部 —— 当"上次留下的续跑点存在、且缓存逐年计数已等于探针"
  时（`stop_partial_resume_once_satisfied`），跑完那个续跑年份段就
  `break`（日志：`Completed resumed year segment, skipping remaining years after current year`），
  但循环后照样 `save_progress(fetch_finished=True)` → `complete_fetch_attempt = True`。
  这次遍历**没有走完计划**，其行数不该参与比较。

**做法**：新增 `PaperFetchState.visited_every_page()` 作为唯一判据 ——
`complete_fetch_attempt is True` **且**没有任何年份记录命中 `_PARTIAL_TRAVERSAL_TERMINATIONS`
（当前只有 `partial_resume_completed`）。`record_fetch_outcome()` 从"直接看标志"改成调它。
不满足时**完全不折进计数**（既不算一次、也不清零）—— 清零会让"干净—被封—干净"永远回不到 2，
在频繁被封的环境里等于永不停机。

**顺带澄清"行数"是什么**：`fetch_outcome_signature()` 取的是**整篇的行集合** —— 本次抓到的行
**加上**已覆盖年份的缓存行（`seen_total` = 逐年记录之和，跳过的年份保留其缓存计数）。
所以"按年跳过已达标年份"（`probe_match_skip` / `no_probe_data_skip`）不会把它做小；
它不是"本次翻过的页数"。这也是为什么不能用"本次 new 的行数"当判据。

**测试**：`tests/test_citation_status.py::StallRuleTests` 新增
`test_an_attempt_that_skipped_the_rest_of_its_plan_is_not_folded`；夹具加 `termination` 参数。
全套 **563 → 564** 全绿 ✓。

## Cite 对话框的 404：状态码在哪一层丢掉、又怎么捡回来（2026-10-16）

**为什么以前分不出 404 和限流**：Cite 对话框走 `nav._get_soup()` → 我们 patch 过的 `_get_page` →
scholarly 的 `_get_page`。后者对 404 的处理是"id 可能是近似的，用同一 session 再试"
（`_navigator.py:122`），试满 `_max_retries = 5` 后抛 `MaxTriesExceededException("Cannot Fetch from
Google Scholar.")` —— 与验证码页、429 抛出的是**同一个异常、同一句话**。状态码在那里就被丢掉了，
`PageVisit` 只能按异常类型猜，于是 404 也被当成"被封锁"。

**捡回来的位置**：唯一的落点是 httpx 自己。`_make_http2_session()` 现在挂
`event_hooks={'response': [_remember_response]}` —— httpx 在 `Client.send()` 里对**最终响应**
（跟随跳转之后）回调一次，正是我们要的语义。hook 把 `status_code` / `url` 写进
`SessionContext.last_response_status` / `last_response_url`；`_fetch_with_sleep_limit()` 在**每次**
请求前清零，这样"网络错误（没有响应）"不会被上一次遗留的 404 冒充。

**谁决定"404 在这里等于没有记录"**：`is_detail_style_path(url)` —— 它复用
`detail_path_delay_factor()`（"哪些 URL 是 detail 类"的唯一分类器：pub 详情页 + Cite 对话框），
所以"打折延迟"和"404 语义"两件事不会各判一次。`patched_get_page` 把它作为
`missing_record_on_404=` 传给 `PageVisit.fetch`。

**PageVisit 侧**：命中 `MISSING_RECORD_STATUSES = (404, 410)` 且调用方声明了该标志时，**第一跳**就抛
`RecordUnavailable(url, status)`，不进入 captcha/retry/cooldown 分支。语义是"服务端说这条记录不存在"
——与"你被限流了"是两回事；`RecordUnavailable` 自带 `status`，日志打 `(HTTP 404)`。
非 detail 页面（引用列表、profile）保持原行为：列表页 404 仍是异常信号，值得人去查。

**cite_format 侧**：把 `RecordUnavailable` 记成带时间戳的**否定条目**
`{'unavailable': True, 'status': 404, 'fetched_at': …}`，计入 `stats['unavailable']`（不计入
`failed`），并按 `UNAVAILABLE_RETRY_DAYS = 7` 过期。**为什么不做永久判决**：句柄是 Scholar 的，
同一作品可以有多个 cluster（实测 36 组同标题多 cluster），`cites_id` 会换代（KNOWN_ISSUES T），
我们**还没理解它组织 cluster 的全部规则**（用户 2026-10-16 的判断）—— 所以"今天没有"只买到 7 天。
过期时先 `cache.pop()` 再重试，保证重试与判决不会互相覆盖。

**坑（当场的）**：这个循环里"写否定条目"和"清过期判决"两处都 `continue`，会绕过循环底部那句
统一落盘（`if changed and cache_path: save_cite_cache(...)`）→ 第一版跑测试时"新鲜判决不再问"
失败（条目根本没写到盘上）。改成两处都调 `save_cache_now()`：判决必须能在紧随其后的 Ctrl+C 中活下来。

**测试怎么搭的**：`PageVisit` 的 4 例直接用 `SimpleNamespace` 当 ctx（`last_response_status=404`
或 429），断言"调用次数 == 1、验证码回调 0 次、日志含 `no such record`"；
`scholarly_session` 的 4 例用 `FetcherTestCase` + `nav._get_page` 桩 + 间谍 `PageVisit` 捕获
`missing_record_on_404`，并直接调用 session 的 `event_hooks['response'][0]` 验证 hook 落点
（httpx 在测试里是真的，所以 hook 确实装着）。

## 一次干净的实测：同一个 cluster 的 cites 列表会变（2026-10-16）

**动机**：验证"404 是句柄级、不是会话级"，同时换一篇引用少的论文（no=89）逐条试 Cite 对话框。

**做法**：`output/probe_cite_rows.py` 用 `output/curl.txt` 里的 cookies/headers 直接发请求（不走
scholarly 的重试/冷却），先是列表页（多页会按 45–90 s 节奏翻），再对每行 `cid` 逐个请求
`output=cite`，打印 **HTTP 状态码**（crawler 的日志看不到它）、长度、解析出的格式数、是否已缓存。

**结果**：

```
[1] list start=0  status=200  rows=3   markers=[]        （banner: "3 results ( 0.03 sec)"，无分页链接）
[2] 3 行 Cite 对话框：全部 200 + 5 种格式（且已在缓存里）
    ctl 44BcOmzPt1MJ → 404（全新 cookies 下第 4 次）    ctl XNR1XcrxA1QJ → 200 + 5
```

**这条实测的价值不在 404（已经确认过），而在列表页**：profile 说 15、盘上 16 行、现在只回 **3** 行，
且返回的 3 行**正好**是盘上唯一带 `cid` 的那 3 行。两条推论：

1. `cites=` 的结果集**不是固定对象**（我们的 16 行是历次会话的并集，其中 13 行已不在当前列表里）；
   "只有 3 行有 cid" 因此才说得通 —— 记录 `cid` 的那段时间只见过这 3 行。
2. 还没分开"cluster 被重建"与"会话/地区视图更小"：`.com` 当时 TLS 级拒绝，无法对照；便宜的判定是
   用**同一个 URL** 在浏览器里看条数（15 → 会话/地区；3 → cluster 变了）。

**附带的方法论**：探针对"列表页不健康（0 行/验证码标记）"会**直接中止** —— 否则后面的 404 就分不清
是条目坏还是会话被挑战（这次就先中止过一次，用的是旧 cookies）。


---

## 2026-10-16（续 26）：K144 —— 合成键规则前移到阶段 1（共享件）

**为什么前移**：Y-9 之后 `citations_meta.json` 的主体（含 `cites_id`）由阶段 1 写 ——
"没有真实 id 时用什么键"正是主体的判据，所以它必须跟着数据产生者走（Y-7）✓。此前它只在阶段 2，
于是阶段 1 写出来的 meta 里，id-less 行**一个身份键都没有**（实测 `083-…` 17 行全无 ✗），
后果之一是 `build_index_map()` 认不出这些行的旧编号 → 补齐时按新名字落盘 → `orphan_pdf` 从 11 涨到 125 ✗。

**搬法（照根 AGENTS.md「跨仓库共享代码」的标准动作）**：

1. 宿主＝阶段 1（`code/shared/citation_key.py`，PEP 420 命名空间包 ✓）；
2. **逐字搬**（一个字符都没改 ✗）—— 键的每个字节都写进了 `download_progress.json` 与下游产物；
3. 消费方（阶段 2）`code/utils.py` 只**再导出**（`from shared.citation_key import …`），调用点零改动 ✓；
   `_shared.py` 新增 `SHARED_CITATION_KEY_DIR = stage1_code_dir("citation_key")` 并把宿主目录追加进
   `sys.path`（与 `venue_key` 同一机制 ✓）；
4. 守卫测试：`tests/test_shared_citation_key.py`（宿主可解析 / 同一对象 / 源码级无副本 / 键字节写死）；
5. 文档：根 AGENTS 共享表 + 本仓模块表 + 阶段 2 的 AGENTS 模块表。

**搬迁的正确性怎么证**：两手 —— ① 对全库 9,244 行用新旧两份实现各算一遍键、按 `目录|index|键`
求 sha256，**两边完全相同**（`869be0bf…`）✓；② 迁移后 `align_citations_meta` 的幂等复跑为 0 ✓。

**消歧必须在整篇层级**：`synthetic_keys_for(rows, None)` 要看**同一篇的所有条目**才能给
"同标题同年同姓"的多条分配 `#doi:`/`#arxiv:`/`#url:`（`meta_entry()` 是逐条的，放那里做不到 ✗），
所以补键的落点在 `write_citations_meta()` 而不是 `meta_entry()` ✓。

## 日志 facade：为什么是它、先迁哪些、先不迁哪些（2026-10-16）

**结构**：`run_log = RunLog()`（`code/log_utils.py`）是唯一的格式出口，写 `sys.stdout` ——
也就是 `TeeStream`（终端 + run 日志文件）。**刻意不用 `logging` 的 handler 写文件**：
`sys.stdout` 已经是那份文件的一个写者，再加 FileHandler 就是第二个写者、两边互相覆盖
（这条约束在 `main()` 的注释里，之前就踩过）。`setup_logging()` 里那套 logger 保留给"真的想分级
过滤"的调用，但抓取主流程现在统一走 facade。

**级别语义**（默认 INFO）：`INFO` = 状态变化与结论；`DEBUG`（`-v`）= 每次请求/每页/每年明细；
`TRACE` 预留（还没有调用点，所以没有 CLI 开关去开它 —— 等真有解析级细节再加 `-vv`，避免加一个
没有消费者的级别）。判定 `-v` 的落点是 `setup_logging(verbose=…)`：它把 `run_log.threshold` 设为
DEBUG/INFO，所以测试里 patch `setup_logging` 或用 `run_log.set_threshold()` 都能控制。

**迁移判据**：只迁"结构性"的行 —— 阶段/步骤边界、paper 头与结论、year 结论与状态、请求与等待、
run summary；**不迁**更深的诊断块（`Direct fetch target:` / `Probe totals:` / `Cache totals:` …）。
理由：那些行已经统一在 6/8 空格缩进下、且是"一次性排查用"的长串，迁它们改动面大（`citation_fetch.py`
里 30+ 处）而信息不变 —— 留给 Step 2 逐模块做。这也让 Step 1 的 diff 可审阅。

**踩坑 1（重复的两个来源）**：URL 打两遍不是同一个地方打两次，而是**两个模块各打一次**：
`citation_fetch` 打 `URL:`（它自己拼的 year URL），`patched_get_page` 打 `Request URL:`（真正要发的
请求，还带 `(referer: …)` 与首屏说明）。保留后者：它离真正发请求最近，而且带 referer 证据。
判据：**同一个事实有两个写者时，保留离副作用最近的那个**。

**踩坑 2（缩进被写死在字符串里）**：`_format_completeness_diag()` 与
`PaperFetchState.completeness_diag()` 返回的字符串**自带两个前导空格**（`'  no cached state → missing'`）。
走 facade 时必须 `.strip()` 再传 `indent=`，否则出现 4 空格 + 2 空格的双重缩进。同类还有
`diag`（`'  direct: seen_total=…'`）。**结论：缩进属于渲染层，别写进返回值** —— 新代码不要把
前导空格烤进字符串。

**踩坑 3（测试钉住的是子串）**：14 个测试文件里有 270 处 `assertIn` 断言日志文本。facade 只在行首
加前缀，子串断言全部照旧通过 ✓；会破坏的只有两种：断言里带**行首空白**（例如 `'        URL: '`）或
断言整行相等。迁移前先 grep 目标字符串，别凭感觉改。

**归档**：`prune_run_logs(logs_dir, keep, archive_name, keep_path)` —— 按 mtime 降序保留 keep 个，
其余 `os.replace()` 到 `<logs>/old/`（同分区内是原子改名 ✓）；`keep_path`（本次 run 的日志）永远
不归档；目标已存在则跳过（幂等 ✓）；只认 `.log` 普通文件，`old/` 自己不会被误算 ✓。
首次执行把 87 → 30（57 个进 `old/`）。


## 2026-10-16（续 27）：year 推断为什么要"真实 probe"（K78 收口）

`_infer_strategy_and_summary()` 的推断顺序：`fetch_strategy` → `_has_year_probe()` → `direct_fetch_diagnostics`
→ 都没有就 `(None, None)`。**判据只有两个字段**：`year_records[*].histogram_count > 0`、
`year_fetch_diagnostics.histogram_total > 0`。

**为什么不能更宽**：direct 模式的快照也带一份 year 诊断（由缓存反推、计数全 0 ✓），
"有 year 诊断就算 year"于是把 direct 快照读成年模式，而 year 的完成判据是
`seen ≥ histogram_total` —— `histogram_total = 0` 时**恒真** ✗（K78 的机理）。

**为什么不加 `probed_year_counts`**：`PaperFetchState.from_dict()` 的归一化只保留
`histogram_total / seen_total / dedup_count / cached_* / scholar_*` 这几个键 ✗ —— 拿被丢掉的键当判据
是死代码。**先写判据再写测试**，测试当场把它抓出来了（保留为一条"只用真实存在的字段"的教训 ✓）。

## 日志收口：205 处 print 全部迁到 run_log（2026-10-19）

**背景**：`365e67f` 引入了 `run_log`（一个行形状 + 级别 + 模块标签 + 保留策略），但只替换了
一小半 —— 实测最新一次 run 的 423 行里 **187 行新式 / 227 行旧 print**，旧式行的行首缩进有
**9 种宽度**（0/2/4/5/6/7/8/10/12/20）。于是"日志变统一"实际变成了"两套并存"。

**这次做完的**（用户 2026-10-19「感觉日志越来越复杂了」→ 选 A：做完迁移）：

- 逐模块替换：`scholarly_session` / `citation_fetch` / `scholar_citation` / `author_fetcher` /
  `profile_io` / `venue_detail` / `cite_format` / `page_visit` / `common` / `output_state`。
  现在 `code/` 下**只剩 `interactive.py` 写 `print()`**（交互提示，不是日志）与 `RunLog.write`
  自己那一个 `print()`。
- `print_fn` 接缝保留（测试靠它收集输出），但默认值换成经 `run_log` 输出的适配器：
  `venue_detail._log_venue_line` / `cite_format._log_cite_line`（DEBUG，逐条明细）、
  `profile_io._log_output_line`（INFO）、`author_fetcher.save_profile` 用
  `line_logger(INFO, "output")`（`log_utils.line_logger()` 是新加的通用适配器）。
- **顺手补齐的信息**：上一版把 `Pagination (page N)` / `Page items: N` 降到 DEBUG 后，默认
  级别下"抓到哪一年、第几页"看不见了（用户 2026-10-19 指出）。现在每页一行 INFO：
  `year 2025 · page 3 · 10 items`（direct 模式无年份）。判据在
  `citation_page_progress()` / `citation_page_module()`，页码取 URL 的 `start=`、年份取 `as_ylo=`。

**级别的判定口径**（这次统一后）：INFO = 状态变化与结论（阶段、计划、每页、每年结论、论文结论、
保存、汇总、警告）；DEBUG（`-v`）= 每次请求的 URL、等待秒数、重试、逐条标题、探针/缓存计数。
所以"想确认为什么慢/卡在哪"用 `-v`，"看进度"看默认级别就够。

**测试侧的一个坑**：`setup_logging(verbose=False)` 会把 `run_log` 阈值改回 INFO，而很多测试
断言的是请求/页级明细行 → 阈值必须**每个测试自己声明**。加了 `tests/conftest.py::RunLogDebugCase`
（setUp 设 DEBUG、cleanup 还原 INFO），`FetcherTestCase` 与 `test_page_visit.PageVisitTests`
继承了它；`test_log_utils` 的 `setup_logging` 用例改成"恢复进来时的阈值"而不是硬写 INFO
（否则它一跑，后面的模块就悄悄失去明细行）。

**教训**：中途发现 `code/citation_fetch.py` 的迁移被**外部改写回原样**（mtime 变了、27 处 print
回来了，git status 里它也不在改动列表）。所以这次改完立刻跑测试 + 立刻提交，不再让长时间
未提交的改动悬在工作区里。


## 2026-10-19（续 28）：`_merge_cite_into()` —— 合并只认两个键，为什么

1. **只认 `cite` 与 `cid`**：它们正是"逐页那一步"的产物（其余字段来自列表页、由抓取自身产生）。
   多合并一个字段就多一处"两个写者"的风险 ✗。
2. **`venue_key*` 必须排除**：派生字段，`_save_output` 会按合并后的行重算 ✓；在这里抄会把
   旧一代的值写回去 ✗（K138 的教训）。
3. **不降级的判据是"格式数"**：`cite` 的 5 种格式里 Chicago 给全名+未截断 venue、Vancouver 给卷期页，
   少一种就意味着信息更少 ✓。新的为空/更少时**绝不清空** ✓（与 `cached rows` 的保守方向一致）。
4. **索引只建一次**（`cached_by_key`）：一页最多 10 行、年份桶最多几千行，逐行线性扫会变成 O(n·m)；
   按 `_citation_identity_keys()` 建 map 后每行 O(1) ✓。


## 2026-10-19（续 29）：为什么重置长休只写"重排窗口"这一句

`next_break_at = total_page_count + randint(EVERY_MIN, EVERY_MAX)` —— 与长休真正结束时那一行
**一字不差** ✓。三种写法对比：

| 写法 | 问题 |
|---|---|
| `next_break_at = total_page_count` | 下一页立刻再次触发（阈值已到）✗ |
| `next_break_at += EVERY` | 会把"历史已欠的页数"一起补上，窗口漂移不可预期 ✗ |
| **`= total_page_count + EVERY`** | 等价于"刚长休完"，语义唯一、可测 ✓ |

另：**不动** `next_refresh_at` —— 会话刷新不睡、只换 session，而且刚注入的 cookies 正要用 ✓。

## 同一作品换号后的 meta 合并（K152，2026-10-19）

`write_citations_meta()` 的旧行合并只按 `index`：
```python
fresh = {int(e["index"]) for e in entries}
for index, old_entry in existing_by_index.items():
    if index not in fresh:
        entries.append(old_entry)      # 旧号一律当退役保留
```
编号不可变的前提在真实库里**不总成立**：阶段 1 的 `assign_indices()` 会给同一 `cites_id` 分配新号
（实测 `1388→1434`、`1421→1435`），于是同一作品两行：新行是产物里的活行、旧行带着阶段 2 的
`local_filename`/`fail_reason`。`meta 行数 − 唯一 cites_id` 因此比跨论文重复多 2。

修法：先建 `fresh_by_cid`（`cites_id → 新行`）；对"旧号不在 fresh 里"的行：
- `cites_id` 在 `fresh_by_cid` 里 → 把 `META_FIELDS` **之外**的字段搬给新行（阶段 2 的状态不丢），
  **不**把旧行 append；
- `cites_id` 不在 → 真退役，照旧保留。

存量工具 `dedupe_meta_rows` 用同一条判据，但活行由**抓取产物**的 `pub.no → index` 决定（比"字段多/编号大"
可靠）；产物里没有该篇时退回"字段最多、编号最大"的行。写回用 `indent=1` 与写者一致，逐篇备份 +
manifest，幂等。

**别顺手跑 align**：`align_citations_meta --apply` 会用产物重写那 1 篇 / 784 行，而其中 1 条 `differ`
是 meta 侧保留的 Cite 对话框全名/未截断 venue（"永不降级"的正常结果）—— 写者不保证对 `authors`/`venue`
字符串不降级，跑了会退回去 ✗。


## 2026-10-19（续 30）：为什么用"连续 3 次"而不是"偏移没前进"

判"偏移不再可信"的候选判据：

| 判据 | 问题 |
|---|---|
| 偏移没前进（这次没抓到新东西） | 一次空页/被挡就会误判 ✗（那本来就是"不该算数"的情况） |
| 年份连续 N 次没收全（**采用**） | 与 `STALL_AFTER_ATTEMPTS` 同口径（"连续几次结果一样 → 重试没用"）✓；且只有**真的**短才计数（`live_count is not None and bucket < live`）✓，没有探测数据的年份不参与 ✓ |
| 直接永远从 0 扫 | 正确性最高，但每次运行都重翻整年的页 ✗（用户 2026-10-19 确认代价后选了 C） |

**为什么把计数器放诊断里**：它本来就是"这一年的抓取事实"的一部分 ✓，随 `year_fetch_diagnostics` 一起
持久化/读回（`normalize_year_fetch_diagnostics` 重建条目时必须带上它 ✗ 否则计数器在落盘往返后丢失 ✗）；
放新字段又要动 `output_state` 的 schema/归一化/快照测试 ✗，不值。


## 2026-10-19（续 31）：为什么判死标记必须写进两条路径

同一份"年诊断"有**两个写者路径**：

1. **运行期**：`year_ctx.year_fetch_diagnostics[year]` = 本次抓取的事实（含 stalled/短路计数）✓；
2. **落盘**：`build_year_records()` 会用 `_build_year_fetch_diagnostics(...)` **逐条重建** ✗ ——
   旧实现只从 `existing` 取 `dedup_count` / `termination_reason`，其余字段一律丢弃 ✗。

所以只在运行期设 `stalled` 是**无效的** ✗：保存后读回就没有了，论文照旧 partial、照旧每 3 次重扫 ✗。
守卫用**源码级断言**（`existing.get('stalled', False)` 必须出现在 `citation_fetch` 源码里）盯住这条，
因为它是"跨函数的数据流"、没有自然断点 ✗。

**另一处必须一起改**：`year_records_gap()` 里原本**内联**算 `histogram_count - seen_total` ✗，
与 `year_record_gap()` 判据不一致 ✗ → 已改为调用后者 ✓（单一判据）。

## 2026-10-19 阶段性落盘（handoff checkpoint）

- **为什么不是只写 per-paper meta**：阶段 2 的输入契约是 `paper_citations.json`（`papers[].pub/citations`），
  只有目录里的 meta 不够；而改阶段 2 去读目录/加 pending 协议被用户否掉（"阶段 2 不需要改动"）。
  所以 checkpoint 写成**完整 schema 的 partial 产物**：`papers` 始终是全部论文，未处理论文沿用上一版
  引文（首次运行为空），阶段 2 的启动校验无需任何新参数即可通过。
- **写点**：`run()` 置 `_checkpoint_enabled=True`；`_run_main_loop()` 在**下一篇开始前**落盘上一篇
  （不在每个 `continue` 分支里重复写），循环结束后统一补最后一篇。每篇只写自己的 meta/cite；
  partial 整体重写（用户明确要求每篇落盘；本机 output，6 MB 级）。
- **index 一致性**：per-paper checkpoint 也走 `assign_entry_indices([entry], previous_by_title)`；
  与最终 `_save_output` 同一判据，编号不会因"先写 partial"而漂移。
- **测试隔离**：`_checkpoint_enabled` 默认 False；`tests/conftest.py` 把 `partial_json` 指到 scratch。
  早期版本在 `_save_output()` 里 `if not enabled: return`，会跳过 Excel/summary —— 已改为只跳过
  checkpoint 块（`test_output` 的 Excel 失败用例因此恢复）。
- **当前运行不受影响**：12:28 启动的进程加载的是旧代码，不会 checkout；本次改动只在**下一次**阶段 1 运行生效。

## 2026-10-19 深夜：一份"年诊断"其实有**三个**写者（第三个把判死字段吃掉了）

上一节（续 31）只盯住了两个写者：运行期的 `year_ctx.year_fetch_diagnostics` 与落盘的
`build_year_records()`。真实数据上 review 时发现第三个：`PaperFetchState.to_dict()` 把
`year_records` 交给 `_normalize_year_records()` 重建，而那个函数**只保留 6 个计数字段**
（year / histogram_count / cached_total / seen_total / dedup_count / termination_reason）。

- **后果**：K151 续 31 的"重扫一遍结果没变 → 该年判死"在**跨 run** 时永远不生效。
  `citation_fetch` 每轮从 `year_fetch_diagnostics` 读 `prev_short_attempts`（来自持久化的
  year_records），读到的永远是 0 → `_resume_start_after_short_attempts()` 不触发重扫 →
  `rescanned_from_zero` 恒 False → `_stall_now` 恒 False。实测 2021 年那条记录
  （`histogram=222, cached=220, seen=220, short_page_stop`）里根本没有 `short_attempts` 字段。
- **判据**：`stalled` / `stalled_probe` 是 `year_record_gap()` / `year_record_effective_histogram()`
  的输入（判死年份 gap 记 0）。丢了它们，这种年份只能靠**论文级** stall 兜底。
- **修法**：`_record()` 工厂函数带上三个字段（两个分支共用，顺带消掉重复）。
- **第二个缺陷**：输出级去重 `_dedup_citations_for_output()` 删的是 `citations` 里的行，
  逐年记录是抓取快照、不跟着改 —— 实测文件 1,377 行、逐年 `cached_total` 合计 1,379 行
  （2026 记 71、实际 69），某一年看起来比磁盘"满"一条，日志里看不出来。
  修法是 `resync_year_record_counts(year_records, citations)`：**只改 `cached_total`**（= 该年实际
  行数），差额进 `dedup_count`，`seen_total` 保持抓取时的事实 —— 所以完整性判据与 stall 签名都不动，
  不会凭空造出新短年。放在 `_save_output` 的 `_build_entry` 里（去重之后、序列化之前）。
- **阈值改 1 的取舍**（用户定）：`record_fetch_outcome()` 只在"走完每一页"的尝试后计数，所以
  一次性判死的风险面是"某年因短页/丢页而早停"；这类情况不再有第二遍兜底，靠
  `scholar_changed` 或 `--fetch-mode force` 恢复。日志里阈值为 1 时改用
  "a full walk came back short of Scholar's own count"，不再输出 "1 full walks"。
- **测试口径**：`test_output_state` / `test_citation_status` 里三例要验证的是"重复才算数"，
  改成显式 `is_stalled(stall_after_attempts=2)`；默认值另有一例专测（一遍即判死）。

## Cite 统计为什么先"预算"再打印（2026-10-19）

保存时的兜底段（`_enrich_cite_formats`）遍历全库 9,000+ 条，但绝大多数行没有 cid、或已缓存、
或缓存的 404 否证还没过期 —— 真正会改动的常常只有个位数。旧版**无条件**打段标题
`── Fetching citation formats (…; --no-cite-formats skips this) ──`，于是"什么都没做"的一段
也像"又要抓一遍"（用户 2026-10-19 追问）。

处置：`_cite_work(citations, cache_path)` 用与 `enrich_citations_with_cite_formats()` 同一套判据
（`normalize_cid` / `citation_needs_cite_dialog` / `unavailable_verdict_is_fresh` / 缓存里有没有 `cite`）
**只算不减**，0 → 不打段、整段静默（留一句 DEBUG）；N → 段标题带上 N。这一遍自己的明细
（`resolved/fetched/cached/failed/…`）降为 DEBUG 的 `cite pass:`，INFO 只留一条结论 ——
既满足"一个事实一行"，也让"这一轮到底下载了多少 cite"有个稳定的一行答案。

**并发教训**：这次同时有另一组改动（checkpoint / baseline / stall）在同一个
`code/scholar_citation.py` 里进行，工作区一度同时有双方的未提交改动。收尾时**按 hunk 摘自己的**
（用 `git apply --cached` 只放我的 hunk，再 `git diff --cached` 复核没有对方的符号），
避免把别人的在飞工作卷进自己的提交；对方那部分仍留在工作区由他们自己提交。

## 2026-10-19 深夜（续）：为什么"重定向到 /sorry"要单独判

Google 对被打的请求不是直接回 429，而是 `302 → www.google.com/sorry/index`，**由那个中间页决定**
最后回什么。实测那次中间页回了 429，所以状态码救了命；但它也常回 **200**（就是 CAPTCHA 页本身）。

- 回 200 时旧行为：`scholarly` 的 `_get_soup` 拿到一个没有 `gs_r` 结果的页面 → `page_size` 为 0 →
  `record_zero_row_citation_page()` 只打一条 WARN（`markers=captcha` 之类），然后按 `empty_page`
  收尾。于是整轮按 45–90s 的节奏继续翻下一页/下一年，**永远不会提示换 cookie**，而整条出口其实
  已经被标记。详情页（Cite 对话框、出版详情页）更糟：会被当成"没有这个记录"。
- 判据：响应最终 URL 落在 `google.com` 的 `/sorry` 下（`block_redirect_target()` 只认这个形状；
  consent / 其它 google 页面不认，避免误伤）。
- 抛出点：`patched_get_page` 里包住 `original_get_page` 的闭包 —— 那是唯一"请求刚回来、soup 还没
  被解析"的时刻；抛 `ScholarBlockedRedirect` 之后由 `PageVisit` 按普通 block 处理（交互模式弹
  cookie，无人值守走重试/冷却/换代理）。
- **为什么不在 hook 里抛**：httpx 的 response event hook 只是观察者，抛异常会打断 httpx 自己的
  重定向处理；而且 hook 里拿不到"这次请求的结束"这个时点。
- **令牌**：`/sorry/index?continue=…&q=EgSM…` 的 `q` 是每次挑战现铸的，日志里只留
  `https://www.google.com/sorry/index` —— 判据和日志都不需要 query。
- **每请求前清空**：`block_redirect_url` 与 `last_response_status` 一样是"这次请求"的状态；
  不清空的话，上一页的 `/sorry` 会把下一页（成功）也判成 block。

## 2026-10-19 深夜（续）：第三方 logger 为什么必须压掉

`setup_logging()` 的 root handler 写 **stderr**，而 run log 是 **stdout** 上的 `TeeStream`：
所以 `httpx`（每请求一条 INFO，重定向时按跳各一条）与 `scholarly`（`Getting <url>`）的行
**只出现在终端、从不进日志文件** —— 事后 grep 归档日志会看不到这些请求。实测今天 6 个
`output/logs/*.log` 里 `HTTP Request:` 的条数是 **0**（用户贴的两行来自终端）。

形状也不同：它们是 `21:52:04 [INFO] HTTP Request: …`（`LOG_FORMAT_CONSOLE` 的括号格式），
与 `run_log` 的 `21:52:04 INFO  http  …` 并存 —— 一次请求在屏幕上出现两遍、两份格式。

压到 WARNING（`-v` 给回 DEBUG）同时解决三件事：重复、URL 泄漏（含 sorry 的 `q=` 令牌）、
"同一事实两个出口"。`httpx` 真正的错误（WARNING/ERROR）仍然照常显示。

## 2026-10-19 深夜（续）：一套 hermetic 测试为什么能"整套红、单跑绿"

`tests/conftest.py` 靠 `sys.modules.setdefault` 装 `scholarly` / `openpyxl` 桩 ——
**setdefault 只有在真包还没被 import 时才生效**。所以它的约束是"先于任何 `code.*` 被 import"，
而这条约束以前只写在 docstring 里，没人守。

- 违反它的是 `tests/test_checkpoint_handoff.py`：它在文件头直接 `import code.scholar_citation`，
  而它字母序排在所有 `from tests.conftest import …` 的模块**之前**。
- 后果（实测，2026-10-19）：真 `scholarly` 赢了 `sys.modules` →
  * `code.scholarly_session.scholarly` 绑的是真单例；`FetcherTestCase.setUp` 写的
    `scholarly_mod.scholarly._Scholarly__nav = _DummyNav()` 落在**没人读**的 SimpleNamespace 上，
    于是"延时 / referer / 状态码 / 客户端关闭 / patch 自检"这批用例全部在不该有的真实 Navigator 上跑；
  * 真 `openpyxl` 赢了 → `save_profile_xlsx` 返回真 Workbook，测试断言的 `.sheets` 不存在；
  * 真 scholarly 还让 `_patch_scholarly()` 建出真 httpx 客户端，部分用例**真的走代理发请求** →
    整套 500 秒、失败数随网络抖动（同一份代码两次跑可以是 24 F / 10 E 或 27 F / 11 E）。
- 判据：**同一批用例"单模块跑绿、整套跑红"，先怀疑 import 顺序，而不是业务代码**。
- 修法两层：① 违反者补 `import tests.conftest`（根因）；② conftest 装完桩后检查
  `code.scholarly_session` 是否已被真包绑过，是就 `RuntimeError` 并指名模块 —— 以后谁再犯是
  **一条明确的错**，而不是 30 条互不相关的失败。这样"测试是 hermetic 的"才真的成立。

## 2026-10-19 深夜（续）：两个阈值，屏幕与文件各取所需

`run_log` 原来只有一个阈值，而 stdout 被 `TeeStream` 镜像进日志文件 —— 于是"屏幕"和"文件"永远
是同一份。用户要的是"屏幕简洁 / 文件全量"，那就必须让两个 sink 有自己的级别：

- `threshold` = 屏幕；`file_threshold` = 文件（默认 DEBUG，即"全部"）。
- **一行只写一次**：能上屏幕的行走 `print()`，由 `TeeStream` 顺手写文件；上不了屏幕但够文件级别的行，
  由 `RunLog` **直接写**文件。若两边都写就会重复，所以 `write()` 里是 if/elif。
- 没挂文件时（单元测试）行为与旧版完全一致：屏幕就是唯一出口，`set_threshold(DEBUG)` 仍是"全都看得见"。
- **分级原则**：INFO 只放"结论/状态变化"——每篇一行、阶段标题、计划、profile、output、summary、WARN+；
  "过程明细"一律 DEBUG——**每页**、**每次等待**、**每个年份**的数与对比。
  判断标准：这条线在一个 200 篇的 run 里会出现几次？> 100 次的一律 DEBUG。
- **屏幕上的心跳**：`waiting …` 降到 DEBUG 后，屏幕靠 `Mandatory break after N pages (x.x min)
  [elapsed …]` 保持"活着"的感觉 —— 它天然每 8–12 页一次（约 5 分钟），而且带进度计数。
  这也是为什么没有再加"限流心跳"之类的新机制。

## 2026-10-19 深夜（续）：一个计数器两个含义 —— "页" 还是 "请求"

`total_page_count` 从早期就有两个用途：

1. "这一次 run/这一批 cookie 已经发了多少请求"（第一次请求免等待、cookie 注入后免等待、
   心跳里的 `N pages (M this curl)`）；
2. "该不该长休了"（`>= next_break_at`，窗口 8–12）。

在 Cite 对话框**逐页**抓取（`_install_page_cite_hook`）之后，这两者不再等价：抓一个引用列表页会
顺带发 0–10 次对话框请求，`total_page_count` 于是一页涨 10 多。判据仍然是"每 8–12"，但它的单位
变成了请求 → 长休在**每个引用页**都触发（实测 89 页 / 53 次长休，每次 3–6 分钟）。

修法是把"页"这个含义单独拿出来：`citation_page_count` 只在 `patched_load_url`（真正的引用列表页）
里 +1，长休与会话刷新都用它；`total_page_count` 保留给"请求数"的用途（免等待判据、心跳里的人看的
那一栏）。两处日志顺手改成 `89 pages / 812 requests`，避免再把请求数叫页数 —— 用户这次正是被这个
标签骗了。

教训：**当一个计数器同时被"显示"和"判据"使用，先问它的单位是什么**；单位被另一个特性（这里：
逐页 Cite 对话框）改变时，判据会静默地按错误单位工作，而日志看起来一切正常。

## 2026-10-20：日志的"这一行说的是谁"

屏幕变简洁之后暴露了一个一直存在的诊断问题：**进度行不带主语**。一篇论文要抓 30 分钟，
这期间的所有行（`waiting …`、`Mandatory break …`、`Year N status`）都只讲计数器，不讲论文；
只有每篇开头那一行 `[N/241] <title>` 有标题，而它离当前行可能有几百行。

做法：`_current_paper_label`（进抓取分支时写 `[idx/total] <title[:40]>`）+ `_wait_status()` 前置。
之所以放在 `_wait_status()`：它是 `waiting`（scholarly_session 的等待）与 `Mandatory break`
（同一处）以及 `page_visit` 的重试/冷却行共用的唯一状态串构造点 —— 改一处，四条路径都带上主语。

顺带修了长休行的方括号嵌套（`wait_str` 现在以 `[4/241]` 开头，外面再套一层就成了 `[[4/241] …]`）。

## 2026-10-20（续）：把"主语"放进日志层，而不是散在各条消息里

上一版把论文名塞进 `_wait_status()`（心跳、长休共用）和两处 `Done:` —— 但那解决不了年份行、逐页行
（它们不经过 `_wait_status`）。正确的位置是**日志层**：`RunLog.set_paper(label)` 一个上下文，
`_format()` 里统一前缀，调用方只需要在"进入抓取分支 / 下一篇开始"两处设/清。

- 只给**抓取中的**论文设上下文：缓存/跳过/停滞那些论文的结论行本来就有标题，再前缀一次是重复。
- `clear_paper()` 放在循环头（上一篇结束）与循环尾（防 summary 被污染）两处；
  测试侧也在 `RunLogDebugCase.setUp` 清一次，因为 `run_log` 是进程级单例。
- 代价：日志文件里每行多 ~40 字符；换来的是"任何一行都能回答在抓哪一篇"。
- 注意：不要在业务消息里再手写一遍标签（`_wait_status` / `Done` 里原来那两处已删掉），否则会出现
  `[4/241] … · [4/241] … · …`。

## 2026-10-20（续）：日志上下文是两层的（论文 → 施引条目）

`RunLog` 现在有两个上下文：

- `paper_label`：`[4/241] A wolf in sheep's clothing` —— 抓这篇的引用列表期间一直有效；
- `entry_label`：`HSM_htxRbXcJ "Bi-directional NMT with …"` —— **逐条**请求（Cite 对话框）期间有效。

`_format()` 取 `entry_label or paper_label`：逐条优先，清掉后自动回落到论文。这样每条线的"主语"
永远是**此刻真正在处理的对象**——翻页时是"哪篇论文的第几页"，抓对话框时是"哪一条施引论文"。

几个坑：

- `clear_entry()` 必须放在 `finally` 里：请求抛 `RecordUnavailable`/别的异常时也要清，否则下一条没有对话框
  的行会被冠上一条的名字。
- 清在**请求外层**之后、判词之前：404 那条判词本身已经带 `[7/10] cid "title"`，再叠一层就会重复。
- 不要在 `cite_format` 的消息里再手写标题（它已经写在判词里了）。

## 2026-10-20（续）：噪声的度量是"重复次数/信息量"

第一版把被引论文当行首上下文（`[4/241] A wolf… · …`），一跑就是几百行同一个前缀 —— 用户立刻叫停。
原因很简单：**被引论文在一整篇里是常量**，逐行重复的边际信息为零；而**施引条目每条都在变**，
所以它值得出现在行首。现在的取舍：

- 行首上下文 = 施引条目（`cid "标题"`），只在 Cite 对话框请求期间存在，请求一结束就清；
- 被引论文 = 每篇开头那行 `[N/241] <title>`，出现一次；
- 其余行（年份、逐页、等待、长休）无前缀 —— 它们谈的是"这篇论文的进度"，主语从上下文可得。

一个通用判据：**要往每行加的东西，必须逐行变化**；不变的量应该出现在"块的开头"而不是每一行。

## 2026-10-20 去重日志重复的根因

- 旧代码：`_checkpoint_paper()` 对当前论文的局部副本去重（打日志），但没有把结果写回 `results`；
  随后 `_write_partial_product()` 为**完整快照**又对所有 `results` 去重，于是当前论文第二次打印；
  其它 cached 论文（Deep matrix）也在此时被去重/打印。
- 新代码：`_store_result()` 是唯一入口，去重后的列表**写回 results**；后续 checkpoint/partial/baseline
  只消费，不再调用 `_dedup`。`_save_output()` 的 `_build_entry()` 保留兜底，但正常路径零改动。
- 语义不变：只合并真实 `cites_id` 相同（或 id-less 时 title+venue/title+authors 完全相等）的行；
  同标题不同 cluster 仍保留（K123）；`seen_total` 仍是抓取事实，不因输出折叠而改变。

## 2026-10-20 论文顺序变化日志

- `no` 是派生值，不能拿旧 `no` 当匹配键；`paper_order_changes()` 用 **URL 优先、标题归一化兜底**
  匹配前后两版 profile 的同一篇论文，再比较 `no`。
- 日志在**目录维护之前**打印（此时 old -> new 还是计划，随后 `run_papers_maintenance` 落实）；
  若 `renumber_mode` 不是 `apply`，明确告警，避免“日志说变了、目录没变”的误解。
- 只读、纯函数 `paper_order_changes()` 便于单测；日志函数只负责格式。

## 2026-10-20（续）：级别调整的最终口径

同一天里这条线来回改了三次（INFO → DEBUG → INFO），最终口径是**按"是否属于进度"分类**，
而不是按"屏幕还是文件"：

- **INFO（进度）**：探针/缓存/上下文的汇总、每年的 skip/fetching/status/done、年份对比与汇总、
  逐页行、`Request URL`、`waiting …`（含重试等待）。
- **DEBUG（明细）**：每条引用的 `[n] <title>`、`Progress saved`、`[dedup] Skipping`、
  首屏免等待、`Error fetching …`（重试原因）、`Fallback year summary`。

判断依据是用户的实际用法：**他盯控制台看进度**（哪一年、第几页、还要等多久），所以这些必须是 INFO；
日志文件的阈值是 DEBUG，所以明细仍然一行不少。教训：级别不要按"我现在觉得吵不吵"来调，
而要按"这条线是给谁的、他多久看一次"来定。

## 2026-10-20（续）：同一条信息，一次请求里只准出现一次

三次调整排成一条线：①被引论文逐行前缀（几百行）→ ②改成施引条目逐行前缀（一次请求 2 行、
外加 URL 里已有 cid）→ ③**名字只在 `Request URL` 行尾出现一次**。

最终形状：

```
DEBUG http   Request URL: https://scholar.google.com/scholar?q=info:-esqM_DcmHoJ:…&output=cite&hl=en · "SurfDesign: Effective Protein Design on Molecular"
DEBUG http   waiting 6s · elapsed 30m57s, 13 new citations, 8 pages / 77 requests (7 this curl), 2 captcha solves
```

实现要点：`RunLog.entry_label` 保留（它是 `cite_format` 与 session 层之间唯一的通道 ——
`get_soup` 只是个闭包，拿不到 ctx），但 `_format()` 不读它，由 `patched_get_page` 拼到 URL 行尾。
标签**只有标题**，因为 cid 已在 URL 的 `q=info:<cid>` 里。

判据（写给以后）：**一次请求 = 一个主语，名字出现一次**；重复的信息不是"更详细"，是噪声。

## 2026-10-20（续）：一个记录级 403 被误当成会话被封，导致"粘贴 cookies"死循环

现场（`…_120525.log`）：

```
13:39:26  dialog Mh9j_2vBnc0J  → 正常
13:39:37  dialog 4eNaPXfk8DgJ  → 正常
13:39:47  dialog PN0gWAon6FMJ  → 请求
13:39:55  WARN Blocked … (HTTP 429)   → 提示粘贴 cURL
15:07:16  注入 20 cookies（Edge v154 指纹）
15:07:21  WARN Blocked … (HTTP 403)   → 又提示
15:14:53  再注入
15:14:57  WARN Blocked … (HTTP 403)   → 又提示 …
```

判断依据不是猜的：**同一会话、同一分钟**里相邻的两个对话框都正常返回，说明会话可用，
被拒的是那一条记录（Scholar 对某些 cluster 句柄的 `output=cite` 就是不给，404 是同一族答案，
403/429 是另一种答案）。

规则写成：`PageVisit` 里 `missing_record_on_404=True`（一次性详情页）**且本次调用已经成功注入过一次
cookies** 且仍然失败（有 HTTP 状态）→ `RecordUnavailable`。放在"注入之后"是刻意的：
注入之前看到 429/403 仍可能是限流，走提示是对的；注入之后还拒，再问人只会让人反复粘贴。

代价（写在这里以免以后误以为是回归）：若真的是整会话被封，会把当前这条记录记成"7 天后重试"，
而下一次普通请求仍会触发提示 —— 也就是说误判的代价是"少一条记录的引用格式，7 天后自动补"，
比把操作者困在提示里更可接受。

## 2026-10-20（续）："已保存"这句话为什么必须由代码里的证据说

现场：15:26 第一次 Ctrl+C 进入保存阶段，15:38 又被打断在写 JSON 之前；`__main__` 的兜底文案
却说"Progress has been saved to cache"，而且那行是在 `main()` 的 `finally` **关闭日志文件之后**
才打印的 —— 于是日志文件里既没有它，磁盘上也没有它承诺的东西。

三条改动对应三个事实：

1. **顺序**：`_save_output` 里最长的步骤是 Cite 对话框（数千条请求），旧版把它放在写 JSON **之前**，
   于是"最容易被 Ctrl+C 打断的一段"决定了"已经抓到的引用要不要丢"。现在先写产物（几秒），
   对话框跑完再重写一次；被打断时产物是"没有本轮新对话框"的版本，引用一条不少。
2. **证据**：`_save_stage` 记录 `json → partial → xlsx → done`，中断报告直接读磁盘 mtime 与
   partial 的 `completed_papers`。文案不再断言"已保存"，而是列出"哪个文件、几点、几篇"。
3. **续跑**：只读正式产物时，"被打断的那一轮"等于白抓（下次重抓）。`_resume_product_path()`
   取 mtime 较新的那份，四处在读（`_paper_states`、索引、`has_cite_format_work`、checkpoint），
   写仍然只有一处（`write_product`），所以不会出现两份真相。

## 2026-10-20（续）：为什么是"提醒锁"而不是"硬锁"

阶段 1 每轮开头按最新排名改目录名，阶段 2 拼路径时只认输入快照（`paper_dir_for()`），写盘前
`makedirs` —— 同时跑就会把旧名字目录**重建**出来。用户选择：一把**提醒**性质的互斥锁。

- 锁文件 `<papers 根>/.stage2.lock`，由**阶段 2** 写（真正在用树的一方），阶段 1 只读。
  反向（阶段 1 写、阶段 2 读）不做：阶段 1 的维护只在启动后几秒，风险小；只加一把锁最省事。
- 判据分两种：同主机看 `pid`（`os.kill(pid, 0)`，`PermissionError` 也算活）；跨主机（SSHFS）
  看不到 pid，退回**文件年龄**（24h）。陈旧锁直接覆盖，绝不挡路。
- 阶段 1 看到活锁 → `mode` 降级为 `dry-run`，`result["blocked_by"]` 记录描述串，日志给出两条提示
  （等阶段 2 结束 / 用 `force`）。`force` 模式照改，并在 `result["forced_past"]` 里记一笔。
- 共享件的硬约束：**只用标准库**。阶段 2 的 `sys.path` 里 `code` 指向它自己的包，共享件一旦
  `import code.common` 就会拿到错的模块（这也是 `papers_layout.py` / `citation_key.py` 的同一条规矩）。

## 2026-10-20（续）：`min(cache years)` 是年份计划的唯一外生输入 —— 所以脏数据很贵

paper 2 的缓存里有三条年份离谱的引文（1907 / 2050 / 2090，各 1 条），而计划起点是
`min(probe_start, min(cache))`。于是"一条 1907 的脏数据"= 109 个年份 × 一次请求 ≈ 2.5 小时。

判据改成：**放宽只认探针覆盖到的年份**（`[min(hist), max(hist)]`）。理由不是"脏数据不该存在"，
而是"不在直方图里的年份 probe=0，抓它不可能有任何新行" —— 这是从数据推出的结论，不是拍脑袋的阈值。
范围外的年份不再静默：`out_of_range_cache_years()` 会数出来并 WARN，于是"缓存里有 1907"这件事
从"计划变成 120 年"变成"一行警告"。

顺带记下：`_normalize_year_count_map` 的键是 int，脏值（`'?'`、空）本来就被丢掉了，能混进来的
只有"解析成数字但离谱"的年份 —— 这类值来自列表页 `year` 字段的脏数据，属于抓取侧质量问题，
本轮只把它暴露出来（WARN），不做改写（引用条目本身是历史数据）。

## 2026-10-20（续）：标题自带引号时，Chicago 的收尾引号必须取最后一个

Chicago 给的是 `作者. "标题." venue. 年份.` —— 标题被**最外层**那对引号包着，而标题内部完全
可能自带引号（弯引号 `“…”`、直引号 `" fine"`、被转义的 `\"`）。旧正则
`[“"]([^”"]+)[”"]` 取的是**第一个**收尾引号，于是第一个内嵌引号处就截断：`title` 只剩前半截，
后半截落进 `venue`；`apply_chicago_correction()` 又把它当"权威修正"写回条目
（`cite.corrected` 留审计），所以它是**持续**的（缓存命中也执行一次）。

为什么这条 bug 表现为阶段 2 的"缺引用"：`citations_meta.json` 的主体按条目写，而阶段 2 判
"缺条目"用的是**归一化标题**（键会换代，标题被认为更稳）。标题一变，输入里那条就在 meta 里
找不到同标题的行 —— 行其实在（同 `cites_id`、同 `url`、PDF 也在），只是标题不对。
所以"请重抓本篇"对这类情形是错的建议：重抓时身份字段从缓存带过来，截断会原样再来一遍
（实测今天那轮重抓 paper 2 之后仍是截断版）。

修法：收尾引号取**最后一个**（`[“"](?P<title>.+)[”"]`）。边界是"Chicago 的标题永远是被最外层
引号包住的那一段，且 venue 里不出现引号" —— 实测 1049 条缓存 Chicago 里没有反例；将来若出现
venue 自带引号的出版地，这条规则会偏长，届时再按"venue 段不含引号"加约束。
`parse_format_parts()` 的 `authors`（首个引号之前）与 `year`（尾部年份）不受影响。

存量修复**先修产物、再修 meta**，不越权直接改 meta：主体由 `write_citations_meta()` 一个写者
产生，直接改 meta 会在下一次抓取时被产物覆盖回去。`repair_chicago_titles` 的判据是"当前值
**恰好等于旧规则算出来的那个值**"—— 这样既覆盖了那 4 条写坏的行，又不会碰后续世代（列表页 /
对话框 / 人工）已经改过的值。修完再跑一次 `align_citations_meta --apply`，让 meta 跟着产物走
（那本来就是它的用途：存量主体对齐）。

顺带记一个不在本次修复范围、但值得知道的副产物：`align_citations_meta` 走的是写者的
"同一作品换号不留重复行"规则（K152），于是 `003-…` 里同 `cites_id` 的两行（`1061` 有 PDF、
`1131` 无下载字段）被合成一行留在 `1131`（下载字段一并带过去）。磁盘上那个
`1061-…pdf` 因此暂时不对应任何 meta 行，由**阶段 2** 的 `preflight_repairs`
（`repair_citation_filenames`，按 meta 声明的 `local_filename` 对齐）改名收口 —— 阶段 1 不动
`citations/*.pdf`（Y-7：所有者跟着数据产生者走）。

## 2026-10-20（续）：修 bug 时别信函数开头的局部快照

第一版 `cache_year_floor()` 本身是对的，但喂给它的数据是错的：`fetch_by_year()` 在**函数开头**
把 `year_ctx.probed_year_counts` 复制到局部变量，而探针是在**中途**才把结果写回 `year_ctx` 的。
于是首轮的计划拿到空字典 → 判定"探针不可用" → 退回"缓存最早年份" → 1907–2026 原样复现。

教训：这类"先抓快照、后面再更新状态"的代码里，新逻辑要**现取**（`fresh_probe_counts()`），
不要复用开头那个局部名。回归测试直接驱动 `_fetch_citations_with_progress`（假探针 + 假迭代器），
断言的不是 helper 的返回值，而是"日志里的计划"和"真的发出过哪些年份的请求" —— 前者能抓到
数据来源错、后者能抓到行为错。

## 2026-10-20（续）：空页面的两种含义，只有一种值得重取

2019 年那次空页（`start=80`，0 行，`markers` 空）与 1908 年那次（`markers=no_results`）在日志里
长得几乎一样，含义却相反：前者是"这一页没拿到内容"（被挡/截断，值得再取一次），后者是
"这一年确实没有结果"（重取没有意义）。

判据因此只认一件事：**Google 有没有明说没有结果**。明说了 → 不重试（否则每个年份的收尾页都要
白白多一次请求，241 篇就是几百次）；没说 → 重试一次，第二次有内容就用它，仍为空才接受。

实现放在 `patched_load_url`（唯一同时看到"原始页面"和"解析结果"的地方），用 `for attempt in (1, 2)`
包住"取页面 → 解析行 → 判断"，重试走的还是同一条请求路径（延迟、计数、长休都由
`patched_get_page` 处理），所以不会绕过任何节流。完成口径（`seen >= histogram`）一个字没动。

## 2026-10-21：状态报告必须由"事实标志"决定，不能由"阶段名"推断

上一版用 `_save_stage` 猜"产物写没写"：`json` 这个阶段名既代表"刚写完 JSON"，也被我当成了
"还在写"，于是产物明明写好了却报"可能落后一轮"。现在用一个显式布尔 `_save_json_written`
（`write_product()` 里置真）来分三态，阶段名只用于说"停在哪一步"。

教训：报告类代码不要用**过程名**去推断**结果**；过程名会重命名、会合并，结果标志不会。

## 2026-10-21：删掉 partial 快照 —— 它成本高、且恰好缺了唯一有用的东西

那份"全量快照"实际内容 = 241 篇的 `pub` 字段 + 9169 条引用行（≈10 MB），与正式产物相比只少了
`_fetch_state` / `fetch_complete` / `baseline` / 两个总数。也就是说它**恰好缺了续跑唯一需要的
东西**（`load_paper_states()` 在没有 `_fetch_state` 时给每篇一个空状态 → `need_fetch()` 恒真）。

更糟的是我 10-20 加的"取较新者续跑"：precedence 一旦落在 partial 上，等于把全部论文的抓取状态
清空，下一轮会把 241 篇全部重走。删掉它同时消除了这个隐患。

现在：每篇落盘只写该篇的 `citations_meta.json` + cite 文件（本来就是阶段 2 与下游真正消费的数据），
续跑只读 `paper_citations.json`。若要重建"硬崩溃也可续跑"，正确做法是**在产物里写状态**（baseline
已经这么做），而不是再造一份不带状态的副本。

## 2026-10-21：短页有两种成因，先记录形状再决定重取

现场：某页解析到 **3 行**且没有翻页链接，而这一年缓存 220 条、probe 222；同一 URL 事后取是
**10 行 + next**。三种成因的指纹不同，而当时的日志一个字段都没有：

| 成因 | 指纹 |
|---|---|
| 响应被截断（网络/代理） | `bytes` 明显偏小、`tail_ok=no`、无 `next` |
| Scholar 限流/反爬 | `markers` 含 `captcha`/`unusual_traffic`，或状态 429/403 |
| Scholar 真的给了短列表 | `bytes` 正常、`tail_ok=yes`、无标记 |

所以先把形状记下来（每页一行 DEBUG），再谈"要不要重取"——否则永远在猜。

重走的粒度选在**年份**（`BatchFetchSession.run(min_rows=…)`），而不是页面：因为"够不够"只有年份
层面知道（`probe - start`）。页面层已有的"0 行重取"保留，两者不冲突：0 行页仍先单独重取一次，
非空但整段明显短则由年份级重走兜住。重走只一次（`short_walk_retried`），与用户"两次一样就不要再走"
一致；停车仍交给跨轮的 `short_attempts → 重扫 → stalled`，不在同一次运行里就判死。

## 2026-10-21：提示的前提是"有东西可争"

锁提示原来在**算计划之前**打印，于是"活锁 + 本轮什么都没变"也会警告一轮。判断移到了计划之后：
`_plan_has_work(summary)`（`moves` / `merges` / `orphans` / `conflicts` 任一非零）为真才提示。

顺带把"被锁降级"与"用户显式 dry-run"分开：**只有用户自己要的 dry-run** 才需要那行
`dry-run: {…}` 汇总；被锁降级时要么已经说了锁、要么根本没有活（什么都不说）。

## 2026-10-21：200 的"机器人校验页"必须当 block

`/scholar?cites=` 被限流时有两种外形：(a) 302 到 `/sorry/`（已有 `block_redirect_target` 兜住）；
(b) **200 + 78 KB + 0 行**，正文是一张 reCAPTCHA 表单。第二种没有任何异常，解析器只看到"空列表"，
于是年份被当成走完、`PageItems: 0` 记一条 WARN 就算，谁也不知道该粘 cookies。

判据用 DOM 锚点（`#gs_captcha_ccl` / `#gs_captcha_f`）而不是文本：文本在 `<noscript>` 里也可能出现
"enable JavaScript"，容易误报。文本短语只作兜底。

顺带一个教训：`scholarly_session.py` 不 import bs4（它只接收 soup），所以字符串分支必须惰性导入；
写在 `try/except` 里时 NameError 会被静默吞掉——"诊断函数永远返回 False"这种失败最难发现，
所以先用真实拦截页验证一次。

## 2026-10-21：节奏口径是"请求数"，不是"页数"

一次抓取里列表页 ~10%，Cite 对话框 ~70%。按页定时长休等于对占大头的那部分完全不管；
所以新增的长休按 `ctx.total_page_count`（每一次请求都算）每 100 次触发 2 小时，
并且与"每 8–12 页休 3–6 分钟"并存 —— 后者防的是"连续翻页"，前者防的是"一天打几千次"。

等待比例 10% → 30%：这是纯线性代价（7,294 个对话框从 ~14 h 变 ~40 h），换的是被限流的概率。
按用户的话：**如果确实容易被封闭，就增加等待时间**。

每篇写入产物（`_checkpoint_paper` → `_write_product_progress`）解决的是"中断后结果仍然正常"：
写的就是下游读的那份 `paper_citations.json`，带 `_fetch_state`，所以续跑不必重抓。
它与删掉的 `*.partial.json` 的区别是**没有第二份真相**：同一个文件、同一套版本标记
（`baseline: True` 表示仍在抓取中）。

## 2026-10-23：`data-cid` 是临时句柄，不是稳定标识

同一条 `/scholar?as_ylo=2021…&cites=…` 连取两次：

```
第一次 rows: uoh-tTM3ZMoJ, Oxz8gWOVEfkJ, _9U8GjxaIgYJ, COlfp-pdZpUJ
第二次 rows: Z_pC5gIDlaIJ, DSBtMA8Ufz4J, K2ObZzvVLbEJ, _9U8GjxaIgYJ
```

页面里 `#gs_citd` 的模板是 `/scholar?q=info:{id}:…&output=cite&scirp={p}&hl=en`，`{id}` 就填这个
句柄 —— 换句话说 Scholar 每次渲染都发新令牌，对话框只对被"最近发过"的令牌有效。

推论一：**产物里存下的 cid 不能用来到处补对话框**；只有一边读页、一边立刻抓对话框才可靠
（这正是 `_run_page_cite_hook` 的逐页粒度，也是它当初做得对的地方）。
推论二：旧句柄 404 ≠ 记录不存在，不能进 7 天黑名单；要记只能记本轮刚发的句柄。
推论三：之前把"全 404"当成"端点被封"也不对 —— 端点一直是好的，只是我们在用过期令牌。

## 2026-10-23：日志去重优先于"每条都自证"

一条 Cite 对话框原来打三行：请求行、`page_visit` 的 WARN（带被截断的 URL）、逐行结论（带被截断的标题）。
同一件事说了两次，而且两次都不完整。

判据调整成：**谁有上下文谁说话**。`page_visit` 只知道 URL，不知道这一行是哪条施引论文 →
它对 `RecordUnavailable` 保持沉默、只抛异常；`cite_format` 知道标题与序号 → 它的那一行是唯一出处，
且写全（URL 不截断、标题不截断）。`venue_detail` 同理（逐篇结论）。

标题出现过两次（请求行 + 结论行）是**有意保留**的：请求行回答"这一次请求打的是谁"，结论行回答
"这一行结果如何"，两者都要能单独被 grep 到。

## 2026-10-23：Cite 端点会"阵发性"404，重试是正确反应

三种候选解释都试过：cid 过期（部分成立，但同一 cid 隔一秒就 200 推翻了它）、`scirp` 不匹配
（用户从浏览器复制的 URL 带 `scirp=1/6`，实测 `scirp=0` 与 `scirp=rp` 都是 200）、端点被封
（同一时刻列表页 200、12/12 次对话框 200）。真正的原因是**间歇性**：一段窗口里一律 404，之后恢复。

因此处理方式只能是"再问一次"，而不是"记住它不存在"：
- 重试放在 session 层（`patched_get_page`），所以它照常走 13.5–27 s 的 detail 等待，不会连打；
- 失败也不进缓存：下次运行再问（代价一条请求），比停用 7 天便宜得多。

## 2026-10-23：坏窗口要有刹车，不能只靠"再试一次"

单条重试能救回偶发的 404，但如果整个窗口都 404，重试只是把失败次数翻倍。所以配一个两级刹车：

1. 连续 3 个对话框（每个都重试过一次）仍 404 → 暂停 15 分钟。坏窗口通常几分钟到十几分钟就散，
   暂停后下一批大概率恢复；
2. 暂停 3 次仍未恢复（≈ 12 个连续 404、约 45 分钟）→ 抛 `CiteDialogsStalled`，保存收尾，
   下一轮再来。理由：这个端点不是"抓得慢"，是"现在不给"，继续打只会在日志里留下更多 404。

计数只在**本轮**内累计（`SessionContext`），成功一次即清零 streak；暂停次数不因成功而清零，
所以"断续恢复但一直复发"的会话也会在三次之后停手。

## 2026-10-24：失败的细节在 INFO，成功的证据要另给

逐行结论只在失败时打（INFO），这是为了让 404 能被 grep 到；代价是"成功"在屏幕上完全不可见，
于是日志看起来像"一直在失败"。补两处：

- 每行成功 → DEBUG（日志文件里有，屏幕不刷屏），写明拿到了几种格式、是不是缓存命中；
- 每页 → 一条 INFO 结论（`8/10 resolved (fetched 6, cached 2), 2 skipped, 0 failed`），
  屏幕上就能判断这一页正常不正常。

两层各有各的读者：屏幕看比率，日志文件看逐行。

## 2026-10-27：不要跟着 scholarly 的代理池兜底走

scholarly 的导航层假设"有代理池"：副槽位失败 → 换下一个代理 → 都失败 → `self._get_page(url, True)`
换回主槽位再试。我们不用它的代理 API（与 httpx 0.27 不兼容，代理由环境变量桥接），两套会话其实是
同一个出口 + 同一份 cookies，所以那一跳只是"同一 URL 再打一遍"。

`premium=True` 只有这一处来源（全仓 grep 确认），因此在它上面直接短路是精确的：不会误伤正常请求，
也不会绕过我们自己需要的等待与验证码处理（失败仍然落到 `PageVisit`）。

## 2026-10-28：cite 的代价要写在开关上

Cite 对话框的代价不是"多几条请求"，而是它改变了请求构成：一条施引条目 = 一次 `output=cite`，
抓一篇几百条引用的论文就是几百次连发；实测它在 10 分钟内就能让代理被判定。全名与未截断 venue
确实只有它能给，但那是**质量**收益，不是**能不能跑下去**的前提。

所以默认关闭、`--cite-dialog` 显式开启；旧开关保留为别名，避免老脚本突然行为改变（它们写的是
`--cite-formats`，含义一致）。配置键换成 `cite_dialog`，旧键继续认，是因为本机已有
`crawler_config.json` 可能写着 `cite_formats: true`。

下游核对结论：`enrich_info` 的 `_load_cite_data()` 返回空则走 PDF → DBLP → HTML → LLM 那条链，
逻辑上没有"必须有 cite"的分支；3.a.2 / 3.b / 阶段 4 完全不读。所以默认关闭不会让流水线卡住，
只会让 3.a.1 多花一些 PDF/LLM 的功夫。

## 2026-10-28：提前结束的抓取，问题在尾部

"walk 结束但少了 113 条"最典型的成因是**最后那一页返回了空页**（没有 "no results" 横幅），
`patched_load_url` 的一次重试也拿到空页，于是翻页链提前结束。旧的重试是"整段再走一遍"，代价是把
100 页全部重下；而真正可疑的只有最后两页。

所以短走重试改成尾部续走：行不回滚，`_resume_offset` 把游标放在 `walked - 20`，`_resume_skip`
把那一段（已抓过的行）直接跳过。这样"一个空页"只需要再确认一次，而不是用 100 次请求去换。
`walked == 0` 时没有尾部可续，仍然从头开始。

## 2026-10-28：两件事要分开说

`log_paper_order_changes()` 回答"这一轮的排名变了没有"，`report_applied()` 回答"磁盘上的目录名
对齐了没有"。两者可以不一致：上一轮算了计划却被阶段 2 的锁挡住（只报告不改名），或者用了 dry-run，
那么本轮排名不变、目录却仍需改名。

所以维护后单独补一行，措辞点明来源是"更早的、还没落地的编号变化"，避免与"本轮没有位置变化"
互相矛盾。

## 2026-10-28：静默的"没做"比做错更难查

`ambiguous` / `conflicts` 的设计是**宁可不做**（不覆盖、不猜），这是对的；但"不做"如果不写日志，
现场就是"同一篇出现两个目录、旧的 PDF 目录还在"，而屏幕上一切正常。

现在这两类各有一条 WARN，并指向 manifest（里面记着候选、评分与原因）。仍然保留"不自动猜"的
行为 —— 只补可观测性，不动判据。

一个待定项：歧义时 `ensure_paper_dirs` 仍会建出目标目录，于是"旧目录 + 新空目录"并存。要改成
"歧义时不建"需要与用户确认，因为它会让那一篇在本轮完全没有目录。

## 2026-10-29：缩进也是接口

`run_log` 的层级是 2 空格/层，模块名补到 10 列。所以"同一类事实"必须用同一个 `indent`，否则
视觉上会像两条不同层级的信息 —— 这次是 `page_visit` 与 `scholarly_session` 对"请求级"取了不同的
层（1 vs 2）。

分层的判据不是"哪个文件写的"，而是**这条事实属于谁**：一次请求产生的（URL、等待、响应形状、
空页证据、重试/冷却）都在 2 层；逐条记录在 3 层；页码与段标题在 1 层。

## 2026-10-29：空页也要能定位

`Page items: 0` 只说了"这一页是空的"，没说**是哪一页** —— 而空页恰恰是最需要知道位置的时候
（是第 9 页提前结束，还是第 1 页就没数据）。现在它复用逐页进度行的格式：

```
WARN  year        2025 · page 9 · 0 items (no citation rows) [banner='Articles Scholar']
WARN  year        Page returned no rows and is not a 'no results' page — fetching it once more
```

同形状、同层、同 module —— 一条页面的故事从"第几页"到"打算怎么办"都在同一个深度，
用 `grep 'page 9'` 就能把这一页的所有事实串起来。

## 2026-10-29：一个文件只能有一个写者

`citations_meta.json` 之前是"阶段 1 写主体、阶段 2 补自己的字段、缺失时阶段 2 还整份重建"，于是同一份
文件有两个写者，且"零引用"这个状态两边都没写 —— 出现"文件缺失"与"没有引用"无法区分。

现在收归阶段 1 独占，并让"零引用"变成显式事实（`[]`）。阶段 2 的下载状态本来就有自己的家
（`download_progress.json`），两处读点（全库索引、候选身份校验）改用 `_declared_filenames()`：
**两边的候选都列出来**，由"文件是否真的在"来挑 —— 这比"谁优先"更可靠，因为进度记录可能过时，
meta 里的旧 `local_filename` 也可能过时。

## 2026-11-11：依赖升级后的三处适配

1. **bibtexparser 2.x**：scholarly 只在 build/parse BibTeX 时用它，而我们根本不碰 BibTeX —— 但
   模块顶层的 import 会在 `import scholarly` 时就炸。所以补的是**名字**（`BibDatabase` /
   `BibTexParser` / `loads` / `dumps`），不是解析器：v1 的字典形状与 v2 的 `Entry` 互转十几行就够，
   另加一份"1.x 直接空操作"的判断，避免覆盖它自己的实现。放在 `code/` 里而不是改 site-packages，
   是因为下游（阶段 2 / 3.x）也可能 import scholarly。
2. **httpx 0.28**：本项目只用 `Client(http2=…, event_hooks=…)`；0.28 移除的是 `proxies=`，而
   scholarly 只在它自己的代理模式里传它（我们用环境变量桥接代理，从不启用）。所以 pin 改成区间。
3. **解释器路径**：`~/miniforge3` 换成 Homebrew 的 conda（`/opt/homebrew/Caskroom/…`）后，写死路径的
   脚本全部失效。统一改成"探测 + 兜底问 conda"，不再依赖某台机器的安装位置。

## 2026-11-11：年份是从哪儿来的

一条 `year=1907` 的引用把整篇论文的年份计划拖成 120 年 —— 但它并不是"数据脏"，而是我们自己的解析：
Chicago 串 `… (2022): 1897-1907` 的结尾是**页码区间**，旧规则"尾部四位数就是年份"正好把它当成 1907。
真年份在括号里。

修的时候顺手把另一处隐患一起收了：探针失败（页面没有直方图）时，旧逻辑用 `min(cached)` 当计划起点，
于是任何一条脏年份都能把计划拉回去。现在有两个下界：**拓扑上的**（探针覆盖范围）与**语义上的**
（`pub_year - 2`，施引文献不可能比被引论文早两年以上），任何一个不满足都不进计划；探针完整时干脆
不发"直方图里没有、缓存里也没有"的年份 —— 那本来就是 0 行。

## 2026-11-11：一次手工数据修正的做法

年份算错会沿着四条链扩散，所以修的时候要一起改：**产物行**（`year`/`venue`/派生的 `venue_key`）、
**`citations_meta.json`**（同一行，阶段 1 独占写）、**`cite_format_cache.json`**（`venue_text`，
否则下次重抓又把半截 venue 写回来）、**`_fetch_state.year_records`**（脏年份的桶要搬回真年份，
`cached_total`/`seen_total` 各 +1，否则完整性判断按错的年份分桶）。最后按新 JSON 重写 xlsx。

两个坑：①`_fetch_state.year_records` 的 `cached_total` 必须等于「该年份在产物里的实际行数」
（`output_state.resync_year_record_counts()` 就是这么算的），搬桶后要逐条核对；
②重写 xlsx 时**不能** `import tests.conftest` —— 它会把 `openpyxl` 换成一个什么都没有的桩，
`save_citations_xlsx()` 于是"成功"地什么也没写（`load_workbook` 直接 AttributeError）。

## 2026-11-12：为什么"只在看 histogram"

探针失败 → `probed_year_counts` 为空 → 每一年 `live_count=None` → 落到
`prev_seen > 0 and histogram_authoritative` 这个分支 → 跳过。而 `histogram_authoritative` 取的是
`probed_hist_total`，这个值在探针失败时会被 `year_fetch_diagnostics` 顶上去（`>0`），于是"没有探针"
被误判成"直方图权威"。教训：**判断"我手上有没有这份数据"要用本次采集的原始结果，不能用汇总字段**
—— 汇总字段为了日志好看会把旧记录补进来。

页面本身是 Google 的会话校验过渡页（`<title>Verifying...</title>`）。它和验证码页的区别在于
没有任何 DOM 锚点，只有一句文案，所以必须按文案识别；而且它 200 + 82 KB，任何"看状态码/看大小"
的判断都会漏掉它。

## 2026-11-12：`__Secure-ENID` 是那道门的钥匙

交叉实验（同一 httpx 客户端、同一 headers，只改 cookie）：

| cookie | 请求 | 结果 |
|---|---|---|
| 旧 jar 全套 | 被拦过的 URL | `Verifying...`，0 行 |
| 旧 jar，只把 `__Secure-ENID` 换新 | 从未访问过的另一条 `cites=` | 200，10 行 |
| 新 jar 全套 | 第三条 `cites=`（URL 里没有 `sgst`） | 200，10 行 |

结论：URL 里的 `sgst` 不是必须的（它只是 sgsync 握手附带的签名），真正起作用的是浏览器过完 sgsync 后
**轮换的 `__Secure-ENID`**；`GSP` / `NID` / `SEARCH_SAMESITE` 三个 cookie 在两次快照里完全相同。
所以"粘主页的 cURL"为什么没用：主页从不走 sgsync，那枚 cookie 没换。

回退脏状态时要连带看 `scholar_changed` 与 `complete_fetch_attempt`：被挡的那轮既没抓到数据，又把这两个
"需要重抓"的信号清成了 False —— 只回退 `year_records` 是不够的，整份 `_fetch_state` 都要回到上一份快照。

## 2026-11-28：把"无限等待"变成"每 12 小时试一次"

交互恢复原本是"阻塞读 stdin 直到有人粘贴"，忘了处理就真能挂一天。现在读取带**整体超时**：

- `_read_multiline_input(timeout_after_silence=3.0, overall_timeout=None)`：第一个 `select` 用
  `overall_timeout`；超时返回 `None`。**`None` 不能和 `[]` 混用** —— 后者是"用户按回车跳过"，
  前者是"没人来"，前者要触发重试、后者要放弃。
- `_inject_with_cookie_retry(..., on_wait_timeout=…)`：拿到 `None` 就调回调，回调返回 True 就
  直接 `return True`。这个返回值在调用方（`PageVisit` / `probe_citation_start_year`）的语义是
  "已解决，请重发"，所以一行代码就把"重试一次"接上了，不需要在等待循环里自己发请求（也就避免了
  在恢复路径里递归调用 `patched_get_page`）。
- 计时按 `ctx.delay_scale` 缩放，和 45–90 s 等待、2 小时长休、24 小时换代理等待保持同一口径。

## 2026-11-28：一个环境、一套浏览器工具

两个阶段都驱动**系统 Edge**（`playwright.chromium.launch(executable_path=…)` / `connect_over_cdp`），
所以版本只有一份、必须钉住：playwright 1.65.2、greenlet 3.5.6、curl-cffi 0.17.0、
websocket-client 1.9.2。`playwright install chromium` **只在找不到系统浏览器时**才需要 ——
缓存里那份 chromium-1208 对应旧版 playwright，1.65.2 要 1255，正好说明我们没用它。

装 playwright 会顺手揭开一个测试里的隐性依赖：阶段 2 的 `main()` 在 `HAS_PLAYWRIGHT` 为真时会
**先关掉已有 CDP 实例再拉起一个新的**，于是 4 个走真实 `main()` 的用例开始启停用户浏览器、
从毫秒级变成分钟级。修法是测试侧把 `HAS_PLAYWRIGHT` 钉成 False（`tests/_hermetic_browser.py`），
而不是改生产行为：自动拉起是用户要的，测试不该继承它。

## 2026-11-29：`scholar_total` 是快照事实，不是当前事实

`_fetch_state` 里存的 `direct_fetch_diagnostics['scholar_total']` 是**上一次抓取时** Scholar 报的数；
把它当成"当前目标"来判完整性，Scholar 涨了就会判成"完整"。`is_complete(current_scholar_total)`
原先收了这个参数却没用 —— 典型的"签名说有、实现没有"，调用方以为已经按当前值判了。
现在 direct 模式以传入值为准（`seen_total >= current`），year 模式仍按逐年 histogram。

日志同理：`completeness_diag` 必须用本轮 `num_citations`，否则同一篇论文的相邻两行会互相打脸
（`seen 4 ≥ scholar_total 4` 紧跟 `scholar=5`）。三个调用点（complete / stalled / 待抓）都传了。

## 2026-12-06：为什么"定时重试"救不了被挡的请求

12 小时重试的设计假设是"封锁会自己过期，届时同一条请求就能过"。实测不成立：我们手里的
`__Secure-ENID` 一旦作废（被轮换、或被打进 `/sorry/` 惩罚窗口），同一条请求无论重发多少次都是
`Verifying...` 页面 —— 过期的凭证不会因为时间流逝重新变成有效凭证。

区别在于：**IP 级封锁会过期**（`/sorry/` 冷却几小时后同一 IP 能重新正常请求），但**cookie 级失效
不会自愈**。前者需要换 IP 或等冷却后**重新握手**，后者需要一份新 cookie。所以定时重试唯一有效的
场景是"IP 冷却完成"，而那不需要我们主动重发 —— 下一次正常请求自然就知道了。

保留的出口只有两个：粘贴一条新 cURL，或回车跳过（`[]`，与"超时"是两件事）。

## 2026-12-18：seen_total 的两种口径，别混

同一个 `seen_total` 字段，direct 模式 = `len(citations) + dedup_count`（看过的行），
year 模式的 `_build_year_fetch_diagnostics` 也是 `cached_total + dedup_count` —— 但
`citation_fetch.py` 在 year 完成时把 `seen_total` 覆盖成 `year_bucket_count`（不同作品数）。
这套覆盖是为了修 resume 的重复计数（续跑按页对齐会把上下文已抓的行再取一遍，dedup 里混入了
它们），但代价是：Scholar 列表只要出现一条重复行（同标题、只差大小写，2018 年实测），
`seen` 就永远比 `histogram` 少 1，年永远 "short"，每轮重扫，最终 stalled。

正确的拆法在 `_run_once`：`seen_keys` 带进来的是"续跑前已有的行"，再遇到它们只是重读，
不算 dedup；只有本次新加的行里出现的重复才是列表里的重复行。这样 `seen = 存下来的 + dedup`
既成立又不重算。

顺带：`pages=` 读 `year_ctx.current_paper_page_count` 是历史迁移留下的空属性（`YearFetchSession`
没这个字段）—— 真正 `+1` 的是 `SessionContext` 的。已改。

## 2026-12-18：两个层级的计数别混

- **轮内**（BatchFetchSession，只活一次 run）：`rows_seen`（本轮从页面拿到并进入判断的行）、
  `dedup_count`（其中的重复，含续跑按页对齐重读的缓存行）、`added_count`（真正进 list 的）。
  恒等式 `rows_seen = dedup + added`，用 `counts_consistent()` 自检。`fetcher._extract_citation_info`
  抛异常的条目会把 `_start_index` 退回、`rows_seen` 不递增，重试时再算一次。
- **年记录**（跨中断、跨运行）：`cached_total` = 去重后的桶大小；`seen_total` = 位置游标
  （`BatchFetchSession.start_index`），它天然含重复行、且续跑从 `partial_year_start` 接着走；
  `dedup_count = seen_total − cached_total`。完整性用 `seen_total >= histogram_count`。
- **为什么不用"桶 + 本轮 dedup"**：中断时进行中的年份还没有 diag（只在完成时写），那一轮的 dedup
  根本不在盘上；续跑只剩 citations + partial_year_start。用游标就不需要那条 dedup 也能算对。
- **normalize**：只做 canonical 修复（seen 为准），不一致时 WARN —— 之前它无声地把
  `cached_total + dedup = seen` 的旧 bug 洗成"看起来一致"。
- 遗留讨论：`BatchFetchSession._citations` 在 year 续跑时用 `old_year_buckets[year]` 播种，
  所以它是"历史 + 本轮"的混合列表；`added_count` 才是"本轮新增"。后续考虑是否把桶从 batch 里
  拿出来（见与用户的讨论）。

## 2026-12-18：Bucket —— 持久化数据与当轮 Session 的分界

- 上一轮把 `seen_total` 改成位置游标之后，`BatchFetchSession` 的 `_citations` 仍然在 year 续跑时被旧桶
  播种（`_citations=list(旧桶)`）—— 这就是"一个对象干两件事"：既是本轮抓取，又是年的存盘。于是
  `len(batch.citations)` 既不是"本轮新增"也不是"这一年的桶"，两个恒等式都没法成立。
- 现在分成两个类型（`code/fetch_session.py`）：
  - **BatchFetchSession**（当轮）：`rows_seen = dedup_count + added_count`，`start_index` 是这一轮翻到哪；
    `_known_keys` 只在续跑时由 Bucket 带入。
  - **Bucket**（某一年持久化）：`citations`（行）+ `histogram_count` + `seen_total`（位置游标）+ 失败/挂起
    计数 + `resume_offset`；`cached_total = len(citations)`、`dedup_count = seen_total − cached_total` 是派生。
- 转换只有两个方向：`Bucket.new_session(...)`（Bucket → session；续跑才把已有身份当 `_known_keys`，
  从头扫时为空——列表每一行都要被本轮数到）和 `Bucket.absorb(session, ...)`（session → Bucket；默认按身份
  并集、同身份只补 cite/cid，`replace=True` 是 exact 重建）。中途保存用 `preview_citations()`，不动 Bucket。
- `fetch_by_year` 里不再直接改 `year_fetch_diagnostics` / `old_year_buckets` / `partial_year_start` 三个平行
  字典；`Bucket.diagnostic()` 是写诊断的唯一出口。`_prev_diag` 的读取改为 Bucket 字段。
- 语义保持：从头扫（start_index=0）拿到的行 ≥ 桶 → `replace`（旧行可被删）；拿到得少 → 并集（"抓少了
  不能删缓存"）；exact/force → `replace`；empty_page → Bucket 原样保留、resume_offset 不动。

## 2026-12-18：exact + partial offset 的坑

`--fetch-mode exact` 的语义是"用这一轮的结果重建这一年"。如果上一轮中断过，`partial_year_start` 还有值，
续着 offset 抓就只会拿到 suffix，`absorb(replace=True)` 会把缓存前缀删掉；`seen_total` 是位置游标，
仍然能到 histogram，于是年会被判"完整"（缺了前面 100 条）。修法是 exact 一律从第 1 页开始、忽略 offset。

## 2026-12-18：PaperBucket 命名；YearFetchSession 只留当轮状态

- `Bucket` → `PaperBucket`。名字里的 Paper 指"一篇论文的持久化引用数据"；实现上 year 模式下**每年一个**
  实例（`cached_total` 是这一年的行数），direct 模式目前**没有**用它（见下）。
- `YearFetchSession` 删掉的字段在删前用 grep 确认无人读取（`baseline` 只被 `from_baseline` 用，而
  `from_baseline` 从未被调用）；删后 `fetch_session.py` 里 `ResumeState`/`FetchPolicy`/`YearRecord`/
  `PaperFetchState` 的 import 也一并去掉。现在这个类只装当轮：完成段/续跑位置、探针计数、
  缓存分布、dedup 计数、诊断、跨年 dedup 键。
- **year / direct 是否一致**：不一致。year 模式走 `PaperBucket.from_persisted → new_session → absorb →
  diagnostic()`，桶的口径是"已经存下来的行 + 位置游标"，`seen_total` 是跨中断累计的列表位置。
  direct 模式不建 PaperBucket：它用 `BatchFetchSession` 从第 1 页抓整表，另用
  `_build_direct_fetch_diagnostics()` 存本趟的计数（`seen_total = len(fresh)+dedup`、
  `cached_total = len(fresh)`），`is_data_complete` 比 `seen_total >= scholar_total`。原因是 direct
  跨运行总是从头重抓、不保存续跑 offset（`direct_resume_state` 只在同一轮内用），没有"桶 + 位置"
  需要持久化。若要统一，需要把 direct 的 seen/cached 改成桶口径并改完成判定与现有测试，属于行为变更。

## 2026-12-18：direct 也经 PaperBucket（year / direct 同一条转换）

- 之前 direct 的持久数据只有 `direct_fetch_diagnostics`（`_build_direct_fetch_diagnostics` 现算：
  `seen_total = len(fresh)+dedup`、`cached_total = len(fresh)`，`is_data_complete` 用 `seen >= scholar_total`），
  并且 `save_progress` 末尾还会用 `len(citations_to_save) + effective_dedup` 再覆写一遍 —— 与 year 的
  桶口径（`seen = 位置游标`、`dedup = seen − cached` 派生）同名不同义。
- 现在 direct = 整篇一个 `PaperBucket(year=None)`：
  - 构造：`from_persisted(None, old_citations, {'scholar_total': current}, resume_offset=direct_next_index)`；
    `new_session()` 在续跑（start>0）时把旧行身份交出去，和 year 一样；头扫不带。
  - 跑完：替换规则与 year 一致——`not resumed_mid_list and len(session.citations) >= bucket.cached_total`
    才 `replace`，否则并集（同身份只补 cite/cid）；`empty_first_page` 不吸收、保留桶（对应 year 的
    `empty_page`）；写回 `bucket.target_total`/`termination_reason` 后 `diagnostic()` 即
    `direct_fetch_diagnostics`（`scholar_total` / `cached_total` / `seen_total` / `dedup_count` /
    `termination_reason`，键名与旧文件兼容）。
  - `save_progress`：direct 的 `fresh_citations` 用 `preview_citations(batch)`（旧桶 + 本轮 session），
    中途诊断同样 `seen=max(batch.start_index, len(preview))`、`dedup=max(0, seen-len)`；
    `year_ctx.dedup_count` 在 direct 也改成桶派生值，这样顶部 summary（`cached+dedup`）与
    `direct_fetch_diagnostics` 一致。
  - 续跑位置：`new_session(start_index=direct_next_index)` 让 `batch.start_index` 从绝对位置起算，
    保存的 `direct_resume_state.next_index` 才是绝对位置（旧实现从 0 数后缀，连断两次会错位）。
- 结果：`PaperBucket` 的 `diagnostic()` 按 `year is None` 输出 direct 形状；`target_total` 是唯一目标字段
  （year 的 `histogram_count` / direct 的 `scholar_total` 只是键名不同）。

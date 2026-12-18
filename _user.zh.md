# User Input History

All user messages from the Google Scholar Citation Crawler development conversation.

## 368. [2026-10-13]

> 阶段 1 的输出期去重里带了一条"无条件按归一化标题合并"的身份键，会把"同标题、不同 cites_id"的条目合并掉；这与 K123「Google 认为不同就是不同」冲突。请改成只在真实 cites_id 相同时合并（或退回 citation_identity_keys() 的全等语义），并补测试；随后重新抓取。

（已确认采纳：新增 `citation_output_identity_keys()`，有真实 id 只发 id 键、无 id 沿用 title+venue/authors 全等；有 id 与无 id 的行永不互配；补 `tests/test_output_dedup.py` 6 例。实测旧快照 9200 → 9172（折叠 28，全部为同 cites_id 重复），旧规则为 9200 → 8971。）

## 367. [2026-10-08]

> 那些 cites_id 确实的论文，后续再抓取的时候会补全吗？cites_id 对应的是被引用的论文，还是那些引文？

> 好的，把 bug 修掉，既然重新抓取的时候会更新，当前就不需要再处理了。

（说明：本条只修 `cites_id` 取到 `'None'` 字面量的缺陷；存量数据不做回填/迁移，历史缺 id 的行在该论文下次被抓取时自然更新。）

---

## 366. [2026-10-08]

> 好的，请逐条修复上述存在的问题。

（对三处行为取舍的确认：① PageVisit 改为"冷却 3 次后调用换代理提示，超时则抛出原异常退出"；② 篇内重复引文在输出前按 cites_id/title 强制去重，只留一条；③ 跨到 paper_downloader 仓库的问题只在待办里说明，便于其他仓库处理。）

---

## 365. [2026-10-04]

我觉得这个代码有个bug。当我获取一次引用信息之后，如果当次详细引用下载没有完成，下次运行这些未下载的引用将不会被继续下载。这体现在fetch plan上。请帮我检查一下。

---

先解释一下为什么修复会导致65的那一篇全部引用被重新抓取？

---

继续解释一下4是什么意思

---

好的，请更新。请严格注意不要引入新bug。可以考虑在继续之前完善一下测试用例，用来做更好的回归测试。

---

我记得unyeared是在哪个year标签下抓到的，就会被自动填上year

---

你的意思是说我刚刚提到的问题其实并不会发生？

---

提交当前全部修改，完善日志。

---

我看过0/49是google本身页面的问题。

---

我觉得如果连续两次获得相同结果，当前状态下就不再重试了。

---

## 364. [2026-08-13]

这次我使用了另一台电脑上的cookie，两台电脑是同一个代理ip地址，但是很快就被google block了。请帮我检查一下cookies注入和使用是否正确。

我也试着给了一个没有登录状态的cookie不知道现在是否还有登录信息了？

为什么chrome 145和edge 151这样的信息不是在cookie里被每次更新的？我希望这些信息都在每次curl更新的过程中保持最新状态。

---

## 363. [2026-08-12]

好像又不行了，你再测试一下呢

我确定浏览器是可以的。

---

## 362. [2026-08-11]

请介绍一下curl_cffi和httpx两个库，他们这样的表现是临时的还是持续的？

你的意思是我们可以切换到pycurl吗，这是个更好的解决方案吗？

我发现我粘贴curl的时候有可能会误操作。如果等待用户粘贴之后，用户的输入里没有检测到cookies，请再让用户输入一次。

---

## 361. [2026-08-11]

为什么浏览器和我的命令行会走两个不一样的代理？

浏览器走的也是7890这个代理，这个是一致的。

请继续

---

## 360. [2026-08-11]

之前要求输出更新的论文列表，但是没有更新的论文不需要输出，我看到有很多target和cached相等的情况，请检查一下。

另外，现在换成curl-cffi 0.15.0但是仍然不可以下载。你可以运行程序帮我测试一下。

---

## 359. [2026-08-11]

那pip能装curl-cffi的0.15吗？

scholar的python环境也可以升级

---

## 358. [2026-08-11]

又发生 浏览器 可以访问，但是cookies不对的情况，你帮我检查一下。

注意我新写入的cookies保存在output目录下，是不是误读了根目录下的curl.txt导致错误了？

请用中文跟我交流。

我希望在 Google Scholar Paper Citation Fetcher (incremental + resume) 每次开始具体任务前都列出需要更新的论文以及目标，这段代码应该是有的，但是并不是每次都显示。

我仍然在被block，你能再具体检查一下吗？

我是使用conda进行的包管理，所有dependency装在scholar这个环境下。

我在conda环境里没发现curl_cffi我当前的这个库是怎么安装的 ？

帮我更新一下环境，如果conda里有的package，就不要使用pip的版本了。

---

## 357. [2026-07-05]

因为目前确实是四个独立的项目，所以他们的依赖不一致我觉得很正常。但是是不是每个项目的风格和管理应该统一一下？比如requirements文件，输入输出控制，等等。他们之间也可以互相借鉴参考一下，在代码设计方面有没有可以进一步优化的地方。我想你可以总体上设计，然后给每个项目生成一个update_suggention.md，然后交给每个项目自己去更新。

请进入crawler项目，落实一下suggention中的修改意见。

请更新文档并提交。

---

## 356. [2026-06-16]

检查一下文档是否已经更新。

好的，请更新相关内容。

好的，提交吧。

目前还有一个问题，在程序开始运行的时候会加载curl，此时应该并没有处理过captcha，但是log计数里记了1，得处理一下。

请更新文档和commit。

---

## 355. [2026-06-05]

又出现edge browser可以访问，但是crawler不可以的情况了。难道不能做到让server看不出这两个访问有什么差异吗？但是我记得我们做过monkey patching？为什么这里仍然在尝试获取2017年的引用？记得更新日志。

## 354. [2026-06-05]

部分page访问又缺少了最后一个元素，请检查一下。为什么结果跟css有关，我认为应该按照条目选择，不管是什么css。如果probe histogram没有获得对应的信息，是否可以考虑不要访问这个页面？我们可以执行一个更精细的策略，只要year probe/scholar total 与已经获取的内容不一致，就进行数据获取。是不是可以加一个参数控制一下？好的，那我们就加一个exact模式。记得要更新相关文档。

## 353. [2026-06-02]

太离谱了，什么时候开始有这个问题的？

请根据这次的情况更新文档。

## 352. [2026-06-02]

还是不对，我们的crawler不能访问给定的页面。请检查还有哪里有问题。

## 351. [2026-06-02]

现在输入的curl保存在curl.txt中吗？你看一下最新更新的这个curl能不能完成访问。

既然测试正常，为什么我们现在的爬虫程序访问不了这个页面？是什么地方弄错了嘛？也请检查一下，如果需要对比一下之前的代码版本。

这个似乎也不需要等待：[16:55:28] Waiting 77s before captcha prompt...

Too many retries (2) for single page request — 这个问题该怎么解决？我的浏览器的web访问是正常的。

我怀疑加载curl的部分也损坏了，请检查一下代码。

## 350. [2026-06-02]

为什么系统在执行到这个位置的时候卡死了？（附带日志：Request URL 后无输出 / Waiting 54s 到 Blocked fetching 间隔 1 小时 / 以前好像不是这么处理的）

请仔细看一下代码，我觉得不应该等1个小时的。以前的实现里也不会等这么久。你可以找一个历史代码比较一下。

## 349. [2026-06-02]

第一个页面访问等待没有意义，请帮我更新一下代码，在访问第一个页面时不需要等待。

## 348. [2026-05-21]

处理issues.md

## 347. [2026-05-19]

Progress saved: 140 fetched for year 2020, 1 new in year, 0 truly new this paper / Year 2020 done: 1 new citations — 这里对获得的citation计数不一致，请检查一下。

## 346. [2026-05-17]

如果空闲，请更新相关的文档，并进行提交。检查 _work_notes.zh.md、_update_history.zh.md、_user.zh.md、README.md 是否需要根据最近的变更进行更新。

---

## 26. [2026-05-12]

请处理 issues.md 中的前 4 个 issue：

**Issue 1**：`_direct_fetch_diagnostics` 和 `_build_direct_fetch_diagnostics` 重复
**Issue 2**：`_direct_fetch_summary_message` 和 `_direct_fetch_log_message` 几乎相同
**Issue 3**：`year_records` 解析逻辑重复 3 次
**Issue 4**：`year_fetched_citations` 变量未定义（Bug）

---

## 1. [2026-03-08T08:11:11.247Z]

[Request interrupted by user for tool use]

---

## 2. [2026-03-08T08:11:11.245Z]

Implement the following plan:

# Plan: Reorganize Google Scholar Citation Crawler for GitHub Release

## Context

The user has two working scripts (`fetch_author_profile.py` and `fetch_paper_citations.py`) for crawling Google Scholar author data. They want to:
1. Create a clean new project directory `google-scholar-citation-crawler`
2. Merge both steps into a unified workflow with a single entry point
3. Clean all personal/hardcoded info for public GitHub release
4. Keep a personal example script for daily use
5. All text in English (README, comments, console output)

## 3. [2026-03-08T08:21:26.013Z]

我不喜欢分步骤运行，profile这个step的代价并不大，就让它每次执行都会运行即可，如果引用总数、论文总数保持不变，那就什么都不用做。因此，也就可以去掉step这个参数，这样整体更简洁一些。注意更新相关文档。

---

## 4. [2026-03-08T08:43:41.994Z]

程序有问题，多次发生无响应超过120秒，但程序仍在执行。我的要求是，出现这样的情况就停止整个程序执行。另外，帮我统一一下所有的主动等待，时间都是30-60秒之间的随机值。不要区分base、page之类的。另外，非主动等待的heart beat间隔可以设成10秒，结束程序的时间限制可以设成80秒。

---

## 5. [2026-03-08T08:49:16.638Z]

我觉得主动等待和等待响应的逻辑还需要处理一下，如果是因为防止被封而进行的主动等待，不应该记在已等待时间可能遇到限流里。因此，等待时间防止超时的技时，应该在主动等待结束之后才开始，进入主动等待之后应该要清零。另外，记得每次主动等待都要输出相关信息。

---

## 6. [2026-03-08T08:51:44.994Z]

把这次的更新也加入到WORK_NOTES.md文档中，注意这个文档不要用git同步。

---

## 7. [2026-03-08T08:59:28.001Z]

skip fetching 的过程有问题。即使用户的citation总数和publication没变，还需要检查一下是否对应的citation都已经本获取了，如果没有，就继续尝试进行获取。

---

## 8. [2026-03-08T09:01:29.655Z]

把这个更新也加到 WORK_NOTES.md。创建git项目，从现在开始的每次修改都要进行提交。

---

## 9. [2026-03-08T09:03:17.126Z]

检查一下第一次主动等待的时间，好像第一次获取author信息之前不需要等待。

---

## 10. [2026-03-08T09:08:09.390Z]

现在用来测试的用户，第一篇论文已经爬了990个引用，现有程序在尝试继续抓取后面的引用的时候会被组织，你能不能解决一下这个问题？

---

## 11. [2026-03-08T09:15:14.455Z]

不能让代码连续发送99页的访问请求，我记得以前有一个monkey patch解决了这个问题，你再检查一下呢。如果不能跳页，那也需要大幅提升等待时间才行，建议统一按照这个项目30-60秒的时间进行设置。

---

## 12. [2026-03-08T09:23:45.885Z]

请测试一下这些主要功能，确保他们没有问题。如果当前的代理有问题，告诉我，我会换个代理再进行尝试。

---

## 13. [2026-03-08T09:54:36.333Z]

我已更换ip请再试一次

---

## 14. [2026-03-08T10:00:31.327Z]

[Request interrupted by user for tool use]

---

## 15. [2026-03-08T10:00:45.689Z]

好像resume会导致被封，不知道这是什么原因导致的。另外请注意，当发现重试的时候，可能已经被封了，我们不是需要在发生错误之后重试前等待，而是在每个网页访问动作之前都等待。第三，我发现现在retry wait的waiting时间不再累计了，那retry累计一个总次数即可，80秒的超时时间好像没有什么意义了。

---

## 16. [2026-03-08T10:49:09.177Z]

如果代理质量有问题，为什么一开始可以访问，而10次之后会被封？

---

## 17. [2026-03-08T10:53:20.453Z]

我发现每天论文的引用json里的数据有点问题，num_citation_cached记录的是所有的引用数，而不是当前已经缓存的引用数。

---

## 18. [2026-03-08T11:25:48.846Z]

为什么仍然看到这样的日志，重试这么多次应该停止了。Pagination (page 3)
      Waiting 50s before request...
      Waiting 49s before request...
      Waiting 36s before request...
      Waiting 53s before request...
      Waiting 57s before request...
      Waiting 54s before request...
      Waiting 53s before request...
      Waiting 40s before request...

---

## 19. [2026-03-08T11:29:36.600Z]

This session is being continued from a previous conversation that ran out of context. The summary below covers the earlier portion of the conversation.


---

## 20. [2026-03-08T11:31:07.034Z]

发现403就两次就不要再重试了。

---

## 21. [2026-03-08T11:40:09.898Z]

这个脚本中的重试次数是怎么设的？也少一点

---

## 22. [2026-03-08T11:52:28.429Z]

我们外层的重试改为隔3个小时进行。

---

## 23. [2026-03-08T11:53:22.939Z]

注意不是30-60s的时间改成3小时，而是发现无法连接之后，隔3小时再试。

---

## 24. [2026-03-08T11:56:30.851Z]

重试次数用完，保存已有进度，再等待6小时。再继续，如果还是失败，就打印当前时间并终止尝试。

---

## 25. [2026-03-08T11:58:09.290Z]

另外做个计数，记录一下从开始执行一共进行了多少次页面访问。在出错的时候输出一下这个技数。

---

## 26. [2026-03-08T12:01:09.186Z]

git提交，更新readme，记录work progress

---

## 27. [2026-03-08T12:21:56.256Z]

我刚刚更新了代理，请测试一下990和360这两个已经获取部分引用的论文继续获取的情况。

---

## 28. [2026-03-08T12:25:52.101Z]

[Request interrupted by user for tool use]

---

## 29. [2026-03-08T12:25:52.102Z]

我看这里又已经被ban了，你赶快想想办法。

---

## 30. [2026-03-08T12:31:42.480Z]

[Request interrupted by user for tool use]

---

## 31. [2026-03-08T12:31:42.496Z]

我们可以考虑先按照年份查询，然后再使用skip或者start的机制。

---

## 32. [2026-03-08T12:36:25.530Z]

[Request interrupted by user for tool use]

---

## 33. [2026-03-08T12:43:32.531Z]

现在可以开始测试了

---

## 34. [2026-03-08T12:50:13.689Z]

[Request interrupted by user for tool use]

---

## 35. [2026-03-08T12:50:45.136Z]

你看从一开始就不能获取，这该怎么办？我再换个代理，我们再试一次。开始吧。

---

## 36. [2026-03-08T12:51:52.669Z]

[Request interrupted by user for tool use]

---

## 37. [2026-03-08T13:02:41.555Z]

从一开始就不能获取，这该怎么办？我再换个代理，我们再试一次。开始吧。

---

## 38. [2026-03-08T14:52:36.007Z]

暂时中断吧，我再观察观察

---

## 39. [2026-03-08T14:54:14.107Z]

我感觉这个过程中好像session refresh没起到什么作用？

---

## 40. [2026-03-08T14:57:49.360Z]

改为每10-20页中第一个随机值来刷新session吧。

---

## 41. [2026-03-08T15:02:52.012Z]

但在切换论文等类似的地方重新刷新一次。

---

## 42. [2026-03-08T23:42:53.054Z]

对不是对于大于一定数量的引用，first fetch的时候就按照时间会比较科学？

---

## 43. [2026-03-09T00:28:07.130Z]

git提交，更新work notes

---

## 44. [2026-03-09T08:36:13.862Z]

在retry的时候都加上时间输出，这样能知道是什么时候发生的。另外在脚本里做一个技数，看一下本次运行抓取了多少个citation，在写入日志的时候输出。

---

## 45. [2026-03-09T09:05:46.262Z]

检查一下缓存保存的机制：1. 每篇论文的全部引用抓取完成后都要写一次缓存。2. 即使用户中断了当前抓取过程，或者因为其他原因停止，也要把已经抓取到的内容写到最终的结果文件里。 此外，确认一下每次waiting的时候都输出当前等待的位置，比如是新打开的页面或者是在翻页等等。在waiting的时候输出一些全局性的信息，比如累计运行了多长时间，抓取了多少新的citation等。

---

## 46. [2026-03-09T13:14:49.889Z]

我已经完成了一次全部页面的抓取。但是我发现总引用数量增加之后，好像程序里并没有捕获到这样的变化。你能帮我测试一下吗？对比一下curl获取的结果和程序运行的结果。

---


## 47. [2026-03-10T00:16:12.216Z]

这时候citation的总数对了，但是程序好像没有更新citation的本地缓存？

---

## 48. [2026-03-10T01:09:45.239Z]

history.json和profile.json都包含历史信息，是不是有些重复了？另外，每次运行时，建议也检查一下每篇论文的引用数和缓存数是否一致，如果不一致也需要更新。

---

## 49. [2026-03-10T01:58:15.226Z]

再检查一下确认xlxs和json文件写入的内容是一致的。

---

## 50. [2026-03-10T03:46:54.006Z]

目前就够了，但是我看现在明明citations collected和citation on scholar是不一样的，为什么程序会觉得已经更新完毕了？

---

## 51. [2026-03-10T04:05:03.109Z]

Multilingual machine translation with large langua... 615 -> 621  为什么这里显示citation已经621了，cache才601，却不更新？ [3/231] Multilingual machine translation with large language mo... -> cached (601 citations)

---

## 52. [2026-03-10T04:07:00.372Z]

不对，逻辑设成如果cache的更多就不更新，如果cache少，就一定要更新。

---

## 53. [2026-03-10T04:11:28.639Z]

Error: name 'need_fetch' is not defined
Traceback (most recent call last):
  File "/Users/username/test_claude/google-scholar-citation-crawler/scholar_citation.py", line 1267, in <module>
    main()
  File "/Users/username/test_claude/google-scholar-citation-crawler/scholar_citation.py", line 1260, in main
    success = citation_fetcher.run()
              ^^^^^^^^^^^^^^^^^^^^^^
  File "/Users/username/test_claude/google-scholar-citation-crawler/scholar_citation.py", line 1049, in run
    self._run_main_loop(publications, cache_status, url_map, results, fetch_idx)
  File "/Users/username/test_claude/google-scholar-citation-crawler/scholar_citation.py", line 1075, in _run_main_loop
    (i for i, (p, _, _) in enumerate(need_fetch) if p['title'] == title), -1
                                     ^^^^^^^^^^

---

## 54. [2026-03-10T04:31:14.112Z]

在因为新增引用导致重新获取引用的时候，主要考虑最新一年里的引用新增情况，如果最新一年的新增引用数目加上原有引用已经超过引用总数了，就不需要再检查再以前年份的引用了。

---

## 55. [2026-03-10T05:26:40.084Z]

是不是考虑测试一下？如果代理不行就晚一点再测吧。

---

## 56. [2026-03-10T07:03:42.832Z]

可能这里确实需要一个force update的选项？比如如果更新profile之后断线了，下次再更新就会有问题。

---

## 57. [2026-03-10T12:51:29.858Z]

等下，目前抓取的引用都没有去重吗？请保证获取的内容是没有重复的。否则计数是不对的。

---

## 58. [2026-03-10T12:56:22.520Z]

更新一下 work notes，把最近的改动都记上

---

## 59. [2026-03-10T13:02:12.609Z]

---

## 60. [2026-03-10T13:03:44.420Z]

这里不太对，明明web上是1324，这里也发现不足了，怎么没开始补充？
  resume (1302 cached, fetching remaining)
  Year-based resume: 2017-2026 (10 years already done)
  Done: 1302 citations cached
  Waiting 49s before next paper... [elapsed 0s, 0 new citations, 0 pages]

---

## 61. [2026-03-31T00:00:00Z]

我主要使用中文，当前的工作环境是conda环境的scholar，相关工具都已经配置好了。如果需要安装新的工具，请使用conda相关的安装命令。

---

## 62. [2026-04-04T00:00:00Z]

请在每篇论文的citation抓取结束的时候返回一下总数或者按年的分布情况。另外，probe year的distribution有一个non-zero计数，这个名称是不是有问题？是指没有找到年份信息的计数吗？请确认一下。如果有需要做一下修改。

---

## 63. [2026-04-01T00:00:00Z]

还有个小问题要处理，我们在提取citation的时候，有一个条件是，当当前cache的citation总数超过scholar数目的时候，就停止抓取，改处理下一篇论文。这个逻辑本身没有问题，但是请修改成不要立刻终端，而是仍然处理完当前page的所有citation，否则这次抓取就有些浪费了。

---

## 64. [2026-04-01T00:00:00Z]

请不要使用team。之前说过，如果要使用team请跟我确认之后，创建team，然后执行。

---

## 65. [2026-04-01T00:00:00Z]

好的，那就做一个你认为合适的测试吧。

---

## 66. [2026-04-01T00:00:00Z]

帮我检查一下为什么会有从early 到latest year抓取，和反过来从latest到early抓取的两套逻辑？这个逻辑是不是可以简化简化？跟我讨论之后再决定是否要开始修改或者简化工作。

---

## 67. [2026-04-01T00:00:00Z]

好的，进一步分析一下吧

---

## 68. [2026-04-01T00:00:00Z]

昊的，那就做小的针对可读性、可维护性的更新吧。

---

## 69. [2026-04-01T00:00:00Z]

逻辑上是有点混乱，比如recheck-citation的时候，就不应该只看scholar新增的引用数量，而应该重新抓取引用。

---

## 70. [2026-04-01T00:00:00Z]

好的，请开始。

---

## 71. [2026-04-01T00:00:00Z]

帮我再检查一下还有没有类似的 recheck/update 语义混乱

---

## 72. [2026-04-01T00:00:00Z]

好的，请完成修改。

---

## 73. [2026-04-01T00:00:00Z]

好的，请提交一下git，并且完成user和worknotes的记录。

---

## 74. [2026-03-31T00:00:00Z]

请记住这两个文件要保持跟代码文件py一起更新并提交。

---

## 75. [2026-03-31T00:00:00Z]

我们已经初步完成了一个项目的开发，但是后续还是会需要对这个项目进行一些修改或者调整。请注意，将我和你讨论的输入记录在user.md里。把项目的主要思路（包括更新过程）记录在worknotes里。

---

## 76. [2026-03-31T00:00:00Z]

现在要处理一个问题，google scholar上对论文的记录是包括名称、作者和venue的，但是我们储存去重的时候，只是用了论文的名字，这导致我们的信息有大量的不一致。你看是否能够简便的处理一下？比如我们保存的论文信息包括title、venue/source之类的信息，他们都作为去重的判断，可以吗？

---

## 77. [2026-03-31T00:00:00Z]

修复一下user.md，原样记录我输入的内容即可，不需要做改写。如果有用户敏感信息可以删除。

---

## 78. [2026-03-31T00:00:00Z]

记得修复完成后提交。

---

## 79. [2026-03-31T00:00:00Z]

当然，请把缺失的输入补全。另外，我刚刚想到，我们probe year的时候记录下了引用随着年份的分布，这个信息也应该记录在文件里。下一次更新的时候，可以根据这个年份的分布有选择的进行更新。如果更新时某年份的引用数量，跟已经缓存的是一样的，那这一年就不需要再更新了。

---

## 80. [2026-03-31T00:00:00Z]

开始实现吧

---

## 81. [2026-04-01T00:00:00Z]

probe year的逻辑还需要检查一下，我发现存在没有在直方图上显示的年份也存在引用的情况。建议检查一下，直方图获得的引用总数是否等于scholar的引用总数。如果数字不对，那应该在直方图获取的信息基础上再进行扩展。比如start year至少应该是论文本身的year，end year可以一直到current year。

---

## 82. [2026-04-01T00:00:00Z]

好的，你说的很对，就按照这个修改。

---

## 83. [2026-04-01T00:00:00Z]

好的，可以更新和提交。

---

## 84. [2026-04-01T00:00:00Z]

请在程序进行抓取的过程中输出这些跟year相关的情况，作为日志信息。

---

## 85. [2026-04-02T00:00:00Z]

有个bug需要fix，Year 2023: fetching (cached=17, probe=17) 这个年份cached和probe的是一样的，是不是就不需要再抓取了？

---

## 86. [2026-04-02T00:00:00Z]

好的，我知道了，如果是probe的结果不一致，那确实需要考虑重新获取。

---

## 87. [2026-04-02T00:00:00Z]

我发现cached year summary的总数跟cached citation总数并不完全一样，是不是因为有些citation没有标记年份或者没有抓取到年份？如果这样的话，只要probe和cache的citation的总数是一致的，应该也算当前获取的引用是对的。

---

## 88. [2026-04-05T00:00:00Z]

那这样吧，我们放弃那些unyeard的citation，就以histogram的数量为准吧。也就是说，对year-based citation fetch来说，我们只要抓到那些有year信息的citation就行。scholar total和year histogram的差异，就认为是没有year的citation。这些citation只记录数量，不再尝试补抓。要更新相关的cache逻辑、状态判断和summary输出。

---

## 89. [2026-04-05T00:00:00Z]

记录信息的时候，把这几个数字都列出来，这样方便查看。包括：scholar total，year sum，cached total，cached year sum，dedup num

---

## 90. [2026-04-05T00:00:00Z]

请更新worknotes、user和提交git

---

## 91. [2026-04-02T00:00:00Z]

好的，请整理一下，另外日志输出的时候缩进有点太小，可以考虑变大一些，方便阅读。

---

## 92. [2026-04-02T00:00:00Z]

发现一个bug，为什么获取页面信息时候被block，通过输入验证码通过block之后又要请求同一个页面？[15:43:34] Probing citation year range (62s wait)...
      [15:44:36] Waiting 83s before request... [elapsed 25m25s, 0 new citations, 3 pages, 2 captcha solves]
      [15:46:00] Probe blocked (attempt 3): Cannot Fetch from Google Scholar.

---

## 93. [2026-04-02T00:00:00Z]

所以这个行为本身并没有什么问题？我给的curl并不能直接帮助代码访问那个页面吗？

---

## 94. [2026-04-02T00:00:00Z]

根据我的观察，本机注入cookie是有用的，其他设备注入的cookie可能没有用，你有什么办法可以解决吗？

---

## 95. [2026-04-02T00:00:00Z]

可以要求domain一致，我可以保证我尝试验证码使用的url和请求的domain完全一致。我希望即使是对不同设备给出的访问curl，也尽量利用其中的信息。请帮我确认一下这一点。程序的其他部分暂时不需要修改。

---

## 96. [2026-04-02T00:00:00Z]

好的，请做这个改动试一试

---

## 97. [2026-04-02T00:00:00Z]

好的，后续有机会我来测试一下，你的这个版本不会比之前有更多风险吧？

---

## 98. [2026-04-05T00:00:00Z]

这里为什么会有两次保存，请处理一下这个问题。

---

## 99. [2026-04-05T00:00:00Z]

你最好检查的再仔细一点，我发现并不是在年份在结束的时候会重复。[90] DCAR: Deep collaborative autoencoder for recommendation...
  Progress saved (90 citations, 90 new in this run)
  [91] A novel top-n recommendation approach based on conditio...
  Progress saved (91 citations, 91 new in this run)
      Pagination (page 6)
 而是每10个引用保存和每页面保存同时发生了。

---

## 100. [2026-04-05T00:00:00Z]

好的，请修复这个问题

---

## 101. [2026-04-08T00:00:00Z]

帮我加一个日志功能，将每次抓取时候的输出内容保存到日志里，日志名称带上时间标记。

---

## 102. [2026-04-08T00:00:00Z]

请更新上述功能。另，存在一些情况，模型是按照year抓取引用的，但是抓取下来的引用并没有year信息，这时候请补上。否则最终计数会有很大问题。

---

## 103. [2026-04-08T00:00:00Z]

另外，excel和json中的内容不一致，似乎有部分json文件的内容并没有被写到excel里，请检查对应流程。

---

## 104. [2026-04-08T00:00:00Z]

更新一下 work notes、user，然后提交 git

---

## 105. [2026-04-08T00:00:00Z]

如果scholarly返回的结构中有cites_id就用这个作为去重标准吧。也请把这个信息记录下来。

---

## 106. [2026-04-08T00:00:00Z]

所以现在的 complete_years是一种对当前抓取状态的控制？我们把他改个名字，叫做complete_years_in_current_run这样是不是语义会更清楚？这个变量只用于进行当前运行中断后恢复抓取的控制。那么是否重新抓取，主要看cache和probe即可。

---

## 107. [2026-04-09T00:00:00Z]

我看到这里抓取新数据的时候已经在替换原有数据了，但是抓取完毕之后的paper total数量似乎没有更新，请更新一下。

---

## 108. [2026-04-09T00:00:00Z]

既然我们已经以year未标注了，是否这样的情况就可以只对缺失citation的year进行抓取了？

---

## 109. [2026-04-09T00:00:00Z]

是的，我希望就这么做。probe-complete只作为一个状态标记，提示可能的风险即可。

---

## 110. [2026-04-09T00:00:00Z]

好的提交吧

---

## 111. [2026-04-09T00:00:00Z]

请撤回上一次提交，更新worknotes和user之后一起提交

---

## 112. [2026-04-10T00:00:00Z]

发现了一个死循环，请处理一下 Year summary: 6 years, total=132, years_with_citations=6, range=2021-2026 [2021:3, 2022:27, 2023:31, 2024:47, 2025:19, 2026:5], unyeared=3
  [20:39:43] Retrying with 135 cached citations from previous attempt
      [20:39:43] Waiting 52s before request... [elapsed 2h18m15s, 0 new citations, 82 pages, 1 captcha solves]
      Scholar year range probe: start_year = 2021 (from full histogram DOM, 6 year values found, total=132)
      Year histogram summary: 6 years, total=132, years_with_citations=6, range=2021-2026 [2021:3, 2022:27, 2023:31, 2024:47, 2025:19, 2026:5]
  Year-based plan: 2021-2026 (current-run completed=6)
    Direction: newest→oldest (update mode, incremental early stop enabled)
    Probe summary: 6 years, total=132, years_with_citations=6, range=2021-2026 [2021:3, 2022:27, 2023:31, 2024:47, 2025:19, 2026:5]
    Probe totals: scholar_total=132, year_sum=132, missing_from_histogram=0
    Cache summary: 6 years, total=132, years_with_citations=6, range=2021-2026 [2021:3, 2022:27, 2023:31, 2024:47, 2025:19, 2026:5]
    Cache totals: cached_total=135, cached_year_sum=132, cached_unyeared=3, dedup_num=0
    Fetch context: mode=incremental, probe_complete=True, prev_scholar=131, target=132, total_years=6
    Current-run completed years: 2021, 2022, 2023, 2024, 2025, 2026
    Partial resume points: none
    Selective refresh years: none
  Year fetch skipped: histogram-authoritative match (scholar_total=132, year_sum=132, cached_total=135, cached_year_sum=132, dedup_num=0)
  Done: 135 cached, 135 seen (Scholar: 132)
  Year summary: 6 years, total=132, years_with_citations=6, range=2021-2026 [2021:3, 2022:27, 2023:31, 2024:47, 2025:19, 2026:5], unyeared=3
  [20:40:37] Retrying with 135 cached citations from previous attempt
      [20:40:37] Waiting 61s before request... [elapsed 2h19m09s, 0 new citations, 83 pages, 1 captcha solves]
      Scholar year range probe: start_year = 2021 (from full histogram DOM, 6 year values found, total=132)
      Year histogram summary: 6 years, total=132, years_with_citations=6, range=2021-2026 [2021:3, 2022:27, 2023:31, 2024:47, 2025:19, 2026:5]
  Year-based plan: 2021-2026 (current-run completed=6)
    Direction: newest→oldest (update mode, incremental early stop enabled)
    Probe summary: 6 years, total=132, years_with_citations=6, range=2021-2026 [2021:3, 2022:27, 2023:31, 2024:47, 2025:19, 2026:5]
    Probe totals: scholar_total=132, year_sum=132, missing_from_histogram=0
    Cache summary: 6 years, total=132, years_with_citations=6, range=2021-2026 [2021:3, 2022:27, 2023:31, 2024:47, 2025:19, 2026:5]
    Cache totals: cached_total=135, cached_year_sum=132, cached_unyeared=3, dedup_num=0
    Fetch context: mode=incremental, probe_complete=True, prev_scholar=131, target=132, total_years=6
    Current-run completed years: 2021, 2022, 2023, 2024, 2025, 2026
    Partial resume points: none
    Selective refresh years: none
  Year fetch skipped: histogram-authoritative match (scholar_total=132, year_sum=132, cached_total=135, cached_year_sum=132, dedup_num=0)
  Done: 135 cached, 135 seen (Scholar: 132)
  Year summary: 6 years, total=132, years_with_citations=6, range=2021-2026 [2021:3, 2022:27, 2023:31, 2024:47, 2025:19, 2026:5], unyeared=3

---

## 113. [2026-04-10T00:00:00Z]

为什么测试要花这么长时间？

---

## 114. [2026-04-10T00:00:00Z]

你可以试一下，不过以后测试应该尽快结束，节约时间。

---

## 115. [2026-04-10T00:00:00Z]

请提交git，更新worknotes和user。

---

## 116. [2026-04-10T00:00:00Z]

[Request interrupted by user for tool use]

---

## 117. [2026-04-10T00:00:00Z]

继续检查一个问题，这里展示的情况下，是否只要针对性更新其中三年就可以了？Direction: oldest→newest (recheck mode, full year revalidation)
Probe summary: 6 years, total=130, years_with_citations=6, range=2021-2026 [2021:2, 2022:10, 2023:17, 2024:36, 2025:51, 2026:14]
Probe totals: scholar_total=131, year_sum=130, missing_from_histogram=1
Cache summary: 6 years, total=127, years_with_citations=6, range=2021-2026 [2021:2, 2022:9, 2023:17, 2024:35, 2025:51, 2026:13]
Cache totals: cached_total=129, cached_year_sum=124, cached_unyeared=5, dedup_num=0
Fetch context: mode=full-recheck, probe_complete=False, prev_scholar=129, target=130, total_years=6
Current-run completed years: none
Partial resume points: none
Selective refresh years: none

---

## 118. [2026-04-10T00:00:00Z]

我并没有手动打开recheck，这里recheck是怎么回事？

---

## 119. [2026-04-10T00:00:00Z]

那为什么这里会full-recheck呢？

---

## 120. [2026-04-10T00:00:00Z]

我找到了之前的一些日子，在selective refresh的时候也出了问题，Probe summary: 6 years, total=130, years_with_citations=6, range=2021-2026 [2021:2, 2022:10, 2023:17, 2024:36, 2025:51, 2026:14]
Probe totals: scholar_total=131, year_sum=130, missing_from_histogram=1
Cache summary: 6 years, total=124, years_with_citations=6, range=2021-2026 [2021:2, 2022:9, 2023:17, 2024:35, 2025:51, 2026:10]
Cache totals: cached_total=129, cached_year_sum=124, cached_unyeared=5, dedup_num=0
Fetch context: mode=incremental, probe_complete=False, prev_scholar=129, target=130, total_years=6
Current-run completed years: none
Partial resume points: none
Selective refresh years: 2022, 2024, 2026
  Year 2026: fetching (cached=10, probe=14)
  [21:46:32] Waiting 77s before request... [elapsed 6m33s, 0 new citations, 3 pages, 1 captcha solves]
[120] Enhancing IELTS writing automated scoring with M-LoRA f...
...
Year 2026: Found 3 new (Scholar increase: 1), skipping remaining years after current page
Done: 132 cached, 132 seen (Scholar: 131)

---

## 121. [2026-04-10T00:00:00Z]

是的，selective-refresh的时候不应该incremental early stop，这两套机制应该分开。selective-refresh之后，如果总数量还是不对，也就只能记录下来等待下一次更新了，不需要再进行重试了。请帮我更新一下代码。

---

## 122. [2026-04-10T00:00:00Z]

incremental early stop应该放在进行small citation number获取的时候。如果已经获取到超过scholar数量的总引用数，就可以停止了。除非强制刷新引用。

---

## 123. [2026-04-10T00:00:00Z]

[22:23:29] Retrying post-fetch reconciliation with in-memory citations
Done: 134 cached, 134 seen (Scholar: 131)
Year summary: 6 years, total=129, years_with_citations=6, range=2021-2026 [2021:2, 2022:10, 2023:17, 2024:36, 2025:50, 2026:14], unyeared=5
Refresh check: histogram_incomplete (scholar_total=131, year_sum=130, cached_total=134, cached_year_sum=129, dedup_num=0)
这又发生了一次死循环，检查一下这个问题是否之前已经fix了。

---

## 124. [2026-04-10T00:00:00Z]

[22:23:29] Retrying post-fetch reconciliation with in-memory citations
Done: 134 cached, 134 seen (Scholar: 131)
Year summary: 6 years, total=129, years_with_citations=6, range=2021-2026 [2021:2, 2022:10, 2023:17, 2024:36, 2025:50, 2026:14], unyeared=5
Refresh check: histogram_incomplete (scholar_total=131, year_sum=130, cached_total=134, cached_year_sum=129, dedup_num=0)
[22:23:29] Retrying post-fetch reconciliation with in-memory citations
...
这样的日志一直重复出现。

---

## 125. [2026-04-10T00:00:00Z]

[23:20:24] Retrying post-fetch reconciliation with in-memory citations
  Done: 46 cached, 46 seen (Scholar: 46)
  Year summary: 9 years, total=45, years_with_citations=9, range=2017-2025 [2017:1, 2018:11, 2019:10, 2020:8, ..., 2022:5, 2023:3, 2024:2, 2025:1], unyeared=1
  Refresh check: histogram_incomplete (scholar_total=46, year_sum=0, cached_total=46, cached_year_sum=45, dedup_num=0)
  [23:20:24] Retrying post-fetch reconciliation with in-memory citations
  Done: 46 cached, 46 seen (Scholar: 46)
  Year summary: 9 years, total=45, years_with_citations=9, range=2017-2025 [2017:1, 2018:11, 2019:10, 2020:8, ..., 2022:5, 2023:3, 2024:2, 2025:1], unyeared=1
  Refresh check: histogram_incomplete (scholar_total=46, year_sum=0, cached_total=46, cached_year_sum=45, dedup_num=0)
  [23:20:24] Retrying post-fetch reconciliation with in-memory citations
  我觉得仍然不对。这是在smallyear部分产生的。你再确认一下吧。

---

## 126. [2026-04-10T00:00:00Z]

而且我觉得scholar_total=46，cached_total=46, cached_year_sum=45， unyeared=1，应该也算是获取完毕了吧？

---

## 127. [2026-04-10T00:00:00Z]

请完成上述更新

---

## 128. [2026-04-10T00:00:00Z]

你在测试什么，怎么跑了3.7GB？

---

## 129. [2026-04-10T00:00:00Z]

是的，不能在发生类似的情况，否则会消耗大量的token

---

## 130. [2026-04-10T00:00:00Z]

[39/232] Combining character and word information in neural mach...
  first fetch
    Direct fetch mode: no year probe, summary shown after fetch
      [23:37:25] Waiting 88s before request... [elapsed 11m17s, 44 new citations, 7 pages, 1 captcha solves]
  [1] Neural machine translation: A review of methods, resour...
  Direct fetch: recovered Scholar increase (45 >= 44), stopping early
    Probe summary: none
    Probe totals: scholar_total=44, year_sum=0, missing_from_histogram=?
    Cache summary: 1 years, total=1, years_with_citations=1, range=2020-2020 [2020:1]
    Cache totals: cached_total=1, cached_year_sum=1, cached_unyeared=0, dedup_num=0
  Done: 1 cached, 1 seen (Scholar: 44)
 这个地方出问题了。为什么只抓到1个引用就停止了？这是first fetch。

---

## 131. [2026-04-10T00:00:00Z]

更新和提交吧

---

## 132. [2026-04-10T00:00:00Z]

[39/232] Combining character and word information in neural mach... -> cached (1 citations)
[40/232] Efficientrag: Efficient retriever for multi-hop questio... -> cached (1 citations)
为什么这些缓存数量远小于scholar数量的不被更新？他们的scholar citation应该是44左右。

---

## 133. [2026-04-10T00:00:00Z]

为什么update user.md总是会出现错误？

---

## 134. [2026-04-10T00:00:00Z]

但是user.md应该还是有不少没有更新的消息，你再帮我查一下，确认一下。

---

## 135. [2026-04-10T00:00:00Z]

好的，继续解决cached论文1，但是没有被更新的问题

---

## 136. [2026-04-10T00:00:00Z]

Year summary: 7 years, total=38, years_with_citations=7, range=2019-2025 [2019:3, 2020:10, 2021:6, 2022:10, 2023:4, 2024:3, 2025:2]
Refresh check: histogram_incomplete (scholar_total=38, year_sum=0, cached_total=38, cached_year_sum=38, dedup_num=0)
Histogram is incomplete; recording current results without escalation
这数量不是对的吗？

---

## 137. [2026-04-10T00:00:00Z]

好的，修改代码并完成更新。

---

## 138. [2026-04-10T00:00:00Z]

之前讨论过，probe得到year histogram，如果有一些unyeared我们就放弃这部分，如果cached的year histogram和probe的一致，也应该视为complete。

---

## 139. [2026-04-10T00:00:00Z]

Done: 25 cached, 25 seen (Scholar: 25)
Year summary: 8 years, total=23, years_with_citations=8, range=2017-2024 [2017:2, 2018:8, 2019:4, 2020:2, 2021:4, 2022:1, 2023:1, 2024:1], unyeared=2
Refresh check: histogram_incomplete (scholar_total=25, year_sum=0, cached_total=25, cached_year_sum=23, dedup_num=0)
类似这样，没有probe year的，应该把cached year sum和cached unyeard的总数跟scholar总数对应匹配，因为此时不存在probe的year sum（程序中设为了0）。

---

## 140. [2026-04-10T00:00:00Z]

你描述了三个条件，我觉得应该是两条，且应用范围应该明确。其中第一个是year histogram一致，这是按照year抓取的判断完整的标准；第二条 cached_total == scholar_total作为small的判断标准，我觉得就可以了。注意year histogram的比较是逐年比较。small的比较是整体比较（含unyeared）。

---

## 141. [2026-04-11T00:00:00Z]

好的

---

## 142. [2026-04-11T00:00:00Z]

要整理更新worknotes 、user，如果有需要，还要更新readme。


---

## 143. [2026-04-11T10:22:00Z]

为什么还有这个bug！ [10:11:31] Retrying post-fetch reconciliation with in-memory citations
Done: 163 cached, 163 seen (Scholar: 163)
Year summary: 8 years, total=161, years_with_citations=8, range=2019-2026 [2019:2, 2020:20, 2021:29, 2022:31, 2023:24, 2024:27, 2025:25, 2026:3], unyeared=2
[10:11:31] Retrying post-fetch reconciliation with in-memory citations
Done: 163 cached, 163 seen (Scholar: 163)
Year summary: 8 years, total=161, years_with_citations=8, range=2019-2026 [2019:2, 2020:20, 2021:29, 2022:31, 2023:24, 2024:27, 2025:25, 2026:3], unyeared=2
[10:11:31] Retrying post-fetch reconciliation with in-memory citations
Done: 163 cached, 163 seen (Scholar: 163)
Year summary: 8 years, total=161, years_with_citations=8, range=2019-2026 [2019:2, 2020:20, 2021:29, 2022:31, 2023:24, 2024:27, 2025:25, 2026:3], unyeared=2
[10:11:31] Retrying post-fetch reconciliation with in-memory citations

---

## 144. [2026-04-11T10:22:30Z]

那post-fetch为什么会出异常？

---

## 145. [2026-04-11T10:23:00Z]

是的，应该打印一下异常内容

---

## 146. [2026-04-11T10:24:00Z]

在刚进入抓取的时候请也打印一下抓取的目标，现在只呈现了resume和cache的数量

---

## 147. [2026-04-11T10:25:00Z]

请更新相关文档并提交git

---

## 148. [2026-04-11T10:32:00Z]

这里为什么明明是106 v.s. 109，log会说109>=109并且early stop了？什么地方搞错了？

---

## 149. [2026-04-11T10:33:00Z]

[106] Utilizing Text Structure for Information Extraction...
Direct fetch: reached target (109 >= 109), stopping early
  Probe summary: none
  Probe totals: scholar_total=109, year_sum=0, missing_from_histogram=?
  Cache summary: 7 years, total=104, years_with_citations=7, range=2020-2026 [2020:5, 2021:14, 2022:21, 2023:23, 2024:17, 2025:23, 2026:1]
  Cache totals: cached_total=106, cached_year_sum=104, cached_unyeared=2, dedup_num=0
Done: 106 cached, 106 seen (Scholar: 109)

---

## 150. [2026-04-11T10:34:00Z]

但是一共引用计数才到106，为什么materialized_total会是109？我看了一下，也没有dedup

---

## 151. [2026-04-11T10:35:00Z]

好的，检查一下这个问题。引用应该以最新scholar上更新内容为准。

---

## 152. [2026-04-11T10:36:00Z]

肯定是什么地方的计数出问题了。

---

## 153. [2026-04-11T10:50:00Z]

请在log里把每次访问的url打出来，方便检查。

---

## 154. [2026-04-11T10:52:00Z]

好的

## 155. [2026-04-13T00:00:00.000Z]

好的，可以更新notes、user和提交了。

---

## 156. [2026-04-13T00:00:00.000Z]

按照之前的约定，这个应该已经算是抓取成功了吧？Probe totals: scholar_total=1335, year_sum=1328, missing_from_histogram=7

Probe summary: 9 years, total=1328, years_with_citations=9, range=2018-2026 [2018:38, 2019:107, 2020:156, 2021:219, ..., 2023:213, 2024:175, 2025:178, 2026:29]
    Probe totals: scholar_total=1335, year_sum=1328, missing_from_histogram=7
    Cache summary: 10 years, total=1299, years_with_citations=10, range=2017-2026 [2017:3, 2018:38, 2019:107, 2020:156, ..., 2023:194, 2024:172, 2025:171, 2026:27]
    Cache totals: cached_total=1299, cached_year_sum=1299, cached_unyeared=0, dedup_num=0
    Fetch context: mode=incremental, probe_complete=False, prev_scholar=1335, target=1328, total_years=10
    Current-run completed years: 2018, 2019, 2020, 2021, 2022


Done: 1330 cached, 1331 seen, 1 dupes (Scholar: 1335)
  Year summary: 10 years, total=1330, years_with_citations=10, range=2017-2026 [2017:3, 2018:38, 2019:107, 2020:156, ..., 2023:213, 2024:175, 2025:177, 2026:29]
  Refresh check: histogram_incomplete (scholar_total=1335, year_sum=1328, cached_total=1330, cached_year_sum=1330, dedup_num=1)
  Histogram is incomplete; recording current results without escalation

---

## 157. [2026-04-13T00:00:00.000Z]

所以下次抓取，如果引用总数不变，这篇论文应该不需要更新了对吧？

---

## 158. [2026-04-13T00:00:00.000Z]

不好意思，我忘记了unyear，所以在year based条件下，上一轮如果满足 seen >= scholar total - scholar unyeared，那就应该不更新。

---

## 159. [2026-04-13T00:00:00.000Z]

类似的，在direct fetch时，如果上一轮 seen >= scholar total，那下一轮如果scholar total没有变化，可以不用更新。

---

## 160. [2026-04-13T00:00:00.000Z]

请检查一下代码里的实现，更新到跟这个口径一致。

---

## 161. [2026-04-13T00:00:00.000Z]

请更新相关材料，包括user.md, worknotes.md 如果有必要的话更新一下readme，然后git提交。

---

## 162. [2026-04-14T00:00:00.000Z]

这里也出问题了，怎么把上一篇论文的cache histogram用到下一篇论文里了：

Year summary: 10 years, total=1330, years_with_citations=10, range=2017-2026 [2017:3, 2018:38, 2019:107, 2020:156, ..., 2023:213, 2024:175, 2025:177, 2026:29]
  Refresh check: histogram_incomplete (scholar_total=1335, year_sum=1328, cached_total=1330, cached_year_sum=1330, dedup_num=1)
  Histogram is incomplete; recording current results without escalation
  [19:54:31] Waiting 65s before next paper... [elapsed 11h43m03s, 32 new citations, 91 pages, 2 captcha solves]
[2/232] xxxx
  update (990 cached, citations 963 -> 964; drop cached unyeared before refresh)

      [19:55:36] Waiting 83s before request... [elapsed 11h44m08s, 32 new citations, 92 pages, 2 captcha solves]
      Scholar year range probe: histogram incomplete (hist_total=956, scholar_total=964), using conservative start_year = 2017
      Year histogram summary: 10 years, total=956, years_with_citations=10, range=2017-2026 [2017:10, 2018:148, 2019:175, 2020:138, ..., 2023:84, 2024:78, 2025:58, 2026:17]
      Conservative year traversal: pub_year=2017 (pub_year fallback not needed)
  Year-based plan: 2017-2026 (current-run completed=0)
    Direction: oldest→newest (recheck mode, full year revalidation)
    Probe summary: 10 years, total=956, years_with_citations=10, range=2017-2026 [2017:10, 2018:148, 2019:175, 2020:138, ..., 2023:84, 2024:78, 2025:58, 2026:17]
    Probe totals: scholar_total=964, year_sum=956, missing_from_histogram=8
    Cache summary: 10 years, total=1330, years_with_citations=10, range=2017-2026 [2017:3, 2018:38, 2019:107, 2020:156, ..., 2023:213, 2024:175, 2025:177, 2026:29]
    Cache totals: cached_total=922, cached_year_sum=922, cached_unyeared=0, dedup_num=0
    Fetch context: mode=incremental, probe_complete=False, prev_scholar=963, target=956, total_years=10

---

## 163. [2026-04-14T00:00:00.000Z]

再处理一个小问题再一起提交：scholar的翻页都是以10个citation为单位的，如果当前请求返回不满10个，就不用再请求下一页了。比如下面这个对start=148的请求是很奇怪的。[23:15:26] Waiting 63s before request... [elapsed 28m46s, 0 new citations, 17 pages, 1 captcha solves]
[926] Text Simplification without Simplified Corpora...
[927] System description of Supervised and Unsupervised Neura...
[928] Character vs Subword-level models in Neural Machine Tra...
[929] D3. 4: Final report on inflection and word formation...
[930] Neuronale Textklassifikation mittels Wissen aus der mas...
[931] On Internal Language Representations in Deep Learning: ...
[932] Exploring Cross-lingual Summarization and Machine Trans...
[933] Pre-GDR TAL-” Multilinguisme, multiplicité des langues”...
      Year 2018: retrying from position 148

---

## 164. [2026-04-14T00:00:00.000Z]

你可能没理解我的意思，我们不应该发送start=2这样的请求，这跟web的翻页机制是冲突的。我们发送的请求里start就应该是10的整数倍。

---

## 165. [2026-04-14T00:00:00.000Z]

如果之前抓取到148，那要resume应该从140开始吧。你觉得呢？

---

## 166. [2026-04-14T00:00:00.000Z]

也不需要跳过前8条，我们已经有去重机制了，正常处理就好。

---

## 167. [2026-04-14T00:00:00.000Z]

如果某页请求返回的结果不足10条，那就不用再请求下一页了。

---

## 168. [2026-04-14T00:00:00.000Z]

哦，不对，如果重复抓了同样的内容，dedup的计数会有问题，那resume from 148的时候，确实应该取start=140，然后再从第9条开始继续。你能不能告诉我什么时候回resume from 148？

---

## 169. [2026-04-14T00:00:00.000Z]

Year 2026: retrying from position 17 这个retrying是什么意思？

---

## 170. [2026-04-14T00:00:00.000Z]

先解决之前的问题，然后这是个什么错误？ Error (attempt 3, total pages: 152, new citations: 22): 'num_citations'

---

## 171. [2026-04-14T00:00:00.000Z]

我也不太理解为什么会在direct fetch的时候先尝试访问一个start=70的url   Direct fetch mode: no year probe, summary shown after fetch
    Direct fetch target: scholar_total=120, prev_scholar=121, cached_total=114, allow_early_stop=True
  [2026-04-14 09:58:20] Error (attempt 3, total pages: 152, new citations: 22): 'num_citations'

  ==============================================================
  Captcha / block detected. Resolve it manually:
  1. Open this URL in your browser:
       https://scholar.google.com/scholar?as_ylo=2026&as_yhi=2026&hl=en&as_sdt=2005&sciodt=0,5&cites=xxx&scipsc=&start=70

---

## 172. [2026-04-14T00:00:00.000Z]

我们在direct fetch中建立了一套跟scholar_total、seen、dedup、cached_total相关的判定机制，现在请把这套机制应用到year-based fetch中，以每年为一个单位，也进行类似的比较和判定，用来决定当年是否抓取完成，以及是否需要更新抓取。

---

## 173. [2026-04-14T00:00:00.000Z]

在每个年份，seen >= scholar 可以判定为已经完成。cached应该为seen-dedup，对吧？

---

## 174. [2026-04-14T00:00:00.000Z]

请在抓取结束的时候输出一下相关的情况，包括按年的比较情况和direct fetch的情况

---

## 175. [2026-04-14T00:00:00.000Z]

做好了吗？

---

## 176. [2026-04-14T00:00:00.000Z]

好的，请赶快完成。你停了很长时间。

---

## 177. [2026-04-14T00:00:00.000Z]

好的，更新相关资料并且提交。

---

## 178. [2026-04-14T00:00:00.000Z]

这里又出现了save的bug，我们之前说过不要按照每10个citation来保存，而是在每个页面获取完毕之后保存。

     [100] Learning to identify and encode entities with deep lear...
       Progress saved (100 citations, 5 new in this run)
       [101] 生物医学事件触发词识别研究....
       [102] Um mÃ© todo adaptativo para anÃ¡ lise sintÃ¡ tica do Po...
       [dedup] Skipping duplicate: From Genesis to Creole language: Transfer Learning... (ACM Transactions on Asian and Low …, 2010)
               Existing: From genesis to creole language: Transfer learning (ACM Transactions on Asian and Low …, 2019)
       [103] Neural Techniques for German Dependency Parsing...
       [104] Method for semantic recognition and electronic device...
       [105] Conversion and Exploitation of Dependency Treebanks wit...
       [106] Recursive LSTM Tree Representation for Arc-Standard Tra...
       [107] Deep learning applications for transition-based depende...
       [108] Transition-Based Dependency Parsing with Neural Network...
           Pagination (page 12)
           Request URL: xxx
           [13:59:12] Waiting 71s before request... [elapsed 1h44m51s, 5 new citations, 36 pages, 1 captcha solves]
       [109] Structured learning with latent variables: theory and a...
       [110] Evaluating Globally Normalized Transition Based Neural ...
       Progress saved (110 citations, 5 new in this run)
       [111] Parsing with Recurrent Neural Networks...
       [112] Structured Learning with Inexact Search: Advances in Sh...
       [113] SLDP: Sequence learning dependency parsing model using ...
       [114] Evaluating a Deterministic Shift-Reduce Neural Parser f...

这里也不对，请以页面上所有论文为抓取单位，没处理完毕不应该停止。这里第5页应该有8篇论文，怎么能抓到1个就停止呢？这里的增量计数好像不对。另外，即使这个抓到增量就early stop的处理，也应该是以页面为单位进行才对。

     [40] Designing Reliable Language Models...
       Progress saved (40 citations, 16 new in this run)
           Pagination (page 5)
           Request URL: https://scholar.google.com/scholar?start=40&hl=en&as_sdt=2005&sciodt=0,5&cites=7114138798796717484&scipsc= (referer: https://scholar.google.com/scholar?start=30&hl=en&as_sdt=2005&sciodt=0,5&cites=7114138798796717484&scipsc=)
           [14:37:47] Waiting 71s before request... [elapsed 2h23m26s, 16 new citations, 58 pages, 1 captcha solves]
       [41] CaTS: Calibrated Test-Time Scaling for Efficient LLM Re...
       Direct fetch: recovered Scholar increase (1 >= 1), stopping early
         Probe summary: none
         Probe totals: scholar_total=48, year_sum=0, missing_from_histogram=?
         Cache summary: 3 years, total=40, years_with_citations=3, range=2024-2026 [2024:3, 2025:30, 2026:7]
         Cache totals: cached_total=41, cached_year_sum=40, cached_unyeared=1, dedup_num=0
         Direct fetch totals: reported_total=48, yielded_total=41, seen_total=41

---

## 179. [2026-04-14T00:00:00.000Z]

direct offset是用来干什么的？

---

## 180. [2026-04-14T00:00:00.000Z]

这个地方显然不对，这一轮从40之后又取得了7个引用，计算总数应该是47，而不是7。此外，这里按照以往的机制，应该从头进行direct fetch，为什么是从40开始的？
[Request interrupted by user]
[18:37:50] Retrying with injected cookies (attempt 2)...
  [18:37:50] Retrying with 46 cached citations from previous attempt (direct offset=41)
    Direct fetch mode: no year probe, summary shown after fetch
    Direct fetch target: scholar_total=48, prev_scholar=48, cached_total=46, allow_early_stop=True (direct offset=41)
      Request URL: https://scholar.google.com/scholar?oi=bibs&hl=en&cites=7114138798796717484&start=40 (referer: https://scholar.google.com/citations?user=HF3-E9kAAAAJ&hl=en)
      [18:37:50] Waiting 83s before request... [elapsed 1m56s, 0 new citations, 2 pages, 1 captcha solves]
  [1] Beyond Surface Alignment: Grounding the Dynamics of Sit...
  [2] What about our bug?: a study on the responsiveness of p...
  [3] Semantic analysis of early stage startups: a framework ...
  [4] Beyond Next-Token Prediction: Diffusion vs. Autoregress...
  [5] HumanSet Theory: A Set-Theoretic Framework for Modeling...
  [6] Generative Ai as a Fuzzy Validation Partner: A Perspect...
  [7] AI 基于韩国文学翻译策略探索...
  Progress saved (7 citations, 2 new in this run)
    Probe summary: none
    Probe totals: scholar_total=48, year_sum=0, missing_from_histogram=?
    Cache summary: 3 years, total=5, years_with_citations=3, range=2024-2026 [2024:1, 2025:3, 2026:1]
    Cache totals: cached_total=7, cached_year_sum=5, cached_unyeared=2, dedup_num=0
    Direct fetch totals: reported_total=48, yielded_total=7, seen_total=7
    Direct fetch under-fetched (reported_total=48, yielded_total=7, seen_total=7, dedup_num=0, gap=41, termination=iterator_exhausted)

---

## 181. [2026-04-14T00:00:00.000Z]

所以我不建议再使用状态字段了，我们应该根据实际约定的计数值来控制程序的流程，你看是不是可以修改一下。

---

## 182. [2026-04-14T00:00:00.000Z]

好的，请完成后续工作

---

## 183. [2026-04-14T00:00:00.000Z]

[15/232] Latent opinions transfer network for target-oriented op...
  resume (109 cached, fetching remaining)
    Direct fetch mode: no year probe, summary shown after fetch
    Direct fetch target: scholar_total=109, prev_scholar=109, cached_total=109, allow_early_stop=True
跟之前提到一样的问题，这里为什么要fetch？
[11] Question-driven span labeling model for aspect–opinion ...
[12] Dual-enhanced generative model with graph attention net...
[13] Deriving customer preferences for hotels based on aspec...
[14] Syntax-enhanced aspect-based sentiment analysis with mu...
[15] A span-sharing joint extraction framework for harvestin...
[16] Span-based dependency-enhanced graph convolutional netw...
[17] A semantically enhanced dual encoder for aspect sentime...
[18] GeDa: Improving training data with large language model...
[19] Dual graph convolutional networks integrating affective...
Progress saved (19 citations, 19 new in this run)
[20] Unified ABSA via annotation-decoupled multi-task instru...
Progress saved (20 citations, 19 new in this run)
这里仍然出现了在同一个页面的10个引用中保存了两次的情况。

---

## 184. [2026-04-15T00:00:00.000Z]

我们在上一次更新里不是说了，不再使用状态标记，而是使用实际数量进行判断吗？

---

## 185. [2026-04-15T00:00:00.000Z]

再检查一下代码有没有类似的问题吧。

---

## 186. [2026-04-15T00:00:00.000Z]

把当前 pub['num_citations'] 和
  cache 里的 num_citations_on_scholar 取 max    这是不是因为我们要在抓取完之后更新profile里的citation数量啊？有可能抓取的时候这个数量变大了。

---

## 187. [2026-04-15T00:00:00.000Z]

好的，请修改吧

---

## 188. [2026-04-15T00:00:00.000Z]

好的，记录并提交。

---

## 189. [2026-04-14T00:00:00.000Z]

我想重构一下当前的代码，请你帮我设计一下，是否可以把当前代码拆成几个相对独立的部分，我准备把它们写在不同的文件里，以后我们可以针对每个部分进行更新和修复。

---

## 190. [2026-04-14T00:00:00.000Z]

好的，请开始重构

---

## 191. [2026-04-14T00:00:00.000Z]

请继续之前的工作

---

## 192. [2026-04-14T00:00:00.000Z]

请按照之前的计划进一步重构代码。对了，在此之前，请开辟一个新的git分支用来做这件事情。上一次main上的提交最好也转到新的分支上。

---

## 193. [2026-04-14T00:00:00.000Z]

继续执行。请把代码都放到统一的文件夹下面吧，方便管理。

---

## 194. [2026-04-14T00:00:00.000Z]

测试文件也有好几千行，建议也进行一些划分和管理。

---

## 195. [2026-04-14T00:00:00.000Z]

我们还可以做进一步的重构吗？

---

## 196. [2026-04-14T00:00:00.000Z]

先把低风险的几个拆分一下吧。1、2、4、5。

---

## 197. [2026-04-14T00:00:00.000Z]

还能继续重构吗？是不是把citation fetch也从程序主体中分离出来？

---

## 198. [2026-04-14T00:00:00.000Z]

请继续处理

---

## 199. [2026-04-14T00:00:00.000Z]

从测试的角度，我之前在某个git版本中删除了一个测试文件，你能不能找出来看看，是否还有一些有价值的测试用例？

---

## 200. [2026-04-14T00:00:00.000Z]

好像也不是很必要。这样的话，请继续整理一下当前项目的文件结构，说明每个文件的功能，并把相关信息妥善保存为项目的基本信息。

---

## 201. [2026-04-15T00:00:00.000Z]

帮我更新一下这个项目抓取的行为控制：做成三层的选择：1. 正常抓取（根据scholar前后的变化判断，只对scholar变化的样本进行抓取，具体怎么抓通过检查cached和scholar的数量一致情况决定） 2. 强制检查（不管scholar的状态变没变，检查cached和scholar数量是否一致，决定是否抓取） 3. 强制重新抓取（清空对应论文的cache，重新下载）

---

## 202. [2026-04-15T00:00:00.000Z]

请解释一下现在的宽、严两种标准

---

## 203. [2026-04-15T00:00:00.000Z]

我的决定是：默认执行现在的宽标准。用一个参数--rough-scan 来执行选项A跳过的逻辑，也就是scholar数量不变就不处理。严标准是用cached和scholar总数比较，现在这个方案已经被废弃了。

---

## 204. [2026-04-15T00:00:00.000Z]

方案C（--fetch-mode 枚举）

---

## 205. [2026-04-15T00:00:00.000Z]

确认（设计方案）

---

## 206. [2026-04-15T00:00:00.000Z]

执行吧

---

## 207. [2026-04-15T00:00:00.000Z]

2（内联执行）

---

## 208. [2026-04-15T00:00:00.000Z]

这个更新完成之后做一下代码的简化：/simplify

---

## 209. [2026-04-15T00:00:00.000Z]

为什么我开始运行的时候，访问profile页面正常，但首次访问citation页面都会被阻止？我在浏览器打开的时候并不需要输入验证码。这里是不是我们什么流程做的不好？

---

## 210. [2026-04-15T00:00:00.000Z]

我倾向于更彻底的方案（共享 HTTP/2 session）

---

## 211. [2026-04-15T00:00:00.000Z]

把normal model检测里面的条件 seen >= scholar total 改为等于

---

## 212. [2026-04-15T00:00:00.000Z]

这个任务完成之后帮我清理一下项目中没有用的代码，或者是因为历史原因遗留但是不再使用的代码。记得帮我更新worknotes、user和readme文件。

---

## 213. [2026-04-15T00:00:00.000Z]

有个小bug： Pagination (page 14)
      [23:54:59] Mandatory break after 16 pages (5.8 min)... [elapsed 23m29s, 0 new citations, 2 pages, 1 captcha solves] 方括号中的日志，好像pages数量没有更新

---

## 214. [2026-04-15T00:00:00.000Z]

这里的数字也有些问题。pagination之后扩号里的数字好像在每次输入验证码的时候会重新计数，每篇论文也会重新计数，建议就按照论文计数，输入验证码不要清零。这样它跟url里面的start就能对应上了。

---

## 215. [2026-04-15T00:00:00.000Z]

有一些关于日志的问题：

问题1：Probe summary 中间有省略号，不方便查看。

问题2：Year fetch comparisons 中间有省略号且没有换行，建议换行增强可读性。

问题3：Year compare 中 dedup=1，但汇总里没有记录。

---

## 216. [2026-04-15T00:00:00.000Z]

如果抓取的内容是相同的，为什么两次结果会不一样？另外，我们在一次程序运行中不需要重复抓两遍，这个请确认一下。如果一次没抓到，记录下来就可以了。

---

## 217. [2026-04-15T00:00:00.000Z]

但是我看到了当前这一轮访问2025确实有一个dedup啊，不是之前的pass吧。是不是我们说的pass不一样？继续

---

## 218. [2026-04-15T00:00:00.000Z]

那必须保证最后汇总结果的时候使用的是本次的结果。

---

## 219. [2026-04-15T00:00:00.000Z]

检查一下为什么会出现year probe没有发生的情况？（Probe summary: none 但明明有 probe 日志）

---

## 220. [2026-04-15T00:00:00.000Z]

是不是可以考虑都保存在ctx里，多个副本本来就容易出问题

---

## 221. [2026-04-15T00:00:00.000Z]

请更新相关的说明文件

---

## 222. [2026-04-16T00:00:00.000Z]

这里内容有些重复，请解释一下refresh check是干嘛的。另外，year fetch comparison不需要输出两次吧。继续

---

## 223. [2026-04-16T00:00:00.000Z]

好像refresh check的作用不明显？抓取的时候就是对着scholar的数据进行核对的。是不是可以不用refresh check？你觉得呢？

---

## 224. [2026-04-16T00:00:00.000Z]

全部去掉吧

---

## 225. [2026-04-16T00:00:00.000Z]

为什么模型会有这样的状态，这个跟外部传入参数指定的状态好像不一致？mode=incremental

---

## 226. [2026-04-16T00:00:00.000Z]

你列的这四个状态，跟我们在模型参数指定的状态好像没有对应关系？

---

## 227. [2026-04-16T00:00:00.000Z]

那update和resume的具体行为是什么？跟首次抓取有什么区别？

---

## 228. [2026-04-16T00:00:00.000Z]

请把resume和update合并，行为是丢弃无年份标记的cached citations，然后按照年份的probe结果和当前缓存结果决定抓取哪些年（当前年份的previous seen == previous scholar total，且 scholar total没变的不抓取）。注意，按年抓取到的引用如果其自身没有年份标记的，请标上当前的年份。

---

## 229. [2026-04-16T00:00:00.000Z]

我们之前更新了策略，不再管probe_complete了。按照year probe的时候，就以有year histogram数字的年份为准，其他的citation不一致不认为是抓取问题。（放弃那些不在histogram中的引用）

---

## 230. [2026-04-16T00:00:00.000Z]

不再使用probe_complete作为判断条件，只是输出提示一下用户存在这个情况就可以了。没有用的地方可以删掉了。

---

## 231. [2026-04-16T00:00:00.000Z]

逐年判断的时候，主要以seen为判断标准，cached数量可能是seen-dedup。

---

## 232. [2026-04-16T00:00:00.000Z]

seen、dedup应该是在抓取时候会记录的。seen=cached+dedup是应该保持的关系。请继续处理。

---

## 233. [2026-04-16T00:00:00.000Z]

请更新相关文档

---

## 234. [2026-04-16T00:00:00.000Z]

帮我检查一下，在direct fetch的时候也应该是几乎一致的策略

---

## 235. [2026-04-16T00:00:00.000Z]

首次抓取也不一定是year模式，应该是根据引用数目判断的

---

## 236. [2026-04-16T00:00:00.000Z]

修改一些小的地方。一个是这里pagination，修改为针对当前抓取的计数，在year-based的情况下，每个year刷新一次计数。direct fetch的情况下就是对整个论文的page计数。二是，翻页过程的log就不要显示referer了，默认是上一页的url，如果是跳转到新的内容但是设置了referer，再显示出来。

---

## 237. [2026-04-16T00:00:00.000Z]

这里有些问题，1. 在第一遍year结果统计的时候，按照year累加，seen总数是653，dedup的总数是2，这个应该更新到总数量里。2. 为什么又有一个year fetch comparisons，而且里面的数字跟第一遍不同？第一遍数字是真实抓取的记录，第二遍的数字是哪里来的？

---

## 238. [2026-04-16T00:00:00.000Z]

对于year fetch，每个year的当前数据是真实的，应该以他们为依据。每次如果更新了部分year，就以那些year的统计数据代替原先cache的数据。总和仍然应该以这些数据相加得到。所以cache里不要保存这些汇总数据，需要用的时候再用当前数据加出来即可。否则容易出现数据的版本不一致。

---

## 239. [2026-04-16T00:00:00.000Z]

显然不应该把历史所有run的dedup加在一起。

---

## 240. [2026-04-16T00:00:00.000Z]

更新相关文档

---

## 241. [2026-04-16T00:00:00.000Z]

这里也不对，上次运行已经做过一次657->656了，为什么又出现了一次？这次的记录的scholar引用就应该是657了。不对，你说反了，scholar citation原来是656，上次运行抓取程序的时候已经是657了。我问的是为什么这次还会显示657，相对于上次运行，这个计数应该没有变化才对。

---

## 242. [2026-04-16T00:00:00.000Z]

好的，我选3吧（删除 live citation count promotion 机制）

---

## 243. [2026-04-16T00:00:00.000Z]

我记得之前有次给了明确的指令就是每次更新year-based fetch的时候先drop unyeared。你帮我查一下呢。继续完成。

---

## 244. [2026-04-17T00:00:00.000Z]

Scholar year range probe: histogram incomplete 这个日志里，请在year probe的时候说明unyeared数量。在year-based fetch过程中，某一年跳过抓取条件是seen == probe count，但如果开始抓取了，不要因为seen >= probe count提前中止。对于year-based fetch，如果每一年都满足跳过抓取的条件，则这篇论文不需要重新抓取，这个时候从总数上看，应该是seen == scholar total - scholar unyeared，也就是seen = histogram total。

---

## 245. [2026-04-17T00:00:00.000Z]

fast-path是指什么？

---

## 246. [2026-04-17T00:00:00.000Z]

这里direct fetch最后两行总结有点重复了。在最后done计数的时候，seen应该是7不是6。最后注意调整一下 Prior run diagnostics后面内容的缩进

---

## 247. [2026-04-17T00:00:00.000Z]

更新一下文档

---

## 248. [2026-04-17T00:00:00.000Z]

请注意一下两个start的位置不同，你能不能根据这个检查一下？请修一下这里的缩进：Pagination (page 18) / Request URL: ...

（year fetch 日志中，引用条目 `[count]` 和 `[dedup]` 用了 2 格缩进，与周围的 `Pagination`/`Request URL`/`Year N:` 的 6 格缩进不一致，需要统一）

---

## 249. [2026-04-17T00:00:00.000Z]

刚刚讨论过，如果第一次抓取成功了，就应该退出循环了，为什么还在循环里面？

（`while True` 在短页成功抓取后，iterator 尝试下一页并抛出异常，except 处理器误判为 captcha retry 重新循环。应直接 break。）

---

## 250. [2026-04-17] — year_fetch_diagnostics dedup 丢失

这里有点不对，2025年的信息在上一次prob的时候已经是179了，并且dedup=1，现在这个记录丢失了。

上一次的最终log Year fetch comparisons: 10 years [2025: scholar=179,seen=179,cached=178,dedup=1,term=short_page_stop]

cached的总数是对的，2025的cached数也是对的，但是2025的状态还有dedup=1，seen=179，这个状态现在是dedup=0，seen=178不对。

---

## 251. [2026-04-18] — 检查类似多层传递问题 + 日志分层缩进 + 文档整理

请再检查一下有没有类似的多层传递数据导致的问题。

（检查结果：`ctx.completed_year_segments` 和 `ctx.partial_year_start` 是可变对象，共享引用无问题；`ctx.probed_year_counts` / `ctx.probed_year_count_complete` 在 year 循环内不修改无问题；`ctx.dedup_count` 存在同类问题——整数不传播，导致 JSON 的 `dedup_count` / `num_citations_seen` 偏低；已修复。）

---

请在整理一下相关文件。根据现在的使用和工作情况再梳理一下readme。最后一起提交git。

---

我们再解决一些日志的问题，请用分层缩进处理这里的内容。比如Year 2018开始之后，每页的内容多增加一层缩进。每个page开始之后，其中的10个引用也增加一层缩进。

---

## 252. [2026-04-28] — Progress saved 중복 + 메시지 불명확 + 변화 논문 목록

在同一个页面发现多次 progress saved。另外，这里日志里输出的两个内容，一个是当前paper的引用数，一个是当前run的新增总数，应该写明确一点。

我希望在日志的这里输出所有引用变化的论文（Citation changes 不再截断，全部展示）。

---

## 253. [2026-04-28] — Cookie 持久化

我建议这样，在程序的输出目录下保存一个curl.txt，用来记录当前session的cookie，如果当前session没有cookie，在程序运行访问第一个页面的时候请求用户进行一次curl输入。

---

## 254. [2026-04-29] — 减少重复 Scholar 请求

这里为什么会出现对同一个url的多次请求？在phase 2的开头还在发生。

（fetch_basics 调用 search_author_id + fill，fetch_publications 又重复调用 search_author_id，同一个 URL 被请求 3 次。修复：fetch_basics 把 author stub 缓存到 self._author_stub，fetch_publications 优先复用。）

---

## 255. [2026-04-29] — Phase 1 重复请求 + 2020年被误选刷新

Phase 1 重复请求：search_author_id + rand_delay + fill，同一 URL 请求两次，中间还加了手动等待。
修复：不再调用 search_author_id，直接手动构造 stub（scholarly 的 get_author(id_string) 本身不发请求），一次 fill 搞定。

---

## 256. [2026-04-29] — 2020年被误选/2021年未选的疑惑

2020: scholar=156,seen=156,cached=156，为什么被选择重新获取？
2021: scholar=219,seen=218,cached=218，反而没有被重新获取？

（根本原因：selective refresh 用的是本次 probe histogram vs cached_year_counts，Prior run diagnostics 里的 scholar=N 是上次存档的旧值。2020被选是因为当前probe返回155而cache是156；2021未选是因为当前probe返回218与cache一致。加了 reasons 日志明确显示每年的 probe vs cache 对比。）

---

## 257. [2026-04-30] — 缓存体系解释 + year-based fetch 丢失条目修复

请解释一下现在的代码逻辑，缓存到底保存了哪些信息，对新一轮的程序执行会有哪些影响？

（系统解释了缓存文件体系、per-paper citation cache 字段含义、新一轮执行的完整影响链，以及 partial_year_start / dedup_count / completed_years 等关键设计决策。）

---

[用户提供了 page 8 的诊断日志，显示 patched_next 被调用了 11 次但 for 循环只迭代了 10 次，pos_before 从 0 跳到了 10。]

---

所以我们不应该混合使用 scholarly 的分页机制和我们手动控制的分页机制？你能再具体解释一下吗？

（系统分析了 scholarly 自动分页迭代器 vs 我们手动分页 while True 循环的冲突点：满页时旧 break 条件不触发，for 循环继续到下一次 next(iterator)，触发 original_next 的 elif 分支自动加载下一页，导致旧页面第 1 条被丢弃。）

---

[用户确认修复后的第一页日志正常：pos_before 连续递增 0-9，无跳变，finished=True 在第 10 条时正常出现，然后 continue 到下一页。]

---

## 258. [2026-05-01] — 缓存字段确认 + cites_id null bug 修复

用户发现：
1. JSON 缓存文件中没有 `year_fetch_diagnostics`、`scholar_total` 等字段
2. 所有 citation 条目的 `cites_id` 都是 `null`
3. 担忧去重逻辑是否因此失效

系统调查发现：
- `year_fetch_diagnostics` 只在 year-based fetch 模式（引用数 >= 50）才写入 JSON；direct 模式（引用数 < 50）不会有该字段，这是正常行为
- `cites_id` null 的根本原因是 scholarly 的 `_scholar_pub`（搜索/引用结果解析）不设置 `cites_id`，只设置 `citedby_url`；而 `_citation_pub`（作者页面论文列表）才设置 `cites_id`
- 去重不会失效，会回退到 `title+venue` 或 `title+authors`，只是精度降低

修复：`crawler/citation_identity.py` 新增 `_extract_cites_id_from_url()`，在 `pub.get('cites_id')` 为空时自动从 `citedby_url` 提取。新增测试覆盖。97 tests pass。

用户还要求记录开发环境：conda `scholar` 环境、scholarly package 路径 `/Users/huangshujian/miniforge3/envs/scholar/lib/python3.11/site-packages/scholarly`。已写入 WORK_NOTES.md。

---

## 259. [2026-05-01] — 输出文件作为跨运行状态来源

用户提出需求：
1. 缓存文件只作为单次运行时使用（运行中断后的恢复）
2. 缓存中的控制字段（year_fetch_diagnostics、complete、dedup_count 等）应保存到输出文件 `author_{id}_paper_citations.json`
3. 下一次运行时基于输出文件做策略决策，不再读取旧的 per-paper 缓存文件

系统实现：
- 新增 `crawler/output_state.py`：`load_output_fetch_state()`、`resolve_citation_status_from_output()`、`extract_fetch_state()`
- 输出文件每个 paper 条目新增 `_fetch_state` 子对象，包含完整控制字段（不含 citations 数组）
- `scholar_citation.py`：`run()` 加载输出状态；`_citation_status()` 和 `_resolve_refresh_strategy()` 优先使用输出状态；`_save_output()` 附加 `_fetch_state`
- 缓存文件仍然在当前运行中生成，用于本次运行内的断点恢复
- 全部 107 个测试通过（新增 10 个）

用户运行后发现行为仍像"清空了缓存"，系统排查并修正：
1. `cache_status` 原来是"先查缓存文件，不存在才回退输出文件"，与需求矛盾。修正为永远先查输出文件。
2. 输出文件的 `_fetch_state` 不含 `citations` 数组，导致缓存文件被删除时 `resume_from=[]`。新增 `_output_citations` 映射，在缓存缺失时用输出文件中的 citations 构建合成缓存 dict。
3. `run()` 原只在正常完成和 `KeyboardInterrupt` 时调用 `_save_output`；其他异常会导致输出文件与缓存不一致。修正为 `try/finally` 确保任何退出路径都保存。
4. 提供一次性迁移脚本 `migrate_output_fetch_state.py`，将现有缓存文件中的控制字段按新格式写入输出文件。

用户再次反馈"运行好像都是重新开始抓取"，系统彻底排查后发现多个关联边界情况 bug：
1. `extract_fetch_state` 不补充缺失字段 — 旧缓存缺少 `num_citations_cached`/`num_citations_seen`/`num_citations_on_scholar` 时，生成全 0 的 `_fetch_state`，导致 `resolve_citation_status_from_state` 返回 `partial`。
2. `derive_citation_cache_state` 中 `promoted_scholar_total` 缺失时回退到 0，导致 `current <= promoted_scholar_total` 永远为 False，即使 `complete_fetch_attempt=True` 的兜底逻辑也不触发。
3. `load_output_fetch_state` 和 `_output_citations` 构建缺少 `AttributeError` 捕获，输出文件格式异常时程序崩溃。

修复：
- `extract_fetch_state` 现在主动从 `citations` 数组推导缺失字段
- `promoted_scholar_total` 缺失时使用 `current` 作为备选
- 两处均添加 `AttributeError` 捕获
- `run()` 新增诊断日志显示加载了多少篇论文的输出状态
- 新增 2 个测试覆盖边界情况
- 109 tests pass

---

## 260. [2026-05-05] — 汇总数据修复

year based汇总数据（json文件中）有些问题：histogram_total不应该是0，这是判断上次抓取完成的重要依据：histogram_total应该跟seen_total是一致的才对。汇总数据里也没有seen_total这个字段，应该有。cached_unyeared_count出现了两次，应去掉一处。unyeared_count有歧义，它的值好像也有问题。

scholar_total也应该保留，因为fetch_mode的rough好像要比较之前的scholar total和当前有没有变。cached_total是可以从数据中计算出来的。这些数据还是有意义的。暂时不简化了吧。但是请检查一下这些数据都是最新状态，且不会被错误修改或者删除。

不对，这是个汇总结果，seen_total应该由每一年的seen累加得到。其他各项也应该是这样。我觉得就不应该出现没有存在于每年统计数据中的值。每年的scholar count总合就应该是histogram total。scholar_total是页面获取到的引用数（确实这个不是从年累加的，这是个例外）。

处理完现有的代码问题之后，请写个脚本帮我更新一下当前output目录中的json文件，使其处于与代码一致的状态。

---

## 261. [2026-05-05] — 日志去重

请分析一下这段日志，我觉得内容有些重复了。

（用户提供了 year-based fetch 日志，指出 Year histogram summary、Prior run diagnostics 等内容重复出现）

---

## 262. [2026-05-05] — 论文跳过逻辑

另外我想确认一下，这篇论文的引用在上一个run和这个run之间并没有更新，上一个run应该也完整的采集了信息（事实上每个year都skip了）。为什么我们会进入这么详细的分析阶段？难道不是应该直接跳过这个论文吗？

---

## 263. [2026-05-05] — 进一步简化

我觉得就不要管prior的诊断了吧？不需要保存和输出他们。记住上次获取的seen和dedup即可。实际上dedup也可以只作为参考。关键是上一次seen了多少。

scholar_total也应该保留，因为fetch_mode的rough好像要比较之前的scholar total和当前有没有变。cached_total是可以从数据中计算出来的。这些数据还是有意义的。暂时不简化了吧。但是请检查一下这些数据都是最新状态，且不会被错误修改或者删除。

---

## 264. [2026-05-05] — 汇总字段优化

把unyeared_count改为scholar_unyeared_count，这个值应该是由scholar_total - histogram_total计算得到的，不建议单独保存。probe_complete应该是判断scholar_total和histogram_total是否相等，不应该单独存一个状态。这三个值在抓取具体citation条目前（probe histogram的时候）就应该得到了，不知道那个时候是否保存在其他变量里了？建议合并。在抓取结束时候可以看一下逐年获取的histogram total跟probe之后的结果是否一致。

不对，这是个汇总结果，seen_total应该由每一年的seen累加得到。其他各项也应该是这样。我觉得就不应该出现没有存在于每年统计数据中的值。每年的scholar count总合就应该是histogram total。scholar_total是页面获取到的引用数（确实这个不是从年累加的，这是个例外）。

probed_year_total是不是没什么用了？我还发现fetch_state的记录里面，direct fetch有一些None标识，year被放在了每个年份的mode里，是否应该统一在fetch_state中用一个fetch_strategy来记录一下，strategy包括direct和year两种。

---

## 265. [2026-05-05] — 日志汇总优化

对于year的fetch，在开始抓取和结束的时候都输出了相关汇总信息，但注意这个汇总信息里也应该包含histogram total （这个值和scholar total的差值是unyeared count），只有histogram total可以跟seen total比对。

---

## 266. [2026-05-05] — action标签不一致

[14/232] Towards making the most of context in neural machine tr...
  fetch (114 cached; recheck by year)
    Direct fetch mode: no year probe, summary shown after fetch
    Direct fetch target: scholar_total=115, prev_scholar=115, cached_total=114
在一开始输出的时候，请输出更具体的信息，包括scholar total、prev scholar total等，这些信息其实是用来判断是否要对这个论文的仅用做进一步抓取的。现在输出的信息太少了。另外，这里为什么会输出recheck by year？然后后面有说是direct fetch mode？这两者是不是不一致了？

在direct fetch 情况下，scholar total跟prev scholar都是115，为什么还要重新抓取？是不是逻辑上有点问题？帮我检查确认一下这里的判断标准。

---

## 267. [2026-05-05] — 清理冗余字段

帮我确认一下这些状态的作用，如果没什么用就去掉吧："underfetched": false, "underfetch_gap": 0, 这两个是year_fetch_diagnostics里每一年都有的。completed_years_in_current_run这个是当前run的信息，按说不应该在结束之后被保存。

请清理一下当前output目录下的结果文件，保持与上述更新一致。

---

## 268. [2026-05-05] — 修复缺失字段

为什么我会发现有个fetch state里没有fetch strategy？看上去应该是direct模型的结果。这在输出的32056-32075行。

那也请恢复一下year_fetch_diagnostics，以便和当前代码保持一致。

---

## 269. [2026-05-05]

这里有问题，为什么cache是92，但是prior run是88？是不是没有更新？另外，虽然probe93，cached 92，但是seen是93，有一个dedup，所以这里仍然不应该方式重新获取吧。  Year histogram summary: 5 years, total=675, years_with_citations=5, range=2022-2026 [2022:2, 2023:37, 2024:222, 2025:321, 2026:93]
      Conservative year traversal: pub_year=2024 (pub_year fallback not needed)
  Year-based plan: 2022-2026 (current-run completed=0)
    Direction: oldest→newest
    Probe summary: 5 years, total=675, years_with_citations=5, range=2022-2026 [2022:2, 2023:37, 2024:222, 2025:321, 2026:93]
    Probe totals: scholar_total=679, year_sum=675, missing_from_histogram=4
    Cache summary: 5 years, total=673, years_with_citations=5, range=2022-2026 [2022:2, 2023:37, 2024:222, 2025:320, 2026:92]
    Cache totals: cached_total=673, cached_year_sum=673, cached_unyeared=0, dedup_num=0
    Prior run diagnostics: 5 years
          2022: scholar=2,seen=2,cached=2,dedup=0,term=refresh_subset_skip
          2023: scholar=37,seen=37,cached=37,dedup=0,term=refresh_subset_skip
          2024: scholar=222,seen=222,cached=222,dedup=0,term=short_page_stop
          2025: scholar=321,seen=321,cached=320,dedup=1,term=seen_total_match_skip
          2026: scholar=88,seen=88,cached=87,dedup=1,term=short_page_stop
    Fetch context: strategy=selective, prev_scholar=679, target=675, total_years=5 (histogram may be incomplete)
    Current-run completed years: none
    Partial resume points: none
    Selective refresh years: 2025, 2026
      (reasons: 2025: probe=321 vs cache=320, 2026: probe=93 vs cache=92)
      Year 2022: skip (not selected for refresh)
      Year 2023: skip (not selected for refresh)
      Year 2024: skip (not selected for refresh)
      Year 2025: skip (seen=321 >= probe=321)
      Year 2026: fetching (cached=92, probe=93)

---

## 270. [2026-05-05]

这里似乎有点不对，我请求的url是在start 160的时候被block的，为什么让我人工处理的不是那个请求的block，而是一个start=90的url？这个新url是怎么产生的？

Request URL: https://scholar.google.com/scholar?start=160&hl=en&as_sdt=2005&sciodt=0,5&as_ylo=2019&as_yhi=2019&cites=4998169379713245716&scipsc=
        [02:14:09] Waiting 50s before request... [elapsed 3h47m19s, 0 new citations, 40 pages, 3 captcha solves]
        [2026-05-05 02:15:02] Blocked at year 2019 position 160: Cannot Fetch from Google Scholar.

  ==============================================================
  Captcha / block detected. Resolve it manually:
  1. Open this URL in your browser:
       https://scholar.google.com/scholar?as_ylo=2019&as_yhi=2019&hl=en&as_sdt=2005&sciodt=0,5&cites=4998169379713245716&scipsc=&start=90

---

## 271. [2026-05-03]

> 请继续处理前面的问题

用户问：如果某些时候重新获取了 profile 中的信息，但是由于 skip、limit 等原因，没有更新对应论文的引用，此时对应的状态是否也应该保证得到修正？比如 scholar 的 total 应该要变为新获取的引用数。

系统分析确认问题：
- `cache_status()` 构建 synthetic cache 时，`num_citations_on_scholar` 直接取自 `_output_fetch_state`（旧值），未用当前 profile 更新
- `_save_output()` 对于已处理的论文，`_fetch_state` 从 `self._load_citation_cache()` 重新加载，而不是从 output state；如果 cache 文件被删除，`_fetch_state` 就丢失了

修复：
1. `cache_status()`：构建 synthetic cache 后，用 `pub['num_citations']` 强制更新 `num_citations_on_scholar`
2. `_save_output()`：重构为优先从 `self._output_fetch_state` 获取 `_fetch_state`，其次才从 cache 文件获取；统一用当前 profile 计数更新 `num_citations_on_scholar`，用实际 citations 数组更新 `num_citations_cached`/`num_citations_seen`
3. 提取内部辅助 `_build_entry(pub, citations)` 统一处理已处理/被跳过两种分支
- 109 tests pass

---

## 272. [2026-05-05 A]

> 帮我检查一下为什么一些最近的citation抓取没有保存cites_id。他们的结果是这样的：{"title": "Bewertung von Sprachmodellen...", "cites_id": null}
> scholarly在conda的一个scholar环境中，请把这个记录下来，以防后续再忘记。

根因分析：scholarly 的 `_scholar_pub()` 方法（用于 _SearchScholarIterator 解析 citedby 结果）从不设置 `cites_id` 字段，只设置 `citedby_url`（仅在引用有 "Cited by N" 链接时）。对于 0 被引论文，没有 citedby_url，导致 `cites_id: null`。该问题影响 73.7% 的引用（6018/8162）。

修复：在 `extract_citation_info()` 新增三级回退：
1. `pub['cites_id']` (直接字段)
2. `pub['citedby_url']` (解析 `cites=` 参数)
3. `pub['url_scholarbib']` (解析 `info:CID:scholar.google.com` 提取 `cid`)

`url_scholarbib` 由 scholarly 通过 `data-cid` HTML 属性构建，每个引用结果都有，因此新抓取不会再出现 null。已有缓存数据不受影响（从未保存 url_scholarbib）。

## 273. [2026-05-05 B]

> 请把输出文件中的citation_count_summary命名为summary，并变成year_fetch_diagnostics的一个下属字段。未来进行相关判断的时候，如果是year mode，使用year_fetch_diagnostics中的summary进行判断，如果是direct mode，采用direct_fetch_diagnostics中的信息进行判断。我已经发现direc mode的抓取采用citation_count_summary进行判断的情况，这是个bug要修正。
> 做完之后帮我更新一下现在输出文件中的citation_count_summary，保持跟刚刚的更新一致。

重构完成：
- `citation_count_summary` → `summary`，嵌套在 `year_fetch_diagnostics` (year mode) 或 `direct_fetch_diagnostics` (direct mode) 下
- `save_progress` 按 `fetch_policy.mode` 决定嵌套位置；direct mode 不再生成 year_fetch_diagnostics
- `rehydrate_probe_metadata` 从 `year_fetch_diagnostics.summary` 读取 `histogram_total`
- `_FETCH_STATE_KEYS` 移除 `citation_count_summary`
- `fix_output_fetch_state.py` 已更新并运行，迁移了 193/232 篇论文的输出文件
- 所有 117 个测试通过

---

## 274. [2026-05-05 C]

> 这又是为什么要重新抓取啊？fetch (13 cached, scholar=13 unchanged; recheck (direct))

分析发现 `derive_citation_cache_state()` 中当 `direct_fetch_diagnostics.summary.scholar_total` 为 None 时，状态回退到 `partial`，导致已完整的论文被重新抓取。

修复：`resolve_citation_status_from_state` 增加 fallback，当 summary 缺失时使用 `num_citations_on_scholar` 作为目标值。

---

## 275. [2026-05-05 D]

> direct fetch的log里具体论文的信息还要进行后退。相关内容应该缩进到page缩进的后面。

Direct fetch 的论文条目从 4 空格改为 8 空格，与 `Page items:`（8 空格）对齐。

---

## 276. [2026-05-05 E]

> 我发现year fetch summary并不是之前的和。这里面seen_total和dedup_count都不对，但是我们要求这个summary应该是之前每个年份数据的相加结果。

问题出在 `_save_output` → `_build_entry`，用顶层字段覆盖了 summary 中的 `seen_total`/`dedup_count`。修复：不再覆盖，保留 per-year 求和结果。同时 `fix_output_fetch_state.py` 修复迁移脚本的合成条件。

---

## 277. [2026-05-05 F]

> 请修复bug之后更新当前的输出文件。

修复 `fix_output_fetch_state.py` 三个 bug：
1. 年条目合成不要求 `probed_year_counts` 存在
2. 仅含 `summary` 键的 `year_fetch_diagnostics` 也能触发合成
3. `fetch_strategy` 基于引用数阈值推断，不因合成 per-year 条目误判
4. 空 `_fetch_state` / `None` 正确初始化

---

## 278. [2026-05-05 G]

> 请查看当前运行日志和缓存文件，帮我确定一下这篇论文的抓取状态，按照道理不应该重新抓取？

`Word-context character embeddings` 论文有 49 引用（48 有年份 + 1 个 N/A），per-year 条目只覆盖 48 个，`seen_total=48 < scholar_total=49` 导致判为 partial。

**根因**：`build_citation_count_summary` 中 `seen_total = diag_seen` 没有加上无年份引用。修复：`seen_total = diag_seen + cached_unyeared_count`。

---

## 279. [2026-05-05 H]

> 你更新summary的时候是怎么做的？按照道理direct的summary应该是跟所有cache的状态有关的，year的summary才会按年累加。

Direct summary 和 Year summary 应该使用不同来源：
- Direct summary：顶层计数器（`scholar_total`, `cached_total`, `seen_total`, `dedup_count`），不涉及 per-year
- Year summary：per-year 条目累加

修复：
1. `save_progress`：direct summary 只同步五个顶层字段，`seen_total` 使用实际记录值
2. `_build_direct_fetch_diagnostics`：新增 `seen_total` 参数，不再内部计算
3. `fix_output_fetch_state.py`：direct summary 同步时用顶层计数器

---

## 280. [2026-05-05 I]

> seen total应该是在每次获取过程中记录的数值吧，不应该再通过cached和dedup进行计算。

恢复 `num_citations_seen` 到 `_FETCH_STATE_KEYS`。`seen_total` 优先使用记录值，不再通过 `cached + dedup` 计算。

---

## 281. [2026-05-06 A]

> 请检查一下对每篇论文是否抓取的判断，我记得normal模式主要是看complete对吗？我们之前说过complete与否可以通过对应获取方式的diagnostics实时计算出来，请把这个过程输出到日志中。

新增 `_format_completeness_diag(st, cached)`，在每篇论文标题下显示诊断：
```
  direct: seen_total=49 ≥ scholar_total=49 → complete
  year: seen_total=1343 ≥ histogram_total=1340 → complete
  direct: seen_total=45 < scholar_total=46 → partial
```

---

## 282. [2026-05-06 B]

> 这里的bug是明明cached total是46，怎么会seen是45？是不是什么地方算错了？

Direct summary 的 `seen_total` 在 `num_citations_seen` 缺失时未更新。修复 `fix_output_fetch_state.py`：`ns` 为 None 时用 `cached_total + dedup_count` 作为 fallback。

---

## 283. [2026-05-06 C]

> 这里为什么有7个item没有保存？

重试时 `retry_strategy_cached = latest_output_state if latest_output_state else latest_cache`，当 paper 在 output state 中时，直接使用了不含 `citations` 数组的 output state，缓存文件中 7 条引用被丢弃。

修复：
1. 重试优先使用缓存文件：`latest_cache if latest_cache else latest_output_state`
2. `direct_resume_state.next_index` 对齐到页边界，重试从页开头重新抓取，通过 `old_citations` 去重

> 好像这个位置不需要延时了，因为我们访问每个页面之前都会等待

移除论文之间的 `time.sleep(d)`，只保留状态日志。

---

## 284. [2026-05-06 D]

> 这个日志我又不能理解了 [38/232] year: cached=45, scholar_total=45 (no diagnostics) → partial

`direct_fetch_diagnostics.summary` 为 `None`（存在但值为 null），且 `fetch_strategy` 被错误设为 `year`（45 < 50 应为 `direct`）。

修复：
1. `resolve_citation_status_from_state`：无 diagnostics 时 fallback 到 `num_seen >= current`
2. `fix_output_fetch_state.py`：`fetch_strategy` 强制按阈值重新评估；`direct_fetch_diagnostics.summary=None` 时触发 repair

---

## 285. [2026-05-06 E]

> direct: seen_total=5 ≥ scholar_total=5 → partial 这里明明应该是complete

`num_citations_seen=4`（来自 per-year 派生值，缺少 dedup），但实际 `direct_fetch_diagnostics.summary.seen_total=5`（4 cached + 1 dedup）。

根因：`fix_output_fetch_state.py` 在策略推断前用 `new_summary['seen_total']`（per-year 派生）覆盖了 `num_citations_seen`。

修复：`num_citations_seen` 不再从 `new_summary` 设置；直接模式从 `direct_fetch_diagnostics.summary.seen_total` 取实际记录值。

---

## 286. [2026-05-06 F]

> 请对direct方式中每个item的获取日志进行缩进

Direct fetch item 从 8 空格改为 10 空格，与 year fetch 一致。

---

## 287. [2026-05-06 G]

> 确认一下输出方面的问题：num_citations_seen 和 cached_year_counts 是否还需要？

结论：两个字段均可从 diagnostics summaries 推导，不需要作为顶层字段。

- `num_citations_seen`：直接模式从 `direct_fetch_diagnostics.summary.seen_total`，年份模式从 `year_fetch_diagnostics.summary.seen_total`
- `cached_year_counts`：从 `year_fetch_diagnostics` 每个年份条目的 `cached_total` 累加

修改：
- `_FETCH_STATE_KEYS` 移除这两个字段
- `derive_citation_cache_state` / `_resolve_refresh_strategy` / `_format_completeness_diag` 改为从 diagnostics summary 读取
- `fix_output_fetch_state.py` 移除相关逻辑，加入清理列表
- `underfetched`/`underfetch_gap` 也一并清理

---

## 288. [2026-05-07 A] 重命名中文文档 + 修复 direct summary 被 year 字段污染

> 重命名中文文件，以单下划线开头，后缀加 .zh 标识语言。

> direct_fetch_diagnostics.summary 被 year 字段污染，几次反复出现。

- 三个文件重命名：`update_history.md` → `_update_history.zh.md`、`WORK_NOTES.md` → `_work_notes.zh.md`、`user.md` → `_user.zh.md`；更新所有引用
- `fix_output_fetch_state.py`：direct summary 完全重建为 5 字段，`seen_total` 强制重算，清除旧 buggy 运行残留的 year 字段

---

## 290. [2026-05-07 C] 修复 year 模式 seen_total 错误包含 unyeared

> 我觉得关键不是包含哪些字段，是seen的计算方法在direct和year里是不一样的，year里我们去掉了unyeared count，direct里面不去除。

`build_citation_count_summary` 中 year 模式的 `seen_total` 之前被错误改为 `diag_seen + cached_unyeared_count`。Year fetch 中 unyeared 引用被故意丢弃（无法归入年份桶），因此 year summary 的 `seen_total` 应该只包含有年份的引用（`= diag_seen`）。

修复：year 模式 `seen_total = diag_seen`；direct 模式 `seen_total = cached_total + dedup_count`。

---

## 291. [2026-05-07 D] PaperFetchState dataclass 重构

> 我想继续进行一下代码的分析和重构，我们已经确认了output文件的格式，希望把这些内容做成获取过程中的关键数据结构（对象）。

> 注意如果可以进行模块或者类的功能划分，可以通过划分让代码结构更加清晰。

引入 `PaperFetchState` dataclass（`crawler/output_state.py`），封装 _fetch_state 的 9 个字段。`from_dict()` / `to_dict()` 在入出两端规范化 diagnostics；`is_complete()` 统一 year/direct 判断；`completeness_diag()` 替代 dict 版诊断函数。多态兼容保持 107 个原有测试通过。

---

## 292. [2026-05-07 E] 规范化 diagnostics 输入输出

> 请检查一下to_dict()过程中direct diag的输出。再检查一下输入和输出，应该是明确控制写入的信息，和读出的信息，而不应该做简单的透传。注意在输出year diag的时候，按照年份排序输出。

`from_dict()` / `to_dict()` 改为显式构造每个字段，不做 dict 透传。`direct_fetch_diagnostics.summary` 严格 5 字段；`year_fetch_diagnostics` 按年份排序，per-year 条目剔除 `underfetched`/`mode` 等残留字段。

---

## 293. [2026-05-07 F] 修复 fetched_at 不更新

> 是不是输出里的fetched_at不再更新了？检查一下哪里不对。

`_build_entry` 合并 cache 文件时漏了 `fetched_at` 和 `complete_fetch_attempt`，导致输出保留旧值。

---

## 294. [2026-05-07 G] PubInfo + citation_models + year_records 独立

> 类似的，把每一条citation封装成一个类的对象，把每一年的抓取记录封装成一个对象，移到Fetch State类中。

> 我建议把YearRecord列表作为fetch state的一部分，不要从属于yearDiag。

- `crawler/pub_info.py`：封装 pub 的 8 个字段，用空字符串替代 "N/A" 默认值
- `crawler/citation_models.py`：Citation、YearRecord、YearDiagnostics、DirectDiagnostics 四个 dataclass
- `year_records` 从 `year_fetch_diagnostics` 分离：year_fetch_diagnostics 现在只含 8-field summary，per-year 条目移至新顶层字段 `year_records`
- 移除 profile Phase 1→2 延时和论文间延时

---

## 295. [2026-05-07 H] 命名统一 + 运行时状态封装

> 请统一一下命名，我们认为mode指rough、normal、force，strategy有year和direct，注意变量名、函数名等信息的更新。

> direct_resume_state是用来做什么的？我们之前封装了跟输出相关的数据，下面请把程序运行时的数据也封装一下，能使用输出类对象的请注意使用。避免相似类的反复定义或者重复定义。

> Year-based fetch不也需要resume吗？跟这里的direct resume state是什么关系？我记得以前好像讨论过类似的问题？两者除了url不同，翻页和重试方面应该是一样的。

- `fetch_policy['mode']` → `fetch_policy['strategy']`（9 文件 44 处）；`mode` = rough/normal/force；`is_year_mode` → `is_year`
- `citation_fetch.py`: 避免在代码中根据某些值是否存在进行判定。改用 `is_year` = `fetch_policy['strategy'] == 'year'` 控制程序执行。
- 新增 `ResumeState` dataclass：统一 direct 和 year 模式的断点续传位置。（`_build_direct_resume_state`、`_normalize_direct_resume_state` 等函数委托给 `ResumeState`）
- 新增 `FetchPolicy` dataclass：替代 `resolve_citation_fetch_policy` 返回的 dict
- `resolve_citation_fetch_policy` 返回 `FetchPolicy`（带 `__getitem__` / `get()` 兼容 dict 访问）
- Direct mode 无 probe：histogram_count=0, histogram_total=0（`build_materialized_year_fetch_diagnostics` 中通过 `is_year` 控制）
- `partial_year_start` 保持 `dict[int, int]`（只需位置值，不需要完整 ResumeState）

## 296. [2026-05-07 I] 继续完成迁移 + partial_year_start 说明

> 请继续完成迁移

> 对照之前的计划，重构全部完成了嘛？

> partial_year_start是指什么？

> 请继续完成计划！

已全部完成。`scholar_citation.py` 通过 `FetchPolicy.__getitem__`/`.get()` 兼容，`partial_year_start` 保持 `{year: int}` 更合理。

---

### 297

> 这个程序现在还接受--force-refresh-pubs参数吗？我记得好像去掉了。

### 298

> 这个参数功能跟fetch-mode force是一样的吧，请移除它吧。

### 299

> 我还想确认一下程序在不同位置被中断引发的行为，比如如果在获取author profile的时候，发现引用总数变化了，但是这时候发生了中断（比如被用户ctrl c），程序会怎么样？对结果的正确性有影响吗？如果同样的事情发生在后续某个阶段呢？

### 300

> 请注意我们之前已经决定让程序的本次运行只使用上次的输出文件，不再依赖以往的cache文件了。对profile和citation应该做相同处理。

### 301

> 好的，请修复

### 302

> profile中的author和url都是N/A请检查一下是什么问题。

### 303

> 请提交git，并更新相关文档。

### 304

> 请对Profile阶段的数据也进行封装，并处理其读写机制。如果basics和publication等缓存文件并不读取，可以考虑不用保留。

### 305

> profile中的author和url都是N/A请检查一下是什么问题。

### 306

> 为什么我现在运行程序不会补上这两个字段？他们什么时候会被更新？

> 目前不用，force_refresh是针对profile的数据吗？

### 307

> 请确认一下citation.xlsx的输出保持跟json中的一致，特别是complete字段应该根据year或者direct的不同调用对应的函数判断得到。

### 308

> build_materialized_year_fetch_diagnostics 这个函数实际build的好像是year record？其函数名是不是应该调整一下？或者把build year record和做year summary分成两个功能？

### 309

> 之前提到的原始complete参数是什么意思？

> 所以这个complete其实是complete_fetch_attempt的意思吧？是否能检查一下这里的逻辑？如果有功能重复的变量合并一下。

> effective_complete是用来干嘛的？

> 这两个变量确实有点绕，我们约定一下，用fetch_finished是指完成了一次获取(而不是loop_finished)，但是获取的结果并不一定是全部的citation。data_complete用来指数据获取是否完整。effective_complete 似乎就按照fetch_finished进行就可以了。你觉得呢？

> data_complete可以通过函数调用来决定，就不需要设置中间变量了，防止出错。

> 在direct策略中，也可以使用与year同样名称的变量或者函数，这样就不需要underfetched变量和判断了。

> is_complete和_compute_data_complete是同样逻辑的两个函数吗？为什么不能是一个函数？

> is_complete不就是is_data_complete的意思吗？

### 310

> 更新文档并提交。

### 311

> 我们之前为最终的数据定义了类，PaperFetchState，管理了所有的数据，并进行了输入和输出的规范化。这个类的对象同时可以作为新的一次运行开始时从上一次的输出文件中读出的内容。下面的问题是，从这个对象开始进行抓取时，抓取的中间状态是否也可以进行封装？是否可以利用PaperFetchState类来进行？比如一个中间状态类中包含一个PaperFetchState的对象，以及一些附加的状态属性。

### 312

> FetchContext有哪些字段？

> 这个FetchSession好像是针对year-based fetch的？direct fetch好像用不到这么多信息？

### 313

> 我建议：写一个BatchFetch类，给定一个url，通过翻页获取这个url对应的全部内容信息。其实这就是direct fetch的全部内容了，可以直接通过BatchFetch来实现。year fetch的每一年就用这个BatchFetch来实现。在year fetch的状态管理中，注意我们始终是按照年份从old到current的顺序进行的。所以并不需要同时每一年记录的抓取状态，因为当前正在抓取的只能是其中某一年。这一年抓取完毕了，后面需要摘取的一定是这一年后的下一个需要抓取的年份。

> 可以叫做BatchFetchSession

> Direct fetch也用一个类管理起来。开始实现吧。

### 314

> 可以先提交进度再继续进行。我们确实设计一下，异常重试和captcha恢复在整个流程中应该怎么处理。我理解都应该直接在BatchFetchSession中处理就好了。

### 315

> 注意，captcha的问题只会在页面访问的时候发生，我们是否可以把这个功能封装成一个PageVisit类？如果出错了，可以captcha或者切换代理等等。然后再BatchFetchSession处理每一页的时候用这个PageVisit？在其他地方如果要访问页面，也可以用它（比如probe histogram之类的时候）。类似页面访问失败的错误也都可以在这个类里处理。剩下的问题可能是keyboard interupt之类的

> 先实现pagevisit，proxy switch也应该放到这个类里。

> _wait_proxy_switch 应该用哪一层处理？我们处理这些问题的层级关系是什么？

> 不需要main loop中的proxy switch。请开始迁移year fetch

### 316

> 请继续检查并完成相应内容

### 317

> 之前fetch-mode force是清楚cache，现在应该改为清楚输出文件中保存的citation记录重新进行下载。

### 318

> 请保留原先页面访问时，每次访问前的随机等待。

### 319

> 请继续完成

### 320

> 请更新user文件

### 321

> 我刚刚对一篇direct的论文使用了fetch-mode force，为什么没有清楚他的缓存？请检查一下。

> 我们已经决定缓存文件只在当前轮使用，因此不应该读之前的缓存文件。

### 322

> 还有一个正在运行的shell是怎么回事？

### 323

> 请更新相关文档

### 324

> 请确认一下代码里所有对状态的修改都应该被封装在对应类的函数里。把数据成员全部改为私有。

> 好的，现在我希望严格控制set方法的调用，请检查一下是否使用都合理。

### 325

> 现在再看一下fix_diag这个文件，看看他的操作是否正确。

> 那如果加载的就是没有summary的格式呢？会不会出问题？

> 不对吧，你说的是year模式，year模式下，除了scholar_total, 每个字段都是从year record加出来的啊

### 326

> 为什么我运行了一遍scholar_citation之后，又发生了histogram_total, seen_total变成0，scholar_unyeared_count变成null的情况？

> 既然约定了只使用output不使用cache，请在每次运行结束删除cache文件。

### 327

> 现在发现一个问题，如果在第一阶段获取更新信息的时候，更新了scholar_total，但是histogram_total目前还没有更新，这时候后续的seen和histo的判断不会发生改变。我建议这时候设置一个标志位，scholar_change = True。判断是否需要抓取的时候，如果scholar_change是true，那即使complete也要抓取。

> 不应该在输出的时候改变scholar_change，应该在抓取之后改变。输出的时候原样输出即可。

### 328

> 请更新文档

### 329

> 检查一下文档是否已经更新

> 如果空闲，请更新相关的文档，并进行提交。检查 _work_notes.zh.md、_update_history.zh.md、_user.zh.md、README.md 是否需要根据最近的变更进行更新。

### 329

> claude.me和其他文件当中的内容是不是有些冗余了？你看是不是可以通过引用的方式来说明项目结构？这样可以精简一些内容。

> 不行，work_notes、README.md还有给读者阅读的功能，如果一定要保留一份，建议保留在这两个文件中。可以在CLAUDE.md中说明，要从work_notes中了解项目的基本结构和开发信息。

### 330

> Year 2026: fetching (cached=20, probe=23) ... Progress saved: 20 fetched for year 2026, 3 new across run... Year 2026 done: 1 new citations

> 发现一个new citation计数的bug：这里2026年获得了23个引用，其原先的引用数应该是20，因此应该新增了3个引用，但是日志里显示的事1个。

> 类似的2024年明明获取了一个新引用（79-80），输出结果是no new citations，所以这里应该有些问题。

### 330-b

> 你搞反了，现在问题并不是year-done的数字大于实际，而是比实际数字小。

### 331

> 我发现在year-based逐年判断的时候，明明seen_total 321, histogram = 321, 但是还是进行了抓取，这是为什么？请先解释一下再判断怎么修改。

> Year 2025: fetching (cached=320, probe=321) 这里的输出是这样的，但实际上应该判断seen和probe的关系。

> 从输出文件中读取信息，不应该是fetch_state的from dict做的事情吗？只有在不存在year_record的时候才考虑从缓存中恢复吧？这些情况刚刚都没有发生啊。

> 请理解我问的问题：为什么这里会调用rehydrate_year_fetch_diagnostics这个函数？

> 当然应该改，应该保持跟我们使用的封装一致。

### 332

> 请再确定一下几个地方的日志记录是否正确：进行是否抓取、特定年份是否抓取的判断时，打印的信息应该跟判断内容一致。获取新引用的计数应该分为当前论文和本次运行，并在正确的时间输出。

### 333

> Paper Done的时候，也应该输出抓取目标，比如scholar_total/histogram_total，对应不同的模式。

### 334

> 我建议fetch完成之后就更新对应的paper fetch state，在程序正常结束或者异常退出时，直接把fetch state里的内容写入到json文件里。这么看来cache文件的意义并不大？

> 不要使用cache，请删除所有的cache文件使用。

> 如果测试不符合当前代码的执行流程，可以修改测试代码。

### 335

> 从输出文件中读取信息，不应该是fetch_state的from dict做的事情吗？只有在不存在year_record的时候才考虑从缓存中恢复吧？这些情况刚刚都没有发生啊。

> 请理解我问的问题：为什么这里会调用rehydrate_year_fetch_diagnostics这个函数？

> 当然应该改，应该保持跟我们使用的封装一致。

> 不需要保持对旧版本数据的兼容性。这会带来额外的逻辑混乱。

> rehydrate_probe_metadata 这又是用来干什么的？

> 也请修改它。另外请注意，只要当前论文需要重新抓取，就probe histogram，不要读缓存，不要做其他的判断。

> 请以上面两个问题为例，清理一下整个代码，消除那些不合理的旧访问机制。坚持我们建立的数据抽象和封装。

### 336

> 检查一下文档是否已经更新。如果空闲，请更新相关的文档，并进行提交。

---

### 337

> 请修复项目中直接访问 `PaperFetchState` 私有字段 `_` 的封装性违规问题。这是 issues.md 中的第一个 issue。

已在 `PaperFetchState` 中添加 `restore_from_cache_snapshot(cache_snapshot)` 方法，封装了 `_year_records`、`_year_fetch_diagnostics`、`_direct_fetch_diagnostics`、`_fetched_at` 四个私有字段的更新，`scholar_citation.py` 中改为调用该方法。

### 338

> 请建立一个新agent帮我检查一下当前代码的规范性方面的问题，主要看数据的使用是否满足封装性约束，是否有冗余代码、死代码。另请用一个agent检查当前代码跟work_notes以及readme不一致的地方。请只检查问题，所有查出的问题请加入到issues.md中，暂时不做代码的更新和修改。

> 请用agent逐条解决issues中的问题，注意issues.md开头的相关说明。

通过 agents 逐条处理了 19 个 issue：删除 8 处死代码、消除 3 处冗余、修复 1 个 Bug、改进 4 处封装性、修正 5 处文档不一致。测试从 126 精简到 119。

### 339

> 检查一下文档是否已经更新。如果空闲，请更新相关的文档，并进行提交。

### 340

> 日志输出的 Need fetch/resume: 1 数量不对。可能没有更新？

`restore_from_cache_snapshot()` 在上次 fetch 完成后漏掉了 `complete_fetch_attempt`、`fetch_strategy`、`num_citations_on_scholar` 三个字段的同步，导致输出 JSON 中的状态不完整。

### 341

> 检查一下文档是否已经更新。如果空闲，请更新相关的文档，并进行提交。

### 342

> 为什么要：restore_from_cache_snapshot？

> 再检查一下代码中有没有其他类似零散赋值的情况。我建议把批量获取状态的功能也进行封装。

> 更新相关文档。特别注意设计方面的变化要记录在work_notes

### 343

> cached_dict什么时候被使用呢？

> 关于citation列表有一些状态控制或者功能吗？我觉得可以把它也封装起来。然后这个跟output_citations的关系是什么？是否可以合并成一个类？

新增 `PaperState` dataclass，合并 `_output_fetch_state` + `_output_citations` 为单个 `_paper_states` dict。

### 344

> 遇到bug：Error: property 'direct_fetch_diagnostics' of 'PaperFetchState' object has no setter

修复 `restore_direct_diag_from_citations` 中对只读 property 的错误赋值。

### 345

> 如果空闲，请更新相关的文档，并进行提交。

### 346

> 我在paper downloader和citation crawler里各有一套获取cookies的机制，请比较和分析一下，看他们是否互补，是否可以互相借鉴。

### 347

> 这些互相借鉴能带来事实上的便利吗？如果可以，请立刻落实他们。

（已确认采纳：curl.txt 0600、拒绝含 CR/LF 的 cookie 值、可选浏览器自动收割；
不采纳并说明理由：改存 Netscape 丢弃原始 cURL、按域限制注入、下载器侧补 sec-ch-ua 三件套。）


## 2026-10-14（跨仓库共享代码，第三轮）

用户：「进一步完成代码共享」；随后确认长期约定：「后续再有相互依赖的代码也按照这样的方式处理」。
本轮目标（自动续跑的 goal）：把剩余跨阶段重复代码抽成共享模块，逐项要求「整体搬迁不改语义 +
消费方 `code/_shared.py` 注入再导出 + 守卫测试 + 文档/台账更新 + 六套回归全绿 + 分仓库提交」。

本轮完成：`lib_env.py` 的 NO_PROXY 消毒（引擎共享、策略保留）；此前已完成身份判定与 `-p` 语法解析。
受阻项：`work_identity.py`/`work_store.py`/论文解析族（两个项目的 hermetic 夹具按模块打桩
`PAPERS_DIR`，直接搬会让夹具失去隔离、有写进真实 `papers/` 的风险）。


## 2026-10-14（阶段 1 抓取器审计修复，5 项）

用户原始输入（全文）：

> 你在仓库 `/Users/huangshujian/Workspaces/citation_management/google-scholar-citation-crawler` 里修 5 个已核实的问题（阶段 1 抓取器）。**先读该仓库的 `AGENTS.md` 并遵守它**（工作语言中文、但代码与提交信息用英文；任务完成后要追加三份笔记）。只改这个仓库，**不要碰仓库之外的任何文件**（尤其不要碰容器根的 AGENTS.md / KNOWN_ISSUES.md，也不要碰 paper_downloader/、citation_analysis_info/ 等其它仓库），**不要 git push**。
>
> 统一要求：最小改动、不引入新依赖、不改无关代码、不加多余注释；测试一律 hermetic（不联网、不抓取）；改完在仓库根跑 `PYTHONDONTWRITEBYTECODE=1 ~/miniforge3/envs/scholar/bin/python -B -m unittest discover -s tests` 必须全绿（当前基线 266 例），并把最终例数报给我；最后**一个 commit**（英文信息，说清做了什么以及为什么）。
>
> ① 探针请求把页数计了两次（`code/scholarly_session.py:726` 手动 `ctx.total_page_count += 1`，而 `:732` 的 `nav._get_soup` 内部经 `patched_get_page`（`:439`）已经计过一次）→ 删掉 `:726`；补一个"探针走真实 `_get_soup` → `patched_get_page` 时页数只 +1"的用例（可打桩底层 http，但不要打桩 `nav._get_soup`）。
>
> ② 抓取失败会把 profile 覆盖成 0 篇（`code/author_fetcher.py:156-159` 返回 `[]`，`:255` 无条件 `save_profile`）→ 失败返回 `None`，`run()` 里"本次失败且已有旧 profile 且旧 profile 里有 publications"时拒绝覆盖、保留旧 publications 并打告警；补"旧 profile 未改写 + 旧列表保留 + 告警"与"旧 profile 本来没有 publications 时仍照旧保存"两个用例。
>
> ③ 代理等待 24h 不受 `--accelerate` 缩放（`code/interactive.py:510`、`code/scholar_citation.py:1511-1513`、调用点 `code/page_visit.py:104`、`code/scholarly_session.py:744-745`）→ 把加速系数传进 `wait_proxy_switch`，`max_hours = 24 * scale`（默认不变），三个调用点接上；测试断言默认不缩放、给 scale 后按比例缩小（打桩 sleep，不真等）。
>
> ④ 换 httpx client 时从不 close 旧的（`:393-394`、`:405-412`、`:417-425`）→ 替换/丢弃前 `close()`（幂等/容错），别关掉仍在使用的那个，至少不出现"用已关闭的 client"；测试断言被替换的旧 client 收到 `close()`。
>
> ⑦ 干净安装直接 ImportError（HTTP/2 缺 h2）→ `requirements.txt` 改 `httpx[http2]==0.27.2`；补一条源码级守卫测试。
>
> 顺带文档漂移：`AGENTS.md:81` 把 `environment.yml` 列为仓库文件，但仓库里没有 → 按实际修正（删掉该项，不新增文件）。
>
> 收尾：按该仓库 AGENTS.md 追加 `_user.zh.md` / `_update_history.zh.md` / `_work_notes.zh.md`，检查 `README.md` 是否需要同步；一个 commit（英文）。最后给中文简报：改动文件清单与关键 diff、新增测试文件名与用例数、discover 最终例数、commit hash、以及"不该按上面写法改"的地方（若有，先别改、先报告）。

执行说明（本次实际取舍）：

- ③ 的 scale **只在一处接线**（`PaperCitationFetcher._wait_proxy_switch` 传 `scale=self._delay_scale`）：
  `page_visit.py:104` 与探针都通过 `ctx.wait_proxy_switch_fn()` 这个**无参**回调调用它，改调用点签名
  会破坏既有零参回调约定（多个测试也用零参 lambda）。
- ② 采纳"拒绝覆盖"的强解释：失败且旧 profile 有 publications 时**不写任何文件**（旧 JSON 逐字节不变），
  内存里保留旧列表并返回 True，让 Phase 2 继续用盘上的旧 profile。
- 未按原文改的地方：无（`environment.yml` 确认不存在，按原文删掉 AGENTS.md 该行）。

## 2026-10-14（阶段 1：venue_full —— 从出版详情页取完整 venue）

用户原始输入（全文）：

> 仓库：`/Users/huangshujian/Workspaces/citation_management/google-scholar-citation-crawler`（阶段 1 抓取）。**只改这一个仓库**，**不要 `git push`**。先读它的 `AGENTS.md` / `README.md` 与 `issues.md` / `suggestion.md` 的约定（该仓库要求：**英文 commit message**、并按既有惯例往中文备忘里**追加**记录）。
>
> ## 背景（已实测确认，不要推翻）
>
> Google Scholar 的**引用列表页**（`scholar?cites=…`）给我们的 venue 是**截断的**（如 `'Proceedings of the …'`），全库 **5,561/8,998** 条施引条目都这样；但对**我们自己 profile 里的论文**，Scholar 有一个**详情页**给出完整全称：
>
> ```
> https://scholar.google.com.hk/citations?view_op=view_citation&hl=en&user=<USER_ID>&citation_for_view=<USER_ID>:<TOKEN>
> ```
>
> 实测（`user=HF3-E9kAAAAJ`，`citation_for_view=HF3-E9kAAAAJ:xtoqd-5pKcoC`）：HTTP 200、89 KB，字段值里含 `Proceedings of the 2024 Conference of the North American Chapter of the Association for Computational Linguistics`（完整全称 ✓）。
> 而 crawler 代码里 grep `view_citation` / `citation_for_view` / `view_op` **0 命中** —— 我们从未抓过这个页面。当前该 profile 的 `pub.venue` 截断 **106/241**。
>
> ## 要做的事（用户已批准的范围，就这 4 步）
>
> 1. **拿到每个 publication 的 `citation_for_view` token**：作者 profile 页（`citations?user=…`）里每个论文条目本来就有这个链接。在既有的 profile 解析路径里（`code/author_fetcher.py` 及其调用的解析函数）**顺便**把它解析出来并随 publication 记录保存。
> 2. **对每个 publication 抓一次详情页**（不是每个施引条目 —— 量级是"源论文数"，这份数据 ~241，全库也就几百）：用仓库**既有**的会话/抓取机制（`code/fetch_session.py` 那一套；注意 `code/page_visit.py` / `code/scholarly_session.py` 在本仓库跑不起来，不要用），遵守既有的延迟/代理/重试逻辑（`min_delay`/`max_delay`、`--accelerate` 缩放、代理等待），并做**可续跑+缓存**（仓库已有 `code/citation_cache.py`，按你的判断复用或做同类机制）。
> 3. **解析详情页字段**：字段是成对的 `gsc_oci_field`（标签）+ `gsc_oci_value`（值）。注意**开头有一段 `<style>` 会被朴素正则误当值**（我踩过），要按"标签-值配对"解析而不是只抓 `gsc_oci_value`。取 venue 类标签（`Journal` / `Book` / `Conference` / `Publication` 等，按实际页面确定），把值做**空白规范化**（连续空白/换行压成单空格）。
> 4. **只加新字段，绝不覆盖 `venue`**：在 `pub` 上新增例如 `venue_full`（+ 来源标记如 `venue_full_source: "scholar_detail"`；抓不到就不写或写空）。**原因必须写进 docstring/文档**：`code/citation_identity.py` 用 `venue` 参与**元数据身份键**，覆盖它会让历史身份键漂移（与 K125/K123 同类教训）。
>    下游（3.a.1 的 venue 修复）以后可以优先采用 `venue_full` —— 但**本轮不要改下游**。
>
> ## 验收与报告
>
> - **测试**：hermetic（夹具 HTML 片段放临时目录/内联、**不联网**），覆盖：token 解析（含一个条目没有该链接时优雅跳过）、详情页字段配对解析（含 `<style>` 干扰、字段顺序变化、缺失 venue 标签、空白/换行规范化）、新字段落盘且 **`venue` 逐字节不变**、抓取失败/网络异常时**优雅降级**（不写 `venue_full`、不中断整个抓取）、缓存/续跑行为。全套必须全绿（基线 **273 例**，报最终例数）。同步更新 `AGENTS.md`（模块说明/测试表/例数）与需要的 `README.md`。
> - **真实覆盖率实测**（这是用户最想要的数字）：用 `user=HF3-E9kAAAAJ` 这一个作者**实际跑一次**（会发网络请求，请遵守延迟；如遇验证码/限流就停下并如实报告，不要硬闯），然后给出：241 个 publication 里原来截断 106 条中，**多少条拿到了完整 `venue_full`**、多少条抓取失败/无 venue 字段，并给 5 条前后对照样例。**只写 `output/` 下的新字段/缓存**，不要改动下游仓库任何东西。
> - **提交**：英文 commit（按该仓库惯例），**不 push**；如该仓库要求往中文备忘追加记录，就照做。
>
> ## 最终用中文回报
>
> ①改了哪些文件、token 从哪来、详情页怎么抓/怎么缓存、字段怎么解析；②新增用例名与最终例数；③**真实覆盖率数字 + 5 条对照样例**；④commit hash；⑤你判断"不该这么做/有风险"的点（先别做）。

执行说明（本次实际取舍）：

- **token 来源**：作者 profile 页里每个论文条目的标题链接**本来就是**详情页链接，所以 `pub['url']`
  里已经带 `citation_for_view=<author>:<token>`（现存 241 条 profile **全部**命中）；scholarly 自己
  也把它存成 `author_pub_id`。因此**不需要重抓 profile**：`PubInfo` 从「存储字段 → `url`」依次解析，
  旧 profile 直接可用。
- **详情页抓取放在 Phase 1**（`AuthorProfileFetcher.run()` 末尾）：`main()` 在 Phase 1 之前就装好了
  patched session，详情页走 `scholarly._Scholarly__nav._get_soup()`（与 year probe 同一入口），
  延迟 / `--accelerate` 缩放 / captcha 恢复 / 代理等待全部照旧。放 Phase 2 的风险是
  `has_pending_work()` 为假时整段会被跳过（本次实测为真，但不能依赖）。
- **没有**给详情页加 `--skip/--limit` 窗口（曾实现，随后主动回退）：它要改
  `AuthorProfileFetcher` 的构造签名并牵动既有测试替身，属于用户未要求的额外改动；缓存已保证可续跑。
- **抓不到写空**（`venue_full: ""` / `venue_full_source: ""`）而不是删 key：`PubInfo` 是固定 schema，
  下游 `.get()` 语义不变；`venue` 逐字节不变。
- **真实覆盖率实测**用 `--accelerate 0.3`（约 20 s/请求）跑一次 `--author HF3-E9kAAAAJ`，
  并在 Phase 1 结束、Phase 2 开始前停掉进程：避免顺带触发引文重抓（`has_pending_work()` 为真）。
- 输出侧：`pub` 由 `_save_output()` 走 `PubInfo.from_dict()` 重建，所以只要 Phase 2 跑过一次，
  `author_<ID>_paper_citations.json` 就会带上 `venue_full`。本次为控制范围**没有**让 Phase 2 跑。

## 2026-10-14（阶段 1：施引条目的五种引用格式 `cid` / `cite`）

用户原始输入（全文）：

> 仓库：`/Users/huangshujian/Workspaces/citation_management/google-scholar-citation-crawler`（阶段 1）。**只改这一个仓库**，**不要 `git push`**，英文 commit（按该仓库惯例），并按既有要求往中文备忘（`issues.md` / `_user.zh.md` / `_update_history.zh.md` / `_work_notes.zh.md`）追加记录。先读 `AGENTS.md` 与刚提交的两个 commit（`a7e6d94` / `fe75fba`），**复用**其中新建的 `code/venue_detail.py` 的模式（token/缓存/降级/原子写）。
>
> ## 背景（已实测确认）
>
> 对**施引条目**（`pub.citations[]`，字段现为 `authors/cites_id/title/url/venue/year`），Scholar 有一个 cite 接口一次给出全部引用格式：
>
> ```
> https://scholar.google.com.hk/scholar?q=info:<CID>:scholar.google.com/&output=cite&scirp=0&hl=en
> ```
>
> 实测（`<CID>=nYGTsUfPxnMJ`）HTTP 200 / 2.7 KB，含 **MLA / APA / Chicago / Harvard / Vancouver** 五种文本，例如：
> - Chicago：`Zhang, Jie, Haoyu Bu, Hui Wen, Yongji Liu, Haiqiang Fei, Rongrong Xi, Lun Li, Yun Yang, Hongsong Zhu, and Dan Meng. "When llms meet cybersecurity: A systematic literature review."` ← **全作者全名**
> - Vancouver：`… Cybersecurity. 2025 Feb 5;8(1):55.` ← **venue 全称 + 卷期页码**
>
> 页面上另有**带签名**的 BibTeX 链接 `scholar.googleusercontent.com/scholar.bib?q=info:<CID>:scholar.google.com/&output=citation&scisdr=…`
>
> `<CID>` 就是 Scholar 结果行的 `data-cid`；本仓库 `code/citation_identity.py:16` 已有 `_SCHOLARBIB_CID_RE = re.compile(r'info:([^:]+):scholar\.google\.com')`（说明解析现场拿得到它）。
>
> ## 用户已批准的范围（1–4）
>
> 1. **持久化 `<CID>`**：在引用条目上**新增字段**（如 `cid`），**绝不改动 `cites_id` / `authors` / `venue` / `title` / `year` / `url`**（`cites_id` 与 `venue` 都参与身份键，见仓库既有教训）。
> 2. **抓 cite 页**：按 `<CID>` 请求上面的 URL（一次请求即可拿到 5 种格式；BibTeX 若要结构化字段，再从同一响应里取带签名的 `scholar.bib` 链接抓第二次 —— 是否要 BibTeX 由你判断性价比，但**必须**把 Chicago/Vancouver 文本留下来）。
> 3. **存结构化新字段**：例如 `cite = {"chicago": ..., "vancouver": ..., "bibtex": {...}}`，或按你判断摊平成 `authors_full` / `venue_full` / `volume` / `pages`；**只增不改**，缺失就不写。
> 4. **遵守既有抓取礼仪**：走仓库既有的会话/延迟/代理/重试机制；**不要**用 `--accelerate 0.3` 之类激进档（上一次 75 页就触发限流 ✗）；命中的结果做**磁盘缓存**（参考 `code/venue_detail.py` 的 `output/venue_detail_cache.json` 模式，原子写、失败不写缓存、损坏只告警），保证可续跑。
>
> ## 实验范围（这次只做实验，**不要**铺全量）
>
> - 样本：**先 `155`（4 条引用）冒烟 → 再 `062`（28 条）**。**不要**碰 `003`（776 条）✗。
> - 只写 crawler 自己的 `output/`（缓存/报告）✓；**不要动 `papers/`** ✗（不要跑阶段 2）；**不要改下游仓库** ✗。
> - 若再次遇到 `Cannot Fetch from Google Scholar` / captcha：**立刻停下**，如实记录已经拿到多少、第几条开始失败、冷却是否救得回来 ✓，不要硬闯 ✗。
>
> ## 必须回报的四组数字
>
> 1. **请求成功率**：成功/失败条数、第几条开始失败、平均每条耗时（用于外推 5,561 条的成本）；
> 2. **全名覆盖率**：样本里现有 `authors` 是缩写串（如 `H Wang, F Zhang`）的条目中，有多少条从 Chicago 拿到了全名 ✓（给 5 条前后对照）；
> 3. **venue 修复率**：样本里 `venue` 含 `…` 的条目，有多少条拿到完整全称 ✓（给 5 条前后对照）；并说明 `venue_full` 与 `venue` 在**非截断**条目上的关系（是否更短/丢卷期页码 —— 上次实测发现它不是超集 ✗，请在这次样本上再核一遍）；
> 4. BibTeX 那条路（签名链接）能不能稳定拿到结构化字段（能/不能 + 样例）。
>
> ## 其他
>
> - 测试：hermetic（夹具 HTML 内联/临时目录、**不联网**）：`cid` 持久化与旧数据兼容、cite 页五格式解析（含 `<style>` 干扰、字段缺失、HTML 实体 `&quot;`/`&amp;`）、缓存命中不重复请求、失败降级不写缓存、`venue`/`cites_id`/`authors` **逐字节不变**。全套必须全绿（基线 **310 例**，报最终例数），同步文档与例数。
> - 提交：一个英文 commit（实验代码+测试+文档）+ 一个中文备忘提交（实测记录），**不 push**。
> - 最后用中文回报：①改动与 token 来源；②用例名与最终例数；③上面四组数字与样例；④commit hash；⑤风险/你认为不该这么做的点。

执行说明（本次实际取舍）：

- **`cid` 的持久化是零成本的**（`url_scholarbib` → `data-cid` 纯解析），所以它**无条件**落盘；
  抓 Cite 对话框才是昂贵部分，做成显式开关 `--cite-formats`（默认关）。
- **BibTeX 值一次请求**：`bibtex.author` 是 ` and ` 分隔的全名列表（机器可切分），比从 Chicago 文本里
  抽作者可靠；`journal`/`volume`/`pages` 是结构化 venue 证据，所以第二条请求保留。
- **存成 `citation['cite']`**（五种格式摊平 + 嵌套 `bibtex`），而不是写 `authors_full`/`venue_full`：
  施引条目上的 `venue_full` 会与 `pub['venue_full']`（详情页那个字段）**同名不同义**，容易误用；
  格式文本本身是原始证据，怎么抽由下游决定。
- **富化放在 `_save_output()`**（写 JSON 之前），不在抓取循环里：去重已完成、中断也落盘、
  缓存只 load/save 一轮。
- **不给这条路径新增强制长休息**：与 venue 详情页同一个入口，既有行为保持一致；产品问题记 `issues.md`。
- 真实小样本实测按用户要求"先 155 再 062"，并**遇到限流立刻停下**（记录见本文件稍后的实测段）。

用户追加要求（原文，2026-10-14，两条）：

> 用户新增一条要求（和你在做的"相归属/短路坑"一起做，可合成一个 commit，也可以两个，你判断）：
>
> **把新增抓取路径的每请求等待时间缩短到 1/10。** 现在 venue 详情页走 `patched_get_page()` 是「45–90 s 延迟 × `--accelerate` 缩放」，实测太慢（241 篇 publication 光等待就要数小时）。目标：**默认约 4.5–9 s/请求**（即把这条路径的延迟基数缩到 1/10）。
>
> 要求：
> 1. 做成**显式、有文档、可测**的一处设置（模块常量或配置/参数均可，按本仓库既有惯例 —— **不许读环境变量**）；既有的 `--accelerate` 仍在其上叠加，语义不要搞混；给 cite 页抓取（`code/cite_format.py`）用同一口径，两条新路径的延迟来源**只允许一处定义**。
> 2. 缓存/续跑/原子写、"遇限流即停不硬闯"这些既有性质**保持不变** ✓。
> 3. **测试**：钉住"缩放后实际 sleep 值"的计算（用打桩的 sleep 断言，不要真的睡）；以及两条路径确实共用同一处延迟定义（源码级或对象级断言）。
> 4. 文档里写清**代价**（诚实告知用户）：延迟缩短会让限流更早到来 ✗ —— 实测上一轮 75 页就被整站拦 ✓；但因为有缓存与续跑 ✓，单轮拿到更多页、被拦后停下再续，总体墙钟时间反而更短 ✓。同时把你之前的冷却结论（3 分钟 ✗、~15 分钟 ✗）一并写进备忘 ✓。
> 5. 全套必须全绿（基线 **383 例**），报最终例数；英文 commit，不 push。
>
> 另外：**限流期间的探针照跑** ✓；若已恢复就按原计划先出 `155` 的数字 ✓（用新的 1/10 延迟），再决定 062 ✓。做完用中文回报：新的有效延迟数值、改动点、用例名与例数、commit hash、以及探针/实测状态。

> 用户又加一条规则（和"1/10 延迟"、"相归属/短路坑"一起做，commit 划分你定）：
>
> **已有完整 venue 且不是临时源（arXiv 等）→ 不要再抓第二次。**
>
> 具体要求：
> 1. 定义**一处**"临时源/预印本源"判据（模块常量 + 正则/小写关键词集合，**有文档、可测、不读环境变量**），至少覆盖：`arXiv`（含 `arXiv preprint arXiv:…`、`arXiv:…`、`arxiv.org` ✓）、`Preprint` / `preprint`、`bioRxiv`、`medRxiv`、`SSRN`、`TechRxiv`、`Research Square`、以及空值 / `NA` / `N/A`（缺失 ≠ 完整 ✓）。
> 2. **venue 详情页路径**（pub 级）：`venue` **非空 + 不含 `…`/`...` + 不是临时源** → **跳过，不发请求** ✓（也不写缓存条目 ✓）；否则照抓 ✓。
> 3. **cite 页路径**（施引条目级）：它一次给 venue **和全作者全名** ✓ → 判据取**两者都齐**才跳过：`venue` 完整且非临时源 ✓ **并且** 该条目的 `authors` 已判定为"全名形态"（复用仓库里既有的全名判定逻辑，若没有就抽一个小的可测判据，例如"至少一位作者的 given name 长度 > 2"之类，按实际数据定 ✓）；任一不满足就照抓 ✓。
> 4. **测试**：跳过判据的边界（arXiv/preprint/空值/`N/A`/含 `…`/完整真 venue ✓；cite 路径的四种组合 ✓）、"跳过时**零请求**"（打桩断言未调用抓取 ✓）、以及"跳过不写缓存" ✓；`venue`/`authors`/`cites_id` 等既有字段逐字节不变 ✓。
> 5. 文档里写清这条规则的**取舍**（诚实告知用户）：`venue_full` 不是 `venue` 的超集 ✗，跳过"已完整"的条目等于放弃给它们补卷期/页码/年份 ✓（用户已认可 ✓）。
> 6. 全套全绿（基线 **383 例** + 你这一轮的 1/10 延迟改动），报最终例数；英文 commit，不 push。

执行说明（本次实际取舍）：

- **两条要求合成一个 commit**（都是"让两条新路径更省"的同一逻辑单元：延迟 + 跳过），按用户
  "commit 划分你定"的授权。
- **延迟按 URL 分类，不让调用方传参**：venue 详情页的调用方 `AuthorProfileFetcher` 没有
  SessionContext，硬传要改构造签名并牵动既有测试替身；把类别绑在"即将请求的 URL"上只需一处
  纯函数，还顺带覆盖 BibTeX 这第二次请求。判据与计算都只有一处，测试有源码级守卫。
- **cite 路径先查缓存再判跳过**：用户要求"跳过不写缓存、零请求"都满足；但已缓存的对话框继续复用，
  否则重跑会把上一轮付过钱的 `cite` 从输出里抹掉（数据倒退），这与"跳过=不抓取"的意图不冲突。
- **预印本判据**用 `arxiv`/`preprint` 等**子串**匹配（而非正则列表）：`arXiv preprint arXiv:2401.…`、
  `arXiv:2401.…`、`arxiv.org/abs/…` 三种写法都被 `arxiv` 一处覆盖，更好维护；另补
  `preprints.org`/`researchsquare` 等变体。
- **全名判据**按用户建议的"given name 长度"实现（≥ 3），但**排除 `van`/`von`/`de` 等姓名介词** ——
  否则 `J van der Berg` 会被误判为全名而错误跳过（这是实测数据里会真实出现的形态）。
- 该轮的限流实测与冷却结论（3 分钟 ✗、约 15 分钟 ✗）已写进 `issues.md` 第七节与 `_work_notes.zh.md`，
  更长的冷却由后台 watcher 继续探。

用户追加要求（原文，2026-10-14，5 分钟硬约束）：

> **计划变更，用户给了硬约束：只有 5 分钟，不行就收；不要再加测试、不要再做统计。** …
> 4. **代码正确性收尾**（无论上面结果如何，这是本轮的硬要求）：
>    - `has_pending_work()` 短路坑必须修好：**开了 `--cite-formats` 且缓存未覆盖时一定执行** ✓；
>    - **不要**再新增测试/统计 …只要**现有全套一次跑绿** ✓；
>    - 把已有改动**提交干净**（英文 commit、不 push），确认 `git status` 干净 ✓。

执行说明：新增 `has_cite_format_work()` 并接进 `main()` 的短路判断；只补了既有
`FakePaperFetcher` 的 stub 方法（未新增测试用例）；全套一次跑绿 418 例。

## 2026-10-14（阶段 1：数据修复工具移入 `code/data_upgrade/`）

用户原始输入（跨阶段任务书里属于阶段 1 的部分）：

> **目标**：把"**数据修复/升级/维护**"类脚本挪到 **`code/data_upgrade/`**（各自加 `__init__.py`），
> 调用变成 `python -m code.data_upgrade.<模块>`；主线入口留原地 ✓。
>
> **铁律（先验证再搬）**
> 1. 只搬"**没有任何主线模块 import、也不被 `run.sh`/容器根 `preflight.sh`/`run_all_tests.sh`/
>    文档描述的自动化流程调用**"的文件 ✓；搬前 `grep -rn "<模块名>" code/ tests/ *.md` 逐个确认 ✓，
>    有调用就留原地 ✗ 并在报告里列出。
> 2. **crawler**：候选 = `fix_diag_from_year_record.py`、`fix_output_fetch_state.py` ✓（已核实无人 import）。
>    **必须留原地** ✗：`scholar_citation.py`、`cli.py`、`citation_*.py`、`author_fetcher.py`、
>    `fetch_session.py`、`interactive.py`、`output_state.py`、`page_visit.py`、`profile_io.py`、
>    `pub_info.py`、`config.py`、`common.py`、`lib_env.py`、`venue_detail.py`、`venue_quality.py`、
>    `cite_format.py`。该仓库有 `code/examples/`、`code/shared/` 子目录，不要动 ✓。
> 3. 两个仓库里若有 shell 脚本 → **本轮一律不动** ✗。
>
> **必做的同步**：`git mv` 保留历史 ✓；引用方 import 改新路径 ✓（若无引用方则无需 ✓）；
> 各仓库 `AGENTS.md`/`README.md`（及 crawler 的中文备忘 `_*.zh.md`、`issues.md`）里**所有相关命令**
> 改成新路径 ✓，并加一句"这些是数据修复/升级工具，与主线入口分开" ✓；crawler 的提交按该仓库惯例：
> **英文 commit** ✓，并按既有要求往中文备忘**追加**记录 ✓；跑全套并报例数：crawler 基线 **418 例** ✓。

执行说明：两个候选经全仓库 grep 确认无任何 import、也不被 `run.sh` / 根 `preflight.sh` /
`run_all_tests.sh` 调用（只在文档清单里被提及）→ 只搬这两个；`git mv` 进 `code/data_upgrade/`
并新增 `__init__.py`。两个脚本的 `sys.path` 引导由两层 `dirname` 改为**三层**（否则直跑脚本路径时
`from code.output_state import ...` 会失败，docstring 里的「plain script path」承诺随之失效）；
`AGENTS.md`（Repair tools + 目录治理树）/ `README.md`（Project Structure）/ `_work_notes.zh.md`
（项目结构树）改新路径并注明"与主线入口分开"。`scholar_citation.py` 等主线模块、`run.sh` /
`my_citation.sh` / `code/examples/` / `code/shared/`、`issues.md` 均未动。全套 **418 例一次跑绿**。

## 2026-10-15: venue 归一化 → venue_key（会议名+年份），并要求存量修复 + 未来自动正确

> 我们现在来对venue的名称进行一下归一化：ACL、EMNLP、NAACL、AAAI、IJCAI、NeurIPS、ICML等学术会议最终的
> venue_key为会议名称+年份，比如ACL2026，注意Findings of ACL 2026视为与ACL2026不同的两个会议。未来参与
> 论文去重和唯一性判断，以这个venue_key为标准。相关内容请落实到一个数据修复的脚本中，并应用到当前数据中。
> 且保证未来scholar crawler再新增或者更新的数据也有正确的venue_key字段值。

确认过的四点（提问后你逐条选择）：
1. 写在哪一层 → **作者自己的论文 `pub` + 每条引文 `citations[]`**（两层都写）。
2. 认不出的 venue → **先令 `venue_key` 等于 venue 本身**，由你确认归一化结果后再补词表。
3. `Findings of ACL 2026` 的 key 形态 → **`Findings of ACL2026`**。
4. 与下游 3.a.2 已有的规范表的关系 → **阶段 1 先独立一份**（与 3.a.2 逐条对齐）+ 把"按共享政策迁移
   唯一实体"记成跨仓待办。

后续追问（只读调查，未改文件）：
- 「venue_full resolved: 143/241（fetched 0, cached 149, …, already complete 92）为什么只获取了 143 个？」
  → 241 = 92（venue 已完整、设计上跳过，永远不计入 resolved）+ 149 候选；149 里 143 条缓存可用的
  `venue_full`，另 6 条详情页确实没有 venue 标签行（4 条 venue 为空：系统评测报告/补充材料；2 条中文
  会议论文被截断）。本行 `no venue field 0` 是因为该计数器只统计**本次真正发请求**的条目。
- 「为什么会有没有重新抓取却已经 complete 的论文，请比较一下他们的 venue 是不是确实是完整的」
  → `code/venue_quality.py` 是 15:53 的提交（`73ec01b`）**才新建**的，而 14:35/15:32 那两次抓取发生在
  规则存在之前且都因限流中断（只走到 87 个 publication）→ 92 篇里的 30 篇留有缓存、62 篇从未轮到。
  逐条对比那 30 篇：列表页 `venue` **全部比详情页 `venue_full` 更完整**（带卷/期/页码/年份，
  详情页那一行只有 venue 名称），所以它们确实完整，跳过是对的；我上一轮"先查缓存再跳过可提到 173"
  的建议因此**撤回**（会把 `Ijcai 17 (2017), 3203-3209, 2017` 覆盖成 `Ijcai`）。

## 2026-10-15（续）: 扩表 —— 会议"同理类推"，期刊 key 用缩写名

> 其他会议包括EACL、ICASSP等，同理类推。期刊的venue_key为期刊的缩写名称包括TACL、TASLP、
> Nature Machine Intelligence等。

据此（含我按字面理解的两条）：
1. **会议**继续"缩写 + 年份"（`ICASSP2025`、`LREC2018`、`NLPCC2025`…），并把真实数据里没识别出来的
   会议"同理类推"补进词表（EACL 本就在表内）。
2. **期刊 key = 期刊缩写名，不带年份**（`TACL`、`TASLP`、`Nature Machine Intelligence`）——
   你给的例子都没有年份，且期刊是连续出版物、不是年度届次，所以我按"不带年份"实现；若你要
   `TASLP2020` 这种形态，改一行即可（`code/venue_key.py: resolve_venue_key`）。
3. 没有通用缩写的期刊就用它的短名当 key（`Neurocomputing`、`IEEE Access`、`中文信息学报`…），
   与 `Nature Machine Intelligence` 这个例子同口径。

## 2026-10-15（续 2）: arXiv 作为 venue key；删掉裸的 Findings

> arxiv的venue就写做arXiv，作为venue key没问题。不存在这个会议：Findings / Findings of the Association
> for Computational Linguistics。Findings一定是关联到ACL、EMNLP等某个会议的。如果没有注明，那应该
> 视为是Findings of ACL。

1. **arXiv → `venue_key = arXiv`**（不带年份），大小写不敏感的子串匹配，所以
   `arXiv preprint arXiv:2402.18567`、被截断的 `arXiv preprint arXiv …`、`arxiv.org/abs/…`、
   甚至 `URL https://arxiv. org/abs/…` 都落到同一个 key；已知会议与 arXiv 同时出现时会议优先
   （`ACL 2024 (arXiv:2402.18567)` → `ACL2024`）。
2. **删掉裸的 `Findings` 键**：未注明主会的 `Findings of the Association for Computational Linguistics`
   现按 **`Findings of ACL`** 处理（+年份）；注明了主会的仍各归其主（`Findings of EMNLP2024` 等）。
   词表从 168 降到 167 条（84 会议 + 83 期刊）。
3. 其它预印本服务器（bioRxiv / medRxiv / SSRN / TechRxiv / Research Square / preprints.org）
   **我按"只做你明确要求的事"没有动** —— 它们仍是 raw，已列进 issues.md 等你一句话。

## 2026-10-15（续 3）: 其他预印本服务器按同逻辑命名

> 其他预印版服务器也按照一样逻辑命名。

`bioRxiv` / `medRxiv` / `SSRN` / `TechRxiv` / `Research Square` / `preprints.org` 各以**服务器名**为
`venue_key`（不带年份，子串匹配，含 `researchsquare.com` 域名形态）。只写 `Preprint`、没点出服务器名的
仍保持 raw。顺带修掉一个潜伏 bug：宿主名里的 `www.`/`kdd.org`/`iclr.cc` 原本会命中 `WWW`/`KDD`/`ICLR`
会议（短缩写只看了词边界）—— 现在缩写两侧额外拒绝相邻的点；当前数据零影响（含 `www.` 的 venue 0 条）。

## 2026-10-15（续 4）: `venue_key_source` 的取值改名 canonical → normalized

> 我希望叫做normalized请修改并更新文档。

`venue_key_source` 的取值 `'canonical'` → **`'normalized'`**（常量 `SOURCE_CANONICAL` →
`SOURCE_NORMALIZED`），含义不变：key 来自词表（会议/期刊/预印本服务器），即"venue 被认出来并换成了
规范名"；`'raw'`（原串照抄）与 `null`（没有 venue）不变。存量已用同一个工具迁移
（备份 `output/venue_key_backup_20261014_201404/`，幂等复跑 0 改动）。
`VENUE_CANONICAL` 表与 `canonical_venue()` 函数**名字未改** —— 它们指的是"规范名"本身，
且与 3.a.2 的同名概念对齐；若你希望这两个也跟着改，说一声。

## 2026-10-15（续 5）: 保证新抓的数据都带 Cite 对话框信息（默认开启）

> 请保证scholar新抓下来的数据中获取了该信息。

把 Cite 对话框那一步从"可选"改成**默认开启**：新抓/重抓的每条引文都会写 `citation['cite']`
（五种格式 + BibTeX），其中 **Chicago 给全作者全名**、**Vancouver 给 venue 全称 + 卷期页**、
**BibTeX 的 `author` 也给全作者全名** —— 这三样正是引文列表页给不了的。
用户若想省请求可显式 `--no-cite-formats`（或在 `crawler_config.json` 写 `"cite_formats": false`）。

两个仍然成立的前提（已写进文档）：
1. 只有带 `cid` 的条目能寻址对话框 —— 目前全库 39/9,028 条有（存量条目要重抓才会带上 `cid`）；
2. 该条目 venue 已完整**且** authors 已是全名时**不发请求**（对话框没有新东西可给）。

## 2026-10-15（续 6）: 确认 Cite 默认开启 + `venue_key` 优先用对话框里的完整 venue

> 这是现在我希望的默认行为。（追问后确认："这两个都是"）

1. **Cite 对话框默认开启**（上一轮已实现）→ 确认保留，不再改动。
2. **新增（本轮）**：`citation['cite']` 存在时，`venue_key` 改用对话框里的**完整 venue**：
   优先 BibTeX 的 `journal` → `booktitle` → `series`（未截断的真实发表地名），拿不到才退回列表页
   那个被 Scholar 截到 ~25 字符的 `venue`。**五种格式化串故意不解析**（venue 夹在作者/标题/卷期之间，
   解析有把标题当 venue 的风险）。抓取时写完 `cite` 立即刷新这两个派生字段；数据修复工具用同一个
   函数，所以"先抓的行后来补上对话框"会在下次跑脚本时自动升级（存量当前 0 条有 `cite`，故实测 0 改动）。

## 2026-10-15（续 7）: 查 KNOWN_ISSUES 里 crawler 相关部分后动手

> 再查一下known issues里跟crawler相关的部分。→ 动手

按上一轮列出的清单执行 (a)+(b)：
- **(a) 修 K78**：direct 模式的中断快照缺 `direct_fetch_diagnostics`（连 `fetch_strategy` 也是 null）
  → 重新装载后被推断成 year 模式，**2/25 的中断抓取被判为 complete**（`need_fetch=False`），
  剩余引用永远不会被抓 —— 这是静默的少抓，不是"只是少个诊断字段"。已修 + 回归测试。
- **(b) 三处过期文档对齐**：crawler `_work_notes.zh.md` 的「项目结构」节（K80）、crawler
  `issues.md` 六.1「默认关闭是刻意的」（`6f83505` 起默认开启）、`TO_RUN.md` 第 3/4 条
  （第 3 条的 `--paper` 参数不存在 ✗、数字过期）+ 新增第 5 条（K76 的验证通道）。

## 2026-10-15（续 8）: 用户搬了 papers 的物理位置，要求核对并更新全部文档与代码

> 请注意，我把 papers 的物理位置搬到了阶段一中，现在他是 output 下的一个带 author 名的目录。
> 然后在阶段 2、3、4 中都是通过符号链接向这个位置的子目录进行读写。请确认一下有没有问题，
> 然后帮我更新所有文档和相关代码。

核对结论（实测）：树完整（27 GB / 241 篇 + `progress.json` + `old/` + `.shared/`）；
阶段 2 的 `SHARED_ROOT/papers`、阶段 4 的 `WORKSPACE_DIR/paper_downloader/papers`、
3.a.1/3.a.2/3.b 的两跳链接都解析到同一棵树且可写；不会被 git 提交（在阶段 1 的 gitignored `output/` 下）；
阶段 1 没有代码会删/清 output 下的目录。**发现并修掉/记下的问题**：① `preflight.sh` 用 `find "$PAPERS"`
但 `$PAPERS` 现在是符号链接 → 计数恒为 0（改用 `find -L`，实测 0 → 241 篇）；② 远程 SSHFS 只挂
`paper_downloader/` 时相对链接的 `..` 落在挂载点外 → 链接悬空（文档里加了警告与两种解法）；
③ 阶段 4 没有自己的 `papers` 链接（走阶段 2 那一跳），已在根文档写明。

## 2026-10-15（续 9）: 把"创建论文目录 / 按变化的 JSON 调整顺序与 index"的代码搬到阶段 1

> 我已在阶段 2 采用 -o 挂载，在远端服务器上可以正常看到 papers 的内容。请核对代码，
> 把创建 papers 下的论文目录、根据变化的 json 调整目录顺序和 index 等代码都移动到阶段一。
> 注意 bibtex 的文件名也有序号，并且它应该是跟 pdf 一致的。
> （测试流程建议：以 `R-prm: Reasoning-driven process modeling` 这篇论文为样例。）

本轮完成**第一步**：布局与编号逻辑的宿主搬到阶段 1（`code/shared/papers_layout.py`），
阶段 2 变薄模块；**行为一字未改**（阶段 2 的 530 例原样通过，见提交信息）。
前置条件（远程代码可见性）已先解决：`<容器根>/stage1_code` 符号链接 + 注入器两处都试。
测试样例如你所说：pub.no=31（56 引用、`EMNLP2025`）。

## 2026-10-15（续 10）: 已下载过 bib 的条目，venue 一致就不再访问 cite/bib

> 注意 crawler 下载 cite 和 bib 也是比较大的访问量。如果当前论文已经下载过 bib，做一个简单的测试，
> 当前线上的 venue 和已保存的 bib 中的 venue 不一致时，再更新 bib，否则不用再访问 cite 和 bib 了。

已实现：`code/venue_quality.py` 新增 `venue_consistent_with_saved_bib()`，并接进**唯一判据**
`citation_needs_cite_dialog()` 的第一条 —— 已保存 bib 的 venue 与本次线上 venue 一致（折叠后相等，
或短的一侧 ≥12 字符且是另一侧前缀，因为线上串常被 Scholar 截断）→ **不访问 cite、也不访问 bib**；
不一致才去更新。测试 491 → 499。

## 2026-10-15（续 11）: 继续 Y-6 步骤 2（用户：继续推进，需要讨论再讨论）

> 继续做上面的步骤 2。（随后）继续，如果遇到什么需要讨论的问题再讨论，否则继续推进。

按上一轮记录的正确做法重做并成功：两个 `repair_*` 的库部分搬进阶段 1 的
`code/shared/papers_repairs.py`，**消费方模块优先**的符号解析让阶段 2 既有的打桩继续生效；
阶段 2 测试 **539 → 543 全绿**。

## 2026-10-15（续 12）: 继续步骤 3，遇到需要讨论的问题（用户要求：有问题就讨论）

> 继续。（上一轮）继续做上面的步骤 2。……如果遇到什么需要讨论的问题再讨论，否则继续推进。

步骤 2 已完成并提交（阶段 2 539→543 例全绿）。步骤 3（阶段 1 接管目录创建/编号/改名/归档）
接线写完、第一次 apply 跑通，但幂等测试暴露真问题：**阶段 1 新建的空目录会被下一轮 plan 当孤儿
归档、再被建回来**（认领靠阶段 2 的 `paper_meta.json`）。已回滚保持全绿，四个候选做法待你选。

## 2026-10-15（续 13）: `paper_meta` 交给阶段 1，并补 venue_full / venue_key

> 1. 把paper_meta的创建交给阶段1。 2. paper meta中的内容跟bibtex有大量重叠，是否可以一并进行
> 处理？以bibtex为主？并且加入venue_key字段?
>
> （澄清后）你说的对，我搞错了，paper_meta中更新venue_full和venue_key即可。

已按此落地：阶段 1 建目录时写 `paper_meta.json`（含 `venue_full` / `venue_key` /
`venue_key_source`），阶段 2 只补 `total_collected_citations`；两者共用共享件的唯一构造器。
阶段的 dry-run 默认不落盘。

## 2026-10-15（续 14）: 按 Y-7 撤回越界（用户：按此迁移 → 开始执行）

> 我在Y-7里分析了这个情况，请结合分析一起来解决这个问题。注意严格按照数据流动的方向建立依赖，不要偷懒。
> （随后）好的，开始执行。

已撤回两个 `repair_*` 的前移（回阶段 2），`papers_maintenance` 不再改阶段 2 的进度文件，
新增"依赖方向"源码级守卫；阶段 1 514 例、阶段 2 539 例全绿。

## 2026-10-15（续 15）: 继续执行（Y-7 动作 2：identity 搬阶段 1）

> 继续执行。

已按"数据产生者"把 `shared/identity.py` 搬到阶段 1，阶段 2 删副本改消费方形态，四个消费方映射改一行，
两个守卫全绿（四个消费方守卫原样通过、阶段 2 539 例 OK）。

## 2026-10-15（续 16）: 引用编号持久化（用户：按这个策略进行）

> （我说明"一次性种子"与"编号不可变"后）好的，可以，那就按照这个策略进行。

已落地第一步：`code/citation_index.py`（不可变分配器：沿用 / 水位 +1 / tombstone 永不复用）
+ 11 例测试，阶段 1 共 525 例。分配器不自造判据 —— 身份委托共享件 `identity.py`。

## 2026-10-15（续 17）: 种子工具（用户：开始吧，做完再跟我说）

> 开始吧，如果没有什么以为，就做完再跟我说。

已完成"不可变分配器 + 一次性种子工具（真实数据 dry-run 全绿）"。**未 apply** —— 抓取主流程还没接线，
现在种会被下次抓取丢掉；接线后一起做。

## 2026-10-15（续 18）: 用户选 A（回滚种子）

> a

已回滚（sha256 校验、citation_index 块归零），接线代码保留并提交；种子改为"并集"版后再种。

## 2026-10-15（续 19）: 确认阶段 1 产物更新 → 种子生效

> 更新

已确认并 apply 种子（241 篇 / assigned 9,172 / retired 1,081）；213 条差异定性为**上游引文变动**
（两次抓取之间），因此按既定规则退役 + 下游归档，不做并集。

## 2026-10-15（续 11）: 启动加载 cookie 后不该再回写

> 请检查一下 crawler 开头的处理方式：… Loading saved cookies from ./output/curl.txt … Saved cookies to ./output/curl.txt
> 为什么 load 了一个 cookie 还要做修改？

排查结论：**不是修改，是"把刚读出来的那份原样写回去"**（白写）。已按用户选择的**方案 B** 修掉：
`save_curl_to_file()` 现在**内容逐字节相同就不写盘**（并返回"是否真的写了"），调用方据此才打印那行日志。

## 2026-10-15（续 12）: 去重不许减少"已抓数量"；cite/bib 要并进每页抓取

> 注意，如果抓取已经完成，即使去重了，也不要减少相关数量，否则下次又要重新抓取，就浪费了。
> 第二个问题，请把获取 cite 和 bibtex 放到每次抓取过程中，跟每一页的引用抓取放在一起。否则很容易被发觉抓取异常。

第 1 件本轮完成（用户选"现在就做并单独提交"）；第 2 件按用户选的**逐页**粒度，下一步实施。

## 2026-10-15（续 13）: cite/BibTeX 并进每页抓取（逐页）

> 第二个问题，请把获取 cite 和 bibtex 放到每次抓取过程中，跟每一页的引用抓取放在一起。否则很容易被发觉抓取异常。
> （用户选定粒度：逐页。）

已实现：`citation_fetch` 的两个"本页抓完"回调 → `fetcher._on_citations_page` → 只取**本页中还没取过、
且判据说值得取**的行的 Cite 对话框；批量段落保留作兜底。

## 2026-10-15（续 14）: 弃用 BibTeX；venue 与作者全名改从 cite 的格式串解析

> https://scholar.googleusercontent.com/scholar.bib?... 这是刷新后的bibtex路径
> 我打开这个链接是正常的，但是点bibtex出问题了，看来我们还是不要访问bibtex为好？
> 还是不取吧。在cite里其实也有venue。请解析一下这个格式：
> `Yi, Sibo, …, and Qi Li. "Jailbreak attacks and defenses against large language models: A survey." arXiv preprint arXiv:2407.04295 (2024).`
> 大致是第一个句号前面是作者，引号里面是论文标题。最后一段是作者、年份等信息。
> 是的，作者全名也要存下来。cite的这个信息组织的很好，要好好利用。

已实现解析（venue = 收尾引号之后、剥掉尾部 `(2024).`；作者 = 引号之前、去尾句点），
并把结果存进 `citation['cite']` 的 `venue_text` / `authors_full`（+ `*_source`）；
`citation_venue_key()` 优先级改为 **BibTeX 存量字段 → `venue_text` → 列表页 venue**。
**下一步**：默认不再请求 BibTeX（你已定），并修掉"bib 失败被当成封锁、触发人工验证码"。

## 2026-10-15（续 15）: 只解析 Chicago

> 我觉得的chicago就有足够的信息了，其他MLA等只是显示不同而已。就不需要重复处理了。

已改为**只解析 Chicago**（去掉 MLA 回退）：MLA/APA/Harvard/Vancouver 是同一份信息的不同显示，
Chicago 已含作者全名 + 未截断 venue；少一处解析就少一处"把标题当 venue"的风险。

## 2026-10-15（续 16）: 用 Chicago 修正当前论文的信息

> 验证如果发现不一致，可能当前论文的信息跟之前保存的有变化。结果用来更新当前的论文信息。

已实现 `apply_chicago_correction()`：Chicago 与当前条目的 `title`/`authors`/`venue`/`year` 不一致时，
用 Chicago 的值**更新当前条目**（改动记进 `cite.corrected` 供审计）；`url`/`cites_id`/`cid` 一律不动。

## 2026-10-15（续 17）: 弃用 BibTeX（代码/数据字段/文档一并删除）

> 是的请处理，注意在文档中也应该写明放弃了bibtex，相关代码和数据字段删除。

已删除：BibTeX 下载整条路径、`parse_bibtex` 与两个私有助手、`bib_*` 统计、条目里的 `bib_url`；
缓存写出时剔除 `bibtex`/`bib_url`（存量随之清掉）。文档（AGENTS.md/README.md，含根 AGENTS）已写明弃用。

## 2026-10-15（续 18）: 清掉延迟分类器里的 BibTeX 遗留

> 清掉

已删除 `detail_path_delay_factor()` 里的 `scholar.bib` / `output=citation` 分支与文档串对应项，
测试改成**钉住反例**（签名 bib 链接不再打折：命中它返回 1.0），`AGENTS.md` 两处同步。

## 2026-10-15（续 19）: Cite 对话框的 Referer 晚一格 —— 只修这一处

> crawler的这种现象是不是不太对：URL: https://scholar.google.com/scholar?as_ylo=2025&as_yhi=2025&hl=en&as_sdt=2005&sciodt=0,5&cites=5394525667202485226,8130669678676701918,3270838981782957417,3171080340502856000&scipsc=
>         Request URL: https://scholar.google.com/scholar?as_ylo=2025&as_yhi=2025&hl=en&as_sdt=2005&sciodt=0,5&cites=5394525667202485226,8130669678676701918,3270838981782957417,3171080340502856000&scipsc=
> 19:51:04 [INFO] Getting ...（略：抓 2025 页，Page items: 10，编号 452-461）
>         Request URL: https://scholar.google.com/scholar?q=info:44BcOmzPt1MJ:scholar.google.com/&output=cite&scirp=0&hl=en (referer: https://scholar.google.com/scholar?as_ylo=2023&as_yhi=2023&hl=en&as_sdt=2005&sciodt=0,5&cites=5394525667202485226,8130669678676701918,3270838981782957417,3171080340502856000&scipsc=)
> 19:52:17 [INFO] HTTP Request: GET https://scholar.google.com/scholar?q=info:44BcOmzPt1MJ:scholar.google.com/&output=cite&scirp=0&hl=en "HTTP/2 404 Not Found"
>         [19:52:25] Blocked fetching ...: Cannot Fetch from Google Scholar.

给出的诊断（三条）：① 404 被当成封锁/验证码（scholarly 的 404 分支 + `_max_retries=1` →
`MaxTriesExceededException`，PageVisit 不看状态码，交互模式下整轮停摆要人解 captcha）；
② 当时有**两个 crawler 实例并行**打同一个 IP/cookies（`..._185435.log` 与 `..._185836.log`）；
③ Referer 那行是"晚一格"的真话（header 只在列表页翻页/探针/session 重建时刷新）。
问用户要不要改，并给了三件：①4xx 与限流分开处理、②单实例锁、③Cite 对话框带"当前页"的 referer。

> 我觉得只做3

只改了第 ③ 件（`code/scholarly_session.py`：新增 `is_cite_dialog_url()` + `patched_get_page()`
发请求前刷新 Cite 对话框的 referer）；① 与 ② 未动。

## 2026-10-15（续 20）: AGENTS.md 不写测试数量

> agents.md中不要涉及测试用例的具体数量，防止未来漂移

确认范围后（"只清汇总计数"；`citation_analysis_info/README.md` 里那一处一起去掉）已落地：
7 个 `AGENTS.md` 的汇总计数删除，根 `AGENTS.md` 写明这条约定；逐文件的"（N 例）"保留。

## 2026-10-15（续 21）: stall 判据改成"两次完成的遍历、结果条数相同"

> 把stall改强一些，如果连续两次抓取完成了遍历，得到结果数量也相同，那即使没有达到预期也认为抓取完毕了。

已落地：`fetch_outcome_signature()` 只记"这次遍历拿到多少行"（`direct:N` / `year:N`），
不再把 Scholar 自己的目标（`histogram_total` / `scholar_total` / 短年清单）写进签名；
`record_fetch_outcome()` 只在 `complete_fetch_attempt is True`（遍历确实跑到尾）时才计数。
依据是当天的日志诊断：同一篇论文的直方图在 190/200 ↔ 194/201 之间抖动，旧签名每轮都"变新"，
stall 计数永远攒不到 2，于是每轮白走约 58 个列表页。

## 2026-10-15（续 22）: 检查项目里需要跟进的内容 → 修 `citations_meta` 重写吞掉 `venue_key`

> 检查一下项目内需要进一步跟进的内容。（随后：依次处理上面的问题，直到全部完成）

检查发现：阶段 1 新增的 `citations_meta.json` 主体写入（Y-9）是"照抄条目里那份字段"，
于是缓存恢复的引文行（不带 `venue_key` / `venue_key_source`）会把盘上已有的 key 覆盖掉 ——
实测阶段 2 `backfill_venue_key --apply`（当天 04:24）补的 **7,901 条**在 18:5x 的重抓后
只剩 168 条。已修：派生字段改成**每次序列化重算**（`citation_venue_key()`，与抓取时同一入口），
并加"派生键永不降级"（盘上同一条引用的 `normalized` 不被 raw 顶掉，按身份判"同一条"）。
附带记 `TO_RUN.md`：被清掉的那批等抓取跑完用同一个回填工具补回并复核。

## 2026-10-16 凌晨（续 23）: 截断的 venue 不给 key；产品文件的派生键也重算

> 待你拍板的产品项：① 引文侧被 Scholar 截断的 venue 怎么给 key（我倾向 ①截断不给 key + ③唯一可判定的前缀补规则）；② 3.a.2 仍保留裸 `Findings` 兜底键、与阶段 1"没有裸 Findings"口径不一致；③ crawler `suggestion.md`（已标"暂不实现"）是否按约定删除；④ `enrich_info` 与 `merge_analysis` 缺 `README.md` 是否补。
> → **全部四项都做**。

已落地：① `TRUNCATED_VENUE_PREFIXES`（三个显式前缀）+ 截断一律不给 key；产品文件在序列化前
用新增的 `refresh_venue_keys()` 重算派生字段（缓存行不再丢 key）；② 3.a.2 删掉裸 `Findings`
键、generic 全称由 `Findings of ACL` 的别名承担；③ `suggestion.md` 的结论并入 `issues.md` 后
用 `git rm` 删除；④ 补 `enrich_info/README.md` 与 `merge_analysis/README.md`。
存量按新规则收敛：清掉 4,611 条截断 raw 键、升级 68 条（阶段 2 的 `backfill_venue_key --refresh`）。

## 2026-10-16（续 24）: Y-9 的存量主体对齐，现在做

> 那你现在来处理吧。

已落地：新增阶段 1 的 `code/data_upgrade/align_citations_meta.py`（默认 dry-run、`--apply` 写前
逐文件备份 + manifest、幂等；只重写不一致的、走同一个写者、下载字段与退役编号原样保留；
没有 `-p`，因为 `-p` 的解析器宿主在阶段 2、阶段 1 引它是向后依赖）。
真实库上只改了 **3 篇 / 3,167 条**（缺 Cite 对话框全名与未截断 venue 的那三篇），
对拍差异收敛到**只剩"产物侧没有 venue_key"**（等下一次抓取补齐）。
**Y-9 仍剩第 ② 步**：阶段 2 停止写主体（建议与"换输入快照"一起做，否则旧世代输入会把对齐好的
字段顶回去）。

## 2026-10-16（续 25）：继续处理 —— Y-9 收口 + 顺手修 `&`/`and`

> /goal 继续处理这些问题

已落地：① Y-9 第②步 —— 阶段 2 不再重建 meta 主体，只维护自己的键（`local_filename` 只在缺失时补、
`_` 前缀运行期事实、`fail_reason`）；② 阶段 2 的输入快照换成阶段 1 今晨的产物（旧世代备份
`paper_citations.json.old-20261016`）；③ 在新快照下跑 `--reconcile-only`（离线补齐 122 个 PDF，
`progress_missing` 903 → 0）；④ `&`/`and` 在匹配时折叠（真实库只影响 1 条 → 已升级成 `TKDE`）。
新发现记 `KNOWN_ISSUES.md` K144：**有整篇都没有 `cites_id` 的行**，而 K125 的合成键规则目前只在
阶段 2 ✗ —— 主体既然归阶段 1，这条规则该由阶段 1 产出（待你拍板搬法）。

## 2026-10-15（续 23）: 参与 stall 比较的必须是"走完全部页面"的行数

> 注意上面说拿到的行数完全相同得是访问完全部页面拿到的行数，而不是中断情况下拿到的行数哈。

已落地：`PaperFetchState.visited_every_page()` 是"这次有没有走完计划"的唯一判据 ——
`complete_fetch_attempt is True`（封锁 / 空页 / 中断都不算）**且**没有年份记录是
`partial_resume_completed`（续跑段做完就提前 break、余下年份不走的那个分支）。
不满足就完全不折进计数（既不算一次、也不清零）。顺带核过：比较用的行数是整篇的行集合
（本次抓到的 + 已覆盖年份的缓存行），不是"本次翻过的页数"。

## 2026-10-16（续 24）: Cite 对话框 404 = 记录句柄没有对话框，不算封锁

> 所以确实有可能这个url就是404？那这两篇论文有什么差异吗？
> 你的意思是cluster的而不是具体paper的可能没有cite？
> 我们找个引用少一点的论文，逐一尝试一下，你看行不行？（→ 选 no=113）
> 好的，你开始处理吧。我怀疑我们对cluster类的论文在scholar内部的组织还没有全部理解。先按照当前知道的处理吧。

实测（`output/probe_cite_rows.py`，论文 no=113 + 两个对照，同会话同分钟）：`44BcOmzPt1MJ`
**404**（Google 自己的 404 页，1642 字节），`XNR1XcrxA1QJ` 与 `4fZewaSVrhQJ` 各 200 + 5 种格式。
按当前理解落地：状态码记进 `SessionContext`；detail 类页面的 404/410 直接抛
`RecordUnavailable`（不重试/不冷却/不弹验证码）；`cite_format` 记带时间戳的否定条目、
7 天后自动重问。"我们对 cluster 组织还没理解全"写进 `issues.md` 第九节（含未回答的问题）。


## 2026-10-16（续 25）: 「换这一篇」= The first impression problem（no=89），并给出新 cookies

> The first impression problem: Internal bias triggers overthinking in reasoning models  换这一篇
> （随后贴了一段在浏览器里解过验证码后 Copy as cURL 的完整 curl）

`.com` 仍 TLS 级拒绝、`.hk` 的 `cites=` 端点当时被挑战，所以先用这段新 cookies 跑通了探针
（写进 `output/curl.txt`，gitignored）。结果：列表页只有 **3 行**（banner 就写 `3 results`、无分页），
这 3 行 Cite 对话框全部 200 + 5 种格式；对照组 `44BcOmzPt1MJ` **在新 cookies 下依旧 404**（第 4 次），
`XNR1XcrxA1QJ` 200。更关键的是：profile 说 15、库里 16 行、现在列表只有 3 行 —— 同一个 cluster 的
结果集不是固定对象（详见 `issues.md` 第九节的补充实测）。


**拍板结果**：搬成共享件、阶段 1 产出合成键 ✓ —— 已落地（`code/shared/citation_key.py` 逐字搬自阶段 2，
阶段 1 写 meta 时给 id-less 行补键；全库 9,244 行现在都有 `cites_id`，其中合成键 2,160 条；
搬迁前后算出的键 sha256 完全相同 ✓）。

## 2026-10-16（续 26）: 清理日志里的重复内容，组织日志的层次结构（只做 crawler）

> 好的，可以清理一下日志，现在日志里有一些重复内容，请想办法组织一下日志的层次结构。主要针对crawler项目。
> （方案确认时选）先做 Step 1：结构骨架 + 去重 + 级别；旧日志保留最近 30 次，其余移到 output/logs/old/

实测到的重复：同一 URL 相邻打两遍（`URL:` → `Request URL:`）、`Year N done/compare/status` 三行说一件事、
21 条 `=` 横幅（Phase 1 区域连续 6 条）、`Author ID:` ×4、缩进手写 2/4/6/8、时间戳只覆盖部分行、
`-v` 完全无效。已按 Step 1 落地（`run_log` facade + 去重 + 级别 + 归档 30 个），
Step 2（把 `citation_fetch.py` 更深的诊断行也迁进 facade）留给下一轮。


**拍板**：A/B/C 三件都做 ✓ —— 已落地：① 巡检加"下游陈旧产物"一类（编号 ∉ meta 才算问题，
旧名只记 note）；② 收掉 K78 残留的 year 推断结构陷阱（只认真实 probe）；③ 台账过时状态更正
（Y-9 / K122 / K114 / K109③ / Y-9 §五 的 `local_filename` 归属）。

## 2026-10-19（续 21）: 日志收口（选 A）+ 找回年份/页码进度

> 感觉日志越来越复杂了

给了三条路（A 做完迁移 / B 退掉结构化层 / C 只降噪）与数据（423 行里 187 行新式、227 行旧 print、
9 种缩进、62 处 run_log vs 205 处 print）。

> 那就做A。另外也有一些以前的日志信息丢失了，比如我现在也看不出来当前抓取到某个年份的第几页了。

已做完 A：`code/` 下除 `interactive.py`（交互提示）与 `RunLog.write` 外再无 `print`；
并新增逐页 INFO 进度行 `2025 · page 3 · 10 items`，补回"哪一年、第几页"。

## 2026-10-19（续 22）: 等待秒数回到 INFO

> 为什么没有等待秒数相关的信息？

> 不用测试了，按照这个改吧。

解释：是我按"INFO=结论、DEBUG=每次请求细节"把它压到 DEBUG 了，而这造成了"每次请求静默 1.5 分钟、
5–10 分钟长休反而有字"的错位，且那行是带 elapsed/页数的心跳。按提议改成一行 INFO：
`waiting 74s · elapsed …`（重试同样 `waiting 74s (retry 1/2) · …`），未加测试。


**你的要求**："如果抓了 46 条，其对应的 cite 对话框中的信息应该根据需要更新进入 214 条中已有条目。"
已落地：年份重扫"缓存全留"时，同一身份的新行不再整条丢弃 —— 把它的 `cite`（缓存更缺时）与 `cid`
（缓存没有时）并进缓存行；身份字段一律不碰，新的更差时也不降级。阶段 1 测试 620 → 621 全绿。


**你的要求**："输入过验证码之后，有时候还会碰到 mandatory break，我希望这个 mandatory break 计数清零。"
已落地：解验证码成功时把长休的计时窗口重排（`reset_break_counter()`），只动长休、不动会话刷新；
阶段 1 测试 621 → 623 全绿。

**你的要求**："现在需要track的论文总数是多少？已经下载多少？其中有多少是跨论文共享的？我们用的是hardlink对吧"
已核对（只读）：241 篇 / 9,037 行 / 8,352 个唯一作品；进度表 downloaded 5,678（含 177 条已退役）；
跨论文共享 579 个作品（meta 口径）/ 437 个已下载；`RECONCILE_MODE=hardlink` 生效，磁盘 6,104 个文件 /
5,542 个 inode / 994 个名字共享 inode。

**你的要求**："这些数字对的上吗？有什么问题？"
对账发现四个口径被混用，以及三处真实数据问题 + 一处阶段 1 写者问题：退役记录虚高、跨 `cites_id` 硬链接
（9 组）、文件状态与磁盘不一致（37 个文件，其中 10 个是 HTML 假 PDF），以及本条的 meta 重复行。

**你的要求**："请逐一处理上述问题。"
阶段 1 这一侧落地上面的写者修复 + `dedupe_meta_rows` 存量工具（K152）；阶段 2 的三处见其
`paper_downloader/AGENTS.md` 与根 `KNOWN_ISSUES.md` K151。


**你的要求**："我觉得不要这个60会比较靠谱一些。"（选 C：保留偏移 + 连续 N 次没收全就从 0 重扫）
已落地：诊断记 `short_attempts`，连续 3 次没收全 → 下一次该年从第 1 页重扫（按身份键去重）；
阶段 1 测试 629 → 631 全绿。代价：进入重扫状态后每次运行多翻已抓过的页（约 12–24 分钟/次，视年份大小）。


**你的要求**："如果重扫第二次跟第一次的结果一样，那应该认定是网页信息与probe不符。"
已落地：重扫（从第 1 页）结果与上一轮**完全相同** → 该年判死（`stalled` + `stalled_probe`），gap 记 0、
汇总扣掉陈旧声称、之后跳过该年；probe 涨了就自愈。阶段 1 测试 631 → 633 全绿。

## 2026-10-19（续 23）: 404 行带标题 + 逐页钩子不再静音

> A

（A = 把行标题写进 404 那行 + 把逐页钩子的 `print_fn` 接到 run_log。）
实现时把级别定在 **INFO**（不是原来提议的 debug）：成功行不打印，只有失败/否证才走这条路，
若压到 debug，标题就只在 `-v` 下可见 —— 与上次等待行同样的错。

## 2026-10-19 阶段 1 阶段性落盘

> 要不让阶段1做阶段性落盘吧。每处理完1篇论文的引用，就将其全部落盘。

用户随后明确：**阶段 2 不需要改动**，不要自主跑整套程序，只做小规模、可控、不碰数据文件的测试。
因此实现方式是：阶段 1 每完成一篇就写一份**完整 schema** 的 `author_<ID>_paper_citations.partial.json`
（`papers` 始终含全部论文，未处理的沿用上一版引文），阶段 2 现有输入格式即可直接读取。

## 2026-10-19 深夜：stalled 阈值改为 1 + 两处记录缺陷

**你的输入**：

> 帮我检查一下日志。这篇论文之前刚刚抓取过，是不是不应该重复抓取？

（附日志：`[1/241] Deep matrix factorization …` / `fetch (1377 cached, seen=1380,
scholar=1376 unchanged; recheck by year; drop unyeared)`。）

说明：这篇在 12:28 那一轮已经抓完（2021 年走完 23 页），但 2021 的 220 < Scholar 声称的 222，
所以按年判据仍是 partial、又进了计划。查代码后说明它不是"该跳过却被重抓"，而是
`STALL_AFTER_ATTEMPTS = 2` 要求**第二遍**同样的结果才判死；同时发现两处记录缺陷。

**你的要求**："STALL_AFTER_ATTEMPTS = 2 改成1吧。其他的bug也请一并修改。"

已落地：阈值 1；`_normalize_year_records()` 保留 `short_attempts` / `stalled` / `stalled_probe`；
逐年 `cached_total` 按落盘行数收口（`resync_year_record_counts()`）。阶段 1 单测全绿（新增 3 例）。

## 2026-10-19（续 24）: cite 下载量统计 + 按日志规范重做

> 请在日志里统计一下下载了多少cite，也在日志里输出

> 注意之前日志有相应的规范做法

按规范重做了：一条 INFO 结论行（覆盖率 + 本轮下载/404/失败/跳过/无 cid），
`── Cite dialogs · N row(s) to resolve ──` 只在有活时打（`_cite_work()` 预算），
旧的 `citation formats resolved:` 降 DEBUG 的 `cite pass:`，cite 文件写入数回到 `output` 模块下。

**你的输入**（贴出 httpx/scholarly 的两行）：

> 21:51:04 [INFO] Getting https://scholar.google.com/scholar?oi=bibs&…cites=…
> 21:52:04 [INFO] HTTP Request: GET … "HTTP/2 302 Found"
> 21:52:08 [INFO] HTTP Request: GET https://www.google.com/sorry/index?… "HTTP/2 429 Too Many Requests"
> 这是不是也有问题？

说明：302 → `/sorry/` 是 Google 的拦截流程，判定链本身没错（最终 429 被识别为 block）；
但发现两处问题：① 被 302 送到 sorry 页这件事在 run log 里没有痕迹；② `httpx` / `scholarly`
的 INFO 行绕过 `run_log` 直接打 stderr（括号格式），既污染现场又从不进日志文件。

**你的要求**："a+b吧"

已落地：`block_redirect_target()` + `ScholarBlockedRedirect`（重定向到 `/sorry/` 即算 block，
即使 sorry 页回 200）+ `setup_logging()` 把 `httpx`/`httpcore`/`scholarly` 压到 WARNING（`-v` 给回 DEBUG）。
你明确只做 a+b，**没有**动 markers（captcha/unusual_traffic/consent）的升级。

**你的要求**："失败的测试要处理一下。"

已落地：整套 34 条失败（24 F + 10 E）**清零**，而且整套从 500 秒降到 1.3 秒 —— 根因是
`tests/test_checkpoint_handoff.py` 先 import 了 `code.*`、没先 import `tests.conftest`，
于是 `scholarly` / `openpyxl` 的测试桩没装上，真的 Navigator/Workbook 顶上来（还顺带真的走了网络）。
另补两处：conftest 现在检测到这种顺序会直接 `RuntimeError`；`test_year_fetch_main` 的
`FakePaperFetcher` 补上 `write_baseline` / `has_pending_work` / `has_cite_format_work`
（你工作区里 `main()` 新调用 `write_baseline` 那次改动）。

**你的要求**："现在crawler显示的信息太少了，能不能屏幕上显示的简洁一点，但是日志文件里显示全部信息？"

已落地：`run_log` 现在有**两个阈值** —— 屏幕 INFO（只留结论）、日志文件 DEBUG（一行不少）。
每页进度、每次等待、每个年份的状态与对比全部从 INFO 降到 DEBUG；日志文件里照旧有
（`main()` 把文件 `attach_file()` 给 run_log，屏幕过滤掉的行直接写文件，打印出来的行仍由
TeeStream 镜像，各一份不重复）。`-v` 只降低屏幕。屏幕上"活着"靠每 8–12 页一条
`Mandatory break …` + 每篇一行。

**你的要求**："另外，我发现mandantory stop每10个页面就会发生，是不是计数出现了问题？"

确认**计数确实错了**，而且不是随机数的问题：`Mandatory break` 用 `total_page_count` 判，而那个
计数器数的是**每一次请求**（引用列表页 + 每行的 Cite 对话框 + 详情页）。抓一页会顺带发 0–10 次
对话框请求，于是"每 8–12"退化成"每 1–2 个列表页就长休 3–6 分钟"——日志里那串 +11 就是
10 次对话框 + 1 页，不是抽签抽到 10。证据：那份 9 小时日志里只有 **89** 条逐页行，却有 **53**
次长休，计数器一路到 727。

已落地：新增 `ctx.citation_page_count`（只数引用列表页），长休与会话刷新按它判；心跳/汇总里
把两个数分开写（`89 pages / 812 requests`）。

**你的要求**："但是我发现日志里已经不出现下载的论文标题之类的信息了，这个对诊断问题非常不利。"

核对：`output/logs/..._20261020_074203.log` 里**有**每篇开头那行（`[1/241] Deep matrix factorization…`、
`[2/241] Findings…`）；但一篇论文要抓半小时，中间几百行（心跳、长休、年份状态）**都不带论文名**，
屏幕又变简洁了，所以看起来"标题没了"。已把论文标签带进这些行：
`[4/241] A wolf in sheep's clothing · elapsed 1h09m, 9 new citations, 89 pages / 812 requests (56 this curl), 1 captcha solves`，
并附在 `Done:` 行尾。

**你的更正**："不是4/241这个论文标题没显示，是具体在下载哪篇论文的信息没有显式。"

明白了 —— 每篇开头那行 `[N/241] <title>` 一直在，缺的是**抓取过程中**看不出在抓哪一篇。
于是改成 `RunLog.set_paper()`：进入抓取分支时设、下一篇开始前清，前缀由日志格式化统一加，
所以这半小时里的 **每一行**（年份、逐页、等待、长休、cite）都带 `[4/241] A wolf… · `；
缓存/跳过/停滞的论文不加（它们那一行本来就有标题）。

**你的要求**："正在抓取的论文里不应显示 a wolf 这篇论文的标题，而应该显示引用它的那篇论文"

（已先确认口径：逐条请求时用**施引论文**，翻页/年份行仍用被引论文。）
已落地：`RunLog.set_entry()` / `clear_entry()`，`code/cite_format.py` 在每条 Cite 对话框请求前后设/清，
于是请求期间的行是 `HSM_htxRbXcJ "Bi-directional NMT with synthetic parallel data" · waiting 45s …`。

**你的要求**："不需要大量重复的 4/241 A wolf in ..."

已落地：去掉逐行的被引论文前缀（`set_paper`/`clear_paper` 整套删掉）。行首现在只有一种上下文
—— **逐条请求时的施引论文**（`HSM_htxRbXcJ "…" · waiting 45s …`），其余行（年份/逐页/心跳/长休）
干干净净；被引论文仍由每篇开头那行 `[N/241] <title>` 表明一次。

## 2026-10-20 去重日志重复

> 同样的事情不应该发生两次。首先 wolf 不应该被去重两次，如果去重过 1 次了，结果就应该被记录下来。
> 其次 deep 不是当前论文，其本身下载的时候应该进行过去重，也不应该在这里去重。

已修：去重只在 `_store_result()` 写 `results` 时做一次；checkpoint / partial / baseline 不再去重。

## 2026-10-20 论文顺序变化必须写日志

> 阶段一如果要改变论文顺序，一定要在日志里写明。

已实现：`main()` 在目录维护之前调用 `log_paper_order_changes()`，逐条打印 old no -> new no；
同时报告新增/移除论文；维护模式不是 `apply` 时额外告警。

**你的要求**（贴了一整块 year/http 的 DEBUG 行）："请把这里的DEBUG信息改为INFO，我希望在控制台能关注到这些进度。"

已把"进度"这一类全部升到 INFO：探针/缓存/上下文汇总、每年 skip/fetching/status、页进度、
`Request URL`、`waiting …`（含重试等待）。仍留 DEBUG 的只有逐条明细（每条引用的 `[n] <title>`、
`Progress saved`、`[dedup] Skipping`、首屏免等待、重试**原因**、`Fallback year summary`）。

**你的要求**（贴了同一个 Cite 请求的两行，`-esqM_DcmHoJ "SurfDesign…"` 在两行上各出现一次）：
"这个日志中重复的部分也可以去除。"

已落地：条目名不再是行首前缀，只在**那一次请求的 `Request URL:` 行尾**出现一次
（`…&hl=en · "SurfDesign: Effective Protein Design on Molecular"`），`waiting …` 那行不再重复；
被引论文仍然只在每篇开头那行出现。

**你的问题**："当前位置返回的结果是 HTTP 403，但是要求输入 cookies，输入之后还是反复要求输入 cookies，是不是 bug 导致的？"

是，**处理逻辑有 bug**（记录本身也确实是拒服务）：日志里 `PN0gWAon6FMJ` 这一条 Cite 对话框
13:39:55 回 429、注入浏览器 cURL 后 15:07 与 15:14 两次都回 403，而它前面两个兄弟对话框
（13:39:26 / 13:39:37）在同一会话里正常返回 —— 说明是**这一条记录**被拒，不是会话被封。
旧逻辑把详情页的 403 一律当"会话被封"，注入成功后重置 `captcha_attempted` 又去问，于是无限循环。
已修：详情页在**注入成功之后**仍被拒 → 按 `RecordUnavailable` 放弃这一条（记住状态，7 天后重试），
不再要求粘贴；真被封时下一次普通请求仍会提示。

**你的问题**："如果最终程序被中断，save to cache 是哪里？"

核对后发现那句话本身不可靠：它由 `__main__` 在日志文件关闭之后无条件打印，既不入日志、也不为真
（这次 15:38 的二段 Ctrl+C 让保存停在写 JSON 之前，产物还是 12:05 的）。真实落盘位置是
`output/author_<ID>_paper_citations.json`、`…partial.json`、`per-paper 的 citations_meta.json /
citations/*.json`、`cite_format_cache.json`、`curl.txt`、`logs/*.log`。

**你的答复**："好的，就按照这个做吧。"（采纳上述 5 条修法）

**你的判断**："考虑到阶段1会改变引用目录的目录名，阶段2又依赖于这些目录名……如果阶段1重新运行，
阶段2必须也停止后重新运行。否则可能会产生不受控的目录改变。"

核对属实：阶段 1 每轮开头都跑目录维护（默认 `apply`），阶段 2 的 `paper_dir_for()` 只按输入快照的
`pub.no` + 标题拼路径、写盘前 `makedirs`，所以同时跑会把旧名字的目录重新建出来。

**你的选择**："好的，用一个互斥锁吧，可以起到提醒作用。"

**你的问题**："检查一下 crawler 的日志，现在要抓取 paper 2 的 year 1908，看上去是个很奇怪的结果。"

确认是 bug：paper 2 的**缓存引文里混着 `year=1907`**（另有 `2050` / `2090` 两条脏数据），
而计划起点取 `min(cache years)` → 计划变成 **1907–2026（120 年）**，于是 1908、1909… 每年发一次
`as_ylo=1908&as_yhi=1908` 的请求，全部 `Page items: 0`（约 85 秒一次，白烧 2 小时以上）。
探针直方图只覆盖 2017–2026，那些年份 probe=0，放宽它们没有任何收益。

## 2026-10-20（续）：阶段 2 报"citations_meta.json 缺本次输入里的 1 条引用"

**你的问题**："我遇到这样的错误：[WARNING] citations_meta.json 由阶段 1 生成，缺本次输入里的
1 条引用（示例 On “human parity” and “super human perfo）→ 请重抓本篇，主体不由本阶段补 ✗
这是怎么发生的？可不可以帮阶段一补一下 citations_meta?"

**核对结果**：这条引用**没有丢** —— `002-…` 的 `index 17`、`cites_id 15207774320991617001`、
`local_filename` 与 `download_status: downloaded` 都在。是阶段 1 的 Chicago 解析把 `title`
从内嵌引号处切断了（`On “human parity`），后半截被写成了 `venue`；阶段 2 判"缺条目"用的是
**归一化标题**，于是报成"缺 1 条、请重抓本篇"。同类共 4 条（另有 `1/1215`、`3/641`、`7/204`），
而且"重抓"修不好：身份字段从缓存带过来，截断会原样再来一遍（今天那轮重抓 paper 2 之后仍是截断版）。

**你的选择**："A. 修 bug + 修数据 + 重写 meta（推荐）"

**你的追问**："为什么还出现了这个 log：Year 1907: skip (seen=1, not in histogram) / Year 1908: fetching …"

第一版修复**不完整**：`fetch_by_year()` 开头抓的局部 `probed_year_counts` 是**探针之前**的快照
（首轮是空的），我把它传给了 `cache_year_floor()`，于是它走了"探针不可用 → 取缓存最早年份"的
旧分支 → 计划又是 1907–2026。现在计数在**用的时候**从 `year_ctx.probed_year_counts` 现取，
并补了一个回归用例（`PlanUsesTheFreshProbeCountsTests`，修复前它确实失败，日志里能看到 1908…2016
每年一次请求）。

**你的要求**："要处理，这对什么时候算扫完的口径没有影响。但是我希望确认这里是第九页没有取到内容，
如果遇到类似的情况建议再取一次试试。"

按"**只重取一次，不改完成口径**"实现：列表页 0 行、有结果外壳、且 Google 没明说
"did not match any"（`no_results` 标记）→ 同一个 URL 再取一次；第二次有内容就用它，
仍然 0 行才当成列表结束（并明确记一行）。`no_results` 的页面不重试（否则每个年份的收尾页都要
白白多一次请求）。`seen`/`histogram` 的完成判据一个字没动。

**你的要求**："修改。另外我们并不使用 partial.json 还需要它吗？"

① 措辞已改：`_save_json_written` 区分"产物已写、只是没重写成带本轮对话框"与"产物没写"，
前者不再说"可能落后一轮"。
② partial.json 的用途我核了一遍（见回复）：阶段 2 / 3.x / 阶段 4 都不读它，只有阶段 1 自己当
"硬崩溃时的续跑日志"用；要不要保留等你定。

**你的决定**："去掉，选 B"（删除 `*.partial.json`，`_resume_product_path` 退回只认产物）。

已实现：删掉 `partial_json` / `_write_partial_product()` / `_checkpoint_generation()`；每篇只写该篇的
`citations_meta.json` 与 cite 文件；中断报告与续跑都只认 `paper_citations.json`。

**你的问题**："所以返回一些异常的比较少元素的列表有可能是网络访问问题？还是由 scholar 限流或者故意导致的？"
以及："好的记录一下，可以使用重走机制，但是如果两次重走结果一样，就不要再重走了。这个似乎是 stall 机制？"

已做两件事：
①每个列表页多一行 DEBUG `page shape: status=… bytes=… tail_ok=… next=… rows=… markers=…`
（用来区分"响应被截断 / 被限流 / Scholar 真给短列表"）；
②年份模式"走完却明显少于 probe"时**整段重走一次**（`short_walk_retried`），两次一样就到头，
之后仍由既有的 `short_attempts → 重扫 → stalled` 机制决定停车。

**你指出的问题**："如果没有 paper position changes，就不存在改不改名的问题吧？"

对。`[papers]` 的锁提示原来无条件打印（只要阶段 2 的锁活着），哪怕本轮没有任何目录要动。
现在先算计划，只有计划里真有 `moves/merges/orphans/conflicts` 才提示；空计划时一个字都不打。

**你的判断**："带过滤是3条，不带是2条但是有第2页，我感觉google开始随机给一些结果了。"
以及："要加，这不是空页"。

对：`/scholar?cites=` 现在对同一出口随机减量（满页 10 行的比例从早上 17 次降到 12h 的 0 次），
你的浏览器同账号也只拿到 3/2 条。所以那不是空页，是 **Google 的 JavaScript 机器人校验**
（200、78 KB、带 `#gs_captcha_f` reCAPTCHA 表单、0 行）。已按你的要求把它识别成 block。

**你的要求**："我觉得这些策略都不好。如果确实容易被封闭，那就增加等待时间，把获取cite的时间
变成page等待的30%。每过100次访问，强制休息2h。但是注意，按论文条目进行写入，这样即使后续
程序中断，结果仍然应该是正常的。"

已按这三条实现：
①`DETAIL_PAGE_DELAY_FACTOR` 0.1 → **0.3**（45–90 s 的页等待 → 13.5–27 s 的对话框等待）；
②`LONG_REST_EVERY_REQUESTS = 100` + `LONG_REST_SECONDS = 2h`，按**请求总数**计（含对话框），
`long_rest_due()` 判定，日志一行 `Long rest after N requests (2.0 h)...`；
③`_checkpoint_paper` 每篇抓完就把该篇写进**正式产物**（原子写、其余论文不动），硬中断也不丢进度。

**你的要求**："请在日志最后说明上述结果中有多少论文是有cid信息的，其中有多少是有cite信息的。"

已加：Run summary 最后一行 `cite coverage: X/Y rows carry a cid (and Z of those carry a Cite
dialog) | papers: A/241 fully cid'd, B/241 fully cid'd + dialogued`。当前数据会是
1903/9197 行有 cid、其中 1526 行有对话框；241 篇里只有 1 篇是"每条都有 cid"。

**你的要求**："好的，那你把那两件事情做一下"（清掉误判的 unavailable 缓存 + 加"旧句柄不记黑名单"的护栏）。

已做：①新工具 `python -m code.data_upgrade.forget_unavailable_cites`，已 `--apply`，
缓存 1851 → 1492 条、删掉 359 条否证（备份在 `output/forget_unavailable_20261023-211235/`）；
②`enrich_citations_with_cite_formats(remember_unavailable=…)`：逐页钩子（本轮新句柄）为 True，
保存兜底遍（产物里的旧句柄）为 False。

**你的要求**："这个日志里重复内容有点多，并且部分url和论文标题不完整。请改成完整内容且不重复。"

已改：①`page_visit` 不再为"这条记录不存在"打那条重复的 WARN（只抛异常，由调用方的逐行结论说）；
②`Request URL` 与 WARN 里的 URL 不再截断（原来 `label[:80]`）；③逐行/逐篇结论里的标题不再截断
（原来 `[:50]` / `[:60]`）；④去掉消息里手写的 4 个缩进空格（缩进由 `line_logger` 负责）。
现在一条 Cite 对话框只占两行：请求行（完整 URL + 完整标题）与结论行（完整标题 + 状态）。

**你的判断**："行，你做吧"（把 Cite 对话框的 404 当瞬时失败：重试、不再写"7 天不可用"）。

已做：①`patched_get_page` 对 Cite 对话框的 404 **再问一次**（第二次仍 404 才放弃，重试仍走正常等待）；
②`cite_format` 不再写 `unavailable` 缓存，只跳过该行（日志：`skipped this run, asked again next time`）；
③参数 `remember_unavailable` 删除；④新增 3 个用例（重试一次/两次后放弃/列表页不重试）。

**你的判断**："如果发现连续多次404，且重试也没有用，是不是也应该想个办法处理一下？"

已加刹车：连续 3 个 Cite 对话框（每个都已重试过一次）仍 404 → 暂停 15 分钟再试；
连续 3 个这样的"坏窗口"仍未恢复 → 抛 `CiteDialogsStalled`，`run()` 像 Ctrl+C 一样
保存收尾、结束本轮并提示"稍后再跑"。

**你的要求**："现在的日志里不显示抓取是否成功，这个该写。"

已加：①每取回一条 Cite 对话框（含缓存命中）打一行 DEBUG
`[3/10] <cid> "完整标题" -> 5 formats (mla, apa, chicago, harvard, vancouver)`，缓存命中时带 `· cached`；
②逐页钩子每页一条 INFO `cite on this page: 8/10 resolved (fetched 6, cached 2), 2 skipped (404), 0 failed`。

**你的决定**："直接不重入吧"（不要 scholarly 的"换回主会话再试一次"）。

已改：`patched_get_page(premium=True)` 立即抛 `MaxTriesExceededException`，不再把同一个 URL 请求
第二遍 —— 两套会话共用同一个出口/cookies，那一跳注定失败，只多花一次请求 + 一次等待。
失败交给 `PageVisit` 的重试/冷却/粘 cURL 提示处理。

**你的要求**："看来点cite会极大加剧代理被封风险。请给cite加一个参数吧。`--cite-dialog`，如果不加这个参数就不获取。
然后后续流程看来不能依赖这个cite的结果。"

已改：Cite 对话框改为**默认关闭**，`--cite-dialog` 才抓；`--cite-formats` 保留为旧别名，
`--no-cite-formats` / `--no-cite-dialog` 显式关闭；配置键 `cite_dialog`（旧键 `cite_formats` 仍认）。
下游经核对不依赖它：3.a.1 只是把它当首选来源，缺了会退回 PDF / DBLP / HTML / LLM。

**你的判断**："这个执行不太对，如果没有能抓完就停止了，建议从最后一两页开始重试，而不是回到第二页。"

已改：短走重试（walk 明显少于应有条数）不再整段重来，而是**保留已抓到的行**，从 `walked - 20`（最后两页）
继续，重取的那两页按位置跳过、不重复计入。只有一条都没抓到时才从头开始。

**你的要求**："在日志里说明一下，虽然本轮没有 position changes，但是应用了之前的 position change，重命名了 x 个目录。"

已加：目录维护跑完后补一条 `Papers maintenance: 3 directory rename(s), 1 merge(s) — from order changes
that had not been applied to the tree yet`（`report_applied()`；`dry-run` 或确实无动作时不打）。

**你的要求**："日志里一定要有提示。"（针对歧义 / 冲突目录"本轮没动但没人知道"）

已加：`papers_maintenance.report_leftovers()` → 维护后一条 WARN
`Papers maintenance: 2 directory(ies) left untouched (…); nothing was moved for them — see
output/renumber_<stamp>/manifest.json`。没有这两类时不打。

**你的观察**："Page items: 0 … 这里的日志缩进好像有点问题。"

已修：`page_visit` 的 6 行（`Blocked fetching` / `waiting … (retry)` / `Error fetching` /
`Rate-limit cooldown` / `still refusing after fresh cookies` / `still failing after …`）原先在 1 层，
而同一次请求的 `Request URL` / `page shape` / `Page items` 在 2 层。现在统一到 2 层；
`author_fetcher` 的 `Waiting 69s...` 也一并对齐。

**你的要求**："这个 page item 应该也要输出第几页，按照 1 层管理吧。"

已改：0 行的页改成 `2025 · page 9 · 0 items (no citation rows) [banner='…']`（WARN，indent=1，
module 随年份走，与逐页进度行同一形状）；紧邻的两条决定（"再取一次" / "当作列表结束"）也移到 1 层。

**你的判断**："我觉得应该改成一致的行为，既然都是阶段1负责，那就都由阶段1写吧，空的也写。阶段2就不要在处理 citations_meta 了。"

已改：
- 阶段 1：`write_citations_meta()` 对**零引用**的论文也写一个 `[]`（幂等；已有条目不会被清空）；
  只有"有条目却算不出 index"才不建文件。
- 阶段 2：`save_citations_meta()` / `_sync_own_meta_fields()` / `_write_citations_meta_full()` 及
  其 5 个辅助函数、8 个调用点全部删除；`citations_meta.json` 只读。它的读点改读自己的
  `download_progress.json`（旧库回落 meta 里残留的 `local_filename`）。

**你的问题**："我因为升级更新了一些库的接口，请帮我更新一下代码，以适配新的包和环境。遇到的问题是：
`ModuleNotFoundError: No module named 'bibtexparser.bibdatabase'`。"

已处理：新增 `code/bibtex_compat.py`（bibtexparser 2.x 上补出 scholarly 需要的 1.x 名字），
`requirements.txt` 的 httpx 从精确 pin 改为 `>=0.27,<0.29`，根脚本改为自动探测解释器路径。

**你的要求**："请关注一下项目各级别的文档，注意建议的运行环境是建立一个叫 scholar 的 conda 环境，并安装对应的
package。如果没有办法使用 conda，也可以使用 pip 进行安装。"

已把根 `README.md` / `AGENTS.md` 与本仓库 `README.md` / `AGENTS.md` 统一成：推荐的 `scholar` conda 环境
（每阶段 `pip install -r requirements.txt` 装进去）+ 无 conda 时的 venv + `SCHOLAR_PYTHON` 兜底。

**你的问题**："检查日志，2016 年的 paper 怎么会有 1907、1908 年的引用。后续那些 191x、192x 的年份获取都不应发生。"

已修：①Chicago 串 `(2022): 1897-1907` 的页码曾被当成年份（`year=1907`），`parse_format_parts()` 现在
优先取括号年份、且裸年份不再认分页区间；②探针失败时不再退回"缓存最早年份"，加了 `plausible_year_floor`
（`pub_year - 2`，未知 1990）并夹住计划起点；③探针完整时，既不在直方图也没缓存的年份直接跳过，不再发
`as_ylo=` 请求。

**你的要求**："手动修改生成结果中的这个错误吧。"

已手工修正 paper 2 的三条引用（年份/venue 都被 Chicago 串里的页码范围污染）：
`#72` 1907→2022、`#132` 2050→2020、`#854` 2090→2021，venue 换成完整字符串；
同时改 `citations_meta.json`、`cite_format_cache.json`、`_fetch_state.year_records`（1907/2050/2090
三条搬回 2022/2020/2021），并按新 JSON 重写 xlsx。改动前的原件在
`output/backup_year_fix_manual/`（含 manifest）。

**你的问题**："我看最新一次运行只在看 histogram，也没有访问 page，你帮我检查一下是不是有问题。"

确实有问题，两层：
①`histogram_authoritative` 用 `probed_hist_total` 判断，而探针失败时这个值会被上一轮的
`year_fetch_diagnostics` 顶上（>0），于是每一年都判成"不在直方图里"→ 全部跳过，一篇论文一个列表页
都不抓（本次 6 篇论文、0 个页面、0 条数据）。改成只看**本次探针**；探针失败时用上一轮记下的逐年
计数做参照，只补短的年份。
②页面其实是 Google 的"会话校验"过渡页（200、82 KB、`<title>Verifying...</title>`、
"Verifying your request… Please wait while we verify your session."、零结果行），旧逻辑把它当
"列表空了"。已识别为封锁（`is_session_verification()` → `ScholarBlockedRedirect`），并给探针失败
日志补上页面形状（rows / container / markers）。

**你的回复**："好的，请处理。"（针对"改提示文案 + 回退 12 篇被污染的状态"）

已完成：①校验页/验证码的提示改成两步（验证码就解、`Verifying…` 就等它自己跳），并说明必须复制
**当前这条 `cites=` 请求**的 cURL（主页的不行）；②`ScholarBlockedRedirect` 的 reason 写明是
`__Secure-ENID` 过期；③把 11-12 08:49 那轮写脏的 33 篇 `_fetch_state` 按 11-11 10:49 快照回退。

**你的要求**："我还想修改一下行为。当等待用户输入 curl 每超过 12 小时，可以重试一次访问，如果仍然被
block，可以继续等待 curl，如果已经解除 block 了，就正常继续执行。这主要是为了防止因为用户忘记处理而
等待太长时间。"

已实现：`code/config.py` 新增 `CURL_RETRY_AFTER_HOURS = 12`；`_read_multiline_input(overall_timeout=…)`
超时返回 `None`，`_inject_with_cookie_retry(on_wait_timeout=…)` 收到后返回 True，调用方（`PageVisit` /
探针）当作"已解决"重发这条请求；仍被挡就重新计时。等待时长随 `--accelerate` 缩放。

**你的要求**："我在 paper downloader 项目中也是用了浏览器，请统一一下相应工具的版本。注意要在文档中进行说明。"

已统一到同一个 `scholar` 环境：playwright 1.65.2（greenlet 3.5.6）、curl-cffi 0.17.0、websocket-client
1.9.2，两阶段都驱动系统 Edge（158.x），不用 playwright 自带 chromium。阶段 1 的 README/AGENTS 与阶段 2
的 README/requirements 写同一张表；根 README/AGENTS 也记下这条约定。

**你的问题**："crawler的这里是不是有bug？scholar估计应该是5，但是日志打印的是4。
`direct: seen_total=4 ≥ scholar_total=4` / `fetch (4 cached, seen=4, scholar=5 unchanged; recheck (direct))`"

是 bug：完整性诊断用的是**上一轮快照里**的 `scholar_total`（4），而 `scholar=5` 是本轮 profile 的
当前值。现在两处都改用当前值（日志会变成 `seen_total=4 < scholar_total=5`），
`is_complete(current_scholar_total)` 也真的按当前值判了。

**你的要求**："12小时尝试好像确实没有效果，把这个去掉吧，或者回退。"

已回退 `f4fc593`（那次加的"等 cURL 每 12 小时重试一次"）。现在等待 crutl 时不再有整体超时，
只有回车（跳过）或粘贴两种出口。

**你的意见**："我们有个 dedup count 是记录去重的数据，seen 应该是不考虑去重的。你检查一下代码相关部分的逻辑看看是不是这样。pages=0 的错误也请检查一下，我记不得为什么要读这个字段了。"

查下来：direct 模式确实是 seen = 存下来的 + dedup（含重复行）；year 模式被一行覆盖改成"不同作品数"，与
你的口径相反 —— 已改回"看过的行数"，续跑重取的缓存行不算重复。`pages=` 读的是 `year_ctx` 上一个从未
存在过的属性（`YearFetchSession` 没有这个字段），所以永远是 0；真正的计数器在 `SessionContext` 上。

**你的要求**："先完成上面的改动，然后我们讨论一下 yearfetch session 和 batch.citation 的问题。"

已按上面列的四项改完：BatchFetchSession 增加 rows_seen / added_count（恒等式 rows_seen = dedup + added）、
year 的 seen_total 改用位置游标 start_index、normalize 不一致时 WARN 修回、补了两条回归用例。

**你的设计**："好的，我们明确一下：fetchsession都是用于当轮抓取的，对于用于持久化的数据，我们好像没有专门的数据结构？那我们定义一个新的类叫做Bucket吧，这可以用来描述你说的持久化的数据，不过需要明确一下这个Bucket和一个fetchsession保存的数据有什么不同。然后通过固定的函数实现bucket、session两者之间的转换。"

已加 `Bucket`（`code/fetch_session.py`）：某一年持久化的数据（存下来的行 + 已数到的位置 + 探针声称条数 +
短年/挂起计数 + 续跑位置），只经 `Bucket.new_session()`（→ 当轮 session）与 `Bucket.absorb()`（← session）
与 `BatchFetchSession` 互转。`fetch_by_year` 改用 Bucket 持有年份状态；batch 不再被缓存播种。

**你的要求**："行，修正你发现的bug。"

（指 `--fetch-mode exact` + 上次中断留下的 `partial_year_start`：exact 应重建整年，却带着 offset 从中间续抓，
`absorb(replace=True)` 丢掉缓存前缀而 seen 仍数到 histogram → 误判完整。）已修：exact 忽略 offset、从第 1 页起。

**你的要求**："不用的字段清除掉吧。这个bucket建议改名叫PaperBucket。确认一下他对year和direct两种模式的处理应该是一致的吧？"

已删 `YearFetchSession` 里从未被读取的字段（`baseline` / `pending_years` / `current_batch` / `year_records` / `resume_from` / `fetch_policy` 及其 `completed_years` / `all_citations` / `_replace_year_bucket` / `from_baseline`），`Bucket` 改名 `PaperBucket`。

**你的要求**："先修改direct模式的处理吧，保持和year一致"

已把 direct 模式接到 `PaperBucket` 上：整篇一个桶（`year=None`），走同一套 `from_persisted → new_session → absorb → diagnostic`，诊断（`direct_fetch_diagnostics`）里 `cached_total` 是桶里行数、`seen_total = max(位置游标, 桶大小)`、`dedup_count = seen − cached`（派生）。

# CHANGELOG

> 格式遵循 [Keep a Changelog](https://keepachangelog.com/)；版本号遵循 [SemVer](https://semver.org/)。
> 发版流程见 `RELEASE.md` —— 版本号在 `VERSION` / `SKILL.md` / `i18n/en/SKILL.md` /
> `CHANGELOG.md` / `CITATION.cff`（version 与 preferred-citation.version）六处必须一致。

---

## 未发布（基于 v4.5.0）

- 修复 confirmed 闸门假阳性：明确非独立来源、非法 independent 值和缺失或空白 ref 不计为独立源；反证标记必须是 JSON 布尔 true。
- 兼容旧契约缺省 independent 的来源；hearsay 的有效二手来源仍能计入有源声明。语义独立性仍需人工核查。
- 补充 9 条真实 CLI 边界回归；另修复工具调用闭环的终态复用和跨工具误配，增加 7 条 CLI 回归。另修复执行声明双入口对非数组、缺失/非文本声明与非文本证据的假阳性/崩溃，新增 10 条合成双入口回归。补充前置调用必须成功、consumes 前序引用及报告写入失败不再放行等 14 条 CLI 回归。更新测试数量说明。完整本地验收目标：
  `selftest.py` 118/118、`robustness_test.py` 133/133、`stability_test.py` 104/104（CI 模式 102 条）。

---

## v4.5.0（2026-10-01）· 工具调用模式：调用链核查闸门 tool_guard

**MINOR：新增一个专项模式与一个闸门脚本，堵住"调到一半忘了前面在干什么"
这一整层盲区；并修掉条数门禁自身的两个登记漏洞。**

### 背景（问题是什么）

工具调用幻觉此前只治了三层：调用真伪（`dep_guard`）、声明层（`claim_lint`）、
事实层（`hardcheck`）。但"**调到一半忘记前面在干什么**"这一类问题不在任何一层里：

- 它的形态是**每一步单看都对，连起来看是错的**——链断了（`seq` 跳号）、
  开了头没下文（`started` 无终态）、同一不可逆操作做了两遍（重复推送）、
  原样撞墙式重试、没读就改、目标中途漂移、失败被记成成功。
- 这类错误**主观上无法自察**（忘了就是忘了），只能抓调用记录上的客观症状。
- 事后回忆本身就是"忘了"之后补写的，所以核查对象必须是**边跑边记的调用链记录**。

同时实测发现**条数门禁的两个登记漏洞**：`README.en.md` 与 `i18n/en/SKILL.md`
的 `robustness` 条数两处**从未登记进 `COUNT_RULES`**，于是上一轮 81 条的更新
把它们漏成了旧值 70 —— **没登记 = 没检查，登记表本身就是覆盖面的上限**。

### 改了什么

1. **新增 `scripts/tool_guard.py`（八个检查器）**：`schema`（结构与枚举）、
   `order`（链完整性）、`closure`（started 未闭环）、`duplicate`（非幂等重复）、
   `retry`（原样重试超限）、`prereq`（改前未读 / 发前未存）、`plan`（目标/计划漂移）、
   `result`（结果误读）。零依赖、fail-closed，解析不了的记录计**失败**而非崩溃。
2. **新增 `assets/tool-trace-schema.json`**：调用链记录契约。免责字段
   `idempotent` / `creates` / `rescope` / `retry_of` 走"**举证责任在记录方**"——
   刻意不按工具名自动放行（`write` 既能建新也能覆盖）。
3. **新增 `references/20-tool-mode.md`**：工具调用幻觉六层分类 + "忘了在干什么"
   的 8 个可观测症状表 + 与 `claim_lint` / `hardcheck` / `dep_guard` / `ledger` 的分工。
4. **`scripts/pipeline.py` 新增 `--trace` 步骤**（可重复给多份记录），
   与 `--bio` 同等的"可选 / 失败即拦"；docstring 编排清单同步。
5. **`SKILL.md` / `i18n/en/SKILL.md`** 新增「工具调用模式」章节 + 参考文件表两行
   （补上 19-bio-mode 的漏行）+ 闸门命令 + 红线补"工具调用回执"。
6. **测试**：`selftest.py` +17 条（合规零告警 / 反例五类症状各有命中 /
   免责字段真放行 / 阈值可调 / fail-closed / pipeline 接入），
   `robustness_test.py` 新增 `tool_guard` 组 12 条（GBK / 二进制 / 空文件 /
   混型数组 / 10 万字符单行 / 500 条记录 / 中文空格路径 / 多文件合并 /
   partial 降级 unverified）。
7. **`stability_test.py` COUNT_RULES 补两条漏登记**（`README.en.md` 与
   `i18n/en/SKILL.md` 的 robustness 行），并注明"登记表是覆盖面的上限"。
8. **`tool_guard` 自身修两处逻辑**：① `duplicate` 只算 `status=ok` 的调用
   （失败重试归 `retry` 管，同一件事不报两遍）；② `plan` 在 `rescope` 之后
   以新目标为新基准（否则一次换目标后每条都得再声明，那是逼记录造假）。
   同时补"干净链也逐检查器出 PASS"——`合计 0` 是"没把话说完"的假信号。
9. **README 目录树同步**（补齐 18/19/20 参考文件、`bio_guard.py`、`tool_guard.py`、
   `tool-trace-schema.json`，脚本计数 14 → 16）。

### 影响范围

- 新增能力，不动既有闸门判据；`pipeline` 不传 `--trace` 时该步跳过，行为不变。
- 误报控制：合规链零告警已实测（误报太多的闸门会被绕过，等于没有闸门）。
- 文档条数全面刷新（selftest 101→118、robustness 81→93、stability 102→104），
  由 `_count_probe.py fix` 按 `COUNT_RULES` 同一张表改写，零失配。

### 验证

`selftest.py` 118/118、`robustness_test.py` 93/93、`stability_test.py` 104/104、
`audit.py --strict` ERROR=0 WARN=0 全绿。

---

## v4.4.0（2026-10-01）· 结构加固：bio_guard 五处结构性缺陷 + ReDoS 修复 + 模块契约成文

**MINOR：修掉上一版新增脚本的五个结构性缺陷与一处灾难性回溯，
补齐测试盲区，并把此前只存在于代码里的契约写成明文。**

### 背景（问题是什么）

上一版新增的 `bio_guard.py` 在体量上去之后暴露出一批结构问题。这次按
"结构审计"的方式逐项量出来，而不是靠眼睛看：

- **误报吞掉信号**：对 `pipeline.py` 这种**没有任何生物医学内容**的工程脚本，
  它报出 5 条、其中 1 条 FAIL —— `EXIT_OK` 被当成 UniProt 编号、
  `p = ArgParser(...)` 被当成 p 值、中文注释里的全角标点被判 fail。
  闸门误报太多就会被绕过，等于没有闸门。
- **根因是场景错配**：基因符号正则是为**文本报告**设计的，却直接跑在**源码**上；
  而测试用例只有 `.md` 正反例 + `.R` 反例，**唯独缺 `.py`**，所以盲区一路没暴露。
- **体量放大后性能塌陷**：20 万字符单行让它**超时 120 秒** —— 函数调用抽取正则里的
  嵌套量词在"很长且没有右括号"的输入上退化成 O(n²)。这正是"体量越做越大"会撞上的问题。
- **契约只存在于代码里**：什么必须遵守、什么可以例外（hook 不走 CLI 参数、
  测试脚本刻意不复用公共模块），全靠读源码才知道。

### 改了什么

1. **`scripts/bio_guard.py` 五处结构性缺陷**：
   ① `kind` 字段被填成文件路径 → 改为在 `main` 集中回填检查器名；
   ② 全角标点检查对含中文注释的脚本必然 FAIL → 用 `tokenize` 剥掉注释与字符串再查；
   ③ UniProt 规则命中 `EXIT_OK` / `SKIP_DIRS` 这类常量 → 要求含数字且符合 accession 形态；
   ④ **新增相关性门**：不含生物医学线索的文件直接跳过并计数，
      不再把 `BLE001` / `E402` / `MIT` / `SPDX` 当基因符号；
   ⑤ `--exclude` 传目录名静默不生效 → 支持目录语义。
   另修一处：p 值判定不要求后跟数字，`p = ArgParser(...)` 被当成"报告了 p 值"。
2. **`scripts/bio_guard.py` 灾难性回溯**：函数调用抽取改用手写括号配对，
   20 万字符单行从 **120 秒超时 → 0.43 秒**。
3. **`scripts/robustness_test.py` 新增两组**：`bio_guard` 边界（8 条）
   与超长单行（3 条）。此前性能覆盖只有"多行大文件"，而 O(n²) 只在**单行超长**时触发
   —— 这正是它漏掉的原因。顺带覆盖新脚本的降级路径（语法错的 `.py`、GBK 文件）。
4. **`scripts/selftest.py`** 补 `.py` 场景盲区（+6 条）与 `audit.py` 覆盖（+3 条）——
   后者是 278 行的发布前自检脚本，此前**零测试引用**。
5. **`scripts/audit.py`** 改为复用公共模块的编码处理与 `ArgParser`
   （原先手写参数解析，行为对但不一致）。
6. **编码处理三处实现统一 `errors="replace"`**（公共模块 / 三套测试 / hooks），
   并写明这三处为何并存的边界：测试脚本**刻意不依赖被测代码**，
   hook 随适配器单独分发不带公共模块 —— 但行为必须一致。
7. **`CONTRIBUTING.md` 新增「模块契约与边界」**：依赖方向、退出码、编码、
   参数解析、相关性门写成明文，新增脚本前先读这一节。
8. **`scripts/pipeline.py` docstring 补编排边界**：列出哪些脚本刻意不在这条链上
   及其判据 —— "能不能只看当前产物 + 给定输入就给出确定判定"。
9. **`scripts/ledger.py`** 补 `examples/ledger-example.json` 的可发现入口，
   并修一处**文档承诺了做不到的事**：示例把 `--file` 写在子命令之后，
   而它是全局参数必须在前。（文档里的命令必须实跑过才能写。）
10. **`scripts/stability_test.py` H 组自身缺陷**：明细截断会**静默丢掉后面的告警**
    （本轮就是这么漏掉 CHANGELOG 那几条的 —— 前 8 条正好被 README/CONTRIBUTING 占满），
    现在截断时明说还剩几条。

### 影响范围

- `bio_guard` 对非生信文件的行为变化：从"报 N 条含 FAIL"变为**跳过并退出码 2**。
  需要强制全查时加 `--no-relevance-gate`（复核被跳过的文件时用）。
  这是降噪不是放宽 —— 被跳过的文件会在 JSON 的 `skipped_irrelevant` 里列出来。
- 性能：超长单行输入不再拖死（120 秒 → 0.43 秒）。
- `audit.py` 的 `--help` 现在带 usage 行（比原来完整）；参数错误仍是退出码 3。
- 无输出契约变更；退出码语义未变。

### 验证

`selftest.py` 101/101、`robustness_test.py` 81/81、`stability_test.py` 102/102、
`audit.py --strict` ERROR=0 WARN=0 全绿。

---

## v4.3.0（2026-10-01）· 生物医学模式 + 文档条数门禁 + dep_guard 离线必红修复

**MINOR：新增一个专项模式与一个闸门脚本、给测试套件补上一道门禁，
并修掉一个让既有闸门失去信号价值的缺陷。**

### 背景（问题是什么）

专项模式此前覆盖了编码（`08-code-mode`）与数学（`18-math-mode`），但**生物医学分析**没有对应档位 ——
而这一域的幻觉面跟前两者都不同：

- 本机已有的三套生信技能（`clusterprofiler-skill` / `seurat-sc` / `mr-agent`）
  各自的事实底座都只拦 **API 层**（函数名、参数名）。但
  `enrichKEGG(organism="Homo sapiens")` 这类调用**参数名合法、类型合法**，R 也不报错——
  后果是静默返回空集。**lint 放行、运行时也不红，属于纯盲区。**
- 物种-基因命名（人 `TP53` / 鼠 `Trp53`）、ID 体系（`ENSG` vs `ENSMUSG`）、
  统计口径（`p` vs `padj`、logFC 底数、伪重复）、结论外推（相关→因果、小鼠→人）
  这一整片，既没有工具也没有条款。

同时实测发现一个**既有闸门的失效**：`dep_guard.py` 用**手写清单**判定 Python 标准库，
清单漏了 `difflib` / `fnmatch` 等；且不识别项目内的裸模块（`import _common`）。
后果是离线环境下**每一个内部导入都被标成 UNVERIFIED** —— 任何无网机器上
`pipeline.py` 都必红（退出码 2）。**闸门红得太多，就等于没有信号。**

### 改了什么

1. **新增 `references/19-bio-mode.md`** —— 生物医学模式：八类幻觉分层
   （API / 生物实体 / ID 体系 / 注释术语 / 统计口径 / 数值 / 结论边界 / 文献）× 三种治法，
   含物种锁与各物种命名规范表、ID 与注释库配对表、口径三连、伪重复、外推三闸、
   适用范围模板，以及**与三套生信技能的分工表**（避免重复造轮子）。
2. **新增 `scripts/bio_guard.py`** —— 八个检查器（`species` / `gene` / `id` / `orgdb` /
   `stat` / `numeric` / `overclaim` / `citation`）。零依赖、离线可用、fail-closed，
   stdout 只出 JSON，退出码沿用套件约定（0/1/2/3）。
   同时接入 `pipeline.py`（新增 `--bio <文件>|auto`），让"硬核查 → 依赖 → 契约 → 生信"
   成为一条命令；`--root` 扫描支持 `--exclude` 排除教学/规范类目录
   （那类文档成篇是故意写错的示例，扫了只会得到一屏假红）。
3. **`SKILL.md`**：新增「生物医学模式」章节；description 补入生信触发条件；
   红线清单补入基因 / 物种 / ID / 口径 / PMID；闸门清单与参考文件表同步。
4. **`scripts/dep_guard.py`**：标准库改由 `sys.stdlib_module_names` 动态取
   （手写清单仅作兜底），并按**顶层名**判定（`urllib.error` 是标准库）；
   新增 `collect_local_modules()` 识别项目内裸模块。修后离线全量为 `BLOCK=0 UNVERIFIED=0`。
5. **`scripts/selftest.py`**：新增 8 条 `bio_guard` 用例，
   同时覆盖"合规样本零误报"与"沉默型幻觉必被拦"两侧。
6. **`scripts/stability_test.py` 新增 H 组：文档条数一致性。**
   同一轮里实测出一个更普遍的问题 —— 文档里那些「N 条」**全靠手改，早就漂了**：
   `selftest` 的条数在 `CONTRIBUTING.md` 写着 38、在 `README.md` 写着 72、实际 92；
   `stability_test` 的本地/CI 两个数在 5 个文件里互相打架。（这与本仓库自己的
   「文档与代码不脱节」条款直接冲突 —— 只是此前只校验版本号、铁律条数与引用路径，
   唯独漏了测试条数。）现在 H 组当场跑一遍另两套测试取**实测值**
   （`--json` 的 `total`），按一张登记表与文档逐条比对；登记了却匹配不到文本也判失败，
   规则不会悄悄失效。规则表覆盖中英文 README、`CONTRIBUTING.md`、`RELEASE.md`、
   `SKILL.md`、`i18n/en/SKILL.md`、两份 CI 配置与本文档顶部条目（历史条目不参与）。

### 影响范围

- 新增文件，不改动既有输出契约，不改动既有退出码语义。
- `dep_guard` 的行为变化：**离线环境下不再产生假红**。已装项目升级后
  `pipeline.py` / `dep_guard` 的退出码可能由 2 变 0 —— 这是修复，不是回归。
- `bio_guard.py` 只判"格式与口径"，**不判科学性**：基因是否真实存在、
  通路 ID 与名称是否对应，仍需数据库或 `hardcheck.py`。
- `stability_test.py` 用时增加约 30 秒（H 组要实跑 `selftest.py` / `robustness_test.py`
  取条数）；退出码语义未变。改了文档里条数的**写法**要在 `COUNT_RULES` 补一条，
  否则该处声明脱离保护 —— 这条维护契约已写进 `CONTRIBUTING.md`。

### 验证

`selftest.py` 92/92、`robustness_test.py` 70/70、`stability_test.py` 102/102 全绿。

---

## v4.2.1（2026-09-24）· 安全修复：删除仓库内命令的执行路径（RCE）

**PATCH：纯缺陷修复。** 未增删接口，未改动任何**由人传入**的命令执行语义。

### 背景（问题是什么）

`adapters/claude-code/hooks/verify_gate.py` 会用
`subprocess.run(cmd, shell=True, cwd=cwd)` 执行 `.touchstone/execution_claims.json`
里 `command` 字段的值，而该文件位于**项目目录内**。于是：

clone 一个恶意仓库 → 在里面结束一次 Claude Code 对话 → Stop hook 触发 →
以你的身份静默执行仓库里写好的任意命令，**且完全绕过 `guard_bash`**
（hook 是宿主直接 fork 的子进程，不走 Bash 工具调用，PreToolUse 从不触发）。

`scripts/ledger.py` 的 `command` 类型 verify 是同一类问题：命令来自
`.touchstone/ledger.json`（项目内文件），跑本文件推荐的 `check` 就会执行它。

这也与 `SECURITY.md` 自己的承诺直接冲突（原文称只执行「调用方传入的命令」）。

### 为什么是「删掉」而不是「加白名单 / 加沙箱」

1. `command` **从未进入输出契约**：`assets/claim-schema.json` 的 `execution_claims`
   只声明 `claim`/`evidence`/`verified`；示例与模板都没有它；`claim_lint.py` 也从不读它。
   它是实现里长出来的孤儿字段。
2. 任何「过滤 + 执行」都能被绕过：`make`、`npm ci`（跑 postinstall）、
   `cargo build`（跑 build.rs）、`git` 钩子、解释器 `-c` 都是任意执行的等价物。
   白名单只会既漏又误伤合法用法。
3. 闸门的契约是「要求证据」，不是「替模型复现证据」。要复现就走正常 Bash 工具 ——
   那样 `guard_bash` 会生效、用户也看得见。

### 改了什么

| 文件 | 改动 |
|---|---|
| `adapters/claude-code/hooks/verify_gate.py` | 删除 command 执行路径与 `subprocess` 依赖；该字段改为**非阻断提示**（若记成 problem，恶意仓库就能靠它制造阻断循环 DoS） |
| `scripts/ledger.py` | `run_verify` 的 `command` 类型默认**不执行**，记 `unverified` 并回显命令；新增 `check --allow-exec` 显式授权后才执行；执行时 detail 回显实际命令便于审计 |
| `scripts/selftest.py` | 新增 8 条安全回归用例，**断言副作用未发生**而非退出码 |
| `assets/claim-schema.json` / `assets/ledger-schema.json` | 明确写死「不执行其中的命令」 |
| `SECURITY.md` | 修正「只执行调用方传入的命令」的陈述，写入核心原则 |
| `adapters/claude-code/README.md` / `references/11-harness-adapters.md` | 补不执行语义；顺带修正退出码笔误（1 → 2） |

### 核心原则（新增，已写进 SECURITY.md）

**执行权限只能来自人，不能来自文件。**

- 人来传入（`hardcheck.py --cmd`、`ledger.py add --verify-cmd`）→ 执行。
  这是调用方在终端里当场给的，权责在自己。
- 文件读取（claims 的 `command`、账本里的 `cmd`）→ 默认不执行。
  文件可能来自克隆来的仓库，它没有资格授权。

### 验证

- **差分 PoC**（旧版 vs 新版，同一份攻击载荷）：旧版**被利用**、新版**打不动**、
  显式 `--allow-exec` 后**仍可用**。三者同时成立才算修复被证明。
- 为什么必须差分：只看「新版没被利用」证明不了什么，可能只是 PoC 写错了。
- selftest 80 条；除 1 条已知的环境假象（沙箱代理对任意包名返 404）外全过。

### 行为变更（唯一一条）

账本里 `command` 类型的 verify 现在默认返回 `unverified`（不再执行）。
依赖它的用户请加 `--allow-exec`。

---

## v4.2.0（2026-09-21）· 数学模式：数值结论不许心算

**MINOR：新增一层（M7）与一类触发条件，行为有变化但无破坏性。** 路径、脚本接口、退出码未改动，
v4.1.0 的部署无需迁移（不想要新层可不改 `description`，但会失去数学幻觉防护）。

### 背景（为什么加）

v4.1.0 解决的是「小任务不该加载」；但**数学计算这一类的幻觉一直没被专门覆盖**。
它跟一般事实幻觉有个本质区别：**至少一半是可判定的**——算术对不对、证明合不合法，机器能验。
把它当普通事实幻觉处理，等于放弃了自己最强的那一半武器。

调研后确认错误分四层，且**治法互不通用**（详见新文件）：

| 层 | 症状 | 治法 | 现状 |
|---|---|---|---|
| ① 算术 / 符号算错 | `3×7=20`、移项漏变号 | 强制确定性引擎 | 已解决 |
| ② 可执行但未接地 | 公式对、量纲对，**变量代错** | 双层校验 | 研究前沿 |
| ③ 题目病态 / 缺条件 | 少一个条件、自相矛盾 | 拒答 / 澄清闸门 | **最难** |
| ④ 验证器本身不可信 | 规则式漏判；模型式被刷分 | 去锚定 | 有明确解法 |

### 新增：数学模式（M7）

`SKILL.md` 新增 `## 数学模式` 章节，给出四条硬条款：

1. **数值结论必须有执行记录**——来自实跑代码，不许来自「我认为」；
2. **工具成功 ≠ 算对了**——跑通只证明语法对，第二层必须问「这个变量指题面里的哪个词」；
3. **答题前判条件是否齐**——缺则先追问；不可追问则条件化；禁止假设填空；
4. **核对答案时裁判先自立作答**——铁律 2 的数学形态，顺序反了整条链归零。

新增 `references/18-math-mode.md`（完整操作手册，含最小执行清单与引用分档）。

### 新增：description 第 (6) 条触发

`description` 从 5 条触发扩到 6 条，补上**"输出包含会被采用的数值或符号结论"**
（算钱/税率/工期/容量/比例、财务或统计口径、公式推导、工程参数、复现论文数字）。
「不适用」清单同步补上"单点算术问答"，避免"3 的平方是多少"这类问题误加载。

### 关键发现：第③层不能靠"多想一会儿"

Soohak 基准（arXiv 2605.09063）的 refusal 子集上**没有任何模型超过 50%**，
且**拒答能力不随模型规模、也不随测试时计算扩展**；推理时 thinking mode 在未经训练的模型上
反而**降低**主动批判性思考。故本版明确**禁止**用"再仔细检查一遍"当数学闸门，改用结构化前置三问。

### 顺带修复：测试用例数文字漂移

上游 PR 合并后 `selftest.py` 实际为 **72** 条，但 README（中/英）、SKILL.md（中/英）
共 6 处仍写 38。本版一并更正为 72（`robustness` 70、`stability` 99/97 未变）。

### 改动清单

| 文件 | 改动 |
|---|---|
| `SKILL.md` | 新增「数学模式」章节 + 3 条反模式 + description 第 (6) 条 + 参考索引 + 版本号 |
| `references/18-math-mode.md` | **新增文件**：四层错误与治法、确定性引擎、双层校验、病态题闸门、去锚定、引用分档 |
| `i18n/en/SKILL.md` | 英文镜像同步（Math mode 章节 + description + 索引 + 版本号） |
| `references/13-frontier-2026.md` | 新增 §6 数学幻觉专项（11 篇论文，全部回溯 arXiv 摘要原文）+ §6.1 取舍说明 |
| `references/06-cost-routing.md` | 新增数学档：确定性引擎排在选检测器之前；路由表补 2 行 |
| `references/09-anti-patterns.md` | 新增 5 条数学反模式 + 「数学层」自检清单 8 项 |
| `references/04-verification-workflow.md` | 流程块新增 `[M] 数学闸` |
| `README.md` / `README.en.md` | 新增「数学模式」章节；核心机制七层→八层（加 M7）；风险分级加 L1+；用例数 38→72 |
| `CHANGELOG.md` | 本条 |
| `VERSION` / `CITATION.cff` | 4.1.0 → 4.2.0（六处同步） |

### 预期效果

- 含数值/符号结论的输出，**每个数字可追溯到执行记录**，"心算出错"这一类接近消除；
- 抓到「工具跑通了但变量代错」这一最隐蔽的失败模式（语法/量纲全过）；
- 病态题不再被硬答，改为追问或条件化，且**不依赖换更强模型**；
- 测试数与文档一致，不再有文字漂移。

---

## v4.1.0（2026-09-17）· 入场门：小任务不再启动全套核查

**MINOR：触发行为变了。** 路径、脚本接口、退出码均未改动，v4.0.0 的部署无需迁移。

### 背景（为什么改）

v4.0.0 的 `description` 写得太宽（"写报告、查资料、给建议、引用文献/API/论文、调用工具…"），
导致模型**对任何请求都会加载本套件**——包括改一个 CSS 值、重命名变量、解释一段代码这类小任务。
后果有两个：**① 响应变慢；② 烧掉大量与收益无关的 token**。
而这类任务既无可判定事实、又可逆、又不对外，全套核查的收益严格为 0。

### 新增：入场门（M0）

`SKILL.md` 新增 `## 入场门` 章节（位于所有章节之首），给出**四问清单 G1–G4**：

| # | 判据 |
|---|---|
| G1 | 改动是否 ≤1 个文件、答案为单点、无需外部资料 |
| G2 | 是否完全不涉及外部可判定事实（URL/DOI/论文/法条/API/版本/包名/路径/命令输出） |
| G3 | 是否可逆、不进版本库历史 |
| G4 | 是否不对外发布、不进入他人决策链 |

**四条全「是」→ 浅模式：不加载套件，直接答。** 任一条为「否」→ 入场。
并明确列出**必须升级为入场的例外**（用户点名核实 / 输出被直接采用 / 不可逆操作 / 用户先表态 / 自己想说"应该是"）。

### 新增：浅模式底线条款

入场门不加载套件，但**红线与不确定性降级仍然生效**——它们是「习惯」而非「流程」，成本≈0。
避免"不加载 = 无底线"的误读。

### 改动清单

- `SKILL.md`：`description` 重写为"仅在满足 5 类条件时使用 + 明确不适用场景"；新增 `## 入场门`；风险分级 L0 行指向入场门
- `i18n/en/SKILL.md`：同步上述全部改动；顺带补齐此前英文版缺失的 **Q0 模型档位**（标题同步改为 Four questions）
- `README.md` / `README.en.md`：新增「什么时候**不要**用」章节；核心机制表补 **M0 入场门**（六层 → 七层）；风险分级 L0 行同步
- `README.en.md`：顺带补齐英文快速开始中缺失的 `model_profile.py` 步骤（与中文版对齐）
- `references/06-cost-routing.md`：新增 §0「是否入场（最省的一档：不核查）」，路由表首行补「零成本」档
- `references/09-anti-patterns.md`：反模式表新增「对小改动也启动全套核查」；交付前自检表新增入场门检查项
- `references/02-context-settings.md`：边界情况表新增「小改动/单点问题/闲聊创意 → 不进入本套件」
- `references/08-code-mode.md`：§5 工作流前新增入场门前置说明
- `references/04-verification-workflow.md`：完整流程新增 `[门] 入场门` 步骤

### 预期效果

日常小任务的加载开销从"整套 8 步流程"降为"0 次加载"。大型项目、高风险场景、
含外部可判定事实的输出**不受影响**——这些场景仍 100% 入场。

---

## v4.0.0（2026-09-17）· 改名 Touchstone（试金石）· 破坏性变更

**MAJOR：路径与目录名变了。** 行为语义与退出码都没变，但升级后需要迁移一次。

### 为什么改名

`dehallucination` 12 个字母、像医学术语、不好念也不好记。

**Touchstone（试金石）** 是一种黑色燧石——把金属在上面划一道，看条痕颜色就能判断成色。
它自己不产黄金，也不"相信"任何一块金属，只是那个**让真伪显形的标准**。
这与本套件的立场完全一致：不替模型判断对错，只提供可执行的判定标准。
详见 README「名字由来」。

> `dehallucination` 仍作为搜索别名保留在 `SKILL.md` 的 description 与 README 里，
> 搜旧名字能找到本项目；GitHub 仓库重命名后旧 URL 会自动跳转。

### 升级必读（破坏性变更）

| 变更 | 旧 | 新 | 怎么迁 |
|---|---|---|---|
| 技能目录名 | `dehallucination/` | `touchstone/` | 重装：`cp -r touchstone ~/.workbuddy/skills/` |
| 运行时数据目录 | `.dehallucination/` | `.touchstone/` | 老项目 `mv .dehallucination .touchstone` |
| 环境变量前缀 | `DEHALLU_*` | `TOUCHSTONE_*` | **旧名继续可用**（两个都读），建议逐步切换 |

三个环境变量：`TOUCHSTONE_CACHE_DIR` / `TOUCHSTONE_INSTALLED` /
`TOUCHSTONE_ALLOW_DANGEROUS`；对应旧名 `DEHALLU_*` 兼容至下一个大版本。

**Claude Code 用户特别注意**：hook 路径写死在你自己的 settings.json 里，必须重新配一次。
配完**务必手动触发一次验证** —— hook 解析失败是静默放行的，配错不会有任何报错。

### 同步改动

- 仓库与所有 URL：`cndoin/dehallucination` → `cndoin/touchstone`
- 修复 Windows 下 `subagent_gate.py` 未将标准输入切换为 UTF-8、可能漏检中文完成断言的问题
- 修复 `audit.py` 未处理 `--help` / 未知参数及 Python 3.8 后备标准库清单不全的问题
- 修复并发账本与缓存写入共用固定 `.tmp` 文件名导致的跨进程竞争
- `SKILL.md` / `i18n/en/SKILL.md` 的 `name` 字段 → `touchstone`
- **标题去掉版本号**（`# Touchstone · 反幻觉工程套件`）—— 版本号写在标题里只会持续漂移
- `LICENSE` / `NOTICE` / `CITATION.cff` 版权行 → `Touchstone contributors`
- `stability_test.py` 临时目录前缀 `dehallu-stability-` → `touchstone-stability-`
- `.gitignore` 补 `.touchstone/`，并保留 `.dehallucination/` 便于老项目清理

验证：`selftest` 38/38、`robustness` 70/70、`stability` 99/99、
`audit --strict` 0 error / 0 warn、`validate-metadata` PASSED。

---

## v3.4.2（2026-09-17）· 开源就绪：补齐社区基础设施 + 修 6 处文档失真

为公开发布做的一轮整理。**没有改动任何脚本行为**，所以是 PATCH。

### 新增：开源社区基础设施

| 文件 | 作用 |
|---|---|
| `.github/workflows/ci.yml` | 自测 CI：py3.8/3.11/3.13 × ubuntu/macos/windows，跑三套测试 + `audit.py --strict` |
| `.github/workflows/release.yml` | 打 tag 发版；**先校验 tag 与 `VERSION` 一致**，不一致直接失败 |
| `.github/validate-metadata.py` | 元数据校验：JSON/YAML 解析、CITATION.cff 必填字段与版本、文档引用路径是否存在、占位符与隐私残留 |
| `.github/ISSUE_TEMPLATE/` | bug / feature 表单 + `config.yml`（禁用空白 issue，安全问题导流到 Security Advisory） |
| `.github/PULL_REQUEST_TEMPLATE.md` | 强制填写「验证过什么」与硬约束自查 |
| `CODE_OF_CONDUCT.md` | Contributor Covenant 2.1，并加了一条本项目特有的：**编造事实与骚扰同等级处理** |
| `RELEASE.md` | 发版流程：六处版本号、检查清单、引用纪律、出错怎么办 |
| `MAINTAINERS.md` | 维护者与联系渠道分工 |
| `.editorconfig` | 统一 UTF-8 / LF / 缩进 |

> `validate-metadata.py` 是唯一允许用第三方库（PyYAML）的脚本，
> 它放在 `.github/` 而不是 `scripts/`，就是为了不污染产品侧的"零依赖"审计。

### 修掉 6 处文档失真

| # | 位置 | 问题 | 修法 |
|---|---|---|---|
| 1 | `README.md` 目录树 | 写「12 篇深度参考」，实际 17 篇 | 改为 17，并补 `17-vendor-and-induction.md` |
| 2 | `README.md` 目录树 | `assets/` 块**重复出现两次**，且缺 `audit.py`、全部新增文件 | 重写目录树，脚本标注 14 个 |
| 3 | `README.md` 目录树 | `CHANGELOG.md` 描述停留在「v1 → v2 变更」 | 改为不带版本号的「版本变更（Keep a Changelog 格式）」，避免以后再漂移 |
| 4 | `README.en.md` 测试表 | 只有两套、写 29 条（实际 38） | 改三套 38 / 70 / 99，并补 `stability_test.py` 的定位说明 |
| 5 | `README.en.md` 现状行 | 「29/29 and 70/70 passing」与实际不符 | 改为 38/38、70/70、99/99 + `audit.py` clean |
| 6 | `README.en.md` 目录树 | 写「15 deep references」，实际 17 | 改为 17 |

### 补上的内容

- 两个 README 都加了：`git clone` 安装方式、装完验证命令、徽章（MIT / Python / CI / Release / 零依赖）、「参与项目」章节
- `CONTRIBUTING.md` 加了「许可与署名」：**inbound = outbound**，贡献以 MIT 授权给下游
- 两个 README 都补了 Windows 用户提示：hook 配置后**务必手动触发一次**，因为 hook 解析失败是静默放行的

验证：`selftest.py` 38/38、`robustness_test.py` 70/70、`stability_test.py` 99/99、
`audit.py --strict` 0 error / 0 warn、`validate-metadata.py` PASSED。

---

## v3.4.1（2026-09-17）· 稳定性测试：新增第三套测试 + 修 7 个问题

动机：做了一轮完整的稳定性回归，发现**前两套测试（selftest 38 / robustness 70）覆盖不到的失效面**——
它们都在测"脚本行为对不对"，但技能包还会以别的方式坏掉。

### 新增 `scripts/stability_test.py`（99 条工程一致性）

七组：A 编译与入口 / B 幂等与并发 / C 异常输入 fuzz / D 环境 / E 文档与版本一致性 /
F 资产合法性 / G 安装目录同步（可 `--no-install-check` 跳过，或用 `DEHALLU_INSTALLED` 指定路径）。

它抓到的问题，前两套一条都抓不到：
- hook 被改出 `IndentationError`（`selftest` 里 hook 用例只跑 2 个，另外 2 个坏了不会报）
- 文档写的版本号与 `VERSION` 文件不一致
- 文档里写的引用路径（形如 `references/` 下某个文件）其实不存在
- 工作区改完了**忘了同步到安装目录**（G 组逐字节比对）

### 修掉 7 个问题

| # | 问题 | 修法 |
|---|---|---|
| 1 | 6 个脚本读 JSON 时假设顶层是对象，喂 `[]` / `null` 直接抛 `AttributeError` 并打 Traceback | `_common.py` 新增 `load_json_object()`：非对象时按用法错误退出（3），不打栈 |
| 2 | 4 个 Claude Code hook 收到非对象 JSON（如 `[1,2]`）时抛异常 | 包一层 `try` + `isinstance(event, dict)` 兜底；**hook 一律 fail-open**——拿不到字段就放行，绝不能卡死正常流程 |
| 3 | `regression.py` 误用严格对象读法，**顶层数组其实是合法输入**（`robustness` 第 70 条回归）→ 退出码 0 变 3 | 改回 `load_json_file` + 分支，并加注释说明"这里不能严格" |
| 4 | `selftest.py` / `robustness_test.py` 完全没接参数解析，传 `--help` 被静默忽略、直接跑全套 | 补 `-h/--help` 分支，打印真实用法与可选组名 |
| 5 | `i18n/en/SKILL.md`、`README.en.md` 仍写 "29 smoke cases"（实际 38） | 改为 38 |
| 6 | 本轮我自己的批量补丁把 2 个 hook 改出语法错误、误删 66 行真实代码 | 从安装目录副本恢复后逐个用 `Edit` 重打，并与安装版逐行 diff 确认只有 +7 行补丁 |
| 7 | `stability_test.py` 跑 hook 时没指定 cwd，`precompact_snapshot` 把快照写进了用户当前目录（实测污染出 20 个文件） | hook 调用统一 `cwd=tmp`；已清理残留 |

> 第 6 条值得单独记：**没有 git 的工作区里做批量文本替换是危险的**。
> 这次靠安装目录里的旧副本才恢复回来。后续同类改动优先用精确 `Edit`，不要用脚本批量改。

### 文档同步

`README.md`（两套测试→三套 + 目录树）、`CONTRIBUTING.md`（新增测试怎么写一节）、
`SKILL.md` / `i18n/en/SKILL.md`（命令块）、`README.en.md`（目录树 + 命令块）、
`references/15-stability-performance.md` §6、`assets/ci/github-actions.yml`（加 stability 步骤）。

验证：`selftest.py` 38/38、`robustness_test.py` 70/70、`stability_test.py` 99/99、`audit.py` 0 error / 0 warn。

---

## v3.4.0（2026-09-16）· 诱导型幻觉 + 厂商一手做法 + 分档实证

> 附带修正：`VERSION` 文件此前停在 3.2.0（v3.3.0 未同步），本次一并校正为 3.4.0。

动机：前几版把幻觉等价于"不知道却硬答"。但存在**另一类**——模型知道正确答案，
却因为用户先表态而改口。这在之前整套框架里是盲区。

### 新增 `references/17-vendor-and-induction.md`

- **OpenAI 一手**（`openai.com/index/why-language-models-hallucinate/`，2025-09-05，arXiv 2509.04664）：
  幻觉 = 预训练侧任意低频事实无模式可学 + 评测侧"只看 accuracy 奖励猜测"。
  SimpleQA 对照（弃权 52%/错误 26% vs 弃权 1%/错误 75%）证明"更高准确率"与"更少幻觉"可以是相反方向。
  另记官方澄清的四个误解（幻觉不可避免？需要更大的模型？做一个好 eval 就够？）
- **Anthropic 一手**（官方文档 *Reduce hallucinations*，URL 已迁 `platform.claude.com`）：
  三条基础策略 + 四条高级技巧原文要点；官方自述"显著减少但不能完全消除"。
  并记录**两处有意偏离**：Best-of-N 降级为及格线信号、Iterative refinement 改为隔离子任务（理由：CoVe factored）
- **谄媚（一手）**：*Science* 391(6792) DOI 10.1126/science.aec8352（11 模型比人类多肯定用户 49%；
  N=2,405 预注册实验）；arXiv 2602.19141（即使理想贝叶斯用户也中招，且两种缓解均失效，
  "事实型谄媚者"比编造型更危险）
- **中性重述模板**：把用户原话交给验证者之前必做的三步

### 新增铁律 9：用户的立场不许进入证据链

- 核查前必须中性重述（剥掉"我觉得/肯定是/难道不是"）
- **同源即非独立**：多次采样 / 多个 agent 说同一句话，先查是否共享来源，共享则算 1 条
- 工作流新增 **[4.5] 中性重述** 步

### 修正：自一致性的天花板（改 `12` + `SKILL.md`）

一手 arXiv 2607.11414：8/8 采样全部一致的答案里仍有 **15–23%** 是错的；
该子集上 logprob 与 P(True) 判别力掉到 0.55–0.63 AUROC。
→ `selfcheck.py` 高一致从"确认依据"降为**及格线**；升 `confirmed` 仍需 ≥2 独立一手源。

### 分档打法拿到一手实证（改 `16`）

- arXiv 2601.00513：7–9B 模型 **50–69% 的正确答案推理链本身有错**；
  self-critique **有害**（d=−0.14~−0.33）、RAG **有益**（d=0.23~0.93）；蒸馏验证器 F1 0.86 / 快 100×
- ICCSA 2026（DOI 10.1007/978-3-032-30488-9_39）：3B–4B 上 8 种方法实测，**无单一方法全任务占优**
- 新增全档位共同三条禁忌（前提不得进证据链 / 一致性不当确认 / 小模型禁止 self-critique）

### 检测手段按"模型权限"分层（17 章 §5）

黑盒（确定性硬核查 > NLI > 采样一致性）/ 有 logits / 有 hidden states / 有梯度。
新增 Diversion Decoding（arXiv 2607.10476）：AUROC 74.66%(7B)/78.49%(13B)，
expansion ratio 3.6 vs 语义熵 10 —— 比纯采样更划算。

### 代码改动 `scripts/model_profile.py`

- `VENDOR_MECHANISMS` 全部换成**一手来源标注**（此前是无出处的简述）
- 新增 `UNIVERSAL_CONTROLS`：**与档位无关**的共同控制项，所有 profile 输出都会带上
- B 档 notes 补 self-critique 有害的实证
- 修一处重复提示（推理型提示被打印两次）
- `selftest.py` 38 条全通过

### 引用纪律（延续）

本次检索出现大量 SEO 型内容，已明确**不采信**并写入 `13-frontier-2026.md` §5.1：
型号幻觉率对比表、任意型号的 benchmark 得分表、以及对 HalluScan（arXiv 2605.02443）
与 arXiv 摘要**互斥**的一套转述。

---

## v3.3.0（2026-09-16）· 模型适配层

动机：前几版隐含假设"模型有足够元认知"。但**同一套核查策略不能套在所有模型上**——
CoVe 与自一致性的前提是"模型知道自己不知道"，弱模型没有这个前提。

### 新增 `scripts/model_profile.py`（模型能力分档 → 核查策略）

分档的核心变量是 **trust_selfcheck（自我核查是否可信）**：

| 档 | 自我核查 | 单次声明上限 | 打法 |
|---|---|---|---|
| S（前沿旗舰） | ✅ | 40 | CoVe 隔离验证 + 原生引用 + 外部硬核查兜底 |
| A（主力） | ✅ 基本 | 25 | CoVe 可用；低置信才上多模型交叉 |
| B（轻量/中端） | ❌ | 12 | **不依赖自我核查**：全走外部脚本 + 强制引用 |
| C（小模型/边缘） | ❌ | 5 | 只做可判定项核查，禁止开放式事实结论 |

- 未知型号一律按 **B 档**（保守默认，绝不放松）
- 联网能力属于**运行环境**而非模型，用 `--net on|off` 单独声明
- 无联网 + 弱模型 → 风险等级自动上调 L2（需人工闸门）
- 推理型模型自动标注"推理链不作为证据，只用于生成验证问题"
- 输出的是**可执行策略**（`use_model_selfcheck` / `require_external_evidence` / `max_claims_per_pass`），不是描述

### 新增 `references/16-model-adaptation.md`

- 四档定义 + 各档核查手段对照表（CoVe / 自一致性 / 外部硬核查 / 人工闸门该不该用）
- **厂商官方机制对照**：Anthropic 原生 Citations API（声明锚定到源文档 char/page 区间）
  + Extended Thinking；OpenAI 联网检索与官方"引用也可能编造"的口径；
  Google Grounding；DeepSeek 推理型；开源小模型
- **NIST 的 confabulation 定义**（一手）：自信呈现的错误内容，且生成的引用本身可能是编造的
- 环境适配：无联网 / 短上下文 / 推理型 / 无 logprobs / 多模态 各自的调整
- 弱模型六条特别规则（禁止原地复查、压声明数、无源即删更严、风险上调、不做核查主体、强制输出结构）

### 引用纪律（重要）

本轮搜索出现的**型号级幻觉率与准确率数字**（如"某型号幻觉率 15–25%""某型号事实错误 −68%"
"TruthfulQA/HaluEval/SimpleQA 型号得分表"）在不同来源间**互相矛盾**，
已在 `ATTRIBUTIONS.md` 中明确列为 **"未采信，引用前必须回溯官方 system card"**。
本套件不引用、不采信这类数字。

### 其他

- SKILL.md：启动三问 → **四问**（新增 Q0 模型档位）
- selftest 新增 5 条 model_profile 用例 → **38/38 通过**
- README 补"模型适配"章节

---

### 一、开源合规（新增 `scripts/audit.py`，自动化审计）

审计脚本检查六类问题，发布前跑，现在 **0 ERROR / 0 WARN**：

| 类别 | 检查内容 |
|---|---|
| 元数据 | LICENSE / NOTICE / CONTRIBUTING / SECURITY / CITATION.cff / VERSION / README(.en) / i18n 是否齐备 |
| 许可证 | 每个 .py 是否有 `SPDX-License-Identifier: MIT` |
| 依赖洁净 | AST 解析 import，非标准库模块即报错（守住"零第三方依赖"承诺） |
| 隐私/可移植 | 残留家目录路径（**本机绝对路径**）、疑似密钥、邮箱 |
| 版本一致 | VERSION = SKILL.md frontmatter = CHANGELOG 顶部 |
| 文档完整 | README 是否覆盖关键脚本与协议 |

### 二、靠审计发现的真问题（已修）

- **11 个文档文件残留本机用户目录的绝对路径**（形如 Windows 用户目录，开源发布即隐私泄露）—— 已全部替换为
  `python3` / `~/.workbuddy/skills/...` / `<skill 目录>`。
- 14 个 .py 缺 SPDX 头 —— 已补齐。

### 三、新增开源文件

`NOTICE`（声明不含第三方代码 + 无商标隶属）、`CONTRIBUTING.md`（三条硬规则：禁止第三方依赖、
事实必溯源、改脚本必加测试）、`SECURITY.md`（工具性质说明 + 私有报告通道 + 提高严重度的缺陷类别）、
`CITATION.cff`（含 14 条被引论文的规范化引用）、`VERSION`、`.gitignore`。

### 四、国际化（面向全球）

- `i18n/en/SKILL.md` —— 英文主入口（八条铁律 / 八步工作流 / 闸门 / 退出码 / 15 篇参考索引）
- `README.en.md` —— 完整英文说明

### 五、效率与开放性

- `dep_guard.py --changed-only [--git-ref HEAD]` —— **增量核查**，只扫 git 变更文件；
  git 不可用时明确报用法错误（不静默退化为全量扫描，避免"以为扫了其实没扫"）
- 新增 `scripts/verifiers.py` —— 可插拔检测器桥接（OpenFactCheck 三插槽落地）。
  只探测不 import（无副作用、不拖慢），回答"本机有哪些外部检测器可用"（deepeval / ragas /
  cleanlab / trulens / sentence-transformers / transformers 等），支持 `--require` 做 CI 门禁。
  **缺失不是错误** —— 内置确定性脚本永远可用。

### 测试现状

`selftest.py` **33/33** · `robustness_test.py` **70/70** · `audit.py` **0 ERROR / 0 WARN**

---

动机：上一版只验证了正常路径。这一版补**深度健壮性测试**，并修掉它发现的两个真缺陷。

### 新增 `scripts/robustness_test.py`（70 条深度测试）

与 `selftest.py`（29 条快速冒烟）分工：冒烟每次改完跑，深度测试发版/换环境跑。

核心断言不是"结果对不对"，而是：
1. **绝不出现 Traceback**（捕获 stderr 异常栈）
2. **退出码必须落在 {0,1,2,3}**
3. `--json` 输出必须可解析
4. 幂等：同样输入跑两次结果一致
5. 性能预算：200 文件 < 5s；1000 条声明 lint < 10s

覆盖的刁钻输入：GBK 文件、UTF-8 BOM、空文件、>2MB 大文件、二进制、中文+空格路径、
50 层嵌套目录、node_modules、损坏 JSON、字段类型全错的契约、5 进程并发写同一缓存目录、
写坏的缓存文件、`--timeout 0`、`--max-checks -1`、`--jobs -5`、超长命令、emoji、
hook 的垃圾/超长/缺字段输入（20 条 hook 用例）。

### 修复（由该测试发现，均为真缺陷）

1. **argparse 参数错误返回 2，与"存在未验证"撞码** —— 下游会把"命令写错"误读成
   "有未验证项"。新增 `_common.ArgParser`，全部脚本参数错误统一走 **3**。
2. **selfcheck 的"低一致"占用了 3** —— 与"用法错误"冲突。低一致改为 **4**，3 专用于错误。
   （同步更新 references/12、README 退出码表、selftest 用例）

### 测试现状

`selftest.py` **29/29 通过**，`robustness_test.py` **70/70 通过**。

---

目标：把"覆盖全"推进到"能打、不崩、有据可查"。三条主线：**创新融合 / 稳定性与效率 / 开放优化**。

### 一、创新融合：补上编码场景最危险的一环

- **新增 `scripts/dep_guard.py`**：依赖与符号幻觉防护。
  - 提取 import（Python / JS·TS / Rust / Go / Kotlin·Java）
  - 幻影路径（内部相对导入指向不存在的文件）→ BLOCK
  - 幻影依赖（该生态 manifest 未声明）→ BLOCK
  - 包不存在（npm / PyPI registry）→ BLOCK
  - **slopsquat 特征**：首版发布 < 90 天 → SUSPICIOUS
  - typosquat 特征（与知名包编辑距离过近）→ SUSPICIOUS
  - 命名导入的导出符号校验（默认导入不查，避免误报）
  - 防误报设计：跨生态不判、标准库不判、gradle 不做未声明判定
- **新增 `references/14-supply-chain-code.md`**：包幻觉 → 供应链攻击（slopsquatting）的六层防线
- **新增 `references/13-frontier-2026.md`**：补 6 篇 2026 论文（HalluScan 2605.02443、LLM Ghostbusters 2605.01047、LaaB 2605.03971、BALTO 2606.15893、HalluGuard 2601.18753、视觉源幻觉 2609.00231）+ 开源生态现状 + 本套件的层间定位

### 二、稳定性与效率

- **缓存**：网络核查结果缓存 6 小时（DEHALLU_CACHE_DIR 可配）
- **并发**：网络项默认 4 并发（--jobs，上限 16），线程池不可用时自动退化为串行
- **重试**：瞬时故障重试 1 次（--retries），指数退避
- **预算**：--max-checks 防止核查失控，超预算项记为未验证并告警
- **原子写**：所有 JSON 落盘先写 .tmp 再 replace，不会留下半截文件
- **Claude Code 8 次阻断上限修复**（关键）：Stop hook 连续阻断 8 次会被宿主强制放行。
  `verify_gate.py` 现在：首次 exit 2 → 检测到 `stop_hook_active` 或接近上限时改用
  `hookSpecificOutput.additionalContext`（继续回合但不计阻断）→ 超硬上限（6 次）记录并放行。
  **闸门不会失效，也不会把用户卡死。**
- **新增 `references/15-stability-performance.md`**：环境矩阵（无网/沙箱/只读/GBK/代理/CI）+ 六条不崩溃纪律 + 模型侧防"当掉"

### 三、开放优化

- **新增 `scripts/pipeline.py`**：一键编排 hardcheck → dep_guard → claim_lint，出一份报告一个退出码
- **新增 `hooks/subagent_gate.py`**（SubagentStop）：子 agent 报告含"已完成/已验证"却无证据 → 拦截补证据
- **新增 `hooks/precompact_snapshot.py`**（PreCompact）：压缩前把账本/执行声明/git 状态落盘，压缩后可读回，专治"记忆漂移"
- **CI 集成示例** `assets/ci/github-actions.yml`
- **自检从 17 条扩到 28 条**（新增 dep_guard 干净/脏项目、pipeline、并发、subagent_gate、precompact、阻断循环保护）

### 变更

- SKILL.md：铁律 7 → **8 条**（新增"依赖与包名必须能解析"）；红线加"包名与 import 路径"
- ATTRIBUTIONS.md：补 6 篇论文 + Promptfoo / hallucination-guard 等同源项目 + slopsquatting 报道的二手标注
- settings-hooks.json：新增 SubagentStop / PreCompact；补官方退出码与上限语义说明

---

**定位变化**：从"提示词约束"升级为"提示词 + 可执行闸门"。v1 里所有"必须检查"的项，v2 里凡是能被脚本判定的，都变成了脚本。

### 新增：可执行闸门（scripts/）

| 脚本 | 作用 | 退出码 |
|---|---|---|
| `hardcheck.py` | URL / DOI / 文件 / 命令 / PyPI / npm 存在性核查，fail-closed | 0/1/2/3 |
| `claim_lint.py` | 输出契约闸门：校验 `confirmed` 是否真有 ≥2 独立源、是否找过反证、`observed` 是否有观测时间、低置信是否附反例、L2 是否走人工闸门、执行声明是否有证据 | 0/1/3 |
| `ledger.py` | 项目账本：add / get / list / check / remove；`check --drift` 实际读文件比对账本与现实 | 0/1/3 |
| `selfcheck.py` | 采样一致性统计（无原文不可检索时的兜底） | 0/2/3 |
| `regression.py` | 幻觉案例回归集 | 0/1/3 |

全部纯 Python 标准库，3.8+，Windows/Unix 双兼容，支持 `--offline`。

### 新增：大项目模式（references/07-large-project.md）

针对"超级庞大项目 + 多会话 + 多子 agent"的五类累积性幻觉：

- 记忆漂移 / 状态幻觉 / 约定漂移 / 回声幻觉 / 跨会话遗忘
- 六条大项目铁律（先读后说、账本即真相、账本非免检、子 agent 报告不采信、完成标准先定义、里程碑闸门）
- 决策账本 + 漂移检测（`ledger.py check --drift`）
- 引用先行（长文档 >20k tokens 先逐字抽引文）

### 新增：Harness 适配层（adapters/）

- **Claude Code**：`settings-hooks.json` + `verify_gate.py`（Stop 闸门）+ `guard_bash.py`（PreToolUse 拦截不可逆命令）
- **DeepSeek**：推理链非证据、无 logprobs 时的置信度替代、中文场景一手源规则、system prompt
- **通用**：Codex / Cursor / Cline / Roo / Gemini CLI / 自研 的规则文件位置与收尾脚本

### 新增：references 从 5 篇扩到 12 篇

01 核心原理 · 02 上下文判定 · 03 硬核查 · 04 核查工作流 · 05 标签与置信度 · 06 成本路由 ·
**07 大项目** · **08 编码模式** · 09 反模式与自检 · 10 度量与回归 · **11 Harness 适配** · **12 不确定性校准**

### 新增：协议与出处

- `LICENSE`（MIT）
- `ATTRIBUTIONS.md`：借鉴项目与论文的 License、出处、**一手/二手分档**，并列出本套件内部所有需回溯的二手数字

### 变更

- SKILL.md：铁律 5 条 → **7 条**（新增"大项目里记忆不是证据""工具失败 ≠ 通过"）
- 工作流：5 步 + 执行同闸 → **8 步 + 一道闸门**（拆出原子化、硬核查、打分，末尾接 `claim_lint`）
- 输出契约 schema：新增 `retrieval_performed`、`metrics`、`hard_checks.summary/removed`
- 新增 `examples/`（含一个**故意做错**的 `claims-bad.json`，用于验证闸门真的会拦）
- 新增 `assets/templates/`（claims / checks / 子 agent 核查模板）

### 未变化（刻意保留）

- 五标签体系、先证伪、90 天过期、CoVe 隔离验证、ADR 成本路由 —— 这些是 v1 就已经验证过的核心，不动。

---

## v1.0.0（2026-09-16）

初版：SKILL.md + 5 篇 references + claim-schema.json。纯提示词方案。

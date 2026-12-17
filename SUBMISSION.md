# SUBMISSION｜G04｜科研绘图文字修正与中英双语排版 Skill

## 好任务

### 适用对象与场景
本 Skill（`scientific-figure-text-bilingual-edit`）面向科研论文与学术汇报中**已有科研图稿的文字修正与中英双语排版**任务，覆盖五类高频场景：
1. **单点/多点拼写与术语定点修正**（对应公开清单中的 `G04-R01`：`RA 图 MAPs→MMPs 定点修正`），要求在中文指令提问下仍严格锁定原图英文版本，且不破坏非目标图形。
2. **按确认词表转中文**（对应 `G04-R02`：`算法流程图按确认词表转中文`），要求严格按给定的 `terms.json` 逐条替换，同时保留指定的缩写、变量符号与数学公式。
3. **多处科学符号、单位与公式修正**（对应 `G04-R03`：`横版流程图三处文字与公式修正`），处理希腊字母（`α, β, μ`）、上下标（`CO₂, R², m²·g⁻¹`）、不等号与单位规范写法。
4. **短标签换长标题重排与干净删除**（对应 `G04-R04`：`技术路线长标题与阈值删除`），在不删减任何科学限定语的前提下完成语义换行与字号协调，并对指定阈值标签做无残影背景修复删除。
5. **中英双语堆叠排版**，按统一语言上下顺序与主副字号层级完成双语图稿排版，且仅输出案例指定的语言版本。

### 典型输入与期望产出
- **典型输入**（Harbor 运行时位于 `/input/`）：`case.json`（含 `case_id`、`output_contract`、`output_root`）、`original.png`、`task.md`、`capability_scope.json`、`font_rules.json`，以及可选的 `terms.json` 与运行环境 `environment/resources.yaml`。
- **期望产出**（Harbor 运行时位于 `/app/output/`）：
  1. 严格符合目标语言版本的更新后图稿（按 `output_contract` 路径，默认 `figure.png`）；
  2. 逐项核对的标签验证报告（默认 `labels_check.json`，覆盖全部目标修改、词表项、删除项与保留锚点）；
  3. 包含 `case_id` 与全部 `output_contract` 必填字段、且如实记录运行状态的 `result.json`。

### 明确不处理的情况（能力边界）
- 不脱离原图从零重绘全新科研示意图；
- 不自行发明或猜测科学术语翻译（必须以给定 `terms.json` 或 `task.md` 确认文本为准）；
- 不为了缩短文字长度而擅自删减、改写或省略任何科学限定语；
- 不因任务说明用中文撰写就擅自把要求保持英文的图稿翻译成中文，也不额外生成未要求的多语言版本；
- 当运行环境缺失可用生图模型或接口受阻时，不编造图稿或伪造通过记录，如实报告阻塞原因。

### 为什么这个任务值得做
在科研投稿与汇报中，审稿修改常要求对已有高分辨率机理图、算法流程图或技术路线图做“改一两个字母/公式”、“按确认词表汉化”或“长标题/双语改版”。直接单次提示生图模型往往引发四类痛点：**非目标区域文字/箭头漂移、中文指令诱发英文图误翻译、小字号公式/上下标错字、以及长标签截断或挤压遮挡**。将环境探测、语言锁、语义换行预算、局部高分辨率裁剪对齐回贴与放大核对固化为可复用 Skill，能显著降低上述系统性错误。

---

## 好作品

### 包结构与文件分工
提交包仅含纯 UTF-8 文本文件（无任何二进制图片、符号链接或凭证），入口与各模块职责清晰：

| 文件路径 | 角色与职责 |
|---|---|
| `SKILL.md` | Skill 入口（含有效 `name`、`description` YAML frontmatter）：定义 6 条硬约束、按需读取的参考手册索引、模式路由表、6 阶段执行 SOP、迭代上限（最多 3 轮修图以严控 64 次请求 / 900 秒预算）与降级策略。 |
| `references/typography-and-bilingual-rules.md` | 排版与科学符号规范：高风险易混字符清单（`MAPs/MMPs`、希腊字母、上下标、SI 单位）、`EN_ONLY / ZH_ONLY / BILINGUAL` 语言锁规则、三层长标签适配策略（语义换行→受控字号阶梯→安全扩框）与干净删除规范。 |
| `references/prompt-engineering-patterns.md` | 7 套结构化生图/修图提示词模板：覆盖定点错字、多处公式、词表汉化、中英双语、长标题+阈值删除、定向精修 Pass 2/3，以及局部擦除修复。 |
| `references/output-contract-and-audit.md` | 输出契约与核对标准：动态解析 `output_contract`、`labels_check.json` 与 `result.json` 规范字段、6 项视觉核查打分项与真实性披露规范。 |
| `scripts/inspect_case.py` | **阶段 1 脚本**（纯 Python 标准库）：解析 `case.json`、`task.md`、`capability_scope.json`、`font_rules.json` 与多形态 `terms.json`；内置纯标准库 PNG/JPEG 头部解析器；自动探测 `environment/resources.yaml`、Python 图像/OCR 依赖、系统字体与非敏感环境变量名（绝不读取/打印密钥值）；识别高风险符号并推荐编辑模式。 |
| `scripts/plan_layout.py` | **阶段 2 脚本**（纯 Python 标准库）：按中英文字符视觉宽度估算膨胀率，使用动态规划生成保护原子科学词元（如 `15.4 mg·mL⁻¹`、`p < 0.05`、`CO₂`）的均衡语义换行方案，机械校验**零限定语丢失**，并核查 `terms.json` 100% 映射覆盖率。 |
| `scripts/image_ops.py` | **阶段 1/3/4 图像辅助脚本**（依赖缺失时结构化优雅降级）：提供 7 个子命令——`grid`（0–1000 坐标网格）、`crop`（高分辨率上下文裁剪）、`match-size`（含 `--preserve-ar-pad` 防止宽高比吸附拉伸）、`diff`（像素差异与框外漂移热图）、`composite`（外圈边界粗到细对齐搜索 + 羽化无痕回贴，保障非目标区域零漂移）、`zoom-audit`（3 倍左右对照图 + 多图合并联排表以节省视觉调用预算）、`render-rescue`（仅作为第 3 轮门控兜底，在模型擦除背景后用 PIL/Matplotlib `mathtext` 精准补渲染顽固小公式）。 |
| `scripts/validate_outputs.py` | **阶段 6 契约门禁脚本**（纯 Python 标准库，有 Pillow 时自动加做空白图检测）：动态核验 `result.json` 与 `output_contract`、图像文件头/尺寸/宽高比/非空/已修改状态、`labels_check.json` 对 `terms.json` 的 100% 覆盖率，以及 `labels_check.json` 与 `result.json` 之间的真实性一致性。 |

### 主要步骤与核心判断规则
1. **阶段 1（案例与环境探测）**：运行 `inspect_case.py` 与 `image_ops.py grid`，全图扫描目标标签所有出现位置（防漏改多处同名标签），优先依据 `capability_scope.json` 的结构化语言字段及 `task.md` 非否定语境锁定目标语言。
2. **阶段 2（排版预算与模式路由）**：运行 `plan_layout.py` 确认词表 100% 覆盖与语义换行无损；随后按改动范围路由：
   - **Mode A（定点外科式修改）**：适用于 1–5 处局部改字、公式修正或孤立删除。先裁剪含充裕上下文的局部高分辨率图送生图模型编辑，再经 `composite` 外圈边界对齐校验与羽化回贴至无损原图，使非目标区域保持像素级一致。
   - **Mode B（全图分批结构化编辑）**：适用于 `terms.json` 全图转中文、中英双语改版或大幅跨栏重排。使用编号区域映射表 + 显式换行指令 + 保留锚点一次提交，再通过 `match-size --preserve-ar-pad`、`diff` 与 `zoom-audit` 审计。
   - **Hybrid（混合模式）**：适用于“宽长标题 + 局部阈值删除”等复合任务，结合全图/顶栏重排与局部回贴。
3. **阶段 3–4（执行与多信号核查闭环）**：调用生图模型完成初版后，运行 `diff` 与 `zoom-audit` 联排 3 倍放大对照表；按 6 项视觉标准逐项核对，仅对未通过项发起最多 2 次定向精修（总计不超 3 轮）。
4. **阶段 5–6（交付与机械校验）**：写入符合动态 `output_contract` 的产物与 `result.json`，运行 `validate_outputs.py` 退出码为 `0` 后方可结束。

### 如何调用与复用到新案例
- **Harbor 平台运行时**：DeepSeek Harness 加载 `/skills/weekly-skill/SKILL.md`，按 6 阶段命令调用 `/skills/weekly-skill/scripts/*.py`，读取 `/input/*` 并输出至 `/app/output/`。
- **复用到任意新科研图**：将目标图与任务说明放入任意 `<input_dir>`，通过 `--input-dir`、`--work-dir`、`--output-dir` 参数即可直接复用全部脚本与提示词模板，无需修改代码。

---

## 好效果

说明：公开数据包仅包含 4 个隐藏案例的 `case.json` 元数据清单（未公开 `original.png`、`task.md`、`terms.json` 原文件），因此以下全部验证均基于**公开 `case.json` 契约结构**与**本地自备的 5 套合成科研图样例**实际执行，未编造任何隐藏评测分数或未运行过的检查。

### 已实际完成的验证与结果
1. **双环境自动化脚本与契约验证（`local_tests/run_verification.py`）**：
   - **纯 Python 3.9.6 标准库环境**（无任何第三方库）：`inspect_case.py`（5 套合成样例全部命中预期目标语言与模式路由）、`plan_layout.py`（长标题均衡换行且零限定语丢失、`terms.json` 缺项检出返回码 `2`、双语堆叠预算）、`image_ops.py` 缺依赖优雅降级（返回结构化 JSON 与退出码 `2`）、`validate_outputs.py`（1 项正向通过 + 4 项负向拦截：缺失契约字段、未修改原图、遗漏词表项、`labels_check.json` 与 `result.json` 真实性冲突）**全部通过**。
   - **完整图像栈环境**（Python 3.9.6 + Pillow 11.3.0 + NumPy 2.0.2 + Matplotlib 3.9.4）：额外实测 `grid`、`crop`、`composite`（在人为施加 `(-5, +3)` 像素偏移的模拟裁剪图上，边界对齐搜索准确恢复位移 `[5, -3]`，框外像素漂移 `0.0`）、`match-size`、`diff`、`zoom-audit` 联排对照表与 `render-rescue --mathtext`（成功渲染 `$R^2 \geq 0.98$` 并自动采样原图文字色），**全部通过且零告警**。
   - **自测中实际发现并修复的 3 个缺陷**：
     1. 修复 `inspect_case.py` 探测 `google.genai` 时在无 `google` 包环境下抛出 `ModuleNotFoundError` 的问题；
     2. 修复 `inspect_case.py` 对 `font_rules.json` 通用字段名（如 `bilingual_secondary_scale`）误判纯中文案例为双语的问题，改为优先解析结构化语言字段与正文非否定语境；
     3. 修复 `image_ops.py` 中 `Image.fromarray(..., mode="RGB")` 在 Pillow 13（2026-10-15）移除该参数导致的弃用告警。
2. **真实生图/修图模型端到端试跑（2 个自备合成科研图样例）**：
   - **样例 A（`SYN-R01`｜Mode A 局部定点 `MAPs→MMPs`，英文锁定）**：使用本 Skill 模板 1 编辑 `crop` 局部图后经 `image_ops.py composite` 回贴原图。视觉核查确认 `MMPs`（大小写与字形准确）、中文未泄露、周围 `TNF-α & IL-1β` 与箭头完好；边界对齐误差 `MAE = 1.267`（位移 `[0, 0]`），全图变动像素比例 `0.28%`，**目标框外像素漂移为 `0.0`**。
   - **样例 B（`SYN-BI05`｜Mode B 全图中英双语排版）**：使用本 Skill 模板 4 对英文算法流程图做全图中上英下双语排版。视觉核查确认全部 6 个模块与主标题双语准确无重叠、`ReLU` 与 `L_total = L_ce + 0.5 L_reg` 完整保留、5 条箭头结构不变；同时 `match-size` 实测暴露出生图模型将 5:3（`1200×720`）画布吸附至 16:9（`1344×756`，宽高比偏差 `6.67%`）的真实行为，据此为 `match-size` 补充了 `--preserve-ar-pad` 等比留白还原模式并复测通过。
3. **提交包规范预检**：确认提交包全部为 UTF-8 纯文本文件，数量、单文件大小、总大小、YAML frontmatter 与无凭证检查均通过。

### 已知局限与潜在失败场景
- **强几何形变或全局重排时的局部回贴限制**：若生图模型对局部裁剪图产生缩放、透视变形或重绘边框（导致外圈边界对齐误差 `MAE > 18`），`composite` 会触发 `alignment_warning` 告警，此时不能强行拼贴，需扩大裁剪上下文或回退到全图编辑模式。
- **极密集小字与复杂多行公式的生图模型上限**：当原图分辨率极大且包含极小字号复杂嵌套公式（如分式、多重上下标）时，单次全图生图仍可能出现笔画粘连，需要依赖 Mode A 局部高分辨率裁剪，或在 2 轮失败后启用门控的第 3 轮“模型擦除 + `render-rescue`”补救（且需容器已安装对应中文字体/Matplotlib）。
- **无视觉/OCR 工具环境下的验证降级**：若运行时容器既无多模态看图工具也无本地 OCR，脚本仅能完成像素差异与契约机械检查，无法自动核验语义拼写，此时 Skill 要求在 `labels_check.json` 与 `result.json` 中如实标注未完成视觉核验。

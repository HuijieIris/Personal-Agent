# 大学生学习与成长工作台 · 设计文档

> 面向本科生，做学业与就业成长的规划底座。
> 形态：**首页即工作台，左侧五个中心，右下角唤起小助。**

**版本**：一期（骨干）已实现；界面方案见 [workbench-ui-design.md](workbench-ui-design.md)（v2）
**范围**：`app/data_access/academic.py`、`app/tools/academic.py`、`app/agent/academic_chat.py`
**相关文档**：[workbench-ui-design.md](workbench-ui-design.md)（界面）、[DESIGN.md](../DESIGN.md)（视觉规范）、[tools.md](tools.md)（工具契约）

---

## 1. 为什么改掉 chat-only

原设计（DESIGN.md）规定：对话是**唯一**产品界面，不存在第二个主页面。

这条规则在通用助理上是对的——记忆、草稿、提醒都是"说完就完"的动作，卡片塞回消息流即可。但学习工作台不是：

| 场景 | 对话流能否承载 | 原因 |
|---|---|---|
| 加一门课 | 能 | 一次性动作，卡片回执足够 |
| 看今天要上什么课 | 不能 | 每次都要翻聊天记录，且记录会滚动丢失 |
| 复习上周的错题 | 不能 | 需要按章节、掌握度筛选，不是时间序检索 |
| 看学期目标完成了多少 | 不能 | 需要横向对比多个目标的进度 |

**结论**：界面形态走 **workbench-first**（首页即工作台），对话退居为随时可唤起的右侧面板。详见 [workbench-ui-design.md](workbench-ui-design.md)。

> 中间曾有一版 v1：对话页做首页、工作台做只读附属页。该方案已被 v2 取代，仅保留在设计演进记录中。

---

## 2. 五个功能中心

### 2.1 全景

```
课程学习中心          考证规划中心        竞赛科研中心        职业发展中心        个人成长中心
├ 智能课表            ├ 证书推荐          ├ 赛事发现          ├ 职业探索          ├ 个人画像
├ 课程管理            ├ 考试资讯          ├ 赛事日历          ├ 技能分析          ├ 目标管理
├ AI 课堂笔记         ├ 报名提醒          ├ 组队协作          ├ AI 成长规划       ├ AI 每日规划
├ AI 学习答疑         ├ AI 备考计划       ├ AI 竞赛助手       ├ 实习推荐          ├ 智能提醒
├ 作业管理            ├ 智能刷题          ├ 科研辅助          ├ 简历助手          ├ 成长档案
└ 期末复习            └ 错题分析          └ 项目管理          ├ AI 模拟面试       └ 数据复盘
                                                              └ 求职记录
```

五个中心里，**个人成长中心是聚合层**——不产生新数据，只读其他四个中心 + 计算，是产品差异化的所在。

### 2.2 分期

| 期 | 范围 | 状态 |
|---|---|---|
| **一期** | 课程、课表、作业、目标 + 今日看板 | **已实现** |
| 二期 | 课程资料上传、学习答疑 RAG、笔记总结、期末复习 | 待做 |
| 三期 | 证书库、备考计划、刷题错题、赛事日历 | 待做 |
| 四期 | 技能差距、简历助手、模拟面试、复盘看板 | 待做 |

一期只做"能让用户明天就开始用"的部分：课表 + 作业 + 提醒 + 今日页。

---

## 3. 数据模型

所有表带 `user_id`，读写一律在 `user_scope()` 内进行，查询必带 owner 谓词。这是全项目的隔离约定，不设例外。

### 3.1 一期表（已实现）

```python
class Course:          # academic_courses
    id, user_id, name, code, teacher, credits
    semester, classroom, color
    materials_json      # [{kind, title, url, local_path, size, added_at}]
    archived, created_at, updated_at

class ClassSession:    # academic_class_sessions —— 一门课可有多个时段
    id, user_id, course_id, weekday(1-7)
    start_time, end_time         # "08:00" / "09:40"
    location, weeks_mask, note   # weeks_mask 空=每周；"2,4"=仅第2、4周

class Assignment:      # academic_assignments
    id, user_id, course_id, title
    kind                         # homework/project/quiz/reading
    description, due_at
    status                       # todo/doing/done/missed
    submitted_at, grade, difficulty(0-5)
    source                       # manual / syllabus_parsed / chat
    remind_offsets_json          # [1440, 120] 单位分钟

class Goal:            # academic_goals
    id, user_id, scope           # semester/cert/growth
    title, metric, unit
    target_value, current_value
    start_at, due_at
    status                       # active/done
    parent_id                    # 目标树
```

### 3.2 后续期次（设计预留）

```python
NoteItem        # 笔记/录音转写/知识点   二期
CertPlan        # 证书与备考计划          三期
Question        # 题库                    三期
WrongAnswer     # 错题 + mastery(0-5)     三期
Competition     # 赛事                    三期
ResearchItem    # 科研/文献               三期
CareerTarget    # 职业目标与岗位画像      四期
SkillGap        # 技能差距 0-5 级         四期
JobApplication  # 投递记录                四期
ResumeVersion   # 简历版本                四期
InterviewSession# 模拟面试                四期
GrowthRecord    # 成长档案                四期
```

**设计取舍**：`mastery`、`SkillGap` 的 0–5 级、`Goal` 的 current/target 都是**数值化字段**。数据复盘需要数字，只存自然语言就只能靠模型即兴编。

---

## 4. 工具层

### 4.1 一期的 12 个工具

| 工具 | 风险 | 说明 |
|---|---|---|
| `course.list` / `course.today` | read | 课程清单、今日课程 |
| `course.add` / `course.add_session` | self_write | 建课、加时段 |
| `assignment.list` / `assignment.due_soon` | read | 作业清单、临期作业 |
| `assignment.add` / `assignment.set_status` | self_write | 记作业、改状态 |
| `goal.list` | read | 目标与进度 |
| `goal.add` / `goal.update_progress` | self_write | 建目标、更新进度 |
| `workbench.today` | read | 今日汇总 |

风险等级只有 `read` / `self_write` / `notify_self` / `external` 四档。学业工具全是前两档——只碰自己的行，不向外发送。**这是硬边界**：组队发消息、简历投递这类有对外效果的，必须走 `external` + 确认卡。

### 4.2 契约要求

项目对工具契约很严格，新工具必须满足：

- `description` / `when_to_use` / `when_not_to_use` 三个字段都要 ≥35 字，中英双语
- 不得出现 `placeholder` / `todo` / `tbd`（会被当作占位符检测）
- 必须在 `docs/tools.md` 登记，且章节顺序固定
- 必须登记进 `app/agent/tool_selection.py` 的 `TOOL_ROUTES`，**否则模型永远看不见**

最后一条最容易漏：`TOOL_ROUTES` 是白名单，注册了但没登记，工具就是死的。

### 4.3 从对话到执行

一期的关键补丁。原本架构里选择器只回答"选哪个工具"，没有任何代码执行它——模型嘴上说"记上了"，库里是空的。

```
用户消息
   ↓
select_tool()            白名单内选工具，只返回 {tool, confidence}
   ↓
academic_chat.run()      仅学业白名单内的工具进入这里
   ├ 读工具 → 直接执行
   └ 写工具 → _extract() 抽参数 → schema 校验 → 执行
   ↓
_describe()              结果转一句中文回执
   ↓
落库 + 回复
```

安全约束：

- **白名单先行**：不在 `ACADEMIC_TOOLS` 里的工具，即使选择器点名也不执行。调度、草稿、爬取各有自己的流程，不在这里被劫持。
- **参数只来自用户消息**，且过 registry 的 schema 校验。
- **身份由 registry 从会话注入**，模型给什么 `user_id` 都不认。
- **拿不准就拒绝**：必需字段缺失返回 `__missing__`，直接放弃本轮执行，退回普通对话。写错截止时间比多问一句糟得多。

---

## 5. 界面

界面方案单独成文：[workbench-ui-design.md](workbench-ui-design.md)。

要点：

- **首页即工作台**（课程学习），左侧五个中心竖排导航
- 对话退居为右下角唤起的**侧滑面板**，不再是独立主页面
- 视觉 token 完全复用 `DESIGN.md`，不引入新色系
- 分区可写，但**对外效果**（发消息、投递、提交）一律走 `external` + 确认卡

---

## 6. 红线

这套产品最容易走歪的地方，明确写下来：

| 红线 | 说明 |
|---|---|
| **不代写作业** | `tutor_hint` 只给思路和检查，不产出可提交的答案 |
| **不虚构经历** | 简历助手生成的每条 bullet 都要能追溯到 `GrowthRecord`，带 evidence 指针 |
| **考试信息不当事实** | 证书库数据带 `verified_at`，超 30 天标"待核实"。模型不许凭记忆答考试日期 |
| **不代替用户对外沟通** | 组队协作只做信息组织，发消息一律走确认卡 |
| **档案可查可改可忘** | 记忆相关能力沿用原有护栏，不因新中心而放宽 |

---

## 7. 外部依赖（保守组合）

| 项 | 一期决策 | 理由 |
|---|---|---|
| **语音转文字** | 暂不接 ASR，只收已有转写文本 | 课堂录音是硬需求，但先把主链路跑通比接三个外部 API 重要 |
| **课表导入** | 手动表单 + Excel 模板 | 教务系统截图格式极不统一，OCR 失败率不可控 |
| **考试/赛事资讯** | 内置静态库 + 时效标记 + 季度人工核对 | 必须保持时效，但静态库成本最低，配合标记足以避免误导 |

二期再评估 ASR：本地 whisper.cpp（免费离线，首次下 1.5GB 模型）vs 云端 ASR（准确，要外发音频）。

---

## 8. 一期实现清单

- [x] `app/data_access/academic.py` — 4 表 + 读写函数，严格隔离
- [x] `app/tools/academic.py` — 12 工具，双语契约合规
- [x] `app/agent/academic_chat.py` — 对话侧参数抽取与执行
- [x] `app/agent/tool_selection.py` — 12 工具登记进 `TOOL_ROUTES`
- [x] `app/subgraphs/chat.py` — 接入学业工具执行分支
- [x] `/api/workbench/{today,courses,assignments,goals}` — 只读端点，会话鉴权
- [x] `static/workbench.html` / `.css` / `js/workbench.js` — 左侧导航 + 看板
- [x] 对话页顶栏加"工作台"入口
- [x] 测试：`test_academic_workbench.py`(14) + `test_academic_chat.py`(10) + `test_workbench_api.py`(4)

**验收**：全量 1703 通过，仅 2 个既有环境问题（sqlite 扩展未编译、目录非 git 仓库）。

---

## 9. 已知限制

1. **ASR 未接入** — 课堂录音转写是二期的核心，一期只支持上传已有文本。
2. **课表无 OCR** — 只能手动录，或按模板导 Excel。
3. **成长/职业是占位** — 两个 tab 有文案无功能，等四期。
4. **每日规划未做** — `workbench.today` 只汇总，没有优先级排序算法。这是成长中心最该做好的功能，排在二期。
5. **周次需手动传** — `weeks_mask` 支持单双周，但没有"当前第几教学周"的概念，调用方需自己算。

---

## 10. 证书与赛事推荐（按专业）

推荐不是"模型猜"，是**确定性规则 + 可核实数据**。模型只负责把结果说成人话。

### 10.1 三级映射

```
用户专业  →  专业分组  →  对口证书 / 赛事
软件工程      software       软考、NCRE、蓝桥杯、计算机设计大赛
会计学        accounting     初级会计、CPA
临床医学      medicine       执业医师、执业药师
```

- 全国本科专业 700+，逐个建映射不现实，归到 **43 个分组**可覆盖绝大多数
- 内置 **157 个专业名别名**，支持"软件工程（卓越班）"这类带后缀的写法
- 未命中时返回 `unresolved_major=true` 并给出 43 个分组供用户手选

### 10.2 排序规则

```
on-major(0) < general(1) < off-major(2)
同档内按 min_grade 升序，再按 code 稳定排序
```

**专业对口优先于年级**：大二会计应先看到「初级会计」，而不是雅思。这条规则有测试守着（`test_on_major_outranks_general`）。

`min_grade` 高于当前年级的进入 `later` 桶，界面显示为"毕业前后再看"。

### 10.3 日期诚实原则

每条数据强制带三个字段：

| 字段 | 含义 |
|---|---|
| `official_url` | 学生可自行核对 |
| `date_precision` | `confirmed`（官网有确定日期）/ `convention`（官网只给年度惯例） |
| `verified_at` | 最后核实日期 |

渲染时区分：

- `confirmed` + 有日期 → 「2026-09-10 举行」
- `convention` → 「每年 6 月与 12 月，具体日期以官网为准」

**绝不把惯例伪装成确定日期。** `test_confirmed_items_have_a_concrete_date` 守着：声明 `confirmed` 却没日期会直接测试失败。

### 10.4 反馈闭环

```python
RecFeedback(user_id, kind, code, action)   # action: joined / dismissed
```

- `dismissed` 的项不再出现
- `joined` 的项从推荐中移除
- 这是**唯一**让推荐变准的信号，比让用户填一堆偏好更有效

### 10.5 数据来源（2026-11-08 核实）

| 来源 | 覆盖 |
|---|---|
| cet.neea.edu.cn | 四六级 |
| ncre.neea.edu.cn | 计算机等级 |
| ntce.neea.edu.cn | 教师资格 |
| cpta.com.cn | 人社部 20 项职业资格 |
| kzp.mof.gov.cn / cicpa.org.cn | 会计 / CPA |
| nmec.org.cn | 医师资格 |
| ruankao.org.cn | 软考 |
| mcm.edu.cn / jsjds.blcu.edu.cn / tiaozhanbei.net / gjcxcy.bjtu.edu.cn | 赛事 |

**未能核实的不编**：蓝桥杯官网纯 JS 渲染抓不到日期，库里标 `convention` 并在 `note` 里明说"本库未取得确定日期"。

### 10.6 档案字段扩展

推荐需要输入，档案新增三个字段（`app/agent/memory/profile.py`）：

```python
major        # 专业，如 "会计学"
grade        # 年级，如 "大二"
career_goal  # 职业目标
```

由 `remember_academic()` 用**规则**抽取，不调模型：

- 「大二会计学」「我是软件工程专业的大三学生」「读的是临床医学专业」都能识别
- 「我在学英语」「小学二年级」不会误判
- 规则可读、可测、出错能定位到正则，不需要调试提示词

### 10.7 学生档案字段

界面只展示六项，其中四项必填：

| 字段 | 必填 | 用途 |
|---|---|---|
| 昵称 `nickname` | ✅ | 称呼 |
| 学校 `school` | ✅ | **自动推出城市**，供天气与地域化建议 |
| 年级 `grade` | ✅ | 决定"现在能考"还是"毕业后再考" |
| 专业 `major` | ✅ | 证书与赛事推荐的主输入 |
| 性别 `gender` | 选填 | |
| 兴趣 `interests` | 选填 | |

服务端仍保留 `name` / `city` / `tz` / `occupation` / `age` / `career_goal` /
`preferences` / `facts` 等字段以兼容旧数据，但**不在界面展示、也不在对话里追问**。
`city` 由 `school` 自动推导（`app/data_access/schools.py`），用户无需填写。

缺必填项时，抽屉顶部显示琥珀提示条，列出还差哪几项，并说明为什么需要它们。

### 10.8 天气

`weather.today` 走 Open-Meteo（免费、无 key），流程：

```
档案 school → schools.resolve() 映射到城市 → 城市坐标 → 预报
```

三条约束：

1. **城市级精度**：Open-Meteo 地理编码不识别中国高校名，所以回复明说"杭州的天气"，
   不写"你学校的天气"。返回值里 `precision: "city"` 是硬标记。
2. **定位失败就拒绝**：学校未识别且用户未给城市时返回 `reason: no_location`，
   不默认任何地点。
3. **穿衣建议只是参考**：`clothing_hint` 是按温度分档的粗建议，最终表述由模型组织，
   同一天两次问法可能略有不同，这是可接受的。

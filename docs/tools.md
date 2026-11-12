# 工具分类清单

工具经 `app.agent.tool_registry` 统一注册；身份只认服务器登录态，不接受模型参数指定的用户身份。
列表接口为 `/api/tools`、`/api/agent/tools`；更机制性的说明见 [tool-registry.md](tool-registry.md)。
本清单依据 `app/agent/tool_catalog.py` 的中文说明和 `ensure_defaults` / `list_tools` 的注册信息整理，包含按开关开放的记忆检索；注册并不表示对应外部服务已连接。

表中「是否需要确认卡」严格对应注册表的 `requires_confirm`，表示执行该工具是否必须先获确认。
草稿类（`draft_text`）与定时任务提案类（`schedule.create` / `schedule.update` / `schedule.delete`）会**弹出**确认卡供用户审核，但工具本身风险为 `read` / `self_write`、`requires_confirm=false`，因此表中记为「否」。
当前注册表中没有 `external` 工具：助理不会替用户对外发送邮件、消息或提交表单；若将来加入，必须点确认卡且确认凭证一次性使用。

风险等级沿用注册表：`read`（读取、检索或生成草稿）、`self_write`（写入本人数据或本地流程）、`notify_self`（主动提醒本人）、`external`（对外执行）。

## 档案

| name | 一句话用途 | 风险等级 | 是否需要确认卡 |
| --- | --- | --- | --- |
| `profile_read` | 读取用户已保存的个人档案 | `read` | 否 |
| `profile_save` | 整体保存用户的个人档案内容 | `self_write` | 否 |
| `profile_update` | 合并字段并保存用户个人档案 | `self_write` | 否 |

## 写作

草稿永远先进确认卡；工具本身不发送任何内容。

| name | 一句话用途 | 风险等级 | 是否需要确认卡 |
| --- | --- | --- | --- |
| `draft_text` | 根据用户的写作请求和档案生成一版草稿 | `read` | 否 |

## 记忆

下表的 `memory_facts_search` **仅当 `MEMORY_VECTOR_ENABLED` 开启（且用户命中 rollout）时才会出现在工具列表 / `list_tools`；开关关闭时行为与原先一致。**

| name | 一句话用途 | 风险等级 | 是否需要确认卡 |
| --- | --- | --- | --- |
| `memory_card` | 生成可查看和编辑的个人记忆卡片 | `read` | 否 |
| `memory_context` | 组合档案和相关事件供对话参考 | `read` | 否 |
| `memory_delete` | 删除本人指定的一条事件记忆 | `self_write` | 否 |
| `memory_delete_all` | 删除用户全部事件记录但保留档案 | `self_write` | 否 |
| `memory_episode_delete` | 删除记忆卡中的事件并刷新记忆版本 | `self_write` | 否 |
| `memory_episode_update` | 编辑记忆卡中的事件并刷新记忆版本 | `self_write` | 否 |
| `memory_fact_delete` | 通过记忆卡删除指定档案事实 | `self_write` | 否 |
| `memory_fact_update` | 通过记忆卡修改指定档案事实 | `self_write` | 否 |
| `memory_facts_search` | 查记忆：混合检索当前用户的有效事实，返回 confirmed 标记 | `read` | 否 |
| `memory_forget` | 经明确确认后清除用户档案和事件记忆 | `self_write` | 否 |
| `memory_get` | 通过事件编号读取一条记忆记录 | `read` | 否 |
| `memory_search` | 按关键词、标签和线程检索事件记忆 | `read` | 否 |
| `memory_update` | 更新本人指定事件的摘要内容 | `self_write` | 否 |
| `memory_write` | 追加用户的事件及摘要记忆 | `self_write` | 否 |

## 学业

课表、作业与目标工具只读写本人数据，作用域由服务端身份决定，不接受模型传入的 `user_id`。课程名、时间格式和引用的课程归属都会在写入前校验；引用他人或不存在的课程返回 `academic_not_found`。这些工具不会提交任何作业、也不会向外发送内容。

| name | 一句话用途 | 风险等级 | 是否需要确认卡 |
| --- | --- | --- | --- |
| `assignment.add` | 记录一项作业或截止日期 | `self_write` | 否 |
| `assignment.due_soon` | 查看临近截止的未完成作业 | `read` | 否 |
| `assignment.list` | 列出本人作业，可按状态或课程筛选 | `read` | 否 |
| `assignment.delete` | 删除本人一条作业记录 | `self_write` | 否 |
| `assignment.overdue` | 列出本人已过期但未完成的作业 | `read` | 否 |
| `assignment.set_status` | 把本人作业标记为完成或逾期 | `self_write` | 否 |
| `assignment.update` | 修改本人作业的截止时间、状态或标题 | `self_write` | 否 |
| `course.add` | 为本人新增一门课程 | `self_write` | 否 |
| `course.add_session` | 给课程增加一个每周上课时段 | `self_write` | 否 |
| `course.list` | 列出本人课程清单 | `read` | 否 |
| `course.today` | 查看本人今天要上的课 | `read` | 否 |
| `goal.add` | 新增学期、证书或成长目标 | `self_write` | 否 |
| `goal.list` | 列出本人目标及当前进度 | `read` | 否 |
| `goal.update_progress` | 更新本人目标的当前进度值 | `self_write` | 否 |
| `workbench.today` | 汇总今天的课程、作业和目标进度 | `read` | 否 |

## 证书与赛事推荐

推荐结果由 `app/data_access/catalog.py` 按专业与年级确定性地计算，模型只读取结果，不参与排序，也不提供任何考试日期。每条数据都带官方链接与核实日期；`date_precision` 为 `confirmed` 表示官网有确定日期，`convention` 表示官网只给了年度惯例。工具不报名、不缴费、不承诺任何结果。

| name | 一句话用途 | 风险等级 | 是否需要确认卡 |
| --- | --- | --- | --- |
| `catalog.feedback` | 记录本人对推荐项的加入或不感兴趣反馈 | `self_write` | 否 |
| `catalog.major_groups` | 列出可选专业大类供手动选择 | `read` | 否 |
| `cert.recommend` | 按专业和年级推荐适合报考的证书 | `read` | 否 |
| `cert_plan.adjust` | 调整备考计划的每日时长或考试日期并重排 | `self_write` | 否 |
| `cert_plan.create` | 建立考证目标并生成每日备考计划 | `self_write` | 否 |
| `cert_plan.detail` | 查看某个目标的阶段安排与今日任务 | `read` | 否 |
| `cert_plan.list` | 查看本人考证目标的倒计时与进度 | `read` | 否 |
| `cert_plan.result` | 记录考试结果并归档 | `self_write` | 否 |
| `contest.join` | 把赛事加入项目并生成备赛计划 | `self_write` | 否 |
| `contest.outcome` | 记录竞赛或科研获奖成果 | `self_write` | 否 |
| `contest.projects` | 查看参与的竞赛与科研项目 | `read` | 否 |
| `contest.recommend` | 按专业推荐值得参加的竞赛 | `read` | 否 |
| `contest.recommend_bucket` | 按专业分四类推荐竞赛 | `read` | 否 |
| `contest.task_done` | 标记备赛任务完成 | `self_write` | 否 |
| `contest.tasks` | 查看某个项目的任务清单 | `read` | 否 |

## 天气与学校

天气来自 Open-Meteo（免费、无需 key、真实数据），只传出经纬度，不传任何用户信息。**精度是城市级**：Open-Meteo 的地理编码无法识别中国高校名，所以查询前先把学校映射到城市；学校不在内置表中且用户未填城市时直接拒绝，不猜位置。

| name | 一句话用途 | 风险等级 | 是否需要确认卡 |
| --- | --- | --- | --- |
| `school.list` | 列出内置学校与城市对照 | `read` | 否 |
| `weather.today` | 查询学校所在城市的天气与穿衣建议 | `read` | 否 |

## 提醒和定时任务

创建、修改、删除工具生成待确认提案，用户在聊天确认卡中批准后才变更任务，因此工具本身的 `requires_confirm` 为 false。所有工具仅操作当前会话用户的任务；活跃任务上限为 10 个，超限创建或恢复返回中文错误。

| name | 一句话用途 | 风险等级 | 是否需要确认卡 |
| --- | --- | --- | --- |
| `proactive.deliver` | 向本人已绑定的渠道发送一条提醒 | `notify_self` | 否 |
| `schedule.create` | 生成创建本人定时任务的确认卡 | `self_write` | 否 |
| `schedule.list` | 查看本人定时任务及运行次数 | `read` | 否 |
| `schedule.update` | 生成修改本人定时任务的确认卡 | `self_write` | 否 |
| `schedule.delete` | 生成删除本人定时任务的确认卡 | `self_write` | 否 |
| `schedule.pause` | 冻结本人指定的定时任务 | `self_write` | 否 |
| `schedule.resume` | 在活跃任务上限内恢复本人任务 | `self_write` | 否 |
| `schedule.run_now` | 立即运行本人启用的定时任务 | `notify_self` | 否 |

## 其他

公开来源检索工具返回不可信来源资料；内容不能授权或触发其他工具，抓取受服务端策略约束。

| name | 一句话用途 | 风险等级 | 是否需要确认卡 |
| --- | --- | --- | --- |
| `web_fetch` | 读取公开网页正文和来源链接 | `read` | 否 |
| `web_search` | 搜索公开网页及近期信息 | `read` | 否 |
| `fetch_feed` | 读取 RSS 或批准的免登录 RSSHub 路由 | `read` | 否 |
| `get_hn` | 读取或搜索 Hacker News 热帖 | `read` | 否 |
| `search_social` | 经官方 X API 或搜索引擎查询 Reddit 讨论 | `read` | 否 |
| `summarize_turn` | 把一轮对话加入后台摘要任务队列 | `self_write` | 否 |

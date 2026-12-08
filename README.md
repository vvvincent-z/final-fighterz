# Final Fighterz · 课程考试复习

把课程网站上的资料下载到本地，再根据讲义、assignment、例题和已有试卷，生成带来源定位的考试复习材料。也可以直接使用本地课程文件，不连接学校网站。

这是一个安装到编码助手中的 skill 项目：脚本负责下载适配、资料盘点和结构检查，助手负责阅读材料、讲解知识、推导解法与核查内容。它的工作范围是**下载课程资料和完成考试复习**。

版本发布见 [GitHub Releases](https://github.com/vvvincent-z/final-fighterz/releases)，逐版变化见[更新记录](CHANGELOG.md)。

## 安装

把仓库链接发给 Codex 或 Claude Code，直接说：

> 帮我安装 https://github.com/vvvincent-z/final-fighterz ，并输出「具体课程名字」的期末复习资料。

安装后，助手会在同一对话继续完成课程目标。网站未知时只向你要课程网站网址，由它识别 Canvas/Moodle；没有可用登录时自动打开原登录流程，由你完成学校认证。需要时再选课程或目录，已有信息直接沿用，不停在“安装完成”。

复制 GitHub 页面上的本仓库链接并克隆，进入仓库目录后，按宿主执行一条安装命令：

```bash
git clone https://github.com/vvvincent-z/final-fighterz.git
cd final-fighterz

# Codex
python scripts/install.py --agent codex

# Claude Code
python scripts/install.py --agent claude
```

安装后继续告诉助手你的课程目标即可，不需要另装一个学习 skill。项目面向 Codex 和 Claude Code 的 skill 使用方式设计；实际验证范围见下方说明，不代表所有宿主版本均已实测。

已有同名 skill 时，安装器默认拒绝覆盖。确认要更新后，使用 `--update`，旧版本会先备份到 skills 目录之外；可用 `--backup-dir` 指定备份目录，用 `--skills-dir` 指定自定义安装目录。

## 怎么使用

可以直接说：

> 帮我下载这门课的资料，准备期末复习。

> 连接我的 Canvas，下载 EIE546 课程资料，然后输出期末复习材料。

> 我已经有本地课程文件，请做知识点精讲，结合 lecture 和 assignment 例题。

> 用这门课现有资料做综合考前急救，保留英文原题，用中文解释解法。

> 按这两年的试卷逐题讲解，每题用到的知识请链接到课件具体页。

正常流程是：**下载所选课程资料 → 盘点本地材料 → 阅读、生成并核验复习文档**。说“输出复习材料”但未指定类型时，发现并核实有历年卷就自动按历年卷题型组织；没有历年卷则做综合考前急救，不再弹出类型菜单。你明确选择其他类型时会沿用你的选择。需要网页登录时，你完成登录后助手会在同一对话继续。

如果只要求下载，完成后给出本地原件位置即可；不会额外要求选择复习类型。明确要求全部课程时会逐课下载，否则只处理指定课程；有多门课且你尚未指定时，才列出实际课程表供你选择一门或全部。

| 复习类型 | 适合的要求 |
| --- | --- |
| `knowledge` 知识点精讲 | 有准备时间，系统理解概念、公式和适用条件，结合讲义与 assignment 例题 |
| `rescue` 综合考前急救 | 由助手按实际资料组合重点讲解、代表题和相关知识 |
| `custom` 自定义 | 指定章节、题目、讲解结构或练习要求 |
| `past-paper` 历年卷精讲 | 本地发现并确认有试卷后提供；以题目和解法为主，知识点回链课件 |

默认输出 Markdown，保留英文原题并给出中文题意和讲解。可以要求 Word、PDF、全英文或完整双语；可用的导出与预览能力取决于当前环境。模拟练习只在你提出要求时生成。

完成网站下载和复习后，助手会分别给出**真实课程资料文件夹**和**复习文档**的本地入口，并报告成功下载的文件数量、类型及未能获取的资料。目录索引可以作为补充，但不会替代实际下载文件或复习成品。对于宽泛的复习请求，只要现有可读资料足以制作有用内容，就会继续完成并标明覆盖边界；只有缺失内容影响了你明确要求的题目或结论、没有可用资料，或课程无法唯一确认时才会停下来问你。

每道代表题和关键解释都应有来源文件及页码、幻灯片号或文本位置。看不清的公式、题目条件和图表会先指出具体位置并向你确认；不凭空补内容。往年题出现次数只描述已提供的样本，不预测下一次考试。

## 第一次连接课程网站

本地文件可以直接开始。网站下载优先复用已有档案和登录；首次没有配置时才需要网址，平台由助手识别。没有可用认证时直接进入网页登录，不反复索要 token；Canvas token 仅作为你明确选择的替代方式。

高层 `download` 入口负责串起建档、必要登录、课程发现和下载。你已有的课程名称、全部课程要求和目标目录都会保留；登录后不会让你重新输入一遍。未指定目录时，新档案默认保存到系统实际桌面的 `FinalFighterz`，支持桌面被 OneDrive 重定向的情况；已有档案沿用原目录。指定目录时，它表示资料根目录，每门课程仍有独立子文件夹。

浏览器登录缺少依赖时，助手会根据命令返回的 `dependency_commands`，先检查可复用的宿主运行库，再补齐登录所需的 Playwright、Chromium 等必要组件，不安装全部上游依赖。PDF 提取使用的 `pypdf` 是可选依赖，也可以使用环境里已有的 PDF 读取工具；扫描件与公式仍需检查实际页面。

**CourseBridge（课程连接层）** 是本项目对课程连接能力的统一展示名，集成第三方的 `cc_session` 登录、Canvas/Moodle 客户端、课程元信息和 Moodle 结构解析，再接入指定课程下载与本地复习。底层来源与许可见[第三方声明](THIRD_PARTY_NOTICES.md)。

默认代码依赖只使用 `backend.lock.json` 锁定 revision、经归档 SHA256 校验建立的独立缓存，不自动选取用户电脑上任意版本的连接模块，也不把上游学习 skill 注册到宿主。可以使用匹配的离线 archive；`--backend-dir` 或 `EXAM_REVIEW_BACKEND` 只用于显式开发覆盖。代码版本固定不妨碍复用已有连接档案 profile 中的配置、课程元信息与登录会话；配置和元信息不迁移改写，明确发起重新登录时会更新所选 profile 的会话。没有配置时才建立本项目专用档案。

需要登录时，`download` 启动上游浏览器登录流程并返回 `awaiting_login`（底层登录状态可能为 `waiting`），由你在学校窗口完成登录；你说“已登录”后，助手执行 `backend login-check` 确认成功，再带着原来的课程和目录参数继续 `download`。等待登录不代表登录成功，也不直接照抄上游的 `login --check` 命令。网络异常或资源无权限会按实际问题处理，不反复让你登录。连接信息不写进复习文档，令牌不应放进命令参数、示例或 Git 仓库。调用关系和验证边界见[下载集成说明](docs/download-integration.md)。

助手处理缺少的必要运行环境；你只需提供缺少的网址、完成必要登录，并在需要时选择课程或目录。当前没有独立后台下载队列：下载可以在前台或宿主支持的异步执行中进行，助手会汇报实际进度，不将等待中的命令称为已完成或已转入后台。

当前接口提供 Canvas 和 Moodle 平台选择，受下载适配器实际能力、学校登录方式和课程资源权限限制：

| 平台 | 当前获取范围 | 明确边界 |
| --- | --- | --- |
| Canvas | 可访问的课程文件、module 文件引用、课程页面 HTML、assignment 描述与可发现附件 | 外部工具/链接、quiz、discussion、锁定资源及下载失败会报告缺口 |
| Moodle | 可发现的资源/文件夹、页面与 assignment HTML、支持的站内附件 | 不完整覆盖内联说明、Book 后续章节及交互/外部资源；当前始终返回 `complete=false` |

没有成功下载的内容会作为缺口保留，不能视为已完整覆盖。宽泛的复习请求会基于成功下载且可读的资料继续制作复习文档，并在文档中列明缺失的文件、录像或其他资源，不会为普通缺口反复要求你批准缩小范围。若缺口影响明确指定的内容，助手会指出具体资料后再请你决定。详细边界见[实现说明](docs/implementation.md)。

## 看一个完整示例

仓库包含四份自编的一阶 RC 电路材料：[课程讲义](examples/demo-course/lecture.md)、[assignment](examples/demo-course/assignment.md)、[2024 模拟试卷](examples/demo-course/past-paper-2024.md)和[2025 模拟试卷](examples/demo-course/past-paper-2025.md)。它们不是任何学校的真实课件或历年卷，便于不使用学校账号演示流程。

查看[综合考前急救示例](examples/expected-review.md)：英文原题、中文解法、相关知识回链和真实文件行号都放在同一份复习文档里。

在助手中可以说：

> 对本仓库 examples/demo-course 做 rescue 复习，使用本地资料，不连接课程网站。

也可以先运行脚本观察资料盘点和 agent handoff：

```bash
python skills/final-fighterz/scripts/exam_review.py inventory --course-dir examples/demo-course
python skills/final-fighterz/scripts/exam_review.py prepare --course-dir examples/demo-course --mode rescue
```

`prepare` 生成的是助手需要阅读的 manifest 和 brief，**不是最终复习成品**。助手还需要检查原文、解题、写作和验证。`check` 检查引用与结构，也不能代替内容和计算核查。

## 项目结构

```text
skills/final-fighterz/  skill 指令、参考流程与命令行工具
scripts/install.py         宿主安装入口
examples/                  自编课程材料与完整复习示例
tests/                     工具行为验证
docs/implementation.md     需求映射、阶段范围和平台限制
```

## 开发与验证

开发验收命令：

```bash
python -m unittest discover -s tests -v
```

CLI、本地材料和示例的验证不等于真实学校网站验证。目前未宣称完成真实学校账号下的 Canvas/Moodle 下载验收，也未宣称完成 Codex、Claude Code 所有安装环境的端到端测试。

本地 Windows / Python 3.14.6 已运行 95 项测试：94 项通过，1 项因符号链接权限跳过。独立代理已用四份原始示例资料生成复习文档，59 处来源引用检查通过。具体操作和未验证范围见[验收记录](docs/validation.md)。

## 第三方依赖

CourseBridge 的课程网站连接与资料下载能力基于 [jiujiastudy](https://github.com/jiujiastudy/jiujiastudy) 项目的相关模块，感谢原项目提供的基础。

本项目原创代码采用 MIT 许可，该第三方依赖保留其 **PolyForm 非商业许可**与原始版权声明。具体来源、固定版本和许可见[第三方声明](THIRD_PARTY_NOTICES.md)。

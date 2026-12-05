# 课程下载与救驾的集成边界

Final Fighterz 复用[救驾](https://github.com/jiujiastudy/jiujiastudy)已有的登录与教学平台访问能力，再接入指定课程的资料下载和本地考试复习。它没有重新实现一套学校登录系统，也不要求用户再装救驾的完整学习 skill。

## 复用什么，项目负责什么

| 能力 | 集成方式 |
| --- | --- |
| 浏览器登录与状态确认 | 复用上游 `cc_session.start_login` 和 `cc_session.check`；包装成 `backend login`、`backend login-check` |
| Canvas 访问 | 复用上游会话客户端与 Canvas token 客户端；使用选中 profile 对应学校的登录 |
| Moodle 访问 | 复用上游 `MoodleClient` 及相关会话支持 |
| 已有课程信息 | 读取现有 profile 的课程元信息，保留已有课程代码、名称与目录对应关系 |
| Moodle 课程结构 | 复用上游课程枚举和结构解析，而不是把这些能力描述成项目从零开发 |
| 指定课程与本地复习 | 本项目选择唯一课程、接入下载、记录获取覆盖与缺口，然后进入本地资料盘点和复习流程 |

项目不注册或路由到上游学习 skill，不调用完整首次使用流程，也不增加周报、deadline 或学习计划。本次集成修复聚焦代码版本与登录状态两个接缝，已有下载行为和已验证的 PDF/复习流程保持原有范围。

## 固定代码与复用 profile 分开处理

默认代码来源是 `skills/final-fighterz/backend.lock.json` 锁定的 revision。`bootstrap` 校验源码归档的 SHA256，再建立独立缓存；也支持 `bootstrap --archive PATH` 提供匹配的离线归档。默认不自动选取用户电脑上任意版本的救驾代码，避免实际加载版本偏离已核查的接口。

开发者仍可显式使用 `--backend-dir` 或 `EXAM_REVIEW_BACKEND` 指向其他代码。这个覆盖不代表该代码经过固定版本验证，不作为普通用户的默认安装步骤。

已有救驾 profile 中的配置、课程元信息和会话仍可复用，不需要因为代码缓存独立而重新登录。复用时不迁移或改写其配置与课程元信息。用户明确发起登录时，上游登录模块会更新所选 profile 的会话，因此“复用配置”不等于承诺登录过程零写入。没有可用配置时才通过本项目的 `setup --site URL` 建立专用档案。

令牌和会话不进入复习文档、命令参数、示例或仓库。Canvas token 替代路径通过 `backend token-set` 的 stdin 接收；它不适用于 Moodle。

## 登录必须完成状态闭环

在仓库目录运行时，命令入口是：

```text
python skills/final-fighterz/scripts/exam_review.py backend info
python skills/final-fighterz/scripts/exam_review.py backend login
```

`backend login` 调用上游登录流程。如果返回 `waiting`，用户需要在学校登录窗口完成登录；助手等待用户返回，不能把“窗口已打开”或进程正常返回当作认证成功，也不反复启动窗口。

用户返回后，继续：

```text
python skills/final-fighterz/scripts/exam_review.py backend login-check
python skills/final-fighterz/scripts/exam_review.py backend courses
python skills/final-fighterz/scripts/exam_review.py sync --course "COURSE"
```

只有 `login-check` 调用上游 `cc_session.check` 后确认认证成功（上游状态为 `ok`/`done`，包装结果 `authenticated=true`），才继续课程列表和同步。仍在等待或失败时，保留实际状态并说明下一步；不凭 cookie 文件存在判断登录成功。

包装器提供的动作叫 `backend login-check`，不要把上游说明中的 `login --check` 原样交给包装器执行。安装后的命令路径从 skill 实际目录解析，不要求用户回到原仓库。

如果登录报告 `dependency_commands`，助手先检查可复用的运行库，再补充 Playwright、Chromium 等必要登录依赖，不安装整个上游依赖集合。

## 下载覆盖边界

课程下载的覆盖与缺口以 `sync` 实际返回的 `complete`、`coverage`、`errors`、`warnings` 为准，结果保存在课程目录的 `.exam-review/acquisition.json`，后续复习 handoff 会携带这个状态。

Canvas 外部工具、交互内容、权限锁定或失败请求不能当作已获得资料。Moodle 当前不完整覆盖所有课程文本与活动，始终报告全课程覆盖不完整；用户可以补充资料，也可以明确选择已下载文件范围继续，助手保留这个决定和覆盖说明。

保存 HTML 不代表已获得其全部嵌入图片、链接资源或离线数学渲染依赖。本次只记录这项边界，不宣称已解决网页的完整离线图文问题。与复习相关的源内容仍需按既有规则核实；读不清时先确认，不自行补写。

## 验证能说明什么

本地模拟响应测试可以检查下载编排与错误报告。显式启用、使用真实锁定依赖的离线契约测试，可以检查项目包装器和实际上游模块之间的调用及状态约定；受控响应仍然不是真实学校 SSO。

当前没有宣称完成真实学校账号下的 Canvas/Moodle SSO、MFA 或完整课程下载实测。离线契约通过、命令帮助可运行或本地复习已验证，都不能替代校园登录验收。

上游依赖保留其 PolyForm 非商业许可及来源信息；项目的第三方声明与缓存中的 LICENSE 继续适用。

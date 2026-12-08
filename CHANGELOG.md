# 更新记录

这里按实际提交整理版本演进。前三个版本的 Git 标签与 GitHub Releases 为补记，公开发布时间以 [Releases 页面](https://github.com/vvvincent-z/final-fighterz/releases)为准。

## v0.2.2 — 一句话贯通下载与复习

- 泛化的“下载课程资料并输出复习材料”自动选择复习路径：有经核实的历年卷时按题型精讲，否则进入综合考前急救；不再重复询问复习类型。
- 对部分下载失败、超大或暂不支持的资源，资料足够时继续制作并清楚标注覆盖边界。
- 最终交付分别链接实际课程资料文件夹和复习文档；资料索引仅作补充。

## v0.2.1 — 统一课程连接层名称

- 统一使用 CourseBridge（课程连接层）作为对外名称。
- 将底层组件来源与许可集中到第三方声明，保留必要的来源、许可和兼容信息。
- 清理项目说明和 Release 文案，保持版本功能与验证边界不变。
- 连接状态输出统一使用 `reusing_coursebridge_profile` 字段。

## v0.2.0 — 网页登录优先的课程下载流程

版本提交日期：2026-12-05。对应提交：[`d614329`](https://github.com/vvvincent-z/final-fighterz/commit/d614329cf442bef2eee189818b235929b3aeecb2)。

- 新增 `download` 入口，串联学校网址、认证、课程选择和下载。
- 缺少有效认证时自动转网页登录；登录等待期间保留课程及目标目录，token 为可选替代。
- 支持指定单门或明确选择全部课程，并在指定资料根目录下按课程隔离保存。
- 修复指定下载目录后的复习来源定位；区分认证、网络和权限问题，避免反复要求登录。

## v0.1.1 — 修复 CourseBridge 集成与登录确认

版本提交日期：2026-12-05。对应提交：[`9475509`](https://github.com/vvvincent-z/final-fighterz/commit/947550977106f1d014cf8101c9431814423e7cc9)。

- 默认使用 CourseBridge 锁定的第三方依赖，停止自动加载本机任意版本的连接模块。
- 新增 `backend login-check`，核验登录状态后再读取课程。
- 新增针对真实锁定依赖的六项离线接口契约检查。
- 修复 Windows 临时目录短路径与完整路径的测试比较问题。

## v0.1.0 — 首个可安装版本

版本提交日期：2026-12-05。对应提交：[`ef0e555`](https://github.com/vvvincent-z/final-fighterz/commit/ef0e55581736c43d548e263ffa58e1fdfa9bef88)。

- 提供 Codex、Claude Code 安装入口及更新备份保护。
- 支持知识点精讲、综合急救、自定义，以及有历年卷时提供的试卷精讲。
- 建立本地资料盘点、来源索引与引用检查流程。
- 集成 Canvas/Moodle 下载适配，提供自编课程与复习示例。

## 验证边界

离线回归、依赖接口检查和 CI 结果见[验收记录](docs/validation.md)。真实学校 SSO/MFA 尚未端到端实测；当前未提供独立后台下载队列。CourseBridge 使用的第三方依赖保留其非商业许可，详见[第三方声明](THIRD_PARTY_NOTICES.md)。

# 海岸石礁掉头与跨会话启动验收（2026-12-09）

## 掉头根因及修复

截图中的“石礁掉头未通过岸线核验”来自自动化任务的复核分支，不能据此归因为游戏角色动画或游戏碰撞体损坏。代码存在三个相互叠加的问题：掉头后的单帧画面尚未稳定就被判失败；灰沙进入石礁颜色候选后，候选朝向在实际探路前就被排除；压俯角和残余转镜使窄条相位相关失去置信度，原逻辑缺少其他前进证据。

`_coastal_fishing_engine.py` 的修改限定于石礁掉头：

- 在暂停感知的有界循环内要求连续两帧满足原有岸线安全阈值，最多两次小幅修正。
- 灰色候选仅在安全岸线上进行短距离受控探路，探路后的画面重新核验。
- 相位相关置信度不足时复用既有 ORB 岸景匹配；使用实际纵向位移，避免把横滑加转镜误判为前进。
- 验证通过后才提交海侧与掉头计数；失败时先撤销已发送转镜，再进入有限的常规兜底。
- 石礁恢复过程不触发地图返海；停止、取消、真正受阻仍会释放输入并退出。

参考项目 MaaPetit 的海岸实现中也有“失败撤销转镜，再交常规掉头”的处理。此处保留本项目三模式输入路由，未复制其桌面输入实现。

## 三种模式的实机证据

每次均要求实际识别石礁、从左侧海面转为右侧海面，并在复核通过后继续行走八秒。纵向位移来自连续画面特征匹配，是图像空间证据，不代表游戏世界距离。

| 模式 | 捕获 / 输入 | 后续匹配 | 累计纵向位移 | 结果 |
| --- | --- | ---: | ---: | --- |
| 宿主控 ChildSession | 子会话代理 | 5 | 20.13 px | 通过 |
| ChildSession 内部 | WGC / PynputInteraction | 8 | 95.63 px | 通过 |
| 普通桌面后台 | WGC / PPInteraction | 9 | 63.12 px | 通过 |

运行期证据位于以下忽略目录，不纳入版本控制：

- 宿主控：`logs/mcp/8aa26d26eda74bd290fe7f93bdc5f4c6/evidence.json`
- 内部：`logs/mode-validation/internal/logs/mcp/2e4da24056084811931b8a0c122df65d/evidence.json`
- 桌面：`logs/mode-validation/desktop/logs/mcp/17325ff81ece4d4fb38fd10fa91de8ac/evidence.json`
- 桌面失焦释放与恢复：`logs/mode-validation/desktop/logs/mcp/28faa62a98f74bc7add12ad11c24cc5b/evidence.json`

桌面模式另验证了游戏完全遮挡后的新鲜 WGC 抓图，以及失焦释放按键、重新聚焦恢复长按；暂停时间从任务活动计时中排除。三种掉头验证均在结束后释放输入。上述结果覆盖本次石礁现场，不构成所有海岸地形或所有任务的全量实机验收。

## Google Play 跨会话启动

现场观察到桌面游戏关闭后，Google Play 的用户后端 `Service.exe` 仍然存活；切到子会话启动出现 SE102。关闭报错窗口和隐藏窗口不会结束该后端。清理确认闲置的桌面后端后，相同子会话启动流程成功进入大世界；系统级 `GooglePlayGamesServices.exe` 保持运行。

新增 `src/core/google_play_sessions.py`，由 `LauncherTask` 在 Google Play 协议唤起前调用。通过 Windows 协议注册动态确定产品目录，并同时限定用户、会话及路径；不会按通用文件名批量终止进程。当前目标会话、其他用户、其他产品目录和会话零的系统服务不参与清理。初版发现另一会话仍有该用户的游戏或 Google Play 虚拟机时，在任何终止动作前停止启动并提示正常退出；虚拟机误判的后续修复见下方复验记录。

实机重新打开 Google Play 时确认首页也会启动虚拟机。新代码已在 GUI 启动入口验证了忙碌保护：输出“会话 1 仍有游戏或虚拟机运行”，并保持原后端运行。正常退出该桌面 Google Play 后，新进程中的启动任务已重新拉起子会话游戏，未出现 SE102。闲置后端自动清理的过滤、退出等待、权限与超时分支由隔离回归覆盖；本轮最终重试时桌面后端已自然退出，未将该次重试记为自动清理命中。

重启后最终核验：`logs/mcp/bf2df120d61f4e089c529fefa2e59190/evidence.json` 及同目录 `restored-world.png`。确认大世界 HUD、新版启动模块已加载、宿主控 ChildSession 正常且未暂停；用户后端只在目标子会话，系统服务仍存活。MCP 保持开启，临时验收控制器已退出。

## 离线检查

实际执行：

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m compileall -q src tests start_mcp.py main.py main_debug.py
.\.venv\Scripts\python.exe -m ruff check src tests start_mcp.py main.py main_debug.py
```

结果：295 项测试通过，2 项既有 Qt 废弃警告；compileall 通过。全仓 Ruff 仍有 343 项既有告警，与修改前基线相比无新增；新增会话模块及其测试、启动编排测试的定向 Ruff 通过。没有新增依赖、修改锁文件或执行提交、推送。

## 宿主直接启动修复复验

初版将 `crosvm.exe` 一律视为忙碌条件，但 Google Play 首页也会启动这些虚拟机。现场宿主无 `PetitPlanet.exe`，只有用户后端及虚拟机，仍被“游戏或虚拟机运行”错误拦截，清理逻辑因而没有执行。隔离复现同样确认了后端未收到终止请求。

修复将阻断条件收窄为其他会话真实存在的《星布谷地》进程。没有该游戏时，继续按用户、会话、协议注册安装目录限定范围，清理后端及其虚拟机子进程，并等待全部退出。新增回归覆盖首页虚拟机清理、子进程退出超时，以及检查间隙出现真实游戏时停止迁移。

2026-12-09 19:32–19:35（北京时间）重启 GUI 加载修复后，通过宿主任务详情的实际“运行任务”按钮验收：

- 日志确认清理了 1 个宿主 Google Play 用户后端；旧后端和全部 11 个旧虚拟机 PID 均已退出，宿主不再有对应后端或虚拟机。
- 子会话启动器出现并识别、点击“开始游戏”；游戏成功绑定，随后自动进入大世界，1920×1080 截图可见完整 HUD。
- 状态探针确认宿主控 ChildSession、窗口存在、捕获已连接、执行器未暂停。新游戏、Google Play 用户后端与虚拟机均在目标子会话。
- 系统级 `GooglePlayGamesServices.exe` 保持运行。宿主前台采样为 QQ / ChatGPT，未观察到游戏抢焦；这些离散采样不代表连续焦点监控。

证据：`logs/google-play-session-fix-acceptance.json`、`logs/mcp/3787645270164bcc83c12f937d65b4ba/` 以及 `logs/mcp/observations/dcfe46781e04461594515efdabb33675.png`（均为忽略的运行产物）。GUI 和子会话游戏保持运行，MCP 设置沿用原有配置。

实际执行：

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_google_play_sessions.py tests/test_launcher_task.py
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m ruff check src tests start_mcp.py main.py main_debug.py
.\.venv\Scripts\python.exe -m compileall -q src tests start_mcp.py main.py main_debug.py
git diff --check
```

结果：相关测试 60 passed；全量 313 passed，2 项既有 Qt 废弃警告；全仓 Ruff、compileall 与差异检查均通过。本次实机覆盖宿主控 ChildSession；另外两种模式的启动编排与进程过滤由离线回归覆盖，未重复全流程实机验收。

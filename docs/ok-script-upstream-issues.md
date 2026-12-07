# ok-script 上游框架问题分析与改进建议

本文档记录在 `ok-pp` 开发与实机验证期间定位到的 `ok-script`（基线版本 `3.0.18`）框架级问题、根因分析、上游改进建议，以及 `ok-pp` 当前在自身代码内落地的运行期兼容补丁清单。

> **维护约定**：当上游 `ok-script` 合入对应修复且 `ok-pp` 升级框架版本后，可根据下表逐项验证并移除 `src/core/ok_compat.py` 与 `src/core/startup_guard.py` 中对应的兜底逻辑。

---

## 一、已实证的上游框架问题清单

| 编号 | 模块 | 现象摘要 | `ok-pp` 兜底模块 | 建议上游优先级 |
| --- | --- | --- | --- | --- |
| U1 | `ok/ui/qt/MainWindow.py` | 弹出外部窗口、启动置前或双击托盘时，最大化主窗口被强制取消最大化并缩至最小尺寸（如 `600×450`） | `src/core/ok_compat.py` (`_patch_main_window_geometry`) | P1 |
| U2 | `ok/ui/qt/kit/options.py` / `popover.py` / `shell/connection.py` | 切换截图方式（如 `WGC → ChildSession → WGC`）或窗口较矮时，`ConnectionPopover` 选项卡片被垂直压扁 | `src/core/ok_compat.py` (`_patch_connection_popover_layout`) | P1 |
| U3 | `ok/child_session/host.py` / `child_session_tab.py` | 开启子会话时，宿主桌面弹出 Clash Verge 等代理/托盘自启软件；守护异常会卡死启动状态 | `src/core/startup_guard.py` + `src/core/ok_compat.py` | P1 |
| U4 | `ok/device/capture_methods/child_session.py` / `shell/run_bar.py` | 选中 `ChildSession` 且代理未连接时，`RunBar` 每秒在 Qt 主线程触发 ~2 秒同步 TCP 阻塞，导致 GUI 严重卡顿 | `src/core/ok_compat.py` (`_patch_child_session_window_nonblocking`) | P0 |

---

## 二、逐项问题根因与上游修复建议

### U1：主窗口最大化状态丢失并塌缩至最小尺寸

#### 现象与复现
1. 配置 `width=1200, height=800, min_width=600, min_height=450`，将主窗口最大化并重启应用；
2. 应用启动完成触发 `bring_to_front()`，或外部窗口弹出/双击托盘图标恢复窗口后，主窗口退出最大化并直接缩成 `600×450`（小于默认 `1200×800`）。

#### 源码定位与根因
- `ok/ui/qt/MainWindow.py`：
  1. `set_window_size()` 在 `window_maximized=True` 时跳过了 `self.setGeometry(...)`，直接调用 `self.setWindowState(Qt.WindowMaximized)`，导致窗口的 normal geometry 退化为 `min_width × min_height`；
  2. `bring_to_front()` 在 Windows 下无条件调用 `win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)`，在 Win32 中对已最大化窗口执行 `SW_RESTORE` 会强制取消最大化并缩回退化后的 normal geometry；
  3. `on_tray_icon_activated()` 双击托盘同样无条件调用 `self.showNormal()`；
  4. `_post_geometry_update()` 通过后台线程 `self.handler.post(...)` 跨线程调用 `update_ok_config()` 读取 Qt 窗口 `isMaximized()` 与 `geometry()`，且未跳过最小化状态。

#### 上游修复建议
1. `set_window_size()` 无论是否以最大化启动，都应先使用合理非最大化尺寸调用 `self.setGeometry(...)` 建立正常几何，再应用 `Qt.WindowMaximized`；
2. `bring_to_front()` 仅在 `win32gui.IsIconic(hwnd)` 为真时调用 `SW_RESTORE`，对已最大化窗口保持最大化态仅执行置前激活；
3. `on_tray_icon_activated()` 双击托盘时按窗口最大化状态或已保存的 `window_maximized` 决定调用 `showMaximized()` 或 `showNormal()`；
4. 将几何配置防抖保存改为 Qt 主线程单次 `QTimer`，并在 `not isVisible() or isMinimized()` 时忽略保存。

---

### U2：切换截图方式后 `ConnectionPopover` 选项卡片被垂直压扁

#### 现象与复现
1. 打开顶栏游戏窗口 `ConnectionPopover`；
2. 从 `WGC` 切换到 `ChildSession`（交互列表从 3 项缩减为 1 项），再切回 `WGC`（动态新建 2 张 `OptionCard`）；
3. 列表整体被压扁，多张两行卡片的标题与描述标签高度被压至 `5~6px`，文字重叠截断；在较矮主窗口（如 `600×450`）下也会发生卡片被硬裁剪压扁。

#### 源码定位与根因
- `ok/ui/qt/kit/options.py`：`OptionGroup.set_options()` 向已可见布局动态添加新 `OptionCard` 时未显式 `card.show()`，也未对布局调用 `invalidate()` / `activate()`；且在 Qt 6 中，当窗口固定宽度不变（从矮态 `ChildSession` 1 张卡切到 `WGC` 3 张卡）时，父布局内的 `QWidgetItemV2` 会持续命中同宽的陈旧 `heightForWidth` 缓存，导致即使 `OptionGroup` 自身高度已变大仍被压成十余像素细线；
- `ok/ui/qt/kit/popover.py`：`Popover.reposition()` 同步测高时读到的是上一拍旧缓存高度（且对超过 `window.height() - 16` 的内容直接硬截断而无滚动容器）；
- `ok/ui/qt/shell/connection.py`：`_refresh_device_state()` 仅同步调一次 `reposition()`，未在下一事件循环 tick 复测，导致新卡片随后显示时只能塞进偏小的固定弹窗高度。

#### 上游修复建议
1. `OptionCard.set_text()` 更新文本/可见性后调用 `updateGeometry()` 并刷新父布局项；
2. `OptionGroup.set_options()` 对新增卡片立即调用 `card.show()`、设置垂直最小策略 `QSizePolicy.Policy.Minimum`、刷新布局缓存并重建父布局对应的 `QWidgetItemV2` 以清除 Qt 6 陈旧 `heightForWidth` 缓存；
3. `Popover.reposition()` 测高前先同步滚动内容高度、刷新滚动区布局项并执行 `layout.invalidate()` / `layout.activate()`；
4. `ConnectionPopover` 将截图与交互选项区域放入自适应 `QScrollArea`（内容未超限时自然展开无滚动条，窗口较矮时平滑滚动且同步内部容器 `minimumHeight` 防压扁），并在可见刷新时补 `QTimer.singleShot(0, self, self.reposition)`。

---

### U3：开启子会话时宿主桌面弹出第三方自启软件（如 Clash Verge）

#### 现象与复现
在开启子会话登录时，即便 `ok-script` 自带 `StartupAppsLogonGuard`，宿主桌面仍会弹出 Clash Verge、小飞机等代理或托盘工具窗口。

#### 源码定位与根因
- `ok/child_session/host.py` 中的 `StartupAppsLogonGuard` 存在四处局限：
  1. 仅写入 `HKCU/HKLM` 的 `Policies\Explorer\Disable*Run`，**未覆盖** Startup 目录（`Explorer\StartupApproved\StartupFolder`）；
  2. **未覆盖** Windows Task Scheduler 中归属当前用户的第三方 `LogonTrigger` / `SessionStateChangeTrigger` 计划任务（多数现代代理软件采用计划任务实现提权/免 UAC 登录自启；子会话登录触发单实例新进程后，通过本地 IPC 将已运行的宿主实例窗口激活弹出）；
  3. 默认仅维持 `15s`，而 Windows Explorer 在子会话登录后最长约 2 分钟内仍会延迟触发自启程序；
  4. 仅用内存列表与 `atexit` 恢复，缺少注册表持久化备份，进程异常退出后会永久留下禁用策略；
- `ok/ui/qt/child_session/child_session_tab.py`：`start_session()` 在设置 `self._starting = True` 后直接实例化 `host.StartupAppsLogonGuard()` 且未包异常保护，一旦守护初始化抛错（如注册表权限或句柄问题），不会执行 `connect_session()` 且界面永久卡在「启动中」。

#### 上游修复建议（参考 `ok-manager`）
1. 扩展 `StartupAppsLogonGuard` 覆盖 Run 策略、Startup 目录 `StartupApproved`（12 字节 `REG_BINARY`，首位 `0x03` + UTC FILETIME，跳过已禁用项与代理自身快捷方式）以及当前用户第三方登录计划任务（解析任务 XML 排除 `\Microsoft\` / `\Windows\` / `SYSTEM` 与框架自身任务）；
2. 将默认守护时长提高至 `180s`（并在断开/停止/退出时提前释放）；
3. 修改目标项前先落盘注册表备份，启动与新建前执行 `restore_pending_startup_guard()` 崩溃自愈，恢复前校验当前值是否仍等于 `Applied` 以避免覆盖用户手动修改；
4. 所有 `winreg` 句柄统一使用 `with winreg.OpenKey(...)` 上下文管理器（注意 `winreg.PyHKEY` 只有大写 `.Close()`，没有小写 `.close()`），`CoInitialize()` 容错 `RPC_E_CHANGED_MODE`；
5. 在 `ChildSessionTab.start_session()` 中对自启守护做降级容错隔离，绝不因守护失败阻断子会话启动。

---

### U4：选中 `ChildSession` 且代理未连接时 GUI 严重卡顿

#### 现象与复现
将截图方式切换为 `ChildSession` 后，在子会话尚未启动或已停止期间，整个 `ok-pp` 主窗口频繁卡死（每次停顿约 2 秒，点击侧边栏或按钮响应极慢）。

#### 源码定位与根因
- `ok/ui/qt/shell/run_bar.py`：`RunBar` 的 1 秒定时器在 Qt `MainThread` 调用 `compute_run_state()` → `executor.connected()` → `ChildSessionWindow.exists` → `ChildSessionWindow.info()`；
- `ok/device/capture_methods/child_session.py`：`ChildSessionWindow.info()` 在持有 `self._lock` 的情况下同步执行 `self.client.call('window_info')`；
- 当子会话代理未运行或已断开时，Windows loopback TCP `connect()` 每次需要等待约 2 秒才返回 `[WinError 10061]`；主线程每 1 秒就会被同步阻塞 ~2 秒，且后台线程持锁执行 `window_info` 时同样会把读取缓存的主线程卡在 `self._lock` 上；
- 此外，`ChildSessionTab._update_audio()` 每 700ms 在主线程调用 `AudioUtilities.GetAllSessions()` 枚举全系统音频会话，即使子会话未连接且已经非静音仍在重复执行 COM 枚举。

#### 上游修复建议
1. 将 `ChildSessionWindow.info()` 中的网络调用移出 `self._lock` 临界区，仅读写缓存字段时短暂持锁；
2. 当 `refresh=False` 且调用方位于主线程时，绝不发起同步 TCP 请求，而是立即返回当前缓存并在过期且非冷却态时触发去重守护线程异步探测；
3. 为连接失败增加短周期退避冷却（例如 `2.5s`），在 `stop()` 与子会话断开回调中立即清空缓存；
4. 在 `ChildSessionTab._update_audio()` 中缓存上次期望静音态，未连接且已非静音时跳过重复的音频会话 COM 枚举。

---

## 三、借鉴 `ok-manager` 的其他子会话架构加固建议

除上述 4 个直接影响用户体验的 Bug 外，对照 `ok-manager` 的子会话工程实践，以下能力也值得在后续向上游 `ok-script` 提议（其中第 1、2 项已在 `ok-pp` 兼容补丁中顺带落地）：

1. **RDP 硬件 GPU 加速策略（`ok-pp` 已在补丁中落地）**：
   - 在 `win_api.enable(True)` 成功时尽力写入 `HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Terminal Services\bEnumerateHWBeforeSW = 1`（`REG_DWORD`），让子会话内 3D 游戏优先走物理 GPU 而非软件渲染。
2. **RDP ActiveX 控件残留握手态自动重建（`ok-pp` 已在补丁中落地）**：
   - 在 `RdpView.connect_session()` 前检测 `Connected == 2`（上一次异常断开残留的握手态）或首次 `Connect()` 抛 COM 异常时，销毁旧 `AtlAxWin` 控件并自动重建重试一次，避免必须重启整个应用才能重连子会话。
3. **子会话 Agent 令牌用户 SID 校验（建议上游 `ok/child_session/launcher.py` 补齐）**：
   - 提权拉起子会话 Agent 时，对通过 `WTSQueryUserToken` / 进程句柄获取的令牌做 `IsUserAccountSid` 校验，明确拒绝 `SYSTEM`（`S-1-5-18`）等系统账户 SID，避免 Agent 误跑在错误桌面上下文中。
4. **子会话内防锁屏与防息屏保活（建议上游 `ok/child_session/agent.py` 补齐）**：
   - 在子会话 Agent 生命周期内定期调用 `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)`，防止长时间挂机期间子会话进入锁屏或黑屏状态导致 WGC 截帧停止。
5. **子会话进程树托管与无害进程过滤（建议上游按需评估）**：
   - 使用 Windows `JobObject`（`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`）托管子会话拉起的辅助进程，防止异常退出后遗留孤儿进程；统计子会话残余进程时忽略输入法（如 `ctfmon.exe`、`TextInputHost.exe`）等系统常驻进程。

---

## 四、后续向上游提 PR 的建议拆包与规范

若后续计划将上述修复贡献回 `ok-script` 上游，建议按独立主题拆分为 4 个小而专注的 PR（遵循上游全英文 commit / PR 描述与最小变更面原则）：

1. **PR 1（Window Geometry）**：修复 `MainWindow` 最大化几何初始化、`SW_RESTORE` 误取消最大化、双击托盘恢复与主线程 `QTimer` 防抖写配置；
2. **PR 2（ConnectionPopover Layout）**：修复 `OptionGroup` 动态卡片可见性/布局失效与 `ConnectionPopover` 矮窗口滚动；
3. **PR 3（ChildSession Non-blocking Status）**：修复 `ChildSessionWindow.info()` 主线程非阻塞探测、锁外网络调用、失败退避与 `ChildSessionTab` 音频轮询去重；
4. **PR 4（ChildSession Startup Guard & Stability）**：增强 `StartupAppsLogonGuard`（Startup 文件夹、当前用户登录计划任务、注册表持久化崩溃恢复、3 分钟时长与容错）、RDP 硬件 GPU 策略及 `RdpView` 自动重建。

每个 PR 配套零真实副作用的单元测试（内存注册表桩、离屏 Qt 窗口测试与慢速失败 TCP 桩），并确保全部使用 `with winreg.OpenKey(...)` 避免 `winreg.PyHKEY.close()` 兼容坑。

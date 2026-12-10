# 摄像头手势鼠标

用普通摄像头移动、点击、拖动、滚动和缩放。Windows · CPU运行 · 无需GPU。

MediaPipe提取手部关键点，本项目的轻量分类器识别手形，状态机将连续动作转为鼠标事件。已包含点击防飘、小窗置顶和速度调节；没有重新训练MediaPipe，尚未完成跨用户、跨设备的独立泛化测试。

## 1 · 安装

准备带Tk的 **Windows 64位 Python 3.13**。下载本仓库（绿色 **Code → Download ZIP**，解压），双击 `install.cmd` 即可安装。

也可以完全使用命令行。在 PowerShell 中运行（第一行需要安装Git）：

```powershell
git clone https://github.com/tofeeqaroos76-coder/gesture-mouse.git
cd gesture-mouse
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools\download_landmarker.py
```

下载ZIP的用户只需进入解压目录，从 `py -3.13 ...` 开始。安装需要访问PyPI及Google官方模型地址；下载器会校验模型哈希。**不需要激活虚拟环境，不需要PyTorch。**

## 2 · 日常使用：启动真实鼠标

**安装完成后，平时只需双击 `start_control.cmd`。** 不必先运行预览，也不必运行自动测试。

如果使用命令行，在项目目录打开PowerShell，运行下面这一条即可。它与双击启动是同一种用法，二选一：

```powershell
.\.venv\Scripts\python.exe main.py --mode control
```

摄像头就绪 **2秒后自动控制真实鼠标**。首次使用建议在空白页面和测试文件上试用；窗口内可以暂停或退出。

切换摄像头可在命令末尾加 `--camera 1`。不要同时打开多个程序实例。

<details>
<summary>可选：只想试手势，不想控制电脑？展开查看预览模式</summary>

双击 `start_preview.cmd`，或在项目目录运行：

```powershell
.\.venv\Scripts\python.exe main.py --mode preview
```

预览也会打开摄像头，但只操作程序里的虚拟示例，**不会移动或点击真实鼠标**。

`preview` 与 `control` 是同一个 `main.py` 的两种模式，不是两套程序，也不是必须依次完成的步骤。试完预览，先退出它，再启动真实控制。

</details>

## 3 · 手势

下图为操作示意，不是模型输出截图。初次入镜先分开食指和拇指。

| 示意 | 功能与操作 |
|:---:|---|
| <img src="docs/images/move.svg" width="160" alt="自然张手平移" /> | **移动**：自然未捏合状态移动手，建议采用视频示例中的“C”形手势，便于与“点击”动作过渡 |
| <img src="docs/images/click.svg" width="160" alt="拇指食指捏合后松开" /> | **单击**：拇指、食指捏一下再松开 |
| <img src="docs/images/double-click.svg" width="160" alt="捏合松开两次" /> | **双击**：快速捏合、松开两次，由Windows按时间与位置判断 |
| <img src="docs/images/drag.svg" width="160" alt="保持捏合并移动" /> | **拖动／框选**：捏住后移动，松开放下 |
| <img src="docs/images/scroll.svg" width="160" alt="拇指向上或向下" /> | **滚动**：拇指向上／向下，保持姿势持续滚动 |
| <img src="docs/images/right-click.svg" width="160" alt="食指中指比V" /> | **右键**：比V后恢复自然姿态；保持V并移动可右拖 |
| <img src="docs/images/zoom.svg" width="160" alt="双手捏合并拉开或靠近" /> | **缩放**：双手先分开指尖，再同时捏合；拉开／靠近双手，松开任一手结束 |

小窗保持置顶但可拖动，旋钮调节指针移动速度。丢手、暂停和正常退出会释放本程序持有的按键；强制结束进程或系统卡死不在此保证内。

## 4 · 开发者说明（日常使用可跳过）

下面供阅读、修改代码的人查看。**自动测试是检查代码的，不是用摄像头试手势；使用手势鼠标前不需要执行。**

```text
main.py       统一命令行入口
app/          手势识别、状态机、窗口、鼠标输出及六份分类器权重
tests/        自动回归测试（无真实鼠标输入）
tools/        官方模型下载器、测试入口
docs/         模型说明、验证说明、更新记录、手势示意图
research/     训练代码与聚合记录，日常运行无需查看
```

处理链路：`摄像头 → MediaPipe关键点 → 学习分类器／几何特征 → 状态机 → Windows鼠标输出`。

读代码可从 `app/app.py` 开始；点击状态在 `app/core.py`，手势协调在 `app/v29_engine.py`，系统输出与点击防飘在 `app/native_control.py`。

### 自动测试：一条命令运行全部检查

修改代码后，可在项目目录运行：

```powershell
.\.venv\Scripts\python.exe tools\run_tests.py
```

也可双击 `run_tests.cmd`，两者执行的是**同一套测试**，任选一种，不用重复运行。

`tests/` 中按点击、拖动、滚动、窗口等功能拆分测试文件，方便定位问题；`tools/run_tests.py` 会统一运行它们，**不用逐个打开或执行**。测试使用合成输入和假鼠标，部分测试短暂创建透明窗口，不开摄像头、不发送真实鼠标操作。软件测试通过不等于现场手势识别准确率。

[模型说明](docs/MODELS.md) · [验证范围](docs/VALIDATION.md) · [更新记录](docs/CHANGELOG.md) · [训练记录](research/training/README.md) · [技术来源](docs/THIRD_PARTY.md)

课程报告由作者单独提交，不放在当前仓库中。原始个人录像、骨架数据不公开，不能仅凭本仓库重现全部训练。数值诊断保存在本地，不上传；仅明确开启采集保存选项时保存画面。第三方数据和模型遵循各自条款。

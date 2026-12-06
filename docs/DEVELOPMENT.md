# Parchment 开发指南

[使用手册](../README.md) · [版本下载](https://github.com/tuitui0415/parchment/releases) · [Windows 与 Mac 协作](#windows-与-mac-协作)

## 本地启动

桌面界面使用 Python 3.12 和 PySide6。Godot 4.7 负责画面渲染和 GDScript 演出。Mac 上可将 Godot 放在 `/Applications/Godot.app`，也可以让 `godot` 位于 `PATH`。Windows 便携构建把引擎放在 `engine/Godot.exe`。

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r desktop/requirements.txt
python desktop/run_parchment.py
```

Windows 的完整启动步骤见 [在 Windows 运行源码](#在-windows-运行源码)。

进入编辑器后，从「文件 → 打开四面舞台示例」体验构图，或者新建一份用于开发的作品。用 `--project /路径/project.parchment` 直接打开作品。用 `--play --project /路径/project.parchment` 从玩家入口启动。使用 `--settings-dir` 可以隔离编辑器窗口配置和恢复草稿。

## Windows 与 Mac 协作

仓库拥有者先邀请协作者。Windows 开发者从 `main` 拉取源码，在自己的分支上修改、验证并提交 Pull Request。仓库拥有者合并后，Mac 再拉取 `main` 验收。

### 邀请协作者

1. 向对方要 GitHub 用户名。在 Parchment 仓库打开 **Settings**，在左侧 **Access** 下选择 **Collaborators**。
2. 点击 **Add people**，搜索该用户名，选中正确账号并发出邀请。
3. 对方用接受邀请的账号登录 GitHub，打开仓库首页确认可以访问。接受邀请后，可以克隆仓库并推送自己的开发分支。[GitHub 协作者邀请说明](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/repository-access-and-collaboration/inviting-collaborators-to-a-personal-repository)

### 在 Windows 运行源码

准备 Git 和 Python 3.12，然后打开 PowerShell。私有仓库需要先让本机 Git 使用已获授权的 GitHub 账号。如果使用 GitHub CLI，可以运行以下两条命令完成登录与 Git 凭据配置。[GitHub CLI 登录说明](https://docs.github.com/en/github-cli/github-cli/authenticating-with-github-cli)

```powershell
gh auth login --hostname github.com --git-protocol https --web
gh auth setup-git --hostname github.com
```

克隆仓库并安装 Python 依赖。

```powershell
git clone https://github.com/tuitui0415/parchment.git
cd parchment
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r desktop/requirements.txt
```

在源码仓库根目录创建 `engine` 文件夹，从解压好的 Windows 便携版复制 `engine\Godot.exe` 到源码仓库的同名位置。然后在仓库根目录启动编辑器，从「文件 → 打开四面舞台示例」检查预览。[Windows 便携版下载](https://github.com/tuitui0415/parchment/releases)

```powershell
.\.venv\Scripts\python.exe desktop/run_parchment.py
```

### 提交 Windows 上的改动

开始修改前，从最新的 `main` 创建工作分支。

```powershell
git switch main
git pull --ff-only origin main
git switch -c fix/windows-preview
```

修改后重启源码编辑器，按实际操作检查问题是否解决。可以用 `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` 运行回归测试。首次提交时，若 Git 提示缺少身份，用 `git config user.name "你的名字"` 和 `git config user.email "你的提交邮箱"` 为当前仓库配置提交身份。以下以修改 `preview.py` 为例，暂存时替换为本次实际改动的文件。

```powershell
git status --short
git add -- desktop/parchment/preview.py
git diff --cached
git commit -m "Fix Windows preview"
git push -u origin fix/windows-preview
```

在 GitHub 创建 Pull Request，目标分支选 `main`，来源选你的工作分支。说明改了什么、从哪里进入验证、Windows 上检查了哪些步骤。仓库拥有者审阅后合并。

### 在 Mac 同步并验收

Pull Request 合并后，在 Mac 的本地 Parchment 源码仓库目录运行以下命令。若有正在编辑的文件，先把自己的改动保存在工作分支。若 Git 提示登录，也可用上文的 GitHub CLI 命令完成认证。

```sh
git switch main
git pull --ff-only origin main
```

首次从这个目录运行时，用 `python3.12 -m venv .venv` 建立环境。首次安装或依赖文件更新时运行下面的安装命令。之后从更新后的源码启动。

```sh
.venv/bin/python -m pip install -r desktop/requirements.txt
.venv/bin/python desktop/run_parchment.py
```

从源码验收通过后，可重新打包并替换「应用程序」中的 `parchment.app`。[Mac 打包步骤](#构建-macos-应用)

编辑器源码通过这套 Git 流程协作。作品里的剧情、图片、配音和演出脚本按完整作品目录交接，让对方打开其中的 `project.parchment`。

## 目录结构

| 位置 | 职责 |
| --- | --- |
| [desktop/run_parchment.py](../desktop/run_parchment.py) | 桌面入口、首页和独立玩家入口 |
| [desktop/parchment/](../desktop/parchment/) | Qt 工作区、作品文档、素材库、模板编辑、Flow 编辑、预览和玩家会话 |
| [desktop/parchment/godot/](../desktop/parchment/godot/) | 实时画布、四面舞台、动画、预览输入及作品脚本挂载 |
| [game/hermann_studio/](../game/hermann_studio/) | 工程校验、UI 模板编译、舞台演出状态、稳定步骤 ID、Flow 和脚本导出 |
| [game/assets/parchment/](../game/assets/parchment/) | 随编辑器分发的字体和示例占位素材 |
| [godot_vn/examples/status_rule.gd](../godot_vn/examples/status_rule.gd) | 舞台预览复用的装饰条脚本 |
| [examples/parchment/](../examples/parchment/) | 可直接打开的四面舞台示例 |
| [tests/](../tests/) | 工程、模板、Flow、互动和 Godot 集成检查 |
| [desktop/third_party/](../desktop/third_party/) | 随运行环境分发的第三方声明 |

作品工程使用独立目录。`project.parchment` 保存结构、步骤、模板、素材引用和 Flow，`assets/` 保存图片、声音与字体，`scripts/` 保存作品脚本，`sources/` 保存原稿，`exports/` 保存导出产物。开发时可用示例和临时作品复现问题，实际作品、玩家资料和构建产物各自管理。

## 编辑、预览与试玩的数据流

1. **编辑与保存。** `MainWindow` 组织故事结构、预览、检查器和素材库。作品修改回到 `Document`，由它维护撤销、重做、缓存和保存状态。`hs_core` 校验工程结构并保留旧数据兼容。保存前会检查磁盘版本，避免覆盖外部修改。
2. **模板与继承。** `hs_templates.CompileCache` 将共享模板及本步允许覆盖的值编译进节点，`hs_scene.StateCache` 计算各步的最终画面状态。阅读按钮属于 UI 模板组件，由 `GameSession` 补上该玩家的已读快进和自动状态。改布局或默认样式时从模板入手。
3. **画面预览。** `Playback` 把场景、文字、素材、效果和按钮写入临时目录的 `preview.json`。`LivePreview` 通过 `editor_control.json` 传递暂停、时间、尺寸和输入。Godot 生成预览帧并用 `editor_frame.json` 报告帧信息。播放器命令经 `command.json` 返回，由 Python 决定推进与功能页切换。
4. **Flow 与存档。** `hs_flow` 管理分组、入口、出口和连线。`RouteDocument` 按实际经过的步骤计算继承，供 `GameSession` 播放。`GameState` 保存稳定的步骤 ID、路线及玩家设置。玩家资料位于系统应用数据目录，模板「测试交互」使用临时存档。

### 按需求找文件

| 修改内容 | 入口 |
| --- | --- |
| 故事结构、快捷键、窗口 | [window.py](../desktop/parchment/window.py)、[story_groups.py](../desktop/parchment/story_groups.py) |
| 步骤内容、导入与保存 | [inspector.py](../desktop/parchment/inspector.py)、[library.py](../desktop/parchment/library.py)、[document.py](../desktop/parchment/document.py) |
| 模板、组件与按钮 | [templates.py](../desktop/parchment/templates.py)、[hs_templates.py](../game/hermann_studio/hs_templates.py)、[game_pages.py](../desktop/parchment/game_pages.py) |
| 构图、转场、预览与声音 | [preview.py](../desktop/parchment/preview.py)、[playback.py](../desktop/parchment/playback.py)、[godot/](../desktop/parchment/godot/) |
| 分支、推进、存档和设置 | [flow_editor.py](../desktop/parchment/flow_editor.py)、[hs_flow.py](../game/hermann_studio/hs_flow.py)、[game_session.py](../desktop/parchment/game_session.py)、[game_state.py](../desktop/parchment/game_state.py) |
| 作品脚本挂载与参数 | [scripts.py](../desktop/parchment/scripts.py)、[hs_script.py](../game/hermann_studio/hs_script.py)、[template_scripts.gd](../desktop/parchment/godot/template_scripts.gd) |

作品脚本从 `scripts/` 下的 `.gd` 文件挂载到模板或组件。`@export` 参数由宿主读取，勾选本步可改后可以按步骤覆盖。预览脚本的入口为 `apply(context, time)`，根据传入的时间恢复当前画面。需要检查脚本加载问题时，可从 UI 模板窗口的功能脚本与诊断开始。

## 测试和排查

```sh
python -m unittest discover -s tests -v
```

- **作品读写** 创建或复制临时作品，编辑、保存后重新打开。改动存档与工程格式时，检查旧工程和已有存档能否继续读取。
- **模板与预览** 检查「选步骤 → 改组件 → 右侧预览 → 撤销」，再从该步播放。按钮还需检查模板测试交互和游戏试玩。
- **Flow** 至少走一条实际分支，在汇合后检查画面、声音和存档恢复。
- **打包** 在解压后的独立目录中启动应用、打开示例、试玩并重启读档。Windows 包可先核对 ZIP 和 x64 运行库，再用 Windows 实机验收画面和音频。

## 构建 macOS 应用

在 Apple Silicon Mac 安装 Python 依赖与 Godot，准备好命令行开发工具。在源码根目录运行。

```sh
python desktop/build_native_macos.py
```

默认输出 `builds/native/parchment.app`。用 `--godot` 指定 Godot 可执行文件，用 `--output` 选择新输出路径。脚本完成本机签名并校验应用包。构建后打开示例确认编辑器能启动并生成预览。

## 构建 Windows x64 便携版

[Windows 构建脚本](../desktop/build_native_windows.py) 将官方 Windows 运行环境、编辑器源码、引擎及示例装入 ZIP。[启动器源码](../desktop/windows_launcher.c) 将同目录的 `runtime/pythonw.exe` 与编辑器入口连接起来。

准备一个依赖目录。根目录放 `python-3.12.10-embed-amd64.zip` 与 `Godot_v4.7-stable_win64.exe.zip`。将 PySide6、PySide6 Essentials、PySide6 Addons 和 shiboken6 的 **6.11.3 Windows x64** wheel 放到该目录的 `wheels/`。另准备 Zig 0.13.0。可以用 pip 下载 Qt wheel。

```sh
python -m pip download --only-binary=:all: --platform win_amd64 --python-version 3.12 \
  --implementation cp --dest /路径/windows-deps/wheels PySide6==6.11.3

python desktop/build_native_windows.py \
  --dependencies /路径/windows-deps \
  --zig /路径/zig \
  --output builds/parchment-windows-x64
```

输出是一份解压目录和同名 ZIP。构建单独编辑器时按上面运行。给内部试玩者打包自己有权分发的作品时，可额外用 `--project /路径/作品目录` 指定含有 `project.parchment` 的整个作品目录。

## 版本发布

1. 从选定的源码提交构建。更新平台构建脚本里的版本元数据，并记录打包的提交和运行环境版本。
2. 以 `v主版本.次版本.补丁` 打标签。在 GitHub Releases 添加按平台命名的附件，例如 `parchment-0.8.0-windows-x64.zip`。
3. 在发布说明写清启动方法、验证过的平台、尚待验证的项目和 ZIP 的 SHA-256。仍待实机验收的版本可标为预览发布。

首个 Windows 发布 `v0.8.0` 指向便携包内的编辑器源码提交。本文和 Windows 构建入口随后整理到 `main`，供后续版本使用。

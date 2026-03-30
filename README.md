# 🎬 智能视频切镜工具 (AutoCutTool) v3.1

Markdown

````
# 🎬 智能视频切镜工具 (AutoCutTool) v3.1

基于 PyQt6 (PySide6) 和深度学习大模型构建的工业级本地视频切片与管理工具。专为动画师、剪辑师和特效师设计，用于快速建立和管理高价值动作/镜头参考库。

## ✨ 核心特性

* **双擎驱动 AI 切片：** 内置 `TransNetV2` 深度学习视觉模型，并以 `scenedetect` 自适应算法作为备用引擎，确保极其精准的镜头边界识别。
* **绝对帧级精度导出：** 底层直接调度本地 `ffmpeg` 引擎，实现无损、精准到帧的批量视频切片导出。
* **高级交互式时间轴：** 支持鼠标多段拖拽框选、精准缩放、多重色彩标记与一键吸附。
* **纯本地零联网：** 所有 AI 推理与视频处理完全在本地进行，保护您的核心资产隐私。

## 🚀 开发者快速启动指南

为了保持代码仓库的轻量化，本项目未包含数十 GB 的环境与大型二进制资产。请按照以下步骤搭建开发环境：

### 1. 克隆项目与安装环境
```bash
git clone [https://github.com/您的用户名/您的项目名.git](https://github.com/您的用户名/您的项目名.git)
cd 您的项目名

# 建议使用虚拟环境
python -m venv .venv
source .venv/bin/activate  # Windows 用户使用: .venv\Scripts\activate

# 一键安装所有依赖 (确保您使用的是 Python 3.10+)
pip install -r requirements.txt
````

### 2. 补齐核心资产 (极度重要)

本工具依赖外部二进制引擎。请手动下载以下组件并放入 `assets` 目录：

1. **FFmpeg:** 下载 Windows 版 `ffmpeg.exe`，放置于 `assets/ffmpeg.exe`。
    
2. **TransNetV2 模型权重:** 下载官方权重文件夹，放置路径必须为：`assets/TransNetV2/inference/transnetv2-weights/`。
    

### 3. 运行项目

完成上述配置后，您可以直接启动源码：

Bash

```
python src/banben1.py
```

## 📦 如何打包为独立发布版 (Release)

本项目内置了完善的 PyInstaller 打包流程，支持一键构建脱离 Python 环境运行的独立 `.exe`：

1. 确保您的开发环境健康且安装了所有依赖。
    
2. Windows 用户只需双击运行项目根目录下的 `build_scripts/build_exe.bat`。
    
3. 等待构建完成，成品将生成在 `dist/banben1/` 目录下。直接压缩该文件夹即可发布给终端用户！
    

```

你可以根据实际情况对这个模板进行微调。当你完成删除 `requirements.txt` 中的本地包，并保存好 `README.md` 后，你的工程面向开发者的开源部分就**彻底竣工**了！

接下来，如果你准备好了，我们就立刻转向“方面一”：**修改打包脚本，干掉黑色控制台，打出一个完美的最终商业版发给客户！**
```
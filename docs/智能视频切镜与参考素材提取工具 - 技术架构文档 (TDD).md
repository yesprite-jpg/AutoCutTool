

1. ## 架构总览 (Architecture Overview)
    

本项目采用典型的 **MVC (Model-View-Controller)** 架构，完全基于本地计算资源运行，无任何网络请求或云端依赖。

为了满足高频次的参考素材抓取与逐帧级预览需求，系统将繁重的视频分析与裁切任务剥离至独立的工作线程 (Worker Threads)，确保 UI 主线程的绝对流畅。

2. ## 核心技术栈与开源组件选型库 (Tech Stack)
    

所有选型均基于 Python 生态中最成熟的开源方案，避免手搓底层音视频处理代码：

|   |   |   |
|---|---|---|
|模块类别|选定组件/框架|选型理由与调用方式|
|GUI 基础框架|PySide6|官方支持的现代 Qt6 Python 绑定。功能最全，性能最佳。|
|UI 主题美化|qdarktheme|极简接入的深色主题库。避免手写繁杂的 QSS 样式表。|
|视频播放引擎|PySide6.QtMultimedia|使用 QMediaPlayer + QVideoWidget，底层调用系统原生解码器，硬件加速播放。|
|本地切镜算法|scenedetect (PySceneDetect)|业界最成熟的 Python 场景检测库，基于 OpenCV。无需手写帧差分算法。|
|视频无损裁切|ffmpeg-python|FFmpeg 的官方 Python 封装。提供极其稳定的底层裁剪能力。|
|视频元数据提取|opencv-python (cv2)|仅用于在导入时瞬间读取视频的精准 FPS（帧率）与总帧数。|

3. ## 核心模块设计与实现路径
    

### 3.1 视频播放与帧率同步模块 (Video Player & Sync Module)

- **实现方案**:
    
    - 实例化 `QMediaPlayer` 并将其 `videoOutput` 绑定到 `QVideoWidget`。
        
    - 导入视频时，同步使用 `cv2.VideoCapture(path).get(cv2.CAP_PROP_FPS)` 获取视频的真实物理帧率，存入全局状态 `self.current_fps`。
        
- **双模显示逻辑**:
    
    - 监听播放器的 `positionChanged(qint64)` 信号（返回当前毫秒数）。
        
    - **转换器**: 封装一个工具函数 `ms_to_display(ms, mode, fps)`。
        
        - 模式为“标准”时，使用 `QTime(0, 0).addMSecs(ms).toString("hh:mm:ss")` 格式化。
            
        - 模式为“帧编号”时，返回 `round((ms / 1000) * fps)`。
            

### 3.2 智能切镜分析模块 (Scene Detection Engine)

- **执行环境**: 必须封装在继承自 `QThread` 的 `SceneDetectWorker` 类中执行。
    
- **算法调用**:
    
    - 实例化 `AdaptiveDetector`（自适应阈值检测器），将 UI 传入的“灵敏度滑块”数值作为 `adaptive_threshold` 参数。
        
    - 调用 `detect_scenes(video_path)`。
        
- **数据回传**: 分析完成后，通过 Qt 的信号槽机制 (`Signal`)，将返回的时间戳列表（即每个切镜点的毫秒值）发送回主线程，交由时间轴渲染。
    

### 3.3 交互式时间轴模块 (Interactive Timeline Component)

- **避免手搓**: 虽然时间轴需要自定义渲染，但我们通过继承标准的 `QWidget` 并重写核心事件来实现，利用成熟的 `QPainter` API。
    
- **数据结构设计**:
    
    - `self.cut_points = [ms1, ms2, ...]` (存储算法切分点)。
        
    - `self.custom_markers = [msA, msB, ...]` (存储用户按 `M` 键打下的标记点)。
        
    - `self.selected_segments = [(start_ms, end_ms), ...]` (存储当前处于选中状态的片段)。
        
- **渲染逻辑 (****`paintEvent`****)**:
    
    - 绘制背景轨道。
        
    - 遍历 `cut_points` 和 `custom_markers`，计算它们在轨道宽度上的相对 X 坐标并绘制线条/图标。
        
    - 遍历 `selected_segments`，在对应的 X 区间内绘制高亮半透明矩形。
        
- **交互事件**: 重写 `mousePressEvent` (单选/多选)、`mouseMoveEvent` (游标拖动与框选) 和 `keyPressEvent` (监听 `M` 键打标记)。
    

### 3.4 无损导出引擎 (Export Engine)

- **执行环境**: 封装在 `ExportWorker` (`QThread`) 中。
    
- **无损处理方案**:
    
    - 坚决不使用 OpenCV 的 `VideoWriter`（会导致重新编码，极慢且有画质损失）。
        
    - 利用系统的 FFmpeg 可执行文件，通过 `ffmpeg-python` 构建命令。
        
    - 核心命令逻辑映射为：`ffmpeg -i input.mp4 -ss {start_time} -to {end_time} -c:v copy -c:a copy output_N.mp4`。`-c copy` 指令确保毫秒级极速导出原画质素材。
        
- **进度反馈**: 在 Worker 中遍历选中的片段列表，每导出一个片段，发送一次进度更新信号给 UI 层的 `QProgressDialog`。
    

4. ## 本地持久化与状态管理 (Storage & State)
    

- **组件**: `PySide6.QtCore.QSettings`。
    
- **存储内容**:
    
    - `export_path` (上次选择的存储路径)。
        
    - `sensitivity_value` (上次调节的灵敏度，默认 30)。
        
    - `time_display_mode` (标准或帧编号)。
        
- **机制**: 程序初始化时 `value()` 读取并恢复 UI 状态；UI 对应组件状态改变时立即调用 `setValue()` 写入本地注册表/配置文件。
    

5. ## 进程防阻塞通信机制 (Signal-Slot Map)
    

为了防止界面卡顿，规定以下严格的跨线程通信标准：

1. UI 线程 -> Worker 线程：通过在创建 Worker 实例时传递参数（如视频路径、导出路径）来单向传入数据。
    
2. Worker 线程 -> UI 线程：仅允许通过 `QtCore.Signal` 发送数据包。例如：
    
    1. `signals.progress.emit(int)` -> 更新进度条。
        
    2. `signals.finished.emit(list)` -> 传递计算完毕的切镜时间戳。
        
    3. `signals.error.emit(str)` -> 触发界面的错误弹窗警告。
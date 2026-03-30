import sys
import os

# ==========================================
# 【环境补丁】强制使用纯 Python 版本的 protobuf 解析器
# ==========================================
os.environ['PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION'] = 'python'

import cv2
import ffmpeg
import numpy as np
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                               QHBoxLayout, QPushButton, QSlider, QLabel, 
                               QFileDialog, QComboBox, QMessageBox, QProgressDialog, QLineEdit,
                               QScrollArea, QInputDialog, QToolTip, QProgressBar, 
                               QDialog, QFormLayout, QColorDialog)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtCore import Qt, QUrl, QThread, Signal, QSettings, QRect, QTime, QTimer
from PySide6.QtGui import QPainter, QColor, QPen, QMouseEvent, QKeyEvent, QShortcut, QKeySequence
import qdarktheme

# ==========================================
# 【全局动态寻址锚点】高可移植性防断裂系统 (PyInstaller 终极兼容版)
# ==========================================
if getattr(sys, 'frozen', False):
    # 软件在打包后运行：sys.executable 指向 dist\banben1\banben1.exe
    # 把 exe 所在的目录作为绝对的“项目根目录”
    PROJECT_ROOT = os.path.dirname(sys.executable)
else:
    # 软件在开发环境下运行 (src/banben1.py)
    SRC_DIR = os.path.dirname(os.path.abspath(__file__))
    PROJECT_ROOT = os.path.dirname(SRC_DIR)

# 精准锁定 assets 外部重型资产区
ASSETS_DIR = os.path.join(PROJECT_ROOT, "assets")

# ==========================================
# 【核心修正】动态挂载大模型，并引入备用视觉引擎
# ==========================================
transnet_dir = os.path.join(ASSETS_DIR, "TransNetV2", "inference")
sys.path.append(transnet_dir) 

# 将 assets 目录加入环境变量，防止底层 C++ 库找不到依赖
os.environ["PATH"] = ASSETS_DIR + os.pathsep + os.environ.get("PATH", "")

try:
    from transnetv2 import TransNetV2
    print("✅ 成功在脚本头部导入 transnetv2 模块！")
except Exception as e:
    TransNetV2 = None
    print(f"\n" + "="*60)
    print(f"❌ 致命级：TransNetV2 导入失败，已被备用引擎接管！")
    print(f"❌ 具体报错原因：{type(e).__name__} - {e}")
    print(f"="*60 + "\n")

from scenedetect import detect, AdaptiveDetector


# ==========================================
# Worker 线程 1：搭载双备份机制的局部切镜引擎
# ==========================================
class SceneDetectWorker(QThread):
    detect_complete = Signal(list) 
    error = Signal(str)
    status_update = Signal(str)

    def __init__(self, video_path, threshold, start_ms, end_ms):
        super().__init__()
        self.video_path = video_path
        self.threshold = threshold
        self.start_ms = start_ms
        self.end_ms = end_ms

    def run(self):
        temp_path = ""
        try:
            # 动态调用 assets 里的 ffmpeg
            local_ffmpeg_exe = os.path.join(ASSETS_DIR, "ffmpeg.exe")
            
            if not os.path.exists(local_ffmpeg_exe):
                raise FileNotFoundError(f"找不到本地 ffmpeg.exe！请检查 assets 文件夹。")

            # 缓存文件直接生成在项目根目录，避免污染 src 源码区
            temp_path = os.path.join(PROJECT_ROOT, "temp_ai_cache.mp4")
            
            self.status_update.emit("⏳ 阶段 1/3: 正在提取视频缓存...")
            start_sec = self.start_ms / 1000.0
            end_sec = self.end_ms / 1000.0
            
            stream = ffmpeg.input(self.video_path, ss=start_sec, to=end_sec)
            stream = ffmpeg.output(stream, temp_path, c='copy', loglevel="quiet")
            ffmpeg.run(stream, cmd=local_ffmpeg_exe, overwrite_output=True)

            use_deep_learning = False
            cut_points_ms = []
            
            self.status_update.emit("🧠 阶段 2/3: AI 大模型深度推理中...")
            if TransNetV2 is not None:
                try:
                    ai_threshold = self.threshold / 100.0 
                    model = TransNetV2() 
                    video_frames, single_frame_predictions, all_frame_predictions = model.predict_video(temp_path)
                    
                    self.status_update.emit("⚙️ 阶段 3/3: 正在解析切点数据...")
                    scenes = model.predictions_to_scenes(single_frame_predictions, threshold=ai_threshold)
                    
                    cap = cv2.VideoCapture(temp_path)
                    fps = cap.get(cv2.CAP_PROP_FPS)
                    cap.release()
                    
                    if len(scenes) > 1:
                        for scene in scenes[1:]:
                            cut_frame = scene[0]
                            rel_ms = (cut_frame / fps) * 1000.0
                            cut_points_ms.append(rel_ms + self.start_ms)
                    use_deep_learning = True
                    print("✅ 成功使用 TransNetV2 大模型完成推理！")
                except Exception as e:
                    print(f"⚠️ 大模型因文件缺失或网络原因加载失败，准备切回备用引擎: {e}")
            
            if not use_deep_learning:
                self.status_update.emit("⚙️ 阶段 3/3: 备用引擎解析数据中...")
                detector = AdaptiveDetector(adaptive_threshold=self.threshold)
                scene_list = detect(temp_path, detector)
                for scene in scene_list:
                    if scene[0].get_frames() > 0:
                        rel_ms = scene[0].get_frames() * (1000 / scene[0].framerate)
                        cut_points_ms.append(rel_ms + self.start_ms)
                print("✅ 已启动自适应备用引擎 (scenedetect) 成功完成推理！")
            
            if os.path.exists(temp_path):
                os.remove(temp_path)
                
            self.detect_complete.emit(cut_points_ms)
            
        except Exception as e:
            if os.path.exists(temp_path):
                try: os.remove(temp_path)
                except: pass
            self.error.emit(f"分析失败: {str(e)}")


# ==========================================
# Worker 线程 2：FFmpeg 无损导出
# ==========================================
class ExportWorker(QThread):
    progress = Signal(int)
    export_complete = Signal()
    error = Signal(str)

    def __init__(self, video_path, export_dir, segments):
        super().__init__()
        self.video_path = video_path
        self.export_dir = export_dir
        self.segments = segments

    def run(self):
        try:
            sorted_segments = sorted(self.segments, key=lambda x: x[0])
            total = len(sorted_segments)
            
            base_name = os.path.splitext(os.path.basename(self.video_path))[0]
            # 动态调用 assets 里的 ffmpeg
            local_ffmpeg_exe = os.path.join(ASSETS_DIR, "ffmpeg.exe")
            
            target_folder = os.path.join(self.export_dir, base_name)
            os.makedirs(target_folder, exist_ok=True)
            
            for i, (start_ms, end_ms) in enumerate(sorted_segments):
                out_name = f"{base_name}_{i+1:03d}.mp4"
                out_path = os.path.join(target_folder, out_name)
                
                start_sec = start_ms / 1000.0
                end_sec = end_ms / 1000.0
                
                stream = ffmpeg.input(self.video_path, ss=start_sec, to=end_sec)
                stream = ffmpeg.output(stream, out_path, vcodec='libx264', crf=18, preset='fast', acodec='aac', loglevel="quiet")
                ffmpeg.run(stream, cmd=local_ffmpeg_exe, overwrite_output=True)
                
                self.progress.emit(int((i + 1) / total * 100))
            
            self.export_complete.emit()
        except Exception as e:
            self.error.emit(f"导出失败: {str(e)}")


# ==========================================
# 标记编辑弹窗组件
# ==========================================
class MarkerEditDialog(QDialog):
    def __init__(self, current_text, current_color, parent=None):
        super().__init__(parent)
        self.setWindowTitle("编辑标记便签")
        self.setFixedSize(320, 160)
        self.text = current_text
        self.color = current_color
        self.is_deleted = False

        layout = QVBoxLayout(self)

        form_layout = QFormLayout()
        self.input_text = QLineEdit(self.text)
        
        self.btn_color = QPushButton("点击选择颜色")
        self.btn_color.setStyleSheet(f"background-color: {self.color}; color: white; font-weight: bold; border: 1px solid #777;")
        self.btn_color.clicked.connect(self.choose_color)

        form_layout.addRow("标记文本:", self.input_text)
        form_layout.addRow("标记颜色:", self.btn_color)
        layout.addLayout(form_layout)

        btn_layout = QHBoxLayout()
        self.btn_delete = QPushButton("🗑️ 删除该标记")
        self.btn_delete.setStyleSheet("color: #FF5555;")
        self.btn_delete.clicked.connect(self.delete_marker)
        
        self.btn_save = QPushButton("💾 保存修改")
        self.btn_save.setStyleSheet("background-color: #2D89EF; color: white;")
        self.btn_save.clicked.connect(self.accept)

        btn_layout.addWidget(self.btn_delete)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_save)

        layout.addLayout(btn_layout)

    def choose_color(self):
        color = QColorDialog.getColor(QColor(self.color), self, "选择标记旗帜颜色")
        if color.isValid():
            self.color = color.name()
            self.btn_color.setStyleSheet(f"background-color: {self.color}; color: white; font-weight: bold; border: 1px solid #777;")

    def delete_marker(self):
        self.is_deleted = True
        self.accept()


# ==========================================
# 核心自定义组件：高级交互时间轴
# ==========================================
class InteractiveTimeline(QWidget):
    position_changed = Signal(int)
    marker_double_clicked = Signal(int, float, str, str)
    zoom_request = Signal(int) 

    def __init__(self):
        super().__init__()
        self.setFixedHeight(60) 
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True) 
        
        self.duration_ms = 0
        self.current_ms = 0
        self.custom_markers = [] 
        self.selected_segments = []
        
        self.in_point_ms = None
        self.out_point_ms = None
        
        self.is_dragging_cursor = False
        self.drag_start_x = None
        self.drag_current_x = None
        
        self.hovered_marker_ms = None
        self.dragging_marker_index = None
        self.undo_stack = []

    def load_video_data(self, duration_ms):
        self.duration_ms = duration_ms
        self.current_ms = 0
        self.custom_markers = []
        self.selected_segments = []
        self.in_point_ms = None
        self.out_point_ms = None
        self.dragging_marker_index = None
        self.undo_stack = []
        self.update()

    def save_state(self):
        self.undo_stack.append(self.custom_markers.copy())
        if len(self.undo_stack) > 50: 
            self.undo_stack.pop(0)

    def undo(self):
        if self.undo_stack:
            self.custom_markers = self.undo_stack.pop()
            self.dragging_marker_index = None
            self.update()

    def delete_selected_markers(self):
        if not self.selected_segments: return
        self.save_state()
        new_markers = []
        for m in self.custom_markers:
            ms = m[0]
            in_selection = any(seg[0] <= ms <= seg[1] for seg in self.selected_segments)
            if not in_selection:
                new_markers.append(m)
        self.custom_markers = new_markers
        self.selected_segments = []
        self.update()

    def update_position(self, ms):
        if not self.is_dragging_cursor:
            self.current_ms = ms
            self.update()

    def add_marker(self, ms, text, color="#FA6800"):
        for existing_ms, _, _ in self.custom_markers:
            if existing_ms == ms: return
        self.save_state()
        self.custom_markers.append((ms, text, color))
        self.update()

    def _get_all_segments(self):
        if self.duration_ms <= 0: return []
        marker_times = [m[0] for m in self.custom_markers]
        splits = sorted(list(set([0] + marker_times + [self.duration_ms])))
        return [(splits[i], splits[i+1]) for i in range(len(splits)-1)]

    def get_snapped_ms(self, target_ms, threshold_px=15):
        if self.duration_ms <= 0 or self.width() <= 0: return target_ms
        ms_per_px = self.duration_ms / self.width()
        threshold_ms = threshold_px * ms_per_px
        closest_ms = target_ms
        min_dist = float('inf')
        
        all_targets = [m[0] for m in self.custom_markers]
        if self.in_point_ms is not None: all_targets.append(self.in_point_ms)
        if self.out_point_ms is not None: all_targets.append(self.out_point_ms)
        
        for t in all_targets:
            dist = abs(t - target_ms)
            if dist <= threshold_ms and dist < min_dist:
                min_dist = dist
                closest_ms = t
        return closest_ms

    def paintEvent(self, event):
        if self.duration_ms <= 0: return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = self.width()
        height = self.height()

        painter.fillRect(0, 0, width, height, QColor("#2D2D30"))

        in_ms = self.in_point_ms if self.in_point_ms is not None else 0
        out_ms = self.out_point_ms if self.out_point_ms is not None else self.duration_ms
        if self.in_point_ms is not None or self.out_point_ms is not None:
            in_x = int((in_ms / self.duration_ms) * width)
            out_x = int((out_ms / self.duration_ms) * width)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(150, 150, 150, 80))
            painter.drawRect(in_x, 0, out_x - in_x, height)
            
            painter.setPen(QPen(QColor("#00FF00"), 2))
            if self.in_point_ms is not None: painter.drawLine(in_x, 0, in_x, height)
            painter.setPen(QPen(QColor("#FF0000"), 2))
            if self.out_point_ms is not None: painter.drawLine(out_x, 0, out_x, height)

        all_segs = self._get_all_segments()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 120, 215, 100))
        for seg in self.selected_segments:
            x1 = int((seg[0] / self.duration_ms) * width)
            x2 = int((seg[1] / self.duration_ms) * width)
            painter.drawRect(x1, 0, x2 - x1, height)

        for ms, text, color in self.custom_markers:
            x = int((ms / self.duration_ms) * width)
            painter.setPen(QPen(QColor(color), 2))
            painter.drawLine(x, 0, x, height)

        if self.drag_start_x is not None and self.drag_current_x is not None:
            painter.setBrush(QColor(255, 255, 255, 40))
            painter.setPen(QPen(QColor(255, 255, 255, 150), 1, Qt.PenStyle.DashLine))
            rx = min(self.drag_start_x, self.drag_current_x)
            rw = abs(self.drag_start_x - self.drag_current_x)
            painter.drawRect(rx, 0, rw, height)

        cursor_x = int((self.current_ms / self.duration_ms) * width)
        painter.setPen(QPen(QColor("#FFFFFF"), 2))
        painter.drawLine(cursor_x, 0, cursor_x, height)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta > 0:
                self.zoom_request.emit(1)
            elif delta < 0:
                self.zoom_request.emit(-1)
            event.accept()
        else:
            event.ignore()

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        if self.duration_ms <= 0: return
        x = event.position().x()
        width = self.width()

        for i, (ms, text, color) in enumerate(self.custom_markers):
            mx = int((ms / self.duration_ms) * width)
            if abs(mx - x) <= 6:
                self.marker_double_clicked.emit(i, ms, text, color)
                return

    def mousePressEvent(self, event: QMouseEvent):
        if self.duration_ms <= 0: return
        self.setFocus()
        if event.button() == Qt.MouseButton.LeftButton:
            x = event.position().x()
            width = self.width()

            for i, (ms, text, color) in enumerate(self.custom_markers):
                mx = int((ms / self.duration_ms) * width)
                if abs(mx - x) <= 6:
                    self.save_state()
                    self.dragging_marker_index = i
                    return 

            click_ms = (x / width) * self.duration_ms
            all_segs = self._get_all_segments()
            clicked_seg = next((s for s in all_segs if s[0] <= click_ms <= s[1]), None)
            
            if clicked_seg:
                if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                    if clicked_seg in self.selected_segments: self.selected_segments.remove(clicked_seg)
                    else: self.selected_segments.append(clicked_seg)
                else:
                    self.selected_segments = [clicked_seg]
            self.drag_start_x = x
            self.drag_current_x = x
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent):
        if self.duration_ms <= 0: return
        x = event.position().x()
        width = self.width()

        if self.dragging_marker_index is not None:
            new_ms = max(0, min(self.duration_ms, (x / width) * self.duration_ms))
            _, text, color = self.custom_markers[self.dragging_marker_index]
            self.custom_markers[self.dragging_marker_index] = (new_ms, text, color)
            self.update()
            self.position_changed.emit(int(new_ms)) 
            QToolTip.hideText() 
            return

        if self.drag_start_x is None: 
            hovered_marker = None
            for ms, text, color in self.custom_markers:
                mx = int((ms / self.duration_ms) * width)
                if abs(mx - x) <= 6: 
                    hovered_marker = (ms, text)
                    break
                    
            if hovered_marker:
                if self.hovered_marker_ms != hovered_marker[0]:
                    self.hovered_marker_ms = hovered_marker[0]
                    QToolTip.showText(event.globalPosition().toPoint(), f" 🏷️ {hovered_marker[1]} ", self)
            else:
                if self.hovered_marker_ms is not None:
                    self.hovered_marker_ms = None
                    QToolTip.hideText()

        if self.drag_start_x is not None:
            self.drag_current_x = x
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self.duration_ms <= 0: return

        if self.dragging_marker_index is not None:
            self.dragging_marker_index = None
            return

        if self.drag_start_x is None: return

        if abs(self.drag_current_x - self.drag_start_x) > 5:
            min_x = min(self.drag_start_x, self.drag_current_x)
            max_x = max(self.drag_start_x, self.drag_current_x)
            
            # 【这里是核心修复区：补充计算 end_ms】
            start_ms = (min_x / self.width()) * self.duration_ms
            end_ms = (max_x / self.width()) * self.duration_ms
            
            all_segs = self._get_all_segments()
            for seg in all_segs:
                if max(seg[0], start_ms) < min(seg[1], end_ms):
                    if seg not in self.selected_segments:
                        self.selected_segments.append(seg)
        else:
            click_ms = (self.drag_start_x / self.width()) * self.duration_ms
            self.position_changed.emit(int(click_ms))
            
        self.drag_start_x = None
        self.drag_current_x = None
        self.update()


# ==========================================
# MVC 控制器：主窗口 (重构版 UI 布局)
# ==========================================
class AutoCutMainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("智能视频切镜工具 v3.1 - 工业布局重构版")
        self.resize(1200, 800)
        
        self.settings = QSettings("MyStudio", "AutoCutTool")
        self.video_path = ""
        self.fps = 25.0
        
        self.init_ui()
        self.restore_settings()
        self.setup_shortcuts()

    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(10)

        # --- 模块 1：顶部输入与全局配置区 ---
        top_layout = QHBoxLayout()
        self.btn_import = QPushButton("📂 导入影片...")
        self.btn_import.setFixedHeight(35)
        self.btn_import.clicked.connect(self.import_video)
        top_layout.addWidget(self.btn_import)
        top_layout.addStretch() 
        
        top_layout.addWidget(QLabel("自动切镜灵敏度:"))
        self.slider_sense = QSlider(Qt.Orientation.Horizontal)
        self.slider_sense.setRange(15, 50)
        self.slider_sense.setValue(30)
        self.slider_sense.setFixedWidth(150)
        self.label_sense = QLabel("30")
        self.slider_sense.valueChanged.connect(lambda v: self.label_sense.setText(str(v)))
        top_layout.addWidget(self.slider_sense)
        top_layout.addWidget(self.label_sense)
        
        ai_box = QVBoxLayout()
        self.btn_start_ai = QPushButton("🚀 开始局部 AI 分析")
        self.btn_start_ai.setStyleSheet("background-color: #6A0DAD; color: white; font-weight: bold;")
        self.btn_start_ai.setFixedHeight(35)
        self.btn_start_ai.clicked.connect(self.run_scene_detect)
        
        self.ai_loading_bar = QProgressBar()
        self.ai_loading_bar.setRange(0, 0) 
        self.ai_loading_bar.setTextVisible(False)
        self.ai_loading_bar.setFixedHeight(4) 
        self.ai_loading_bar.hide()
        
        ai_box.addWidget(self.btn_start_ai)
        ai_box.addWidget(self.ai_loading_bar)
        ai_box.setSpacing(0)
        top_layout.addLayout(ai_box)
        main_layout.addLayout(top_layout)

        # --- 模块 2：中央视觉监视器 ---
        self.video_widget = QVideoWidget()
        self.video_widget.setStyleSheet("background-color: #000000;")
        main_layout.addWidget(self.video_widget, stretch=1) 

        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.player.setVideoOutput(self.video_widget)
        self.player.setAudioOutput(self.audio_output)
        self.player.positionChanged.connect(self.on_position_changed)
        self.player.durationChanged.connect(self.on_duration_changed)

        # --- 模块 3：核心剪辑操控台 ---
        console_layout = QVBoxLayout()
        console_layout.setSpacing(8) 
        track_layout = QVBoxLayout()
        track_layout.setSpacing(0) 
        
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setFixedHeight(75) 
        self.scroll_area.setStyleSheet("QScrollArea { border: 1px solid #444; border-bottom: none; background-color: #2D2D30; }") 

        self.timeline = InteractiveTimeline()
        self.timeline.position_changed.connect(self.on_timeline_clicked)
        self.timeline.marker_double_clicked.connect(self.edit_marker)
        self.timeline.zoom_request.connect(self.handle_timeline_zoom)
        self.scroll_area.setWidget(self.timeline) 
        track_layout.addWidget(self.scroll_area)

        self.slider_progress = QSlider(Qt.Orientation.Horizontal)
        self.slider_progress.setStyleSheet("""
            QSlider { min-height: 20px; }
            QSlider::groove:horizontal { height: 8px; background: #444; border-radius: 4px; }
            QSlider::handle:horizontal { background: #0078D7; width: 14px; margin: -3px 0; border-radius: 7px; }
        """)
        self.slider_progress.sliderMoved.connect(self.on_slider_moved)
        track_layout.addWidget(self.slider_progress)
        
        console_layout.addLayout(track_layout)

        control_layout = QHBoxLayout()
        self.combo_mode = QComboBox()
        self.combo_mode.addItems(["标准时间", "帧编号"])
        self.combo_mode.currentIndexChanged.connect(self.update_time_label)
        self.label_time = QLabel("00:00:00 / 00:00:00")
        self.label_time.setStyleSheet("font-family: monospace; font-size: 13px;")
        
        control_layout.addWidget(self.combo_mode)
        control_layout.addWidget(self.label_time)
        control_layout.addStretch()
        
        self.btn_play = QPushButton("▶ 播放")
        self.btn_play.clicked.connect(self.toggle_play)
        self.btn_prev_frame = QPushButton("⏮")
        self.btn_prev_frame.setFixedWidth(40)
        self.btn_prev_frame.clicked.connect(lambda: self.step_frame(-1))
        self.btn_next_frame = QPushButton("⏭")
        self.btn_next_frame.setFixedWidth(40)
        self.btn_next_frame.clicked.connect(lambda: self.step_frame(1))
        
        control_layout.addWidget(self.btn_play)
        control_layout.addWidget(self.btn_prev_frame)
        control_layout.addWidget(self.btn_next_frame)
        control_layout.addSpacing(30) 
        
        self.btn_mark_in = QPushButton("[ I ] 起点")
        self.btn_mark_in.clicked.connect(self.mark_in_point)
        self.btn_mark_out = QPushButton("[ O ] 终点")
        self.btn_mark_out.clicked.connect(self.mark_out_point)
        self.btn_add_marker = QPushButton("[ M ] 标记")
        self.btn_add_marker.clicked.connect(self.prompt_add_marker)
        
        control_layout.addWidget(self.btn_mark_in)
        control_layout.addWidget(self.btn_mark_out)
        control_layout.addWidget(self.btn_add_marker)
        control_layout.addSpacing(30) 
        
        self.btn_snap = QPushButton("🧲 吸附: 关")
        self.btn_snap.setCheckable(True)
        self.btn_snap.toggled.connect(self.on_snap_toggled)
        control_layout.addWidget(self.btn_snap)
        control_layout.addStretch() 
        
        console_layout.addLayout(control_layout)
        main_layout.addLayout(console_layout)

        # --- 模块 4：底部输出与状态栏 ---
        bottom_layout = QHBoxLayout()
        bottom_layout.setContentsMargins(0, 5, 0, 0)
        
        bottom_layout.addWidget(QLabel("🔍 视图缩放:"))
        self.slider_zoom = QSlider(Qt.Orientation.Horizontal)
        self.slider_zoom.setRange(1, 100)
        self.slider_zoom.setValue(1)
        self.slider_zoom.setFixedWidth(200)
        self.slider_zoom.valueChanged.connect(self.on_zoom_changed)
        self.label_zoom = QLabel("1.0x")
        self.slider_zoom.valueChanged.connect(lambda v: self.label_zoom.setText(f"{v}.0x"))
        bottom_layout.addWidget(self.slider_zoom)
        bottom_layout.addWidget(self.label_zoom)
        bottom_layout.addStretch()
        
        bottom_layout.addWidget(QLabel("存储路径:"))
        self.input_export_path = QLineEdit()
        self.input_export_path.setReadOnly(True)
        self.input_export_path.setFixedWidth(250)
        
        btn_change_path = QPushButton("更改路径")
        btn_change_path.clicked.connect(self.change_export_path)
        
        exp_box = QVBoxLayout()
        self.btn_export = QPushButton("批量导出片段 (绝对帧级精准)")
        self.btn_export.setStyleSheet("background-color: #0078D7; color: white; font-weight: bold;")
        self.btn_export.setFixedHeight(35)
        self.btn_export.clicked.connect(self.start_export)
        
        self.export_loading_bar = QProgressBar()
        self.export_loading_bar.setRange(0, 0)
        self.export_loading_bar.setTextVisible(False)
        self.export_loading_bar.setFixedHeight(4)
        self.export_loading_bar.hide()
        
        exp_box.addWidget(self.btn_export)
        exp_box.addWidget(self.export_loading_bar)
        exp_box.setSpacing(0)
        
        bottom_layout.addWidget(self.input_export_path)
        bottom_layout.addWidget(btn_change_path)
        bottom_layout.addLayout(exp_box)
        main_layout.addLayout(bottom_layout)

        self.toggle_ui_enabled(False)

    def setup_shortcuts(self):
        QShortcut(QKeySequence("I"), self, self.mark_in_point)
        QShortcut(QKeySequence("O"), self, self.mark_out_point)
        QShortcut(QKeySequence("M"), self, self.prompt_add_marker)
        QShortcut(QKeySequence("Delete"), self, self.timeline.delete_selected_markers)
        QShortcut(QKeySequence("Ctrl+Z"), self, self.timeline.undo)

    def handle_timeline_zoom(self, step):
        curr = self.slider_zoom.value()
        if curr < 15: step_val = 1
        elif curr < 50: step_val = 3
        else: step_val = 6
        new_val = max(1, min(100, curr + step * step_val))
        self.slider_zoom.setValue(new_val)

    def edit_marker(self, index, ms, text, color):
        was_playing = self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        if was_playing: self.player.pause()

        dialog = MarkerEditDialog(text, color, self)
        if dialog.exec():
            self.timeline.save_state() 
            if dialog.is_deleted:
                self.timeline.custom_markers.pop(index)
            else:
                self.timeline.custom_markers[index] = (ms, dialog.input_text.text().strip(), dialog.color)
            self.timeline.update()

        if was_playing: self.player.play()

    def prompt_add_marker(self):
        if self.player.duration() <= 0: return
        curr_ms = self.player.position()
        self.timeline.add_marker(curr_ms, "未命名标记", "#FA6800")

    def on_zoom_changed(self, value):
        viewport_width = self.scroll_area.viewport().width()
        if viewport_width < 100: viewport_width = 800 
            
        duration_ms = self.player.duration()
        current_ms = self.player.position()

        if value == 1: self.timeline.setMinimumWidth(0) 
        else: self.timeline.setMinimumWidth(viewport_width * value) 

        QApplication.processEvents()

        if duration_ms > 0 and value > 1:
            h_bar = self.scroll_area.horizontalScrollBar()
            timeline_width = self.timeline.width()
            cursor_x = int((current_ms / duration_ms) * timeline_width)
            new_val = cursor_x - (viewport_width // 2)
            h_bar.setValue(int(new_val))

    def on_snap_toggled(self, checked):
        if checked:
            self.btn_snap.setText("🧲 吸附: 开")
            self.btn_snap.setStyleSheet("background-color: #2D89EF; color: white;")
        else:
            self.btn_snap.setText("🧲 吸附: 关")
            self.btn_snap.setStyleSheet("")

    def on_slider_moved(self, position):
        if self.btn_snap.isChecked():
            position = self.timeline.get_snapped_ms(position)
        self.player.setPosition(int(position))

    def on_timeline_clicked(self, position):
        if self.btn_snap.isChecked():
            position = self.timeline.get_snapped_ms(position)
        self.player.setPosition(int(position))

    def step_frame(self, direction):
        if self.player.duration() <= 0 or self.fps <= 0: return
        step_ms = 1000.0 / self.fps
        new_ms = self.player.position() + (direction * step_ms)
        new_ms = max(0, min(self.player.duration(), new_ms))
        self.player.setPosition(int(new_ms))

    def mark_in_point(self):
        if self.player.duration() <= 0: return
        curr = self.player.position()
        if self.timeline.out_point_ms and curr >= self.timeline.out_point_ms:
            QMessageBox.warning(self, "提示", "起点不能晚于或等于终点！")
            return
        self.timeline.in_point_ms = curr
        self.timeline.update()

    def mark_out_point(self):
        if self.player.duration() <= 0: return
        curr = self.player.position()
        if self.timeline.in_point_ms and curr <= self.timeline.in_point_ms:
            QMessageBox.warning(self, "提示", "终点不能早于或等于起点！")
            return
        self.timeline.out_point_ms = curr
        self.timeline.update()

    def restore_settings(self):
        path = self.settings.value("export_path", "")
        sense = self.settings.value("sensitivity", 30, type=int)
        mode = self.settings.value("time_mode", 0, type=int)
        
        self.input_export_path.setText(path)
        self.slider_sense.setValue(sense)
        self.combo_mode.setCurrentIndex(mode)

    def toggle_ui_enabled(self, enabled):
        self.btn_play.setEnabled(enabled)
        self.btn_prev_frame.setEnabled(enabled)
        self.btn_next_frame.setEnabled(enabled)
        self.btn_mark_in.setEnabled(enabled)
        self.btn_mark_out.setEnabled(enabled)
        self.btn_add_marker.setEnabled(enabled) 
        self.btn_snap.setEnabled(enabled)
        self.slider_progress.setEnabled(enabled)
        self.slider_sense.setEnabled(enabled)
        self.slider_zoom.setEnabled(enabled) 
        self.btn_start_ai.setEnabled(enabled)
        self.timeline.setEnabled(enabled)
        self.btn_export.setEnabled(enabled)

    def import_video(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择参考影片", "", "Video Files (*.mp4 *.avi *.mkv *.mov)")
        if path:
            self.video_path = path
            self.player.setSource(QUrl.fromLocalFile(path))
            
            cap = cv2.VideoCapture(path)
            self.fps = cap.get(cv2.CAP_PROP_FPS)
            cap.release()
            
            self.slider_zoom.setValue(1)
            self.toggle_ui_enabled(True)

    def run_scene_detect(self):
        if not self.video_path: return
        self.settings.setValue("sensitivity", self.slider_sense.value())
        
        start_ms = self.timeline.in_point_ms if self.timeline.in_point_ms is not None else 0
        end_ms = self.timeline.out_point_ms if self.timeline.out_point_ms is not None else self.player.duration()
        
        self.btn_start_ai.setEnabled(False)
        self.btn_import.setEnabled(False)
        self.ai_loading_bar.show() 
        
        self.worker = SceneDetectWorker(self.video_path, self.slider_sense.value(), start_ms, end_ms)
        self.worker.detect_complete.connect(self.on_detect_finished)
        self.worker.error.connect(self.on_ai_error)
        self.worker.status_update.connect(self.update_ai_status) 
        self.worker.start()

    def update_ai_status(self, status_text):
        self.btn_start_ai.setText(status_text)

    def on_detect_finished(self, cut_points):
        existing_times = {m[0] for m in self.timeline.custom_markers}
        new_markers = []
        for pt in cut_points:
            if pt not in existing_times:
                new_markers.append((pt, "AI切镜", "#E51400"))
                existing_times.add(pt)
                
        if new_markers:
            self.timeline.save_state() 
            self.timeline.custom_markers.extend(new_markers)
            self.timeline.update()
            
        self.ai_loading_bar.hide() 
        self.btn_start_ai.setText("🚀 开始局部 AI 分析")
        self.btn_start_ai.setEnabled(True)
        self.btn_import.setEnabled(True)

    def on_ai_error(self, err_msg):
        self.ai_loading_bar.hide()
        QMessageBox.critical(self, "错误", err_msg)
        self.btn_start_ai.setText("🚀 开始局部 AI 分析")
        self.btn_start_ai.setEnabled(True)
        self.btn_import.setEnabled(True)

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
            self.btn_play.setText("▶ 播放")
        else:
            self.player.play()
            self.btn_play.setText("⏸ 暂停")

    def on_duration_changed(self, ms):
        self.slider_progress.setRange(0, ms)
        self.timeline.load_video_data(ms)
        self.update_time_label()

    def on_position_changed(self, ms):
        if not self.slider_progress.isSliderDown():
            self.slider_progress.setValue(ms)
        self.timeline.update_position(ms)
        self.update_time_label()
        
        if self.slider_zoom.value() > 1 and self.player.duration() > 0:
            h_bar = self.scroll_area.horizontalScrollBar()
            timeline_width = self.timeline.width()
            viewport_width = self.scroll_area.viewport().width()
            
            cursor_x = int((ms / self.player.duration()) * timeline_width)
            
            visible_left = h_bar.value()
            visible_right = visible_left + viewport_width
            padding = 100 
            
            if cursor_x < visible_left + padding or cursor_x > visible_right - padding:
                new_val = cursor_x - (viewport_width // 2)
                h_bar.setValue(int(new_val))

    def update_time_label(self):
        ms_curr = self.player.position()
        ms_total = self.player.duration()
        mode = self.combo_mode.currentIndex()
        self.settings.setValue("time_mode", mode)
        
        if mode == 0:
            curr_str = QTime(0, 0).addMSecs(ms_curr).toString("hh:mm:ss")
            tot_str = QTime(0, 0).addMSecs(ms_total).toString("hh:mm:ss")
            self.label_time.setText(f"{curr_str} / {tot_str}")
        else:
            curr_frame = round((ms_curr / 1000) * self.fps)
            tot_frame = round((ms_total / 1000) * self.fps)
            self.label_time.setText(f"{curr_frame} F / {tot_frame} F")

    def change_export_path(self):
        path = QFileDialog.getExistingDirectory(self, "选择批量导出文件夹")
        if path:
            self.input_export_path.setText(path)
            self.settings.setValue("export_path", path)

    def start_export(self):
        if not self.timeline.selected_segments:
            QMessageBox.warning(self, "提示", "请先在下方时间轴点击或框选需要导出的片段！")
            return
        if not self.input_export_path.text():
            QMessageBox.warning(self, "提示", "请先设置存储路径！")
            return

        self.progress_dlg = QProgressDialog("正在精准重新编码提取片段(速度稍慢)...", "取消", 0, 100, self)
        self.progress_dlg.setWindowTitle("高精度导出中")
        self.progress_dlg.setWindowModality(Qt.WindowModality.WindowModal)

        self.btn_export.setEnabled(False)
        self.export_loading_bar.show() 

        self.exp_worker = ExportWorker(self.video_path, self.input_export_path.text(), self.timeline.selected_segments)
        self.exp_worker.progress.connect(self.progress_dlg.setValue)
        self.exp_worker.export_complete.connect(self.on_export_finished)
        self.exp_worker.error.connect(self.on_export_error)
        self.exp_worker.start()

    def on_export_finished(self):
        self.progress_dlg.setValue(100)
        self.export_loading_bar.hide() 
        self.btn_export.setEnabled(True)
        QTimer.singleShot(150, self.show_export_success)

    def show_export_success(self):
        QMessageBox.information(self, "成功", f"成功导出 {len(self.timeline.selected_segments)} 个参考片段！\n(片段已存入原视频同名的专属文件夹中)")
        self.timeline.selected_segments = []
        self.timeline.update()

    def on_export_error(self, err_msg):
        self.export_loading_bar.hide() 
        self.btn_export.setEnabled(True)
        QTimer.singleShot(150, lambda: QMessageBox.critical(self, "错误", err_msg))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    qdarktheme.setup_theme("dark")
    window = AutoCutMainWindow()
    window.show()
    sys.exit(app.exec())
import sys
import os

'''
# 安装headless版本OpenCV防止和QT冲突（不包含GUI）
pip install opencv-python-headless PyQt5 numpy ffmpeg
'''


# 解决Qt插件冲突
os.environ.pop('QT_QPA_PLATFORM_PLUGIN_PATH', None)

import cv2
import numpy as np
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QSlider, QLabel, 
                             QFileDialog, QTextEdit, QSplitter)
from PyQt5.QtCore import Qt, QTimer, QUrl
from PyQt5.QtGui import QImage, QPixmap, QFont
from datetime import timedelta
import subprocess
import json

class VideoPlayer(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("HM视频播放器")
        self.setGeometry(100, 100, 1400, 800)
        
        # 视频相关变量
        self.video_capture = None
        self.video_path = None
        self.is_playing = False
        self.total_frames = 0
        self.current_frame = 0
        self.fps = 30
        
        # 创建定时器
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_frame)
        
        self.init_ui()
        
    def init_ui(self):
        # 主窗口部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QHBoxLayout()
        central_widget.setLayout(main_layout)
        
        # 分割器
        splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(splitter)
        
        # 左侧视频播放区域
        left_widget = QWidget()
        left_layout = QVBoxLayout()
        left_widget.setLayout(left_layout)
        
        # 视频显示标签
        self.video_label = QLabel()
        self.video_label.setMinimumSize(800, 450)
        self.video_label.setStyleSheet("QLabel { background-color: black; }")
        self.video_label.setAlignment(Qt.AlignCenter)
        self.video_label.setText("请选择视频文件")
        left_layout.addWidget(self.video_label)
        
        # 控制栏
        control_layout = QHBoxLayout()
        
        # 选择文件按钮
        self.select_btn = QPushButton("选择视频")
        self.select_btn.clicked.connect(self.select_video)
        control_layout.addWidget(self.select_btn)
        
        # 播放/暂停按钮
        self.play_btn = QPushButton("播放")
        self.play_btn.clicked.connect(self.toggle_play)
        self.play_btn.setEnabled(False)
        control_layout.addWidget(self.play_btn)
        
        # 停止按钮
        self.stop_btn = QPushButton("停止")
        self.stop_btn.clicked.connect(self.stop_video)
        self.stop_btn.setEnabled(False)
        control_layout.addWidget(self.stop_btn)
        
        # 时间标签
        self.time_label = QLabel("00:00 / 00:00")
        control_layout.addWidget(self.time_label)
        
        left_layout.addLayout(control_layout)
        
        # 进度条
        self.progress_slider = QSlider(Qt.Horizontal)
        self.progress_slider.setEnabled(False)
        self.progress_slider.sliderPressed.connect(self.slider_pressed)
        self.progress_slider.sliderReleased.connect(self.slider_released)
        left_layout.addWidget(self.progress_slider)
        
        # 右侧信息显示区域
        right_widget = QWidget()
        right_layout = QVBoxLayout()
        right_widget.setLayout(right_layout)
        
        # 信息显示标题
        info_title = QLabel("视频编解码信息")
        info_title.setFont(QFont("Arial", 12, QFont.Bold))
        info_title.setAlignment(Qt.AlignCenter)
        right_layout.addWidget(info_title)
        
        # 信息显示文本框
        self.info_text = QTextEdit()
        self.info_text.setReadOnly(True)
        self.info_text.setMinimumWidth(400)
        right_layout.addWidget(self.info_text)
        
        # 刷新信息按钮
        self.refresh_btn = QPushButton("刷新信息")
        self.refresh_btn.clicked.connect(self.refresh_video_info)
        self.refresh_btn.setEnabled(False)
        right_layout.addWidget(self.refresh_btn)
        
        # 添加到分割器
        splitter.addWidget(left_widget)
        splitter.addWidget(right_widget)
        splitter.setSizes([900, 500])
        
    def select_video(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择视频文件", "", 
            "视频文件 (*.mp4 *.avi *.mkv *.mov *.flv *.wmv *.265 *.264 *.hevc *.h264);;所有文件 (*.*)"
        )
        
        if file_path:
            self.load_video(file_path)
            
    def load_video(self, file_path):
        # 关闭之前的视频
        if self.video_capture is not None:
            self.video_capture.release()
            
        self.video_path = file_path
        self.video_capture = cv2.VideoCapture(file_path)
        
        if not self.video_capture.isOpened():
            self.video_label.setText("无法打开视频文件")
            return
        
        # 获取视频信息
        self.total_frames = int(self.video_capture.get(cv2.CAP_PROP_FRAME_COUNT))
        self.fps = self.video_capture.get(cv2.CAP_PROP_FPS)
        if self.fps == 0:
            self.fps = 30
            
        self.current_frame = 0
        
        # 设置进度条
        self.progress_slider.setMaximum(self.total_frames - 1)
        self.progress_slider.setValue(0)
        self.progress_slider.setEnabled(True)
        
        # 启用按钮
        self.play_btn.setEnabled(True)
        self.stop_btn.setEnabled(True)
        self.refresh_btn.setEnabled(True)
        
        # 显示第一帧
        self.display_frame()
        
        # 获取视频信息
        self.get_video_info()
        
    def toggle_play(self):
        if self.is_playing:
            self.pause_video()
        else:
            self.play_video()
            
    def play_video(self):
        if self.video_capture is None:
            return
            
        self.is_playing = True
        self.play_btn.setText("暂停")
        interval = int(1000 / self.fps)
        self.timer.start(interval)
        
    def pause_video(self):
        self.is_playing = False
        self.play_btn.setText("播放")
        self.timer.stop()
        
    def stop_video(self):
        self.pause_video()
        if self.video_capture is not None:
            self.video_capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
            self.current_frame = 0
            self.progress_slider.setValue(0)
            self.display_frame()
            
    def update_frame(self):
        if self.video_capture is None:
            return
            
        ret, frame = self.video_capture.read()
        if ret:
            self.current_frame = int(self.video_capture.get(cv2.CAP_PROP_POS_FRAMES))
            self.progress_slider.setValue(self.current_frame)
            self.display_current_frame(frame)
            self.update_time_label()
        else:
            # 视频播放结束
            self.stop_video()
            
    def display_frame(self):
        if self.video_capture is None:
            return
            
        ret, frame = self.video_capture.read()
        if ret:
            self.display_current_frame(frame)
            self.update_time_label()
            
    def display_current_frame(self, frame):
        # 转换颜色空间
        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        
        # 获取标签大小
        label_size = self.video_label.size()
        
        # 计算缩放比例
        h, w, ch = frame.shape
        bytes_per_line = ch * w
        
        # 转换为QImage
        q_img = QImage(frame.data, w, h, bytes_per_line, QImage.Format_RGB888)
        
        # 缩放图像以适应标签
        pixmap = QPixmap.fromImage(q_img)
        scaled_pixmap = pixmap.scaled(label_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        
        self.video_label.setPixmap(scaled_pixmap)
        
    def update_time_label(self):
        current_time = self.current_frame / self.fps
        total_time = self.total_frames / self.fps
        
        current_str = str(timedelta(seconds=int(current_time))).split('.')[0]
        total_str = str(timedelta(seconds=int(total_time))).split('.')[0]
        
        # 格式化时间显示
        if len(current_str.split(':')[0]) == 1:
            current_str = '0' + current_str
        if len(total_str.split(':')[0]) == 1:
            total_str = '0' + total_str
            
        self.time_label.setText(f"{current_str} / {total_str}")
        
    def slider_pressed(self):
        if self.is_playing:
            self.timer.stop()
            
    def slider_released(self):
        if self.video_capture is None:
            return
            
        frame_pos = self.progress_slider.value()
        self.video_capture.set(cv2.CAP_PROP_POS_FRAMES, frame_pos)
        self.current_frame = frame_pos
        self.display_frame()
        
        if self.is_playing:
            interval = int(1000 / self.fps)
            self.timer.start(interval)
            
    def get_video_info(self):
        if self.video_path is None:
            return
            
        info_text = "=" * 50 + "\n"
        info_text += "基本视频信息\n"
        info_text += "=" * 50 + "\n\n"
        
        # 使用OpenCV获取基本信息
        width = int(self.video_capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(self.video_capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fourcc = int(self.video_capture.get(cv2.CAP_PROP_FOURCC))
        
        info_text += f"文件路径: {self.video_path}\n"
        info_text += f"文件大小: {os.path.getsize(self.video_path) / (1024*1024):.2f} MB\n\n"
        info_text += f"分辨率: {width} x {height}\n"
        info_text += f"帧率: {self.fps:.2f} fps\n"
        info_text += f"总帧数: {self.total_frames}\n"
        info_text += f"时长: {self.total_frames / self.fps:.2f} 秒\n"
        info_text += f"编解码器 FourCC: {chr(fourcc & 0xFF)}{chr((fourcc >> 8) & 0xFF)}{chr((fourcc >> 16) & 0xFF)}{chr((fourcc >> 24) & 0xFF)}\n\n"
        
        # 尝试使用ffprobe获取详细信息
        try:
            info_text += "=" * 50 + "\n"
            info_text += "详细编解码信息 (FFprobe)\n"
            info_text += "=" * 50 + "\n\n"
            
            result = subprocess.run(
                ['ffprobe', '-v', 'quiet', '-print_format', 'json', 
                 '-show_format', '-show_streams', self.video_path],
                capture_output=True, text=True, timeout=10
            )
            
            if result.returncode == 0:
                data = json.loads(result.stdout)
                
                # 视频流信息
                for stream in data.get('streams', []):
                    if stream.get('codec_type') == 'video':
                        info_text += "视频流信息:\n"
                        info_text += f"  编解码器: {stream.get('codec_name', 'N/A')}\n"
                        info_text += f"  编解码器完整名称: {stream.get('codec_long_name', 'N/A')}\n"
                        info_text += f"  配置: {stream.get('profile', 'N/A')}\n"
                        info_text += f"  级别: {stream.get('level', 'N/A')}\n"
                        info_text += f"  像素格式: {stream.get('pix_fmt', 'N/A')}\n"
                        info_text += f"  色彩空间: {stream.get('color_space', 'N/A')}\n"
                        info_text += f"  比特率: {int(stream.get('bit_rate', 0)) / 1000:.2f} kbps\n"
                        info_text += f"  平均帧率: {stream.get('avg_frame_rate', 'N/A')}\n"
                        info_text += f"  显示宽高比: {stream.get('display_aspect_ratio', 'N/A')}\n\n"
                    
                    elif stream.get('codec_type') == 'audio':
                        info_text += "音频流信息:\n"
                        info_text += f"  编解码器: {stream.get('codec_name', 'N/A')}\n"
                        info_text += f"  采样率: {stream.get('sample_rate', 'N/A')} Hz\n"
                        info_text += f"  声道: {stream.get('channels', 'N/A')}\n"
                        info_text += f"  比特率: {int(stream.get('bit_rate', 0)) / 1000:.2f} kbps\n\n"
                
                # 格式信息
                fmt = data.get('format', {})
                info_text += "容器格式信息:\n"
                info_text += f"  格式名称: {fmt.get('format_name', 'N/A')}\n"
                info_text += f"  格式完整名称: {fmt.get('format_long_name', 'N/A')}\n"
                info_text += f"  总比特率: {int(fmt.get('bit_rate', 0)) / 1000:.2f} kbps\n"
                
        except subprocess.TimeoutExpired:
            info_text += "FFprobe 超时\n"
        except FileNotFoundError:
            info_text += "未找到 FFprobe 工具\n"
            info_text += "请安装 FFmpeg 以获取详细编解码信息\n"
        except Exception as e:
            info_text += f"获取详细信息时出错: {str(e)}\n"
        
        self.info_text.setText(info_text)
        
    def refresh_video_info(self):
        self.get_video_info()
        
    def closeEvent(self, event):
        if self.video_capture is not None:
            self.video_capture.release()
        event.accept()

def main():
    app = QApplication(sys.argv)
    player = VideoPlayer()
    player.show()
    sys.exit(app.exec_())

if __name__ == '__main__':
    main()

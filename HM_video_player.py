import sys
import os

'''
安装依赖：
pip install opencv-python-headless PyQt5 numpy
'''

os.environ.pop('QT_QPA_PLATFORM_PLUGIN_PATH', None)

import cv2
import numpy as np
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QSlider, QLabel, 
                             QFileDialog, QTextEdit, QSplitter, QComboBox,
                             QSpinBox, QDialog, QFormLayout, QDialogButtonBox)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QImage, QPixmap, QFont
from datetime import timedelta
import subprocess
import json

class YUVConfigDialog(QDialog):
    """YUV文件配置对话框"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("YUV文件配置")
        self.setModal(True)
        
        layout = QFormLayout()
        
        # 分辨率输入
        self.width_spin = QSpinBox()
        self.width_spin.setRange(1, 7680)
        self.width_spin.setValue(832)
        layout.addRow("宽度:", self.width_spin)
        
        self.height_spin = QSpinBox()
        self.height_spin.setRange(1, 4320)
        self.height_spin.setValue(480)
        layout.addRow("高度:", self.height_spin)
        
        # 帧率输入
        self.fps_spin = QSpinBox()
        self.fps_spin.setRange(1, 120)
        self.fps_spin.setValue(60)
        layout.addRow("帧率 (fps):", self.fps_spin)
        
        # YUV格式选择
        self.format_combo = QComboBox()
        self.format_combo.addItems(['YUV420', 'YUV422', 'YUV444'])
        layout.addRow("YUV格式:", self.format_combo)
        
        # 按钮
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)
        
        self.setLayout(layout)
    
    def get_config(self):
        return {
            'width': self.width_spin.value(),
            'height': self.height_spin.value(),
            'fps': self.fps_spin.value(),
            'format': self.format_combo.currentText()
        }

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
        
        # YUV文件相关（参考解码器的YUV处理）
        self.is_yuv_file = False
        self.yuv_config = None
        self.yuv_file_handle = None
        self.yuv_frame_size = 0
        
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
        
        # 选择文件按钮（修改：支持YUV文件）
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
        """修改：支持YUV文件选择"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择视频文件", "", 
            "视频文件 (*.mp4 *.avi *.mkv *.mov *.flv *.wmv *.265 *.264 *.hevc *.h264 *.yuv);;所有文件 (*.*)"
        )
        
        if file_path:
            # 检查是否为YUV文件
            if file_path.lower().endswith('.yuv'):
                # 显示YUV配置对话框
                dialog = YUVConfigDialog(self)
                if dialog.exec_() == QDialog.Accepted:
                    self.yuv_config = dialog.get_config()
                    self.load_yuv_video(file_path)
            else:
                self.load_video(file_path)
    
    def load_yuv_video(self, file_path):
        """加载YUV原始视频文件"""
        # 关闭之前的视频
        self.close_video()
        
        self.video_path = file_path
        self.is_yuv_file = True
        
        try:
            # 打开YUV文件
            self.yuv_file_handle = open(file_path, 'rb')
            
            # 计算帧大小（参考TComPicYuv的逻辑）
            width = self.yuv_config['width']
            height = self.yuv_config['height']
            yuv_format = self.yuv_config['format']
            
            if yuv_format == 'YUV420':
                # Y: width*height, U: width*height/4, V: width*height/4
                self.yuv_frame_size = width * height * 3 // 2
            elif yuv_format == 'YUV422':
                # Y: width*height, U: width*height/2, V: width*height/2
                self.yuv_frame_size = width * height * 2
            elif yuv_format == 'YUV444':
                # Y: width*height, U: width*height, V: width*height
                self.yuv_frame_size = width * height * 3
            
            # 计算总帧数
            file_size = os.path.getsize(file_path)
            self.total_frames = file_size // self.yuv_frame_size
            self.fps = self.yuv_config['fps']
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
            self.display_yuv_frame()
            
            # 获取视频信息
            self.get_video_info()
            
        except Exception as e:
            self.video_label.setText(f"无法打开YUV文件: {str(e)}")
            self.close_video()
    
    def read_yuv_frame(self):
        """读取一帧YUV数据（参考解码器的帧读取）"""
        if not self.yuv_file_handle:
            return None
        
        try:
            # 定位到当前帧
            self.yuv_file_handle.seek(self.current_frame * self.yuv_frame_size)
            
            # 读取数据
            data = self.yuv_file_handle.read(self.yuv_frame_size)
            if len(data) != self.yuv_frame_size:
                return None
            
            return np.frombuffer(data, dtype=np.uint8)
        except:
            return None
    
    def yuv_to_rgb(self, yuv_data):
        """YUV转RGB（参考解码器的色彩空间转换）"""
        width = self.yuv_config['width']
        height = self.yuv_config['height']
        yuv_format = self.yuv_config['format']
        
        if yuv_format == 'YUV420':
            # 分离Y, U, V分量
            y_size = width * height
            u_size = width * height // 4
            
            y = yuv_data[:y_size].reshape((height, width))
            u = yuv_data[y_size:y_size + u_size].reshape((height // 2, width // 2))
            v = yuv_data[y_size + u_size:].reshape((height // 2, width // 2))
            
            # 上采样U和V
            u = cv2.resize(u, (width, height), interpolation=cv2.INTER_LINEAR)
            v = cv2.resize(v, (width, height), interpolation=cv2.INTER_LINEAR)
            
            # 合并为YUV图像
            yuv_img = cv2.merge([y, u, v])
            
            # YUV转RGB
            rgb_img = cv2.cvtColor(yuv_img, cv2.COLOR_YUV2RGB)
            
        elif yuv_format == 'YUV422':
            y_size = width * height
            u_size = width * height // 2
            
            y = yuv_data[:y_size].reshape((height, width))
            u = yuv_data[y_size:y_size + u_size].reshape((height, width // 2))
            v = yuv_data[y_size + u_size:].reshape((height, width // 2))
            
            u = cv2.resize(u, (width, height), interpolation=cv2.INTER_LINEAR)
            v = cv2.resize(v, (width, height), interpolation=cv2.INTER_LINEAR)
            
            yuv_img = cv2.merge([y, u, v])
            rgb_img = cv2.cvtColor(yuv_img, cv2.COLOR_YUV2RGB)
            
        elif yuv_format == 'YUV444':
            y_size = width * height
            
            y = yuv_data[:y_size].reshape((height, width))
            u = yuv_data[y_size:y_size * 2].reshape((height, width))
            v = yuv_data[y_size * 2:].reshape((height, width))
            
            yuv_img = cv2.merge([y, u, v])
            rgb_img = cv2.cvtColor(yuv_img, cv2.COLOR_YUV2RGB)
        
        return rgb_img
    
    def display_yuv_frame(self):
        """显示YUV帧"""
        yuv_data = self.read_yuv_frame()
        if yuv_data is None:
            return
        
        rgb_frame = self.yuv_to_rgb(yuv_data)
        self.display_current_frame(rgb_frame)
        self.update_time_label()
            
    def load_video(self, file_path):
        """加载容器格式视频"""
        # 关闭之前的视频
        self.close_video()
        
        self.video_path = file_path
        self.is_yuv_file = False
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
    
    def close_video(self):
        """统一关闭视频资源"""
        if self.video_capture is not None:
            self.video_capture.release()
            self.video_capture = None
        
        if self.yuv_file_handle is not None:
            self.yuv_file_handle.close()
            self.yuv_file_handle = None
            
    def toggle_play(self):
        if self.is_playing:
            self.pause_video()
        else:
            self.play_video()
            
    def play_video(self):
        if self.video_capture is None and not self.is_yuv_file:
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
        self.current_frame = 0
        self.progress_slider.setValue(0)
        
        if self.is_yuv_file:
            self.display_yuv_frame()
        else:
            if self.video_capture is not None:
                self.video_capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
                self.display_frame()
            
    def update_frame(self):
        """支持YUV帧更新"""
        if self.is_yuv_file:
            if self.current_frame < self.total_frames - 1:
                self.current_frame += 1
                self.progress_slider.setValue(self.current_frame)
                self.display_yuv_frame()
            else:
                self.stop_video()
        else:
            if self.video_capture is None:
                return
                
            ret, frame = self.video_capture.read()
            if ret:
                self.current_frame = int(self.video_capture.get(cv2.CAP_PROP_POS_FRAMES))
                self.progress_slider.setValue(self.current_frame)
                self.display_current_frame(frame)
                self.update_time_label()
            else:
                self.stop_video()
            
    def display_frame(self):
        if self.video_capture is None:
            return
            
        ret, frame = self.video_capture.read()
        if ret:
            self.display_current_frame(frame)
            self.update_time_label()
            
    def display_current_frame(self, frame):
        # 转换颜色空间（如果需要）
        if len(frame.shape) == 3 and frame.shape[2] == 3:
            if not self.is_yuv_file:  # OpenCV读取的是BGR
                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        
        # 获取标签大小
        label_size = self.video_label.size()
        
        # 转换为QImage
        h, w = frame.shape[:2]
        if len(frame.shape) == 3:
            bytes_per_line = 3 * w
            q_img = QImage(frame.data, w, h, bytes_per_line, QImage.Format_RGB888)
        else:
            bytes_per_line = w
            q_img = QImage(frame.data, w, h, bytes_per_line, QImage.Format_Grayscale8)
        
        # 缩放图像以适应标签
        pixmap = QPixmap.fromImage(q_img)
        scaled_pixmap = pixmap.scaled(label_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        
        self.video_label.setPixmap(scaled_pixmap)
        
    def update_time_label(self):
        current_time = self.current_frame / self.fps
        total_time = self.total_frames / self.fps
        
        current_str = str(timedelta(seconds=int(current_time))).split('.')[0]
        total_str = str(timedelta(seconds=int(total_time))).split('.')[0]
        
        if len(current_str.split(':')[0]) == 1:
            current_str = '0' + current_str
        if len(total_str.split(':')[0]) == 1:
            total_str = '0' + total_str
            
        self.time_label.setText(f"{current_str} / {total_str}")
        
    def slider_pressed(self):
        if self.is_playing:
            self.timer.stop()
            
    def slider_released(self):
        """支持YUV文件跳转"""
        frame_pos = self.progress_slider.value()
        self.current_frame = frame_pos
        
        if self.is_yuv_file:
            self.display_yuv_frame()
        else:
            if self.video_capture is not None:
                self.video_capture.set(cv2.CAP_PROP_POS_FRAMES, frame_pos)
                self.display_frame()
        
        if self.is_playing:
            interval = int(1000 / self.fps)
            self.timer.start(interval)
            
    def get_video_info(self):
        """支持YUV文件信息显示"""
        if self.video_path is None:
            return
            
        info_text = "=" * 50 + "\n"
        info_text += "基本视频信息\n"
        info_text += "=" * 50 + "\n\n"
        
        info_text += f"文件路径: {self.video_path}\n"
        info_text += f"文件大小: {os.path.getsize(self.video_path) / (1024*1024):.2f} MB\n\n"
        
        if self.is_yuv_file:
            # YUV文件信息
            info_text += f"文件类型: YUV原始视频流\n"
            info_text += f"分辨率: {self.yuv_config['width']} x {self.yuv_config['height']}\n"
            info_text += f"帧率: {self.fps:.2f} fps\n"
            info_text += f"总帧数: {self.total_frames}\n"
            info_text += f"时长: {self.total_frames / self.fps:.2f} 秒\n"
            info_text += f"YUV格式: {self.yuv_config['format']}\n"
            info_text += f"每帧大小: {self.yuv_frame_size} 字节\n\n"
            info_text += "注意: YUV文件是未压缩的原始像素数据\n"
            info_text += "      需要手动指定分辨率、帧率和格式参数\n"
        else:
            # 容器格式视频信息
            width = int(self.video_capture.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(self.video_capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fourcc = int(self.video_capture.get(cv2.CAP_PROP_FOURCC))
            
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
                    
                    for stream in data.get('streams', []):
                        if stream.get('codec_type') == 'video':
                            info_text += "视频流信息:\n"
                            info_text += f"  编解码器: {stream.get('codec_name', 'N/A')}\n"
                            info_text += f"  编解码器完整名称: {stream.get('codec_long_name', 'N/A')}\n"
                            info_text += f"  配置: {stream.get('profile', 'N/A')}\n"
                            info_text += f"  级别: {stream.get('level', 'N/A')}\n"
                            info_text += f"  像素格式: {stream.get('pix_fmt', 'N/A')}\n"
                            info_text += f"  色彩空间: {stream.get('color_space', 'N/A')}\n"
                            info_text += f"  比特率: {int(stream.get('bit_rate', 0)) / 1000:.2f} kbps\n\n"
                        
                        elif stream.get('codec_type') == 'audio':
                            info_text += "音频流信息:\n"
                            info_text += f"  编解码器: {stream.get('codec_name', 'N/A')}\n"
                            info_text += f"  采样率: {stream.get('sample_rate', 'N/A')} Hz\n"
                            info_text += f"  声道: {stream.get('channels', 'N/A')}\n\n"
                    
                    fmt = data.get('format', {})
                    info_text += "容器格式信息:\n"
                    info_text += f"  格式名称: {fmt.get('format_name', 'N/A')}\n"
                    info_text += f"  格式完整名称: {fmt.get('format_long_name', 'N/A')}\n"
                    
            except subprocess.TimeoutExpired:
                info_text += "FFprobe 超时\n"
            except FileNotFoundError:
                info_text += "未找到 FFprobe 工具\n"
            except Exception as e:
                info_text += f"获取详细信息时出错: {str(e)}\n"
        
        self.info_text.setText(info_text)
        
    def refresh_video_info(self):
        self.get_video_info()
        
    def closeEvent(self, event):
        self.close_video()
        event.accept()

def main():
    app = QApplication(sys.argv)
    player = VideoPlayer()
    player.show()
    sys.exit(app.exec_())

if __name__ == '__main__':
    main()

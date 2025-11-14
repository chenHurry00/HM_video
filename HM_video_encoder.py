#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
视频编码器 - 基于HEVC编码参考实现
参考: TAppEncTop.cpp
支持真实视频编码 + YUV格式支持
"""

import sys
import os
import time
import subprocess
import numpy as np
import cv2
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QLabel, QSpinBox, 
                             QDoubleSpinBox, QProgressBar, QTableWidget, 
                             QTableWidgetItem, QGroupBox, QGridLayout, QComboBox,
                             QSplitter, QMessageBox, QFileDialog, QLineEdit)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QFont
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure


class YUVHandler:
    """YUV文件处理类 - 参考TAppEncTop.cpp的YUV处理逻辑"""
    
    @staticmethod
    def read_yuv_frame(file_handle, width, height, chroma_format='420'):
        """
        读取一帧YUV数据
        参考TAppEncTop.cpp中的YUV读取逻辑
        
        支持的色度格式:
        - 420: 4:2:0 (U和V采样为Y的1/4)
        - 422: 4:2:2 (U和V采样为Y的1/2)
        - 444: 4:4:4 (U和V采样与Y相同)
        """
        # 计算各通道的大小
        y_size = width * height
        
        if chroma_format == '420':
            uv_width = width // 2
            uv_height = height // 2
        elif chroma_format == '422':
            uv_width = width // 2
            uv_height = height
        elif chroma_format == '444':
            uv_width = width
            uv_height = height
        else:
            raise ValueError(f"不支持的色度格式: {chroma_format}")
        
        uv_size = uv_width * uv_height
        
        # 读取Y通道
        y_data = np.frombuffer(file_handle.read(y_size), dtype=np.uint8)
        if len(y_data) != y_size:
            return None
        
        # 读取U通道
        u_data = np.frombuffer(file_handle.read(uv_size), dtype=np.uint8)
        if len(u_data) != uv_size:
            return None
        
        # 读取V通道
        v_data = np.frombuffer(file_handle.read(uv_size), dtype=np.uint8)
        if len(v_data) != uv_size:
            return None
        
        # 重塑数据
        y_plane = y_data.reshape((height, width))
        u_plane = u_data.reshape((uv_height, uv_width))
        v_plane = v_data.reshape((uv_height, uv_width))
        
        return y_plane, u_plane, v_plane
    
    @staticmethod
    def write_yuv_frame(file_handle, y_plane, u_plane, v_plane):
        """
        写入一帧YUV数据
        参考TAppEncTop.cpp中的YUV写入逻辑
        """
        file_handle.write(y_plane.tobytes())
        file_handle.write(u_plane.tobytes())
        file_handle.write(v_plane.tobytes())
    
    @staticmethod
    def yuv_to_bgr(y_plane, u_plane, v_plane, chroma_format='420'):
        """
        将YUV平面数据转换为BGR图像
        参考OpenCV的色彩空间转换
        """
        height, width = y_plane.shape
        
        # 上采样U和V通道到与Y相同的大小
        if chroma_format == '420':
            u_plane = cv2.resize(u_plane, (width, height), interpolation=cv2.INTER_LINEAR)
            v_plane = cv2.resize(v_plane, (width, height), interpolation=cv2.INTER_LINEAR)
        elif chroma_format == '422':
            u_plane = cv2.resize(u_plane, (width, height), interpolation=cv2.INTER_LINEAR)
            v_plane = cv2.resize(v_plane, (width, height), interpolation=cv2.INTER_LINEAR)
        
        # 合并YUV通道
        yuv_image = cv2.merge([y_plane, u_plane, v_plane])
        
        # 转换为BGR
        bgr_image = cv2.cvtColor(yuv_image, cv2.COLOR_YUV2BGR)
        
        return bgr_image
    
    @staticmethod
    def bgr_to_yuv(bgr_image, chroma_format='420'):
        """
        将BGR图像转换为YUV平面数据
        """
        yuv_image = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2YUV)
        y_plane, u_plane, v_plane = cv2.split(yuv_image)
        
        height, width = y_plane.shape
        
        # 下采样U和V通道
        if chroma_format == '420':
            u_plane = cv2.resize(u_plane, (width // 2, height // 2), interpolation=cv2.INTER_LINEAR)
            v_plane = cv2.resize(v_plane, (width // 2, height // 2), interpolation=cv2.INTER_LINEAR)
        elif chroma_format == '422':
            u_plane = cv2.resize(u_plane, (width // 2, height), interpolation=cv2.INTER_LINEAR)
            v_plane = cv2.resize(v_plane, (width // 2, height), interpolation=cv2.INTER_LINEAR)
        
        return y_plane, u_plane, v_plane
    
    @staticmethod
    def get_yuv_frame_size(width, height, chroma_format='420'):
        """计算一帧YUV数据的大小（字节）"""
        y_size = width * height
        
        if chroma_format == '420':
            uv_size = (width // 2) * (height // 2) * 2
        elif chroma_format == '422':
            uv_size = (width // 2) * height * 2
        elif chroma_format == '444':
            uv_size = width * height * 2
        else:
            raise ValueError(f"不支持的色度格式: {chroma_format}")
        
        return y_size + uv_size


class VideoEncoder:
    """视频编码器核心类 - 真实HEVC/H.265编码，支持YUV格式"""
    
    def __init__(self, input_file, output_file, qp=28, preset='medium', 
                 input_format='auto', output_format='auto', 
                 width=None, height=None, fps=None, chroma_format='420'):
        self.input_file = input_file
        self.output_file = output_file
        self.qp = qp
        self.preset = preset
        self.input_format = input_format
        self.output_format = output_format
        self.chroma_format = chroma_format
        
        # 自动检测输入格式
        if self.input_format == 'auto':
            ext = os.path.splitext(input_file)[1].lower()
            self.input_format = 'yuv' if ext == '.yuv' else 'video'
        
        # 自动检测输出格式
        if self.output_format == 'auto':
            ext = os.path.splitext(output_file)[1].lower()
            self.output_format = 'yuv' if ext == '.yuv' else 'video'
        
        # 视频信息
        if self.input_format == 'yuv':
            # YUV文件需要手动指定参数
            if not all([width, height, fps]):
                raise ValueError("YUV输入需要指定width, height和fps参数")
            self.width = width
            self.height = height
            self.fps = fps
            
            # 计算总帧数
            file_size = os.path.getsize(input_file)
            frame_size = YUVHandler.get_yuv_frame_size(width, height, chroma_format)
            self.total_frames = file_size // frame_size
        else:
            # 从视频文件读取信息
            self.cap = cv2.VideoCapture(input_file)
            self.width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            self.height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            self.fps = self.cap.get(cv2.CAP_PROP_FPS)
            self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        
        # 编码统计数据
        self.frame_data = []
        self.original_frames = []
        
        # 临时文件（用于YUV转换）
        self.temp_video = None
        self.temp_yuv = None
    
    def calculate_psnr(self, y1, u1, v1, y2, u2, v2):
        """
        计算真实PSNR值
        参考TAppEncTop.cpp中的PSNR计算
        """
        def psnr_channel(orig, comp):
            if orig.shape != comp.shape:
                comp = cv2.resize(comp, (orig.shape[1], orig.shape[0]))
            mse = np.mean((orig.astype(float) - comp.astype(float)) ** 2)
            if mse == 0:
                return 100.0
            max_pixel = 255.0
            psnr = 20 * np.log10(max_pixel / np.sqrt(mse))
            return psnr
        
        psnr_y = psnr_channel(y1, y2)
        psnr_u = psnr_channel(u1, u2)
        psnr_v = psnr_channel(v1, v2)
        
        return psnr_y, psnr_u, psnr_v
    
    def encode_video(self, progress_callback=None):
        """
        使用FFmpeg进行真实的HEVC编码
        支持YUV输入和输出
        """
        # 根据输入输出格式构建FFmpeg命令
        if self.input_format == 'yuv':
            # YUV输入
            pix_fmt = f'yuv{self.chroma_format}p'
            
            # 第一步：YUV -> H.265编码的MP4（或直接YUV）
            if self.output_format == 'yuv':
                # 创建临时MP4文件
                self.temp_video = self.output_file.replace('.yuv', '_temp.mp4')
                output_file = self.temp_video
            else:
                output_file = self.output_file
            
            cmd = [
                'ffmpeg', '-y',
                '-f', 'rawvideo',
                '-pix_fmt', pix_fmt,
                '-s', f'{self.width}x{self.height}',
                '-r', str(self.fps),
                '-i', self.input_file,
                '-c:v', 'libx265',
                '-preset', self.preset,
                '-x265-params', f'qp={self.qp}:log-level=error',
                output_file
            ]
        else:
            # 视频输入
            if self.output_format == 'yuv':
                # 创建临时MP4文件
                self.temp_video = self.output_file.replace('.yuv', '_temp.mp4')
                output_file = self.temp_video
            else:
                output_file = self.output_file
            
            cmd = [
                'ffmpeg', '-y',
                '-i', self.input_file,
                '-c:v', 'libx265',
                '-preset', self.preset,
                '-x265-params', f'qp={self.qp}:log-level=error',
                output_file
            ]
        
        # 执行编码
        start_time = time.time()
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True
        )
        
        stdout, stderr = process.communicate()
        encoding_time = time.time() - start_time
        
        if process.returncode != 0:
            raise Exception(f"编码失败: {stderr}")
        
        # 如果输出格式是YUV，转换MP4到YUV
        if self.output_format == 'yuv':
            pix_fmt = f'yuv{self.chroma_format}p'
            cmd = [
                'ffmpeg', '-y',
                '-i', self.temp_video,
                '-f', 'rawvideo',
                '-pix_fmt', pix_fmt,
                self.output_file
            ]
            
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True
            )
            
            stdout, stderr = process.communicate()
            
            if process.returncode != 0:
                raise Exception(f"YUV转换失败: {stderr}")
        
        return encoding_time
    
    def analyze_frames(self, progress_callback=None):
        """
        分析编码前后的帧，计算PSNR
        支持YUV格式
        """
        if self.input_format == 'yuv':
            self._analyze_yuv_frames(progress_callback)
        else:
            self._analyze_video_frames(progress_callback)
    
    def _analyze_yuv_frames(self, progress_callback=None):
        """分析YUV格式的编码质量"""
        # 打开原始YUV文件
        input_yuv = open(self.input_file, 'rb')
        
        # 打开编码后的文件
        if self.output_format == 'yuv':
            output_yuv = open(self.output_file, 'rb')
        else:
            # 需要先将编码后的视频转换为YUV
            self.temp_yuv = self.output_file.replace(os.path.splitext(self.output_file)[1], '_temp.yuv')
            pix_fmt = f'yuv{self.chroma_format}p'
            cmd = [
                'ffmpeg', '-y',
                '-i', self.output_file,
                '-f', 'rawvideo',
                '-pix_fmt', pix_fmt,
                self.temp_yuv
            ]
            subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
            output_yuv = open(self.temp_yuv, 'rb')
        
        frame_idx = 0
        while frame_idx < self.total_frames:
            # 读取原始帧
            yuv_orig = YUVHandler.read_yuv_frame(
                input_yuv, self.width, self.height, self.chroma_format
            )
            
            # 读取编码后的帧
            yuv_enc = YUVHandler.read_yuv_frame(
                output_yuv, self.width, self.height, self.chroma_format
            )
            
            if yuv_orig is None or yuv_enc is None:
                break
            
            y_orig, u_orig, v_orig = yuv_orig
            y_enc, u_enc, v_enc = yuv_enc
            
            # 计算PSNR
            psnr_y, psnr_u, psnr_v = self.calculate_psnr(
                y_orig, u_orig, v_orig,
                y_enc, u_enc, v_enc
            )
            
            # 估算帧类型和码率
            frame_type = self.estimate_frame_type(frame_idx)
            
            # 记录帧信息
            frame_info = {
                'poc': frame_idx,
                'type': frame_type,
                'qp': self.qp,
                'psnr_y': psnr_y,
                'psnr_u': psnr_u,
                'psnr_v': psnr_v,
                'bits': 0,
                'time': 0
            }
            
            self.frame_data.append(frame_info)
            
            if progress_callback:
                progress = int((frame_idx + 1) / self.total_frames * 100)
                progress_callback(progress, frame_info)
            
            frame_idx += 1
        
        input_yuv.close()
        output_yuv.close()
        
        # 计算每帧的平均比特数
        output_file = self.output_file if self.output_format == 'yuv' else self.temp_video
        if output_file and os.path.exists(output_file):
            output_size = os.path.getsize(output_file) * 8
            avg_bits = output_size / len(self.frame_data) if self.frame_data else 0
            
            for frame in self.frame_data:
                if frame['type'] == 'I':
                    frame['bits'] = int(avg_bits * 2.5)
                elif frame['type'] == 'P':
                    frame['bits'] = int(avg_bits * 1.2)
                else:
                    frame['bits'] = int(avg_bits * 0.8)
        
        # 清理临时文件
        if self.temp_yuv and os.path.exists(self.temp_yuv):
            os.remove(self.temp_yuv)
    
    def _analyze_video_frames(self, progress_callback=None):
        """分析视频格式的编码质量"""
        # 读取原始视频
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        
        # 读取编码后的视频
        if self.output_format == 'yuv':
            cap_encoded = cv2.VideoCapture(self.temp_video)
        else:
            cap_encoded = cv2.VideoCapture(self.output_file)
        
        frame_idx = 0
        while True:
            ret_orig, frame_orig = self.cap.read()
            ret_enc, frame_enc = cap_encoded.read()
            
            if not ret_orig or not ret_enc:
                break
            
            # 转换为YUV并计算PSNR
            y_orig, u_orig, v_orig = YUVHandler.bgr_to_yuv(frame_orig, self.chroma_format)
            y_enc, u_enc, v_enc = YUVHandler.bgr_to_yuv(frame_enc, self.chroma_format)
            
            psnr_y, psnr_u, psnr_v = self.calculate_psnr(
                y_orig, u_orig, v_orig,
                y_enc, u_enc, v_enc
            )
            
            # 估算帧类型和码率
            frame_type = self.estimate_frame_type(frame_idx)
            
            # 记录帧信息
            frame_info = {
                'poc': frame_idx,
                'type': frame_type,
                'qp': self.qp,
                'psnr_y': psnr_y,
                'psnr_u': psnr_u,
                'psnr_v': psnr_v,
                'bits': 0,
                'time': 0
            }
            
            self.frame_data.append(frame_info)
            
            if progress_callback:
                progress = int((frame_idx + 1) / self.total_frames * 100)
                progress_callback(progress, frame_info)
            
            frame_idx += 1
        
        # 计算每帧的平均比特数
        output_file = self.output_file if self.output_format != 'yuv' else self.temp_video
        output_size = os.path.getsize(output_file) * 8 if os.path.exists(output_file) else 0
        avg_bits = output_size / len(self.frame_data) if self.frame_data else 0
        
        for frame in self.frame_data:
            if frame['type'] == 'I':
                frame['bits'] = int(avg_bits * 2.5)
            elif frame['type'] == 'P':
                frame['bits'] = int(avg_bits * 1.2)
            else:
                frame['bits'] = int(avg_bits * 0.8)
        
        cap_encoded.release()
        if hasattr(self, 'cap'):
            self.cap.release()
        
        # 清理临时文件
        if self.temp_video and os.path.exists(self.temp_video):
            os.remove(self.temp_video)
    
    def estimate_frame_type(self, frame_idx):
        """估算帧类型（基于GOP结构）"""
        gop_size = 30
        
        if frame_idx % gop_size == 0:
            return 'I'
        elif frame_idx % 3 == 0:
            return 'P'
        else:
            return 'B'
    
    def get_statistics(self):
        """获取编码统计信息"""
        if not self.frame_data:
            return {}
        
        avg_psnr_y = sum(f['psnr_y'] for f in self.frame_data) / len(self.frame_data)
        avg_psnr_u = sum(f['psnr_u'] for f in self.frame_data) / len(self.frame_data)
        avg_psnr_v = sum(f['psnr_v'] for f in self.frame_data) / len(self.frame_data)
        total_bits = sum(f['bits'] for f in self.frame_data)
        
        # 获取输出文件大小
        output_size = os.path.getsize(self.output_file) if os.path.exists(self.output_file) else 0
        
        # 计算视频时长
        duration = self.total_frames / self.fps if self.fps > 0 else 0
        bitrate_kbps = (total_bits / 1000) / duration if duration > 0 else 0
        
        return {
            'total_frames': len(self.frame_data),
            'avg_psnr_y': avg_psnr_y,
            'avg_psnr_u': avg_psnr_u,
            'avg_psnr_v': avg_psnr_v,
            'total_bytes': output_size,
            'bitrate_kbps': bitrate_kbps,
            'duration': duration,
            'chroma_format': self.chroma_format
        }


class EncodingThread(QThread):
    """编码线程 - 在后台执行真实编码任务"""
    
    progress_signal = pyqtSignal(int, dict)
    finished_signal = pyqtSignal(list, dict)
    error_signal = pyqtSignal(str)
    encoding_signal = pyqtSignal(str)
    
    def __init__(self, encoder):
        super().__init__()
        self.encoder = encoder
        self._is_running = True
        
    def run(self):
        """执行编码"""
        try:
            # 阶段1: 编码视频
            self.encoding_signal.emit("正在编码视频...")
            encoding_time = self.encoder.encode_video()
            
            if not self._is_running:
                return
            
            # 阶段2: 分析帧质量
            self.encoding_signal.emit("正在分析视频质量...")
            self.encoder.analyze_frames(
                progress_callback=lambda p, f: self.progress_signal.emit(p, f) if self._is_running else None
            )
            
            if not self._is_running:
                return
            
            # 获取统计信息
            stats = self.encoder.get_statistics()
            stats['encoding_time'] = encoding_time
            
            self.finished_signal.emit(self.encoder.frame_data, stats)
            
        except Exception as e:
            import traceback
            error_msg = f"{str(e)}\n\n{traceback.format_exc()}"
            self.error_signal.emit(error_msg)
    
    def stop(self):
        """停止编码"""
        self._is_running = False


class PlotCanvas(FigureCanvas):
    """图表画布 - 显示YPSNR曲线"""
    
    def __init__(self, parent=None, width=8, height=5):
        fig = Figure(figsize=(width, height), dpi=100)
        self.axes = fig.add_subplot(111)
        super().__init__(fig)
        self.setParent(parent)
        
        # 设置图表样式
        self.axes.set_facecolor('#f8f9fa')
        self.figure.patch.set_facecolor('white')
        
    def plot_psnr(self, frame_data):
        """绘制PSNR曲线"""
        if not frame_data:
            return
        
        self.axes.clear()
        
        # 提取数据
        frames = [f['poc'] for f in frame_data]
        psnr_y = [f['psnr_y'] for f in frame_data]
        psnr_u = [f['psnr_u'] for f in frame_data]
        psnr_v = [f['psnr_v'] for f in frame_data]
        
        # 绘制YPSNR曲线
        self.axes.plot(frames, psnr_y, 'b-', linewidth=2, label='Y-PSNR', alpha=0.8)
        self.axes.plot(frames, psnr_u, 'g--', linewidth=1.5, label='U-PSNR', alpha=0.6)
        self.axes.plot(frames, psnr_v, 'r--', linewidth=1.5, label='V-PSNR', alpha=0.6)
        
        # 标记I帧
        i_frames = [f['poc'] for f in frame_data if f['type'] == 'I']
        i_psnr = [f['psnr_y'] for f in frame_data if f['type'] == 'I']
        self.axes.scatter(i_frames, i_psnr, c='red', marker='o', s=50, 
                         label='I-Frame', zorder=5, alpha=0.7)
        
        # 设置标签和标题
        self.axes.set_xlabel('Frame', fontsize=12, fontweight='bold')
        self.axes.set_ylabel('PSNR (dB)', fontsize=12, fontweight='bold')
        self.axes.set_title('Video Encoding Quality Analysis', fontsize=14, fontweight='bold', pad=20)
        self.axes.legend(loc='best', framealpha=0.9)
        self.axes.grid(True, alpha=0.3, linestyle='--')
        
        # 设置Y轴范围
        if psnr_y:
            min_psnr = min(min(psnr_y), min(psnr_u), min(psnr_v))
            max_psnr = max(max(psnr_y), max(psnr_u), max(psnr_v))
            margin = (max_psnr - min_psnr) * 0.1
            self.axes.set_ylim(min_psnr - margin, max_psnr + margin)
        
        self.figure.tight_layout()
        self.draw()


class VideoEncoderGUI(QMainWindow):
    """视频编码器GUI - 主窗口"""
    
    def __init__(self):
        super().__init__()
        self.encoder = None
        self.encoding_thread = None
        self.frame_data = []
        
        self.init_ui()
    
    def init_ui(self):
        """初始化UI"""
        self.setWindowTitle('视频编码器 - HEVC/H.265')
        self.setGeometry(100, 100, 1400, 900)
        
        # 创建中央部件和主布局
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        
        # 创建左右分割器
        splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(splitter)
        
        # 左侧控制面板
        left_panel = self.create_control_panel()
        splitter.addWidget(left_panel)
        
        # 右侧结果显示
        right_panel = self.create_result_panel()
        splitter.addWidget(right_panel)
        
        # 设置分割比例
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        
        # 创建状态栏
        self.statusBar().showMessage('就绪')
    
    def create_control_panel(self):
        """创建左侧控制面板"""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setSpacing(15)
        
        # === 文件选择组 ===
        file_group = QGroupBox('文件选择')
        file_layout = QGridLayout()
        
        # 输入文件
        file_layout.addWidget(QLabel('输入文件:'), 0, 0)
        self.input_path_edit = QLineEdit()
        self.input_path_edit.setPlaceholderText('选择输入视频或YUV文件...')
        file_layout.addWidget(self.input_path_edit, 0, 1)
        self.input_btn = QPushButton('浏览')
        self.input_btn.clicked.connect(self.select_input_file)
        file_layout.addWidget(self.input_btn, 0, 2)
        
        # 输出文件
        file_layout.addWidget(QLabel('输出文件:'), 1, 0)
        self.output_path_edit = QLineEdit()
        self.output_path_edit.setPlaceholderText('设置输出文件路径...')
        file_layout.addWidget(self.output_path_edit, 1, 1)
        self.output_btn = QPushButton('浏览')
        self.output_btn.clicked.connect(self.select_output_path)
        file_layout.addWidget(self.output_btn, 1, 2)
        
        file_group.setLayout(file_layout)
        layout.addWidget(file_group)
        
        # === YUV参数组 ===
        yuv_group = QGroupBox('YUV参数 (仅YUV输入需要)')
        yuv_layout = QGridLayout()
        
        # 宽度
        yuv_layout.addWidget(QLabel('宽度:'), 0, 0)
        self.width_spin = QSpinBox()
        self.width_spin.setRange(1, 7680)
        self.width_spin.setValue(1920)
        self.width_spin.setSingleStep(2)
        yuv_layout.addWidget(self.width_spin, 0, 1)
        
        # 高度
        yuv_layout.addWidget(QLabel('高度:'), 1, 0)
        self.height_spin = QSpinBox()
        self.height_spin.setRange(1, 4320)
        self.height_spin.setValue(1080)
        self.height_spin.setSingleStep(2)
        yuv_layout.addWidget(self.height_spin, 1, 1)
        
        # 帧率
        yuv_layout.addWidget(QLabel('帧率:'), 2, 0)
        self.fps_spin = QDoubleSpinBox()
        self.fps_spin.setRange(1, 120)
        self.fps_spin.setValue(30)
        self.fps_spin.setDecimals(2)
        yuv_layout.addWidget(self.fps_spin, 2, 1)
        
        # 色度格式
        yuv_layout.addWidget(QLabel('色度格式:'), 3, 0)
        self.chroma_combo = QComboBox()
        self.chroma_combo.addItems(['420', '422', '444'])
        self.chroma_combo.setToolTip('4:2:0 - 标准格式\n4:2:2 - 专业格式\n4:4:4 - 最高质量')
        yuv_layout.addWidget(self.chroma_combo, 3, 1)
        
        yuv_group.setLayout(yuv_layout)
        layout.addWidget(yuv_group)
        
        # === 编码参数组 ===
        encode_group = QGroupBox('编码参数')
        encode_layout = QGridLayout()
        
        # QP值
        encode_layout.addWidget(QLabel('QP值:'), 0, 0)
        self.qp_spin = QSpinBox()
        self.qp_spin.setRange(0, 51)
        self.qp_spin.setValue(28)
        self.qp_spin.setToolTip('量化参数: 0(无损) - 51(最高压缩)\n推荐: 23-28')
        encode_layout.addWidget(self.qp_spin, 0, 1)
        
        # 预设
        encode_layout.addWidget(QLabel('编码预设:'), 1, 0)
        self.preset_combo = QComboBox()
        self.preset_combo.addItems(['ultrafast', 'superfast', 'veryfast', 'faster', 
                                   'fast', 'medium', 'slow', 'slower', 'veryslow'])
        self.preset_combo.setCurrentText('medium')
        self.preset_combo.setToolTip('编码速度预设\nmedium: 平衡速度和质量\nslow/slower: 更好质量，更慢速度')
        encode_layout.addWidget(self.preset_combo, 1, 1)
        
        encode_group.setLayout(encode_layout)
        layout.addWidget(encode_group)
        
        # === 视频信息显示 ===
        info_group = QGroupBox('视频信息')
        info_layout = QVBoxLayout()
        self.video_info_label = QLabel('未加载视频')
        self.video_info_label.setWordWrap(True)
        self.video_info_label.setStyleSheet("""
            QLabel {
                padding: 10px;
                background-color: #e9ecef;
                border-radius: 5px;
                font-family: monospace;
            }
        """)
        info_layout.addWidget(self.video_info_label)
        info_group.setLayout(info_layout)
        layout.addWidget(info_group)
        
        # === 控制按钮 ===
        button_layout = QHBoxLayout()
        
        self.encode_btn = QPushButton('开始编码')
        self.encode_btn.setEnabled(False)
        self.encode_btn.clicked.connect(self.start_encoding)
        self.encode_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                color: white;
                font-size: 14px;
                font-weight: bold;
                padding: 10px;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #218838;
            }
            QPushButton:disabled {
                background-color: #6c757d;
            }
        """)
        button_layout.addWidget(self.encode_btn)
        
        self.stop_btn = QPushButton('停止')
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_encoding)
        self.stop_btn.setStyleSheet("""
            QPushButton {
                background-color: #dc3545;
                color: white;
                font-size: 14px;
                font-weight: bold;
                padding: 10px;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #c82333;
            }
            QPushButton:disabled {
                background-color: #6c757d;
            }
        """)
        button_layout.addWidget(self.stop_btn)
        
        layout.addLayout(button_layout)
        
        # === 进度显示 ===
        progress_group = QGroupBox('编码进度')
        progress_layout = QVBoxLayout()
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        progress_layout.addWidget(self.progress_bar)
        
        self.status_label = QLabel('等待开始...')
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet("""
            QLabel {
                background-color: #e9ecef;
                padding: 8px;
                border-radius: 4px;
                font-weight: bold;
            }
        """)
        progress_layout.addWidget(self.status_label)
        
        progress_group.setLayout(progress_layout)
        layout.addWidget(progress_group)
        
        # === 统计信息 ===
        stats_group = QGroupBox('编码统计')
        stats_layout = QVBoxLayout()
        self.stats_label = QLabel('等待编码完成...')
        self.stats_label.setWordWrap(True)
        self.stats_label.setStyleSheet("""
            QLabel {
                padding: 10px;
                background-color: #e9ecef;
                border-radius: 5px;
                font-family: monospace;
            }
        """)
        stats_layout.addWidget(self.stats_label)
        stats_group.setLayout(stats_layout)
        layout.addWidget(stats_group)
        
        # 添加弹性空间
        layout.addStretch()
        
        return panel
    
    def create_result_panel(self):
        """创建右侧结果显示面板"""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        
        # === PSNR图表 ===
        chart_group = QGroupBox('PSNR质量分析图')
        chart_layout = QVBoxLayout()
        self.plot_canvas = PlotCanvas(self, width=8, height=5)
        chart_layout.addWidget(self.plot_canvas)
        chart_group.setLayout(chart_layout)
        layout.addWidget(chart_group, stretch=2)
        
        # === 帧信息表格 ===
        table_group = QGroupBox('帧详细信息')
        table_layout = QVBoxLayout()
        
        self.table = QTableWidget()
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels([
            'POC', 'SLICE', 'QP', 'YPSNR', 'UPSNR', 'VPSNR', 'Bits', 'Time(s)'
        ])
        
        # 设置表格样式
        self.table.setAlternatingRowColors(True)
        self.table.setStyleSheet("""
            QTableWidget {
                gridline-color: #d0d0d0;
                background-color: white;
            }
            QTableWidget::item {
                padding: 5px;
            }
            QHeaderView::section {
                background-color: #343a40;
                color: white;
                padding: 8px;
                font-weight: bold;
            }
        """)
        
        # 设置列宽
        header = self.table.horizontalHeader()
        for i in range(8):
            header.setSectionResizeMode(i, header.Stretch if i < 2 else header.ResizeToContents)
        
        table_layout.addWidget(self.table)
        table_group.setLayout(table_layout)
        layout.addWidget(table_group, stretch=1)
        
        return panel
    
    def select_input_file(self):
        """选择输入文件"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择输入文件",
            "",
            "视频文件 (*.mp4 *.avi *.mov *.mkv);;YUV文件 (*.yuv);;所有文件 (*.*)"
        )
        
        if file_path:
            self.input_path_edit.setText(file_path)
            
            # 尝试读取视频信息
            try:
                ext = os.path.splitext(file_path)[1].lower()
                
                if ext == '.yuv':
                    # YUV文件，显示需要手动设置参数
                    file_size = os.path.getsize(file_path)
                    info_text = f"""
输入格式: YUV原始数据
文件大小: {file_size / (1024*1024):.2f} MB

请在左侧设置YUV参数:
- 宽度、高度、帧率、色度格式
                    """.strip()
                    self.video_info_label.setText(info_text)
                else:
                    # 视频文件，自动读取信息
                    cap = cv2.VideoCapture(file_path)
                    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                    fps = cap.get(cv2.CAP_PROP_FPS)
                    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                    duration = frame_count / fps if fps > 0 else 0
                    cap.release()
                    
                    info_text = f"""
输入格式: 视频文件 ({ext[1:].upper()})
分辨率: {width}x{height}
帧率: {fps:.2f} fps
总帧数: {frame_count}
时长: {duration:.2f} 秒
                    """.strip()
                    self.video_info_label.setText(info_text)
                
                # 自动设置输出路径
                if not self.output_path_edit.text():
                    base_name = os.path.splitext(file_path)[0]
                    if ext == '.yuv':
                        self.output_path_edit.setText(f"{base_name}_encoded.yuv")
                    else:
                        self.output_path_edit.setText(f"{base_name}_encoded.mp4")
                
                # 启用编码按钮
                self.encode_btn.setEnabled(True)
                self.statusBar().showMessage('文件已加载，可以开始编码')
                
            except Exception as e:
                QMessageBox.warning(self, '错误', f'无法读取文件信息: {str(e)}')
    
    def select_output_path(self):
        """选择输出路径"""
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "选择输出路径",
            "",
            "MP4文件 (*.mp4);;YUV文件 (*.yuv);;所有文件 (*.*)"
        )
        
        if file_path:
            # 自动添加扩展名
            if not file_path.endswith(('.mp4', '.yuv')):
                file_path += '.mp4'
            self.output_path_edit.setText(file_path)
        
    def start_encoding(self):
        """开始编码"""
        input_file = self.input_path_edit.text()
        output_file = self.output_path_edit.text()
        
        if not input_file or not os.path.exists(input_file):
            QMessageBox.warning(self, '错误', '请选择有效的输入文件！')
            return
        
        if not output_file:
            QMessageBox.warning(self, '错误', '请设置输出文件路径！')
            return
        
        # 检查FFmpeg是否可用
        try:
            subprocess.run(['ffmpeg', '-version'], 
                         stdout=subprocess.PIPE, 
                         stderr=subprocess.PIPE,
                         check=True)
        except (subprocess.CalledProcessError, FileNotFoundError):
            QMessageBox.critical(
                self, 
                'FFmpeg未安装', 
                'FFmpeg未安装或未在系统PATH中。\n\n'
                '请安装FFmpeg:\n'
                '- Ubuntu/Debian: sudo apt-get install ffmpeg\n'
                '- macOS: brew install ffmpeg\n'
                '- Windows: 从 https://ffmpeg.org 下载'
            )
            return
        
        # 创建编码器
        try:
            # 检测输入输出格式
            input_ext = os.path.splitext(input_file)[1].lower()
            output_ext = os.path.splitext(output_file)[1].lower()
            
            input_format = 'yuv' if input_ext == '.yuv' else 'video'
            output_format = 'yuv' if output_ext == '.yuv' else 'video'
            
            # YUV输入需要额外参数
            if input_format == 'yuv':
                self.encoder = VideoEncoder(
                    input_file=input_file,
                    output_file=output_file,
                    qp=self.qp_spin.value(),
                    preset=self.preset_combo.currentText(),
                    input_format=input_format,
                    output_format=output_format,
                    width=self.width_spin.value(),
                    height=self.height_spin.value(),
                    fps=self.fps_spin.value(),
                    chroma_format=self.chroma_combo.currentText()
                )
            else:
                self.encoder = VideoEncoder(
                    input_file=input_file,
                    output_file=output_file,
                    qp=self.qp_spin.value(),
                    preset=self.preset_combo.currentText(),
                    input_format=input_format,
                    output_format=output_format,
                    chroma_format=self.chroma_combo.currentText()
                )
        except Exception as e:
            QMessageBox.critical(self, '错误', f'无法初始化编码器: {str(e)}')
            return
        
        # 重置数据
        self.frame_data = []
        self.table.setRowCount(0)
        self.progress_bar.setValue(0)
        self.status_label.setText('正在编码...')
        self.status_label.setStyleSheet("""
            QLabel {
                background-color: #d4edda;
                color: #155724;
                padding: 8px;
                border-radius: 4px;
                border: 1px solid #c3e6cb;
                font-weight: bold;
            }
        """)
        
        # 创建并启动编码线程
        self.encoding_thread = EncodingThread(self.encoder)
        self.encoding_thread.progress_signal.connect(self.update_progress)
        self.encoding_thread.finished_signal.connect(self.encoding_finished)
        self.encoding_thread.error_signal.connect(self.encoding_error)
        self.encoding_thread.encoding_signal.connect(self.update_status)
        self.encoding_thread.start()
        
        # 更新UI状态
        self.encode_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.input_btn.setEnabled(False)
        self.output_btn.setEnabled(False)
        self.statusBar().showMessage('编码进行中...')
    
    def update_status(self, message):
        """更新状态信息"""
        self.status_label.setText(message)
        
    def stop_encoding(self):
        """停止编码"""
        if self.encoding_thread:
            self.encoding_thread.stop()
            self.encoding_thread.wait()
            
        self.encode_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.input_btn.setEnabled(True)
        self.output_btn.setEnabled(True)
        self.status_label.setText('编码已停止')
        self.status_label.setStyleSheet("""
            QLabel {
                background-color: #fff3cd;
                color: #856404;
                padding: 8px;
                border-radius: 4px;
                border: 1px solid #ffeaa7;
                font-weight: bold;
            }
        """)
        self.statusBar().showMessage('编码已被用户停止')
    
    def encoding_error(self, error_message):
        """编码错误处理"""
        self.encode_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.input_btn.setEnabled(True)
        self.output_btn.setEnabled(True)
        self.status_label.setText('编码失败')
        self.status_label.setStyleSheet("""
            QLabel {
                background-color: #f8d7da;
                color: #721c24;
                padding: 8px;
                border-radius: 4px;
                border: 1px solid #f5c6cb;
                font-weight: bold;
            }
        """)
        self.statusBar().showMessage('编码失败')
        QMessageBox.critical(self, '编码错误', f'编码过程中出现错误:\n{error_message}')
    
    def update_progress(self, progress, frame_info):
        """更新编码进度"""
        self.progress_bar.setValue(progress)
        self.frame_data.append(frame_info)
        
        # 添加到表格
        row = self.table.rowCount()
        self.table.insertRow(row)
        
        slice_type = f"{frame_info['type']}-SLICE"
        
        self.table.setItem(row, 0, QTableWidgetItem(str(frame_info['poc'])))
        self.table.setItem(row, 1, QTableWidgetItem(slice_type))
        self.table.setItem(row, 2, QTableWidgetItem(str(frame_info['qp'])))
        self.table.setItem(row, 3, QTableWidgetItem(f"{frame_info['psnr_y']:.4f}"))
        self.table.setItem(row, 4, QTableWidgetItem(f"{frame_info['psnr_u']:.4f}"))
        self.table.setItem(row, 5, QTableWidgetItem(f"{frame_info['psnr_v']:.4f}"))
        self.table.setItem(row, 6, QTableWidgetItem(str(frame_info['bits'])))
        self.table.setItem(row, 7, QTableWidgetItem(f"{frame_info['time']:.6f}"))
        
        # 滚动到最新行
        self.table.scrollToBottom()
        
        # 更新图表（每10帧更新一次以提高性能）
        if progress % 10 == 0 or progress == 100:
            self.plot_canvas.plot_psnr(self.frame_data)
        
    def encoding_finished(self, frame_data, stats):
        """编码完成"""
        self.frame_data = frame_data
        
        # 更新图表
        self.plot_canvas.plot_psnr(frame_data)
        
        # 更新统计信息
        encoding_time = stats.get('encoding_time', 0)
        chroma_format_text = f"4:{stats['chroma_format'][0]}:{stats['chroma_format'][1:]}"
        stats_text = f"""
编码完成！

输出文件: {self.output_path_edit.text()}
文件大小: {stats['total_bytes'] / (1024*1024):.2f} MB

总帧数: {stats['total_frames']}
编码时间: {encoding_time:.2f} 秒
色度格式: {chroma_format_text}

平均YPSNR: {stats['avg_psnr_y']:.2f} dB
平均UPSNR: {stats['avg_psnr_u']:.2f} dB
平均VPSNR: {stats['avg_psnr_v']:.2f} dB

平均码率: {stats['bitrate_kbps']:.2f} kbps
视频时长: {stats['duration']:.2f} 秒
        """
        self.stats_label.setText(stats_text.strip())
        
        # 更新UI状态
        self.encode_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.input_btn.setEnabled(True)
        self.output_btn.setEnabled(True)
        self.progress_bar.setValue(100)
        self.status_label.setText('编码完成！')
        self.status_label.setStyleSheet("""
            QLabel {
                background-color: #d4edda;
                color: #155724;
                padding: 8px;
                border-radius: 4px;
                border: 1px solid #c3e6cb;
                font-weight: bold;
            }
        """)
        self.statusBar().showMessage('编码成功完成！')
        
        # 显示完成消息
        QMessageBox.information(
            self, 
            '编码完成', 
            f'成功编码 {stats["total_frames"]} 帧!\n\n'
            f'平均YPSNR: {stats["avg_psnr_y"]:.2f} dB\n'
            f'色度格式: {chroma_format_text}\n'
            f'输出文件: {self.output_path_edit.text()}\n'
            f'文件大小: {stats["total_bytes"] / (1024*1024):.2f} MB'
        )


def main():
    app = QApplication(sys.argv)
    
    # 设置应用样式
    app.setStyle('Fusion')
    
    # 创建主窗口
    window = VideoEncoderGUI()
    window.show()
    
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()

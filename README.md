# 视频解码器使用说明

## **YUV文件无法播放的原因**

Opencv播放器使用 `cv2.VideoCapture()` 来打开视频文件，但 **OpenCV 无法直接打开 .yuv 原始视频流文件**。OpenCV 只支持带容器格式的视频文件（如 MP4, AVI, MKV 等），这些格式包含：

- 编码信息（codec）
- 帧率
- 分辨率
- 帧数量

而 `.yuv` 文件是**原始未压缩的像素数据**，没有任何元数据信息。

## **播放器与解码器的工作差异**

```
你的播放器 (HM_video_player.py)HM解码器 (TAppDecTop.cpp)
输入格式依赖OpenCV，只能读取容器格式读取H.265/HEVC比特流（.265, .bin）
解码过程OpenCV自动解码手动解析NAL单元，逐帧解码
输出格式直接显示RGB输出YUV到文件或内存
元数据从容器中读取从SPS/PPS等参数集中解析
工作流程容器解封装→解码→显示比特流→NAL解析→熵解码→预测→重建→输出
```

## 修改方案

创建了一个增强版播放器，能够播放 YUV 原始文件：

## 主要修改说明

### 1. **新增YUV配置对话框** (`YUVConfigDialog`)

- 让用户输入 YUV 文件的元数据（分辨率、帧率、格式）
- 这些信息在原始 YUV 文件中不存在，必须手动指定

### 2. **YUV文件加载** (`load_yuv_video`)

**参考解码器的逻辑：**

```cpp
// TAppDecTop.cpp 中的 TComPicYuv 类似处理
const Int iHeight = pic.getHeight(COMPONENT_Y);
const Int iWidth = pic.getWidth(COMPONENT_Y);
```

**实现：**

- 根据 YUV 格式计算每帧大小
- YUV420: `width × height × 1.5`
- YUV422: `width × height × 2`
- YUV444: `width × height × 3`

### 3. **YUV帧读取** (`read_yuv_frame`)

**参考解码器的逻辑：**

```cpp
// 解码器从比特流读取NAL单元并解码
InputNALUnit nalu;
byteStreamNALUnit(bytestream, nalu.getBitstream().getFifo(), stats);
```

**实现：**

- 直接从文件读取原始字节数据
- 使用 `seek()` 定位到特定帧

## 4. **YUV转RGB** (`yuv_to_rgb`)

**参考解码器的逻辑：**

```cpp
// 解码器处理YUV色彩空间转换
YUVIn[COMPONENT_Y] = pic.getAddr(COMPONENT_Y);
YUVIn[COMPONENT_Cb] = pic.getAddr(COMPONENT_Cb);
YUVIn[COMPONENT_Cr] = pic.getAddr(COMPONENT_Cr);
```

**实现：**

- 分离 Y、U、V 分量
- 对 U、V 进行上采样（YUV420需要）
- 使用 OpenCV 转换为 RGB

## 5. **统一资源管理** (`close_video`)

**参考解码器的逻辑：**

```cpp
void TAppDecTop::destroy() {
    m_cTDecTop.deletePicBuffer();
    m_cTVideoIOYuvReconFile.close();
}
```

**实现：**

- 统一管理 OpenCV 和文件句柄
- 避免资源泄漏

## 关键区别总结

```
特性原播放器增强播放器HM解码器
支持格式仅容器格式容器 + YUV原始H.265比特流 + YUV输出
元数据来源自动读取用户输入（YUV）从SPS/PPS解析
色彩空间RGBRGB + YUV处理YUV处理
帧访问OpenCV API直接文件IONAL单元解析
```

## 使用方法

1. 运行程序
2. 点击"选择视频"
3. 选择 `BQMall_832x480_60.yuv` 文件
4. 在弹出对话框中输入：
   - 宽度: 832
   - 高度: 480
   - 帧率: 60
   - 格式: YUV420
5. 点击确定即可播放



# 视频编码器使用说明

## 功能概述

HM_video_encoder是一个基于HEVC/H.265的视频编码器，参考了TAppEncTop.cpp的实现，支持：

### ✅ 已实现功能

1. **输入格式支持**
   - 视频文件（MP4, AVI, MOV, MKV等）
   - YUV原始数据文件（需手动指定参数）

2. **输出格式支持**
   - MP4视频文件
   - YUV原始数据文件

3. **YUV色度格式支持**（参考TAppEncTop.cpp）
   - 4:2:0 (YUV420) - 标准格式，兼容性最好
   - 4:2:2 (YUV422) - 专业格式，色度采样率更高
   - 4:4:4 (YUV444) - 最高质量，无色度下采样

4. **编码质量分析**
   - 实时PSNR计算（Y, U, V三个通道）
   - 帧类型识别（I帧、P帧、B帧）
   - 码率统计
   - 质量曲线可视化

5. **图表和数据**
   - **PSNR质量分析图**：
     - X轴：Frame（帧序号）
     - Y轴：PSNR (dB)
     - 显示Y、U、V三条曲线
     - 标记I帧位置
   
   - **帧详细信息表格**：
     | 列名 | 说明 |
     |------|------|
     | POC | 图像顺序计数（Picture Order Count） |
     | SLICE | 帧类型（I-SLICE/P-SLICE/B-SLICE） |
     | QP | 量化参数 |
     | YPSNR | 亮度分量PSNR |
     | UPSNR | 色度U分量PSNR |
     | VPSNR | 色度V分量PSNR |
     | Bits | 该帧编码后的比特数 |
     | Time(s) | 编码时间 |

## 使用方法

### 1. 安装依赖

```bash
# 安装Python依赖
pip install PyQt5 opencv-python numpy matplotlib

# 安装FFmpeg（必需）
# Ubuntu/Debian:
sudo apt-get install ffmpeg

# macOS:
brew install ffmpeg

# Windows:
# 从 https://ffmpeg.org 下载并添加到PATH
```

### 2. 运行程序

```bash
python video_encoder_enhanced.py
```

### 3. 编码视频文件

1. 点击"浏览"按钮选择输入视频文件（MP4、AVI、MOV等）
2. 程序会自动读取视频信息（分辨率、帧率、总帧数等）
3. 设置输出文件路径（可选择MP4或YUV格式）
4. 调整编码参数：
   - **QP值**：0-51，推荐23-28（越小质量越好）
   - **编码预设**：medium推荐，slow/slower质量更好但速度慢
   - **色度格式**：通常使用420
5. 点击"开始编码"

### 4. 编码YUV文件

#### 输入为YUV文件：

1. 选择YUV输入文件
2. **必须手动设置YUV参数**：
   - 宽度（如1920）
   - 高度（如1080）
   - 帧率（如30）
   - 色度格式（420/422/444）
3. 选择输出格式（MP4或YUV）
4. 开始编码

#### 输出为YUV文件：

1. 输入可以是视频或YUV
2. 输出路径设置为`.yuv`后缀
3. 程序会自动将编码后的H.265视频转换回YUV格式

## YUV格式详解

### 什么是YUV？

YUV是一种色彩编码方法，将图像分为：
- **Y**（亮度/Luminance）：黑白信息
- **U**（色度Cb）：蓝色分量
- **V**（色度Cr）：红色分量

### 色度格式对比

| 格式 | 采样比例 | 存储大小 | 质量 | 用途 |
|------|---------|---------|------|------|
| 4:2:0 | Y全采样，UV 1/4采样 | 最小 | 标准 | 大多数视频 |
| 4:2:2 | Y全采样，UV 1/2采样 | 中等 | 较高 | 专业视频 |
| 4:4:4 | Y、U、V全采样 | 最大 | 最高 | 无损/高质量 |

### YUV文件大小计算

```
4:2:0格式:
文件大小 = 宽度 × 高度 × 1.5 × 帧数 字节

示例：1920×1080, 30帧/秒, 10秒视频
= 1920 × 1080 × 1.5 × 300
= 933,120,000 字节
≈ 890 MB
```

## 编码参数说明

### QP（量化参数）

- **范围**：0-51
- **推荐值**：
  - 高质量：18-23
  - 标准质量：23-28
  - 高压缩：28-35
- **说明**：QP越小，质量越好，文件越大

### 编码预设（Preset）

从快到慢排列：
- `ultrafast`：最快，质量最低
- `superfast`
- `veryfast`
- `faster`
- `fast`
- `medium`：**推荐**，平衡速度和质量
- `slow`：质量较好
- `slower`：质量很好
- `veryslow`：最慢，质量最高

## 编码流程说明

参考TAppEncTop.cpp的实现逻辑：

```
1. 初始化编码器
   ├─ 设置编码参数（QP、GOP、预设等）
   ├─ 配置输入输出格式
   └─ 初始化YUV处理器

2. 读取输入数据
   ├─ 视频文件：使用OpenCV读取
   └─ YUV文件：按照帧大小读取原始数据

3. H.265编码
   └─ 使用FFmpeg的libx265编码器

4. 质量分析
   ├─ 读取编码前后的帧
   ├─ 转换为YUV格式
   ├─ 计算PSNR（Y、U、V）
   └─ 记录帧信息

5. 输出结果
   ├─ 生成PSNR曲线图
   ├─ 生成帧信息表格
   └─ 显示编码统计
```

## PSNR说明

### 什么是PSNR？

PSNR（Peak Signal-to-Noise Ratio，峰值信噪比）是衡量视频质量的客观指标。

### PSNR计算公式

```
MSE = mean((原始 - 压缩)²)
PSNR = 20 × log10(255 / √MSE)
```

### PSNR参考值

| PSNR范围 | 质量评价 |
|---------|---------|
| > 40 dB | 优秀 |
| 35-40 dB | 良好 |
| 30-35 dB | 可接受 |
| < 30 dB | 较差 |

### 为什么分Y、U、V？

- **YPSNR**最重要：人眼对亮度最敏感
- **UPSNR和VPSNR**：色度信息，通常比YPSNR高

## 实际使用示例

### 示例1：编码MP4视频

```
输入：video.mp4 (1920x1080, 30fps)
输出：video_encoded.mp4
QP：28
预设：medium
色度格式：420

预期结果：
- 编码时间：取决于视频长度和CPU
- 平均YPSNR：35-40 dB
- 文件大小：原文件的50-70%
```

### 示例2：YUV转H.265

```
输入：test.yuv
参数：
- 宽度：1920
- 高度：1080
- 帧率：30
- 色度格式：420
输出：test_encoded.mp4
QP：23

预期结果：
- 高质量H.265编码
- YPSNR > 38 dB
```

### 示例3：H.265转YUV

```
输入：video.mp4
输出：video_decoded.yuv
色度格式：420

用途：
- 提取解码后的原始YUV数据
- 用于进一步处理或分析
```

## 故障排除

### 问题1：FFmpeg未找到

**症状**：提示"FFmpeg未安装"

**解决**：
```bash
# 检查FFmpeg是否安装
ffmpeg -version

# 如未安装，根据系统安装
# Ubuntu: sudo apt-get install ffmpeg
# macOS: brew install ffmpeg
```

### 问题2：YUV文件编码失败

**症状**：提示"无法初始化编码器"

**解决**：
- 确认YUV参数设置正确
- 检查文件大小是否匹配：
  ```
  文件大小 % (宽度 × 高度 × 1.5) == 0
  ```

### 问题3：编码速度慢

**解决**：
- 使用更快的预设（如fast、faster）
- 降低分辨率
- 减少帧数

### 问题4：内存不足

**症状**：编码大文件时程序崩溃

**解决**：
- 使用YUV输出格式（节省内存）
- 分段编码大视频

## 技术细节

### YUV读写实现

参考TAppEncTop.cpp的TComPicYuv类：

```python
# 读取YUV帧
def read_yuv_frame(file, width, height, chroma_format):
    y_size = width * height
    
    # 4:2:0格式
    if chroma_format == '420':
        u_size = v_size = (width // 2) * (height // 2)
    
    # 读取Y、U、V平面
    y = np.frombuffer(file.read(y_size), dtype=np.uint8)
    u = np.frombuffer(file.read(u_size), dtype=np.uint8)
    v = np.frombuffer(file.read(v_size), dtype=np.uint8)
    
    return y, u, v
```

### PSNR计算实现

```python
def calculate_psnr(original, compressed):
    mse = np.mean((original - compressed) ** 2)
    if mse == 0:
        return 100.0
    psnr = 20 * np.log10(255.0 / np.sqrt(mse))
    return psnr
```

## 与TAppEncTop.cpp的对应关系

| TAppEncTop.cpp | video_encoder_enhanced.py |
|----------------|---------------------------|
| TComPicYuv | YUVHandler类 |
| xWriteOutput() | encode_video() |
| TVideoIOYuv | YUVHandler.read/write_yuv_frame |
| calculate PSNR | calculate_psnr() |
| GOP结构 | estimate_frame_type() |
| 编码参数设置 | VideoEncoder初始化 |

## 许可证

本项目参考了ITU/ISO/IEC的HEVC参考软件（TAppEncTop.cpp），
仅用于学习和研究目的。

## 联系和支持

如有问题，请检查：
1. FFmpeg是否正确安装
2. YUV参数是否正确设置
3. 文件路径是否有效
4. 磁盘空间是否充足

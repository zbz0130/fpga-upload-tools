# tools 目录说明：免重新生成 bitstream 的图片上传与调试工具

本目录保存本项目的上位机工具、Web 上传页面和 Vivado 辅助脚本。它们的核心价值是：**FPGA bitstream 已经内置 UART 接收、SRAM 写入、显示和 OCR 处理逻辑后，后续只需要通过工具上传新的图片数据，就能让 FPGA 处理新图片，不需要每换一张图片就重新生成 bitstream。**

注意：这里的“免重新生成 bitstream”成立的前提是 **图像分辨率、RGB565 格式、UART 协议、硬件端 `IMG_BYTES` 等接口约定不变**。如果要把默认的 `800x600` 改成其他尺寸，需要同步修改上位机工具和 FPGA 端 HDL 常量，并重新综合/实现/生成 bitstream。

---

## 0. 使用说明

第一次接手本目录时，建议按下面顺序使用：

1. 先用命令行链路确认 FPGA 串口和 SRAM 写入正常。

   ```powershell
   pip install pillow pyserial
   python tools/img_to_rgb565_bin.py images/try.jpg img800x600_rgb565.bin
   python tools/send_rgb565_uart.py COM11 img800x600_rgb565.bin
   ```

2. 再启动图片/PDF 网页上传页，验证浏览器端 Web Serial 上传。

   ```powershell
   python tools/serve_web_uploader.py --host 127.0.0.1 --port 8000
   ```

   打开：

   ```text
   http://127.0.0.1:8000/
   ```

3. 如果要演示摄像头或手机拍照上传，再启动摄像头/手机服务。

   ```powershell
   python tools/serve_web_camera.py --host 0.0.0.0 --port 3000 --serial-port COM11
   ```

   电脑摄像头页：

   ```text
   http://localhost:3000/
   ```

   手机上传页：

   ```text
   http://电脑IP:3000/mobile_upload.html
   ```

4. 如果要给答辩或展示准备统一入口，再启动门户页。

   ```powershell
   python tools/serve_web_portal.py --host 127.0.0.1 --port 7000
   ```

   打开：

   ```text
   http://127.0.0.1:7000/
   ```

目录关系说明：

| 路径 | 说明 |
|---|---|
| `tools/` | 上位机脚本、网页上传工具、手机/摄像头上传服务、Vivado 辅助脚本 |
| `tools/web_uploader/` | 图片/PDF 拖拽上传前端页面 |
| `tools/web_camera_uploader/` | 摄像头上传页面和手机上传页面 |
| `tools/web_portal/` | 展示用统一入口页面 |
| `tools/images/` | 上传页面和入口页面的展示图片/截图资源目录。README 位于 `tools/` 下，因此本文使用 `images/...` 引用这些图片。 |

注意：命令示例中的 `images/try.jpg` 指的是**项目根目录**下的测试输入图；本节展示的页面截图来自 `tools/images/`，两者用途不同。

上传页面图片展示：

<table>
  <tr>
    <td align="center"><img src="images/homepage.png" width="260"><br><sub>统一入口页：homepage.png</sub></td>
    <td align="center"><img src="images/image%26pdfuploader.png" width="260"><br><sub>图片 / PDF 上传页：image&amp;pdfuploader.png</sub></td>
    <td align="center"><img src="images/ocruploadandresulhtml.png" width="260"><br><sub>OCR 上传与结果页：ocruploadandresulhtml.png</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="images/upload_via_local_camera.png" width="260"><br><sub>本地摄像头上传页：upload_via_local_camera.png</sub></td>
    <td align="center"><img src="images/Upload-images-from-a-mobile-device.jpg" width="260"><br><sub>手机图片上传页：Upload-images-from-a-mobile-device.jpg</sub></td>
    <td></td>
  </tr>
</table>

这些图片用于 README 中直观展示上传页面/前端效果，不会被综合进 FPGA bitstream。实际给 FPGA 发送新图片时，仍然通过命令行工具、Web Serial 页面、摄像头页面或手机上传页面在运行时发送。

如果只是从网页选择新的图片/PDF/手机照片并上传，不需要重新生成 bitstream。只有修改分辨率、协议、UART 波特率或 FPGA 端图像处理参数时，才需要重新生成 bitstream。

---

## 1. 总体数据流

工具链把任意图片、PDF 页面、摄像头画面或手机照片统一转换成 FPGA 可接收的数据包：

```text
图片 / PDF / 摄像头 / 手机照片
    -> 等比例缩放到 800x600，黑边补齐
    -> 转 RGB565 little-endian payload
    -> 发送 IMG0 + payload_length + payload
    -> FPGA UART 接收
    -> img_uart_loader 写入 SRAM
    -> HDMI 显示 / OCR 处理 / UART 回传结果
```

协议格式：

```text
4 bytes magic   : "IMG0"
4 bytes length  : little-endian payload length
payload         : 800 * 600 * 2 bytes RGB565 little-endian
```

相关实现位置：

| 位置 | 作用 |
|---|---|
| `tools/send_rgb565_uart.py:11-12` | Python 命令行发送端定义 `MAGIC = b"IMG0"` 和 `IMG_BYTES = 800 * 600 * 2` |
| `tools/send_rgb565_uart.py:36` | 组包：`MAGIC + little-endian length` |
| `tools/web_uploader/index.html:491-494` | Web Serial 页面定义 `MAGIC`、`TARGET_W`、`TARGET_H`、`BAUD_RATE` |
| `tools/web_uploader/index.html:854-878` | Web Serial 页面从 canvas 构造 RGB565 payload 和完整 packet |
| `tools/serve_web_camera.py:26-30` | 摄像头/手机上传服务定义 `MAGIC`、`TARGET_W`、`TARGET_H`、`IMG_BYTES`、默认波特率 |
| `tools/serve_web_camera.py:107-127` | 服务端把手机上传的图片转成 800x600 RGB565 payload |
| `tools/serve_web_camera.py:162-188` | 服务端通过串口发送 packet，并可读取 OCR 回传 |
| `project-template-xilinx.srcs/sources_1/new/img_uart_loader.sv:26-31` | FPGA 端识别 `IMG0`，并用 `ST_MAGIC/ST_LEN/ST_PAYLOAD` 状态机收包 |
| `project-template-xilinx.srcs/sources_1/new/img_uart_loader.sv:109-110` | FPGA 端校验 payload 长度是否等于 `IMG_BYTES` |
| `project-template-xilinx.srcs/sources_1/new/img_uart_loader.sv:142-153` | FPGA 端每 4 字节写入一个 SRAM word，并在最后拉高 `frame_valid/upload_done_pulse` |
| `project-template-xilinx.srcs/sources_1/new/mod_top.sv:113-126` | 顶层例化 `img_uart_loader`，把 UART 字节流接入 SRAM 写口 |
| `project-template-xilinx.srcs/sources_1/new/mod_top.sv:467-472` | 顶层根据上传状态切换 SRAM 总线读写 |
| `project-template-xilinx.srcs/sources_1/new/mod_top.sv:514-543` | SRAM 图像进入 `doc_postprocess_top` 做显示和 OCR |

---

## 2. 快速使用

### 2.1 安装依赖

```powershell
pip install pillow pyserial
```

如果使用网页上传，建议使用新版 Edge 或 Chrome。Web Serial 只能在支持该 API 的浏览器中工作。

### 2.2 命令行上传图片

```powershell
python tools/img_to_rgb565_bin.py images/try.jpg img800x600_rgb565.bin
python tools/send_rgb565_uart.py COM11 img800x600_rgb565.bin
```

其中 `COM11` 替换为板子的 LAB_UART 对应串口。

### 2.3 图片 / PDF 拖拽上传页面

```powershell
python tools/serve_web_uploader.py --host 127.0.0.1 --port 8000
```

然后用 Edge 或 Chrome 打开：

```text
http://127.0.0.1:8000/
```

页面支持图片和 PDF，第 1 页或指定页会被渲染到 canvas，再压缩/补边成 800x600，最后通过 Web Serial 直接发给 FPGA。

### 2.4 摄像头 / 手机上传页面

```powershell
python tools/serve_web_camera.py --host 0.0.0.0 --port 3000 --serial-port COM11
```

电脑端摄像头页面：

```text
http://localhost:3000/
```

手机上传页面：

```text
http://电脑IP:3000/mobile_upload.html
```

手机和电脑需要在同一个局域网下。服务端会把手机上传的照片转成 RGB565，并通过电脑连接的串口发给 FPGA。

### 2.5 统一入口页

```powershell
python tools/serve_web_portal.py --host 127.0.0.1 --port 7000
```

打开：

```text
http://127.0.0.1:7000/
```

入口页只负责导航。要正常跳转，通常需要同时启动 `serve_web_uploader.py` 和/或 `serve_web_camera.py`。

---

## 3. 模块说明

### 3.1 命令行图片转换：`img_to_rgb565_bin.py`

功能：

- 读取普通图片文件。
- 转成 RGB。
- 等比例缩放到指定尺寸，默认 `800x600`。
- 不足区域用黑边补齐。
- 输出 RGB565 little-endian `.bin` 文件。

实现原理：

- `rgb888_to_rgb565()` 把 8-bit RGB 转成 16-bit RGB565，见 `tools/img_to_rgb565_bin.py:9-10`。
- `--width/--height` 控制目标尺寸，默认 800 和 600，见 `tools/img_to_rgb565_bin.py:17-18`。
- 缩放比例取 `min(width/src_w, height/src_h)`，保持原图比例，见 `tools/img_to_rgb565_bin.py:23-28`。
- 新建黑色 canvas 并居中贴图，见 `tools/img_to_rgb565_bin.py:30-33`。
- 按行列遍历像素，写出 little-endian RGB565，见 `tools/img_to_rgb565_bin.py:36-43`。

可修改参数：

| 参数 | 默认值 | 修改位置 | 说明 |
|---|---:|---|---|
| 输出宽度 | 800 | `tools/img_to_rgb565_bin.py:17` | 命令行也可传 `--width` |
| 输出高度 | 600 | `tools/img_to_rgb565_bin.py:18` | 命令行也可传 `--height` |
| 补边颜色 | 黑色 `(0,0,0)` | `tools/img_to_rgb565_bin.py:30` | 可改成白底或其他颜色 |

### 3.2 命令行串口发送：`send_rgb565_uart.py`

功能：

- 读取已经转换好的 RGB565 `.bin` 文件。
- 检查文件大小是否等于 `800*600*2`。
- 通过串口发送 `IMG0 + length + payload`。
- 打印发送进度。

实现原理：

- `MAGIC` 和 `IMG_BYTES` 定义在 `tools/send_rgb565_uart.py:11-12`。
- 兼容 WSL/Linux 下把 `COM11` 映射到 `/dev/ttyS11`，见 `tools/send_rgb565_uart.py:15-19`。
- 串口和输入文件由命令行参数给出，波特率和 chunk 可调，见 `tools/send_rgb565_uart.py:22-27`。
- 文件大小检查在 `tools/send_rgb565_uart.py:30-35`。
- 组包 header 在 `tools/send_rgb565_uart.py:36`。
- 串口打开和异常提示在 `tools/send_rgb565_uart.py:41-48`。
- 分块写 payload 并显示进度，见 `tools/send_rgb565_uart.py:57-69`。

可修改参数：

| 参数 | 默认值 | 修改位置 | 说明 |
|---|---:|---|---|
| magic | `IMG0` | `tools/send_rgb565_uart.py:11` | 必须和 FPGA 端一致 |
| payload 大小 | `800*600*2` | `tools/send_rgb565_uart.py:12` | 改分辨率时必须同步改 FPGA |
| 波特率 | `1_000_000` | `tools/send_rgb565_uart.py:26` | 必须和 FPGA UART 一致 |
| 每次写入块大小 | `4096` | `tools/send_rgb565_uart.py:27` | 可根据串口稳定性调小或调大 |

### 3.3 图片 / PDF 网页上传：`serve_web_uploader.py` + `web_uploader/index.html`

功能：

- 启动一个本地静态 Web 服务。
- 在浏览器中拖拽图片或 PDF。
- 页面自动渲染、缩放、补边到 800x600。
- 使用 Web Serial 连接 FPGA 串口。
- 直接把 packet 发给 FPGA，并读取 OCR 回传。

实现原理：

- 静态服务根目录是 `tools/web_uploader`，见 `tools/serve_web_uploader.py:13`。
- 服务默认绑定 `127.0.0.1:8000`，见 `tools/serve_web_uploader.py:26-27`。
- 页面协议常量在 `tools/web_uploader/index.html:491-494`。
- PDF A4 竖版和 800x600 画布预设在 `tools/web_uploader/index.html:496-498`。
- PDF 渲染预设选择在 `tools/web_uploader/index.html:580-614`。
- 图片等比例缩放和黑边补齐在 `tools/web_uploader/index.html:724-738`。
- PDF 页面渲染入口在 `tools/web_uploader/index.html:744-810`。
- 构造 RGB565 payload 和 packet 在 `tools/web_uploader/index.html:854-878`。
- Web Serial 连接串口在 `tools/web_uploader/index.html:882-908`。
- 上传 packet 在 `tools/web_uploader/index.html:916-946`。
- 按钮事件绑定在 `tools/web_uploader/index.html:955-956`。

可修改参数：

| 参数 | 默认值 | 修改位置 | 说明 |
|---|---:|---|---|
| 目标宽度 | 800 | `tools/web_uploader/index.html:492` | 改后要同步 FPGA |
| 目标高度 | 600 | `tools/web_uploader/index.html:493` | 改后要同步 FPGA |
| 波特率 | `1_000_000` | `tools/web_uploader/index.html:494` | 改后要同步 FPGA UART |
| A4 竖版渲染尺寸 | `1240x1754` | `tools/web_uploader/index.html:496` | 影响 PDF 预处理清晰度 |
| 800x600 模板渲染尺寸 | `1600x1200` | `tools/web_uploader/index.html:498` | 先高分辨率渲染再缩到 800x600 |
| 服务端口 | 8000 | `tools/serve_web_uploader.py:27` | 命令行可传 `--port` |

### 3.4 摄像头上传 / 手机上传服务：`serve_web_camera.py`

功能：

- 启动摄像头上传页面和手机上传 API。
- 电脑端可以打开摄像头，手动发送截图，或低帧率连续发送。
- 手机端可以拍照/选图，上传到电脑服务端。
- 服务端把手机图片转成 800x600 RGB565，再经串口发给 FPGA。
- 服务端保存最近一次 OCR 回传，供电脑端页面轮询显示。

实现原理：

- Web 根目录是 `tools/web_camera_uploader`，见 `tools/serve_web_camera.py:25`。
- 协议和尺寸常量在 `tools/serve_web_camera.py:26-30`。
- 默认服务端口是 3000，默认串口可由命令行传入，见 `tools/serve_web_camera.py:300-303`。
- `build_rgb565_payload()` 负责手机图片的服务端转换，见 `tools/serve_web_camera.py:107-127`。
- `read_ocr_response()` 在发送后等待 FPGA 串口回传，见 `tools/serve_web_camera.py:142-159`。
- `send_payload_to_fpga()` 负责组包、分块串口发送和可选 OCR 读取，见 `tools/serve_web_camera.py:162-188`。
- `/api/mobile-upload` 的 POST 接口在 `tools/serve_web_camera.py:196-253`。
- `/api/ocr-latest` 的 GET 接口在 `tools/serve_web_camera.py:254-265`。
- 支持 IPv4/IPv6 地址打印和 WSL 提示，见 `tools/serve_web_camera.py:310-340`。

可修改参数：

| 参数 | 默认值 | 修改位置 | 说明 |
|---|---:|---|---|
| 目标宽度 | 800 | `tools/serve_web_camera.py:27` | 改后要同步页面和 FPGA |
| 目标高度 | 600 | `tools/serve_web_camera.py:28` | 改后要同步页面和 FPGA |
| payload 大小 | `TARGET_W*TARGET_H*2` | `tools/serve_web_camera.py:29` | 自动由尺寸推导 |
| 默认波特率 | `1_000_000` | `tools/serve_web_camera.py:30` | 命令行也可传 `--baud` |
| 串口发送 chunk | `4096` | `tools/serve_web_camera.py:31` | 串口不稳定时可调小 |
| 服务端口 | 3000 | `tools/serve_web_camera.py:301` | 命令行可传 `--port` |
| 默认串口 | 空 | `tools/serve_web_camera.py:302` | 命令行可传 `--serial-port COM11` |
| OCR 等待时间 | 1.2s idle / 4.0s total | `tools/serve_web_camera.py:142` | FPGA OCR 慢时可调大 |

### 3.5 电脑摄像头页面：`web_camera_uploader/index.html`

功能：

- 浏览器调用电脑摄像头。
- 本地预览摄像头画面。
- 连接 FPGA 串口。
- 手动发送当前截图。
- 低帧率循环发送画面。
- 显示 FPGA 串口回传的 OCR 文本。

实现原理：

- 页面常量 `MAGIC/TARGET_W/TARGET_H/BAUD_RATE` 在 `tools/web_camera_uploader/index.html:607-610`。
- 低帧率发送间隔输入框默认 `8000 ms`，见 `tools/web_camera_uploader/index.html:543-544`。
- 摄像头启动函数在 `tools/web_camera_uploader/index.html:791-812`。
- 画面缩放/补边到 800x600 在 `tools/web_camera_uploader/index.html:756-768`。
- 构造 RGB565 packet 在 `tools/web_camera_uploader/index.html:821-845`。
- Web Serial 连接在 `tools/web_camera_uploader/index.html:849-876`。
- 单帧上传函数在 `tools/web_camera_uploader/index.html:883-916`。
- 低帧率循环上传在 `tools/web_camera_uploader/index.html:920-940`。
- OCR 结果轮询 `/api/ocr-latest` 在 `tools/web_camera_uploader/index.html:698-711`。

可修改参数：

| 参数 | 默认值 | 修改位置 | 说明 |
|---|---:|---|---|
| 目标宽度 | 800 | `tools/web_camera_uploader/index.html:608` | 改后要同步服务端和 FPGA |
| 目标高度 | 600 | `tools/web_camera_uploader/index.html:609` | 改后要同步服务端和 FPGA |
| 波特率 | `1_000_000` | `tools/web_camera_uploader/index.html:610` | 改后要同步 FPGA UART |
| 低帧率发送间隔 | `8000 ms` | `tools/web_camera_uploader/index.html:543-544` | 页面也可直接输入 |
| 最小发送间隔 | `1000 ms` | `tools/web_camera_uploader/index.html:925` | 防止连续发送过快 |

### 3.6 手机上传页面：`web_camera_uploader/mobile_upload.html`

功能：

- 手机拍照或选择相册图片。
- 填写串口号和波特率，或使用服务端启动时给的默认串口。
- 通过 HTTP POST 上传到电脑服务端。
- 电脑服务端负责转 RGB565 并发给 FPGA。

实现原理：

- 手机端表单包含串口、波特率和图片输入，见 `tools/web_camera_uploader/mobile_upload.html:190-211`。
- 默认波特率输入值是 `1000000`，见 `tools/web_camera_uploader/mobile_upload.html:201-202`。
- 点击上传后调用 `/api/mobile-upload`，见 `tools/web_camera_uploader/mobile_upload.html:251-284`。
- 服务端对应 API 在 `tools/serve_web_camera.py:196-253`。

可修改参数：

| 参数 | 默认值 | 修改位置 | 说明 |
|---|---:|---|---|
| 手机页默认波特率 | `1000000` | `tools/web_camera_uploader/mobile_upload.html:201-202` | 可改成和 FPGA 一致的其他值 |
| API 路径 | `/api/mobile-upload` | `tools/web_camera_uploader/mobile_upload.html:268` | 改路径必须同步服务端 |

### 3.7 统一入口页：`serve_web_portal.py` + `web_portal/index.html`

功能：

- 提供一个统一首页。
- 跳转到摄像头上传页、手机上传页、图片/PDF 上传页。
- 自动显示可供手机访问的 IPv4/IPv6 链接。

实现原理：

- 静态服务根目录是 `tools/web_portal`，见 `tools/serve_web_portal.py:16`。
- `/api/portal-targets` 返回各入口 URL，见 `tools/serve_web_portal.py:63-75`。
- 服务默认绑定 `127.0.0.1:7000`，见 `tools/serve_web_portal.py:92-93`。
- 前端加载入口目标在 `tools/web_portal/index.html:323-349`。
- 页面固定链接到 `localhost:3000` 和 `localhost:8000`，见 `tools/web_portal/index.html:280-304`。

可修改参数：

| 参数 | 默认值 | 修改位置 | 说明 |
|---|---:|---|---|
| 门户端口 | 7000 | `tools/serve_web_portal.py:93` | 命令行可传 `--port` |
| 摄像头页端口 | 3000 | `tools/serve_web_portal.py:70`、`tools/web_portal/index.html:280` | 改 `serve_web_camera.py` 端口时也要同步 |
| 图片上传页端口 | 8000 | `tools/serve_web_portal.py:71`、`tools/web_portal/index.html:296-304` | 改 `serve_web_uploader.py` 端口时也要同步 |

### 3.8 Vivado 辅助脚本

这几份脚本主要用于工程恢复、检查和局部综合，不是运行时上传链路，但建议保留给后续学生。

| 文件 | 功能 | 关键行 |
|---|---|---|
| `tools/recreate_project_2019_2.tcl` | 重新创建 Vivado 工程 | 项目名/器件在 `tools/recreate_project_2019_2.tcl:23-24`，创建工程在 `tools/recreate_project_2019_2.tcl:38` |
| `tools/recreate_project_2019_2.tcl` | 添加设计源和权重 `.mem` | `sv_sources` 在 `tools/recreate_project_2019_2.tcl:128`，`mem_sources` 在 `tools/recreate_project_2019_2.tcl:164`，统一添加在 `tools/recreate_project_2019_2.tcl:175` |
| `tools/recreate_project_2019_2.tcl` | 添加约束和仿真文件 | 约束目录在 `tools/recreate_project_2019_2.tcl:195`，仿真目录在 `tools/recreate_project_2019_2.tcl:207` |
| `tools/check_open_project.tcl` | 打开工程并输出 IP 状态报告 | `tools/check_open_project.tcl:1-3` |
| `tools/synth_adaptive_threshold.tcl` | 单独综合自适应阈值模块并查看资源 | 读入/综合/资源报告在 `tools/synth_adaptive_threshold.tcl:1-5` |

---

## 4. 为什么能不重新生成 bitstream 就换图片

传统做法如果把图片写进 `.mem` 或 ROM 初始化文件里，每换一张图片都可能需要重新综合、实现或至少重新生成 bitstream。本项目的工具链没有把图片作为 bitstream 的一部分，而是把图片作为**运行时数据**通过 UART 传给 FPGA。

硬件端已经固定实现了以下能力：

1. UART 接收字节流。
   - `project-template-xilinx.srcs/sources_1/new/mod_top.sv:90-98`

2. `img_uart_loader` 识别 `IMG0`、校验长度、接收 payload。
   - `project-template-xilinx.srcs/sources_1/new/img_uart_loader.sv:86-153`

3. 每 4 个字节组装成一个 32-bit word 写入 SRAM。
   - `project-template-xilinx.srcs/sources_1/new/img_uart_loader.sv:135-146`

4. 顶层在上传时把 SRAM 总线切到写入路径，非上传时切回显示/OCR 读取路径。
   - `project-template-xilinx.srcs/sources_1/new/mod_top.sv:461-472`

5. 上传完成后 `frame_valid` 有效，显示和 OCR 逻辑处理 SRAM 中的新图像。
   - `project-template-xilinx.srcs/sources_1/new/img_uart_loader.sv:148-153`
   - `project-template-xilinx.srcs/sources_1/new/mod_top.sv:292-315`

因此，**bitstream 只定义“如何接收和处理一张图”，图片本身是运行时上传的数据**。只要新图片仍然被工具转换为同样的 `800x600 RGB565 little-endian` payload，就可以直接上传新图片。

---

## 5. 修改 800x600 或其他参数时要改哪里

### 5.1 只换图片

不需要改代码，不需要重新生成 bitstream。只需要用任意一种工具上传新的图片/PDF/摄像头画面即可。

### 5.2 修改图片分辨率

如果要从 `800x600` 改成例如 `640x480`，需要同步修改以下位置：

| 类别 | 修改位置 | 说明 |
|---|---|---|
| 命令行转换 | `tools/img_to_rgb565_bin.py:17-18` | 默认输出尺寸 |
| 命令行发送 | `tools/send_rgb565_uart.py:12` | payload 字节数 |
| Web 图片/PDF 页面 | `tools/web_uploader/index.html:492-493` | canvas 和 payload 尺寸 |
| Web 图片/PDF 页面 | `tools/web_uploader/index.html:738`、`tools/web_uploader/index.html:856` | payload 大小显示和申请 |
| 摄像头/手机服务端 | `tools/serve_web_camera.py:27-29` | 服务端目标尺寸和 payload 字节数 |
| 摄像头页面 | `tools/web_camera_uploader/index.html:608-609` | 摄像头 canvas 目标尺寸 |
| FPGA 上传长度 | `project-template-xilinx.srcs/sources_1/new/img_uart_loader.sv:8`、`project-template-xilinx.srcs/sources_1/new/mod_top.sv:114` | 硬件端期望 payload 字节数 |
| FPGA 图像尺寸 | `project-template-xilinx.srcs/sources_1/new/mod_top.sv:231-232` | OCR pipeline 的 `IMG_W/IMG_H` |
| HDMI 时序 | `project-template-xilinx.srcs/sources_1/new/mod_top.sv:184` | 当前是 800x600@72Hz 显示时序 |

重要：改分辨率会影响 SRAM 地址计算、HDMI 显示时序、OCR 图像宽高、payload 长度等，所以改完后必须重新生成 bitstream。

### 5.3 修改 UART 波特率

需要同步修改上位机和 FPGA：

| 类别 | 修改位置 |
|---|---|
| 命令行发送默认值 | `tools/send_rgb565_uart.py:26` |
| Web 图片/PDF 页面 | `tools/web_uploader/index.html:494`、`tools/web_uploader/index.html:898` |
| 摄像头/手机服务 | `tools/serve_web_camera.py:30`、`tools/serve_web_camera.py:303` |
| 摄像头页面 | `tools/web_camera_uploader/index.html:610`、`tools/web_camera_uploader/index.html:865` |
| 手机页面默认值 | `tools/web_camera_uploader/mobile_upload.html:201-202` |
| FPGA UART RX | `project-template-xilinx.srcs/sources_1/new/mod_top.sv:90-98` |
| FPGA OCR UART TX | `project-template-xilinx.srcs/sources_1/new/mod_top.sv:544-548` |

### 5.4 修改协议 magic

如果把 `IMG0` 换成其他 magic，需要同步修改：

| 类别 | 修改位置 |
|---|---|
| 命令行发送 | `tools/send_rgb565_uart.py:11` |
| Web 图片/PDF 页面 | `tools/web_uploader/index.html:491` |
| 摄像头页面 | `tools/web_camera_uploader/index.html:607` |
| 摄像头/手机服务端 | `tools/serve_web_camera.py:26` |
| FPGA 接收端 | `project-template-xilinx.srcs/sources_1/new/img_uart_loader.sv:26` |

---

## 6. 推荐给后续学生的开发流程

### 6.1 先验证串口链路

```powershell
python tools/img_to_rgb565_bin.py images/try.jpg img800x600_rgb565.bin
python tools/send_rgb565_uart.py COM11 img800x600_rgb565.bin
```

如果 HDMI 上能显示新图，说明 UART -> SRAM -> HDMI 主链路正常。

### 6.2 再使用 Web 上传页

```powershell
python tools/serve_web_uploader.py --port 8000
```

打开浏览器页面，连接串口，拖入图片或 PDF，点击上传。

### 6.3 再使用摄像头/手机上传

```powershell
python tools/serve_web_camera.py --host 0.0.0.0 --port 3000 --serial-port COM11
```

先在电脑端页面测试摄像头截图上传，再给手机访问 `mobile_upload.html`。

### 6.4 最后使用入口页整合演示

```powershell
python tools/serve_web_portal.py --port 7000
```

入口页适合答辩展示，但它只是导航；实际上传服务仍需要单独启动。

---

## 7. 常见问题

### 7.1 上传后 FPGA 没反应

检查：

- 串口号是否正确。
- 波特率是否和 FPGA 一致，默认是 `1_000_000`。
- payload 是否正好是 `960000` bytes，即 `800*600*2`。
- 是否误用了不支持 Web Serial 的浏览器。
- FPGA 端是否已经烧录包含 `img_uart_loader` 的 bitstream。

### 7.2 网页无法连接串口

Web Serial 需要 Edge 或 Chrome，并且通常要求 HTTPS 或 localhost 环境。本项目本地运行在 `http://127.0.0.1` 或 `http://localhost`，一般可用。

### 7.3 手机打不开电脑服务

检查：

- 手机和电脑是否在同一局域网。
- 服务是否用 `--host 0.0.0.0` 或 `--host ::` 启动。
- Windows 防火墙是否允许 Python 监听端口。
- 如果在 WSL 中启动服务，手机通常不能直接访问 WSL 内部地址。建议使用 Windows Python 启动 `serve_web_camera.py`，脚本中也有 WSL 提示，见 `tools/serve_web_camera.py:332-338`。

### 7.4 改了 800x600 后仍然收不到图

只改工具不够。FPGA 端 `IMG_BYTES`、`IMG_W/IMG_H`、SRAM 地址计算和显示时序也与尺寸相关。请参考第 5.2 节同步修改，并重新生成 bitstream。

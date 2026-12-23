# 第三方软件与许可材料

以下列出 Windows 构建涉及的第三方组件。源码仓库不包含 Python 运行时、FFmpeg 二进制或系统 DLL。重新构建时请按实际分发内容核对许可。

| 组件 | 本机记录 | 随附材料 |
|---|---|---|
| [davinci-resolve-lua-mcp v0.2.0](https://github.com/saadk408/davinci-resolve-lua-mcp/tree/v0.2.0) | Saad Khan，MIT。修改 Lua 桥接并独立实现受限 Python stdio 服务，Windows 改用原生 OTIO 回执。上游完整执行器不随便携版分发。| [MIT 原文](rc/licenses/resolve-mcp-MIT.txt) |
| FFmpeg、FFprobe、FFplay | Gyan 9.1 full 64-bit，构建说明标注 GPL v3 | [构建说明和源码标识](rc/licenses/FFmpeg-build.txt) · [GPL v3](rc/licenses/FFmpeg-GPL3.txt) |
| CPython | 3.11.0，conda-forge | [Python 许可](rc/licenses/LICENSE_PYTHON.txt) |
| PyInstaller 引导程序 | 6.20.0 | [许可与例外原文](rc/licenses/PyInstaller.txt) |
| pywin32 | 307，读取已设置的 Windows 凭据 | [Win32 许可](rc/licenses/pywin32-win32.txt) |
| Tcl 与 Tk | 8.6.13 | [Tcl](rc/licenses/Tcl.txt) · [Tk](rc/licenses/Tk.txt) |
| OpenSSL | 3.5.1 | [许可](rc/licenses/OpenSSL.txt) |
| libffi | 3.4.6 | [许可](rc/licenses/libffi.txt) |
| zlib、bzip2、XZ | 1.3.1、1.0.8、5.2.6 | [zlib](rc/licenses/zlib.txt) · [bzip2](rc/licenses/bzip2.txt) · [XZ](rc/licenses/XZ.txt) |

FFmpeg 在独立子进程中工作。当前源码版运行需要 NumPy、SciPy 和 Pillow，版本见 requirements.txt。请按各自许可获取外部工具、字体和模型。

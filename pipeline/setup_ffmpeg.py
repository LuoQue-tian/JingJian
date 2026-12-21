"""Only installed on an explicit, interactive request. Never run during checks."""
import os,subprocess
from pathlib import Path
def main():
    exe=Path(os.environ['LOCALAPPDATA'])/'Microsoft/WindowsApps/winget.exe'
    if not exe.is_file():raise SystemExit('WinGet unavailable')
    print('将由 Windows 包管理器联网获取第三方 Gyan.FFmpeg，安装 FFmpeg 和 FFprobe。')
    print('请核对来源和协议。不会代为同意条款。取消请直接按回车。')
    args=[str(exe),'install','--id','Gyan.FFmpeg','--exact','--source','winget']
    print(subprocess.list2cmdline(args))
    if input('输入 INSTALL 开始安装 > ').strip()!='INSTALL':return
    rc=subprocess.run(args).returncode
    print('WinGet 退出码',rc)
    input('请重启工作台并重新检查环境。按回车关闭。')
if __name__=='__main__':main()

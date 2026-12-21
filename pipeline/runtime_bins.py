"""FFmpeg paths shared by diagnostics and the renderer. No PATH changes."""
import json,os,shutil
from pathlib import Path
BRIEF=Path(__file__).resolve().parents[1]/'samples/retrospect03/brief.json'
def pair(brief=BRIEF):
    choices=[]
    try:
        raw=json.loads(brief.read_text('utf-8-sig'))['ffmpeg']
        if isinstance(raw,str):choices.append((raw,'项目配置'))
    except (OSError,ValueError,TypeError,KeyError):pass
    choices.append((shutil.which('ffmpeg.exe',path=os.environ.get('PATH','')),'系统 PATH'))
    partial=None
    for raw,source in choices:
        if not raw:continue
        ff=Path(raw)
        if not ff.is_absolute() or ff.name.lower()!='ffmpeg.exe' or str(ff).startswith('\\\\'):continue
        probe=ff.with_name('ffprobe.exe')
        if ff.is_file() and probe.is_file():return ff,probe,source
        if ff.is_file() and not partial:partial=(ff,probe,source)
    return partial or (None,None,'未找到')

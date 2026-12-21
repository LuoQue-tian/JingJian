"""Only static defaults are committed. No searching previous versions on startup."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / 'runtime.local.json'
CONFIG = json.loads(LOCAL.read_text(encoding='utf-8-sig')) if LOCAL.exists() else {}


def location(name, default):
    value = Path(os.getenv('JINGJIAN_' + name.upper()) or CONFIG.get(name) or default)
    if not value.is_absolute() or str(value).startswith('\\\\'):
        raise ValueError(f'{name} 需要本地绝对路径')
    return value


TOOLS = location('tools', 'D:/DevelopmentTools/JingJian' if os.name == 'nt' else Path.home()/'.jingjian-tools')
DATA = location('data', Path(os.getenv('LOCALAPPDATA') or Path.home()) / 'JingJian')
STUDIO = location('studio', DATA/'studio')
DEMO = location('demo', DATA/'demo')
ASSETS = location('assets', DATA/'assets')
LESSONS = location('lessons', DATA/'lessons')
PYTHON_LIBS = TOOLS / 'Python311'
KOKORO = TOOLS / 'Kokoro'
WEB = TOOLS / 'ThreeJS'

"""Process-local eSpeak NG G2P for English Kokoro. No speech playback or remote calls."""
import ctypes as c,os,re,json,threading
from pathlib import Path
from functools import lru_cache
from . import voiceflow as wf
BASE=Path(os.getenv('SPECT_MODELS') or wf.speech.DEFAULT_MODEL_DIR)
LIB=BASE/'espeakng_loader'
DATA=LIB/'espeak-ng-data'
DLL=LIB/'espeak-ng.dll'
LOCK=threading.Lock()

@lru_cache(maxsize=1)
def engine():
    lib=c.CDLL(str(DLL))
    lib.espeak_Initialize.argtypes=[c.c_int,c.c_int,c.c_char_p,c.c_int]
    if lib.espeak_Initialize(2,0,str(DATA).encode(),0)<=0:raise ValueError('离线发音组件初始化失败')
    lib.espeak_SetVoiceByName.argtypes=[c.c_char_p]
    if lib.espeak_SetVoiceByName(b'en-us')!=0:raise ValueError('英语发音库不可用')
    lib.espeak_TextToPhonemes.argtypes=[c.POINTER(c.c_char_p),c.c_int,c.c_int]
    lib.espeak_TextToPhonemes.restype=c.c_char_p
    return lib,set(wf.read(BASE/'kokoro_onnx/config.json')['vocab'])
def phonemes(line):
    if not re.fullmatch("[A-Za-z ,.!?'-]{1,160}",line) or not re.search('[a-zA-Z]',line):raise ValueError('请使用英文单行口播并将数字拼成单词')
    with LOCK:
        lib,vocab=engine()
        parts=[]
        for phrase,mark in re.findall(r"([^,.!?]+)([,.!?]?)",line):
            if not phrase.strip():continue
            raw=phrase.strip().encode()
            p=c.c_char_p(raw)
            chunks=[]
            for _ in range(len(raw)+2):
                if p.value is None:break
                result=lib.espeak_TextToPhonemes(c.byref(p),1,2)
                if result:chunks.append(result.decode())
            else:raise ValueError('发音转换未完成')
            value=' '.join(chunks).strip().replace('ː','').replace('tʃ','ʧ').replace('dʒ','ʤ').replace('ɚɹ','ɚ').replace('ɝ','ɜɹ')
            if not value:raise ValueError('未识别的口播')
            parts.append(value+mark)
        text=' '.join(parts)
        if set(text)-vocab:raise ValueError('发音词表缺少 '+str(set(text)-vocab))
        return text
def version():
    return wf.key([wf.digest(Path(__file__)),wf.digest(DLL),*[wf.digest(DATA/k) for k in ('en_dict','phondata','phontab','phonindex')]])


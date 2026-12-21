"""Build a file-only review page for vetted local editorial references."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHELF = ROOT/'docs/video-agent/references/wuxia'


def read(file):
    return json.loads(file.read_text('utf-8-sig'))


def library():
    data = read(SHELF/'cards.json')
    stats = read(SHELF/'measurements.json')
    if data['schema']!='jingjian.reference.v1' or data['status']!='candidate' or data['userPreferenceConfirmed']:
        raise ValueError('只读取待评参考')
    for ref in data['refs']:
        meta = stats[ref['id']]
        if not ref['cards'] or not ref['goal'].strip():
            raise ValueError('缺少用途和参考')
        for c in ref['cards']:
            if not (0<=c['start']<c['end']<=meta['duration'] and
                    all(c[k].strip() for k in ('title','evidence','rule','avoid','check'))):
                raise ValueError('核对时间码与参考说明')
    return data


def build(folder):
    data = library()
    stats = read(SHELF/'measurements.json')
    for ref in data['refs']:
        code = ref['id']
        path, = [p for p in folder.glob('*.mp4') if code in p.name]
        if hashlib.sha256(path.read_bytes()).hexdigest()!=stats[code]['sha256']:
            raise ValueError(code+' 素材版本不符')
        ref['url'] = path.resolve().as_uri()
    template = (SHELF/'review.html.in').read_text('utf-8-sig')
    content = json.dumps(data,ensure_ascii=False).replace('<',r'\u003c')
    return template.replace('/*REFERENCES*/',content)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path)
    args = ap.parse_args()
    page = build(args.folder)
    out = ROOT/'bench/reference/燕云审美参考.html'
    out.parent.mkdir(exist_ok=True,parents=True)
    out.write_bytes(page.encode())
    print(out)

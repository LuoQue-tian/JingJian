"""Offline motion reference and read-only timing audit. Never changes a cut."""
import argparse
from fractions import Fraction
from math import ceil
import json
from pathlib import Path

BOOK = Path(__file__).resolve().parents[1]/'skills/motion-direction/references/catalog.json'


def catalog():
    return json.loads(BOOK.read_text(encoding='utf8'))


def propose(scene, style=None):
    book = catalog()
    recipe = next((r for r in book['recipes'] if r['scene']==scene),None)
    if recipe is None:
        raise ValueError('可选场景为 '+'、'.join(r['scene'] for r in book['recipes']))
    style = style or recipe['styles'][0]
    styles = {s['id']:s for s in book['styles']}
    if style!='FOLLOW' and style not in styles:
        raise ValueError('请使用风格库中的代号')
    return dict(recipe=recipe,style=styles.get(style,'沿用项目设置'),
                suggestions={k:book['groups'][k[0]]['effects'][k] for k in recipe['fx']},
                source=book['source']+'#'+book['anchors']['recipes'],status='candidate')


def beat_frame(index,bpm=120,fps=30,offset=0):
    """Round each absolute target once, even when the beat spacing is fractional."""
    rate = Fraction(str(bpm))
    if rate<=0 or fps<=0:
        raise ValueError('节拍和帧率须为正数')
    return offset+round(Fraction(str(index))*60*fps/rate)


def timing(start,end,caption,bpm=120,fps=30,offset=0):
    if start<0 or end<=start:
        raise ValueError('请给出有效的左闭右开帧范围')
    beat_frame(0,bpm,fps)
    step = 60*Fraction(str(fps))/Fraction(str(bpm))
    nearest = round((end-offset)/step)
    at = beat_frame(nearest,bpm,fps,offset)
    count = sum(not c.isspace() for c in caption)
    need = ceil(max(Fraction(count*fps,8),step))
    return dict(start=start,end=end,beat=nearest,target=at,delta=end-at,
                characters=count,readFrames=need,shortBy=max(0,need-(end-start)))


def audit(folder,bpm=120,offset=0):
    from .studio_session import Session
    session = Session.open(Path(folder).resolve())
    origin = session.data['origin']
    if origin.get('method')!='script-subtitle-keywords':
        raise ValueError('请指定镜间人物混剪会话')
    picks = [p for p in origin['picks'] if p['keep']]
    rows = []
    for span,pick in zip(session.project.timeline(),picks,strict=True):
        if (span['clip']['a'],span['clip']['b'])!=(pick['start'],pick['end']):
            raise ValueError('脚本和实际剪辑不符')
        cue = timing(pick['hit'],pick['cueEnd'],pick['quote'],bpm)
        cut = timing(span['start'],span['end'],'',bpm,offset=offset)
        rows.append(dict(role=pick['role'],cut=span['end'],nearest=cut['target'],
                         delta=cut['delta'],cueFrames=pick['cueEnd']-pick['hit'],
                         suggestedMinimum=cue['readFrames'],shortBy=cue['shortBy']))
    return dict(version='A',fps=30,assumedBpm=bpm,offset=offset,
                basis='人工假设恒定节拍，末行是片尾。字幕区间为阅读时长代理，不测画面停字或真实音乐。',rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--scene')
    choice.add_argument('--session',type=Path)
    parser.add_argument('--style')
    parser.add_argument('--bpm',type=float,default=120)
    parser.add_argument('--offset',type=int,default=0)
    args = parser.parse_args()
    try:
        result = (propose(args.scene,args.style) if args.scene else
                  audit(args.session,args.bpm,args.offset))
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()

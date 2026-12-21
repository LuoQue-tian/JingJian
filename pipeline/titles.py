"""Bilingual captions for the Spect vertical template."""
import re
from PIL import ImageFont
def stamp(s,ass=False):
    f=100 if ass else 1000
    t,u=divmod(round(s*f),f)
    return f'0:{t//60:02}:{t%60:02}.{u:02}' if ass else f'00:{t//60:02}:{t%60:02},{u:03}'
styles="""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes
WrapStyle: 2
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: En,Georgia,70,&H00D8EEFF,&H00FFFFFF,&H00221808,&H00221808,0,-1,0,0,100,100,0,0,1,0,0,5,0,0,0,1
Style: Zh,Microsoft YaHei,44,&H00CBD9C6,&H00FFFFFF,&H00221808,&H00221808,0,0,0,0,100,100,1,0,1,0,0,5,0,0,0,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"""
def highlight(s):
    return re.sub(r'\b(inspect(?:ed)?|retrospect|retro|spect|fringe|golden thread|back|look closely)\b',lambda m:r'{\1c&H86CBFF&}'+m[0]+r'{\1c&HD8EEFF&}',s,flags=re.I)
wrap={0:'Wait. What did we leave behind?',5:'So let’s go back|and look again.',7:'Can you finish the sentence?',8:'In retrospect, we should|have checked the bench.',10:'One golden thread|has come loose.',16:'To inspect is|to look closely.',17:'There it is,|right by the fringe.',18:'Inspect the scarf|before you pack it.',21:'Which word means|to look closely?',25:'In retrospect, I should have|inspected the scarf.'}

def captions(story,cues,dest):
    if len(story)!=len(cues): raise ValueError('cue count')
    srt=[[],[]]
    ass=[styles]
    last=0
    font=ImageFont.truetype('C:/Windows/Fonts/georgiai.ttf',70)
    chinese=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',44)
    for i,((_,en,zh,*_),cue) in enumerate(zip(story,cues)):
        at,end=cue['start']/48000,cue['stop']/48000
        limit=cues[i+1]['start']/48000-.11 if i+1<len(cues) else 74.35
        a=max(0,at-.065)
        b=min(limit,max(at+1.32,end+.265,at+len(en)/14.3))
        if not last<=a<b<=75:raise ValueError(f'caption timing {i+1}')
        last=b
        for arr,s in zip(srt,[en,zh]):
            if not s.strip() or re.search(r'[{}\\\r\n]',s):raise ValueError(f'caption text {i+1}')
            arr.append(f'{i+1}\n{stamp(a)} --> {stamp(b)}\n{s}\n')
        preset=wrap.get(i,'')
        ticket=i==8 and preset.replace('|',' ')==en
        if preset.replace('|',' ')==en:lines=preset.split('|')
        elif font.getlength(en)>1115 and ' ' in en:
            splits=[(en[:j],en[j+1:]) for j,c in enumerate(en) if c==' ']
            lines=min(splits,key=lambda pair:max(map(font.getlength,pair)))
        else:lines=[en]
        for j,line in enumerate(lines):
            if ticket:continue
            fs=min(82 if i in (2,12,22,24) else 73,int(70*956/max(1,font.getlength(line))))
            if fs<48:raise ValueError(f'English too wide at {i+1}')
            y=1591 if len(lines)==1 else 1562+71*j
            text=highlight(line)
            ass.append(rf'Dialogue: 0,{stamp(a,1)},{stamp(b,1)},En,,0,0,0,,{{\move(540,{y+8},540,{y},0,126)\fs{fs}\fad(65,95)}}{text}')
        y=1622 if ticket else 1710
        z=min(44,int(44*956/max(1,chinese.getlength(zh)+len(zh))))
        if z<32:raise ValueError(f'Chinese too wide at {i+1}')
        ass.append(rf'Dialogue: 0,{stamp(a,1)},{stamp(b,1)},Zh,,0,0,0,,{{\pos(540,{y})\fs{z}\fad(86,100)}}{zh}')
    for name,rows in zip(['English.srt','Chinese.srt','Bilingual.ass'],[*srt,ass]):
        (dest/name).write_text('\n'.join(rows),'utf8')


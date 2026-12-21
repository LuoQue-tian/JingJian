"""Original typography and test tones, no stock images, fonts or clips distributed."""
from pathlib import Path
import os,subprocess,tempfile,shutil
OUT = Path(__file__).resolve().parent/'demo'
OUT.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as wd:
    shutil.copyfile(Path(os.environ['WINDIR'])/'Fonts'/'segoeuib.ttf',Path(wd)/'type.ttf')
    def generate(name,seconds,hz,base,accent,title,extra=''):
        vf = (extra + "drawbox=x=42:y=43:w=556:h=2:c="+accent+":t=fill,"
              "drawbox=x=42:y=293:w=556:h=2:c="+accent+":t=fill,"
              "drawtext=fontfile=type.ttf:text='JINGJIAN     /     "+title+"':x=44:y=61:fontsize=19:fontcolor="+accent+","
              "drawtext=fontfile=type.ttf:text='%{pts\\:hms}':x=40:y=139:fontsize=64:fontcolor=white,"
              "drawtext=fontfile=type.ttf:text='SOURCE    "+name.upper()+"    /    "+str(hz)+" HZ':x=44:y=255:fontsize=17:fontcolor="+accent+","
              "drawtext=fontfile=type.ttf:text='*':x=44+525*mod(t\\,10)/10:y=304:fontsize=32:fontcolor="+accent)
        subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i',f'color=c={base}:s=640x360:r=30:d={seconds}',
            '-f','lavfi','-i',f'sine=frequency={hz}:duration={seconds}:sample_rate=48000',
            '-vf',vf,'-af','volume=0.32','-ac','2','-c:a','aac','-b:a','96k','-c:v','libx264',
            '-pix_fmt','yuv420p','-crf','23','-g','60','-threads','4','-preset','veryfast',OUT/(name+'.mp4')],cwd=wd,check=True)
    generate('Dawn',9,440,'0x164951','0x91f5d5','01   MORNING')
    generate('Dusk',10,660,'0x693d54','0xffcf90','02   EVENING')
    def stamp(s):return f'00:{s//60:02}:{s%60:02},000'
    cues = []
    for i in range(22):
        t = 30*i+10
        msg = {2:'清晨的光线穿过窗户，落在桌面上。',10:'中午的光线很硬，树影边缘变得清晰。',18:'傍晚的光线变暖，影子慢慢拉长。'}.get(i,'观察记录，第'+str(i+1)+'处。风吹动了树叶。')
        cues.append(f'{i+1}\n{stamp(t)} --> {stamp(t+6)}\n{msg}\n\n')
    (OUT/'Field.srt').write_text(''.join(cues),encoding='utf-8')
    generate('Field',660,330,'0x163340','0xffd683','FIELD NOTES',
             r"drawbox=t=fill:c=0x997040:enable='gte(mod(t,60),30)',")

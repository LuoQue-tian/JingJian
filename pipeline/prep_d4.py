"""Warm up the offline voice cache without importing a phonemizer."""
from . import voiceflow as wf
def prepare(d,limit):
    n=0
    story=[]
    for s in d['shots']:
        for c in s['cues']:
            story.append([n*d['fps'][1]/d['fps'][0]+c['offset']/d['rate'],c['en'],c['zh'],c['ipa'],c['speed']])
        n+=s['frames']
    return wf.execute(wf.make_plan(story,'kokoro',n*d['fps'][1]/d['fps'][0]),wf.HOME/'work',limit)
if __name__=='__main__':print(prepare(wf.read(wf.HOME/'lantern.json'),11))

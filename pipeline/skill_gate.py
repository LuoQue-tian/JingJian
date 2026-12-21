"""F3 evidence assessment. No promotion, no inference that an export is human."""
import argparse,uuid,re
from collections import Counter
from pathlib import Path
from . import roles as r,blind_studies as bs,voiceflow as wf
from .executor import check

def suite():
    data=wf.read(bs.WORK/'suite.json')
    pairs=data['pairs']
    check(wf.digest(r.SKILL)==r.SKILL_PIN and data['version']==wf.key(pairs),'候选或套件版本已变化')
    check(len(pairs)==len(r.PINS)*len(r.AXES) and
          {(t['topic'],t['axis']) for t in pairs}=={(a,b) for a in r.PINS for b in r.AXES},'对照不全')
    for t in pairs:
        check(t['source']==r.PINS[t['topic']] and t['skill']==r.SKILL_PIN and t['verified'] is True and
              t['id']==t['topic']+'-'+t['axis'] and t['parameters']==bs.PARAMS[t['axis']] and
              t['hash']==wf.key({k:v for k,v in t.items() if k!='hash'}) and
              re.fullmatch('[0-9a-f]{20}',t['folder']),'试验来源或参数漂移')
        folder=bs.WORK/t['folder']
        check(wf.read(folder/'record.json')==t and wf.digest(folder/'pair.mp4')==t['video'],'试验片已变化')
    for topic in r.PINS:
        check(r.audit(r.source(topic))['passed'],'交付包已变化')
    return data

def validate(doc,s):
    check(isinstance(doc,dict) and set(doc)=={'format','version','session','origin','answers'},'未识别的评价格式')
    check(doc['format']=='f3-blind-1' and doc['version']==s['version'],'套件过期')
    check(doc['origin']=='browser-unverified','测试票或来源不明')
    key=str(uuid.UUID(doc['session']))
    check(key==doc['session'],'无效会话')
    pairs={p['id']:p for p in s['pairs']}
    check(isinstance(doc['answers'],dict) and set(doc['answers'])==set(pairs),'未完整观看并评价')
    votes=[]
    for name,t in pairs.items():
        a=doc['answers'][name]
        check(isinstance(a,dict) and set(a)=={'pair','order','frame','choice','reason','watched'},'投票结构错误')
        check(a['pair']==t['hash'] and a['watched'] is True,'错版或未看完')
        check(type(a['order']) is int and a['order'] in (0,1),'左右映射错误')
        check(type(a['frame']) is int and 0<=a['frame']<t['frames'],'帧超界')
        check(a['choice'] in ('A','B','tie') and isinstance(a['reason'],str) and
              0<len(a['reason'].strip())<=500,'请记录具体理由')
        choice='tie' if a['choice']=='tie' else ('baseline','candidate')[a['order']^(a['choice']=='B')]
        votes.append(dict(study=name,pair=t['hash'],topic=t['topic'],axis=t['axis'],choice=choice,
                          frame=t['start']+a['frame'],reason=a['reason']))
    return key,votes

def decision(axis,counts,counter):
    reasons=[]
    for topic in r.PINS:
        row=counts[topic+'-'+axis]
        if not sum(row.values()):reasons.append(topic+' 无已核验真人评价')
        elif row.get('candidate',0)*2<=sum(row.values()):reasons.append(topic+' 候选未获多数')
    if counter=='regression':reasons.append('反例出现退化')
    elif counter!='checked':reasons.append('反例复核缺失')
    return dict(status='hold' if reasons else 'manual-review-only',blockers=reasons,
                risk=r.AXES[axis][2],defaultChanged=False,promoted=False)

def evaluate(s,documents,confirmation=None):
    # Confirmation is supplied separately after manual verification. Browser exports
    # cannot attest their own provenance. A successful check never writes a Skill.
    approved={};counter={}
    if confirmation is not None:
        check(isinstance(confirmation,dict) and confirmation.get('version')==s['version'] and
              confirmation.get('skill')==r.SKILL_PIN,'独立复核版本不符')
        approved=confirmation.get('sessions',{})
        counter=confirmation.get('counterexamples',{})
        check(isinstance(approved,dict) and isinstance(counter,dict),'复核记录格式错误')
    counts={p['id']:Counter() for p in s['pairs']}
    pending=[];rejected=[];seen={};conflict=set();reviews=[];assessors=set()
    for doc in documents:
        digest=wf.key(doc)
        try:key,votes=validate(doc,s)
        except (ValueError,TypeError,KeyError,AttributeError) as exc:
            rejected.append(dict(hash=digest,reason=str(exc)))
            continue
        if key in seen and seen[key][0]!=digest:conflict.add(key)
        seen[key]=(digest,votes)
    for key,(digest,votes) in seen.items():
        if key in conflict:
            rejected.append(dict(session=key,reason='同一会话内容冲突，全部隔离'))
            continue
        proof=approved.get(key)
        if not (isinstance(proof,dict) and proof.get('export')==digest and proof.get('verifiedHuman') is True
            and proof.get('blind') is True and isinstance(proof.get('witness'),str) and proof['witness'].strip()
            and isinstance(proof.get('reviewer'),str) and proof['reviewer'].strip()):
            pending.append(dict(session=key,hash=digest,reason='需独立核实真人来源及盲评过程'))
            continue
        person=proof['reviewer'].strip()
        if person in assessors:
            rejected.append(dict(session=key,reason='重复评审人，等待核对'))
            conflict.add(key)
            continue
        assessors.add(person)
        for v in votes:counts[v['study']][v['choice']]+=1
        reviews.append(dict(session=key,export=digest,votes=votes))
    results={}
    for axis in r.AXES:
        evidence=counter.get(axis,{})
        check(isinstance(evidence,dict),'反例复核记录无效')
        state=evidence.get('state')
        if state=='checked' and not (isinstance(evidence.get('reason'),str) and evidence['reason'].strip()
                and evidence.get('pairs')==[p['hash'] for p in s['pairs'] if p['axis']==axis]):state='pending'
        d=decision(axis,counts,state)
        if conflict:
            d['status']='hold'
            d['blockers'].append('存在冲突，需先核实')
        results[axis]=dict(d,counterEvidence=evidence)
    return dict(version=s['version'],skill=r.SKILL_PIN,verifiedSessions=len(reviews),pending=pending,
        rejected=rejected,counts=counts,reviews=reviews,axes=results,promoted=False,defaultChanged=False,
        rollback='沿用当前项目默认。候选与评审结果独立存放，程序无晋升写入接口。')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('exports',nargs='*',type=Path)
    ap.add_argument('--confirmation',type=Path)
    args=ap.parse_args()
    print(wf.encode(evaluate(suite(),[wf.read(p) for p in args.exports],
           wf.read(args.confirmation) if args.confirmation else None)))


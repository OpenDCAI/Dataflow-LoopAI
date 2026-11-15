"""Final-answer extraction and bounded Math-Verify grading, shared by every model."""
import re

def final_answer(text):
    if '</think>' in text:text=text.rsplit('</think>',1)[1]
    elif '<think>' in text:return None
    matches=list(re.finditer(r'\\boxed\s*\{',text))
    if not matches:return None
    start=matches[-1].end();depth=1
    for i in range(start,len(text)):
        if i and text[i-1]=='\\':continue
        if text[i]=='{':depth+=1
        elif text[i]=='}':depth-=1
        if depth==0:return text[start:i].strip()
    return None

def normalized(text):
    return re.sub(r'\s+','',str(text).strip().strip('$').replace('\\left','').replace('\\right',''))

def canonical_reference(text,source=''):
    value=str(text).strip().strip('$')
    if source!='gaokao2023en':return value
    # This published source double-escapes scalar LaTeX. Preserve matrix row separators.
    if '\\begin' not in value:value=value.replace('\\\\','\\')
    compact=normalized(value)
    builder=re.fullmatch(r'\\\{([A-Za-z])(?:\||:|\\mid)(.+)\\\}',compact)
    if builder:
        variable,condition=builder.groups()
        condition=condition.replace('\\leq','<=').replace('\\le','<=').replace('\\geq','>=').replace('\\ge','>=')
        bounds=re.fullmatch(r'(.+?)(<=|<)'+re.escape(variable)+r'(<=|<)(.+)',condition)
        if bounds:
            lo,lower,upper,hi=bounds.groups()
            return ('[' if lower=='<=' else '(')+lo+','+hi+(']' if upper=='<=' else ')')
    return value

def equivalent(gold,prediction,source=''):
    if not prediction:return False
    was_builder=source=='gaokao2023en' and ('|' in str(gold) or '\\mid' in str(gold)) and '\\{' in str(gold)
    gold=canonical_reference(gold,source);prediction=canonical_reference(prediction,source)
    if was_builder and gold[:1] in ('[','(') and gold[-1:] in (']',')'):
        candidate=normalized(prediction)
        if not candidate or candidate[0]!=gold[0] or candidate[-1]!=gold[-1]:return False
    if normalized(gold)==normalized(prediction):return True
    from math_verify import LatexExtractionConfig,parse,verify
    try:
        def extract(text):
            return parse('\\boxed{'+str(text).strip().strip('$')+'}',extraction_config=[LatexExtractionConfig()],
                         fallback_mode='no_fallback',parsing_timeout=2)
        left,right=extract(gold),extract(prediction)
        return bool(left and right and verify(left,right,strict=True,timeout_seconds=2))
    except Exception:return False

def score(item):
    row,generation=item
    assert row['id']==generation['id'],'Generation belongs to a different benchmark question'
    answer=final_answer(generation['raw_prediction'])
    correct=equivalent(row['gold_answer'],answer,row['benchmark'])
    return {**row,**generation,'predicted_answer':answer,'answer_equivalent':correct,
            'reference_for_scoring':canonical_reference(row['gold_answer'],row['benchmark']),
            'correct':correct and generation['finish_reason']=='stop'}

#!/usr/bin/env python3
"""Validate source quotas and merge question/final-answer records without rewriting them."""
from __future__ import annotations
import argparse,collections,hashlib,json,os,re
from pathlib import Path

SOURCES=[('conic10k',None),('math_train',7500),('numinamath_1_5',10000),
         ('deepmath_103k',10000),('gsm8k',7473),('openthoughts_114k_math',10000)]

def sha(path):
 d=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(2**20),b''):d.update(b)
 return d.hexdigest()

def read(path):
 with path.open() as f:
  for line in f:
   if line.strip():yield json.loads(line)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True);args=p.parse_args()
 root=Path(args.root).resolve();destination=root/'math_candidates.jsonl';temporary=destination.with_suffix('.jsonl.tmp')
 lineage=root/'math_candidates.sources.jsonl';lineage_tmp=lineage.with_suffix('.jsonl.tmp')
 manifests=[];seen=collections.defaultdict(list);answer_counts=collections.Counter();total=0
 with temporary.open('w') as merged,lineage_tmp.open('w') as index:
  for source,expected in SOURCES:
   path=root/source/'normalized.jsonl';manifest_path=root/source/'manifest.json'
   if not path.exists() or not manifest_path.exists():raise FileNotFoundError(f'Incomplete source: {source}')
   count=0;unique=set()
   for source_index,row in enumerate(read(path)):
    if set(row)!={'question','gold answer'}:raise ValueError(f'{source}:{source_index} wrong fields')
    if any(not isinstance(v,str) or not v.strip() for v in row.values()):raise ValueError(f'{source}:{source_index} empty/non-text field')
    if any(t in row['gold answer'] for t in ['<think>','</think>','<|begin_of_thought|>','<|end_of_thought|>']):raise ValueError(f'{source}:{source_index} reasoning leaked into final answer')
    key=re.sub(r'\s+',' ',row['question']).strip();unique.add(key)
    digest=hashlib.sha256(key.encode()).hexdigest();seen[digest].append(dict(row_index=total,source=source,source_row_index=source_index,answer_sha256=hashlib.sha256(row['gold answer'].encode()).hexdigest()))
    merged.write(json.dumps(row,ensure_ascii=False)+'\n')
    index.write(json.dumps(dict(row_index=total,source=source,source_row_index=source_index,question_sha256=hashlib.sha256(row['question'].encode()).hexdigest()),ensure_ascii=False)+'\n')
    answer_counts[len(row['gold answer'])//100*100]+=1;count+=1;total+=1
   if expected is not None and count!=expected:raise ValueError(f'{source}: expected {expected}, got {count}')
   if source=='conic10k' and count==0:raise ValueError('Conic train empty after rationale filter')
   manifests.append(dict(source=source,rows=count,unique_questions=len(unique),normalized_path=str(path),sha256=sha(path),manifest_path=str(manifest_path),manifest_sha256=sha(manifest_path)))
  for stream in (merged,index):stream.flush();os.fsync(stream.fileno())
 temporary.replace(destination);lineage_tmp.replace(lineage)
 duplicates=[dict(question_normalized_sha256=k,occurrences=vs,distinct_raw_answers=len({v['answer_sha256'] for v in vs})) for k,vs in seen.items() if len(vs)>1]
 duplicate_path=root/'duplicate_questions.jsonl'
 with duplicate_path.open('w') as f:
  for row in duplicates:f.write(json.dumps(row,ensure_ascii=False)+'\n')
 report=dict(total_rows=total,fields=['question','gold answer'],sources=manifests,output=str(destination),sha256=sha(destination),lineage=str(lineage),lineage_sha256=sha(lineage),
             selection_policy='Preserve requested per-source quotas and original source order; concatenate without cross-source deduplication.',
             duplicate_question_groups=len(duplicates),duplicate_extra_rows=sum(len(r['occurrences'])-1 for r in duplicates),
             groups_with_different_raw_answers=sum(r['distinct_raw_answers']>1 for r in duplicates),duplicates_report=str(duplicate_path),
             empty_fields=0,answer_length_histogram=dict(answer_counts))
 (root/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps(dict(total_rows=total,sources={r['source']:r['rows'] for r in manifests},output=str(destination),sha256=report['sha256'],duplicate_question_groups=len(duplicates)),ensure_ascii=False,indent=2))

if __name__=='__main__':main()

#!/usr/bin/env python3
"""Static SRS/Master/OpenAPI inventory consistency check; not a runtime test."""
from pathlib import Path
import re,csv,sys,yaml
ROOT=Path(__file__).resolve().parent
MASTER=ROOT/'MASTER_SPEC_PropAgent_AI_v2.4.3.md'; SRS=ROOT/'SRS_v1.0.1_PROPOSED.md'
OPENAPI=ROOT/'openapi.yaml'; TRACE=ROOT/'srs_api_traceability_v1.0.1.csv'
MR=re.compile(r'^\|\s*(GET|POST|PATCH|PUT|DELETE)\s*\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|\s*(.*?)\s*\|$',re.M)
SR=re.compile(r'^\|\s*(GET|POST|PATCH|PUT|DELETE)\s*\|\s*`([^`]+)`\s*\|\s*[^|]+\|\s*[^|]+\|$',re.M)
def section(p,a,b):
 t=p.read_text(encoding='utf-8'); i=t.index(a); j=t.index(b,i); return t[i:j]
def main():
 m=section(MASTER,'## 🎯 SECTION 13','## 🎯 SECTION 14')
 s=section(SRS,'### 13.2 Endpoint catalogue','### 13.3 Example: property search')
 mo={(x.group(1).lower(),x.group(2)) for x in MR.finditer(m)}
 so={(x.group(1).lower(),x.group(2)) for x in SR.finditer(s)}
 doc=yaml.safe_load(OPENAPI.read_text(encoding='utf-8'))
 oo={(method,path) for path,item in doc['paths'].items() for method in item if method in {'get','post','patch','put','delete'}}
 errors=[]
 if mo!=so: errors.append(f'Master/SRS route mismatch: master={len(mo)}, srs={len(so)}, missing={sorted(mo-so)}, extra={sorted(so-mo)}')
 if mo!=oo: errors.append(f'Master/OpenAPI route mismatch: master={len(mo)}, OpenAPI={len(oo)}, missing={sorted(mo-oo)}, extra={sorted(oo-mo)}')
 with TRACE.open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
 if len(rows)!=77: errors.append(f'Expected 77 source traceability rows, found {len(rows)}')
 if any('runtime implementation/tests not executed' not in r['Verification status'] for r in rows): errors.append('A traceability row has an inaccurate verification status')
 if errors: print('SYNC CHECK: FAIL\n'+'\n'.join(errors)); return 1
 print(f'SYNC CHECK: PASS — {len(mo)} method/path operations match across Master, SRS and OpenAPI; {len(rows)} traceability rows present.')
 print('Scope: static document and API inventory only; runtime behavior is not tested.')
 return 0
if __name__=='__main__': raise SystemExit(main())

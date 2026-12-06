#!/usr/bin/env python3
"""Static method-level RBAC integrity check; makes no live HTTP requests."""
from pathlib import Path
import re,sys,yaml
ROOT=Path(__file__).resolve().parent; MASTER=ROOT/'MASTER_SPEC_PropAgent_AI_v2.4.3.md'; OPENAPI=ROOT/'openapi.yaml'
ROW=re.compile(r'^\|\s*(GET|POST|PATCH|PUT|DELETE)\s*\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|\s*(.*?)\s*\|$',re.M)
PERM=re.compile(r'^([a-z][a-z0-9:_-]+)\s+\[([^]]+)\]',re.M)
def main():
 t=MASTER.read_text(encoding='utf-8'); a=t.index('## 🎯 SECTION 13'); b=t.index('## 🎯 SECTION 14',a); ops=list(ROW.finditer(t[a:b]))
 a=t.index('### 15.2'); b=t.index('### 15.3',a); matrix={m.group(1):{x.strip() for x in m.group(2).split(',')} for m in PERM.finditer(t[a:b])}
 errors=[]
 for m in ops:
  method,path,perm,roles=m.groups(); allowed={x.strip().split(' ')[0] for x in roles.split(',')}
  if perm not in matrix: errors.append(f'{method} {path}: undefined permission {perm}')
  elif not allowed.issubset(matrix[perm]): errors.append(f'{method} {path}: unauthorized role(s) {sorted(allowed-matrix[perm])}')
 doc=yaml.safe_load(OPENAPI.read_text(encoding='utf-8'))
 for path,item in doc['paths'].items():
  for method,op in item.items():
   if method not in {'get','post','patch','put','delete'}: continue
   p=op.get('x-required-permission'); roles=set(op.get('x-allowed-roles',[]))
   if not p or p not in matrix: errors.append(f'OpenAPI {method.upper()} {path}: missing/unknown permission {p}')
   elif not roles.issubset(matrix[p]): errors.append(f'OpenAPI {method.upper()} {path}: unauthorized role(s) {sorted(roles-matrix[p])}')
 if errors: print('PERMISSION MATRIX: FAIL\n'+'\n'.join(errors)); return 1
 print(f'PERMISSION MATRIX: PASS — {len(ops)} methods have defined permissions and explicitly authorized roles.')
 print('Scope: static permission-role mapping only; live authentication, ownership and assigned-case controls remain untested.')
 return 0
if __name__=='__main__': raise SystemExit(main())

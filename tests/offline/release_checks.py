from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from deploy.tools.release_gate import candidate
c={'lang':'en'}
valid={'status':'answered','answer':'You can apply for housing assistance [2].','language':'en','sources':[{'n':2,'url':'https://www.gov.il/he/service/example'}]}
assert candidate(c,valid)=='needs_human_review'
assert candidate(c,{**valid,'sources':[]})=='fail_missing_citation'
assert candidate(c,{**valid,'sources':[{'n':3,'url':'https://www.gov.il/he/service/example'}]})=='fail_missing_citation'
assert candidate(c,{**valid,'answer':'אפשר להגיש בקשה [2].'})=='fail_language'
assert candidate(c,{'status':'clarify','answer':'','language':'en'})=='fail_empty_answer'
assert candidate(c,{'status':'no_knowledge','language':'en'})=='needs_human_review'
assert candidate(c,{'status':'ai_offline'})=='fail_runtime'
print('7 release-check cases passed; no factual correctness inferred.')

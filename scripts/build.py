from pathlib import Path
import json,re,shutil,markdown
root=Path(__file__).resolve().parents[1];out=root/'site'
if out.exists():shutil.rmtree(out)
out.mkdir();shutil.copytree(root/'assets',out/'assets')
items=[]
for f in sorted((root/'reports').glob('????-??-??.md'),reverse=True):
    text=f.read_text(encoding='utf-8');items.append({'date':f.stem,'title':'全球热缩管行业技术与市场情报周报','html':markdown.markdown(text,extensions=['tables','fenced_code'])})
data=json.dumps(items,ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
(out/'index.html').write_text((root/'assets/index.html').read_text(encoding='utf-8').replace('__DATA__',data),encoding='utf-8')
(out/'.nojekyll').touch();print('Built',len(items),'reports')

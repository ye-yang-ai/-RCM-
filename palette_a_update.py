"""Apply approved method palette while retaining numerical and document content."""
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
from io import BytesIO
import csv,json,re,shutil
from lxml import etree as E
from PIL import Image

ROOT=Path(__file__).resolve().parent
BUILD=ROOT/'ppt'/'.build'/'palette_a'
BACKUP=BUILD/'before'
COLORS={'tracking':'#2563EB','penalty':'#EA580C','hard':'#16A34A','smooth':'#9333EA'}
OLD={
 'ba5a34':'2563EB','b65b35':'2563EB','b85f36':'2563EB',
 'b78b16':'EA580C','a58413':'EA580C','a88d27':'EA580C',
 '207b88':'16A34A','237c85':'16A34A','207d88':'16A34A',
 '6453a0':'9333EA','65529d':'9333EA','6953a2':'9333EA'}
def digest(data):return sha256(data).hexdigest()
def pixel_digest(data):
 try:
  im=Image.open(BytesIO(data))
  if im.width*im.height>20_000_000:return None
  im=im.convert('RGBA')
  return digest(str(im.size).encode()+im.tobytes())
 except Exception:return None
def replace_colors(text):
 for old,new in OLD.items():text=re.sub(old,new,text,flags=re.I)
 return text
def scientific_assets():
 return list((ROOT/'results'/'figures').glob('*'))+list((ROOT/'paper'/'.build'/'figures').glob('*.png'))+list((ROOT/'paper'/'.build'/'illustration_update').glob('*.png'))
def prepare():
 BUILD.mkdir(parents=True,exist_ok=True)
 assert not (BUILD/'snapshot.json').exists(),'Snapshot already exists; do not overwrite the original backup.'
 files=[ROOT/'rcm_sim'/'plotting.py',ROOT/'rcm_sim'/'animation.py',ROOT/'viewer_template.html',ROOT/'results'/'report.html',ROOT/'results'/'animations'/'noisy_comparison.gif',ROOT/'paper'/'.build'/'prepare_figures.py',ROOT/'paper'/'.build'/'illustration_update'/'figures.py',ROOT/'ppt'/'.build'/'build_deck.mjs']
 files+=scientific_assets()+list((ROOT/'paper').glob('*.docx'))+list((ROOT/'ppt'/'成品').glob('*.pptx'))+list((ROOT/'ppt'/'成品').glob('*.zip'))
 hashes={}
 for p in files:
  if not p.is_file():continue
  dest=BACKUP/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
  hashes[str(p.relative_to(ROOT))]=digest(p.read_bytes())
 asset_hashes={str(p.relative_to(ROOT)):{'sha256':digest(p.read_bytes()),'pixels':pixel_digest(p.read_bytes())} for p in scientific_assets() if p.is_file()}
 numerical={str(p.relative_to(ROOT)):digest(p.read_bytes()) for p in (ROOT/'results').rglob('*.csv')}
 (BUILD/'snapshot.json').write_text(json.dumps({'files':hashes,'assets':asset_hashes,'numerical':numerical},ensure_ascii=False,indent=2),encoding='utf-8')
 for p in files[:4]+files[5:8]:
  s=p.read_text(encoding='utf-8');s=replace_colors(s)
  if p.name=='build_deck.mjs':
   s=s.replace("purple:'#9333EA',rust:'#2563EB'","purple:'#9333EA',rust:'#2563EB',penalty:'#EA580C'")
   s=s.replace("'有限惩罚  μ>0',575,547,630,40,27,C.rust","'有限惩罚  μ>0',575,547,630,40,27,C.penalty")
  p.write_text(s,encoding='utf-8')
 (ROOT/'method_colors.json').write_text(json.dumps({'approved_scheme':'A','methods':{k:{'label':v,'hex':COLORS[k]} for k,v in {'tracking':'M1 仅跟踪','penalty':'M2 有限惩罚','hard':'M3 显式约束','smooth':'M4 约束加平滑'}.items()}},ensure_ascii=False,indent=2),encoding='utf-8')
 print('Backed up files and updated palette sources')

def patch_documents():
 snapshot=json.loads((BUILD/'snapshot.json').read_text(encoding='utf-8'))
 byhash={};bypixel={}
 for name,old in snapshot['assets'].items():
  p=ROOT/name
  if p.is_file() and p.suffix=='.png':
   byhash[old['sha256']]=p
   if old['pixels']:bypixel[old['pixels']]=p
 reports=[]
 sources=list((ROOT/'paper').glob('*.docx'))+list((ROOT/'ppt'/'成品').glob('*.pptx'))
 for source in sources:
  backup=BACKUP/source.relative_to(ROOT)
  assert backup.is_file()
  changed=[];images=[];newparts={}
  with ZipFile(backup) as z:
   for name in z.namelist():
    data=z.read(name)
    if '/media/' in name and name.endswith('.png'):
     asset=byhash.get(digest(data)) or bypixel.get(pixel_digest(data))
     if asset is not None:
      new=asset.read_bytes()
      if new!=data:newparts[name]=new;images.append({'part':name,'asset':str(asset.relative_to(ROOT))})
    elif source.suffix=='.pptx' and name.endswith('.xml') and name.startswith(('ppt/slides/','ppt/charts/','ppt/theme/')):
     original=E.fromstring(data);root=E.fromstring(data)
     ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main','p':'http://schemas.openxmlformats.org/presentationml/2006/main'}
     for color in root.findall('.//a:srgbClr',ns):
      value=color.get('val','').lower()
      if value in OLD:color.set('val',OLD[value])
     for shape in root.findall('.//p:sp',ns):
      text=''.join(shape.xpath('.//a:t/text()',namespaces=ns))
      if '有限惩罚' in text or text=='RCM惩罚权重扫描':
       for color in shape.findall('.//a:srgbClr',ns):
        if color.get('val') in ['2563EB','16A34A']:color.set('val','EA580C')
     if name.endswith('/chart4.xml'):
      cns='http://schemas.openxmlformats.org/drawingml/2006/chart'
      ans=ns['a']
      for marker in root.findall('.//{'+cns+'}marker'):
       prop=marker.find('{'+cns+'}spPr')
       if prop is None:prop=E.SubElement(marker,'{'+cns+'}spPr')
       line=prop.find('{'+ans+'}ln')
       if line is None:line=E.SubElement(prop,'{'+ans+'}ln',w='9525')
       for child in list(line):line.remove(child)
       fill=E.SubElement(line,'{'+ans+'}solidFill')
       E.SubElement(fill,'{'+ans+'}srgbClr',val='9333EA')
     if E.tostring(root)!=E.tostring(original):newparts[name]=E.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
   output=BUILD/source.name
   with ZipFile(output,'w') as dst:
    for entry in z.infolist():dst.writestr(entry,newparts.get(entry.filename,z.read(entry.filename)))
  with ZipFile(backup) as a,ZipFile(output) as b:
   assert a.namelist()==b.namelist()
   for n in a.namelist():
    if '/embeddings/' in n:assert a.read(n)==b.read(n),n
    if n.endswith('.xml'):
     ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main','w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main','c':'http://schemas.openxmlformats.org/drawingml/2006/chart'}
     ar=E.fromstring(a.read(n));br=E.fromstring(b.read(n))
     for xpath in ['//a:t/text()','//w:t/text()','//c:v/text()']:
      assert ar.xpath(xpath,namespaces=ns)==br.xpath(xpath,namespaces=ns),(n,xpath)
   changed=[n for n in a.namelist() if a.read(n)!=b.read(n)]
  reports.append({'source':str(source),'staged':str(output),'changed_parts':changed,'replaced_images':images})
 for d in ['paper/.build/figures','paper/.build/illustration_update']:
  for p in (ROOT/d).glob('*.png'):
   q=ROOT/'ppt'/'.build'/'assets'/p.name
   if q.exists():shutil.copy2(p,q)
 (BUILD/'document_patch_audit.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding='utf-8')
 for p in (ROOT/'ppt'/'成品'/'离线演示'/'仿真实验').glob('report.html'):
  shutil.copy2(ROOT/'results'/'report.html',p)
 shutil.copytree(ROOT/'results'/'figures',ROOT/'ppt'/'成品'/'离线演示'/'仿真实验'/'figures',dirs_exist_ok=True)
 numerical={str(p.relative_to(ROOT)):digest(p.read_bytes()) for p in (ROOT/'results').rglob('*.csv')}
 assert numerical==snapshot['numerical'],'Numerical data changed'
 print(json.dumps([{'file':Path(x['source']).name,'images':len(x['replaced_images']),'changed_parts':len(x['changed_parts'])} for x in reports],ensure_ascii=False))

if __name__=='__main__':
 import sys
 {'prepare':prepare,'patch':patch_documents}[sys.argv[1]]()

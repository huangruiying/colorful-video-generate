import os,json,cv2 as c,numpy as n
from faces import rows
from pathlib import Path
b=Path(os.environ['B'])
data=json.load(open(b/'批次清单.json'))['生成段']
def get(i):return json.load(open(data[i]['文件']))
def marks(i):
 return [(r,n.rint((n.array(pts).reshape(-1,2)-[312*(i%4),180*(i//4)]+.5)*8/3-.5).astype(int)) for r,*pts in rows[i]]
if __name__=='__main__':
 a=[]
 for i in range(32):
  im=c.imread(get(i)['首帧']['图片'])
  for role,p in marks(i):
   x,y=p[2];v=im[y-64:y+26,x-60:x+60].copy()
   for u,w in p:c.circle(v,(u-x+60,w-y+64),2,(0,255,0),-1)
   c.putText(v,str(i),(0,13),0,.46,(255,0,0),1)
   a.append(v)
 while len(a)%8:a.append(a[-1])
 c.imwrite('/tmp/facesmm.png',n.vstack([n.hstack(a[k:k+8]) for k in range(0,len(a),8)]))

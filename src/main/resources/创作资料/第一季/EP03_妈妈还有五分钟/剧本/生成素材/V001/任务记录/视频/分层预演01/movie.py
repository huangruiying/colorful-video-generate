from inspect_faces import *
from math import *
import subprocess,sys,wave
def folder(i):
 return Path(json.load(open(b/'任务记录/视频'/data[i]['编号']/'manman-video/进度.json'))['目录'])
def actors(i):return json.load(open(folder(i)/'定位.json'))
def frame(i):return c.imread(get(i)['首帧']['图片'])
def review():
 shots=[]
 for i in range(32):
  img=frame(i)
  for name,x,y,z,w,u,v,r in actors(i):
   for xx,yy in ((x,y),(z,w)):c.circle(img,(xx,yy),2,(0,255,0),-1)
   c.ellipse(img,(u,v),(r,round(.7*r)),0,0,360,(255,0,0),1)
   view=img[v-60:v+25,u-60:u+60].copy()
   c.putText(view,str(i),(0,14),0,.45,(255,0,0),1)
   shots.append(view)
 while len(shots)%8:shots.append(shots[-1])
 c.imwrite('/tmp/marks.jpg',n.vstack([n.hstack(shots[k:k+8]) for k in range(0,len(shots),8)]))
if __name__=='__main__' and len(sys.argv)==1:review()
# 面部部件按原稿坐标单独绘制，闭眼时保持瞳孔比例，表情不叠化。
ink=(24,30,57)
def oval(im,x,y,w,h,color,degree=0):
 c.ellipse(im,(round(x*8),round(y*8)),(round(w*8),round(h*8)),degree,0,360,color,-1,c.LINE_AA,3)
def clean(im,x,y,w,h,skin):
 oval(im,x,y,w,h,skin)
from parts import features,adjust,mouth
from functools import lru_cache
def portrait(im,p,t,i,seq,speaking,motion):
 role,x,y,z,w,u,v,r=p
 if i==8:return
 a,h,l,bb,g,rr,mu,mv,r,mh=features[sum(map(len,rows[:i]))+seq]
 idx=sum(map(len,rows[:i]))+seq
 dx,dy,ey=adjust.get(idx,(0,0,0))
 mu+=dx;mv+=dy;h+=ey;g+=ey
 mu,mv,r,mh=mouth.get(idx,(60,60,r,mh))
 ox,oy=n.array(p[-3:-1])-[60,64]
 x,y,z,w,u,v=map(int,(ox+a,oy+h,ox+bb,oy+g,ox+mu,oy+mv))
 phase=seq*.83+i*.23
 skin=tuple(map(int,im[v-int(r*.85)-2,u]))
 if skin[2]<235 or skin[1]<188 or skin[0]>197:skin=(170,207,253)
 delta=max(0,t-motion['开始毫秒']/1000)
 talking=role==speaking
 active=motion['人物'].startswith(role)
 action=motion['动作']
 laugh='笑' in action and active
 upset=('皱眉' in action or '收起笑容' in action) or i==31 and t>1.26
 # 口部按音节开合，停顿回到闭口。
 if role!='豆' or i in (15,16):
  oval(im,u,v,r+3,mh+3,skin)
  if talking or laugh or i==31 and 1.28<t<1.86:
   a=.5+.44*sin(21*delta+phase)+.06*sin(38*delta)
   if laugh:a=.85
   ww=r*(.62+.29*a)
   hh=max(1.6,r*(.1+.51*a))
   oval(im,u,v,ww,hh,ink)
   if hh>2.4:
    oval(im,u,v,ww-1.6,hh-1.4,(43,66,156))
    oval(im,u,v+hh*.32,ww*.56,hh*.42,(126,157,251))
    if hh>5 and not upset:oval(im,u,v-hh*.55,ww*.68,hh*.2,(229,245,255))
  else:
   c.ellipse(im,(u,v+(3 if upset else -2)),(max(4,round(r*.63)),4),0,198 if upset else 15,342 if upset else 165,ink,2,c.LINE_AA)
 if role=="豆":return
 blink=(t+phase)%3.68
 close=blink<.135 or laugh or (i==31 and (1.21<t<1.34 or 2.05<t<2.21))
 for q,(cx,cy) in enumerate([(x,y),(z,w)]):
  size=min(15,max(9,(z-x)*.31))
  if i==9 and role=='满':
   cx,cy=p[1+q*2:3+q*2]
   if t<4.2:continue
   oval(im,cx,cy,14,7,skin)
   oval(im,cx,cy,10,12,(242,249,255))
   oval(im,cx,cy,6,9,ink)
   oval(im,cx-2,cy-4,2,2,(255,255,255))
  size=[l,rr][q]
  if close and size:
   oval(im,cx,cy,size+3,min(21,size*.5+12),skin)
   c.ellipse(im,(cx,cy+(-3 if not laugh else 3)),(round(size),5),0,200 if laugh else 8,340 if laugh else 172,ink,2,c.LINE_AA)
  else:
   # 小范围眼神变化，不移动眼眶。
   roi=im[cy-8:cy+9,cx-7:cx+8]
   if False and n.mean(roi[:,:,2]<100)>.47:
    oval(im,cx+round(1.7*sin(phase+int(t/2.1))),cy-3,1.7,2,(241,251,255))
def scene(i):
 a=get(i)['动作时间轴']
 return a
def line(m):
 text=m['动作']
 if '“' in text and '”' in text:return text.split('“',1)[1].split('”')[0]
 return ''
def sample(i,t):
 m=next((x for x in scene(i) if x['开始毫秒']<=round(t*1000)<x['结束毫秒']),scene(i)[-1])
 im=frame(i)
 for q,p in enumerate(actors(i)):portrait(im,p,t,i,q,p[0],m)
 return im
if __name__=='__main__' and 'test' in sys.argv:
 a=[]
 for i in range(32):
  im=sample(i,1.53)
  for p in actors(i):
   x,y=p[-3:-1];a.append(im[y-60:y+25,x-60:x+60])
 while len(a)%8:a.append(a[-1])
 c.imwrite('/tmp/act.jpg',n.vstack([n.hstack(a[k:k+8]) for k in range(0,len(a),8)]))
if __name__=='__main__' and 'blink' in sys.argv:
 a=[]
 for i in range(32):
  for q,p in enumerate(actors(i)):
   im=sample(i,3.7-(q*.83+i*.23)%3.68);x,y=p[-3:-1];a.append(im[y-60:y+25,x-60:x+60])
 while len(a)%8:a.append(a[-1])
 c.imwrite('/tmp/blink.jpg',n.vstack([n.hstack(a[k:k+8]) for k in range(0,len(a),8)]))

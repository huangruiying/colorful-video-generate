from pads import *
from functools import lru_cache
def raised(im,x,y,scale,angle):
 # 掌心向外，五指分开。
 def pt(u,v):return (int(x+scale*(cos(angle)*u-sin(angle)*v)),int(y+scale*(sin(angle)*u+cos(angle)*v)))
 col=(170,210,251)
 for edge,color in [(4,ink),(0,col)]:
  c.line(im,pt(0,5),pt(-9,34),color,int(15*scale)+edge,c.LINE_AA)
  c.ellipse(im,pt(0,0),(int(14*scale)+edge//2,int(17*scale)+edge//2),degrees(angle),0,360,color,-1,c.LINE_AA)
  for k,(u,v) in enumerate([(-23,-9),(-14,-28),(-3,-34),(9,-31),(19,-23)]):
   c.line(im,pt((k-2)*5,-6),pt(u,v),color,int(7*scale)+edge,c.LINE_AA)
def face_motion(im,i,q,p,t,m,sp):
 # 用独立五官组合的小幅偏移表现视线和点头。
 role,x,y,z,w,u,v,r=p
 start=m['开始毫秒']*.001;end=m['结束毫秒']*.001
 phase=(t-start)/max(.1,end-start);gain=sin(pi*min(1,max(0,phase)))**2
 dx=0;dy=0
 if role==sp:dy=round(1.6*sin(phase*4*pi)*gain)
 if '点点头' in m['动作'] and role=='满':dy=round(5*gain)
 if '摇头' in m['动作'] and role=='满':dx=round(5*gain*sin(phase*5*pi))
 if i==22:dx=round((3 if role=='妈' else -3 if role=='满' else 0)*smooth(t/1.2))
 if i==3 and role=='妈':dy=round(3*gain)
 if i==5 and t<2.4:dy=round(3*gain)
 if not dx and not dy:return
 # 只移动口部内部和眼睛，不带动发际线。
 idx=sum(map(len,rows[:i]))+q
 a,h,l,bb,g,rr,mu,mv,r,mh=features[idx]
 mu,mv,r,mh=mouth.get(idx,(60,60,r,mh))
 u+=mu-60;v+=mv-64
 if role=='豆' or i in (8,31):return
 patch=im[v-mh-3:v+mh+4,u-r-3:u+r+4].copy()
 if patch.size:
  c.warpAffine(patch,n.float32([[1,0,dx],[0,1,dy]]),(patch.shape[1],patch.shape[0]),dst=im[v-mh-3:v+mh+4,u-r-3:u+r+4],borderMode=c.BORDER_REPLICATE)
@lru_cache(None)
def positions(i):return actors(i)
@lru_cache(None)
def timeline(i):return scene(i)
def act(i,t):
 m=next((a for a in timeline(i) if a['开始毫秒']<=round(t*1000)<a['结束毫秒']),timeline(i)[-1])
 im=src(i).copy()
 speaker=m['人物'][0] if line(m) else ''
 for q,p in enumerate(positions(i)):
  portrait(im,p,t,i,q,speaker,m)
  face_motion(im,i,q,p,t,m,speaker)
 control(im,i,t)
 move(im,i,t)
 if i==3 and t>10.8:
  f=smooth((t-10.8)/.65);raised(im,449,354-41*f,.9,-.25)
 if i==8:
  if 10.4<t<12.4:
   x=int(4*sin(t*17)*sin((t-10.4)*pi/2));im[205:351,389:474]=src(i)[205:351,389+x:474+x]
  if t>19.2:
   im[355:405,372:475]=src(i)[355:405,501:604]
   kid=src(7).copy();paste(im,kid,body(7),204+42*smooth((t-19.2)/.8),-30,.88)
 if i==29:
  kid=src(7).copy();portrait(kid,positions(7)[1],t,7,1,speaker,m)
  paste(im,kid,body(7),165+105*smooth(t/1.45),-8,.87)
  im[:,528:]=src(i)[:,528:]
  if t>9:raised(im,460,366-35*smooth((t-9)/.54),.85,-.18)
 if i==30 and t>22:
  im=c.convertScaleAbs(im,alpha=1-.42*smooth((t-22)/1.8))
 if i==0:
  a=smooth((t-.76)/.28)-smooth((t-1.55)/.37)
  if a:
   x,y=point(0,225,92)
   c.line(im,(x-32,y),(x-6,y),(84,147,198),10,c.LINE_AA)
   for width,col in [(13,ink),(8,(150,190,227))]:
    c.line(im,(x,y),(x-30,y+round(10*a)),col,width,c.LINE_AA)
 return im
if __name__=='__main__':
 shots=[]
 for i in range(32):
  im=act(i,[1,2,4,12,6,4,5,12,20,6,3,4,2,10,6,5,6,8,3,7,1,6,4,4,3,3,2,6,6,10,22,3][i])
  shots.append(c.resize(im,(312,180)))
 c.imwrite('/tmp/mmact.jpg',n.vstack([n.hstack(shots[i:i+4]) for i in range(0,32,4)]))

from movie import *
@lru_cache(None)
def head(i,q):
 p=actors(i)[q]; name,x,y,z,w,u,v,r=p
 s=round(max(14,z-x)*1.53)
 if i==8:s=57
 if i==31:s=63
 if i==18:s=67
 s=max(46,min(81,s))
 cx=(x+z)//2;cy=(y+w)//2-12
 top=max(0,cy-105);left=max(0,cx-113)
 region=source(i)[top:cy+112,left:cx+113]
 cx-=left;cy-=top
 yy,xx=n.mgrid[:region.shape[0],:region.shape[1]]
 dark=region[:,:,2]<121
 # 沿头部轮廓查找描线，位移只应用于抠出的前景。
 angles=n.linspace(0,2*pi,360,endpoint=False)
 radii=n.arange(1,98)
 xx0=n.clip(n.rint(cx+n.outer(n.cos(angles),radii)).astype(int),0,region.shape[1]-1)
 yy0=n.clip(n.rint(cy+n.outer(n.sin(angles),radii)).astype(int),0,region.shape[0]-1)
 predict=n.where(n.sin(angles)>0,(v-top+19-cy),s*1.1)
 predict=(n.cos(angles)**2/s**2+n.sin(angles)**2/predict**2)**(-.5)
 score=n.abs(radii-predict[:,None])+n.where(dark[yy0,xx0],0,28)+n.where(dark[yy0,n.clip(xx0,0,region.shape[1]-1)] & ~dark[n.roll(yy0,-2,axis=1),n.roll(xx0,-2,axis=1)],-7,0)
 ds=n.argmin(score,axis=1)
 ds=n.median([n.roll(ds,j) for j in range(-3,4)],axis=0).astype(int)
 pts=n.column_stack((xx0[n.arange(360),ds],yy0[n.arange(360),ds]))
 mask=n.zeros(region.shape[:2],'uint8');c.fillPoly(mask,[pts],255)
 return left,top,mask,cx,cy
@lru_cache(None)
def source(i):return frame(i)
if __name__=='__main__':
 a=[]
 for i in range(32):
  im=frame(i)
  for q,p in enumerate(actors(i)):
   if p[0]=='豆':continue
   x,y,m,_,_=head(i,q);roi=im[y:y+len(m),x:x+m.shape[1]]
   c.drawContours(roi,c.findContours(m,c.RETR_EXTERNAL,c.CHAIN_APPROX_SIMPLE)[0],-1,(0,255,0),2)
  a.append(c.resize(im,(240,138)))
 c.imwrite('/tmp/rig.jpg',n.vstack([n.hstack(a[i:i+4]) for i in range(0,32,4)]))

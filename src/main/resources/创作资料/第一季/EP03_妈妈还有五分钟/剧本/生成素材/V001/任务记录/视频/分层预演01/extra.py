from animated import *
def stroke(im,pts,width,fill):
 for w,col in [(width+5,ink),(width,fill)]:
  for x,y in zip(pts,pts[1:]):c.line(im,x,y,col,w,c.LINE_AA)
def hand(im,x,y,r=13):
 oval(im,x,y,r+2,r,ink)
 oval(im,x,y,r,r-2,(170,210,254))
 for d in [-4,1,6]:c.line(im,(x+d,y+3),(x+d+1,y+7),(86,133,203),1,c.LINE_AA)
def table(im,t,m):
 # 开盖后切到同场双人坐姿。
 if t>=5.4:
  im=src(5).copy()
  for q,p in enumerate(positions(5)):portrait(im,p,t,5,q,m['人物'][0] if line(m) else '',m)
  return im
 f=smooth((t-.42)/1.54)
 if f:
  top=round(318-82*f);l=round(187-22*f);r=524-l
  pts=n.array([(l,top),(r,top),(357,359),(167,359)])
  c.fillConvexPoly(im,pts,(162,177,195),c.LINE_AA);c.polylines(im,[pts],True,ink,3,c.LINE_AA)
  oval(im,262,(top+359)//2,13,5+7*f,(218,230,247))
 return im
@lru_cache(None)
def prop(i,coords):
 x,y,w,h=coords
 roi=src(i)[y:y+h,x:x+w].copy()
 mask=(roi[:,:,2]<145).astype('uint8')*255
 contours=c.findContours(c.morphologyEx(mask,c.MORPH_CLOSE,n.ones((3,3),'uint8')),c.RETR_EXTERNAL,c.CHAIN_APPROX_SIMPLE)[0]
 alpha=n.zeros_like(mask);c.drawContours(alpha,[max(contours,key=c.contourArea)],-1,255,-1)
 if i==13:
  alpha[:]=0
  c.fillPoly(alpha,[n.array([(4,28),(26,3),(76,3),(76,12),(57,45),(6,44)])],255)
 if i==17:
  alpha[:]=0
  c.fillPoly(alpha,[n.array([(20,37),(22,12),(33,2),(48,4),(47,33),(59,9),(76,8),(80,22),(64,47),(70,67),(58,81),(68,102),(58,121),(4,121),(0,106),(9,85),(3,70),(7,48)])],255)
 return roi,alpha
def put(im,i,box,x,y):
 obj,a=prop(i,box);h,w=a.shape;x=int(x-w/2);y=int(y-h/2)
 c.copyTo(obj,a,im[y:y+h,x:x+w])
def enrich(i,t):
 m=next((a for a in timeline(i) if a['开始毫秒']<=round(t*1000)<a['结束毫秒']),timeline(i)[-1])
 im=act(i,t)
 if i==4:return table(im,t,m)
 if i==13 and t>2.45:
  f=smooth((t-2.45)/1.32)-smooth((t-16.2)/.78)
  if f>.01:
   im[349:398,322:401]=src(13)[349:398,404:405]
   x,y=int(362-23*f),int(374-104*f)
   stroke(im,[(379,317),(366,329),(x+3,y)],19,(65,187,252))
   put(im,13,(322,349,79,49),x,y)
   hand(im,x+14,y+14)
 if i==17 and t>=6.4:
  f=smooth((t-6.4)/1.1)-smooth((t-20.5)/1.2)
  if f>.02:
   x,y=int(607-35*f),int(355-70*f)
   im[293:418,569:650]=src(17)[293:418,652:653]
   im[376:418,569:650]=src(17)[376:418,664:665]
   stroke(im,[(544,290),(552,326),(x-19,y+19)],24,(152,161,251))
   put(im,17,(568,293,82,125),x,y);hand(im,x-21,y+25)
 if i==25:
  f=smooth((t-3.3)/.64)-smooth((t-11.05)/.7)
  if f>.01:
   x,y=int(226+55*f),int(269-12*f)
   stroke(im,[(223,226),(229,259),(x,y)],18,(167,208,253))
   hand(im,x,y);stroke(im,[(x+3,y-4),(x+35,y+8)],7,(167,208,253))
  if t>11.9:return transfer(t)
 if i==28 and t>2:
  f=smooth((t-2)/1.5)
  im[367:389,399:470]=src(28)[367:389,392:393]
  for y in range(351,368):
   im[y,399:469]=src(28)[y,394:395]
  x,y=int(433-181*f),int(371-66*f)
  put(im,28,(398,351,73,39),x,y)
  if False:
   hand(im,x-23,y);hand(im,x+23,y)
 if i==30 and t>21.4:
  u=smooth((t-21.4)/1.64)
  mask=n.zeros((480,832),'uint8')
  pts=[(191,480),(214,432),(249,398),(290,372),(346,361),(395,340),(451,331),(514,337),(574,351),(641,379),(665,405),(682,480)]
  c.fillPoly(mask,[n.array(pts)],255)
  paste(im,im.copy(),mask,0,-30*u)
  im[447:,220:655]=im[447:448,220:655]
 return im
def transfer(t):
 # 道具特写，双手接触后再移交重量。
 im=c.resize(src(25)[214:330,380:581],(104,60))
 im=c.resize(c.GaussianBlur(im,(15,15),4),(832,480))
 a=smooth((t-11.9)/1.55);b0=smooth((t-14.82)/.75);d=smooth((t-15.58)/1.05)
 x=int(655-219*a-144*d);y=int(320-95*a+20*d)
 for left in [True,False]:
  xx=x-103-int(474*(1-b0)) if left else x+103+int(d*508)
  yy=y+26
  color=(225,242,255) if left else (154,166,247)
  stroke(im,[(xx+(-374 if left else 374),yy+145),(xx+(-92 if left else 92),yy+47)],103,color)
  stroke(im,[(xx+(-92 if left else 92),yy+47),(xx,yy)],63,(178,210,251))
 obj,alpha=prop(28,(398,351,73,39))
 c.copyTo(c.resize(obj,(292,156)),c.resize(alpha,(292,156)),im[y-78:y+78,x-146:x+146])
 for xx in [x-103-int(474*(1-b0)),x+103+int(d*508)]:
  if -80<xx<912:hand(im,xx,y+28,43)
 return im
if __name__=='__main__':
 shots=[c.resize(enrich(i,t),(416,240)) for i,t in [(4,2),(4,16.9),(13,11),(17,11),(25,6),(25,15.56),(28,5),(30,23)]]
 c.imwrite('/tmp/ex.jpg',n.vstack([n.hstack(shots[k:k+2]) for k in range(0,len(shots),2)]))

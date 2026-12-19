from animated import *
base=src(31)
face=base.copy()
mask=n.zeros(base.shape[:2],n.uint8)
for x,y,w,h in [(396,207,16,11),(379,162,15,8),(414,162,11,8)]:
 c.ellipse(mask,(x,y),(w,h),0,0,360,255,-1)
face=c.inpaint(face,mask,4,c.INPAINT_TELEA)
for pts in [[(380,196),(411,196),(411,208),(405,218),(386,218),(380,209)],[(365,160),(370,153),(394,160),(394,170),(365,168)],[(404,159),(422,153),(425,166),(404,170)]]:
 c.fillConvexPoly(face,n.array(pts),(170,208,253),lineType=c.LINE_AA)
Y,X=n.mgrid[0:480,0:832].astype('float32')
def ease(t):
 t=n.clip(t,0,1)
 return t*t*(3-2*t)
sys.path.insert(0,str(Path(os.environ["S"])/"scripts"))
from layer import Layer
# 按首帧轮廓描出可动人物和手柄，裤腿在位移归零后截断。
pts=n.array([(244,26),(258,24),(274,31),(284,57),(311,56),(340,65),(357,62),(371,54),(378,65),(375,88),(408,124),(424,156),(420,166),(408,163),(414,198),(406,219),(398,223),(394,252),(407,266),(410,286),(398,309),(392,328),(375,350),(329,372),(363,383),(384,398),(426,461),(422,475),(437,506),(438,536),(418,558),(456,579),(475,603),(485,634),(484,672),(85,672),(84,626),(96,589),(127,565),(110,548),(104,526),(113,494),(102,484),(104,468),(144,401),(165,385),(202,369),(166,344),(145,348),(117,343),(97,327),(90,302),(94,276),(91,253),(81,249),(78,216),(62,217),(56,209),(88,163),(75,165),(71,154),(90,135),(112,123),(111,104),(121,84),(136,73),(145,78),(145,92),(170,73),(201,60),(226,58),(249,46),(242,38)])
mat=n.zeros((1440,2496),'uint8')
c.fillPoly(mat,[pts+[900,300]],255)
mat=c.resize(mat,(832,480),interpolation=c.INTER_AREA)
# 只补人物遮住的底图，沿左右两侧延续墙面和沙发纹理。
expanded=c.dilate(mat,n.ones((3,3),"uint8"))
mat=n.where(base[:,:,2]<145,expanded,mat)
mat=c.GaussianBlur(mat,(3,3),0.42)
plate=base.copy()
for y in range(104,327):
 xx=n.flatnonzero(mat[y])
 if not len(xx):continue
 l,r=xx[0],xx[-1]
 left,right=base[y,l-2],base[y,r+2]
 if y<130:left=right=base[y,441]
 if 240<y<291:left=right=base[y,474]
 if 185<=y<=203:left=right=base[y,447]
 plate[y,xx]=n.linspace(left,right,len(xx))
layer=Layer(base,mat,plate)
head=ease((244-Y)/24)
arm=ease((X-312)/24)*ease((466-X)/21)*ease((Y-228)/29)*ease((309-Y)/22)
def finale(t):
 def s(a,b):return ease((t-a)/(b-a))
 def g(a,w):return exp(-((t-a)/w)**2)
 fail=s(1.21,1.36)
 slump=s(1.65,2.28)
 speak=s(2.38,2.65)-s(4.35,5.18)
 tap=sum(g(a,.052) for a in [.16,.39,.69,.89,1.12])
 im=base.copy()
 if fail:
  f=face.copy()
  ink=(23,30,57)
  def oval(x,y,w,h,col,angle=0):
   c.ellipse(f,(round(x*16),round(y*16)),(round(w*16),round(h*16)),angle,0,360,col,-1,c.LINE_AA,4)
  for x,d,w in [(378,-1,11),(415,1,8)]:
   oval(x,158+5*slump-2*speak, w,3.1,ink, d*(12+9*slump))
  a=.85*g(1.48,.28)+sum(v*g(u,.091) for u,v in [(2.57,.7),(2.85,.42),(3.17,.91),(3.55,.65),(3.82,.95),(4.12,.55),(4.43,.42)])
  if a>.09:
   oval(396,206,5+4*a,1+7*a,ink)
   oval(396,206,3.6+4*a,6*a,(44,58,143))
   if a>.36:oval(396,206+4*a,4*a,1.9*a,(119,150,246))
  else:
   c.ellipse(f,(396,209),(8,4),0,202,338,ink,1,c.LINE_AA)
  if fail>.5:im=f
 blink=max(g(u,.065) for u in [.51,1.28,2.13,3.44,4.94])
 if blink>.1:
  for x,w in [(378,13),(415,10)]:
   oval0=(165,207,253)
   c.ellipse(im,(x,182),(w+2,14),0,0,360,oval0,-1,c.LINE_AA)
   c.rectangle(im,(x-w,169),(x+w,184),oval0,-1)
   c.ellipse(im,(x,181),(w-2,3),0,0,180,(20,25,44),2,c.LINE_AA)
 control(im,31,t)
 jump=g(1.43,.14)
 dx=3*sin(8*t)*(1-fail)-4*jump-2*slump+3*speak
 dy=2*tap-8*jump+5*slump-4*speak+sin(13*t)*speak
 rot=.027*sin(7*t)*(1-fail)+.065*slump-.09*speak
 mx=X-head*(dx-rot*(Y-189))-arm*(4*sin(10*t)*(1-fail)+2*jump)
 my=Y-head*(dy+rot*(X-383))-arm*(3*tap-8*jump+4*slump+(X-392)*.09*sin(10*t)*(1-fail))
 im=layer.render(im,mx,my)
 return im
if __name__=='__main__':
 c.imwrite('/tmp/mmend.jpg',n.hstack([finale(t)[98:305,300:465] for t in [0,.5,1.25,1.29,1.42,3,5]]))

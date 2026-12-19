from movie import *
@lru_cache(None)
def src(i):return frame(i)
# 用独立图层表现入画、走位和玩具动作。点位取自逐镜预览。
outlines={
1:[(412,99),(409,84),(416,73),(429,63),(448,65),(459,74),(464,90),(459,106),(454,110),(461,137),(455,144),(456,165),(440,170),(426,166),(428,143),(422,137),(425,111)],
7:[(1001,282),(1002,262),(1015,249),(1035,248),(1047,258),(1046,277),(1038,288),(1045,306),(1039,311),(1045,332),(1043,339),(1027,339),(1010,336),(1011,316),(1004,309),(1009,288)],
8:[(17,499),(30,477),(35,446),(46,426),(37,412),(40,393),(57,382),(78,384),(88,393),(82,418),(74,430),(60,432),(64,470),(59,477),(68,501),(79,504),(80,514),(55,515),(44,494),(25,511),(14,506)],
14:[(874,593),(875,565),(891,553),(916,555),(929,569),(926,595),(916,603),(923,633),(917,638),(930,674),(931,684),(914,688),(898,665),(886,688),(868,679),(881,652),(883,631),(877,626),(888,603)],
20:[(250,959),(251,938),(260,928),(280,929),(292,945),(287,966),(282,970),(296,997),(294,1006),(287,1007),(285,1041),(265,1043),(257,1034),(254,1005),(248,1000),(251,983),(257,971)],
29:[(1002,282),(1002,262),(1015,249),(1035,248),(1047,258),(1046,277),(1038,288),(1045,306),(1039,311),(1045,332),(1043,339),(1027,339),(1010,336),(1011,316),(1004,309),(1009,288)]
}
def smooth(x):
 x=min(1,max(0,x));return x*x*(3-2*x)
def point(i,x,y):
 return (round((x-i%4*312)*8/3),round((y-i//4*180)*8/3))
@lru_cache(None)
def piece(i):
 source=7 if i==29 else i
 im=src(source)
 m=n.zeros(im.shape[:2],'uint8')
 pts=n.array([point(source,*p) for p in outlines[i]])
 c.fillPoly(m,[pts],255)
 # 从给定外圈向内吸附人物的连续深色描边。
 dark=((im[:,:,2]<117)&(m>0)).astype('uint8')*255
 dark=c.morphologyEx(dark,c.MORPH_CLOSE,n.ones((4,4),'uint8'))
 contours=c.findContours(dark,c.RETR_EXTERNAL,c.CHAIN_APPROX_SIMPLE)[0]
 con=max(contours,key=c.contourArea)
 mask=n.zeros_like(m);c.drawContours(mask,[con],-1,255,-1)
 mask=c.GaussianBlur(mask,(3,3),.65)
 return mask
if __name__=='__main__':
 a=[]
 for i in outlines:
  im=src(7 if i==29 else i).copy();im[piece(i)==0]=200
  x,y,w,h=c.boundingRect(piece(i));a.append(c.resize(im[y:y+h,x:x+w],(155,270)))
 c.imwrite('/tmp/pose.jpg',n.hstack(a))
if __name__=='__main__':
 a=[]
 for i in [1,7,8,14,20]:
  x,y,w,h=c.boundingRect(n.array([point(i,*p) for p in outlines[i]]));print(i,x,y,w,h)
  a.append(src(i)[y-10:y+390,x-12:x+208] if y+390<=480 and x+208<=832 else c.copyMakeBorder(src(i),0,400,0,250,0)[y-10:y+390,x-12:x+208])
 c.imwrite('/tmp/pfull.jpg',n.hstack(a))
bounds={
1:(247,158,[16,97,12,70,36,32,68,11,123,18,149,54,145,85,150,111,133,128,112,135,125,142,150,190,151,213,137,220,133,244,124,246,124,261,141,279,133,287,67,290,60,284,67,246,56,238,58,221,45,213,49,187,64,149,84,135,44,125]),
7:(161,171,[17,84,14,61,29,31,73,12,110,20,131,43,129,77,125,83,131,99,121,113,96,122,111,130,135,167,132,181,114,183,110,203,103,204,110,220,127,229,129,246,83,252,77,231,72,245,48,241,34,218,56,195,54,183,31,189,30,170,55,131,74,121,36,116]),
8:(25,49,[14,319,31,299,50,274,55,219,78,154,104,127,96,118,82,88,75,61,96,29,134,15,167,10,205,39,207,62,195,79,189,118,174,139,143,142,151,166,144,199,153,244,142,260,154,329,181,335,188,350,178,362,116,367,117,340,94,287,61,328,66,357,58,364,35,360]),
14:(639,25,[46,92,44,61,58,29,101,15,126,8,161,28,172,62,155,107,152,124,131,136,107,139,126,171,134,227,130,245,148,331,174,332,178,349,125,370,116,366,91,300,63,331,69,367,38,367,9,340,15,327,29,317,49,275,56,242,50,229,53,210,48,178,70,138,84,132,52,116]),
20:(649,65,[24,61,19,41,29,14,60,0,108,0,132,30,128,65,121,90,93,107,112,117,130,142,141,200,129,215,114,215,110,272,115,294,103,314,51,314,50,301,65,286,48,245,42,202,29,213,16,204,21,181,34,138,49,115,62,109,36,101])}
@lru_cache(None)
def cut(i):
 x,y,p=bounds[i]
 mask=n.zeros((480,832),'uint8');c.fillPoly(mask,[n.array(p).reshape(-1,2)+[x,y]],255)
 img=src(i);dark=((img[:,:,2]<135)&(mask>0)).astype('uint8')*255
 cont=c.findContours(c.morphologyEx(dark,c.MORPH_CLOSE,n.ones((5,5),'uint8')),c.RETR_EXTERNAL,c.CHAIN_APPROX_SIMPLE)[0]
 m=n.zeros_like(mask);c.drawContours(m,[max(cont,key=c.contourArea)],-1,255,-1)
 if n.sum(m)/n.sum(mask)<.87:m=mask
 return c.GaussianBlur(m,(3,3),.72)
if __name__=='__main__':
 a=[]
 for i in bounds:
  im=src(i).copy();im[cut(i)==0]=175
  x,y,w,h=c.boundingRect(cut(i));a.append(c.resize(im[y:y+h,x:x+w],(155,270)))
 c.imwrite('/tmp/pose2.jpg',n.hstack(a))
@lru_cache(None)
def body(i):
 mask=cut(i).copy()
 rim=c.erode(mask,n.ones((13,13),'uint8'))
 dark=src(i)[:,:,2]<119
 mask[(rim==0)&~dark]=0
 mask=c.morphologyEx(mask,c.MORPH_CLOSE,n.ones((4,4),'uint8'),anchor=(1,1))
 return c.GaussianBlur(mask,(3,3),.5)
@lru_cache(None)
def back(i):
 img=src(i).copy()
 m=c.dilate(cut(i),n.ones((9,9),'uint8'))
 if i==1:
  img[156:386,268:408]=img[156:386,410:411]
  img[386:461,265:407]=img[386:461,263:264]
  img[411:461,265:400]=img[411:461,240:241]
  img[215:270,253:271]=img[215:270,274:275]
  img[408:462,390:409]=img[408:462,376:377]
 if i==7:
  img[180:250,185:294]=img[180:250,193:194]
  img[248:432,184:300]=img[248:432,305:306]
  img[182:246,183:295]=(215,237,255)
  img[324:443,184:280]=img[324:443,315:316]
  img[347:450,181:285]=img[347:450,309:310]
  img[135:249,184:295]=img[135:249,186:187]
  img[111:175,184:295]=img[111:175,238:239] if False else (223,229,231)
  img[120:123,184:295]=(58,73,104)
 if i==8:
  img[0:364,155:238]=img[0:364,242:325]
  img[52:364,100:155]=img[52:364,340:395]
  img[328:414,48:240]=img[328:414,254:446]
  img[361:415,50:240]=img[361:415,262:263]
  img[0:360,106:236]=img[0:360,240:370]
  img[211:360,73:107]=img[211:360,281:315]
  img[287:361,48:223]=img[287:361,235:410]
  img[0:360,99:243]=img[0:360,244:388]
 if i==14:
  img[18:393,679:824]=img[18:393,822:823]
  img[297:398,646:824]=img[297:398,822:823]
 if i==20:
  img[64:380,656:790]=img[64:380,658:659]
  img[300:380,662:793]=img[300:380,796:797]
  img[54:370,661:804]=img[54:370,803:804]
 return img
@lru_cache(None)
def exposed(i):return (n.any(back(i)!=src(i),axis=2)*255).astype("uint8")
def paste(im,person,mask,dx,dy,scale=1,angle=0):
 x,y,w,h=c.boundingRect(mask)
 m=c.getRotationMatrix2D((x+w/2,y+h),angle,scale);m[:,2]+=[dx,dy]
 x0=max(0,int(x+dx-45));x1=min(832,int(x+w+dx+45));y0=max(0,int(y+dy-45));y1=min(480,int(y+h+dy+45))
 if x1<=x0 or y1<=y0:return
 m[:,2]-=[x0,y0]
 a=c.warpAffine(mask,m,(x1-x0,y1-y0))[:,:,None].astype('f')/255
 im[y0:y1,x0:x1]=c.warpAffine(person,m,(x1-x0,y1-y0))*a+im[y0:y1,x0:x1]*(1-a)
def move(im,i,t):
 if i not in bounds:return
 if i==1:dx=-230*(1-smooth(t/3))+120*smooth((t-7.95)/1.4)
 if i==7:dx=-64*(1-smooth(t/2))+690*smooth((t-8.6)/1.6)
 if i==8:dx=65*smooth((t-6.8)/1.7)+134*smooth((t-17.4)/1.9)
 if i==14:dx=-105*(1-smooth(t/1.8))+193*smooth((t-9.45)/1.3)
 if i==20:dx=200*(1-smooth((t-1.8)/1.6))+210*smooth((t-9.7)/1)
 p=im.copy();m=c.dilate(cut(i),n.ones((9,9),'uint8'));c.copyTo(back(i),exposed(i),im)
 paste(im,p,body(i),dx,-abs(sin(dx*.047))*8,1,1.5*sin(dx*.05))
if __name__=='__main__':
 a=[]
 for i,t in [(1,0),(7,11),(8,19),(14,10.8),(20,0)]:
  im=frame(i);move(im,i,t);a.append(c.resize(im,(416,240)))
 c.imwrite('/tmp/backs.jpg',n.vstack(a))

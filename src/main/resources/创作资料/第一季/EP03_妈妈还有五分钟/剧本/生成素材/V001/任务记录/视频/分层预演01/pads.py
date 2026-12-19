from poses import *
pads={19:[(1069,821),(1123,825)],20:[(97,1009),(143,1012)],21:[(438,1001),(505,1007)],22:[(756,1004),(807,1007)],23:[(1081,1003),(1139,1007)],24:[(116,1183),(166,1186)],25:[(430,1187),(483,1186)],26:[(729,1179),(790,1183)],27:[(1019,1178),(1118,1183)],28:[(163,1400)],31:[(1084,1360)]}
if __name__=='__main__':
 a=[]
 for i,coords in pads.items():
  for x,y in coords:
   u,v=point(i,x,y)
   im=frame(i)[v-45:v+45,u-70:u+70].copy()
   c.circle(im,(70,45),3,(0,255,0),1);a.append(im)
 c.imwrite('/tmp/pads.jpg',n.vstack([n.hstack(a[k:k+5]) for k in range(0,len(a),5)]))
centers=[(70,40,42),(76,38,39),(66,44,34),(81,43,33),(75,48,40),(65,32,32),(74,50,35),(70,39,33),(74,47,39),(69,37,35),(68,45,42),(68,37,35),(80,43,36),(74,44,36),(73,42,44),(66,40,32),(70,39,40),(65,45,33),(70,41,32),(69,48,42)]
def control(im,i,t):
 for q,(x,y) in enumerate(pads.get(i,[])):
  if i==28:continue
  idx=list(pads).index(i)*2+q-(i==31)
  a,b0,r=centers[idx]
  u,v=point(i,x,y);u+=a-70;v+=b0-45
  if i==27 and t>2.8:continue
  if i==31 and t>1.25:continue
  rate=7 if i==24 else 4.4
  k=t*rate+q*.61
  push=max(0,sin(k*2*pi))**3
  if i in (22,23):push*=.23
  if i==31:push*=.7
  # 按键和拇指独立，手柄外的像素保持原样。
  for d in (-1,1):
   if (int(k)+q)%2!=(d==1):continue
   xx=u+int(d*r*.52);yy=v-5
   if push>.08:
    oval(im,xx,yy+push*3,6,4,ink,15*d)
    oval(im,xx,yy+push*3,5,3,(164,203,251),15*d)
  if int(k)%2:oval(im,u,v+4,1.5,1,(97,229,145))

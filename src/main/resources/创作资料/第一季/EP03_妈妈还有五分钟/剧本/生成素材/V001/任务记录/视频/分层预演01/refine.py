from movie import *
idx=0
for i in range(32):
 im=frame(i)
 for p in actors(i):
  x,y=p[-3:-1];v=im[y-60:y+25,x-60:x+60].astype('i')
  mask=((v[:,:,2]-v[:,:,1]>95)|(v[:,:,1]<105)).astype('uint8')
  mask[:43]=0;mask[79:]=0;mask[:,:34]=0;mask[:,86:]=0
  _,labels,stats,centers=c.connectedComponentsWithStats(mask)
  options=[(a,l,t,w,h) for l,t,w,h,a in stats[1:] if abs(l+w/2-60)<11 and 48<t+h/2<71 and h<33 and w>6]
  if options:
   a,l,t,w,h=map(int,max(options))
   print(f'{idx}:({l+w//2},{t+h//2},{w//2+1},{h//2+1}),',end='')
  idx+=1

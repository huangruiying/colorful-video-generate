from movie import *
a=[]
for i in range(32):
 f=folder(i)/'镜头.mp4'
 if not f.exists():continue
 v=c.VideoCapture(str(f));count=int(v.get(c.CAP_PROP_FRAME_COUNT))
 assert count==round(get(i)['目标时长毫秒']*.024)
 v.set(c.CAP_PROP_POS_FRAMES,round(count*.64))
 ok,im=v.read();assert ok
 a.append(c.resize(im,(260,150),interpolation=c.INTER_AREA))
 v.release()
while len(a)%4:a.append(a[-1])
c.imwrite('/tmp/checkact.jpg',n.vstack([n.hstack(a[k:k+4]) for k in range(0,len(a),4)]))

from pathlib import Path
import subprocess,sys
from PIL import Image, ImageDraw, ImageFilter
import numpy as np
import cv2

src=Path(sys.argv[1])
out=Path(sys.argv[2])
out.parent.mkdir(parents=True,exist_ok=True)
art=Image.open(src).convert('RGB')
w,h=art.size
assert (w,h)==(832,480)

def polygon(points, soften=0.7):
    mask=Image.new('L',(w,h))
    ImageDraw.Draw(mask).polygon(points,fill=255)
    return mask.filter(ImageFilter.GaussianBlur(soften))

def layer(mask):
    im=art.copy().convert('RGBA')
    im.putalpha(mask)
    return im

# The second leg and the carton are isolated from the supplied original frame.
leg_points=[(341,326),(389,326),(390,344),(389,371),(390,384),(386,395),(392,401),(402,407),(408,416),(410,423),(405,428),(390,431),(369,431),(351,428),(343,425),(342,417),(346,403),(347,398),(344,388),(346,372),(347,355),(346,338)]
bus_points=[(413,329),(416,322),(448,302),(459,300),(613,306),(624,310),(641,331),(643,421),(639,425),(627,429),(620,437),(602,442),(585,442),(551,443),(541,449),(525,453),(510,450),(496,441),(491,433),(470,431),(467,438),(455,445),(440,445),(426,438),(421,426),(416,423),(413,416)]
leg_mask=polygon(leg_points)
bus_mask=polygon(bus_points)
leg=layer(leg_mask)
bus=layer(bus_mask)
pixels=np.asarray(art)
background=pixels.copy()
# Match fixed wall and floor scan lines from the clear area beside the desk.
for x in range(326,680):
    background[:,x]=pixels[:,700+((x-326)%26)]
clean_image=Image.fromarray(background)
bus_erase=bus_mask.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(1))
bus_plate=Image.composite(clean_image,art,bus_erase).convert('RGBA')
leg_erase=np.asarray(leg_mask.filter(ImageFilter.MaxFilter(5))).astype(float)
feather_top=np.clip((np.arange(h)-331)/17,0,1)[:,None]
leg_erase=Image.fromarray(np.uint8(leg_erase*feather_top)).filter(ImageFilter.GaussianBlur(.7))
leg_plate=Image.composite(clean_image,bus_plate,leg_erase).convert('RGBA')
grid_y,grid_x=np.mgrid[0:h,0:w].astype('float32')
strength=np.clip((grid_y-329)/88,0,1)
strength=strength*strength*(3-2*strength)
leg_pixels=np.asarray(leg)
# Leave the front desk leg above the moving carton.
desk=layer(polygon([(647,276),(668,276),(672,287),(675,433),(672,441),(651,441),(647,435)],0.6))

def keyframe(t, points):
    for (a,x),(b,y) in zip(points,points[1:]):
        if t<=b:
            p=max(0,min(1,(t-a)/(b-a)))
            return x+(y-x)*(p*p*(3-2*p))
    return points[-1][1]

swing=[(0,0),(.52,0),(.85,4.5),(.99,4.5),(1.22,0),(1.68,0),(2.09,5.3),(2.22,5.3),(2.52,0),(3.31,0),(3.63,5.6),(4.25,16),(4.48,15),(4.84,0),(5,0)]
shift=[(0,0),(.85,0),(1.00,3),(1.25,1),(2.09,1),(2.24,6),(2.52,3),(3.63,3),(4.25,24),(4.53,24),(5,24)]
cmd=['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}','-r','24','-i','pipe:','-an','-c:v','libx264','-crf','15','-pix_fmt','yuv420p','-movflags','+faststart',str(out)]
with subprocess.Popen(cmd,stdin=subprocess.PIPE) as process:
    for i in range(121):
        t=i/24
        angle=keyframe(t,swing)
        dx=round(keyframe(t,shift))
        if angle==0 and dx==0:
            frame=art
        else:
            frame=(leg_plate if angle else bus_plate).copy()
            if angle:
                x_shift=np.sin(np.deg2rad(angle))*108*strength
                y_lift=angle*.25*strength
                moved=cv2.remap(leg_pixels,(grid_x-x_shift).astype("float32"),(grid_y+y_lift).astype("float32"),cv2.INTER_LINEAR)
                frame.alpha_composite(Image.fromarray(moved))
            frame.alpha_composite(bus,(dx,0))
            frame.alpha_composite(desk)
            frame=frame.convert('RGB')
        process.stdin.write(frame.tobytes())
    process.stdin.close()
    if process.wait(): raise RuntimeError('视频编码失败')

import subprocess,sys
from PIL import Image, ImageDraw, ImageFilter
import numpy as np

art=Image.open(sys.argv[1]).convert('RGB')
w,h=art.size
points=[(648,188),(652,177),(668,169),(664,162),(683,161),(701,150),(716,149),(731,161),(738,161),(742,172),(750,181),(757,193),(760,212),(751,225),(743,233),(739,245),(728,254),(719,254),(721,264),(729,274),(734,290),(730,306),(725,314),(729,360),(728,372),(733,381),(733,391),(724,397),(704,395),(697,389),(696,376),(690,390),(678,393),(659,391),(648,386),(647,381),(655,372),(660,371),(660,346),(657,323),(653,304),(642,301),(638,291),(638,280),(643,271),(649,264),(652,254),(660,249),(652,239),(651,225),(646,222),(648,211),(645,201)]
mask=Image.new('L',(w,h)); ImageDraw.Draw(mask).polygon(points,fill=255)
mask=mask.filter(ImageFilter.GaussianBlur(.65))
sprite=art.convert('RGBA'); sprite.putalpha(mask)
source=np.asarray(art); clean=source.copy()
# Reconstruct the flat doorway and floor behind the moving sprite without repainting the room.
for y in range(145,408):
    if y < 351:
        # The door jamb keeps its x-aligned profile; the inner wall has a subtle vertical gradient.
        top = np.median(source[110:138, 635:760], axis=0)
        bottom_tone = np.median(source[330:343, 738:751], axis=(0, 1))
        top_tone = np.median(top[103:116],axis=0)
        change = (bottom_tone-top_tone)*min(1,max(0,(y-128)/210))
        clean[y,635:760] = np.uint8(np.clip(top+change,0,255))
    else:
        clean[y,635:760] = np.median(source[y,741:755],axis=0)
erase=mask.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(1.1))
plate=Image.composite(Image.fromarray(clean),art,erase).convert('RGBA')
cmd=['ffmpeg','-v','error','-n','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}','-r','24','-i','pipe:','-an','-c:v','libx264','-crf','15','-pix_fmt','yuv420p','-movflags','+faststart',sys.argv[2]]
with subprocess.Popen(cmd,stdin=subprocess.PIPE) as p:
    for i in range(121):
        t=i/24
        phase=max(0,min(1,(t-.26)/1.62))
        position=phase*phase*(3-2*phase)
        if phase==0:
            frame=art
        else:
            frame=plate.copy()
            bob=round(abs(np.sin(phase*2*np.pi))*3)
            frame.alpha_composite(sprite,(-round(22*position),round(10*position)-bob))
            frame=frame.convert('RGB')
        p.stdin.write(frame.tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("编码失败")

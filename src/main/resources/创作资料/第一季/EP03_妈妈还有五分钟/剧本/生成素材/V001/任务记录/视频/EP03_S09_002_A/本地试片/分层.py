"""用独立前景和静态底图合成，位移场不能采样背景。"""
import numpy as np
import cv2 as cv

class Layer:
    def __init__(self, source, matte, plate):
        self.alpha = matte.astype(np.float32)/255
        self.plate = plate
        self.source = source
        self.occupied = matte > 0
        self.coverage = self.occupied.copy()
        self.changes = np.zeros(matte.shape,bool)

    def render(self, frame, x, y):
        # 同步移动预乘颜色和透明度，避免把边界外的颜色拉进来。
        a = self.alpha[...,None]
        rgba = np.concatenate((frame*a,a),axis=2)
        moved = cv.remap(rgba,x.astype('f'),y.astype('f'),cv.INTER_LINEAR)
        opacity = moved[:,:,3:]
        result = np.rint(moved[:,:,:3]+self.plate*(1-opacity)).clip(0,255).astype('uint8')
        rows,cols=np.indices(x.shape)
        fixed=(x==cols) & (y==rows)
        result[fixed]=frame[fixed]
        still = (opacity[:,:,0]==0) & ~self.occupied
        self.coverage |= opacity[:,:,0]>0
        self.changes |= np.any(result!=self.source,axis=2)
        assert np.array_equal(result[still],self.source[still])
        return result

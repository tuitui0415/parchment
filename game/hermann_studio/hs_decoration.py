"""Black-page decoration traces shared by desktop and Ren'Py rendering."""
import math

MODES = {'line': '直线', 'heartbeat': '心跳', 'health': '生命', 'san': '理智'}


def traces(mode, width, elapsed=0.0, value=72.0):
    width = max(1, width)
    if mode == 'line': return [[(0, 0), (width, 0)]]
    if mode == 'health': return [[(0, 0), (width*min(100, max(0,value))/100, 0)]]
    if mode == 'heartbeat':
        period = 60/max(40,min(180,value))
        points = []
        for i in range(257):
            x = width*i/256
            t = (elapsed-x/max(width,1)*2.4) % period
            y = (-3*math.exp(-((t-.10)/.035)**2)+5*math.exp(-((t-.18)/.014)**2)
                 -19*math.exp(-((t-.205)/.012)**2)+10*math.exp(-((t-.23)/.018)**2)
                 -5*math.exp(-((t-.36)/.06)**2))
            points.append((x,y))
        return [points]
    severity = (1-min(100,max(0,value))/100)**1.35
    return [[(width*i/96, severity*(2+strand)*math.sin(i*.36+strand*4+int(elapsed*8))
              *min(1,i/4,(96-i)/4)) for i in range(97)] for strand in range(5)]

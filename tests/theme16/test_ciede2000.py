"""Sharma et al. CIEDE2000 reference pairs, including hue wrap cases."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ciede2000 import delta_e

vectors = [
 ((50,2.6772,-79.7751),(50,0,-82.7485),2.0425),
 ((50,3.1571,-77.2803),(50,0,-82.7485),2.8615),
 ((50,2.8361,-74.0200),(50,0,-82.7485),3.4412),
 ((50,-1.3802,-84.2814),(50,0,-82.7485),1.0000),
 ((50,0,0),(50,-1,2),2.3669),
 ((50,2.49,-.001),(50,-2.49,.0009),7.1792),
 ((50,2.49,-.001),(50,-2.49,.0011),7.2195),
]
for x,y,expected in vectors:
    actual=delta_e(x,y)
    assert abs(actual-expected)<0.0001, (x,y,actual,expected)
    assert abs(actual-delta_e(y,x))<1e-12
print('PASS ciede2000 reference vectors')

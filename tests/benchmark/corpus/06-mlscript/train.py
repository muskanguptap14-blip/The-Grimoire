import sys
from sklearn.linear_model import LinearRegression
import scipy.stats

CODE = "total = 1"
ns = {}
exec CODE in ns
if ns["total"] <> 1:
    sys.exit(1)
label = `ns["total"]`
mode = 0755
model = LinearRegression()
print "trained", label, mode, scipy.stats.norm.pdf(0)

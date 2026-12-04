import sys; sys.path.insert(0,"src")
from fbloop.spark import get_spark
from fbloop.perf import step, log_event_summary
from fbloop.config import PATHS
import os
s=get_spark("t0"); print(s.version)
print(s._jvm.System.getProperty("java.version"))
with step("t0_tiny", s, note="t0") as i:
    i["rows_out"]=s.range(1000000).selectExpr("id%10 k").groupBy("k").count().count()
app=s.sparkContext.applicationId; s.stop()
print(os.listdir(PATHS.logs/"spark-events"))
print(log_event_summary(app))

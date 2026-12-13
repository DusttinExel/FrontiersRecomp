"""Exercise the Java exit lookup against controlled process histories."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class ExitHistoryTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'requires JDK')
    def test_match_and_reason(self):
        android = Path(__file__).resolve().parents[1] / 'nxnative/dm/android'
        src = (android/'java/org/nx2a/GameActivity.java').read_text()
        start = src.index('    public String previousGameExit(')
        code = src[start:src.index('    /** NativeActivity reads', start)]
        self.assertIn('"previousGameExit", "(IJ)Ljava/lang/String;"',
                      (android/'front_android.c').read_text())
        harness = r"""
class Probe {
    static class android {
        static class os { static class Build { static class VERSION { static int SDK_INT=30; } } }
        static class app {
            static class ApplicationExitInfo {
                static final int REASON_LOW_MEMORY=3, REASON_CRASH_NATIVE=5,
                  REASON_CRASH=4, REASON_ANR=6, REASON_SIGNALED=2, REASON_EXIT_SELF=1;
                int pid=123, reason=3;
                long timestamp=1100;
                int getPid(){return pid;}
                int getReason(){return reason;}
                long getTimestamp(){return timestamp;}
                int getStatus(){return 9;}
                long getRss(){return 1234;}
                long getPss(){return 567;}
            }
            static class ActivityManager {
                ApplicationExitInfo info=new ApplicationExitInfo();
                boolean denied=false;
                ApplicationExitInfo[] getHistoricalProcessExitReasons(String pkg,int pid,int count){
                    if (pkg!=null || pid!=123 || count!=1) throw new AssertionError();
                    if (denied) throw new SecurityException();
                    return new ApplicationExitInfo[]{info};
                }
            }
        }
    }
    android.app.ActivityManager am=new android.app.ActivityManager();
    android.app.ActivityManager getSystemService(Class<?> type){return am;}
""" + code + r"""
    public static void main(String[] args) {
        Probe p=new Probe();
        assert p.previousGameExit(123,1000).contains("reason=low_memory");
        assert p.previousGameExit(123,1101).equals("no matching exit record");
        p.am.info.pid=124;
        assert p.previousGameExit(123,1000).equals("no matching exit record");
        p.am.info.pid=123;
        p.am.info.reason=2;
        assert p.previousGameExit(123,1000).contains("reason=signal code=2 status=9");
        p.am.info.reason=1;
        assert p.previousGameExit(123,1000).contains("reason=self_exit");
        p.am.info.reason=5;
        assert p.previousGameExit(123,1000).contains("reason=native_crash");
        p.am.denied=true;
        assert p.previousGameExit(123,1000).equals("history unavailable");
        android.os.Build.VERSION.SDK_INT=29;
        assert p.previousGameExit(123,1000)==null;
    }
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'Probe.java'
            path.write_text(harness)
            subprocess.run(['javac',str(path)],check=True)
            subprocess.run(['java','-ea','-cp',tmp,'Probe'],check=True)

"""Exercise the actual Java storage selector with fake Android volumes."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

class GameStorageTest(unittest.TestCase):
    def test_existing_install_selection_and_card_removal(self):
        if not shutil.which('javac') or not shutil.which('java'):
            self.skipTest('Java compiler/runtime required')
        files = {
            'android/content/SharedPreferences.java': '''package android.content;
public interface SharedPreferences {
 String getString(String key, String fallback); Editor edit();
 interface Editor { Editor putString(String key, String value); boolean commit(); }
}''',
            'android/content/Context.java': '''package android.content;
import java.io.File;
public abstract class Context {
 public static final int MODE_PRIVATE=0;
 public abstract File[] getExternalFilesDirs(String type);
 public abstract File getExternalFilesDir(String type);
 public abstract File getFilesDir();
 public abstract SharedPreferences getSharedPreferences(String name, int mode);
}''',
            'android/os/Environment.java': '''package android.os;
import java.io.File;
public class Environment {
 public static final String MEDIA_MOUNTED="mounted";
 public static boolean cardOffline;
 public static String getExternalStorageState(File f) { return cardOffline && f.getAbsolutePath().contains("sdcard-slot") ? "unmounted" : "mounted"; }
 public static boolean isExternalStorageRemovable(File f) { return f.getAbsolutePath().contains("sdcard-slot"); }
}''',
            'org/nx2a/GameStorageHarness.java': '''package org.nx2a;
import android.content.*; import java.io.File;
public class GameStorageHarness {
 static class Pref implements SharedPreferences, SharedPreferences.Editor {
  String value; public String getString(String k,String d){return value==null?d:value;}
  public SharedPreferences.Editor edit(){return this;}
  public SharedPreferences.Editor putString(String k,String v){value=v;return this;}
  public boolean commit(){return true;}
 }
 static class C extends Context {
  File primary=new File("/primary/files"), sd=new File("/sdcard-slot/files"), internal=new File("/private/files");
  boolean mounted=true, reverse=false; Pref pref=new Pref();
  public File[] getExternalFilesDirs(String t){return reverse?new File[]{mounted?sd:null,primary}:new File[]{primary,mounted?sd:null};}
  public File getExternalFilesDir(String t){return primary;}
  public File getFilesDir(){return internal;}
  public SharedPreferences getSharedPreferences(String n,int m){return pref;}
 }
 public static void main(String[] args) {
  C c=new C();
  assert GameStorage.selected(c).equals(c.primary);
  assert GameStorage.select(c,GameStorage.selected(c));
  c.reverse=true; assert GameStorage.selected(c).equals(c.primary); c.reverse=false;
  assert GameStorage.select(c,c.sd);
  assert GameStorage.selected(c).equals(c.sd);
  assert GameStorage.label(c,c.sd).startsWith("SD card");
  android.os.Environment.cardOffline=true;
  assert GameStorage.selected(c)==null;
  assert !GameStorage.select(c,c.sd);
  android.os.Environment.cardOffline=false;
  assert GameStorage.selected(c).equals(c.sd);
  c.mounted=false;
  assert GameStorage.selected(c)==null;
  assert !GameStorage.select(c,c.sd);
  assert GameStorage.selected(c)==null;
  c.mounted=true; assert GameStorage.selected(c).equals(c.sd);
  assert GameStorage.select(c,c.primary);
  assert GameStorage.selected(c).equals(c.primary);
  assert !GameStorage.select(c,new File("/unapproved/path"));
 }
}''',
        }
        with tempfile.TemporaryDirectory(prefix='sxsg-storage-') as td:
            root = Path(td)
            sources = []
            for name, text in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
                sources.append(str(path))
            source = ROOT / 'nxnative/dm/android/java/org/nx2a/GameStorage.java'
            subprocess.run(['javac', '-d', str(root), str(source), *sources], check=True)
            subprocess.run(['java', '-ea', '-cp', str(root), 'org.nx2a.GameStorageHarness'], check=True)

if __name__ == '__main__':
    unittest.main()

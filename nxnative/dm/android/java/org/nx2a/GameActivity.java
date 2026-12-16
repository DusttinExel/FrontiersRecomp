package org.nx2a;

import android.app.AlertDialog;
import android.app.NativeActivity;
import android.content.DialogInterface;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import android.widget.Toast;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import org.json.JSONObject;

/** Optional Java text entry; the ordinary NativeActivity APK remains code-less. */
public class GameActivity extends NativeActivity {
    private static final int REQ_PICK_DRIVER = 2001;
    private static final int REQ_PICK_DLC = 2002;
    private static final int REQ_PICK_DLC_KEYS = 2003;
    private static final int REQ_PICK_LSFG_DLL = 2004;
    private static final int REQ_PICK_UPDATE = 2005;
    private static final int REQ_PICK_UPDATE_KEYS = 2006;
    private static final int REQ_PICK_UPDATE_BASE = 2007;
    private static final int REQ_PICK_MOD_ZIP = 2008;
    private static final long MAX_DRIVER_BYTES = 128L * 1024L * 1024L;
    private final GameKeyboard keyboard = new GameKeyboard(this);
    private volatile Uri pendingUpdateUri;

    private static native void nativeOnDriverImported(String libPath, String displayName, String error);
    private static native void nativeOnDlcInstalled(int count, String error);
    private static native void nativeOnLsfgImported(String path, String error);
    private static native void nativeOnModsChanged(int count);

    /** Called once off the UI thread after native log rotation. */
    public String previousGameExit(int pid, long startedMs) {
        if (android.os.Build.VERSION.SDK_INT < 30) return null;
        try {
            return ExitHistory.lookup(getSystemService(android.app.ActivityManager.class), pid, startedMs);
        } catch (RuntimeException unavailable) {
            return "history unavailable";
        }
    }

    // Isolate API 30 references so the activity also loads on Android 10.
    private static final class ExitHistory {
        static String lookup(android.app.ActivityManager manager, int pid, long startedMs) {
            if (manager == null) return "history unavailable";
            for (android.app.ApplicationExitInfo info :
                    manager.getHistoricalProcessExitReasons(null, pid, 1)) {
                if (info.getPid() != pid || info.getTimestamp() < startedMs) continue;
                String reason;
                switch (info.getReason()) {
                    case android.app.ApplicationExitInfo.REASON_LOW_MEMORY: reason = "low_memory"; break;
                    case android.app.ApplicationExitInfo.REASON_CRASH_NATIVE: reason = "native_crash"; break;
                    case android.app.ApplicationExitInfo.REASON_CRASH: reason = "java_crash"; break;
                    case android.app.ApplicationExitInfo.REASON_ANR: reason = "anr"; break;
                    case android.app.ApplicationExitInfo.REASON_SIGNALED: reason = "signal"; break;
                    case android.app.ApplicationExitInfo.REASON_EXIT_SELF: reason = "self_exit"; break;
                    default: reason = "other";
                }
                return "reason=" + reason + " code=" + info.getReason() + " status=" + info.getStatus()
                        + " timestamp_ms=" + info.getTimestamp() + " rss_kib=" + info.getRss()
                        + " pss_kib=" + info.getPss();
            }
            return "no matching exit record";
        }
    }

    /** NativeActivity reads this before starting either game program. */
    public String gameDataPath() {
        File root = GameStorage.selected(this);
        return root == null ? "" : root.getAbsolutePath();
    }

    private static String text(byte[] value) {
        return value == null ? "" : new String(value, StandardCharsets.UTF_8);
    }

    /** Launch the other embedded ExecuteProgram in its own Android process.
     * The native host exits after this returns true, so only one game process owns the GPU. */
    public boolean openCompanionProgram(int index) {
        return openCompanionProgram(index, null, -1);
    }

    public boolean openCompanionProgram(final int index, final byte[] launchParam, final int prevIndex) {
        android.util.Log.i("NX2A", "openCompanionProgram enter: index=" + index + " prev=" + prevIndex
                + " paramLen=" + (launchParam != null ? launchParam.length : 0)
                + " uiThread=" + (Looper.myLooper() == Looper.getMainLooper()));
        if (index != 0 && index != 1) return false;
        final boolean[] ok = new boolean[1];
        final CountDownLatch latch = new CountDownLatch(1);
        Runnable task = new Runnable() {
            @Override public void run() {
                try {
                    Intent intent = index == 1
                            ? new Intent(GameActivity.this, ProgramActivity.class)
                            : new Intent(GameActivity.this, GameActivity.class);
                    intent.putExtra("dm_program_id", index);
                    if (prevIndex >= 0) intent.putExtra("dm_prev_program", prevIndex);
                    if (launchParam != null && launchParam.length > 0) {
                        intent.putExtra("dm_launch_param", launchParam);
                    }
                    intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                            | Intent.FLAG_ACTIVITY_CLEAR_TASK
                            | Intent.FLAG_ACTIVITY_NO_ANIMATION);
                    startActivity(intent);
                    overridePendingTransition(0, 0);
                    finish();
                    android.util.Log.i("NX2A", "openCompanionProgram launched target=" + intent.getComponent()
                            + " flags=0x" + Integer.toHexString(intent.getFlags()));
                    ok[0] = true;
                } catch (RuntimeException e) {
                    android.util.Log.e("NX2A", "Could not launch ExecuteProgram " + index, e);
                } finally {
                    latch.countDown();
                }
            }
        };
        if (Looper.myLooper() == Looper.getMainLooper()) {
            task.run();
        } else {
            runOnUiThread(task);
            try {
                latch.await(2000L, TimeUnit.MILLISECONDS);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        }
        android.util.Log.i("NX2A", "openCompanionProgram exit: ok=" + ok[0]);
        return ok[0];
    }

    // Guest callers wait off the UI thread. Ordinary UTF-8, not JNI modified UTF-8.
    public byte[] readKeyboard(byte[] title, byte[] subtitle, byte[] guide, byte[] initial, int min, int max) {
        return keyboard.read(text(title), text(subtitle), text(guide), text(initial), min, max);
    }

    /** Request an explicit display refresh mode on the Android UI thread (needed by LTPO panels). */
    public void setPreferredRefreshRate(final float fps) {
        runOnUiThread(new Runnable() {
            @Override public void run() {
                try {
                    android.view.Window win = getWindow();
                    if (win == null) return;
                    android.view.WindowManager.LayoutParams lp = win.getAttributes();
                    android.view.Display disp = getWindowManager() != null ? getWindowManager().getDefaultDisplay() : null;
                    if (disp != null) {
                        android.view.Display.Mode cur = disp.getMode();
                        int cw = cur.getPhysicalWidth(), ch = cur.getPhysicalHeight();
                        int bestId = 0; float bestHz = 0.0f, bestDiff = 1e9f;
                        for (android.view.Display.Mode m : disp.getSupportedModes()) {
                            if (m.getPhysicalWidth() != cw || m.getPhysicalHeight() != ch) continue;
                            float hz = m.getRefreshRate();
                            float target = fps > 0.0f ? fps : 60.0f;
                            float diff = Math.abs(hz - target);
                            if (fps > 65.0f && hz <= fps + 1.5f && hz > bestHz) {
                                bestId = m.getModeId(); bestHz = hz; bestDiff = diff;
                            } else if (fps <= 65.0f && diff < bestDiff) {
                                bestId = m.getModeId(); bestHz = hz; bestDiff = diff;
                            }
                        }
                        if (bestId != 0) lp.preferredDisplayModeId = bestId;
                        lp.preferredRefreshRate = bestHz > 0.0f ? bestHz : (fps > 0.0f ? fps : 0.0f);
                    } else {
                        lp.preferredRefreshRate = fps > 0.0f ? fps : 0.0f;
                    }
                    win.setAttributes(lp);
                } catch (RuntimeException e) {
                    android.util.Log.e("NX2A", "setPreferredRefreshRate failed", e);
                }
            }
        });
    }

    public void openDriverPicker() {
        runOnUiThread(new Runnable() {
            @Override public void run() {
                try {
                    Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    intent.setType("*/*");
                    startActivityForResult(intent, REQ_PICK_DRIVER);
                } catch (ActivityNotFoundException e) {
                    notifyDriverImport("", "", "File picker unavailable", "File picker unavailable");
                } catch (RuntimeException e) {
                    notifyDriverImport("", "", "Could not open file picker", "Could not open file picker");
                }
            }
        });
    }

    public void openUpdatePicker() {
        runOnUiThread(new Runnable() {
            @Override public void run() {
                File root = GameStorage.selected(GameActivity.this);
                File keys = root != null ? new File(root, "prod.keys") : null;
                boolean needKeys = (keys == null || !keys.isFile() || keys.length() <= 0L);
                try {
                    Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    intent.setType("*/*");
                    if (needKeys) showToast("First select prod.keys, then your Update .nsp/.xci");
                    startActivityForResult(intent, needKeys ? REQ_PICK_UPDATE_KEYS : REQ_PICK_UPDATE);
                } catch (RuntimeException e) {
                    showToast("Could not open file picker");
                }
            }
        });
    }

    public void openDlcPicker() {
        runOnUiThread(new Runnable() {
            @Override public void run() {
                File root = GameStorage.selected(GameActivity.this);
                File keys = root != null ? new File(root, "prod.keys") : null;
                boolean needKeys = (keys == null || !keys.isFile() || keys.length() <= 0L);
                try {
                    Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    intent.setType("*/*");
                    if (needKeys) showToast("First select prod.keys, then your DLC .nsp");
                    startActivityForResult(intent, needKeys ? REQ_PICK_DLC_KEYS : REQ_PICK_DLC);
                } catch (RuntimeException e) {
                    showToast("Could not open file picker");
                }
            }
        });
    }

    public void openModManager() {
        runOnUiThread(new Runnable() {
            @Override public void run() {
                final File root = GameStorage.selected(GameActivity.this);
                if (root == null) { showToast("Game storage unavailable"); return; }
                final File modsDir = new File(root, "romfs_mods");
                if (!modsDir.exists()) modsDir.mkdirs();
                final File cfgFile = new File(modsDir, "mods.txt");

                final java.util.Map<String, Boolean> cfgMap = new java.util.HashMap<String, Boolean>();
                if (cfgFile.isFile()) {
                    try (java.io.BufferedReader br = new java.io.BufferedReader(
                            new java.io.InputStreamReader(new FileInputStream(cfgFile), StandardCharsets.UTF_8))) {
                        String ln;
                        while ((ln = br.readLine()) != null) {
                            int eq = ln.indexOf('=');
                            if (eq <= 0 || ln.startsWith("#")) continue;
                            String k = ln.substring(0, eq).trim();
                            String v = ln.substring(eq + 1).trim();
                            cfgMap.put(k, !"0".equals(v));
                        }
                    } catch (IOException ignored) {}
                }

                File[] kids = modsDir.listFiles();
                final List<String> namesList = new ArrayList<String>();
                if (kids != null) {
                    for (File k : kids) {
                        if (k.isDirectory() && !k.getName().startsWith(".")) namesList.add(k.getName());
                    }
                }
                java.util.Collections.sort(namesList, String.CASE_INSENSITIVE_ORDER);

                AlertDialog.Builder b = new AlertDialog.Builder(GameActivity.this);
                b.setTitle("RomFS Mods (restart to apply)");
                final String[] names = namesList.toArray(new String[0]);
                final boolean[] checked = new boolean[names.length];
                for (int i = 0; i < names.length; i++) {
                    Boolean en = cfgMap.get(names[i]);
                    checked[i] = (en == null) || en.booleanValue();
                }

                if (names.length == 0) {
                    b.setMessage("No mods found.\n\nImport a .zip mod or copy mod folders into:\n" + modsDir.getAbsolutePath());
                } else {
                    b.setMultiChoiceItems(names, checked, new DialogInterface.OnMultiChoiceClickListener() {
                        @Override public void onClick(DialogInterface d, int which, boolean isChecked) {
                            checked[which] = isChecked;
                        }
                    });
                    b.setPositiveButton("Save", new DialogInterface.OnClickListener() {
                        @Override public void onClick(DialogInterface d, int which) {
                            saveModsConfig(modsDir, names, checked);
                            showToast("Mods saved (restart to apply)");
                        }
                    });
                }
                b.setNeutralButton("Import .zip", new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface d, int which) {
                        try {
                            Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                            intent.addCategory(Intent.CATEGORY_OPENABLE);
                            intent.setType("*/*");
                            startActivityForResult(intent, REQ_PICK_MOD_ZIP);
                        } catch (RuntimeException e) {
                            showToast("Could not open file picker");
                        }
                    }
                });
                b.setNegativeButton("Close", null);
                try { b.show(); } catch (RuntimeException ignored) {}
            }
        });
    }

    private void saveModsConfig(File modsDir, String[] names, boolean[] checked) {
        int active = 0;
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < names.length; i++) {
            if (checked[i]) active++;
            sb.append(names[i]).append('=').append(checked[i] ? '1' : '0').append('\n');
        }
        try (FileOutputStream fos = new FileOutputStream(new File(modsDir, "mods.txt"))) {
            fos.write(sb.toString().getBytes(StandardCharsets.UTF_8));
        } catch (IOException e) {
            showToast("Failed to save mods.txt");
            return;
        }
        try { nativeOnModsChanged(active); } catch (UnsatisfiedLinkError ignored) {}
    }

    private void importModZipUri(Uri uri) {
        File root = GameStorage.selected(this);
        if (root == null) { showToast("Game storage unavailable"); return; }
        File modsDir = new File(root, "romfs_mods");
        if (!modsDir.exists()) modsDir.mkdirs();
        String origName = queryDisplayName(uri);
        String base = sanitizeId(origName != null && !origName.isEmpty() ? origName : "mod");
        if (base.toLowerCase(Locale.US).endsWith("_zip")) base = base.substring(0, base.length() - 4);
        if (base.isEmpty()) base = "mod_" + System.currentTimeMillis();

        File stageDir = new File(modsDir, ".tmp_" + System.currentTimeMillis());
        if (!stageDir.mkdirs()) { showToast("Cannot create temp mod directory"); return; }
        try (InputStream raw = getContentResolver().openInputStream(uri);
             ZipInputStream zin = raw != null ? new ZipInputStream(raw) : null) {
            if (zin == null) throw new IOException("Cannot open .zip");
            String stageCanon = stageDir.getCanonicalPath() + File.separator;
            byte[] buf = new byte[32768];
            int files = 0;
            ZipEntry ze;
            while ((ze = zin.getNextEntry()) != null) {
                String entryName = ze.getName().replace('\\', '/');
                while (entryName.startsWith("/")) entryName = entryName.substring(1);
                if (entryName.isEmpty() || entryName.startsWith("__MACOSX/")) { zin.closeEntry(); continue; }
                File out = new File(stageDir, entryName);
                String outCanon = out.getCanonicalPath();
                if (!outCanon.startsWith(stageCanon)) throw new IOException("Unsafe zip entry: " + entryName);
                if (ze.isDirectory()) {
                    out.mkdirs();
                } else {
                    File parent = out.getParentFile();
                    if (parent != null && !parent.exists()) parent.mkdirs();
                    try (FileOutputStream fos = new FileOutputStream(out)) {
                        int n;
                        while ((n = zin.read(buf)) >= 0) fos.write(buf, 0, n);
                    }
                    files++;
                }
                zin.closeEntry();
            }
            if (files == 0) throw new IOException("No files in .zip archive");
            // Unwrap a single outer wrapper directory unless it is already romfs/raw/image.
            File[] top = stageDir.listFiles();
            File contentSrc = stageDir;
            if (top != null && top.length == 1 && top[0].isDirectory()) {
                String nm = top[0].getName().toLowerCase(Locale.US);
                if (!"romfs".equals(nm) && !"raw".equals(nm) && !"image".equals(nm)) {
                    contentSrc = top[0];
                }
            }
            File finalDir = new File(modsDir, base);
            deleteRecursive(finalDir);
            if (!contentSrc.renameTo(finalDir)) {
                throw new IOException("Could not finalize mod directory");
            }
            if (contentSrc != stageDir) deleteRecursive(stageDir);
            stageDir = null;
            showToast("Mod imported: " + base);
            openModManager();
        } catch (Exception e) {
            String msg = e.getMessage() != null && !e.getMessage().isEmpty() ? e.getMessage() : "Mod import failed";
            android.util.Log.e("NX2A", "Mod import failed", e);
            showToast("Mod import failed: " + msg);
        } finally {
            if (stageDir != null) deleteRecursive(stageDir);
        }
    }

    public void openLsfgPicker() {
        runOnUiThread(new Runnable() {
            @Override public void run() {
                try {
                    Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    intent.setType("*/*");
                    startActivityForResult(intent, REQ_PICK_LSFG_DLL);
                } catch (RuntimeException e) {
                    showToast("Could not open file picker");
                }
            }
        });
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (resultCode != RESULT_OK || data == null || data.getData() == null) return;
        final Uri uri = data.getData();
        if (requestCode == REQ_PICK_DRIVER) {
            new Thread(new Runnable() {
                @Override public void run() { importDriverUri(uri); }
            }, "driver-import").start();
        } else if (requestCode == REQ_PICK_DLC_KEYS) {
            new Thread(new Runnable() {
                @Override public void run() {
                    if (saveProdKeysUri(uri)) {
                        runOnUiThread(new Runnable() {
                            @Override public void run() { openDlcPicker(); }
                        });
                    }
                }
            }, "dlc-keys").start();
        } else if (requestCode == REQ_PICK_DLC) {
            new Thread(new Runnable() {
                @Override public void run() { installDlcUri(uri); }
            }, "dlc-install").start();
        } else if (requestCode == REQ_PICK_LSFG_DLL) {
            new Thread(new Runnable() {
                @Override public void run() { importLsfgDllUri(uri); }
            }, "lsfg-import").start();
        } else if (requestCode == REQ_PICK_MOD_ZIP) {
            new Thread(new Runnable() {
                @Override public void run() { importModZipUri(uri); }
            }, "mod-import").start();
        } else if (requestCode == REQ_PICK_UPDATE_KEYS) {
            new Thread(new Runnable() {
                @Override public void run() {
                    if (saveProdKeysUri(uri)) {
                        runOnUiThread(new Runnable() {
                            @Override public void run() { openUpdatePicker(); }
                        });
                    }
                }
            }, "update-keys").start();
        } else if (requestCode == REQ_PICK_UPDATE) {
            new Thread(new Runnable() {
                @Override public void run() { installUpdateUri(null, uri); }
            }, "update-install").start();
        } else if (requestCode == REQ_PICK_UPDATE_BASE) {
            final Uri upUri = pendingUpdateUri;
            pendingUpdateUri = null;
            if (upUri != null) {
                new Thread(new Runnable() {
                    @Override public void run() { installUpdateUri(uri, upUri); }
                }, "update-install-base").start();
            }
        }
    }

    private boolean saveProdKeysUri(Uri uri) {
        File root = GameStorage.selected(this);
        if (root == null) { showToast("Game storage unavailable"); return false; }
        try (InputStream in = getContentResolver().openInputStream(uri)) {
            if (in == null) throw new IOException("Cannot open prod.keys");
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n, total = 0;
            while ((n = in.read(buf)) >= 0) {
                total += n;
                if (total > (1 << 20)) throw new IOException("prod.keys too large");
                bos.write(buf, 0, n);
            }
            try (FileOutputStream out = new FileOutputStream(new File(root, "prod.keys"))) {
                out.write(bos.toByteArray());
            }
            return true;
        } catch (Exception e) {
            showToast("Failed to save prod.keys: " + e.getMessage());
            return false;
        }
    }

    private void installUpdateUri(Uri baseUri, final Uri updateUri) {
        File root = GameStorage.selected(this);
        if (root == null) { showToast("Game storage unavailable"); return; }
        File keysFile = new File(root, "prod.keys");
        if (!keysFile.isFile() || keysFile.length() <= 0L) {
            showToast("Missing prod.keys");
            return;
        }
        showToast("Installing Update...");
        ParcelFileDescriptor bpfd = null;
        ParcelFileDescriptor upfd = null;
        try {
            byte[] keysBytes = new byte[(int) keysFile.length()];
            try (FileInputStream fis = new FileInputStream(keysFile)) {
                int off = 0, n;
                while (off < keysBytes.length && (n = fis.read(keysBytes, off, keysBytes.length - off)) > 0) off += n;
            }
            if (baseUri != null) {
                bpfd = getContentResolver().openFileDescriptor(baseUri, "r");
                if (bpfd == null) throw new IOException("Failed to open Base game file");
            }
            upfd = getContentResolver().openFileDescriptor(updateUri, "r");
            if (upfd == null) throw new IOException("Failed to open Update file");
            String res = NspExtractor.nativeExtractUpdate(
                    bpfd != null ? bpfd.getFd() : -1,
                    upfd.getFd(),
                    keysBytes,
                    getAssets(),
                    root.getAbsolutePath(),
                    null);
            if ("NEED_BASE".equals(res) && baseUri == null) {
                pendingUpdateUri = updateUri;
                runOnUiThread(new Runnable() {
                    @Override public void run() {
                        showToast("Select Base game .nsp/.xci to apply update");
                        try {
                            Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                            intent.addCategory(Intent.CATEGORY_OPENABLE);
                            intent.setType("*/*");
                            startActivityForResult(intent, REQ_PICK_UPDATE_BASE);
                        } catch (RuntimeException e) {
                            showToast("Could not open file picker");
                        }
                    }
                });
                return;
            }
            if (res != null && res.startsWith("OK:")) {
                int cnt = 0;
                try { cnt = Integer.parseInt(res.substring(3)); } catch (NumberFormatException ignored) {}
                showToast("Update installed (" + cnt + " file(s)). Restart game to apply.");
            } else {
                String err = (res != null && !res.isEmpty()) ? res : "Update install failed";
                showToast(err);
            }
        } catch (Exception e) {
            String err = e.getMessage() != null ? e.getMessage() : e.toString();
            showToast("Update error: " + err);
        } finally {
            if (upfd != null) try { upfd.close(); } catch (IOException ignored) {}
            if (bpfd != null) try { bpfd.close(); } catch (IOException ignored) {}
        }
    }

    private void installDlcUri(Uri uri) {
        File root = GameStorage.selected(this);
        if (root == null) { showToast("Game storage unavailable"); return; }
        File keysFile = new File(root, "prod.keys");
        if (!keysFile.isFile() || keysFile.length() <= 0L) {
            showToast("Missing prod.keys");
            return;
        }
        showToast("Installing DLC...");
        ParcelFileDescriptor pfd = null;
        try {
            byte[] keysBytes = new byte[(int) keysFile.length()];
            try (FileInputStream fis = new FileInputStream(keysFile)) {
                int off = 0, n;
                while (off < keysBytes.length && (n = fis.read(keysBytes, off, keysBytes.length - off)) > 0) off += n;
            }
            pfd = getContentResolver().openFileDescriptor(uri, "r");
            if (pfd == null) throw new IOException("Failed to open DLC file");
            String res = NspExtractor.nativeExtractDlc(pfd.getFd(), keysBytes, root.getAbsolutePath(), null);
            if (res != null && res.startsWith("OK:")) {
                int cnt = 1;
                try { cnt = Integer.parseInt(res.substring(3)); } catch (NumberFormatException ignored) {}
                showToast("Installed " + cnt + " DLC pack(s). Restart game to apply.");
                try { nativeOnDlcInstalled(cnt, ""); } catch (UnsatisfiedLinkError ignored) {}
            } else {
                String err = (res != null && !res.isEmpty()) ? res : "DLC install failed";
                showToast(err);
                try { nativeOnDlcInstalled(0, err); } catch (UnsatisfiedLinkError ignored) {}
            }
        } catch (Exception e) {
            String err = e.getMessage() != null ? e.getMessage() : e.toString();
            showToast("DLC error: " + err);
            try { nativeOnDlcInstalled(0, err); } catch (UnsatisfiedLinkError ignored) {}
        } finally {
            if (pfd != null) try { pfd.close(); } catch (IOException ignored) {}
        }
    }

    private void importLsfgDllUri(Uri uri) {
        File root = GameStorage.selected(this);
        if (root == null) { showToast("Game storage unavailable"); return; }
        File dst = new File(root, "Lossless.dll");
        File tmp = new File(root, ".tmp_lossless.dll");
        try (InputStream in = getContentResolver().openInputStream(uri);
             FileOutputStream out = new FileOutputStream(tmp)) {
            if (in == null) throw new IOException("Cannot open Lossless.dll");
            byte[] buf = new byte[65536];
            int n; long total = 0L;
            while ((n = in.read(buf)) >= 0) {
                total += n;
                if (total > MAX_DRIVER_BYTES) throw new IOException("File too large");
                out.write(buf, 0, n);
            }
            if (total < 64L) throw new IOException("File is empty or too small");
        } catch (Exception e) {
            tmp.delete();
            String err = e.getMessage() != null ? e.getMessage() : "Import failed";
            showToast("Lossless.dll import failed: " + err);
            try { nativeOnLsfgImported("", err); } catch (UnsatisfiedLinkError ignored) {}
            return;
        }
        if (dst.exists()) dst.delete();
        if (!tmp.renameTo(dst)) {
            tmp.delete();
            showToast("Failed to save Lossless.dll");
            try { nativeOnLsfgImported("", "Rename failed"); } catch (UnsatisfiedLinkError ignored) {}
            return;
        }
        showToast("Lossless.dll imported!");
        try { nativeOnLsfgImported(dst.getAbsolutePath(), ""); } catch (UnsatisfiedLinkError ignored) {}
    }

    private void showToast(final String message) {
        runOnUiThread(new Runnable() {
            @Override public void run() {
                Toast.makeText(GameActivity.this, message, Toast.LENGTH_LONG).show();
            }
        });
    }

    private void notifyDriverImport(String libPath, String displayName, String error, String toastMessage) {
        if (toastMessage != null && !toastMessage.isEmpty()) showToast(toastMessage);
        try {
            nativeOnDriverImported(libPath != null ? libPath : "", displayName != null ? displayName : "", error != null ? error : "");
        } catch (UnsatisfiedLinkError ignored) {
        }
    }

    private String queryDisplayName(Uri uri) {
        String name = null;
        Cursor c = null;
        try {
            c = getContentResolver().query(uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null);
            if (c != null && c.moveToFirst()) {
                int idx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (idx >= 0) name = c.getString(idx);
            }
        } catch (RuntimeException ignored) {
        } finally {
            if (c != null) c.close();
        }
        if (name == null || name.isEmpty()) name = uri.getLastPathSegment();
        if (name == null || name.isEmpty()) return "custom_driver";
        int slash = Math.max(name.lastIndexOf('/'), name.lastIndexOf('\\'));
        if (slash >= 0 && slash + 1 < name.length()) name = name.substring(slash + 1);
        return name;
    }

    private static boolean isArm64Elf(File f) {
        if (f == null || !f.isFile() || f.length() < 20L) return false;
        byte[] hdr = new byte[20];
        try (FileInputStream in = new FileInputStream(f)) {
            int off = 0;
            while (off < hdr.length) {
                int n = in.read(hdr, off, hdr.length - off);
                if (n < 0) return false;
                off += n;
            }
        } catch (IOException e) {
            return false;
        }
        return hdr[0] == 0x7f && hdr[1] == 'E' && hdr[2] == 'L' && hdr[3] == 'F'
                && hdr[4] == 2 && hdr[5] == 1
                && (hdr[18] & 0xff) == 183 && hdr[19] == 0;
    }

    private static String sanitizeSingleLine(String s) {
        if (s == null) return "";
        return s.replace('\r', ' ').replace('\n', ' ').trim();
    }

    private static String sanitizeId(String name) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < name.length() && sb.length() < 48; i++) {
            char ch = name.charAt(i);
            if ((ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9')
                    || ch == '.' || ch == '_' || ch == '-') {
                sb.append(ch);
            } else if (sb.length() > 0 && sb.charAt(sb.length() - 1) != '_') {
                sb.append('_');
            }
        }
        String out = sb.toString().replaceAll("^[._-]+|[._-]+$", "");
        return out.isEmpty() ? "driver" : out;
    }

    private static String safeFileName(String raw) {
        if (raw == null) return null;
        String clean = raw.replace('\\', '/');
        if (clean.contains("..")) return null;
        int slash = clean.lastIndexOf('/');
        String base = slash >= 0 ? clean.substring(slash + 1) : clean;
        if (base.isEmpty() || ".".equals(base) || "..".equals(base)) return null;
        return base.replaceAll("[\\r\\n/\\\\]", "_");
    }

    private static void deleteRecursive(File f) {
        if (f == null || !f.exists()) return;
        if (f.isDirectory()) {
            File[] kids = f.listFiles();
            if (kids != null) {
                for (File k : kids) deleteRecursive(k);
            }
        }
        f.delete();
    }

    private void importDriverUri(Uri uri) {
        File tmpFile = null;
        File stageDir = null;
        try {
            String origName = queryDisplayName(uri);
            tmpFile = File.createTempFile("drv_", ".bin", getCacheDir());
            long totalCopied = 0L;
            byte[] buf = new byte[65536];
            try (InputStream in = getContentResolver().openInputStream(uri);
                 FileOutputStream out = new FileOutputStream(tmpFile)) {
                if (in == null) throw new IOException("Cannot open selected file");
                int n;
                while ((n = in.read(buf)) >= 0) {
                    totalCopied += n;
                    if (totalCopied > MAX_DRIVER_BYTES) throw new IOException("Driver file exceeds 128 MB limit");
                    out.write(buf, 0, n);
                }
            }
            if (tmpFile.length() < 20L) throw new IOException("Selected file is empty or too small");

            byte[] magic = new byte[4];
            try (FileInputStream fin = new FileInputStream(tmpFile)) {
                if (fin.read(magic) != 4) throw new IOException("Cannot read file header");
            }
            boolean isZip = (magic[0] == 'P' && magic[1] == 'K' && magic[2] == 3 && magic[3] == 4)
                    || origName.toLowerCase(Locale.US).endsWith(".zip");

            File driversRoot = new File(getFilesDir(), "drivers");
            if (!driversRoot.exists() && !driversRoot.mkdirs()) {
                throw new IOException("Cannot create drivers directory");
            }
            stageDir = new File(driversRoot, ".tmp_" + System.currentTimeMillis());
            if (!stageDir.mkdirs()) throw new IOException("Cannot create staging directory");

            String metaName = "";
            String metaLib = "";
            String mainLib = null;
            List<String> extractedSos = new ArrayList<>();

            if (isZip) {
                long totalUnpacked = 0L;
                try (ZipInputStream zis = new ZipInputStream(new FileInputStream(tmpFile))) {
                    ZipEntry ze;
                    while ((ze = zis.getNextEntry()) != null) {
                        if (ze.isDirectory()) {
                            zis.closeEntry();
                            continue;
                        }
                        String base = safeFileName(ze.getName());
                        if (base == null) {
                            zis.closeEntry();
                            continue;
                        }
                        String lower = base.toLowerCase(Locale.US);
                        if ("meta.json".equals(lower)) {
                            ByteArrayOutputStream baos = new ByteArrayOutputStream();
                            int n;
                            while ((n = zis.read(buf)) >= 0) {
                                if (baos.size() + n > 65536) break;
                                baos.write(buf, 0, n);
                            }
                            try {
                                JSONObject obj = new JSONObject(new String(baos.toByteArray(), StandardCharsets.UTF_8));
                                metaName = sanitizeSingleLine(obj.optString("name", ""));
                                metaLib = safeFileName(obj.optString("libraryName", ""));
                            } catch (Exception ignored) {
                            }
                        } else if (lower.endsWith(".so")) {
                            File outSo = new File(stageDir, base);
                            try (FileOutputStream fos = new FileOutputStream(outSo)) {
                                int n;
                                while ((n = zis.read(buf)) >= 0) {
                                    totalUnpacked += n;
                                    if (totalUnpacked > MAX_DRIVER_BYTES * 2L) throw new IOException("ZIP contents too large");
                                    fos.write(buf, 0, n);
                                }
                            }
                            extractedSos.add(base);
                        }
                        zis.closeEntry();
                    }
                }
                if (metaLib != null && !metaLib.isEmpty()) {
                    for (String so : extractedSos) {
                        if (so.equals(metaLib)) {
                            mainLib = so;
                            break;
                        }
                    }
                }
                if (mainLib == null) {
                    for (String so : extractedSos) {
                        String l = so.toLowerCase(Locale.US);
                        if (l.contains("vulkan") || l.contains("freedreno") || l.contains("adreno")) {
                            mainLib = so;
                            break;
                        }
                    }
                }
                if (mainLib == null && !extractedSos.isEmpty()) mainLib = extractedSos.get(0);
                if (mainLib == null || !isArm64Elf(new File(stageDir, mainLib))) {
                    throw new IOException("No valid ARM64 Vulkan .so found in ZIP");
                }
            } else {
                if (!isArm64Elf(tmpFile)) {
                    throw new IOException("Not a valid ARM64 .so driver");
                }
                String base = safeFileName(origName);
                if (base == null) base = "libvulkan_custom.so";
                if (!base.toLowerCase(Locale.US).endsWith(".so")) base = base + ".so";
                File outSo = new File(stageDir, base);
                try (FileInputStream fin = new FileInputStream(tmpFile);
                     FileOutputStream fos = new FileOutputStream(outSo)) {
                    int n;
                    while ((n = fin.read(buf)) >= 0) fos.write(buf, 0, n);
                }
                mainLib = base;
            }

            String displayName = metaName;
            if (displayName.isEmpty()) {
                displayName = sanitizeSingleLine(origName);
                if (displayName.toLowerCase(Locale.US).endsWith(".zip") || displayName.toLowerCase(Locale.US).endsWith(".so")) {
                    int dot = displayName.lastIndexOf('.');
                    if (dot > 0) displayName = displayName.substring(0, dot);
                }
            }
            if (displayName.isEmpty()) displayName = mainLib;

            try (FileOutputStream infoOut = new FileOutputStream(new File(stageDir, "driver.info"))) {
                String info = "name=" + displayName + "\nlib=" + mainLib + "\n";
                infoOut.write(info.getBytes(StandardCharsets.UTF_8));
            }

            String safeId = sanitizeId(displayName);
            File finalDir = new File(driversRoot, safeId);
            deleteRecursive(finalDir);
            if (!stageDir.renameTo(finalDir)) {
                throw new IOException("Could not finalize driver directory");
            }
            stageDir = null;

            String libPath = new File(finalDir, mainLib).getAbsolutePath();
            notifyDriverImport(libPath, displayName, "", "Driver imported: " + displayName + " (restart to apply)");
        } catch (Exception e) {
            String msg = e.getMessage() != null && !e.getMessage().isEmpty() ? e.getMessage() : "Driver import failed";
            android.util.Log.e("NX2A", "Driver import failed", e);
            notifyDriverImport("", "", msg, "Import failed: " + msg);
        } finally {
            if (tmpFile != null) tmpFile.delete();
            if (stageDir != null) deleteRecursive(stageDir);
        }
    }

    @Override protected void onResume() { super.onResume(); keyboard.pause(false); }
    @Override protected void onPause() { keyboard.pause(true); super.onPause(); }
    @Override protected void onDestroy() { keyboard.pause(true); super.onDestroy(); }
}

package org.nx2a;

import android.content.Context;
import android.os.Environment;
import java.io.File;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** App-owned game directories; no broad storage permission or raw SAF paths. */
final class GameStorage {
    private static final String PREFS = "sxsg_storage";
    private static final String KEY = "game_root";
    private GameStorage() {}

    static List<File> available(Context context) {
        ArrayList<File> out = new ArrayList<>();
        File[] dirs = context.getExternalFilesDirs(null);
        if (dirs != null) for (File dir : dirs) {
            if (dir != null && Environment.MEDIA_MOUNTED.equals(Environment.getExternalStorageState(dir)))
                out.add(dir.getAbsoluteFile());
        }
        if (out.isEmpty() && context.getExternalFilesDir(null) == null)
            out.add(context.getFilesDir().getAbsoluteFile());
        return out;
    }

    static File selected(Context context) {
        String saved = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY, null);
        List<File> dirs = available(context);
        if (saved == null) return dirs.isEmpty() ? null : dirs.get(0);
        File internal = context.getFilesDir().getAbsoluteFile();
        if (saved.equals(internal.getAbsolutePath())) return internal;
        for (File dir : dirs) if (saved.equals(dir.getAbsolutePath())) return dir;
        return null; // removable storage was disconnected; never use another game's data silently
    }

    static boolean select(Context context, File dir) {
        if (dir == null || !available(context).contains(dir.getAbsoluteFile())) return false;
        return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
                .putString(KEY, dir.getAbsolutePath()).commit();
    }

    static String label(Context context, File dir) {
        if (dir == null) return "Selected storage unavailable — select a mounted device";
        boolean removable = false;
        if (!dir.getAbsoluteFile().equals(context.getFilesDir().getAbsoluteFile())) {
            try { removable = Environment.isExternalStorageRemovable(dir); }
            catch (IllegalArgumentException ignored) { /* private internal fallback */ }
        }
        String freeStr = "";
        try {
            long usable = dir.getUsableSpace();
            if (usable > 0L) {
                double gb = usable / (1024.0 * 1024.0 * 1024.0);
                freeStr = String.format(Locale.US, " (%.1f GB free)", gb);
            }
        } catch (RuntimeException ignored) {
        }
        return (removable ? "SD card" : "Internal storage") + freeStr + " — " + dir.getAbsolutePath();
    }
}

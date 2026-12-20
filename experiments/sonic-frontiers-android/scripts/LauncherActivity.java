package org.nx2a;

import android.app.Activity;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.os.ParcelFileDescriptor;
import android.os.StatFs;
import android.provider.OpenableColumns;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;

/** First-run NSP/XCI + prod.keys setup launcher; forwards straight to GameActivity once unpacked. */
public final class LauncherActivity extends Activity {
    private static final int REQ_PICK_NSP = 1001;
    private static final int REQ_PICK_KEYS = 1002;
    private static final String MARKER_UNPACKING = ".frontiers_unpacking";
    private static final long REQUIRED_TOTAL_BYTES = 20_000_000_000L;

    private Uri nspUri;
    private Uri keysUri;
    private volatile boolean running;

    private Button pickNspBtn;
    private Button pickKeysBtn;
    private Button unpackBtn;
    private TextView nspLabel;
    private TextView keysLabel;
    private ProgressBar progressBar;
    private TextView progressLabel;
    private TextView errorLabel;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN);

        applyCompanionSettings(getIntent());
        File root = dataRoot();
        if (isDataReady(root)) {
            launchGame();
            return;
        }
        buildUi();
    }


    // Accepts settings from the optional Frontiers companion launcher.
    // The companion cannot access this app's private settings.txt directly;
    // it sends validated values as Intent extras instead.
    private void applyCompanionSettings(Intent intent) {
        if (intent == null || !intent.hasExtra("frontiers.resolution")) return;
        File root = dataRoot();
        if (root == null) return;
        File settings = new File(root, "settings.txt");
        java.util.LinkedHashMap<String, String> values = new java.util.LinkedHashMap<>();
        if (settings.isFile()) {
            try (java.io.BufferedReader in = new java.io.BufferedReader(new java.io.FileReader(settings))) {
                String line;
                while ((line = in.readLine()) != null) {
                    int eq = line.indexOf('=');
                    if (eq > 0) values.put(line.substring(0, eq), line.substring(eq + 1));
                }
            } catch (IOException ignored) { }
        }
        putBounded(intent, values, "frontiers.resolution", "resolution", 0, 5);
        putBounded(intent, values, "frontiers.scale", "render_scale", 0, 2);
        putBounded(intent, values, "frontiers.driver", "driver", 0, 1);
        putBounded(intent, values, "frontiers.graphics", "graphics", 0, 2);
        putBounded(intent, values, "frontiers.fsr", "fsr", 0, 2);
        putBounded(intent, values, "frontiers.diagnostics", "graphics_diagnostics", 0, 1);
        if (intent.hasExtra("frontiers.target_fps")) {
            int fps = intent.getIntExtra("frontiers.target_fps", 0);
            if (fps == 0) values.remove("target_fps");
            else if (fps == 30 || fps == 60 || fps == 120) values.put("target_fps", Integer.toString(fps));
        }
        File temp = new File(root, "settings.txt.new");
        try (FileOutputStream out = new FileOutputStream(temp)) {
            for (java.util.Map.Entry<String, String> entry : values.entrySet()) {
                out.write((entry.getKey() + "=" + entry.getValue() + "\n").getBytes("UTF-8"));
            }
            out.flush();
            android.system.Os.rename(temp.getAbsolutePath(), settings.getAbsolutePath());
        } catch (Exception e) {
            temp.delete();
            android.util.Log.e("Frontiers", "Could not apply companion settings", e);
        }
    }

    private static void putBounded(Intent intent,
                                   java.util.Map<String, String> values,
                                   String extra, String key, int min, int max) {
        if (!intent.hasExtra(extra)) return;
        int value = intent.getIntExtra(extra, min);
        if (value >= min && value <= max) values.put(key, Integer.toString(value));
    }

    private File dataRoot() {
        File ext = getExternalFilesDir(null);
        return ext != null ? ext : getFilesDir();
    }

    static boolean isDataReady(File dir) {
        if (dir == null || new File(dir, MARKER_UNPACKING).exists()) return false;
        final String[] required = {
            "RomFS/raw/NeedleShader.pac",
            "mods/main.patched.bin",
            "mods/sdk.patched.bin",
            "mods/main.fixups.tsv",
            "mods/sdk.fixups.tsv",
            "shaders.dmsv",
        };
        for (String rel : required) {
            File f = new File(dir, rel);
            if (!f.isFile() || f.length() <= 0L) return false;
        }
        return true;
    }

    private void launchGame() {
        Intent intent = new Intent(this, GameActivity.class);
        intent.addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT | Intent.FLAG_ACTIVITY_NO_ANIMATION);
        startActivity(intent);
        overridePendingTransition(0, 0);
        finish();
    }

    private int dp(int v) {
        return Math.round(TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()));
    }

    private Button makeButton(String text, int bgColor) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextColor(Color.WHITE);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(bgColor);
        bg.setCornerRadius(dp(10));
        b.setBackground(bg);
        b.setPadding(dp(18), dp(11), dp(18), dp(11));
        return b;
    }

    private android.graphics.Bitmap loadLauncherAsset(String name) {
        try (InputStream in = getAssets().open("launcher/" + name)) {
            return android.graphics.BitmapFactory.decodeStream(in);
        } catch (Exception e) {
            return null;
        }
    }

    private Button makeFlatButton(String text) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextColor(Color.WHITE);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 22);
        b.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(0x44000000);
        bg.setCornerRadius(dp(10));
        b.setBackground(bg);
        b.setPadding(dp(14), dp(8), dp(14), dp(8));
        b.setShadowLayer(6f, 0f, 2f, 0xFF000000);
        return b;
    }

    private void buildUi() {
        final int W = getResources().getDisplayMetrics().widthPixels;
        final int H = getResources().getDisplayMetrics().heightPixels;
        final int shortSide = Math.min(W, H), longSide = Math.max(W, H);

        android.widget.FrameLayout root = new android.widget.FrameLayout(this);
        root.setBackgroundColor(0xFF0E1117);

        android.widget.ImageView bg = new android.widget.ImageView(this);
        bg.setScaleType(android.widget.ImageView.ScaleType.CENTER_CROP);
        android.graphics.Bitmap bgBmp = loadLauncherAsset("Background.jpeg");
        if (bgBmp != null) bg.setImageBitmap(bgBmp);
        root.addView(bg, new android.widget.FrameLayout.LayoutParams(-1, -1));

        View dim = new View(this);
        dim.setBackgroundColor(0x33000000);
        root.addView(dim, new android.widget.FrameLayout.LayoutParams(-1, -1));

        android.widget.ImageView frame = new android.widget.ImageView(this);
        frame.setScaleType(android.widget.ImageView.ScaleType.FIT_XY);
        android.graphics.Bitmap frBmp = loadLauncherAsset("Bordas brancas.png");
        if (frBmp != null) frame.setImageBitmap(frBmp);
        root.addView(frame, new android.widget.FrameLayout.LayoutParams(-1, -1));

        // left column (0 .. ~31% of the width): logo, NSP, prod.keys, unpack, progress
        LinearLayout left = new LinearLayout(this);
        left.setOrientation(LinearLayout.VERTICAL);
        left.setPadding(dp(8), dp(6), dp(8), dp(6));

        android.widget.ImageView logo = new android.widget.ImageView(this);
        logo.setAdjustViewBounds(true);
        android.graphics.Bitmap logoBmp = loadLauncherAsset("logo.png");
        if (logoBmp != null) logo.setImageBitmap(logoBmp);
        left.addView(logo, new LinearLayout.LayoutParams(-1, -2));

        LinearLayout r1 = new LinearLayout(this);
        r1.setOrientation(LinearLayout.VERTICAL);
        r1.setPadding(0, dp(22), 0, 0);
        pickNspBtn = makeFlatButton("NSP");
        pickNspBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openPicker(REQ_PICK_NSP); }
        });
        nspLabel = new TextView(this);
        nspLabel.setText("No file selected");
        nspLabel.setTextColor(0xFFE3EAF5);
        nspLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        nspLabel.setPadding(dp(14), dp(2), 0, 0);
        r1.addView(pickNspBtn, new LinearLayout.LayoutParams(-1, -2));
        r1.addView(nspLabel);
        left.addView(r1);

        LinearLayout r2 = new LinearLayout(this);
        r2.setOrientation(LinearLayout.VERTICAL);
        r2.setPadding(0, dp(12), 0, dp(12));
        pickKeysBtn = makeFlatButton("Prod.key");
        pickKeysBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openPicker(REQ_PICK_KEYS); }
        });
        keysLabel = new TextView(this);
        keysLabel.setText("No file selected");
        keysLabel.setTextColor(0xFFE3EAF5);
        keysLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        keysLabel.setPadding(dp(14), dp(2), 0, 0);
        r2.addView(pickKeysBtn, new LinearLayout.LayoutParams(-1, -2));
        r2.addView(keysLabel);
        left.addView(r2);

        unpackBtn = makeButton("Unpack", 0xFF1E78FF);
        unpackBtn.setEnabled(false);
        unpackBtn.setAlpha(0.45f);
        unpackBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { startUnpack(); }
        });
        left.addView(unpackBtn, new LinearLayout.LayoutParams(-1, -2));

        progressBar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progressBar.setMax(1000);
        progressBar.setProgress(0);
        progressBar.setVisibility(View.GONE);
        LinearLayout.LayoutParams pbLp = new LinearLayout.LayoutParams(-1, -2);
        pbLp.topMargin = dp(12);
        left.addView(progressBar, pbLp);

        progressLabel = new TextView(this);
        progressLabel.setTextColor(0xFFBFD9FF);
        progressLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        progressLabel.setPadding(0, dp(6), 0, 0);
        progressLabel.setVisibility(View.GONE);
        left.addView(progressLabel);

        errorLabel = new TextView(this);
        errorLabel.setTextColor(0xFFFF8A8A);
        errorLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        errorLabel.setPadding(0, dp(6), 0, 0);
        errorLabel.setVisibility(View.GONE);
        left.addView(errorLabel);

        ScrollView leftScroll = new ScrollView(this);
        leftScroll.setFillViewport(false);
        leftScroll.addView(left);
        android.widget.FrameLayout.LayoutParams lLp = new android.widget.FrameLayout.LayoutParams((int) (longSide * 0.30f), -1);
        lLp.leftMargin = (int) (longSide * 0.015f);
        root.addView(leftScroll, lLp);

        // middle column (between the two white bars): the welcome text
        TextView welcome = new TextView(this);
        welcome.setText("Welcome to Frontiers Native, a native port of Sonic Frontiers for Android. "
                + "You will need your own legal copy (NSP file) of Sonic Frontiers and your product key (prod.keys) in order to play.");
        welcome.setTextColor(Color.WHITE);
        welcome.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20);
        welcome.setLineSpacing(0f, 1.35f);
        welcome.setShadowLayer(8f, 0f, 2f, 0xFF000000);
        android.widget.FrameLayout.LayoutParams tLp = new android.widget.FrameLayout.LayoutParams((int) (longSide * 0.34f), -2);
        tLp.leftMargin = (int) (longSide * 0.375f);
        tLp.topMargin = (int) (shortSide * 0.10f);
        root.addView(welcome, tLp);

        setContentView(root);
    }

    private void openPicker(int requestCode) {
        if (running) return;
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        startActivityForResult(intent, requestCode);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (resultCode != RESULT_OK || data == null || data.getData() == null) return;
        Uri uri = data.getData();
        String name = displayName(uri);
        if (requestCode == REQ_PICK_NSP) {
            nspUri = uri;
            nspLabel.setText(name);
        } else if (requestCode == REQ_PICK_KEYS) {
            keysUri = uri;
            keysLabel.setText(name);
        }
        errorLabel.setVisibility(View.GONE);
        updateButtons();
    }

    private String displayName(Uri uri) {
        String name = null;
        long size = -1;
        Cursor c = null;
        try {
            c = getContentResolver().query(uri, new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE}, null, null, null);
            if (c != null && c.moveToFirst()) {
                int ni = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                int si = c.getColumnIndex(OpenableColumns.SIZE);
                if (ni >= 0) name = c.getString(ni);
                if (si >= 0 && !c.isNull(si)) size = c.getLong(si);
            }
        } catch (RuntimeException ignored) {
        } finally {
            if (c != null) c.close();
        }
        if (name == null) name = uri.getLastPathSegment();
        if (name == null) name = "selected";
        if (size > 0) {
            double gb = size / (1024.0 * 1024.0 * 1024.0);
            if (gb >= 0.1) return String.format("%s (%.2f GB)", name, gb);
            return String.format("%s (%.1f KB)", name, size / 1024.0);
        }
        return name;
    }

    private void updateButtons() {
        boolean ready = !running && nspUri != null && keysUri != null;
        pickNspBtn.setEnabled(!running);
        pickKeysBtn.setEnabled(!running);
        unpackBtn.setEnabled(ready);
        unpackBtn.setAlpha(ready ? 1.0f : 0.45f);
    }

    private static long folderSize(File f) {
        if (f == null || !f.exists()) return 0L;
        if (f.isFile()) return f.length();
        long total = 0L;
        File[] kids = f.listFiles();
        if (kids != null) {
            for (File k : kids) total += folderSize(k);
        }
        return total;
    }

    private void startUnpack() {
        if (running || nspUri == null || keysUri == null) return;
        final File root = dataRoot();
        root.mkdirs();

        // Check available space (accounting for any files already unpacked from a prior partial run)
        try {
            StatFs sf = new StatFs(root.getAbsolutePath());
            long avail = sf.getAvailableBytes();
            long existing = folderSize(new File(root, "RomFS"))
                    + folderSize(new File(root, "mods"))
                    + folderSize(new File(root, "shaders.dmsv"));
            if (avail + existing < REQUIRED_TOTAL_BYTES) {
                showError(String.format(
                        "Not enough free space: %.1f GB available, about %.1f GB required.",
                        avail / (1024.0 * 1024.0 * 1024.0),
                        (REQUIRED_TOTAL_BYTES - existing) / (1024.0 * 1024.0 * 1024.0)));
                return;
            }
        } catch (RuntimeException ignored) {
        }

        running = true;
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        updateButtons();
        errorLabel.setVisibility(View.GONE);
        progressBar.setVisibility(View.VISIBLE);
        progressBar.setProgress(0);
        progressLabel.setVisibility(View.VISIBLE);
        progressLabel.setText("Preparing to unpack...");

        final Uri pickedNsp = nspUri;
        final Uri pickedKeys = keysUri;

        new Thread(new Runnable() {
            @Override public void run() {
                String errorMsg = null;
                ParcelFileDescriptor pfd = null;
                try {
                    File marker = new File(root, MARKER_UNPACKING);
                    try (FileOutputStream fos = new FileOutputStream(marker)) {
                        fos.write('1');
                    }

                    byte[] keysBytes = readKeys(pickedKeys);
                    pfd = getContentResolver().openFileDescriptor(pickedNsp, "r");
                    if (pfd == null) throw new IOException("Failed to open the NSP/XCI file.");

                    errorMsg = NspExtractor.nativeExtract(
                            pfd.getFd(),
                            keysBytes,
                            getAssets(),
                            root.getAbsolutePath(),
                            new NspExtractor.Progress() {
                                private long lastUiMs = 0L;
                                @Override
                                public void onProgress(final String stage, final long doneBytes, final long totalBytes,
                                                       final int doneFiles, final int totalFiles) {
                                    long now = System.currentTimeMillis();
                                    if (doneBytes < totalBytes && now - lastUiMs < 120L) return;
                                    lastUiMs = now;
                                    final int pct = (totalBytes > 0)
                                            ? (int) Math.min(1000L, (doneBytes * 1000L) / totalBytes)
                                            : 0;
                                    final String msg;
                                    if (totalBytes > (100L << 20)) {
                                        msg = String.format("%s — %d/%d files (%.2f / %.2f GB)",
                                                stage, doneFiles, totalFiles,
                                                doneBytes / (1024.0 * 1024.0 * 1024.0),
                                                totalBytes / (1024.0 * 1024.0 * 1024.0));
                                    } else if (totalBytes > (1L << 20)) {
                                        msg = String.format("%s — %.1f / %.1f MB",
                                                stage, doneBytes / (1024.0 * 1024.0), totalBytes / (1024.0 * 1024.0));
                                    } else {
                                        msg = stage;
                                    }
                                    runOnUiThread(new Runnable() {
                                        @Override public void run() {
                                            progressBar.setProgress(pct);
                                            progressLabel.setText(msg);
                                        }
                                    });
                                }
                            });

                    if (errorMsg == null) {
                        marker.delete();
                        if (!isDataReady(root)) {
                            errorMsg = "Extraction finished, but not all game files were found.";
                        }
                    }
                } catch (Exception e) {
                    errorMsg = e.getMessage() != null ? e.getMessage() : e.toString();
                } finally {
                    if (pfd != null) {
                        try { pfd.close(); } catch (IOException ignored) {}
                    }
                }

                final String finalError = errorMsg;
                runOnUiThread(new Runnable() {
                    @Override public void run() {
                        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                        running = false;
                        updateButtons();
                        if (finalError == null) {
                            launchGame();
                        } else {
                            showError(finalError);
                        }
                    }
                });
            }
        }, "frontiers-unpack").start();
    }

    private byte[] readKeys(Uri uri) throws IOException {
        try (InputStream is = getContentResolver().openInputStream(uri)) {
            if (is == null) throw new IOException("Failed to read prod.keys.");
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            int total = 0;
            while ((n = is.read(buf)) >= 0) {
                total += n;
                if (total > (1 << 20)) throw new IOException("Key file is too large (> 1 MB).");
                bos.write(buf, 0, n);
            }
            return bos.toByteArray();
        }
    }

    private void showError(String msg) {
        errorLabel.setText(msg);
        errorLabel.setVisibility(View.VISIBLE);
    }

    @Override
    public void onBackPressed() {
        if (!running) super.onBackPressed();
    }
}

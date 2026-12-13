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
import java.util.ArrayList;
import java.util.List;

/** First-run NSP/XCI + prod.keys setup launcher; forwards straight to GameActivity once unpacked. */
public final class LauncherActivity extends Activity {
    private static final int REQ_PICK_NSP = 1001;
    private static final int REQ_PICK_KEYS = 1002;
    private static final int REQ_PICK_UPDATE = 1003;
    private static final int REQ_PICK_DLC = 1004;
    private static final String MARKER_UNPACKING = ".sxsg_unpacking";
    private static final long REQUIRED_TOTAL_BYTES = 20_000_000_000L;

    private Uri nspUri;
    private Uri keysUri;
    private Uri updateUri;
    private final List<Uri> dlcUris = new ArrayList<>();
    private volatile boolean running;

    private Button pickNspBtn;
    private Button pickKeysBtn;
    private Button pickUpdateBtn;
    private Button pickDlcBtn;
    private Button unpackBtn;
    private Button storageBtn;
    private TextView nspLabel;
    private TextView keysLabel;
    private TextView updateLabel;
    private TextView dlcLabel;
    private ProgressBar progressBar;
    private TextView progressLabel;
    private TextView errorLabel;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN);

        File root = dataRoot();
        if (isDataReady(root)) {
            NspExtractor.nativeSyncShaders(getAssets(), root.getAbsolutePath());
            launchGame();
            return;
        }
        buildUi();
    }

    private File dataRoot() { return GameStorage.selected(this); }

    private void updateStorageLabel() {
        storageBtn.setText("Install location (tap to change): " + GameStorage.label(this, dataRoot()));
    }

    private void selectNextStorage() {
        java.util.List<File> choices = GameStorage.available(this);
        if (choices.isEmpty()) { showError("No writable game storage is mounted."); return; }
        File current = dataRoot();
        int index = choices.indexOf(current);
        File next = choices.get((index + 1) % choices.size());
        if (!GameStorage.select(this, next)) { showError("Could not save the selected storage."); return; }
        errorLabel.setVisibility(View.GONE);
        updateStorageLabel();
        if (isDataReady(next)) launchGame();
    }

    static boolean isDataReady(File dir) {
        if (dir == null || new File(dir, MARKER_UNPACKING).exists()) return false;
        final String[] required = {
            "RomFS/raw/NeedleShader.pac",
            "mods/main.patched.bin",
            "mods/subsdk0.patched.bin",
            "mods/sdk.patched.bin",
            "shaders.dmsv",
            "program1/RomFS/raw/#ActionCommon.ar.00",
            "program1/mods/main.patched.bin",
            "program1/mods/subsdk0.patched.bin",
            "program1/mods/sdk.patched.bin",
            "program1/shaders.dmsv",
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

    private void buildUi() {
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(0xFF0E1117);
        scroll.setFillViewport(true);

        LinearLayout outer = new LinearLayout(this);
        outer.setOrientation(LinearLayout.VERTICAL);
        outer.setGravity(Gravity.CENTER);
        outer.setPadding(dp(28), dp(20), dp(28), dp(20));

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable cardBg = new GradientDrawable();
        cardBg.setColor(0xFF171C26);
        cardBg.setCornerRadius(dp(16));
        cardBg.setStroke(dp(1), 0xFF2B3447);
        card.setBackground(cardBg);
        card.setPadding(dp(24), dp(20), dp(24), dp(20));
        LinearLayout.LayoutParams cardLp = new LinearLayout.LayoutParams(dp(540), LinearLayout.LayoutParams.WRAP_CONTENT);
        card.setLayoutParams(cardLp);

        TextView title = new TextView(this);
        title.setText("Sonic X Shadow Generations");
        title.setTextColor(Color.WHITE);
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        card.addView(title);

        TextView subtitle = new TextView(this);
        subtitle.setText("First launch: select your .nsp or .xci game dump and prod.keys");
        subtitle.setTextColor(0xFF9AA7BD);
        subtitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        subtitle.setPadding(0, dp(4), 0, dp(14));
        card.addView(subtitle);

        storageBtn = makeButton("", 0xFF28354A);
        storageBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        storageBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { selectNextStorage(); }
        });
        updateStorageLabel();
        card.addView(storageBtn, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        // Row 1: Select NSP
        LinearLayout r1 = new LinearLayout(this);
        r1.setOrientation(LinearLayout.HORIZONTAL);
        r1.setGravity(Gravity.CENTER_VERTICAL);
        pickNspBtn = makeButton("Select NSP / XCI", 0xFF28354A);
        pickNspBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openPicker(REQ_PICK_NSP, false); }
        });
        nspLabel = new TextView(this);
        nspLabel.setText("No file selected");
        nspLabel.setTextColor(0xFFC5D0E0);
        nspLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        nspLabel.setPadding(dp(14), 0, 0, 0);
        r1.addView(pickNspBtn);
        r1.addView(nspLabel, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        card.addView(r1);

        // Row 2: Select prod.keys
        LinearLayout r2 = new LinearLayout(this);
        r2.setOrientation(LinearLayout.HORIZONTAL);
        r2.setGravity(Gravity.CENTER_VERTICAL);
        r2.setPadding(0, dp(10), 0, dp(10));
        pickKeysBtn = makeButton("Select prod.keys", 0xFF28354A);
        pickKeysBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openPicker(REQ_PICK_KEYS, false); }
        });
        keysLabel = new TextView(this);
        keysLabel.setText("No file selected");
        keysLabel.setTextColor(0xFFC5D0E0);
        keysLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        keysLabel.setPadding(dp(14), 0, 0, 0);
        r2.addView(pickKeysBtn);
        r2.addView(keysLabel, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        card.addView(r2);

        // Row 3: Select Update (optional)
        LinearLayout r3 = new LinearLayout(this);
        r3.setOrientation(LinearLayout.HORIZONTAL);
        r3.setGravity(Gravity.CENTER_VERTICAL);
        r3.setPadding(0, 0, 0, dp(10));
        pickUpdateBtn = makeButton("Update (optional)", 0xFF28354A);
        pickUpdateBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openPicker(REQ_PICK_UPDATE, false); }
        });
        updateLabel = new TextView(this);
        updateLabel.setText("None");
        updateLabel.setTextColor(0xFF9AA7BD);
        updateLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        updateLabel.setPadding(dp(14), 0, 0, 0);
        r3.addView(pickUpdateBtn);
        r3.addView(updateLabel, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        card.addView(r3);

        // Row 4: Select DLC (optional, multi-select)
        LinearLayout r4 = new LinearLayout(this);
        r4.setOrientation(LinearLayout.HORIZONTAL);
        r4.setGravity(Gravity.CENTER_VERTICAL);
        r4.setPadding(0, 0, 0, dp(14));
        pickDlcBtn = makeButton("DLC (optional)", 0xFF28354A);
        pickDlcBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openPicker(REQ_PICK_DLC, true); }
        });
        dlcLabel = new TextView(this);
        dlcLabel.setText("None");
        dlcLabel.setTextColor(0xFF9AA7BD);
        dlcLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        dlcLabel.setPadding(dp(14), 0, 0, 0);
        r4.addView(pickDlcBtn);
        r4.addView(dlcLabel, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        card.addView(r4);

        // Action button: Unpack
        unpackBtn = makeButton("Unpack", 0xFF1E78FF);
        unpackBtn.setEnabled(false);
        unpackBtn.setAlpha(0.45f);
        unpackBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { startUnpack(); }
        });
        card.addView(unpackBtn, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        progressBar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progressBar.setMax(1000);
        progressBar.setProgress(0);
        progressBar.setVisibility(View.GONE);
        LinearLayout.LayoutParams pbLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        pbLp.topMargin = dp(12);
        card.addView(progressBar, pbLp);

        progressLabel = new TextView(this);
        progressLabel.setTextColor(0xFF9EC5FF);
        progressLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        progressLabel.setPadding(0, dp(6), 0, 0);
        progressLabel.setVisibility(View.GONE);
        card.addView(progressLabel);

        errorLabel = new TextView(this);
        errorLabel.setTextColor(0xFFFF7B7B);
        errorLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        errorLabel.setPadding(0, dp(6), 0, 0);
        errorLabel.setVisibility(View.GONE);
        card.addView(errorLabel);

        outer.addView(card);
        scroll.addView(outer);
        setContentView(scroll);
    }

    private void openPicker(int requestCode, boolean allowMultiple) {
        if (running) return;
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        if (allowMultiple) intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        startActivityForResult(intent, requestCode);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (resultCode != RESULT_OK || data == null) return;
        if (requestCode == REQ_PICK_DLC) {
            dlcUris.clear();
            if (data.getClipData() != null && data.getClipData().getItemCount() > 0) {
                for (int i = 0; i < data.getClipData().getItemCount(); i++) {
                    Uri u = data.getClipData().getItemAt(i).getUri();
                    if (u != null) dlcUris.add(u);
                }
            } else if (data.getData() != null) {
                dlcUris.add(data.getData());
            }
            if (dlcUris.isEmpty()) {
                dlcLabel.setText("None");
            } else if (dlcUris.size() == 1) {
                dlcLabel.setText(displayName(dlcUris.get(0)));
            } else {
                dlcLabel.setText(dlcUris.size() + " DLC file(s) selected");
            }
            errorLabel.setVisibility(View.GONE);
            updateButtons();
            return;
        }
        if (data.getData() == null) return;
        Uri uri = data.getData();
        String name = displayName(uri);
        if (requestCode == REQ_PICK_NSP) {
            nspUri = uri;
            nspLabel.setText(name);
        } else if (requestCode == REQ_PICK_KEYS) {
            keysUri = uri;
            keysLabel.setText(name);
        } else if (requestCode == REQ_PICK_UPDATE) {
            updateUri = uri;
            updateLabel.setText(name);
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
        storageBtn.setEnabled(!running);
        pickNspBtn.setEnabled(!running);
        pickKeysBtn.setEnabled(!running);
        if (pickUpdateBtn != null) pickUpdateBtn.setEnabled(!running);
        if (pickDlcBtn != null) pickDlcBtn.setEnabled(!running);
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
        if (root == null || (!root.isDirectory() && !root.mkdirs()) || !root.canWrite()) {
            showError("Selected storage is unavailable or not writable. Select a mounted device.");
            return;
        }

        // Check available space (accounting for any files already unpacked from a prior partial run)
        try {
            StatFs sf = new StatFs(root.getAbsolutePath());
            long avail = sf.getAvailableBytes();
            long existing = folderSize(new File(root, "RomFS"))
                    + folderSize(new File(root, "mods"))
                    + folderSize(new File(root, "program1"))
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

        // Persist even the default choice before writing any files. Otherwise a
        // later change in Android's volume order could select a different root.
        if (!GameStorage.select(this, root)) {
            showError("Could not save the selected storage. Check that it is still mounted.");
            return;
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
        final Uri pickedUpdate = updateUri;
        final List<Uri> pickedDlcs = new ArrayList<>(dlcUris);

        new Thread(new Runnable() {
            @Override public void run() {
                String errorMsg = null;
                ParcelFileDescriptor pfd = null;
                ParcelFileDescriptor upfd = null;
                try {
                    File marker = new File(root, MARKER_UNPACKING);
                    try (FileOutputStream fos = new FileOutputStream(marker)) {
                        fos.write('1');
                    }

                    byte[] keysBytes = readKeys(pickedKeys);
                    try (FileOutputStream kfos = new FileOutputStream(new File(root, "prod.keys"))) {
                        kfos.write(keysBytes);
                    } catch (IOException ignored) {
                    }
                    pfd = getContentResolver().openFileDescriptor(pickedNsp, "r");
                    if (pfd == null) throw new IOException("Failed to open the NSP/XCI file.");

                    NspExtractor.Progress prog = new NspExtractor.Progress() {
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
                    };

                    errorMsg = NspExtractor.nativeExtract(
                            pfd.getFd(),
                            keysBytes,
                            getAssets(),
                            root.getAbsolutePath(),
                            prog);

                    if (errorMsg == null && pickedUpdate != null) {
                        upfd = getContentResolver().openFileDescriptor(pickedUpdate, "r");
                        if (upfd == null) throw new IOException("Failed to open the Update file.");
                        String upRes = NspExtractor.nativeExtractUpdate(
                                pfd.getFd(),
                                upfd.getFd(),
                                keysBytes,
                                getAssets(),
                                root.getAbsolutePath(),
                                prog);
                        if (upRes == null || !upRes.startsWith("OK:")) {
                            errorMsg = (upRes != null && !upRes.isEmpty()) ? upRes : "Update installation failed.";
                        }
                    }

                    if (errorMsg == null && !pickedDlcs.isEmpty()) {
                        for (Uri dUri : pickedDlcs) {
                            try (ParcelFileDescriptor dpfd = getContentResolver().openFileDescriptor(dUri, "r")) {
                                if (dpfd == null) throw new IOException("Failed to open DLC file.");
                                String dRes = NspExtractor.nativeExtractDlc(
                                        dpfd.getFd(),
                                        keysBytes,
                                        root.getAbsolutePath(),
                                        prog);
                                if (dRes == null || !dRes.startsWith("OK:")) {
                                    errorMsg = (dRes != null && !dRes.isEmpty()) ? dRes : "DLC installation failed.";
                                    break;
                                }
                            }
                        }
                    }

                    if (errorMsg == null) {
                        marker.delete();
                        if (!isDataReady(root)) {
                            errorMsg = "Extraction finished, but not all game files were found.";
                        }
                    }
                } catch (Exception e) {
                    errorMsg = e.getMessage() != null ? e.getMessage() : e.toString();
                } finally {
                    if (upfd != null) {
                        try { upfd.close(); } catch (IOException ignored) {}
                    }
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
        }, "sxsg-unpack").start();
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

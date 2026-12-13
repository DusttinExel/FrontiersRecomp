// JNI bridge for NspExtractor.nativeExtract + APK asset installation (sxsg_mods.bin, shaders.dmsv, env.txt, nx2a-data.json).
#include "nsp_extract.h"

#include <android/asset_manager.h>
#include <android/asset_manager_jni.h>
#include <errno.h>
#include <fcntl.h>
#include <jni.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

typedef struct {
    JNIEnv *env;
    jobject cb_obj;
    jmethodID mid;
} jni_prog_ctx_t;

static void jni_progress_cb(
    void *ctx,
    const char *stage,
    uint64_t done_bytes,
    uint64_t total_bytes,
    uint32_t done_files,
    uint32_t total_files) {
    jni_prog_ctx_t *p = (jni_prog_ctx_t *)ctx;
    if (!p || !p->cb_obj || !p->mid) return;
    JNIEnv *env = p->env;
    jstring jstage = (*env)->NewStringUTF(env, stage ? stage : "");
    (*env)->CallVoidMethod(
        env, p->cb_obj, p->mid,
        jstage,
        (jlong)done_bytes,
        (jlong)total_bytes,
        (jint)done_files,
        (jint)total_files);
    if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
    if (jstage) (*env)->DeleteLocalRef(env, jstage);
}

static int read_asset_all(AAssetManager *mgr, const char *asset_path, uint8_t **out_buf, size_t *out_len, char *err, size_t err_cap) {
    AAsset *a = AAssetManager_open(mgr, asset_path, AASSET_MODE_STREAMING);
    if (!a) {
        snprintf(err, err_cap, "Missing APK asset assets/%s.", asset_path);
        return -1;
    }
    off64_t len64 = AAsset_getLength64(a);
    if (len64 <= 0 || len64 > (64ll << 20)) {
        AAsset_close(a);
        snprintf(err, err_cap, "Invalid size for assets/%s.", asset_path);
        return -1;
    }
    size_t len = (size_t)len64;
    uint8_t *buf = malloc(len);
    if (!buf) {
        AAsset_close(a);
        snprintf(err, err_cap, "Out of memory (%zu B) for assets/%s.", len, asset_path);
        return -1;
    }
    size_t done = 0;
    while (done < len) {
        int r = AAsset_read(a, buf + done, len - done);
        if (r <= 0) {
            free(buf);
            AAsset_close(a);
            snprintf(err, err_cap, "Failed to read assets/%s.", asset_path);
            return -1;
        }
        done += (size_t)r;
    }
    AAsset_close(a);
    *out_buf = buf;
    *out_len = len;
    return 0;
}

static int copy_asset_to_file(
    AAssetManager *mgr,
    const char *asset_path,
    const char *dst_path,
    const char *stage_label,
    jni_prog_ctx_t *pctx,
    char *err,
    size_t err_cap) {
    AAsset *a = AAssetManager_open(mgr, asset_path, AASSET_MODE_STREAMING);
    if (!a) {
        snprintf(err, err_cap, "Missing APK asset assets/%s.", asset_path);
        return -1;
    }
    uint64_t total = (uint64_t)AAsset_getLength64(a);
    int fd = open(dst_path, O_WRONLY | O_CREAT | O_TRUNC, 0664);
    if (fd < 0) {
        AAsset_close(a);
        snprintf(err, err_cap, "Failed to create %s: %s", dst_path, strerror(errno));
        return -1;
    }
    size_t buf_sz = 1u << 20;
    uint8_t *buf = malloc(buf_sz);
    if (!buf) {
        close(fd);
        AAsset_close(a);
        snprintf(err, err_cap, "Out of memory while copying shaders.");
        return -1;
    }
    jni_progress_cb(pctx, stage_label, 0, total, 0, 1);
    uint64_t done = 0;
    int rc = 0;
    for (;;) {
        int r = AAsset_read(a, buf, buf_sz);
        if (r < 0) {
            snprintf(err, err_cap, "Failed to read assets/%s.", asset_path);
            rc = -1;
            break;
        }
        if (r == 0) break;
        size_t wdone = 0;
        while (wdone < (size_t)r) {
            ssize_t w = write(fd, buf + wdone, (size_t)r - wdone);
            if (w < 0) {
                if (errno == EINTR) continue;
                snprintf(err, err_cap, "Failed to write %s: %s", dst_path, strerror(errno));
                rc = -1;
                break;
            }
            wdone += (size_t)w;
        }
        if (rc != 0) break;
        done += (uint64_t)r;
        jni_progress_cb(pctx, stage_label, done, total, 0, 1);
    }
    free(buf);
    close(fd);
    AAsset_close(a);
    if (rc == 0) jni_progress_cb(pctx, stage_label, total, total, 1, 1);
    return rc;
}

static int sync_asset_if_changed(
    AAssetManager *mgr,
    const char *asset_path,
    const char *dst_path,
    const char *stage_label,
    jni_prog_ctx_t *pctx,
    char *err,
    size_t err_cap) {
    AAsset *a = AAssetManager_open(mgr, asset_path, AASSET_MODE_UNKNOWN);
    if (!a) {
        snprintf(err, err_cap, "Missing APK asset assets/%s.", asset_path);
        return -1;
    }
    off64_t alen = AAsset_getLength64(a);
    AAsset_close(a);

    struct stat st;
    if (stat(dst_path, &st) == 0 && (off64_t)st.st_size == alen) {
        return 0;
    }

    char tmp_path[1088];
    snprintf(tmp_path, sizeof(tmp_path), "%s.tmp", dst_path);
    int rc = copy_asset_to_file(mgr, asset_path, tmp_path, stage_label, pctx, err, err_cap);
    if (rc != 0) {
        unlink(tmp_path);
        return -1;
    }
    if (rename(tmp_path, dst_path) != 0) {
        snprintf(err, err_cap, "Failed to replace %s: %s", dst_path, strerror(errno));
        unlink(tmp_path);
        return -1;
    }
    return 0;
}

static int write_default_configs(const char *out_dir, char *err, size_t err_cap) {
    char p[1024];
    snprintf(p, sizeof(p), "%s/env.txt", out_dir);
    if (access(p, F_OK) != 0) {
        int fd = open(p, O_WRONLY | O_CREAT | O_TRUNC, 0664);
        if (fd < 0) {
            snprintf(err, err_cap, "Failed to create env.txt: %s", strerror(errno));
            return -1;
        }
        static const char env_txt[] =
            "# Written by nx2android on-device setup for Sonic X Shadow Generations (01005EA01C0FC000)\n"
            "DM_LANG=en-US\n";
        ssize_t w = write(fd, env_txt, sizeof(env_txt) - 1);
        close(fd);
        if (w != (ssize_t)(sizeof(env_txt) - 1)) {
            snprintf(err, err_cap, "Failed to write env.txt.");
            return -1;
        }
    }

    snprintf(p, sizeof(p), "%s/nx2a-data.json", out_dir);
    int fd = open(p, O_WRONLY | O_CREAT | O_TRUNC, 0664);
    if (fd < 0) {
        snprintf(err, err_cap, "Failed to create nx2a-data.json: %s", strerror(errno));
        return -1;
    }
    static const char meta_json[] =
        "{\n"
        "  \"title_id\": \"01005EA01C0FC000\",\n"
        "  \"name\": \"Sonic X Shadow Generations\",\n"
        "  \"package\": \"org.nx2a.t01005ea01c0fc000\",\n"
        "  \"version\": \"v0\",\n"
        "  \"display\": \"1.00\",\n"
        "  \"language\": \"en-US\",\n"
        "  \"programs\": [\n"
        "    {\"index\": 0, \"title_id\": \"01005EA01C0FC000\", \"name\": \"Shadow Generations\", \"data\": \".\"},\n"
        "    {\"index\": 1, \"title_id\": \"01005EA01C0FC001\", \"name\": \"Sonic Generations\", \"data\": \"program1\"}\n"
        "  ]\n"
        "}\n";
    ssize_t w = write(fd, meta_json, sizeof(meta_json) - 1);
    close(fd);
    if (w != (ssize_t)(sizeof(meta_json) - 1)) {
        snprintf(err, err_cap, "Failed to write nx2a-data.json.");
        return -1;
    }
    return 0;
}

__attribute__((visibility("default"))) JNIEXPORT jstring JNICALL
Java_org_nx2a_NspExtractor_nativeExtract(
    JNIEnv *env,
    jclass cls,
    jint nsp_fd,
    jbyteArray keys_arr,
    jobject asset_mgr_obj,
    jstring out_dir_j,
    jobject cb_obj) {
    (void)cls;
    char err[512] = "";
    if (!keys_arr || !asset_mgr_obj || !out_dir_j) {
        return (*env)->NewStringUTF(env, "Invalid extraction launch arguments.");
    }

    const char *out_dir = (*env)->GetStringUTFChars(env, out_dir_j, NULL);
    jsize keys_len = (*env)->GetArrayLength(env, keys_arr);
    jbyte *keys_bytes = (*env)->GetByteArrayElements(env, keys_arr, NULL);
    if (!out_dir || !keys_bytes || keys_len <= 0) {
        if (keys_bytes) (*env)->ReleaseByteArrayElements(env, keys_arr, keys_bytes, JNI_ABORT);
        if (out_dir) (*env)->ReleaseStringUTFChars(env, out_dir_j, out_dir);
        return (*env)->NewStringUTF(env, "Failed to read prod.keys or destination directory.");
    }

    AAssetManager *mgr = AAssetManager_fromJava(env, asset_mgr_obj);
    if (!mgr) {
        (*env)->ReleaseByteArrayElements(env, keys_arr, keys_bytes, JNI_ABORT);
        (*env)->ReleaseStringUTFChars(env, out_dir_j, out_dir);
        return (*env)->NewStringUTF(env, "Failed to open APK AssetManager.");
    }

    jni_prog_ctx_t pctx = { .env = env, .cb_obj = cb_obj, .mid = NULL };
    if (cb_obj) {
        jclass cbc = (*env)->GetObjectClass(env, cb_obj);
        if (cbc) {
            pctx.mid = (*env)->GetMethodID(env, cbc, "onProgress", "(Ljava/lang/String;JJII)V");
            (*env)->DeleteLocalRef(env, cbc);
        }
        if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
    }

    uint8_t *sxmp_buf = NULL;
    size_t sxmp_len = 0;
    int rc = read_asset_all(mgr, "patches/sxsg_mods.bin", &sxmp_buf, &sxmp_len, err, sizeof(err));
    if (rc == 0) {
        rc = dm_nsp_extract(
            (int)nsp_fd,
            (const uint8_t *)keys_bytes,
            (size_t)keys_len,
            sxmp_buf,
            sxmp_len,
            out_dir,
            0,
            jni_progress_cb,
            &pctx,
            err,
            sizeof(err));
        free(sxmp_buf);
    }

    if (rc == 0) {
        char dst[1024];
        snprintf(dst, sizeof(dst), "%s/shaders.dmsv", out_dir);
        rc = copy_asset_to_file(mgr, "shaders/shadow.dmsv", dst, "Shadow Generations: shaders", &pctx, err, sizeof(err));
    }
    if (rc == 0) {
        char dst[1024];
        snprintf(dst, sizeof(dst), "%s/program1/shaders.dmsv", out_dir);
        rc = copy_asset_to_file(mgr, "shaders/sonic.dmsv", dst, "Sonic Generations: shaders", &pctx, err, sizeof(err));
    }
    if (rc == 0) {
        rc = write_default_configs(out_dir, err, sizeof(err));
    }

    (*env)->ReleaseByteArrayElements(env, keys_arr, keys_bytes, JNI_ABORT);
    (*env)->ReleaseStringUTFChars(env, out_dir_j, out_dir);

    return (rc == 0) ? NULL : (*env)->NewStringUTF(env, err[0] ? err : "Unknown extraction error.");
}

__attribute__((visibility("default"))) JNIEXPORT jstring JNICALL
Java_org_nx2a_NspExtractor_nativeExtractDlc(
    JNIEnv *env,
    jclass cls,
    jint nsp_fd,
    jbyteArray keys_arr,
    jstring out_dir_j,
    jobject cb_obj) {
    (void)cls;
    char err[512] = "";
    if (!keys_arr || !out_dir_j) {
        return (*env)->NewStringUTF(env, "Invalid DLC extraction arguments.");
    }
    const char *out_dir = (*env)->GetStringUTFChars(env, out_dir_j, NULL);
    jsize keys_len = (*env)->GetArrayLength(env, keys_arr);
    jbyte *keys_bytes = (*env)->GetByteArrayElements(env, keys_arr, NULL);
    if (!out_dir || !keys_bytes || keys_len <= 0) {
        if (keys_bytes) (*env)->ReleaseByteArrayElements(env, keys_arr, keys_bytes, JNI_ABORT);
        if (out_dir) (*env)->ReleaseStringUTFChars(env, out_dir_j, out_dir);
        return (*env)->NewStringUTF(env, "Failed to read prod.keys or destination directory.");
    }
    jni_prog_ctx_t pctx = { .env = env, .cb_obj = cb_obj, .mid = NULL };
    if (cb_obj) {
        jclass cbc = (*env)->GetObjectClass(env, cb_obj);
        if (cbc) {
            pctx.mid = (*env)->GetMethodID(env, cbc, "onProgress", "(Ljava/lang/String;JJII)V");
            (*env)->DeleteLocalRef(env, cbc);
        }
        if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
    }
    int n_dlc = dm_nsp_extract_dlc(
        (int)nsp_fd,
        (const uint8_t *)keys_bytes,
        (size_t)keys_len,
        out_dir,
        jni_progress_cb,
        &pctx,
        err,
        sizeof(err));
    (*env)->ReleaseByteArrayElements(env, keys_arr, keys_bytes, JNI_ABORT);
    (*env)->ReleaseStringUTFChars(env, out_dir_j, out_dir);
    if (n_dlc > 0) {
        char ok[64];
        snprintf(ok, sizeof(ok), "OK:%d", n_dlc);
        return (*env)->NewStringUTF(env, ok);
    }
    return (*env)->NewStringUTF(env, err[0] ? err : "DLC installation failed.");
}

__attribute__((visibility("default"))) JNIEXPORT jstring JNICALL
Java_org_nx2a_NspExtractor_nativeExtractUpdate(
    JNIEnv *env,
    jclass cls,
    jint base_fd,
    jint update_fd,
    jbyteArray keys_arr,
    jobject asset_mgr,
    jstring out_dir_j,
    jobject cb_obj) {
    (void)cls;
    char err[512] = "";
    if (!keys_arr || !out_dir_j) {
        return (*env)->NewStringUTF(env, "Invalid update extraction arguments.");
    }
    const char *out_dir = (*env)->GetStringUTFChars(env, out_dir_j, NULL);
    jsize keys_len = (*env)->GetArrayLength(env, keys_arr);
    jbyte *keys_bytes = (*env)->GetByteArrayElements(env, keys_arr, NULL);
    if (!out_dir || !keys_bytes || keys_len <= 0) {
        if (keys_bytes) (*env)->ReleaseByteArrayElements(env, keys_arr, keys_bytes, JNI_ABORT);
        if (out_dir) (*env)->ReleaseStringUTFChars(env, out_dir_j, out_dir);
        return (*env)->NewStringUTF(env, "Failed to read prod.keys or destination directory.");
    }
    jni_prog_ctx_t pctx = { .env = env, .cb_obj = cb_obj, .mid = NULL };
    if (cb_obj) {
        jclass cbc = (*env)->GetObjectClass(env, cb_obj);
        if (cbc) {
            pctx.mid = (*env)->GetMethodID(env, cbc, "onProgress", "(Ljava/lang/String;JJII)V");
            (*env)->DeleteLocalRef(env, cbc);
        }
        if ((*env)->ExceptionCheck(env)) (*env)->ExceptionClear(env);
    }
    uint8_t *sxmp_buf = NULL;
    size_t sxmp_len = 0;
    AAssetManager *mgr = asset_mgr ? AAssetManager_fromJava(env, asset_mgr) : NULL;
    if (mgr) {
        char sx_err[256] = "";
        if (read_asset_all(mgr, "patches/sxsg_mods.bin", &sxmp_buf, &sxmp_len, sx_err, sizeof(sx_err)) != 0) {
            sxmp_buf = NULL;
            sxmp_len = 0;
        }
    }
    int rc = dm_nsp_extract_update(
        (int)base_fd,
        (int)update_fd,
        (const uint8_t *)keys_bytes,
        (size_t)keys_len,
        sxmp_buf,
        sxmp_len,
        out_dir,
        jni_progress_cb,
        &pctx,
        err,
        sizeof(err));
    free(sxmp_buf);
    if (rc >= 0 && mgr) {
        char dst[1024];
        snprintf(dst, sizeof(dst), "%s/shaders.dmsv", out_dir);
        if (sync_asset_if_changed(mgr, "shaders/shadow.dmsv", dst, "Shadow Generations: shaders", &pctx, err, sizeof(err)) != 0) {
            rc = -1;
        } else {
            snprintf(dst, sizeof(dst), "%s/program1/shaders.dmsv", out_dir);
            if (sync_asset_if_changed(mgr, "shaders/sonic.dmsv", dst, "Sonic Generations: shaders", &pctx, err, sizeof(err)) != 0) {
                rc = -1;
            }
        }
    }
    (*env)->ReleaseByteArrayElements(env, keys_arr, keys_bytes, JNI_ABORT);
    (*env)->ReleaseStringUTFChars(env, out_dir_j, out_dir);
    if (rc >= 0) {
        char ok[64];
        snprintf(ok, sizeof(ok), "OK:%d", rc);
        return (*env)->NewStringUTF(env, ok);
    }
    if (rc == -2) {
        return (*env)->NewStringUTF(env, "NEED_BASE");
    }
    return (*env)->NewStringUTF(env, err[0] ? err : "Update installation failed.");
}

__attribute__((visibility("default"))) JNIEXPORT jstring JNICALL
Java_org_nx2a_NspExtractor_nativeSyncShaders(
    JNIEnv *env,
    jclass cls,
    jobject asset_mgr,
    jstring out_dir_j) {
    (void)cls;
    char err[512] = "";
    if (!asset_mgr || !out_dir_j) {
        return (*env)->NewStringUTF(env, "Invalid shader sync arguments.");
    }
    AAssetManager *mgr = AAssetManager_fromJava(env, asset_mgr);
    const char *out_dir = (*env)->GetStringUTFChars(env, out_dir_j, NULL);
    if (!mgr || !out_dir) {
        if (out_dir) (*env)->ReleaseStringUTFChars(env, out_dir_j, out_dir);
        return (*env)->NewStringUTF(env, "Failed to access assets or destination directory.");
    }
    char dst[1024];
    int rc = 0;
    snprintf(dst, sizeof(dst), "%s/shaders.dmsv", out_dir);
    if (sync_asset_if_changed(mgr, "shaders/shadow.dmsv", dst, "Shadow Generations: shaders", NULL, err, sizeof(err)) != 0) {
        rc = -1;
    } else {
        snprintf(dst, sizeof(dst), "%s/program1/shaders.dmsv", out_dir);
        if (sync_asset_if_changed(mgr, "shaders/sonic.dmsv", dst, "Sonic Generations: shaders", NULL, err, sizeof(err)) != 0) {
            rc = -1;
        }
    }
    (*env)->ReleaseStringUTFChars(env, out_dir_j, out_dir);
    if (rc == 0) {
        return (*env)->NewStringUTF(env, "OK");
    }
    return (*env)->NewStringUTF(env, err[0] ? err : "Shader sync failed.");
}

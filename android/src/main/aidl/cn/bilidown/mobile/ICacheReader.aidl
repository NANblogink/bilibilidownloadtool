package cn.bilidown.mobile;
import android.os.ParcelFileDescriptor;

// Paths are relative to Bilibili's external offline-video folder.
interface ICacheReader {
    void destroy() = 16777114;
    String[] children(String relative) = 1;
    ParcelFileDescriptor openMedia(String relative) = 2;
}

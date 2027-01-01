package cn.bilidown.mobile;

import android.graphics.Bitmap;
import android.os.*;
import android.util.LruCache;
import android.widget.ImageView;
import java.io.IOException;
import java.lang.ref.WeakReference;
import java.util.*;
import java.util.concurrent.*;

/** A recycled cell may change its URL while an earlier request is in flight. */
final class PreviewImages {
    private final LruCache<String,Bitmap> cache=new LruCache<String,Bitmap>(12*1024*1024){
        @Override protected int sizeOf(String k,Bitmap b){return b.getAllocationByteCount();}
    };
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final ExecutorService pool=Executors.newFixedThreadPool(3);
    private final Map<String,List<WeakReference<ImageView>>> pending=new HashMap<>();
    void bind(ImageView view,String url,boolean large){
        view.setScaleType(ImageView.ScaleType.FIT_CENTER);
        view.setImageResource(R.drawable.ic_photo);
        view.setColorFilter(0xff91a5c4);
        String key=(large?"full:":"thumb:")+url;
        view.setTag(key);
        if(url==null||url.isEmpty()||"null".equals(url)||pool.isShutdown())return;
        Bitmap ready=cache.get(key);
        if(ready!=null){show(view,ready);return;}
        List<WeakReference<ImageView>> group=pending.get(key);
        if(group!=null){group.add(new WeakReference<>(view));return;}
        group=new ArrayList<>();group.add(new WeakReference<>(view));pending.put(key,group);
        pool.execute(()->{
            Bitmap b=null;
            try{b=BiliApi.cover(url,large?1440:256);}catch(IOException|RuntimeException ignored){}
            final Bitmap image=b;
            ui.post(()->{
                List<WeakReference<ImageView>> targets=pending.remove(key);
                if(targets==null||image==null)return;
                cache.put(key,image);
                for(WeakReference<ImageView> ref:targets){
                    ImageView target=ref.get();
                    if(target!=null&&key.equals(target.getTag()))show(target,image);
                }
            });
        });
    }
    private static void show(ImageView view,Bitmap b){
        view.clearColorFilter();view.setImageBitmap(b);
    }
    void close(){
        pool.shutdownNow();ui.removeCallbacksAndMessages(null);pending.clear();cache.evictAll();
    }
}
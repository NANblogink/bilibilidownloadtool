package cn.bilidown.mobile;

import android.content.*;
import android.net.Uri;
import android.os.*;
import java.io.InputStream;
import java.util.concurrent.*;
import rikka.shizuku.Shizuku;

/** Called on a worker thread. Each scan borrows a connection; file descriptors outlive the lease. */
final class CacheAccess implements AutoCloseable {
    static final String SCHEME="bili-offline";
    private static final Handler main=new Handler(Looper.getMainLooper());
    private static Binding binding;
    private static int leases;
    private static final class Binding implements ServiceConnection {
        final Shizuku.UserServiceArgs args;
        final CompletableFuture<ICacheReader> ready=new CompletableFuture<>();
        Binding(Context context){
            args=new Shizuku.UserServiceArgs(new ComponentName(context,CacheReaderService.class))
                    .daemon(false).processNameSuffix("offline_reader").version(11);
        }
        @Override public void onServiceConnected(ComponentName name,IBinder service){
            if(service!=null&&service.pingBinder())ready.complete(ICacheReader.Stub.asInterface(service));
            else onServiceDisconnected(name);
        }
        @Override public void onServiceDisconnected(ComponentName name){
            ready.completeExceptionally(new IllegalStateException());
            synchronized(CacheAccess.class){if(binding==this)binding=null;}
        }
    }
    private static synchronized void release(){
        if(leases!=0||binding==null)return;
        Binding previous=binding;
        binding=null;
        try{Shizuku.unbindUserService(previous.args,previous,true);}catch(RuntimeException ignored){}
    }
    private static final Runnable idle=CacheAccess::release;
    private static synchronized Binding acquire(Context ctx)throws BiliApi.Problem{
        if(!granted())throw new BiliApi.Problem("Shizuku 未连接或授权已失效，请重新授权");
        if(binding==null){
            Binding b=new Binding(ctx);
            try{Shizuku.bindUserService(b.args,b);}
            catch(RuntimeException ex){throw new BiliApi.Problem("缓存服务无法启动，请检查 Shizuku 授权");}
            binding=b;
        }
        main.removeCallbacks(idle);leases++;
        return binding;
    }
    static boolean granted(){
        try{return Shizuku.pingBinder()&&Shizuku.getVersion()>=13&&Shizuku.checkSelfPermission()==0;}
        catch(RuntimeException e){return false;}
    }
    private boolean closed;
    final ICacheReader reader;
    CacheAccess(Context ctx)throws BiliApi.Problem{
        Binding b=acquire(ctx);
        try{
            reader=b.ready.get(10,TimeUnit.SECONDS);
            if(!reader.asBinder().pingBinder())throw new IllegalStateException();
        }catch(Exception e){
            close();
            if(e instanceof InterruptedException)Thread.currentThread().interrupt();
            throw new BiliApi.Problem("缓存服务连接失败，请确认 Shizuku 正在运行后重试");
        }
    }
    @Override public void close(){
        synchronized(CacheAccess.class){
            if(!closed){
                closed=true;
                if(--leases==0)main.postDelayed(idle,12000);
            }
        }
    }
    static InputStream input(ICacheReader reader,String id)throws BiliApi.Problem{
        try{
            ParcelFileDescriptor fd=reader.openMedia(id);
            if(fd!=null)return new ParcelFileDescriptor.AutoCloseInputStream(fd);
        }catch(RemoteException|RuntimeException ignored){}
        throw new BiliApi.Problem("无法读取缓存文件，请确认文件仍在且 Shizuku 授权有效");
    }
    static InputStream open(Context ctx,Uri source)throws Exception{
        if("content".equals(source.getScheme()))return ctx.getContentResolver().openInputStream(source);
        if(!SCHEME.equals(source.getScheme())||!"download".equals(source.getAuthority())||
                source.getPath()==null||!source.getPath().startsWith("/"))throw new BiliApi.Problem("请选择本地文件");
        try(CacheAccess access=new CacheAccess(ctx)){
            return input(access.reader,source.getPath().substring(1));
        }
    }
}

package cn.bilidown.mobile;

import android.app.*;
import android.content.*;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import org.json.*;
import java.io.*;
import java.util.Locale;

public final class DownloadService extends Service {
    static final String CHANNEL="save";
    static final int ID=101;
    static volatile DownloadService active;
    static volatile String lastError="";
    volatile String title="", detail="正在连接";
    volatile int percent=-1;
    volatile Transfer transfer=new Transfer();
    volatile boolean paused,finishRecording;
    volatile String mode="";
    volatile int revision;
    volatile long ffSession;
    volatile JSONObject current;
    final java.util.concurrent.ConcurrentLinkedQueue<JSONObject> pending=new java.util.concurrent.ConcurrentLinkedQueue<>();
    static final java.util.concurrent.ConcurrentLinkedQueue<JSONObject> failed=new java.util.concurrent.ConcurrentLinkedQueue<>();
    static final String[] TYPES={"视频","音频","无声视频","封面","弹幕 XML","弹幕 ASS","弹幕 JSON","弹幕 SRT","字幕 SRT","字幕 JSON"};
    static final String[] KEYS={"video","audio","silent","cover","xml","ass","json","srt","sub","subjson"};
    private long lastNotice;
    long started;
    static final String RECOVER="unfinished_jobs";
    static JSONArray restorable(Context ctx){
        try{return new JSONArray(ctx.getSharedPreferences("local",0).getString(RECOVER,"[]"));}
        catch(Exception e){return new JSONArray();}
    }
    // Never persist signed URLs, cookies or temporary content grants.
    static JSONObject recoverable(JSONObject job) {
        if(job==null || job.has("url") || job.has("uri") || job.has("chunks") || job.has("other"))return null;
        String type=job.optString("mode");
        if(type.equals("selected")||type.equals("record")||type.equals("emoji")||type.equals("replay")||type.equals("local"))return null;
        if(job.has("file")&&!job.has("cid"))return null;
        if(type.equals("resolve")&&job.optString("link").contains("?")&&!job.optString("link").matches("[A-Za-z0-9]+[?]p=[0-9]+"))return null;
        JSONObject o=new JSONObject();
        try{
            for(String k:new String[]{"mode","title","link","target","bv","cid","qn","author","kind","ep","lang","quality","sid","part","series"}){
                if(job.has(k))o.put(k,job.get(k));
            }
            if(job.has("pic"))o.put("pic",job.optString("pic").split("[?]",2)[0]);
            return o;
        }catch(Exception e){return null;}
    }
    void snapshot(){
        JSONArray jobs=new JSONArray();
        JSONObject first=recoverable(current);
        if(first!=null)jobs.put(first);
        for(JSONObject j:pending){JSONObject safe=recoverable(j);if(safe!=null)jobs.put(safe);}
        getSharedPreferences("local",0).edit().putString(RECOVER,jobs.toString()).apply();
    }
    private static String key(JSONObject j) {
        if(j==null)return "";
        StringBuilder b=new StringBuilder();
        for(String k:new String[]{"mode","target","link","bv","cid","ep","qn","lang","room","sid","title","quality","action","uri","other","format","pic","chunks","fileName"})
            b.append(j.optString(k)).append('|');
        return b.toString();
    }
    private void addJobs(JSONArray jobs)throws Exception{
        java.util.HashSet<String> seen=new java.util.HashSet<>();
        seen.add(key(current));
        for(JSONObject j:pending)seen.add(key(j));
        int duplicate=0;
        for(int k=0;k<jobs.length();k++){
            JSONObject j=jobs.getJSONObject(k);
            if(seen.add(key(j)))pending.add(j);else duplicate++;
        }
        if(duplicate>0)android.widget.Toast.makeText(this,"已跳过 "+duplicate+" 个重复任务",android.widget.Toast.LENGTH_SHORT).show();
    }
    void stopRecording(){
        finishRecording=true;
        final HttpURLConnectionCloser closer=new HttpURLConnectionCloser(transfer.current);
        new Thread(closer).start();
    }
    private static class HttpURLConnectionCloser implements Runnable{
        private final java.net.HttpURLConnection c;
        HttpURLConnectionCloser(java.net.HttpURLConnection c){this.c=c;}
        public void run(){if(c!=null)c.disconnect();}
    }
    static final String FOLDER="Download/BiliDown";
    @Override public IBinder onBind(Intent i) { return null; }
    private Notification notice() {
        Intent open=new Intent(this, MainActivity.class).putExtra("showDownloads",true);
        PendingIntent pi=PendingIntent.getActivity(this,0,open,PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
        return new Notification.Builder(this,CHANNEL)
                .setSmallIcon(R.drawable.ic_download).setContentTitle(title).setContentText(detail)
                .setContentIntent(pi).setOngoing(true).setOnlyAlertOnce(true)
                .setProgress(100,Math.max(0,percent),percent<0).build();
    }
    @Override public int onStartCommand(Intent i,int flags,int id) {
        if(i==null){stopSelf();return START_NOT_STICKY;}
        try {
            if(i.hasExtra("jobs")){
                JSONArray jobs=new JSONArray(i.getStringExtra("jobs"));
                addJobs(jobs);
            } else if(i.hasExtra("file")) {
                pending.add(new JSONObject().put("mode","video").put("bv",i.getStringExtra("bv"))
                        .put("title",i.getStringExtra("title")).put("file",new JSONObject(i.getStringExtra("file"))));
            }
        } catch(Exception ex){lastError="无法读取下载任务";}
        revision++;
        if(active==null) {
            active=this;
            title="准备下载";
            NotificationManager manager=getSystemService(NotificationManager.class);
            manager.createNotificationChannel(new NotificationChannel(CHANNEL,"视频下载",NotificationManager.IMPORTANCE_LOW));
            startForeground(ID,notice());
            next();
        }else snapshot();
        return START_NOT_STICKY;
    }
    private void next() {
        current=pending.poll();
        snapshot();
        started=SystemClock.elapsedRealtime();
        revision++;
        if(current==null) {
            stopForeground(STOP_FOREGROUND_REMOVE);
            active=null;stopSelf();return;
        }
        title=current.optString("title","视频");
        mode=current.optString("mode","video");
        percent=-1;detail="准备中";lastError="";paused=false;finishRecording=false;
        transfer=new Transfer();
        getSystemService(NotificationManager.class).notify(ID,notice());
        new Thread(()->save(current),"MediaJob").start();
    }
    void cancel() {
        Transfer t=transfer;
        t.cancelled=true;
        paused=false;
        detail="正在取消";
        if(ffSession!=0)com.arthenica.ffmpegkit.FFmpegKit.cancel(ffSession);
        new Thread(()->{
            java.net.HttpURLConnection c=t.current;
            if(c!=null)c.disconnect();
        }).start();
    }
    void checkpoint() throws InterruptedIOException {
        while(paused&&!transfer.cancelled) SystemClock.sleep(150);
        if(transfer.cancelled)throw new InterruptedIOException();
    }
    void progress(long n,long total) {
        while(paused&&!transfer.cancelled) SystemClock.sleep(150);
        percent=total>0?(int)(n*100/total):-1;
        detail=total>0 ? String.format(Locale.ROOT,"%d%%   ·   %.1f / %.1f MB",percent,n/1048576d,total/1048576d)
                : String.format(Locale.ROOT,"已接收 %.1f MB",n/1048576d);
        long now=SystemClock.elapsedRealtime();
        if(now-lastNotice>800) {
            lastNotice=now;
            getSystemService(NotificationManager.class).notify(ID,notice());
        }
    }
    static String safe(String name) {
        name=name.replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]","_").trim().replaceFirst("^\\.+","");
        return name.isEmpty()?"BiliDown":name.substring(0,Math.min(name.length(),66));
    }
    private void save(JSONObject item) {
        ContentResolver resolver=getContentResolver();
        Uri pendingFile=null;
        File dir=new File(getCacheDir(),"current");
        dir.mkdirs();
        try {
            SaveFolder destination=new SaveFolder(this);
            File made=MediaJob.run(this,dir,item);
            checkpoint();
            if(!made.isFile()||made.length()==0)throw new BiliApi.Problem("没有可保存的内容");
            String ext=made.getName().substring(made.getName().lastIndexOf('.')+1);
            String mime=android.webkit.MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
            if(mime==null)mime=ext.equals("m4a")?"audio/mp4":"application/octet-stream";
            String name=safe(title)+"."+ext;

            if(getSharedPreferences("local",0).getBoolean("byUploader",false)&&!item.optString("author").isEmpty())
                destination.append(item.optString("author"));
            if(getSharedPreferences("local",0).getBoolean("seriesFolder",false)&&!item.optString("series").isEmpty())destination.append(item.optString("series"));
            String folder=destination.path;
            ContentValues meta=new ContentValues();
            if(destination.custom())pendingFile=destination.newFile(mime,name);
            else{
                meta.put(MediaStore.Downloads.DISPLAY_NAME,name);
                meta.put(MediaStore.Downloads.MIME_TYPE,mime);
                meta.put(MediaStore.Downloads.RELATIVE_PATH,folder);
                meta.put(MediaStore.Downloads.IS_PENDING,1);
                pendingFile=resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI,meta);
            }
            if(pendingFile==null)throw new IOException("无法创建文件");
            detail="正在保存";
            try(OutputStream out=resolver.openOutputStream(pendingFile,"w");InputStream in=new FileInputStream(made)){
                byte[] buf=new byte[262144];
                for(int n;(n=in.read(buf))!=-1;){checkpoint();out.write(buf,0,n);}
            }
            checkpoint();
            if(destination.custom())name=destination.actualName(pendingFile,name);
            else{
                meta.clear();meta.put(MediaStore.Downloads.IS_PENDING,0);
                if(resolver.update(pendingFile,meta,null,null)!=1)throw new IOException("无法保存文件");
            }
            Uri saved=pendingFile;pendingFile=null;
            History.record(this,"downloads",new JSONObject().put("title",name).put("mime",mime)
                    .put("uri",saved.toString()).put("folder",folder).put("size",made.length()).put("date",System.currentTimeMillis())
                    .put("duration",SystemClock.elapsedRealtime()-started).put("mode",mode).put("bv",item.optString("bv"))
                    .put("retry",recoverable(item)));
            if(pending.isEmpty() && getSharedPreferences("local",0).getBoolean("notifyDone",true)) {
                try {
                    PendingIntent open=PendingIntent.getActivity(this,1,new Intent(this,MainActivity.class).putExtra("showDownloads",true),
                            PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
                    getSystemService(NotificationManager.class).notify(102,new Notification.Builder(this,CHANNEL)
                        .setContentTitle("已保存到 "+folder).setContentText(name).setAutoCancel(true).setContentIntent(open)
                        .setSmallIcon(R.drawable.ic_download).build());
                }catch(RuntimeException ignored){}
            }
        } catch(Exception | LinkageError ex) {
            String error=ex.getMessage();
            lastError=transfer.cancelled?"下载已取消":
                ex instanceof LinkageError ? "当前设备无法加载音视频组件" :
                ex instanceof IOException && error!=null && error.matches("^[一-龥].*")?error:"任务失败，请检查网络、账号权限和可用空间";
            if(!transfer.cancelled){
                item.remove("file");
                try{item.put("reason",lastError);}catch(JSONException ignored){}
                failed.add(item);
                while(failed.size()>100)failed.poll();
                Diagnostics.add(this,mode+" · "+lastError);
            }
        } finally {
            if(pendingFile!=null)try{
                if(android.provider.DocumentsContract.isTreeUri(pendingFile))
                    android.provider.DocumentsContract.deleteDocument(resolver,pendingFile);
                else resolver.delete(pendingFile,null,null);
            }catch(Exception ignored){}
            File[] files=dir.listFiles();
            if(files!=null)for(File f:files)f.delete();
            new Handler(Looper.getMainLooper()).post(()->{if(active==this)next();});
        }
    }
    @Override public void onDestroy() {
        if(active==this){cancel();active=null;}
        super.onDestroy();
    }
}

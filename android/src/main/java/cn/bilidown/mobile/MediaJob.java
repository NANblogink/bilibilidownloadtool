package cn.bilidown.mobile;

import android.os.*;
import android.net.Uri;
import org.json.*;
import java.io.*;
import java.util.*;
import java.net.*;
import java.util.concurrent.CountDownLatch;
import com.arthenica.ffmpegkit.*;

final class MediaJob {
    static File run(DownloadService s,File dir,JSONObject job)throws Exception{
        String mode=job.getString("mode");
        if(mode.equals("resolve")){
            VideoLink v=VideoLink.parse(job.getString("link"));
            v=BiliApi.resolve(v);
            JSONObject info=BiliApi.view(v);
            int part=info.optInt("selected",v.page-1);
            job=Catalog.job(info,part,job.optInt("qn",64),job.optString("target","video"));
            for(String key:new String[]{"author","series","bv","pic"})s.current.put(key,job.optString(key));
            s.mode=mode=job.getString("mode");
            s.title=job.getString("title");
        }
        String ref=BiliApi.SITE+"video/"+job.optString("bv")+"/";
        switch(mode) {
            case "selected":{
                String n=job.getString("fileName"),fmt=job.getString("format");
                if(!n.matches("comment-[0-9]+[.]json")||!fmt.matches("xml|json|ass|srt"))throw new IOException("临时文件不可用");
                File f=new File(s.getCacheDir(),n);
                String source=new String(java.nio.file.Files.readAllBytes(f.toPath()),"UTF-8");
                return write(dir,fmt,Captions.convert(source,fmt).getBytes("UTF-8"));
            }
            case "cover":case "emoji":{
                URL url=BiliApi.asset(job.getString("pic"),true);
                byte[] data=BiliApi.get(url,BiliApi.SITE,16<<20);
                android.graphics.BitmapFactory.Options opt=new android.graphics.BitmapFactory.Options();
                opt.inJustDecodeBounds=true;
                android.graphics.BitmapFactory.decodeByteArray(data,0,data.length,opt);
                if(opt.outWidth<=0)throw new BiliApi.Problem("图片不可用");
                String ext="image/png".equals(opt.outMimeType)?"png":"image/webp".equals(opt.outMimeType)?"webp":"image/gif".equals(opt.outMimeType)?"gif":"jpg";
                return write(dir,ext,data);
            }
            case "xml":case "ass":case "srt":case "json":case "sub":case "subjson":{
                String ext=mode.equals("sub")?"srt":mode.equals("subjson")?"json":mode;
                return write(dir,ext,Captions.export(job,mode).getBytes("UTF-8"));
            }
            case "lyrics":{
                String sid=job.getString("sid");
                JSONObject obj=new JSONObject(new String(BiliApi.get(new URL("https://www.bilibili.com/audio/music-service-c/web/song/lyric?sid="+sid),BiliApi.SITE,1048576),"UTF-8"));
                if(obj.optInt("code")!=0||obj.isNull("data")||obj.optString("data").isEmpty())throw new BiliApi.Problem("当前歌曲没有可用歌词");
                return write(dir,"lrc",obj.optString("data").getBytes("UTF-8"));
            }
            case "local":return local(s,dir,job);
            case "record":return record(s,dir,job.getLong("room"));
            case "replay":case "song":return capture(s,dir,job);
            case "video":
                JSONObject single=job.optJSONObject("file");
                if(single==null) {
                    try {
                        JSONObject d= BiliApi.direct(job);
                        if(d.optInt("quality")>=job.optInt("qn",64))single=d.getJSONArray("durl").getJSONObject(0);
                    }catch(Exception e){if(job.optLong("cid",0)==0)throw e;}
                }
                if(single!=null)return stream(s,new File(dir,"full.mp4"),single,ref);
                break;
            case "audio":case "silent":case "merge":break;
            default:throw new BiliApi.Problem("无法识别任务类型");
        }
        JSONObject dash=Catalog.dash(job);
        File video=new File(dir,"video.mp4"),audio=new File(dir,"audio.m4a");
        if(!mode.equals("audio")){
            JSONObject v=Catalog.best(dash.getJSONArray("video"),job.optInt("qn",64),
                    s.getSharedPreferences("local",0).getString("codec","avc"),false);
            s.title=job.getString("title")+" · "+BiliApi.quality(v.optInt("id"));
            stream(s,video,v,ref);
            if(mode.equals("silent"))return video;
        }
        s.checkpoint();
        JSONObject a=Catalog.best(dash.getJSONArray("audio"),0,"",true);
        stream(s,audio,a,ref);
        if(mode.equals("audio"))return audio;
        return mux(s,dir,video,audio);
    }
    private static File write(File dir,String ext,byte[] bytes)throws Exception{
        File out=new File(dir,"output."+ext);
        try(FileOutputStream f=new FileOutputStream(out)){f.write(bytes);}
        return out;
    }
    private static File stream(DownloadService s,File file,JSONObject data,String ref)throws Exception{
        String main=data.optString("url",data.optString("baseUrl",data.optString("base_url")));
        JSONArray alt=data.optJSONArray("backup_url");
        final JSONArray backups=alt==null?data.optJSONArray("backupUrl"):alt;
        Transfer.Source source=(attempt,range,tag,watch)->{
                String src=attempt==0||backups==null ? main:backups.optString(attempt-1,main);
                return HttpGet.request(BiliApi.asset(src,false),u->BiliApi.open(u,ref),range,tag,watch);
        };
        int count=s.getSharedPreferences("local",0).getInt("threads",1);
        long size=data.optLong("size",-1);
        if(s.transfer.ranges(source,file,size,count,s::progress))return file;
        try(OutputStream out=new FileOutputStream(file)){
            s.transfer.copy(source,out,size,s::progress);
        }
        return file;
    }
    private static File mux(DownloadService s,File d,File v,File a)throws Exception{
        return ff(s,new File(d,"final.mp4"),"-i",v.getPath(),"-i",a.getPath(),"-map","0:v:0","-map","1:a:0","-c","copy","-movflags","+faststart");
    }
    private static File ff(DownloadService s,File out,String... cmd)throws Exception{
        s.checkpoint();
        s.percent=-1;s.detail="正在处理音视频";
        ArrayList<String> args=new ArrayList<>(Arrays.asList("-v","error","-nostdin","-y","-protocol_whitelist","file,pipe"));
        args.addAll(Arrays.asList(cmd));args.add(out.getPath());
        CountDownLatch done=new CountDownLatch(1);
        FFmpegSession run=FFmpegKit.executeWithArgumentsAsync(args.toArray(new String[0]),session->done.countDown(),
                log->{},stats->s.detail=String.format(Locale.ROOT,"已处理 %.1f 秒",stats.getTime()/1000d));
        s.ffSession=run.getSessionId();
        if(s.transfer.cancelled)FFmpegKit.cancel(s.ffSession);
        try{done.await();}finally{s.ffSession=0;}
        s.checkpoint();
        if(!ReturnCode.isSuccess(run.getReturnCode()))throw new BiliApi.Problem("合并或转换失败，当前格式可能不支持所选编码");
        return out;
    }
    private static File readInput(DownloadService s,File d,String name,String uri)throws Exception {
        Uri source=Uri.parse(uri);
        File input=new File(d,name);
        try(InputStream in=CacheAccess.open(s,source);OutputStream out=new FileOutputStream(input)){
            copy(s,in,out);
        }
        return input;
    }
    private static File local(DownloadService s,File d,JSONObject job)throws Exception{
        if("concat".equals(job.optString("action"))){
            JSONArray chunks=job.getJSONArray("chunks");
            List<File> videos=new ArrayList<>();
            for(int i=0;i<chunks.length();i++){
                s.checkpoint();
                videos.add(readInput(s,d,"piece"+i+".bin",chunks.getString(i)));
            }
            if(videos.isEmpty())throw new BiliApi.Problem("没有找到本地视频");
            return join(s,d,videos);
        }
        File v=readInput(s,d,"original",job.getString("uri"));
        String action=job.getString("action");
        if(action.equals("comments")){
            if(v.length()>16*1024*1024)throw new BiliApi.Problem("请选择 16 MB 以内的弹幕文件");
            String raw=new String(java.nio.file.Files.readAllBytes(v.toPath()),"UTF-8");
            String fmt=job.getString("format");
            return write(d,fmt,Captions.convert(raw,fmt).getBytes("UTF-8"));
        }
        if(action.equals("mux"))return mux(s,d,v,readInput(s,d,"sound",job.getString("other")));
        if(action.equals("embed")){
            File sub=readInput(s,d,"captions.srt",job.getString("other"));
            return ff(s,new File(d,"video.mp4"),"-i",v.getPath(),"-i",sub.getPath(),"-map","0:v:0","-map","0:a?","-map","1:s:0","-c","copy","-c:s","mov_text");
        }
        if(action.equals("thumb"))return ff(s,new File(d,"frame.jpg"),"-i",v.getPath(),"-frames:v","1","-update","1","-q:v","2");
        String ext=job.optString("format","mp4");
        if(action.equals("encode")&&!"mpeg4".equals(job.optString("encoder","mpeg4"))){
            File stream=AndroidEncoder.run(s,d,v,job);
            return ff(s,new File(d,"video.mp4"),"-i",stream.getPath(),"-i",v.getPath(),"-map","0:v:0","-map","1:a:0?",
                    "-c:v","copy","-c:a","aac","-b:a",job.optString("audioRate","192k"),"-movflags","+faststart");
        }
        List<String> args=new ArrayList<>(Arrays.asList("-i",v.getPath()));
        if(action.equals("extract")){
            Collections.addAll(args,"-vn","-c:a",ext.equals("wav")?"pcm_s16le":ext.equals("flac")?"flac":ext.equals("ac3")?"ac3":"aac");
            if(ext.equals("m4a")||ext.equals("ac3"))Collections.addAll(args,"-b:a",job.optString("bitrate","192k"));
            if(job.has("sampleRate"))Collections.addAll(args,"-ar",job.getString("sampleRate"));
            if(job.has("channels"))Collections.addAll(args,"-ac",job.getString("channels"));
        }else if(action.equals("encode")){
            String width=job.optString("width","1280");
            Collections.addAll(args,"-vf","scale='min(iw,"+width+")':-2","-c:v","mpeg4","-b:v",job.optString("bitrate","2500k"),
                    "-r",job.optString("fps","30"),"-c:a","aac");
        }else Collections.addAll(args,"-c","copy");
        Collections.addAll(args,"-metadata","title="+job.optString("title"));
        for(String tag:new String[]{"artist","comment"})if(job.has(tag))Collections.addAll(args,"-metadata",tag+"="+job.getString(tag));
        return ff(s,new File(d,"result."+ext),args.toArray(new String[0]));
    }
    private static void copy(DownloadService s,InputStream in,OutputStream out)throws IOException{
        byte[] buf=new byte[65536];long count=0;
        for(int n;(n=in.read(buf))!=-1;){
            s.checkpoint();out.write(buf,0,n);count+=n;s.progress(count,-1);
        }
    }
    private static File join(DownloadService s,File d,List<File> files)throws Exception{
        File out=new File(d,"joined.mp4");
        if(files.size()==1)return ff(s,out,"-i",files.get(0).getPath(),"-c","copy","-movflags","+faststart");
        File script=new File(d,"parts.txt");
        try(PrintWriter w=new PrintWriter(script,"UTF-8")){
            for(File f:files){
                if(!f.getName().matches("piece[0-9]+\\.bin"))throw new IOException();
                w.println("file "+f.getName());
            }
        }
        return ff(s,out,"-f","concat","-safe","1","-i",script.getPath(),"-c","copy","-movflags","+faststart");
    }
    private static File record(DownloadService s,File dir,long room)throws Exception{
        List<File> parts=new ArrayList<>();
        int failures=0;
        long written=0;
        while(!s.finishRecording){
            s.checkpoint();
            File chunk=new File(dir,"piece"+parts.size()+".bin");
            HttpURLConnection c=null;
            try{
                if(!parts.isEmpty() && Catalog.room(String.valueOf(room)).optInt("live_status")!=1)break;
                JSONObject data=Catalog.live("room/v1/Room/playUrl?platform=web&quality=4&qn=10000&cid="+room);
                JSONArray urls=data.getJSONArray("durl");
                String src=urls.getJSONObject(failures%urls.length()).getString("url");
                HttpGet response=HttpGet.request(BiliApi.asset(src,false),u->BiliApi.open(u,"https://live.bilibili.com/"),
                        null,null,active->{s.transfer.current=active;s.checkpoint();});
                c=response.connection;
                if(response.status!=200)throw new IOException("直播连接失败");
                try(InputStream in=new BufferedInputStream(c.getInputStream());OutputStream out=new FileOutputStream(chunk)){
                    in.mark(12);byte[] head=new byte[12];new DataInputStream(in).readFully(head);in.reset();
                    boolean flv=head[0]=='F'&&head[1]=='L'&&head[2]=='V';
                    if(!flv)throw new BiliApi.Problem("当前直播线路未提供 FLV 直流");
                    byte[] buf=new byte[65536];
                    for(int n;!s.finishRecording && (n=in.read(buf))!=-1;){
                        s.checkpoint();out.write(buf,0,n);written+=n;s.progress(written,-1);
                    }
                }
            }catch(Exception error){
                s.checkpoint();
                if(s.finishRecording && parts.isEmpty() && chunk.length()<1024)throw new BiliApi.Problem("录制时长不足");
            }finally{
                s.transfer.current=null;
                if(c!=null)c.disconnect();
            }
            if(chunk.length()>=1024){
                parts.add(chunk);
                if(chunk.length()>512*1024)failures=0;
            }else chunk.delete();
            if(s.finishRecording)break;
            if(++failures>4){
                if(parts.isEmpty())throw new BiliApi.Problem("直播流不可用，已停止重连");
                Diagnostics.add(s,"直播重连失败，正在保存已录制的部分");break;
            }
            s.detail="连接中断，正在刷新直播地址 · "+failures+"/4";
            for(int i=0;i<10*failures&&!s.finishRecording;i++){s.checkpoint();SystemClock.sleep(150);}
        }
        if(parts.isEmpty())throw new BiliApi.Problem("录制时长不足");
        return join(s,dir,parts);
    }
    private static File capture(DownloadService s,File d,JSONObject job)throws Exception{
        boolean song=s.mode.equals("song");
        String src;
        if(song){
            src=Catalog.track(job.getString("sid"),job.optInt("quality",2)).getJSONArray("cdns").getString(0);
        }else src=job.getString("url");
        File source=new File(d,"input");
        try(HttpGet response=HttpGet.request(BiliApi.asset(src,false),
                u->BiliApi.open(u,song?BiliApi.SITE:"https://live.bilibili.com/"),
                null,null,active->{s.transfer.current=active;s.checkpoint();})){
            HttpURLConnection c=response.connection;
            if(response.status!=200)throw new BiliApi.Problem("资源暂不可用，请检查登录状态或重新解析");
            try(InputStream in=c.getInputStream();OutputStream out=new FileOutputStream(source)){
                copy(s,in,out);
            }
            if(c.getContentLengthLong()>0 && c.getContentLengthLong()!=source.length())throw new IOException("下载中断");
        } finally {s.transfer.current=null;}
        if(song)return ff(s,new File(d,"song.m4a"),"-i",source.getPath(),"-vn","-c:a","aac","-b:a","192k");
        return ff(s,new File(d,"live.mp4"),"-i",source.getPath(),"-c","copy","-movflags","+faststart");
    }
}

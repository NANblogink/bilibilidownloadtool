package cn.bilidown.mobile;

import android.content.ContentResolver;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import org.json.*;
import java.io.*;
import java.util.*;

final class OfflineLibrary {
    static final class Entry {
        final String title,description;
        final JSONObject media,comments;
        Entry(String title,String description,JSONObject media,JSONObject comments) {
            this.title=title;this.description=description;this.media=media;this.comments=comments;
        }
    }
    private static final class Child {
        final Uri uri;
        final String id,name;
        final boolean directory;
        Child(String parent,String item){
            directory=item.endsWith("/");
            name=directory?item.substring(0,item.length()-1):item;
            id=parent.isEmpty()?name:parent+"/"+name;
            uri=new Uri.Builder().scheme(CacheAccess.SCHEME).authority("download").path("/"+id).build();
        }
        Child(Uri tree,Cursor row){
            id=row.getString(0);name=row.getString(1);
            directory=Document.MIME_TYPE_DIR.equals(row.getString(2));
            uri=DocumentsContract.buildDocumentUriUsingTree(tree,id);
        }
    }
    private final ContentResolver resolver;
    private final Uri tree;
    private final ICacheReader reader;
    private final Set<String> visited=new HashSet<>();
    final List<Entry> entries=new ArrayList<>();
    int skipped;
    boolean mediaOnly;
    OfflineLibrary(ContentResolver resolver,Uri tree){this.resolver=resolver;this.tree=tree;reader=null;}
    OfflineLibrary(ICacheReader reader){this.reader=reader;resolver=null;tree=null;}
    OfflineLibrary scanBili()throws Exception{
        try{visit("",0,"");}
        catch(BiliApi.Problem e){throw e;}
        catch(Exception e){throw new BiliApi.Problem("无法读取 B 站缓存，请检查存储位置与授权");}
        return this;
    }
    // Avoid traversing the entire shared media collection when the user meant app data.
    static boolean isAndroidRoot(Uri tree){
        if(!"com.android.externalstorage.documents".equals(tree.getAuthority())||
                !DocumentsContract.isTreeUri(tree))return false;
        String id=DocumentsContract.getTreeDocumentId(tree);
        String folder=id.substring(id.indexOf(':')+1).replaceAll("^/+|/+$","");
        return "Android".equalsIgnoreCase(folder)||"Android/media".equalsIgnoreCase(folder);
    }
    OfflineLibrary scan()throws Exception{
        if(!DocumentsContract.isTreeUri(tree))throw new BiliApi.Problem("请选择缓存所在文件夹");
        String root=DocumentsContract.getTreeDocumentId(tree);
        visit(root,0,"");
        return this;
    }
    private Map<String,Child> list(String id)throws IOException{
        Map<String,Child> files=new TreeMap<>(String.CASE_INSENSITIVE_ORDER);
        if(reader!=null){
            try{
                String[] items=reader.children(id);
                if(items==null){
                    if(id.isEmpty())throw new BiliApi.Problem("无法读取标准版缓存目录。请确认已有离线视频、使用内部存储，或改用文件夹导入。");
                    skipped++;return files;
                }
                for(String item:items){
                    Child f=new Child(id,item);
                    files.put(f.name,f);
                }
                return files;
            }catch(android.os.RemoteException|SecurityException e){
                throw new BiliApi.Problem("缓存服务已断开或当前系统不允许读取，请使用普通导入");
            }
        }
        Uri children=DocumentsContract.buildChildDocumentsUriUsingTree(tree,id);
        try(Cursor c=resolver.query(children,new String[]{Document.COLUMN_DOCUMENT_ID,
                Document.COLUMN_DISPLAY_NAME,Document.COLUMN_MIME_TYPE},null,null,null)){
            if(c==null)throw new IOException("无法读取目录");
            while(c.moveToNext()){
                if(c.isNull(0)||c.isNull(1))continue;
                Child f=new Child(tree,c);files.put(f.name,f);
                if(files.size()>5000)throw new BiliApi.Problem("文件太多，请选择较小的子目录");
            }
        }
        return files;
    }
    private void visit(String id,int depth,String relative)throws Exception{
        if(Thread.currentThread().isInterrupted())throw new InterruptedIOException();
        if(depth>5||!visited.add(id))return;
        if(visited.size()>3000)throw new BiliApi.Problem("目录过大，请选择单个视频或合集目录");
        Map<String,Child> files=list(id);
        if(files.containsKey("video.m4s")||files.containsKey("audio.m4s"))mediaOnly=true;
        Child entry=files.get("entry.json");
        if(entry!=null && !entry.directory) {
            try {readEntry(entry,files);}catch(IOException|JSONException|SecurityException bad){skipped++;}
            return;
        }
        // An exported quality directory may contain just the two tracks, without entry.json.
        // A present metadata record always wins, including its incomplete/invalid status.
        Child video=files.get("video.m4s"),audio=files.get("audio.m4s");
        if(video!=null&&!video.directory&&audio!=null&&!audio.directory){
            String name=relative.isEmpty()?"缓存合并_"+System.currentTimeMillis():relative;
            JSONObject job=new JSONObject().put("title",name).put("mode","local").put("action","mux")
                    .put("uri",video.uri.toString()).put("other",audio.uri.toString());
            entries.add(new Entry(name,"音视频合并 · 无 entry.json",job,null));
        }
        for(Child f:files.values())if(f.directory)
            visit(f.id,depth+1,relative.isEmpty()?f.name:relative+" - "+f.name);
    }
    private JSONObject metadata(Child entry)throws Exception{
        try(InputStream in=reader==null?resolver.openInputStream(entry.uri):CacheAccess.input(reader,entry.id);ByteArrayOutputStream buf=new ByteArrayOutputStream()){
            if(in==null)throw new IOException();
            byte[] b=new byte[8192];
            for(int n;(n=in.read(b))!=-1;){
                if(buf.size()+n>1024*1024)throw new IOException();
                buf.write(b,0,n);
            }
            return new JSONObject(buf.toString("UTF-8"));
        }
    }
    private void readEntry(Child entry,Map<String,Child> parent)throws Exception{
        JSONObject j=metadata(entry);
        if(j.has("is_completed")&&!j.optBoolean("is_completed",j.optInt("is_completed")==1)){skipped++;return;}
        String name=j.optString("title","本地视频");
        JSONObject part=j.optJSONObject("page_data"),ep=j.optJSONObject("ep");
        if(part!=null){
            String p=part.optString("part");
            if(!p.isEmpty()&&!name.equals(p))name+=" - P"+part.optInt("page",1)+" "+p;
        }else if(ep!=null)name+=" - "+ep.optString("index")+" "+ep.optString("index_title",ep.optString("long_title"));
        String tag=j.optString("type_tag","");
        Child selected=tag.isEmpty()?null:parent.get(tag);
        List<Map<String,Child>> options=new ArrayList<>();
        if(selected!=null&&selected.directory)options.add(list(selected.id));
        else{
            options.add(parent);
            for(Child sub:parent.values())if(sub.directory)options.add(list(sub.id));
        }
        JSONObject picked=null;
        String kind="";
        for(Map<String,Child> files:options){
            JSONObject job=new JSONObject().put("title",name).put("mode","local");
            Child video=files.get("video.m4s"),audio=files.get("audio.m4s");
            if(video!=null && !video.directory && audio!=null && !audio.directory){
                job.put("action","mux").put("uri",video.uri.toString()).put("other",audio.uri.toString());
                kind="音视频合并";
            }else{
                TreeMap<Integer,String> chunks=new TreeMap<>();
                for(Child f:files.values())if(!f.directory&&f.name.matches("(?i)\\d{1,8}\\.(blv|flv|mp4)"))
                    chunks.put(Integer.valueOf(f.name.split("\\.")[0]),f.uri.toString());
                if(chunks.isEmpty())continue;
                if(chunks.lastKey()-chunks.firstKey()+1!=chunks.size()||chunks.firstKey()>1||chunks.size()>500)throw new IOException();
                job.put("action","concat").put("chunks",new JSONArray(chunks.values()));
                kind=chunks.size()+" 段视频";
            }
            if(picked!=null)throw new IOException("目录存在多个候选画质");
            picked=job;
        }
        if(picked==null){skipped++;return;}
        Child xml=parent.get("danmaku.xml");
        JSONObject comments=null;
        if(xml!=null&&!xml.directory)comments=new JSONObject().put("mode","local").put("title",name+" - 弹幕")
            .put("action","comments").put("format","xml").put("uri",xml.uri.toString());
        String desc=j.optString("quality_pithy_description",tag);
        entries.add(new Entry(name,(desc.isEmpty()?"":desc+" · ")+kind+(comments!=null?" · 含弹幕":""),picked,comments));
    }
}

package cn.bilidown.mobile;

import android.os.*;
import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.regex.Pattern;

/** Non-daemon Shizuku UserService. No command or write interface. */
public final class CacheReaderService extends ICacheReader.Stub {
    private static final Pattern MEDIA=Pattern.compile(
        "(?i)entry\\.json|danmaku\\.xml|(?:video|audio)\\.m4s|[0-9]{1,8}\\.(?:blv|flv|mp4)");
    private final File root;

    public CacheReaderService(){
        // UserService has no app package for StorageManager. Only support the owner profile.
        root=new File("/storage/emulated/0/Android/data/tv.danmaku.bili/download");
    }
    private File resolve(String relative){
        if(relative==null||relative.length()>1024||relative.startsWith("/")||
                relative.indexOf('\\')>=0||relative.indexOf('\0')>=0)throw new SecurityException();
        if(!UserHandle.getUserHandleForUid(Binder.getCallingUid()).equals(UserHandle.getUserHandleForUid(0)))
            throw new SecurityException("仅支持当前主用户的缓存");
        File file=root;
        if(!relative.isEmpty()){
            String[] names=relative.split("/",-1);
            if(names.length>8)throw new SecurityException();
            for(String name:names){
                if(name.isEmpty()||name.startsWith("."))throw new SecurityException();
                file=new File(file,name);
            }
        }
        try{
            if(!file.getCanonicalFile().equals(file.getAbsoluteFile()))throw new SecurityException();
        }catch(IOException e){throw new SecurityException();}
        return file;
    }
    @Override public String[] children(String relative){
        File dir=resolve(relative);
        File[] files=dir.listFiles();
        if(files==null)return null;
        ArrayList<String> names=new ArrayList<>();
        int characters=0;
        for(File f:files){
            String name=f.getName();
            if(name.startsWith(".")||name.indexOf('\\')>=0)continue;
            if(f.isDirectory())name+="/";
            else if(!MEDIA.matcher(name).matches()||!f.isFile())continue;
            characters+=name.length()+8;
            if(characters>120000||names.size()>=5000)throw new IllegalArgumentException("缓存目录过大，请使用普通文件导入");
            names.add(name);
        }
        return names.toArray(new String[0]);
    }
    @Override public ParcelFileDescriptor openMedia(String relative){
        File file=resolve(relative);
        if(!MEDIA.matcher(file.getName()).matches()||!file.isFile())return null;
        try{return ParcelFileDescriptor.open(file,ParcelFileDescriptor.MODE_READ_ONLY);}
        catch(IOException e){return null;}
    }
    @Override public void destroy(){System.exit(0);}
}

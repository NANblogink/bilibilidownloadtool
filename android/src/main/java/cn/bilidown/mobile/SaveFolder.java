package cn.bilidown.mobile;

import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;

/** A directory picked through the system file chooser. The default uses MediaStore. */
final class SaveFolder {
    private static final String TREE="saveTree",LABEL="saveLabel";
    private static final int RW=Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION;
    private static final String STORAGE="com.android.externalstorage.documents";
    static final String DEFAULT="内部存储 / Download / BiliDown";
    static String label(SharedPreferences prefs){return prefs.getString(LABEL,DEFAULT);}
    static boolean custom(SharedPreferences prefs){return prefs.contains(TREE);}
    static Intent picker(SharedPreferences prefs){
        String old=prefs.getString(TREE,null);
        Uri initial=old==null?DocumentsContract.buildDocumentUri(STORAGE,"primary:Download"):Uri.parse(old);
        return new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE)
                .addFlags(RW|Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION|Intent.FLAG_GRANT_PREFIX_URI_PERMISSION)
                .putExtra(DocumentsContract.EXTRA_INITIAL_URI,initial);
    }
    private static Uri root(Uri tree){
        return DocumentsContract.buildDocumentUriUsingTree(tree,DocumentsContract.getTreeDocumentId(tree));
    }
    private static String inspect(ContentResolver r,Uri tree)throws IOException{
        try(Cursor c=r.query(root(tree),new String[]{Document.COLUMN_DISPLAY_NAME,Document.COLUMN_MIME_TYPE,
                Document.COLUMN_FLAGS},null,null,null)){
            if(c==null||!c.moveToFirst()||!Document.MIME_TYPE_DIR.equals(c.getString(1))
                    ||(c.getInt(2)&Document.FLAG_DIR_SUPPORTS_CREATE)==0)
                throw new IOException("目录不可写，请选择其他文件夹");
            if(STORAGE.equals(tree.getAuthority())){
                String[] id=DocumentsContract.getTreeDocumentId(tree).split(":",2);
                if(id.length==2)return ("primary".equals(id[0])?"内部存储":"外部存储")+" / "+id[1].replace("/"," / ");
            }
            return c.getString(0);
        }
    }
    static void select(Context ctx,Uri tree,int flags)throws IOException{
        SharedPreferences prefs=ctx.getSharedPreferences("local",0);
        ContentResolver r=ctx.getContentResolver();
        String previous=prefs.getString(TREE,null);
        SharedPreferences.Editor edit=prefs.edit();
        if(tree==null)edit.remove(TREE).remove(LABEL);
        else{
            if(!DocumentsContract.isTreeUri(tree)||(flags&RW)!=RW)throw new IOException("请授予文件夹读写权限");
            String name=inspect(r,tree);
            r.takePersistableUriPermission(tree,RW);
            edit.putString(TREE,tree.toString()).putString(LABEL,name);
        }
        edit.apply();
        // Keep read access for opening earlier downloads. Drop write permission on retired trees.
        if(previous!=null&&!previous.equals(String.valueOf(tree))&&DownloadService.active==null){
            try{r.releasePersistableUriPermission(Uri.parse(previous),Intent.FLAG_GRANT_WRITE_URI_PERMISSION);}
            catch(RuntimeException ignored){}
        }
    }

    private final ContentResolver resolver;
    private final Uri tree;
    private final List<String> subdirs=new ArrayList<>();
    String path;
    SaveFolder(Context ctx)throws IOException{
        resolver=ctx.getContentResolver();
        String value=ctx.getSharedPreferences("local",0).getString(TREE,null);
        tree=value==null?null:Uri.parse(value);
        if(tree==null){path=DownloadService.FOLDER;return;}
        try{path=inspect(resolver,tree);}
        catch(Exception e){throw new IOException("下载目录不可用，请在「下载」重新选择保存位置",e);}
    }
    boolean custom(){return tree!=null;}
    void append(String name){
        String safe=DownloadService.safe(name);
        subdirs.add(safe);path+=(custom()?" / ":"/")+safe;
    }
    private Uri child(Uri parent,String name)throws IOException{
        Uri children=DocumentsContract.buildChildDocumentsUriUsingTree(tree,DocumentsContract.getDocumentId(parent));
        try(Cursor c=resolver.query(children,new String[]{Document.COLUMN_DOCUMENT_ID,Document.COLUMN_DISPLAY_NAME,
                Document.COLUMN_MIME_TYPE},null,null,null)){
            if(c==null)throw new IOException();
            while(c.moveToNext())if(name.equals(c.getString(1))){
                if(!Document.MIME_TYPE_DIR.equals(c.getString(2)))throw new IOException();
                return DocumentsContract.buildDocumentUriUsingTree(tree,c.getString(0));
            }
        }
        return create(parent,Document.MIME_TYPE_DIR,name);
    }
    private Uri create(Uri parent,String mime,String name)throws IOException{
        Uri result=DocumentsContract.createDocument(resolver,parent,mime,name);
        if(result==null)throw new IOException();
        return result;
    }
    Uri newFile(String mime,String name)throws IOException{
        try{
            Uri parent=root(tree);
            for(String child:subdirs)parent=child(parent,child);
            return create(parent,mime,name);
        }catch(Exception e){throw new IOException("无法在下载目录创建文件，请检查权限和空间或更改位置",e);}
    }
    String actualName(Uri uri,String fallback){
        if(custom())try(Cursor c=resolver.query(uri,new String[]{Document.COLUMN_DISPLAY_NAME},null,null,null)){
            if(c!=null&&c.moveToFirst()&&c.getString(0)!=null)return c.getString(0);
        }catch(RuntimeException ignored){}
        return fallback;
    }
}

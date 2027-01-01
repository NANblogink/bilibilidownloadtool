package cn.bilidown.mobile;

import android.graphics.Color;
import org.json.*;
import java.io.*;
import java.util.Locale;
import java.util.zip.*;

final class ThemePack {
    private static String read(InputStream in)throws IOException{
        ByteArrayOutputStream data=new ByteArrayOutputStream();
        byte[] buffer=new byte[4096];
        for(int n;(n=in.read(buffer))!=-1;){
            if(data.size()+n>262144)throw new IOException("theme.json 过大");
            data.write(buffer,0,n);
        }
        return data.toString("UTF-8").replace("\ufeff","");
    }
    private static String unpack(InputStream raw)throws IOException{
        try(BufferedInputStream stream=new BufferedInputStream(raw)){
            stream.mark(2);boolean zip=stream.read()=='P'&&stream.read()=='K';stream.reset();
            if(!zip)return read(stream);
            try(ZipInputStream z=new ZipInputStream(stream)){
                int count=0,bytes=0;
                byte[] b=new byte[8192];
                for(ZipEntry e;(e=z.getNextEntry())!=null && ++count<100;){
                    String name=e.getName();
                    if(name.equals("theme.json")||name.endsWith("/theme.json"))return read(z);
                    for(int n;(n=z.read(b))!=-1;){
                        bytes+=n;
                        if(bytes>8388608)throw new IOException("主题包过大");
                    }
                }
            }
        }
        throw new IOException("缺少 theme.json");
    }
    static JSONObject parse(InputStream in)throws Exception{
        JSONObject j=new JSONObject(unpack(in));
        JSONObject colors=j.getJSONObject("colors");
        String brand=colors.getString("BRAND"),bg=colors.optString("BG","#F5F7FC");
        if(!brand.matches("#[0-9a-fA-F]{6}")||!bg.matches("#[0-9a-fA-F]{6}"))throw new IOException("颜色无效");
        JSONObject meta=j.optJSONObject("meta");
        String name=meta==null?"导入主题":meta.optString("name","导入主题");
        return new JSONObject().put("brand",Color.parseColor(brand)).put("bg",Color.parseColor(bg))
            .put("name",name.substring(0,Math.min(name.length(),30))).put("rail","sidebar".equals(j.optString("ui_style")));
    }
    static void save(OutputStream out,String name,int brand,int bg,boolean rail)throws Exception{
        JSONObject j=new JSONObject()
                .put("meta",new JSONObject().put("name",name).put("id","mobile-export").put("version","1.0"))
                .put("ui_style",rail?"sidebar":"classic")
                .put("colors",new JSONObject().put("BRAND",hex(brand)).put("BG",hex(bg)));
        try(ZipOutputStream z=new ZipOutputStream(out)){
            z.putNextEntry(new ZipEntry("theme.json"));
            z.write(j.toString(2).getBytes("UTF-8"));z.closeEntry();
        }
    }
    private static String hex(int c){return String.format(Locale.ROOT,"#%06X",c&0xffffff);}
}

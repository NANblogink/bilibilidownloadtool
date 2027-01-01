package cn.bilidown.mobile;

import android.util.Xml;
import org.xmlpull.v1.XmlPullParser;
import org.json.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.zip.Inflater;
import java.util.zip.InflaterInputStream;

final class Captions {
    static String stamp(double value,boolean ass){
        long ms=Math.max(0,Math.round(value*1000));
        return String.format(Locale.ROOT,ass?"%d:%02d:%02d.%02d":"%02d:%02d:%02d,%03d",
                ms/3600000,ms/60000%60,ms/1000%60,ass?ms%1000/10:ms%1000);
    }
    static String srt(JSONArray rows)throws JSONException{
        StringBuilder s=new StringBuilder();
        for(int k=0;k<rows.length();k++){
            JSONObject r=rows.getJSONObject(k);
            s.append(k+1).append('\n').append(stamp(r.optDouble("from",0),false)).append(" --> ")
                .append(stamp(r.optDouble("to",0),false)).append('\n').append(r.optString("content")).append("\n\n");
        }
        return s.toString();
    }
    static String ass(JSONArray rows) throws JSONException{
        StringBuilder out=new StringBuilder("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n"+
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"+
            "Style: Default,Arial,42,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,7,0,0,0,1\n"+
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n");
        for(int i=0;i<rows.length();i++){
            JSONObject r=rows.getJSONObject(i);
            String text=r.optString("content").replace('{','（').replace('}','）').replace('\\','＼').replace('\n',' ');
            int y=20+(i%19)*52;
            out.append("Dialogue: 0,").append(stamp(r.getDouble("from"),true)).append(',').append(stamp(r.getDouble("to"),true))
                .append(",Default,,0,0,0,,{\\move(1920,").append(y).append(',').append(-50*text.length()).append(',').append(y)
                .append(")}").append(text).append('\n');
        }
        return out.toString();
    }
    static String comments(long cid) throws Exception{
        byte[] bytes=BiliApi.get(new URL("https://comment.bilibili.com/"+cid+".xml"),BiliApi.SITE,12<<20);
        String xml=new String(bytes,StandardCharsets.UTF_8);
        if(!xml.trim().startsWith("<") && !xml.startsWith("\ufeff")){
            Inflater inflater=new Inflater(true);
            try(InflaterInputStream in=new InflaterInputStream(new ByteArrayInputStream(bytes),inflater);
                ByteArrayOutputStream sink=new ByteArrayOutputStream()){
                byte[] b=new byte[8192];
                for(int n;(n=in.read(b))!=-1;){
                    if(sink.size()+n>24<<20)throw new BiliApi.Problem("弹幕文件过大");
                    sink.write(b,0,n);
                }
                xml=sink.toString("UTF-8");
            }finally{inflater.end();}
        }
        if(xml.contains("<!DOCTYPE") || !xml.contains("<i>"))throw new BiliApi.Problem("没有可用的弹幕");
        return xml;
    }
    static JSONArray parse(String xml)throws Exception {
        XmlPullParser p=Xml.newPullParser();
        p.setInput(new StringReader(xml));
        ArrayList<JSONObject> rows=new ArrayList<>();
        while(p.next()!=XmlPullParser.END_DOCUMENT) {
            if(p.getEventType()!=XmlPullParser.START_TAG||!"d".equals(p.getName()))continue;
            String attr=p.getAttributeValue(null,"p");
            if(attr==null)continue;
            double time=Double.parseDouble(attr.split(",")[0]);
            rows.add(new JSONObject().put("from",time).put("to",time+6).put("content",p.nextText()).put("p",attr));
        }
        rows.sort(Comparator.comparingDouble(o->o.optDouble("from")));
        return new JSONArray(rows);
    }
    static JSONArray body(JSONObject entry) throws Exception{
        String s=entry.getString("subtitle_url");
        if(s.startsWith("//"))s="https:"+s;
        URL u=new URL(s.replaceFirst("^http://","https://"));
        if(!u.getProtocol().equals("https") || !(u.getHost().endsWith(".hdslb.com") || u.getHost().endsWith(".bilibili.com")))
            throw new BiliApi.Problem("字幕地址不可用");
        return new JSONObject(new String(BiliApi.get(u,BiliApi.SITE,8<<20),"UTF-8")).getJSONArray("body");
    }
    static String export(JSONObject j,String mode)throws Exception {
        if(mode.startsWith("sub")) {
            JSONArray a=Catalog.subtitles(j);
            if(a.length()==0)throw new BiliApi.Problem("未找到字幕，请确认视频提供字幕并检查登录状态");
            JSONObject chosen=a.getJSONObject(0);
            for(int n=0;n<a.length();n++)if(a.getJSONObject(n).optString("lan").equals(j.optString("lang","zh-CN")))chosen=a.getJSONObject(n);
            JSONArray b=body(chosen);
            return mode.equals("subjson")?b.toString():srt(b);
        }
        String xml=comments(j.getLong("cid"));
        if(mode.equals("xml"))return xml;
        JSONArray b=parse(xml);
        return mode.equals("json")?b.toString():mode.equals("ass")?ass(b):srt(b);
    }

    private static double seconds(String text){
        String[] fields=text.trim().replace(',','.').split(":");
        if(fields.length!=3)throw new IllegalArgumentException("时间格式有误");
        return Integer.parseInt(fields[0])*3600+Integer.parseInt(fields[1])*60+Double.parseDouble(fields[2]);
    }
    static String convert(String raw,String target)throws Exception{
        String text=raw.replace("\r","").replace("\ufeff","").trim();
        JSONArray rows=new JSONArray();
        if(text.startsWith("<")){
            if(text.contains("<!DOCTYPE"))throw new BiliApi.Problem("不支持带外部定义的 XML");
            rows=parse(text);
        }else if(text.contains("\nDialogue:")||text.startsWith("Dialogue:")){
            for(String line:text.split("\n")){
                if(!line.startsWith("Dialogue:"))continue;
                String[] f=line.split(",",10);
                if(f.length<10)continue;
                rows.put(new JSONObject().put("from",seconds(f[1])).put("to",seconds(f[2]))
                    .put("content",f[9].replaceAll("\\{[^}]*\\}","").replace("\\N","\n")));
            }
        }else if(text.startsWith("[")||text.startsWith("{")){
            rows=text.startsWith("[")?new JSONArray(text):new JSONObject(text).getJSONArray("body");
        }else{
            for(String block:text.split("\n[ \\t]*\n")){
                String[] parts=block.trim().split("\n",3);
                if(parts.length!=3)continue;
                String[] span=parts[1].split("-->");
                if(span.length==2)rows.put(new JSONObject().put("from",seconds(span[0])).put("to",seconds(span[1])).put("content",parts[2]));
            }
        }
        if(rows.length()==0)throw new BiliApi.Problem("未识别到弹幕或字幕内容");
        if(target.equals("ass"))return ass(rows);
        if(target.equals("srt"))return srt(rows);
        if(target.equals("json"))return rows.toString();
        StringBuilder xml=new StringBuilder("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<i>\n");
        for(int i=0;i<rows.length();i++){
            JSONObject r=rows.getJSONObject(i);
            xml.append("<d p=\"").append(android.text.TextUtils.htmlEncode(r.optString("p",r.getDouble("from")+",1,25,16777215,0,0,0,0")))
                    .append("\">").append(android.text.TextUtils.htmlEncode(r.getString("content"))).append("</d>\n");
        }
        return xml.append("</i>").toString();
    }
}

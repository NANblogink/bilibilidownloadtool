package cn.bilidown.mobile.test;

import android.app.*;
import android.content.*;
import android.os.*;
import android.net.Uri;
import android.graphics.*;
import java.net.*;
import java.io.*;
import java.util.Arrays;
import org.json.*;

public final class StorageCheck extends Instrumentation {
    private byte[] sample,audio;
    private volatile int pageRequests;
    private volatile int qrRequests,qrState=86038;
    private static final String DEMO="https://account.bilibili.com/h5-app/passport/login/scan?demo=offline-test-only";
    private URLConnection loginReply(URL url)throws IOException{
        boolean generate=url.getPath().endsWith("/generate");
        try{
            JSONObject data=new JSONObject();
            if(generate){
                qrRequests++;
                data.put("url",DEMO).put("qrcode_key","example-"+qrRequests);
            }else{
                if(!url.getQuery().equals("qrcode_key=example-"+qrRequests))throw new IOException("stale key");
                data.put("code",qrState);
            }
            byte[] body=new JSONObject().put("code",0).put("data",data).toString().getBytes("UTF-8");
            return new HttpURLConnection(url){
                public void connect(){}
                public void disconnect(){}
                public boolean usingProxy(){return false;}
                public int getResponseCode(){return 200;}
                public InputStream getInputStream(){return new ByteArrayInputStream(body);}
                public java.util.Map<String,java.util.List<String>> getHeaderFields(){
                    if(generate||qrState!=0)return java.util.Collections.emptyMap();
                    return java.util.Collections.singletonMap("Set-Cookie",Arrays.asList(
                        "SESSDATA=offline-test; Domain=.bilibili.com; Path=/; HttpOnly; Secure",
                        "bili_jct=offline-check; Domain=.bilibili.com; Path=/; Secure"));
                }
            };
        }catch(JSONException e){throw new IOException(e);}
    }
    private void capture(String name)throws Exception{
        SystemClock.sleep(720);
        try(FileOutputStream out=new FileOutputStream(new File(getTargetContext().getExternalFilesDir(null),name+".png"))){
            getUiAutomation().takeScreenshot().compress(android.graphics.Bitmap.CompressFormat.PNG,100,out);
        }
    }
    private void invoke(Activity a,String method,Class<?> type,Object param)throws Exception{
        java.lang.reflect.Method m=a.getClass().getDeclaredMethod(method,type);
        m.setAccessible(true);
        runOnMainSync(()->{try{m.invoke(a,param);}catch(Exception e){throw new AssertionError(e);}});
    }
    private void loginCheck(Context context,Activity a)throws Exception{
        android.webkit.CookieManager jar=android.webkit.CookieManager.getInstance();
        String api="https://api.bilibili.com/";
        String before=jar.getCookie(api);
        if(before!=null&&before.contains("SESSDATA="))throw new AssertionError("use a clean emulator");
        Intent intent=new Intent().setClassName(context,"cn.bilidown.mobile.QrLoginActivity")
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        Activity qr=startActivitySync(intent);
        if((qr.getWindow().getAttributes().flags & android.view.WindowManager.LayoutParams.FLAG_SECURE)!=0)
            throw new AssertionError("cannot screenshot QR");
        expect("二维码已失效，请刷新",false);
        qrState=86101;
        expect("刷新二维码",true);
        expect("等待扫码",false);
        expect("保存二维码",true);
        SystemClock.sleep(3900);
        qrState=86090;
        expect("已扫码，请在哔哩哔哩确认登录",false);
        qrState=0;
        for(int i=0;i<65&&!qr.isFinishing();i++)SystemClock.sleep(100);
        String now=jar.getCookie(api);
        if(!qr.isFinishing()||qrRequests!=2||now==null||!now.contains("SESSDATA=offline-test")||!now.contains("bili_jct=offline-check"))
            throw new AssertionError("QR approval not applied");
        invoke(a,"page",int.class,3);
        expect("退出当前账号",false);
        expect("测试账号",false);
        runOnMainSync(()->{
            for(String label:new String[]{"扫码登录","短信登录","密码登录"}){
                android.view.View view=locate(a.getWindow().getDecorView(),label);
                if(view!=null&&view.isShown())throw new AssertionError("guest control "+label);
            }
        });
        capture("signed");
        for(String name:new String[]{"SESSDATA","bili_jct"})
            jar.setCookie(api,name+"=; Domain=.bilibili.com; Path=/; Max-Age=0; Secure; HttpOnly");
        jar.flush();
    }
    private android.view.View locate(android.view.View node,String label){
        if(node instanceof android.widget.TextView && label.contentEquals(((android.widget.TextView)node).getText()))return node;
        if(node instanceof android.view.ViewGroup){
            android.view.ViewGroup group=(android.view.ViewGroup)node;
            for(int i=0;i<group.getChildCount();i++){
                android.view.View hit=locate(group.getChildAt(i),label);
                if(hit!=null)return hit;
            }
        }
        return null;
    }
    private void expect(String label,boolean click){
        for(int i=0;i<60;i++){
            boolean[] found={false};
            runOnMainSync(()->{
                for(android.view.View root:android.view.inspector.WindowInspector.getGlobalWindowViews()){
                    android.view.View hit=locate(root,label);
                    if(hit!=null&&hit.isShown()){
                        found[0]=!click||hit.performClick();
                        return;
                    }
                }
            });
            if(found[0])return;
            SystemClock.sleep(90);
        }
        throw new AssertionError("Missing control: "+label);
    }
    private static byte[] landscape(int i){
        Bitmap b=Bitmap.createBitmap(384,216,Bitmap.Config.ARGB_8888);
        Canvas c=new Canvas(b);
        int[] sky={0xff77abd0,0xfff29472,0xff448f91,0xff36588b,0xffb97079,0xff8eb8db};
        int[] ink={0xff23577b,0xff843e44,0xff094d56,0xff1a2b54,0xff59304e,0xff274468};
        Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
        int k=i%sky.length;
        paint.setShader(new LinearGradient(0,0,0,190,sky[k],0xffffe7c4,Shader.TileMode.CLAMP));
        c.drawRect(0,0,384,216,paint);paint.setShader(null);
        paint.setColor(0xfffff4d5);c.drawCircle(100+(i*89)%198,67+6*(i%4),29,paint);
        for(int j=0;j<4;j++){
            Path r=new Path();r.moveTo(0,216);
            for(int x=0;x<=390;x+=6)
                r.lineTo(x,(float)(114+j*24+23*Math.sin(x*.018+i+j*4)+9*Math.cos(x*.045+j+i*3)));
            r.lineTo(390,216);r.close();
            paint.setColor(ink[k]);paint.setAlpha(88+j*54);c.drawPath(r,paint);
        }
        ByteArrayOutputStream out=new ByteArrayOutputStream();
        b.compress(Bitmap.CompressFormat.PNG,100,out);b.recycle();return out.toByteArray();
    }
    private android.widget.EditText searchBox(android.view.View v){
        if(v instanceof android.widget.EditText&&"搜索标题或序号".contentEquals(((android.widget.EditText)v).getHint()))
            return (android.widget.EditText)v;
        if(v instanceof android.view.ViewGroup){
            android.view.ViewGroup group=(android.view.ViewGroup)v;
            for(int i=0;i<group.getChildCount();i++){
                android.widget.EditText found=searchBox(group.getChildAt(i));
                if(found!=null)return found;
            }
        }
        return null;
    }
    private void filter(String key){
        runOnMainSync(()->{
            for(android.view.View root:android.view.inspector.WindowInspector.getGlobalWindowViews()){
                android.widget.EditText search=searchBox(root);
                if(search!=null){search.setText(key);return;}
            }
            throw new AssertionError("search box missing");
        });
    }
    private void parts(Context ctx,Activity activity)throws Exception{
        long partsStarted=System.currentTimeMillis();
        invoke(activity,"jump",String.class,"BV17x411w7KC");
        expect("全部 12 集",false);
        runOnMainSync(()->{
            android.view.View title=locate(activity.getWindow().getDecorView(),"P2  海岸落日");
            ((android.view.View)title.getParent()).performClick();
        });
        expect("  下载所选 2 集",false);
        expect("全部 12 集",true);
        expect("确定 (2)",false);
        filter("森林");
        expect("匹配 1 项",false);
        expect("全选结果",true);
        expect("确定 (3)",false);
        filter("未找到的分集");
        expect("没有匹配的分集",false);
        filter("");
        expect("确定 (3)",false);
        expect("取消",true);
        expect("已选 2 集",false);
        runOnMainSync(()->{
            android.view.View title=locate(activity.getWindow().getDecorView(),"P2  海岸落日");
            ((android.view.View)title.getParent()).performClick();
        });
        expect("全部 12 集",true);
        expect("确定 (1)",false);
        runOnMainSync(()->{
            for(android.view.View root:android.view.inspector.WindowInspector.getGlobalWindowViews()){
                android.view.View v=locate(root,"P3  雨后的森林");
                if(v==null)continue;
                if(!(v.getParent().getParent() instanceof android.widget.GridView))continue;
                android.widget.GridView list=(android.widget.GridView)v.getParent().getParent();
                list.performItemClick((android.view.View)v.getParent(),2,2);
                return;
            }
            throw new AssertionError("missing part");
        });
        expect("确定 (2)",false);
        expect("反选",true);
        expect("确定 (10)",false);
        expect("反选",true);
        expect("确定 (2)",false);
        capture("multi");
        expect("确定 (2)",true);
        expect("  下载所选 2 集",false);
        capture("parts");
        expect("  下载所选 2 集",true);
        SharedPreferences prefs=ctx.getSharedPreferences("local",0);
        for(int i=0;i<80;i++){
            JSONArray rows=new JSONArray(prefs.getString("downloads","[]"));
            int matches=0;
            for(int n=0;n<rows.length();n++){
                JSONObject row=rows.getJSONObject(n);
                if(!row.optString("title").startsWith("山海之间 · 风光摄影课")||row.optLong("date")<partsStarted)continue;
                long cid=row.getJSONObject("retry").getLong("cid");
                if(cid==101)matches|=1;
                else if(cid==103)matches|=2;
                else throw new AssertionError("unselected part saved");
            }
            if(matches==3){SystemClock.sleep(600);retries=0;return;}
            SystemClock.sleep(180);
        }
        throw new AssertionError("missing downloads");
    }
    private void browserCheck(Activity a)throws Exception{
        java.lang.reflect.Method browse=a.getClass().getDeclaredMethod("browse",String.class,boolean.class,int.class);
        browse.setAccessible(true);
        runOnMainSync(()->{
            try{browse.invoke(a,"1234",true,1);}catch(Exception e){throw new AssertionError(e);}
        });
        expect("全选本页",true);
        expect("下载 (2)",false);
        expect("加载全部",true);
        expect("停止并查看",true);
        expect("继续加载",true);
        expect("收藏夹 · 已加载 4 条",false);
        expect("下载 (2)",false);
        expect("全选结果",true);
        expect("下载 (4)",false);
        expect("分页查看",true);
        expect("下一页",true);
        expect("收藏夹 · 第 2 页",false);
        expect("下载 (4)",false);
        expect("下载 (4)",true);
        expect("下载内容",false);
        expect("确定",true);
        if(pageRequests>4)throw new AssertionError("unexpected request count "+pageRequests);
    }
    private volatile int retries,redirects;
    private final String batchTitle="Fav-"+System.currentTimeMillis()+"-";
    private void checkBatch(Context c)throws Exception{
        SharedPreferences prefs=c.getSharedPreferences("local",0);
        for(int i=0;i<130;i++){
            JSONArray rows=new JSONArray(prefs.getString("downloads","[]"));
            java.util.HashSet<String> titles=new java.util.HashSet<>();
            for(int n=0;n<rows.length();n++){
                JSONObject row=rows.getJSONObject(n);
                if(row.optString("title").startsWith(batchTitle))titles.add(row.getString("title"));
            }
            if(titles.size()==4){
                for(int n=0;n<4;n++){
                    Uri uri=Uri.parse(rows.getJSONObject(n).getString("uri"));
                    try(InputStream in=c.getContentResolver().openInputStream(uri)){
                        if(!Arrays.equals(sample,readAll(in)))throw new AssertionError("favorite MP4 mismatch");
                    }
                }
                if(retries!=4 || redirects<11)throw new AssertionError("unexpected redirect/resume count "+redirects+"/"+retries);
                SystemClock.sleep(500);retries=0;return;
            }
            SystemClock.sleep(150);
        }
        throw new AssertionError("favorites timeout: "+redirects+"/"+retries);
    }
    private volatile boolean cancel;
    @Override public void onCreate(Bundle b) {start();}
    private class Response extends HttpURLConnection {
        private int start;
        Response(URL u) {super(u);}
        public void connect() {}
        public void disconnect() {}
        public boolean usingProxy() {return false;}
        @Override public int getResponseCode() {
            if(getRequestProperty("Range")!=null) {
                if(!getRequestProperty("If-Range").equals("\"sample\"")||!("bytes="+(sample.length/3)+"-").equals(getRequestProperty("Range"))) throw new AssertionError("offset");
                start=sample.length/3;
                retries++;
                return 206;
            }
            return 200;
        }
        @Override public long getContentLengthLong(){return sample.length-start;}
        @Override public String getHeaderField(String k) {
            if("Content-Range".equalsIgnoreCase(k))return "bytes "+start+"-"+(sample.length-1)+"/"+sample.length;
            if("ETag".equalsIgnoreCase(k))return "\"sample\"";
            return null;
        }
        @Override public InputStream getInputStream() {
            if(cancel) SystemClock.sleep(1700);
            return new ByteArrayInputStream(sample,start,start==0?sample.length/3:sample.length-start);
        }
    }
    private URLConnection fixed(URL u,byte[] bytes){
        return new HttpURLConnection(u){
            public void connect(){}
            public void disconnect(){}
            public boolean usingProxy(){return false;}
            public int getResponseCode(){return 200;}
            public long getContentLengthLong(){return bytes.length;}
            public InputStream getInputStream(){return new ByteArrayInputStream(bytes);}
        };
    }
    private void begin(Context c,String name) throws Exception {
        Intent i=new Intent().setClassName(c,"cn.bilidown.mobile.DownloadService");
        i.putExtra("title",name).putExtra("bv","BV1234567890").putExtra("file",
                new JSONObject().put("size",sample.length).put("url","https://test.bilivideo.com/sample.mp4").toString());
        c.startForegroundService(i);
    }
    @Override public void onStart() {
        Bundle result=new Bundle();
        try {
            Context c=getTargetContext();
            audio=readAll(getContext().getAssets().open("sample.m4a"));
            sample=readAll(getContext().getAssets().open("sample.mp4"));
            URL.setURLStreamHandlerFactory(protocol -> !"https".equals(protocol)?null:new URLStreamHandler(){
                protected URLConnection openConnection(URL u) throws IOException {
                    if(u.getHost().equals("test.hdslb.com"))return fixed(u,landscape(Integer.parseInt(u.getPath().substring(1))));
                    if(u.getHost().equals("passport.bilibili.com"))return loginReply(u);
                    if(u.getHost().equals("cdn.bilivideo.cn")){
                        if(u.getPath().endsWith(".m4a"))return fixed(u,audio);
                        return new Response(u);
                    }
                    if(u.getHost().equals("test.bilivideo.com") || u.getPath().equals("/x/v3/fav/resource/list")){
                        String dest=u.getHost().equals("test.bilivideo.com") ?
                                "//cdn.bilivideo.cn"+u.getPath() : "/moved/fav/resource/list?"+u.getQuery();
                        return new HttpURLConnection(u){
                            public void connect(){}
                            public void disconnect(){}
                            public boolean usingProxy(){return false;}
                            public int getResponseCode(){redirects++;return 302;}
                            public String getHeaderField(String k){return "Location".equals(k)?dest:null;}
                        };
                    }
                    if(!u.getHost().equals("test.bilivideo.com") && !u.getHost().equals("api.bilibili.com"))throw new IOException("test only");
                    if(u.getPath().endsWith("/fav/resource/list")){
                        pageRequests++;
                        try{
                            int page=Integer.parseInt(Uri.parse(u.toString()).getQueryParameter("pn"));
                            JSONArray items=new JSONArray();
                            for(int n=page;n<page+2;n++)items.put(new JSONObject().put("bvid", "BV17x411w7K"+n).put("title","样本 "+n));
                            JSONObject data=new JSONObject().put("medias",items).put("has_more",page<3);
                            return fixed(u,new JSONObject().put("code",0).put("data",data).toString().getBytes("UTF-8"));
                        }catch(JSONException ex){throw new IOException(ex);}
                    }
                    if(u.getPath().endsWith("/web-interface/nav"))
                        return fixed(u,"{\"code\":0,\"data\":{\"isLogin\":true,\"uname\":\"测试账号\",\"mid\":123456}}".getBytes("UTF-8"));
                    if(u.getPath().endsWith("/web-interface/view")){
                        try{
                            String bv=Uri.parse(u.toString()).getQueryParameter("bvid");
                            JSONObject v=new JSONObject().put("bvid",bv).put("title",batchTitle+bv)
                                .put("pages",new JSONArray().put(new JSONObject().put("cid",2345)));
                            if("BV17x411w7KC".equals(bv)){
                                JSONArray items=new JSONArray();
                                String[] names={"山谷晨光","海岸落日","雨后的森林","星空与夜景","日照金山","冬日雪峰","山间云海","蓝调时刻","湖畔倒影","山路与远方","长曝光摄影","风景后期调色"};
                                for(int n=0;n<names.length;n++){
                                    JSONObject part=new JSONObject().put("cid",101+n).put("part",names[n]).put("duration",482+113*n);
                                    if(n!=5)part.put("first_frame","https://test.hdslb.com/"+n);
                                    items.put(part);
                                }
                                v.put("pages",items).put("title","山海之间 · 风光摄影课");
                            }
                            return fixed(u,new JSONObject().put("code",0).put("data",v).toString().getBytes("UTF-8"));
                        }catch(JSONException e){throw new IOException(e);}
                    }
                    if(u.getPath().contains("playurl") && u.getQuery().contains("&fnval=1&")){
                        try{
                            JSONObject media=new JSONObject().put("size",sample.length).put("url","https://test.bilivideo.com/sample.mp4");
                            JSONObject play=new JSONObject().put("format","mp4").put("quality",127).put("durl",new JSONArray().put(media));
                            return fixed(u,new JSONObject().put("code",0).put("data",play).toString().getBytes("UTF-8"));
                        }catch(JSONException e){throw new IOException(e);}
                    }
                    if(u.getPath().contains("playurl")){
                        try{
                            JSONObject dash=new JSONObject().put("video",new JSONArray().put(new JSONObject().put("id",64)
                                    .put("codecs","avc1").put("baseUrl","https://test.bilivideo.com/sample.mp4")))
                                .put("audio",new JSONArray().put(new JSONObject().put("id",30280).put("bandwidth",128000)
                                    .put("baseUrl","https://test.bilivideo.com/sample.m4a")));
                            byte[] body=new JSONObject().put("code",0).put("data",new JSONObject().put("dash",dash)).toString().getBytes("UTF-8");
                            return fixed(u,body);
                        }catch(JSONException e){throw new IOException(e);}
                    }
                    if(u.getPath().endsWith(".m4a"))return fixed(u,audio);
                    return new Response(u);
                }
            });
            Intent main=new Intent().setClassName(c,"cn.bilidown.mobile.MainActivity")
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("showDownloads",true);
            Activity activity=startActivitySync(main);browserCheck(activity);
            checkBatch(c);
            loginCheck(c,activity);
            invoke(activity,"page",int.class,3);
            expect("密码登录",false);
            parts(c,activity);
            String name="BiliDown-check-"+System.currentTimeMillis();
            begin(c,name);
            SharedPreferences prefs=c.getSharedPreferences("local",0);
            JSONObject saved=null;
            for(int j=0;j<80;j++) {
                SystemClock.sleep(180);
                JSONObject row=new JSONArray(prefs.getString("downloads","[]")).optJSONObject(0);
                if(row!=null && row.optString("title").equals(name+".mp4")) {saved=row;break;}
            }
            if(saved==null || retries!=1 || redirects<5) throw new AssertionError("missing saved file or retry count "+retries);
            Uri uri=Uri.parse(saved.getString("uri"));
            try(InputStream in=c.getContentResolver().openInputStream(uri)) {
                if(!Arrays.equals(sample,readAll(in))) throw new AssertionError("MP4 mismatch");
            }
            SystemClock.sleep(800);
            cancel=true;begin(c,name+"-cancel");
            Class<?> clazz=Class.forName("cn.bilidown.mobile.DownloadService");
            java.lang.reflect.Field active=clazz.getDeclaredField("active");
            java.lang.reflect.Method stop=clazz.getDeclaredMethod("cancel");
            active.setAccessible(true);stop.setAccessible(true);
            SystemClock.sleep(550);
            stop.invoke(active.get(null));
            SystemClock.sleep(2300);
            if(active.get(null)!=null) throw new AssertionError("cancellation timed out");
            if(!new JSONArray(prefs.getString("downloads","[]")).getJSONObject(0).getString("title").startsWith(name+"."))
                throw new AssertionError("cancelled file recorded");
            cancel=false;
            JSONArray batch=new JSONArray();
            batch.put(new JSONObject().put("title",name+"-merged").put("mode","merge").put("bv","BV1234567890")
                    .put("cid",1234).put("qn",64));
            for(String op:new String[]{"thumb","encode","remux"}){
                batch.put(new JSONObject().put("title",name+"-"+op).put("mode","local")
                    .put("action",op).put("format",op.equals("remux")?"mkv":"mp4").put("uri",uri.toString()));
            }
            c.startForegroundService(new Intent().setClassName(c,"cn.bilidown.mobile.DownloadService")
                    .putExtra("jobs",batch.toString()));
            SystemClock.sleep(600);
            for(int n=0;n<90 && active.get(null)!=null;n++)SystemClock.sleep(300);
            JSONArray records=new JSONArray(prefs.getString("downloads","[]"));
            if(records.length()<5 || !records.getJSONObject(3).optString("title").equals(name+"-merged · 720P.mp4") || !records.getJSONObject(0).optString("title").equals(name+"-remux.mkv")
                    || !records.getJSONObject(1).optString("title").equals(name+"-encode.mp4")
                    || !records.getJSONObject(2).optString("title").equals(name+"-thumb.jpg"))
                throw new AssertionError("queue or tools failed: "+prefs.getString("logs","[]"));
            java.lang.reflect.Method convert=Class.forName("cn.bilidown.mobile.Captions").getDeclaredMethod("convert",String.class,String.class);
            convert.setAccessible(true);
            String original="<i><d p=\"1.5,1,25,16777215,0,0,0,0\">Hello &amp; Bili</d></i>";
            String check=original;
            for(String fmt:new String[]{"ass","srt","json","xml"})check=(String)convert.invoke(null,check,fmt);
            if(!check.contains("Hello &amp; Bili") || !check.contains("1.5,"))throw new AssertionError("captions: "+check);
            JSONObject spec=new JSONObject().put("title",name+"-androidavc").put("mode","local")
                    .put("action","encode").put("encoder","video/avc").put("width","640").put("fps","30")
                    .put("bitrate","1200k").put("uri",records.getJSONObject(3).getString("uri"));
            c.startForegroundService(new Intent().setClassName(c,"cn.bilidown.mobile.DownloadService")
                    .putExtra("jobs",new JSONArray().put(spec).put(spec).toString()));
            SystemClock.sleep(900);
            for(int t=0;t<130 && active.get(null)!=null;t++)SystemClock.sleep(250);
            records=new JSONArray(prefs.getString("downloads","[]"));
            if(!records.getJSONObject(0).optString("title").equals(name+"-androidavc.mp4")
                    || records.getJSONObject(1).optString("title").contains("androidavc"))
                throw new AssertionError("AVC or dedup failed: "+prefs.getString("logs","[]"));
            if(!"[]".equals(prefs.getString("unfinished_jobs","")))throw new AssertionError("stale queue");
            result.putString("result","PASS inline, grid filter, invert, cancel, signed/guest, download P1 + P3, 4 favorites byte match, favorites 302 + media 302, QR expire/refresh/approve/session, 3-page browse, stop/resume, cross-page selection, Android AVC, dedup, snapshot, DASH merge, caption roundtrip, queue/thumbnail/encode/remux MP4 "+sample.length+" bytes, exact range retry and cancellation. "+uri);
            finish(Activity.RESULT_OK,result);
        } catch(Throwable e) {
            result.putString("error",android.util.Log.getStackTraceString(e));
            finish(Activity.RESULT_CANCELED,result);
        }
    }
    private static byte[] readAll(InputStream in) throws IOException {
        try(InputStream src=in; ByteArrayOutputStream out=new ByteArrayOutputStream()) {
            byte[] buf=new byte[16000];
            for(int n;(n=src.read(buf))!=-1;)out.write(buf,0,n);
            return out.toByteArray();
        }
    }
}

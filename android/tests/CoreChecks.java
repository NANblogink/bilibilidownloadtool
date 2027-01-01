package cn.bilidown.mobile;

import java.io.*;
import java.net.*;
import java.util.Arrays;

public final class CoreChecks {
    private static int count;
    private static void check(boolean condition) {
        if(!condition) throw new AssertionError("case "+(count+1));
        count++;
    }
    private static void reject(String text) {
        try { VideoLink.parse(text); throw new AssertionError("accepted "+text); }
        catch(IllegalArgumentException expected) { count++; }
    }
    private static final byte[] sample=new byte[512];
    private static class Part extends HttpURLConnection {
        final int response;
        final int offset;
        final int bytes;
        Part(int response,int offset,int bytes) throws Exception {
            super(new URL("https://example.com"));
            this.response=response;this.offset=offset;this.bytes=bytes;
        }
        public void connect(){}
        public void disconnect(){}
        public boolean usingProxy(){return false;}
        public int getResponseCode(){return response;}
        public String getHeaderField(String key){
            return "Content-Range".equals(key)?"bytes "+offset+"-511/512":null;
        }
        public long getContentLengthLong(){return 512-offset;}
        public InputStream getInputStream(){return new ByteArrayInputStream(sample,offset,bytes);}
    }
    private static void transfer(int status,int offset,boolean expectComplete) throws Exception {
        Transfer task=new Transfer();
        ByteArrayOutputStream dst=new ByteArrayOutputStream();
        Part first=new Part(200,0,190);
        Part second=new Part(status,offset,512-offset);
        try {
            task.copy((n,r,t,w)->HttpGet.request(first.getURL(),u->n==0?first:second,r,t,w),dst,512,(n,t)->{});
            check(expectComplete && Arrays.equals(sample,dst.toByteArray()));
        } catch(IOException e) {
            check(!expectComplete && dst.size()==190);
        }
        check("bytes=190-".equals(second.getRequestProperty("Range")));
    }
    private static class Move extends HttpURLConnection {
        final String dest;
        boolean closed;
        Move(URL url,String dest){super(url);this.dest=dest;}
        public void connect(){}
        public void disconnect(){closed=true;}
        public boolean usingProxy(){return false;}
        public int getResponseCode(){return 302;}
        public String getHeaderField(String name){return "Location".equals(name)?dest:null;}
    }
    private static void redirectCheck()throws Exception{
        URL start=new URL("https://a.bilivideo.com/media/v.mp4?old=1");
        check(HttpGet.next(start,"?new=2").toString().equals("https://a.bilivideo.com/media/v.mp4?new=2"));
        check(HttpGet.next(start,"../part").getPath().equals("/part"));
        check(HttpGet.next(start,"//b.bilivideo.cn/v").getHost().equals("b.bilivideo.cn"));
        check(HttpGet.next(start,"http://two.bilivideo.cn/part").getProtocol().equals("https"));
        check(HttpGet.next(new URL("https://api.bilibili.com/x/test"),"/new").getHost().equals("api.bilibili.com"));
        for(String bad:new String[]{null,"","https://passport.bilibili.com/login","https://b.bilivideo.com.example.org/a",
                "https://user@b.bilivideo.com/a","https://b.bilivideo.com:88/x","file:///tmp/x"}){
            try{HttpGet.next(start,bad);throw new AssertionError("accepted bad redirect");}
            catch(HttpGet.Rejected ok){count++;}
        }
        Move loop=new Move(start,start.toString());
        try{HttpGet.request(start,url->loop,null,null,null);throw new AssertionError("loop");}
        catch(HttpGet.Rejected expected){check(loop.closed);}
        int[] hops={0};
        try{HttpGet.request(start,url->new Move(url,"/v"+(++hops[0])),null,null,null);throw new AssertionError("limit");}
        catch(HttpGet.Rejected expected){check(hops[0]==6);}
    }
    private static void rangeCheck() throws Exception {
        final byte[] video=new byte[5*1024*1024+3];
        new java.util.Random(40).nextBytes(video);
        System.arraycopy(new byte[]{'f','t','y','p'},0,video,4,4);
        File f=File.createTempFile("split",".mp4");
        try{
            Transfer t=new Transfer();
            java.util.concurrent.atomic.AtomicInteger reconnects=new java.util.concurrent.atomic.AtomicInteger();
            boolean ok=t.ranges((attempt,range,tag,watch)->HttpGet.request(new URL("https://one.bilivideo.com/start"),url->url.getPath().equals("/start")?new Move(url,"//two.bilivideo.com/video"):new HttpURLConnection(url){
                int a,b;
                public void connect(){}
                public void disconnect(){}
                public boolean usingProxy(){return false;}
                public int getResponseCode(){
                    if(!getURL().getHost().equals("two.bilivideo.com"))throw new AssertionError();
                    String[] p=getRequestProperty("Range").substring(6).split("-");
                    a=Integer.parseInt(p[0]);b=Integer.parseInt(p[1]);
                    return 206;
                }
                public String getHeaderField(String k) {
                    if("ETag".equals(k))return "\"id\"";
                    return "bytes "+a+"-"+b+"/"+video.length;
                }
                public InputStream getInputStream(){
                    if(attempt==1)reconnects.incrementAndGet();
                    return new ByteArrayInputStream(video,a,attempt==0 && b>11?1234:b-a+1);
                }
            },range,tag,watch),f,video.length,4,(n,total)->{});
            check(ok);
            check(reconnects.get()==4);
            check(Arrays.equals(video,java.nio.file.Files.readAllBytes(f.toPath())));
        }finally{f.delete();}
    }
    public static void main(String[] args) throws Exception {
        check(VideoLink.parse("bv17x411w7KC").code.equals("BV17x411w7KC"));
        check(VideoLink.parse("https://m.bilibili.com/video/av170001?p=3&share=1").page==3);
        check(VideoLink.parse("【分享】https://b23.tv/Abc123。").shortUrl.getHost().equals("b23.tv"));
        check(VideoLink.parse("AV170001?p=7").page==7);
        check(VideoLink.parse("链接 https://www.bilibili.com/video/BV17x411w7KC/?p=2").page==2);
        reject("https://b23.tv.example.org/a");
        reject("https://example.com/video/BV17x411w7KC");
        check(VideoLink.parse("https://www.bilibili.com/bangumi/play/ep123").code.equals("ep123"));
        check(VideoLink.parse("https://www.bilibili.com/cheese/play/ss321").code.equals("coursess321"));
        check(VideoLink.parse("https://www.bilibili.com/bangumi/media/md305/").code.equals("md305"));
        check(VideoLink.parse("EP192").code.equals("ep192"));
        reject("https://www.bilibili.com/bangumi/play/ep0");
        reject("https://www.bilibili.com/video/av123?p=0");
        reject("BV123");
        for(int i=0;i<sample.length;i++) sample[i]=(byte)i;
        System.arraycopy(new byte[]{'f','t','y','p'},0,sample,4,4);
        check(VideoLink.parse("bilibili://video/170001?p=2").page==2);
        check(VideoLink.parse("bilibili://video/170001").code.equals("av170001"));
        check(VideoLink.parse("bilibili://video/BV17x411w7KC").code.equals("BV17x411w7KC"));
        check(VideoLink.normalize("bilibili://space/42").equals("https://space.bilibili.com/42"));
        check(VideoLink.normalize("bilibili://live/42").equals("https://live.bilibili.com/42"));
        check(VideoLink.parse("bilibili://bangumi/play/ep123").code.equals("ep123"));
        check(VideoLink.parse("https://m.bilibili.com/mobile/video/av123").code.equals("av123"));
        check(VideoLink.parse("https://bili22.cn/test").shortUrl!=null);
        check(VideoLink.parse("https://bili23.cn/test").shortUrl!=null);
        check(VideoLink.parse("https://bili33.cn/test").shortUrl!=null);
        reject("bilibili://video/av123?p=0");
        reject("bilibili://video/https://not.bilibili.example");
        reject("https://bili22.cn.bad.example/test");
        VideoPages pages=new VideoPages();
        VideoPages.Page first=new VideoPages.Page();
        first.add("BV17x411w7KC","170001","第一条");
        first.add("","1","");
        first.add("","invalid","无效");
        first.more=true;first.cursor="1";
        check(pages.append(first)&&pages.more&&pages.size()==1);
        check(pages.items(1).size()==2&&pages.items(0).get("av1").equals("av1"));
        VideoPages.Page second=new VideoPages.Page();
        second.add("BV17x411w7KC","170001","重复");
        second.add("","2","第三条");
        second.more=true;second.cursor="1";
        check(pages.append(second)&&!pages.more&&pages.size()==2);
        check(pages.all.size()==3&&pages.all.get("BV17x411w7KC").equals("第一条"));
        check(!pages.append(first));
        VideoPages numbered=new VideoPages();
        first.cursor=null;
        check(numbered.append(first)&&numbered.more);
        check(!numbered.append(first)&&!numbered.more&&numbered.size()==1);
        check(!new VideoPages().append(new VideoPages.Page()));
        redirectCheck();
        rangeCheck();
        transfer(206,190,true);
        transfer(206,191,false);
        transfer(200,0,false);
        transfer(416,0,false);
        Transfer t=new Transfer();
        t.cancelled=true;
        try {
            t.copy((n,r,tag,w)->{throw new AssertionError();},new ByteArrayOutputStream(),512,(n,total)->{});
            throw new AssertionError();
        } catch(InterruptedIOException e) {count++;}
        System.out.println(count+" checks passed");
    }
}

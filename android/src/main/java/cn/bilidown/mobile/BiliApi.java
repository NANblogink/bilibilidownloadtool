package cn.bilidown.mobile;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import org.json.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.Locale;

final class BiliApi {
    static final String SITE = "https://www.bilibili.com/";
    private static final String API = "https://api.bilibili.com/x/";
    static final String UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36";
    static String friendly(Exception e) {
        if (e instanceof SocketTimeoutException) return "连接超时，请稍后重试";
        if (e instanceof UnknownHostException || e instanceof ConnectException) return "网络连接失败，请检查网络后重试";
        if (e instanceof Problem || e instanceof IllegalArgumentException) return e.getMessage();
        return "暂时无法读取视频，请检查网络或稍后重试";
    }
    static final class NotLoggedIn extends Problem {
        NotLoggedIn(){super("请先在「我的」登录 B 站账号");}
    }
    static class Problem extends IOException {
        Problem(String msg) { super(msg); }
    }
    static volatile String proxy="";
    static java.net.Proxy proxyFor(String text){
        if(text.isEmpty())return null;
        URI uri=URI.create(text);
        String scheme=uri.getScheme();
        if(!("http".equals(scheme)||"socks5".equals(scheme))||uri.getHost()==null||uri.getPort()<1||uri.getPort()>65535 ||
                uri.getUserInfo()!=null||uri.getQuery()!=null||uri.getFragment()!=null||!uri.getPath().isEmpty())
            throw new IllegalArgumentException("代理地址无效");
        return new java.net.Proxy(scheme.equals("http")?java.net.Proxy.Type.HTTP:java.net.Proxy.Type.SOCKS,
                InetSocketAddress.createUnresolved(uri.getHost(),uri.getPort()));
    }
    static HttpURLConnection open(URL url, String ref) throws IOException {
        java.net.Proxy server=proxyFor(proxy);
        HttpURLConnection c=(HttpURLConnection)(server==null?url.openConnection():url.openConnection(server));
        c.setInstanceFollowRedirects(false);
        c.setConnectTimeout(12000);
        c.setReadTimeout(18000);
        c.setRequestProperty("User-Agent", UA);
        c.setRequestProperty("Referer", ref);
        c.setRequestProperty("Accept-Encoding", "identity");
        String host=url.getHost().toLowerCase(Locale.ROOT);
        if ("https".equals(url.getProtocol()) && host.endsWith(".bilibili.com")) {
            String cookie=android.webkit.CookieManager.getInstance().getCookie(url.toString());
            if(cookie!=null && !cookie.isEmpty()) c.setRequestProperty("Cookie",cookie);
        }
        return c;
    }
    static URL asset(String s, boolean image) throws IOException {
        if (s.startsWith("//")) s = "https:" + s;
        URL u = new URL(s.replaceFirst("^http://", "https://"));
        String host = u.getHost().toLowerCase(Locale.ROOT);
        boolean ok = image ? HttpGet.image(host) : HttpGet.media(host);
        if (!ok || !u.getProtocol().equals("https") || u.getUserInfo()!=null || (u.getPort()!=-1 && u.getPort()!=443))
            throw new Problem("暂不支持该资源地址");
        return u;
    }
    static VideoLink resolve(VideoLink link) throws IOException {
        for (int i=0; link.shortUrl != null && i<4; i++) {
            HttpURLConnection c = open(link.shortUrl.toURL(), SITE);
            try {
                int status = c.getResponseCode();
                String location = c.getHeaderField("Location");
                if (status<300 || status>=400 || location==null) break;
                link = VideoLink.fromUri(link.shortUrl.resolve(location.replaceFirst("^http://","https://")));
            } finally { c.disconnect(); }
        }
        if (link.shortUrl != null) throw new Problem("短链接无法展开，请粘贴完整视频链接");
        return link;
    }
    static byte[] get(URL url, String ref, int max) throws IOException {
        try (HttpGet response=HttpGet.request(url,u->open(u,ref),null,null,null)) {
            HttpURLConnection c=response.connection;
            int status=response.status;
            if(status==412 || status==429)throw new Problem("B 站限制了本次请求（HTTP "+status+"），请稍后再试");
            if (status!=200) throw new Problem("请求失败（HTTP " + status + "），请稍后重试");
            try (InputStream in=c.getInputStream(); ByteArrayOutputStream buf=new ByteArrayOutputStream()) {
                byte[] bytes=new byte[16384];
                for(int n;(n=in.read(bytes))!=-1;) {
                    if(buf.size()+n>max) throw new Problem("返回的数据过大");
                    buf.write(bytes,0,n);
                }
                return buf.toByteArray();
            }
        } catch(HttpGet.Rejected e){throw new Problem(e.getMessage());}
    }
    static JSONObject query(String path,String ref) throws IOException,JSONException {
        byte[] bytes=get(new URL(path.startsWith("https://")?path:API+path),ref,4*1024*1024);
        JSONObject j=new JSONObject(new String(bytes,StandardCharsets.UTF_8));
        int code=j.getInt("code");
        if(code==-101)throw new NotLoggedIn();
        if(code!=0) {
            if(code==-412 || code==-352 || code==-403) throw new Problem("请求受到限制，请稍后再试");
            throw new Problem(j.optString("message","视频暂时不可用")+"（"+code+"）");
        }
        if(j.optJSONObject("result")!=null)return j.getJSONObject("result");
        if(j.optJSONArray("data")!=null)return new JSONObject().put("list",j.optJSONArray("data"));
        return j.getJSONObject("data");
    }
    static JSONObject view(VideoLink v) throws IOException,JSONException {
        if(v.code.startsWith("ep")||v.code.startsWith("ss")||v.code.startsWith("md")||v.code.startsWith("course"))
            return Catalog.season(v.code);
        String key=v.code.startsWith("BV") ? "bvid="+v.code : "aid="+v.code.substring(2);
        JSONObject data=query("web-interface/view?"+key,SITE);
        JSONArray pages=data.getJSONArray("pages");
        if(pages.length()<v.page) throw new Problem("视频中没有第 "+v.page+" P");
        if(!data.getString("bvid").matches("BV[a-zA-Z0-9]{10}")) throw new Problem("视频编号有误");
        JSONObject rights=data.optJSONObject("rights");
        if(rights!=null && (rights.optInt("is_stein_gate")==1))
            throw new Problem("暂不支持互动视频");
        return data;
    }
    static Bitmap cover(String url,int limit) throws IOException {
        byte[] bytes=get(asset(url,true),SITE,(limit>256?16:6)*1024*1024);
        BitmapFactory.Options opts=new BitmapFactory.Options();
        opts.inJustDecodeBounds=true;
        BitmapFactory.decodeByteArray(bytes,0,bytes.length,opts);
        opts.inSampleSize=1;
        while(Math.max(opts.outWidth,opts.outHeight)/opts.inSampleSize > limit) opts.inSampleSize*=2;
        opts.inJustDecodeBounds=false;
        return BitmapFactory.decodeByteArray(bytes,0,bytes.length,opts);
    }
    static JSONObject play(JSONObject job,boolean dash) throws Exception {
        String bv=job.getString("bv"), kind=job.optString("kind");
        String path="player/playurl?bvid="+bv;
        if(!kind.isEmpty())path="https://api.bilibili.com/"+kind+"/player/web/playurl?ep_id="+job.getLong("ep");
        path+="&cid="+job.getLong("cid")+"&qn="+job.optInt("qn",64)+"&fnval="+(dash?4048:1)+"&fnver=0&fourk=1&otype=json";
        JSONObject d=query(path,kind.isEmpty()?SITE+"video/"+bv+"/":SITE);
        if(d.optBoolean("is_preview")||d.optInt("is_preview")==1||d.optBoolean("is_drm")||d.optInt("is_drm")==1)
            throw new Problem("仅返回试看或受保护的内容，无法保存完整版");
        return d;
    }
    static JSONObject direct(JSONObject job) throws Exception {
        JSONObject d=play(job,false);
        JSONArray f=d.optJSONArray("durl");
        if(f==null || f.length()!=1 || !d.optString("format").contains("mp4"))
            throw new Problem("无单文件 MP4，可尝试音视频合并");
        asset(f.getJSONObject(0).getString("url"),false);
        return d;
    }
    static String quality(int qn) {
        switch(qn) {
            case 16:return "360P"; case 32:return "480P"; case 64:return "720P";
            case 74:return "720P 60帧"; case 80:return "1080P"; case 116:return "1080P 60帧";
            case 112:return "1080P+";case 120:return "4K";case 125:return "HDR";case 126:return "杜比视界";case 127:return "8K"; default:return "画质 "+qn;
        }
    }
}

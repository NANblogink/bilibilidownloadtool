package cn.bilidown.mobile;

import java.io.*;
import java.net.*;
import java.util.*;

/** Explicit GET redirects, never used for login requests or POST bodies. */
final class HttpGet implements AutoCloseable {
    interface Open { HttpURLConnection at(URL url)throws IOException; }
    interface Watch { void active(HttpURLConnection c)throws IOException; }
    final HttpURLConnection connection;
    final int status;
    private HttpGet(HttpURLConnection c,int code){connection=c;status=code;}
    public void close(){connection.disconnect();}

    static boolean media(String host){
        return host.endsWith(".bilivideo.com") || host.endsWith(".bilivideo.cn")
            || host.endsWith(".bilivideo.net") || host.endsWith(".akamaized.net")
            || host.endsWith(".biliapi.net") || host.endsWith(".liveplay.myqcloud.com")
            || host.endsWith(".biliimg.com");
    }
    static boolean image(String host){return host.endsWith(".hdslb.com");}
    static final class Rejected extends IOException {
        Rejected(String message){super(message);}
    }
    static URL next(URL base,String location)throws IOException{
        if(location==null || location.trim().isEmpty())throw new Rejected("下载线路未提供跳转地址");
        URL url;
        try{
            String value=location.trim();
            if(value.indexOf('\\')>=0)throw new MalformedURLException();
            url=new URL(base,value.startsWith("?")?base.getPath()+value:value);
            // Some CDN responses still advertise HTTP. Never request the cleartext URL.
            if("http".equals(url.getProtocol())&&media(base.getHost().toLowerCase(Locale.ROOT)))
                url=new URL("https"+url.toExternalForm().substring(4));
            if(url.toURI().getHost()==null)throw new MalformedURLException();
        }catch(URISyntaxException|MalformedURLException ex){throw new Rejected("资源跳转地址无效");}
        String from=base.getHost().toLowerCase(Locale.ROOT),to=url.getHost().toLowerCase(Locale.ROOT);
        boolean allowed=from.equals(to) || (media(from)&&media(to)) || (image(from)&&image(to));
        if(to.equals("passport.bilibili.com") || to.equals("account.bilibili.com"))
            throw new Rejected("登录状态已失效或需要验证，请在「我的」重新登录");
        if(!allowed || !url.getProtocol().equals("https") || url.getUserInfo()!=null
                || (url.getPort()!=-1 && url.getPort()!=443))
            throw new Rejected("资源跳转地址不受支持，请更换线路或重新解析");
        return url;
    }
    static HttpGet request(URL url,Open open,String range,String tag,Watch watch)throws IOException{
        Set<String> visited=new HashSet<>();
        for(int hop=0;hop<=5;hop++){
            if(!visited.add(url.toExternalForm()))throw new Rejected("资源地址循环跳转，请重新解析");
            HttpURLConnection c=open.at(url);
            boolean keep=false;
            try{
                c.setInstanceFollowRedirects(false);
                if(range!=null)c.setRequestProperty("Range",range);
                if(tag!=null)c.setRequestProperty("If-Range",tag);
                if(watch!=null)watch.active(c);
                int code=c.getResponseCode();
                if(code!=301&&code!=302&&code!=303&&code!=307&&code!=308){
                    keep=true;return new HttpGet(c,code);
                }
                url=next(url,c.getHeaderField("Location"));
            }finally{if(!keep)c.disconnect();}
        }
        throw new Rejected("资源跳转次数过多，请重新解析");
    }
}

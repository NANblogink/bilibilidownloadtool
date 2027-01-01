package cn.bilidown.mobile;

import android.graphics.Bitmap;
import android.net.Uri;
import com.google.zxing.BarcodeFormat;
import com.google.zxing.common.BitMatrix;
import com.google.zxing.qrcode.QRCodeWriter;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.json.JSONObject;

/** Desktop-compatible web QR login. No account data is logged or sent to a QR service. */
final class QrLogin {
    static final String ORIGIN="https://passport.bilibili.com";
    private static final String BASE=ORIGIN+"/x/passport-login/web/qrcode/";
    static final int WAIT=86101, SCANNED=86090, EXPIRED=86038, SUCCESS=0;

    static final class Ticket {
        final String key;
        final Bitmap image;
        Ticket(JSONObject data) throws Exception {
            key=data.getString("qrcode_key");
            String link=data.getString("url");
            URI u=new URI(link);
            if(key.isEmpty() || key.length()>512 || !"https".equalsIgnoreCase(u.getScheme())
                    || !("passport.bilibili.com".equalsIgnoreCase(u.getHost()) || "account.bilibili.com".equalsIgnoreCase(u.getHost()))
                    || u.getUserInfo()!=null || (u.getPort()!=-1 && u.getPort()!=443))
                throw new IOException("Invalid QR response");
            BitMatrix matrix=new QRCodeWriter().encode(link,BarcodeFormat.QR_CODE,768,768);
            int[] line=new int[matrix.getWidth()];
            image=Bitmap.createBitmap(line.length,matrix.getHeight(),Bitmap.Config.RGB_565);
            for(int y=0;y<matrix.getHeight();y++){
                for(int x=0;x<line.length;x++)line[x]=matrix.get(x,y)?0xff000000:0xffffffff;
                image.setPixels(line,0,line.length,0,y,line.length,1);
            }
        }
    }
    static final class Status {
        final int code;
        final List<String> cookies=new ArrayList<>();
        Status(JSONObject data,List<String> headers) throws Exception {
            code=data.getInt("code");
            if(code==SUCCESS){
                boolean session=false;
                for(String value:headers){
                    if(value==null || value.indexOf('\n')>=0 || value.indexOf('\r')>=0)continue;
                    if(value.trim().matches("(?i)SESSDATA=[^;\\s]+.*"))session=true;
                    cookies.add(value);
                }
                if(!session)throw new IOException("Missing session");
            }
        }
    }
    static Ticket generate() throws Exception {
        return new Ticket(request("generate",null));
    }
    static Status poll(String key) throws Exception {
        List<String> headers=new ArrayList<>();
        return new Status(request("poll?qrcode_key="+Uri.encode(key),headers),headers);
    }
    private static JSONObject request(String path,List<String> cookies) throws Exception {
        HttpURLConnection c=BiliApi.open(new URL(BASE+path), BiliApi.SITE);
        c.setUseCaches(false);
        c.setRequestProperty("Accept","application/json, text/plain, */*");
        c.setRequestProperty("Accept-Language","zh-CN,zh;q=0.9");
        c.setRequestProperty("Cache-Control","no-cache");
        c.setRequestProperty("Origin","https://www.bilibili.com");
        c.setConnectTimeout(8000);
        c.setReadTimeout(8000);
        try {
            int http=c.getResponseCode();
            if(http!=200)throw new BiliApi.Problem("登录服务返回 HTTP "+http);
            ByteArrayOutputStream data=new ByteArrayOutputStream();
            try(InputStream in=c.getInputStream()){
                byte[] buf=new byte[4096];int n;
                while((n=in.read(buf))!=-1){
                    if(data.size()+n>131072)throw new IOException("Invalid response");
                    data.write(buf,0,n);
                }
            }
            JSONObject body=new JSONObject(new String(data.toByteArray(),StandardCharsets.UTF_8));
            if(body.getInt("code")!=0)throw new BiliApi.Problem("登录服务返回错误 "+body.getInt("code"));
            if(cookies!=null){
                for(Map.Entry<String,List<String>> entry:c.getHeaderFields().entrySet())
                    if("Set-Cookie".equalsIgnoreCase(entry.getKey())&&entry.getValue()!=null)
                        cookies.addAll(entry.getValue());
            }
            return body.getJSONObject("data");
        } finally {c.disconnect();}
    }
}

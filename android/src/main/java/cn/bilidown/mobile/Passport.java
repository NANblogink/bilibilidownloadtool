package cn.bilidown.mobile;

import android.util.Base64;
import android.webkit.CookieManager;
import org.json.JSONObject;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.KeyFactory;
import java.security.spec.X509EncodedKeySpec;
import java.util.*;
import javax.crypto.Cipher;

/** Only the Bilibili passport origin receives login forms. Called off the main thread. */
final class Passport {
    private static final String HOST="https://passport.bilibili.com/";
    private static final String BASE=HOST+"x/passport-login/";
    static final class Failure extends Exception {
        Failure(String msg){super(msg);}
    }
    static class Challenge {
        final String token;
        final JSONObject config;
        Challenge(JSONObject data)throws Exception{
            token=required(data,"token");
            JSONObject g=data.getJSONObject("geetest");
            config=new JSONObject().put("success",1).put("gt",required(g,"gt"))
                    .put("challenge",required(g,"challenge"));
        }
    }
    static final class Login {
        private final List<String> headers;
        Login(List<String> values){headers=values;}
        void save()throws Failure{
            CookieManager manager=CookieManager.getInstance();
            for(String h:headers)manager.setCookie(HOST,h);
            manager.flush();
            String saved=manager.getCookie("https://api.bilibili.com/");
            if(saved==null||!saved.matches("(?s)(?:.*;\\s*)?SESSDATA=[^;\\s]+.*"))
                throw new Failure("未能保存登录状态，请重试");
        }
    }
    private static String required(JSONObject o,String key)throws Exception{
        String s=o.optString(key,"");
        if(s.isEmpty()||"null".equals(s))throw new Failure("登录服务响应不完整，请稍后重试");
        return s;
    }
    static Challenge challenge()throws Exception{
        return new Challenge(call("captcha?source=main_web",null,null));
    }
    private static Map<String,String> verified(Challenge challenge,String answer)throws Exception{
        JSONObject result=new JSONObject(answer);
        Map<String,String> p=new LinkedHashMap<>();
        p.put("source","main_web");
        p.put("token",challenge.token);
        p.put("challenge",required(result,"geetest_challenge"));
        p.put("validate",required(result,"geetest_validate"));
        p.put("seccode",required(result,"geetest_seccode"));
        return p;
    }
    static String send(String cid,String phone,Challenge challenge,String answer)throws Exception{
        Map<String,String> p=verified(challenge,answer);
        p.put("cid",cid);p.put("tel",phone);
        return required(call("web/sms/send",p,null),"captcha_key");
    }
    static Login sms(String cid,String phone,String code,String key)throws Exception{
        Map<String,String> p=new LinkedHashMap<>();
        p.put("cid",cid);p.put("tel",phone);p.put("code",code);p.put("captcha_key",key);
        p.put("source","main_web");p.put("keep","true");p.put("go_url",BiliApi.SITE);
        return submit("web/login/sms",p);
    }
    static Login password(String name,String password,Challenge challenge,String answer)throws Exception{
        Map<String,String> p=verified(challenge,answer);
        JSONObject data=call("web/key",null,null);
        String pem=required(data,"key").replace("-----BEGIN PUBLIC KEY-----","")
                .replace("-----END PUBLIC KEY-----","");
        Cipher cipher=Cipher.getInstance("RSA/ECB/PKCS1Padding");
        cipher.init(Cipher.ENCRYPT_MODE,KeyFactory.getInstance("RSA").generatePublic(
                new X509EncodedKeySpec(Base64.decode(pem,Base64.DEFAULT))));
        byte[] bytes=(required(data,"hash")+password).getBytes(StandardCharsets.UTF_8);
        try{p.put("password",Base64.encodeToString(cipher.doFinal(bytes),Base64.NO_WRAP));}
        finally{Arrays.fill(bytes,(byte)0);}
        p.put("username",name);p.put("keep","0");
        return submit("web/login",p);
    }
    private static Login submit(String endpoint,Map<String,String> form)throws Exception{
        List<String> headers=new ArrayList<>();
        JSONObject data=call(endpoint,form,headers);
        if(data.optInt("status",0)!=0 || data.optString("url").contains("verify")
                || data.optString("url").contains("risk"))
            throw new Failure("账号需要额外验证，请在哔哩哔哩客户端完成验证后扫码登录");
        for(String h:headers)if(h.matches("SESSDATA=[^;\\s]+.*"))return new Login(headers);
        throw new Failure("登录未完成，请检查账号状态或改用扫码登录");
    }
    private static String error(int code){
        switch(code){
            case -105:return "人机验证未通过，请重新验证";
            case -629:return "账号或密码有误，请检查后重试";
            case -625:return "登录失败次数过多，请稍后再试";
            case -412: case -509:return "请求受限，请稍后再试";
            default:return "登录服务未接受请求（"+code+"），请检查输入或改用扫码登录";
        }
    }
    private static JSONObject call(String path,Map<String,String> fields,List<String> session)throws Exception{
        HttpURLConnection c=(HttpURLConnection)new URL(BASE+path).openConnection();
        c.setUseCaches(false);c.setInstanceFollowRedirects(false);
        c.setConnectTimeout(9000);c.setReadTimeout(12000);
        c.setRequestProperty("Referer",BiliApi.SITE);
        c.setRequestProperty("Origin","https://www.bilibili.com");
        c.setRequestProperty("Accept","application/json");
        c.setRequestProperty("User-Agent",BiliApi.UA);
        c.setRequestProperty("Accept-Language","zh-CN,zh;q=0.9");
        String cookie=CookieManager.getInstance().getCookie(BASE+path);
        if(cookie!=null&&!cookie.isEmpty())c.setRequestProperty("Cookie",cookie);
        try{
            if(fields!=null){
                StringBuilder body=new StringBuilder();
                for(Map.Entry<String,String> e:fields.entrySet()){
                    if(body.length()>0)body.append('&');
                    body.append(e.getKey()).append('=').append(URLEncoder.encode(e.getValue(),"UTF-8"));
                }
                byte[] payload=body.toString().getBytes(StandardCharsets.UTF_8);
                c.setRequestMethod("POST");c.setDoOutput(true);
                c.setRequestProperty("Content-Type","application/x-www-form-urlencoded");
                c.setFixedLengthStreamingMode(payload.length);
                try(OutputStream out=c.getOutputStream()){out.write(payload);}
                finally{Arrays.fill(payload,(byte)0);}
            }
            int http=c.getResponseCode();
            if(http!=200)throw new Failure("登录服务暂不可用（HTTP "+http+"）");
            ByteArrayOutputStream bytes=new ByteArrayOutputStream();
            try(InputStream in=c.getInputStream()){
                int n;byte[] buf=new byte[4096];
                while((n=in.read(buf))!=-1){
                    if(bytes.size()+n>131072)throw new IOException();
                    bytes.write(buf,0,n);
                }
            }
            JSONObject response=new JSONObject(bytes.toString("UTF-8"));
            int code=response.getInt("code");
            if(code!=0)throw new Failure(error(code));
            JSONObject data=response.getJSONObject("data");
            if(session!=null){
                for(Map.Entry<String,List<String>> e:c.getHeaderFields().entrySet())
                    if("Set-Cookie".equalsIgnoreCase(e.getKey())&&e.getValue()!=null)
                        for(String h:e.getValue())if(h!=null&&!h.contains("\n")&&!h.contains("\r"))session.add(h.trim());
            }
            return data;
        }finally{c.disconnect();}
    }
}

package cn.bilidown.mobile.test;

import android.app.*;
import android.os.*;
import android.content.*;
import android.view.*;
import android.widget.*;
import org.json.JSONObject;
import java.io.*;
import java.net.*;
import java.security.*;
import java.util.*;

/** Offline fixtures. Every HTTPS connection is intercepted in this test process only. */
public final class NativeCheck extends Instrumentation {
    private int sent, submitted, credentials;
    private String pub;
    private static final String TEST="offline-fixture";
    private static void check(boolean ok){if(!ok)throw new AssertionError("native login test failed");}
    private HttpURLConnection fixture(URL url){
        check(url.getHost().equals("passport.bilibili.com"));
        return new HttpURLConnection(url){
            final ByteArrayOutputStream bytes=new ByteArrayOutputStream();
            public void connect(){}
            public void disconnect(){}
            public boolean usingProxy(){return false;}
            public int getResponseCode(){return 200;}
            public OutputStream getOutputStream(){return bytes;}
            public InputStream getInputStream()throws IOException{
                String path=url.getPath();
                String form=bytes.toString("UTF-8");
                String data;
                if(path.endsWith("/captcha")){
                    data="{\"token\":\"dummy\",\"geetest\":{\"gt\":\"fake\",\"challenge\":\"test\"}}";
                }else if(path.endsWith("/sms/send")){
                    check(form.contains("cid=86")&&form.contains("tel=10000000000")&&form.contains("source=main_web"));
                    sent++;data="{\"captcha_key\":\"sample-only\"}";
                }else if(path.endsWith("/login/sms")){
                    check(form.contains("code=012345")&&form.contains("captcha_key=sample-only"));
                    submitted++;data="{\"status\":0}";
                }else if(path.endsWith("/web/key")){
                    data="{\"hash\":\"fixture\",\"key\":\""+pub+"\"}";
                }else if(path.endsWith("/web/login")){
                    check(!form.contains(TEST)&&form.contains("password=")&&form.contains("username=test%40example.invalid"));
                    credentials++;data="{\"status\":2}";
                }else throw new AssertionError("unexpected route");
                return new ByteArrayInputStream(("{\"code\":0,\"data\":"+data+"}").getBytes("UTF-8"));
            }
            public Map<String,List<String>> getHeaderFields(){
                return Collections.singletonMap("Set-Cookie",Collections.singletonList("SESSDATA=fixture; Path=/; Secure"));
            }
        };
    }
    public void onCreate(Bundle b){start();}
    private Object field(Object obj,String name)throws Exception{
        java.lang.reflect.Field f=obj.getClass().getDeclaredField(name);f.setAccessible(true);return f.get(obj);
    }
    private Object invoke(Class<?> type,String method,Object... args)throws Exception{
        for(java.lang.reflect.Method m:type.getDeclaredMethods()){
            if(m.getName().equals(method)){m.setAccessible(true);return m.invoke(null,args);}
        }
        throw new AssertionError("missing method");
    }
    private void form(boolean password)throws Exception{
        Intent i=new Intent().setClassName(getTargetContext(),"cn.bilidown.mobile.LoginActivity")
            .putExtra("passwordMode",password).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        Activity a=startActivitySync(i);
        check((a.getWindow().getAttributes().flags&WindowManager.LayoutParams.FLAG_SECURE)!=0);
        EditText user=(EditText)field(a,"user"),secret=(EditText)field(a,"secret");
        TextView go=(TextView)field(a,password?"login":"send"),notice=(TextView)field(a,"notice");
        runOnMainSync(()->{
            go.performClick();check(notice.getText().toString().startsWith("请输入"));
            user.setText(password?"test@example.invalid":"10000000000");
            secret.setText(password?TEST:"012345");
            go.performClick();check(notice.getText().toString().contains("同意"));
            if(!password){user.setText("123");check(secret.length()==0);go.performClick();check(notice.getText().toString().contains("区号"));}
            a.finish();
        });
        waitForIdleSync();
    }
    public void onStart(){
        Bundle b=new Bundle();
        try{
            URL.setURLStreamHandlerFactory(p->!"https".equals(p)?null:new URLStreamHandler(){
                protected URLConnection openConnection(URL u){return fixture(u);}
            });
            form(false);form(true);
            KeyPairGenerator g=KeyPairGenerator.getInstance("RSA");
            g.initialize(2048);
            pub=android.util.Base64.encodeToString(g.generateKeyPair().getPublic().getEncoded(),android.util.Base64.NO_WRAP);
            Class<?> api=getTargetContext().getClassLoader().loadClass("cn.bilidown.mobile.Passport");
            Object challenge=invoke(api,"challenge");
            String sample=new JSONObject().put("geetest_challenge","demo").put("geetest_validate","demo")
                .put("geetest_seccode","demo").toString();
            Object key=invoke(api,"send","86","10000000000",challenge,sample);
            check(invoke(api,"sms","86","10000000000","012345",key)!=null);
            try{invoke(api,"password","test@example.invalid",TEST,challenge,sample);throw new AssertionError("accepted secondary check");}
            catch(java.lang.reflect.InvocationTargetException e){check(e.getCause().getMessage().contains("额外验证"));}
            check(sent==1&&submitted==1&&credentials==1);
            b.putString("result","PASS native controls, consent, reset, offline SMS, encrypted password form, secondary verification");
            finish(Activity.RESULT_OK,b);
        }catch(Throwable e){
            b.putString("error",android.util.Log.getStackTraceString(e));finish(Activity.RESULT_CANCELED,b);
        }
    }
}
package cn.bilidown.mobile.test;
import android.app.*;
import android.os.*;
import android.content.*;
import org.json.JSONObject;
import com.geetest.sdk.*;
import java.util.concurrent.*;
/** Anonymous loading check only. Does not solve the prompt, submit a form, or send SMS. */
public class ChallengeCheck extends Instrumentation {
    volatile String status="timed out";
    CountDownLatch done=new CountDownLatch(1);
    GT3GeetestUtils gt;
    public void onCreate(Bundle b){start();}
    public void onStart(){
        Bundle b=new Bundle();
        try {
            Class<?> api=getTargetContext().getClassLoader().loadClass("cn.bilidown.mobile.Passport");
            java.lang.reflect.Method m=api.getDeclaredMethod("challenge");m.setAccessible(true);
            Object challenge=m.invoke(null);
            java.lang.reflect.Field field=challenge.getClass().getDeclaredField("config");field.setAccessible(true);
            JSONObject config=(JSONObject)field.get(challenge);
            Activity a=startActivitySync(new Intent().setClassName(getTargetContext(),"cn.bilidown.mobile.LoginActivity").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            SystemClock.sleep(600);
            runOnMainSync(()->{
                gt=new GT3GeetestUtils(a);
                GT3ConfigBean cfg=new GT3ConfigBean();
                cfg.setPattern(1);cfg.setCanceledOnTouchOutside(false);cfg.setReleaseLog(false);
                cfg.setGetRequestProtocol(com.geetest.sdk.utils.GT3Protocol.HTTPS);
                cfg.setLang("zh-cn");cfg.setTimeout(12000);cfg.setWebviewTimeout(15000);
                cfg.setListener(new GT3Listener(){
                    public void onButtonClick(){cfg.setApi1Json(config);gt.getGeetest();}
                    public void onDialogReady(String info){status="ready";done.countDown();}
                    public void onFailed(GT3ErrorBean e){status="failed "+e.errorCode;done.countDown();}
                    public void onDialogResult(String r){}
                    public void onClosed(int r){}
                    public void onSuccess(String r){}
                    public void onStatistics(String r){}
                    public void onReceiveCaptchaCode(int c){}
                });
                gt.init(cfg);gt.startCustomFlow();
            });
            done.await(24,TimeUnit.SECONDS);
            runOnMainSync(()->{gt.destory();a.finish();});
        }catch(Throwable t){status="error "+t.getClass().getSimpleName();if(t.getCause()!=null)status+=" "+t.getCause().getClass().getSimpleName();}
        b.putString("result",status);finish("ready".equals(status)?Activity.RESULT_OK:Activity.RESULT_CANCELED,b);
    }
}